"""Fase 2 — treino e avaliação do classificador de falhas pelo relato do operador.

O TF-IDF fica DENTRO do pipeline: em cada rodada da validação cruzada e no
treino final, o vocabulário é aprendido só com os textos de treino.

Executar: python -m services.treinamento_relatos
"""

import numpy as np
import pandas as pd
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.linear_model import LogisticRegression
from sklearn.model_selection import StratifiedKFold, train_test_split
from sklearn.naive_bayes import MultinomialNB
from sklearn.pipeline import Pipeline
from xgboost import XGBClassifier

from services import avaliacao
from services.limpeza_relatos import DESTINO as RELATOS_CSV
from services.limpeza_sensores import CLASSES


SEMENTE = 42
PROPORCAO_TESTE = 0.30

# Palavras muito comuns em português que não ajudam a separar as falhas.
PARADAS = [
    "a", "o", "e", "de", "da", "do", "das", "dos", "na", "no", "nas", "nos", "em",
    "com", "por", "para", "que", "se", "um", "uma", "os", "as", "ao", "mas", "foi",
]


def novo_tfidf() -> TfidfVectorizer:
    # Palavras isoladas e pares de palavras ("baixa rotacao", "sem falha").
    return TfidfVectorizer(ngram_range=(1, 2), stop_words=PARADAS, sublinear_tf=True)


class XGBoostTexto(XGBClassifier):
    """XGBoost que aceita rótulos em texto (converte para 0..4 e volta)."""

    def fit(self, X, y, **kwargs):
        return super().fit(X, np.array([CLASSES.index(r) for r in y]), **kwargs)

    def predict(self, X):
        return np.array([CLASSES[int(n)] for n in super().predict(X)])


def candidatos() -> dict[str, callable]:
    return {
        "TF-IDF + Naive Bayes": lambda: Pipeline([
            ("tfidf", novo_tfidf()), ("modelo", MultinomialNB(alpha=0.3))]),
        "TF-IDF + Regressão logística": lambda: Pipeline([
            ("tfidf", novo_tfidf()), ("modelo", LogisticRegression(max_iter=2000, C=10))]),
        "TF-IDF + XGBoost": lambda: Pipeline([
            ("tfidf", novo_tfidf()),
            ("modelo", XGBoostTexto(n_estimators=200, max_depth=3, learning_rate=0.1,
                                    random_state=SEMENTE, n_jobs=-1))]),
    }


def carregar_dados() -> tuple[pd.Series, pd.Series]:
    if not RELATOS_CSV.is_file():
        raise FileNotFoundError(
            f"{RELATOS_CSV} não existe. Rode antes: python -m services.limpeza_relatos"
        )
    dados = pd.read_csv(RELATOS_CSV, encoding="utf-8")
    return dados["relato"], dados["tipo_falha"]


def validacao_cruzada(criar, X: pd.Series, y: pd.Series, partes: int = 5) -> dict:
    divisor = StratifiedKFold(n_splits=partes, shuffle=True, random_state=SEMENTE)
    notas = []
    for idx_treino, idx_valid in divisor.split(X, y):
        modelo = criar().fit(X.iloc[idx_treino], y.iloc[idx_treino])
        notas.append(avaliacao.resumo(y.iloc[idx_valid], modelo.predict(X.iloc[idx_valid]))["f1_macro"])
    return {"f1_macro_cv": round(float(np.mean(notas)), 4), "desvio_cv": round(float(np.std(notas)), 4)}


def executar(gerar_arquivos: bool = True) -> dict:
    X, y = carregar_dados()
    X_treino, X_teste, y_treino, y_teste = train_test_split(
        X, y, test_size=PROPORCAO_TESTE, stratify=y, random_state=SEMENTE)

    linhas = []
    for nome, criar in candidatos().items():
        cv = validacao_cruzada(criar, X_treino, y_treino)
        teste = avaliacao.resumo(y_teste, criar().fit(X_treino, y_treino).predict(X_teste))
        linhas.append({"modelo": nome, **cv, **{f"{k}_teste": v for k, v in teste.items()}})
        print(f"{nome:32s} CV F1 macro = {cv['f1_macro_cv']:.3f} ± {cv['desvio_cv']:.3f}")

    comparacao = pd.DataFrame(linhas)
    nome_melhor = comparacao.loc[comparacao["f1_macro_cv"].idxmax(), "modelo"]
    print(f"\nEscolhido pela validação cruzada: {nome_melhor}")

    modelo_final = candidatos()[nome_melhor]().fit(X_treino, y_treino)
    previsto = modelo_final.predict(X_teste)
    por_classe = avaliacao.relatorio_por_classe(y_teste, previsto)
    final = avaliacao.resumo(y_teste, previsto)

    print("\n=== TESTE (30%, nunca visto no treino) ===")
    print(por_classe.to_string())
    print(f"Acurácia: {final['acuracia']:.3f} | F1 macro: {final['f1_macro']:.3f}")

    erros = pd.DataFrame({"relato": X_teste, "real": y_teste, "previsto": previsto})
    erros = erros[erros["real"] != erros["previsto"]]

    if gerar_arquivos:
        avaliacao.RESULTADOS.mkdir(parents=True, exist_ok=True)
        comparacao.to_csv(avaliacao.RESULTADOS / "comparacao_relatos.csv", index=False)
        por_classe.to_csv(avaliacao.RESULTADOS / "metricas_relatos_por_classe.csv")
        erros.to_csv(avaliacao.RESULTADOS / "erros_relatos.csv", index=False)
        avaliacao.figura_matriz_confusao(
            y_teste, previsto, f"Relatos: {nome_melhor}", "matriz_confusao_relatos.png")

    return {"comparacao": comparacao, "melhor": nome_melhor, "modelo": modelo_final,
            "por_classe": por_classe, "final": final, "erros": erros}


if __name__ == "__main__":
    executar()
