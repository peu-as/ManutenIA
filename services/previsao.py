"""Fase 3 — carrega os modelos salvos e faz previsões, sem treinar de novo.

Executar: python -m services.previsao
"""

import json
from pathlib import Path

import joblib
import pandas as pd
import xgboost as xgb

from services.caracteristicas import criar_caracteristicas
from services.limpeza_relatos import normalizar_texto
from services.salvar_modelos import (
    ARQUIVO_METADADOS,
    ARQUIVO_RELATOS,
    ARQUIVO_SENSORES,
    PASTA_MODELO,
)


TAMANHO_MAXIMO_RELATO = 500
MAX_LINHAS_LOTE = 5000
# Peso dos sensores na previsão combinada (o relato fica com o restante).
PESO_SENSORES = 0.6

NOMES_LEGIVEIS = {
    "sem_falha": "Sem falha",
    "desgaste_ferramenta": "Desgaste da ferramenta",
    "dissipacao_calor": "Falha de dissipação de calor",
    "falha_potencia": "Falha de potência",
    "sobrecarga": "Sobrecarga (esforço excessivo)",
}

# Ações de manutenção sugeridas para cada classe (texto de apoio, não ordem de serviço).
ACOES = {
    "sem_falha": "Manter o plano de manutenção preventiva.",
    "desgaste_ferramenta": "Inspecionar e trocar a ferramenta; revisar o limite de vida útil (~200 min).",
    "dissipacao_calor": "Verificar refrigeração, ventilação e filtros; evitar longos períodos em rotação baixa.",
    "falha_potencia": "Revisar parâmetros de corte e o acionamento; manter a potência na faixa nominal do motor.",
    "sobrecarga": "Reduzir avanço ou profundidade de corte e trocar a ferramenta se estiver gasta.",
}

CAMPOS_SENSORES = {
    "qualidade": "qualidade do produto (L, M ou H)",
    "temp_ar_k": "temperatura do ar (K)",
    "temp_processo_k": "temperatura do processo (K)",
    "rotacao_rpm": "rotação (rpm)",
    "torque_nm": "torque (N·m)",
    "desgaste_min": "desgaste da ferramenta (min)",
}


class EntradaInvalida(ValueError):
    """Erro de validação com mensagem pronta para mostrar ao usuário."""


class ManutenIA:
    """Reúne os dois modelos salvos e expõe as previsões."""

    def __init__(self, pasta_modelo: Path | str = PASTA_MODELO):
        pasta = Path(pasta_modelo)
        arquivos = [pasta / ARQUIVO_SENSORES, pasta / ARQUIVO_RELATOS, pasta / ARQUIVO_METADADOS]
        faltantes = [a.name for a in arquivos if not a.is_file()]
        if faltantes:
            raise FileNotFoundError(
                "Arquivos do modelo ausentes: " + ", ".join(faltantes)
                + ". Execute: python -m services.salvar_modelos"
            )

        self.metadados = json.loads(arquivos[2].read_text(encoding="utf-8"))
        self.classes: list[str] = self.metadados["classes"]
        self.colunas: list[str] = self.metadados["colunas_sensores"]
        self.faixas: dict = self.metadados["faixas_validas"]

        self.modelo_sensores = xgb.XGBClassifier()
        self.modelo_sensores.load_model(str(arquivos[0]))
        # Atenção: só carregue arquivos .joblib gerados por vocês mesmos.
        self.modelo_relatos = joblib.load(arquivos[1])

    # ---------- validação ----------

    def validar_sensores(self, leitura: dict) -> dict:
        """Confere presença, tipo e faixa física de cada campo."""
        if not isinstance(leitura, dict):
            raise EntradaInvalida("A leitura deve ser um conjunto de campos (dicionário).")
        faltando = [nome for campo, nome in CAMPOS_SENSORES.items() if leitura.get(campo) in (None, "")]
        if faltando:
            raise EntradaInvalida("Campos obrigatórios ausentes: " + ", ".join(faltando) + ".")

        limpa = {"qualidade": str(leitura["qualidade"]).strip().upper()}
        if limpa["qualidade"] not in {"L", "M", "H"}:
            raise EntradaInvalida("A qualidade do produto deve ser L, M ou H.")

        for campo, (minimo, maximo) in self.faixas.items():
            try:
                valor = float(str(leitura[campo]).replace(",", "."))
            except ValueError:
                raise EntradaInvalida(f"Valor não numérico em {CAMPOS_SENSORES[campo]}.") from None
            if not minimo <= valor <= maximo:
                raise EntradaInvalida(
                    f"{CAMPOS_SENSORES[campo][0].upper() + CAMPOS_SENSORES[campo][1:]} fora da faixa física ({minimo:g} a {maximo:g})."
                )
            limpa[campo] = valor

        if limpa["temp_processo_k"] < limpa["temp_ar_k"]:
            raise EntradaInvalida("A temperatura do processo não pode ser menor que a do ar.")
        return limpa

    @staticmethod
    def validar_relato(texto) -> str:
        if not isinstance(texto, str) or not texto.strip():
            raise EntradaInvalida("Escreva o relato do problema.")
        texto = texto.strip()
        if len(texto) > TAMANHO_MAXIMO_RELATO:
            raise EntradaInvalida(f"O relato deve ter no máximo {TAMANHO_MAXIMO_RELATO} caracteres.")
        return texto

    # ---------- previsão ----------

    def _resposta(self, probabilidades) -> dict:
        por_classe = {c: round(float(p), 4) for c, p in zip(self.classes, probabilidades)}
        classe = max(por_classe, key=por_classe.get)
        return {
            "classe": classe,
            "nome": NOMES_LEGIVEIS.get(classe, classe),
            "confianca": por_classe[classe],
            "probabilidades": por_classe,
            "acao_sugerida": ACOES.get(classe, ""),
        }

    def prever_sensores(self, leitura: dict) -> dict:
        """Classifica uma leitura dos sensores. Usa as mesmas características do treino."""
        limpa = self.validar_sensores(leitura)
        X = criar_caracteristicas(pd.DataFrame([limpa]))[self.colunas]
        return self._resposta(self.modelo_sensores.predict_proba(X)[0])

    def prever_relato(self, texto: str) -> dict:
        """Classifica um relato. O pipeline usa transform() no TF-IDF, nunca fit()."""
        texto = self.validar_relato(texto)
        # Mesma limpeza do treino (sem acentos, minúsculas); senão "rotação"
        # não casaria com "rotacao" do vocabulário aprendido.
        normalizado = normalizar_texto(texto)
        if not normalizado:
            raise EntradaInvalida("O relato precisa ter ao menos uma palavra.")
        probabilidades = self.modelo_relatos.predict_proba(pd.Series([normalizado]))[0]
        # Garante a ordem de self.classes, independente da ordem interna do modelo.
        ordem = list(self.modelo_relatos.classes_)
        return self._resposta([probabilidades[ordem.index(c)] for c in self.classes])


    def prever_combinado(self, leitura: dict, texto: str, peso_sensores: float = PESO_SENSORES) -> dict:
        """Junta as duas fontes de evidência numa média ponderada das probabilidades.

        Cada modelo "vota" com a sua distribuição de probabilidades; o peso maior
        dos sensores reflete o desempenho melhor deles na Fase 2. Quando as duas
        fontes concordam, a confiança sobe; quando discordam, ela cai e a tela
        mostra os dois resultados para o técnico decidir.
        """
        sensores = self.prever_sensores(leitura)
        relato = self.prever_relato(texto)
        mistura = [
            peso_sensores * sensores["probabilidades"][c] + (1 - peso_sensores) * relato["probabilidades"][c]
            for c in self.classes
        ]
        resposta = self._resposta(mistura)
        resposta["sensores"] = {k: sensores[k] for k in ("classe", "nome", "confianca")}
        resposta["relato"] = {k: relato[k] for k in ("classe", "nome", "confianca")}
        resposta["concordam"] = sensores["classe"] == relato["classe"]
        return resposta

    def prever_lote(self, tabela: pd.DataFrame) -> pd.DataFrame:
        """Classifica várias leituras de uma vez (uma por linha do CSV).

        Linhas inválidas não interrompem o lote: recebem a mensagem na coluna "erro".
        """
        faltando = [c for c in CAMPOS_SENSORES if c not in tabela.columns]
        if faltando:
            raise EntradaInvalida("O CSV precisa das colunas: " + ", ".join(CAMPOS_SENSORES) + ". Faltando: "
                                  + ", ".join(faltando) + ".")
        if len(tabela) == 0:
            raise EntradaInvalida("O CSV não tem nenhuma linha de dados.")
        if len(tabela) > MAX_LINHAS_LOTE:
            raise EntradaInvalida(f"O lote pode ter no máximo {MAX_LINHAS_LOTE} linhas.")

        saida = tabela.copy()
        classes, confiancas, acoes, erros = [], [], [], []
        for _, linha in tabela.iterrows():
            try:
                r = self.prever_sensores({c: (None if pd.isna(linha[c]) else linha[c]) for c in CAMPOS_SENSORES})
                classes.append(r["classe"]); confiancas.append(r["confianca"]); acoes.append(r["acao_sugerida"]); erros.append("")
            except EntradaInvalida as erro:
                classes.append(""); confiancas.append(None); acoes.append(""); erros.append(str(erro))
        saida["falha_prevista"] = classes
        saida["confianca"] = confiancas
        saida["acao_sugerida"] = acoes
        saida["erro"] = erros
        return saida

def main() -> None:
    ia = ManutenIA()
    exemplos = [
        ("Operação normal", {"qualidade": "M", "temp_ar_k": 300.1, "temp_processo_k": 310.2,
                             "rotacao_rpm": 1500, "torque_nm": 40, "desgaste_min": 50}),
        ("Rotação baixa, pouca diferença de temperatura", {"qualidade": "L", "temp_ar_k": 302.8,
                             "temp_processo_k": 311.0, "rotacao_rpm": 1300, "torque_nm": 55, "desgaste_min": 80}),
        ("Ferramenta gasta e torque alto", {"qualidade": "L", "temp_ar_k": 299.0, "temp_processo_k": 309.5,
                             "rotacao_rpm": 1350, "torque_nm": 60, "desgaste_min": 220}),
        ("Rotação muito alta", {"qualidade": "M", "temp_ar_k": 300.0, "temp_processo_k": 310.0,
                             "rotacao_rpm": 2800, "torque_nm": 5, "desgaste_min": 30}),
    ]
    print("=== PREVISÕES PELOS SENSORES ===")
    for titulo, leitura in exemplos:
        r = ia.prever_sensores(leitura)
        print(f"{titulo:48s} -> {r['nome']} ({r['confianca']:.0%})")

    print("\n=== PREVISÕES PELO RELATO ===")
    for texto in ["o motor desarmou quando aumentei a rotação",
                  "peça com rebarba e acabamento ruim",
                  "alarme de temperatura com o fluido quente"]:
        r = ia.prever_relato(texto)
        print(f"{texto:48s} -> {r['nome']} ({r['confianca']:.0%})")

    print("\nA confiança é do classificador, não uma probabilidade real de falha.")


if __name__ == "__main__":
    main()
