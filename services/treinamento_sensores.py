"""Fase 2 — treino e avaliação do classificador de falhas pelos sensores.

Fluxo, sem vazamento de dados:
1. separa treino (70%) e teste (30%) de forma estratificada, ANTES de tudo;
2. compara modelos candidatos só no treino, com validação cruzada de 5 partes;
3. escolhe o melhor pelo F1 macro da validação cruzada (nunca pelo teste);
4. treina o escolhido no treino inteiro e mede uma única vez no teste.

Executar: python -m services.treinamento_sensores
"""

from dataclasses import dataclass, field
from typing import Callable

import numpy as np
import pandas as pd
from sklearn.dummy import DummyClassifier
from sklearn.linear_model import LogisticRegression
from sklearn.model_selection import StratifiedKFold, train_test_split
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import StandardScaler
from sklearn.utils.class_weight import compute_sample_weight
from xgboost import XGBClassifier

from services import avaliacao
from services.caracteristicas import FISICAS, QUALIDADE, TODAS, criar_caracteristicas
from services.limpeza_sensores import CLASSES, DESTINO as SENSORES_CSV, SENSORES


SEMENTE = 42
PROPORCAO_TESTE = 0.30
COLUNAS_BASICAS = SENSORES + QUALIDADE  # sem as características físicas


def para_numero(rotulos) -> np.ndarray:
    """XGBoost exige classes numeradas 0..4; a ordem é a lista fixa CLASSES."""
    return np.array([CLASSES.index(r) for r in rotulos])


def para_nome(numeros) -> np.ndarray:
    return np.array([CLASSES[int(n)] for n in numeros])


def novo_xgboost() -> XGBClassifier:
    return XGBClassifier(
        n_estimators=300,
        max_depth=4,
        learning_rate=0.1,
        subsample=0.9,
        colsample_bytree=0.9,
        objective="multi:softprob",
        eval_metric="mlogloss",
        random_state=SEMENTE,
        n_jobs=-1,
    )


def pesos_raiz(y) -> np.ndarray:
    """Peso maior para classes raras, suavizado pela raiz quadrada.

    O peso "balanced" puro faz o modelo enxergar falha em tudo; a raiz é um
    meio-termo entre não usar peso e usar o peso cheio.
    """
    return np.sqrt(compute_sample_weight("balanced", y))


@dataclass
class Candidato:
    nome: str
    colunas: list[str]
    criar: Callable
    usa_xgboost: bool = False
    pesos: Callable | None = None
    resultado_cv: dict = field(default_factory=dict)

    def treinar(self, X: pd.DataFrame, y) -> object:
        modelo = self.criar()
        argumentos = {}
        if self.pesos is not None:
            peso = self.pesos(y)
            argumentos = {"sample_weight": peso} if self.usa_xgboost else {
                "logisticregression__sample_weight": peso
            }
        alvo = para_numero(y) if self.usa_xgboost else y
        modelo.fit(X[self.colunas], alvo, **argumentos)
        return modelo

    def prever(self, modelo, X: pd.DataFrame) -> np.ndarray:
        saida = modelo.predict(X[self.colunas])
        return para_nome(saida) if self.usa_xgboost else np.asarray(saida)


def candidatos() -> list[Candidato]:
    return [
        Candidato("Referência: sempre 'sem_falha'", TODAS,
                  lambda: DummyClassifier(strategy="most_frequent")),
        Candidato("Regressão logística (com escalonamento)", TODAS,
                  lambda: make_pipeline(StandardScaler(), LogisticRegression(max_iter=2000)),
                  pesos=pesos_raiz),
        Candidato("XGBoost só com sensores originais", COLUNAS_BASICAS, novo_xgboost, usa_xgboost=True),
        Candidato("XGBoost + características físicas", TODAS, novo_xgboost, usa_xgboost=True),
        Candidato("XGBoost + características físicas + pesos", TODAS, novo_xgboost,
                  usa_xgboost=True, pesos=pesos_raiz),
    ]


def carregar_dados() -> tuple[pd.DataFrame, pd.Series]:
    if not SENSORES_CSV.is_file():
        raise FileNotFoundError(
            f"{SENSORES_CSV} não existe. Rode antes: python -m services.limpeza_sensores"
        )
    dados = pd.read_csv(SENSORES_CSV, encoding="utf-8")
    return criar_caracteristicas(dados), dados["tipo_falha"]


def separar(X, y):
    """70/30 estratificado: o teste mantém a mesma proporção de cada falha."""
    return train_test_split(X, y, test_size=PROPORCAO_TESTE, stratify=y, random_state=SEMENTE)


def validacao_cruzada(candidato: Candidato, X: pd.DataFrame, y: pd.Series, partes: int = 5) -> dict:
    """Média e desvio do F1 macro em 5 partes do TREINO (o teste fica intocado)."""
    divisor = StratifiedKFold(n_splits=partes, shuffle=True, random_state=SEMENTE)
    notas = []
    for idx_treino, idx_valid in divisor.split(X, y):
        modelo = candidato.treinar(X.iloc[idx_treino], y.iloc[idx_treino])
        previsto = candidato.prever(modelo, X.iloc[idx_valid])
        notas.append(avaliacao.resumo(y.iloc[idx_valid], previsto)["f1_macro"])
    return {"f1_macro_cv": round(float(np.mean(notas)), 4), "desvio_cv": round(float(np.std(notas)), 4)}


def executar(gerar_arquivos: bool = True) -> dict:
    X, y = carregar_dados()
    X_treino, X_teste, y_treino, y_teste = separar(X, y)

    linhas = []
    lista = candidatos()
    for candidato in lista:
        candidato.resultado_cv = validacao_cruzada(candidato, X_treino, y_treino)
        modelo = candidato.treinar(X_treino, y_treino)
        teste = avaliacao.resumo(y_teste, candidato.prever(modelo, X_teste))
        linhas.append({"modelo": candidato.nome, **candidato.resultado_cv,
                       **{f"{k}_teste": v for k, v in teste.items()}})
        print(f"{candidato.nome:45s} CV F1 macro = {candidato.resultado_cv['f1_macro_cv']:.3f}"
              f" ± {candidato.resultado_cv['desvio_cv']:.3f}")

    comparacao = pd.DataFrame(linhas)
    melhor = lista[int(comparacao["f1_macro_cv"].idxmax())]
    print(f"\nEscolhido pela validação cruzada: {melhor.nome}")

    modelo_final = melhor.treinar(X_treino, y_treino)
    previsto = melhor.prever(modelo_final, X_teste)
    por_classe = avaliacao.relatorio_por_classe(y_teste, previsto)
    final = avaliacao.resumo(y_teste, previsto)

    print("\n=== TESTE (30%, nunca visto no treino) ===")
    print(por_classe.to_string())
    print(f"Acurácia: {final['acuracia']:.3f} | F1 macro: {final['f1_macro']:.3f}")

    if gerar_arquivos:
        avaliacao.RESULTADOS.mkdir(parents=True, exist_ok=True)
        comparacao.to_csv(avaliacao.RESULTADOS / "comparacao_sensores.csv", index=False)
        por_classe.to_csv(avaliacao.RESULTADOS / "metricas_sensores_por_classe.csv")
        avaliacao.figura_matriz_confusao(
            y_teste, previsto, f"Sensores: {melhor.nome}", "matriz_confusao_sensores.png")
        if melhor.usa_xgboost:
            avaliacao.figura_importancia(
                melhor.colunas, modelo_final.feature_importances_,
                "O que mais pesa na previsão (sensores)", "importancia_sensores.png")

    return {"comparacao": comparacao, "melhor": melhor, "modelo": modelo_final,
            "por_classe": por_classe, "final": final}


if __name__ == "__main__":
    executar()
