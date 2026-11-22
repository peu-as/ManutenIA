"""Fase 1 — limpeza reproduzível dos relatos de manutenção (texto).

Baseado em services/limpeza_dados.py do SaudeIA. Os relatos são fictícios,
escritos pela equipe, e usam as mesmas classes dos dados de sensores.
"""

from pathlib import Path
import re
import unicodedata

import pandas as pd

from services.limpeza_sensores import CLASSES


RAIZ = Path(__file__).resolve().parents[1]
ORIGEM = RAIZ / "dados" / "brutos" / "relatos_manutencao.csv"
DESTINO = RAIZ / "dados" / "processados" / "relatos_limpo.csv"


def normalizar_texto(valor: str) -> str:
    """Padroniza caixa, acentos, pontuação e espaços."""
    texto = unicodedata.normalize("NFKD", str(valor))
    texto = "".join(c for c in texto if not unicodedata.combining(c))
    texto = texto.lower().strip()
    texto = re.sub(r"[^a-z0-9\s]", " ", texto)
    return re.sub(r"\s+", " ", texto).strip()


def normalizar_rotulo(valor: str) -> str:
    """Transforma o rótulo em identificador padronizado.

    "Desgaste da Ferramenta" vira "desgaste_ferramenta"; preposições soltas
    ("da", "de", "do") são retiradas para casar com os nomes das classes.
    """
    palavras = [p for p in normalizar_texto(valor).split() if p not in {"da", "de", "do"}]
    return "_".join(palavras)


def preparar_dados(origem: Path = ORIGEM) -> tuple[pd.DataFrame, dict]:
    """Lê, valida, limpa e retorna os relatos e os indicadores de qualidade."""
    if not origem.is_file():
        raise FileNotFoundError(f"Arquivo não encontrado: {origem}")

    bruto = pd.read_csv(origem, encoding="utf-8")
    faltantes = {"relato", "tipo_falha"} - set(bruto.columns)
    if faltantes:
        raise ValueError(f"Colunas ausentes: {sorted(faltantes)}")

    dados = bruto[["relato", "tipo_falha"]].copy()
    total_inicial = len(dados)

    # 1) Ausentes e textos vazios.
    dados = dados.dropna(subset=["relato", "tipo_falha"])
    dados["relato"] = dados["relato"].map(normalizar_texto)
    dados["tipo_falha"] = dados["tipo_falha"].map(normalizar_rotulo)
    dados = dados[(dados["relato"] != "") & (dados["tipo_falha"] != "")]
    removidos_vazios = total_inicial - len(dados)

    # 2) Rótulos fora da lista de classes do projeto.
    validos = dados["tipo_falha"].isin(CLASSES)
    rotulo_invalido = int((~validos).sum())
    dados = dados[validos]

    # 3) Mesmo texto com rótulos diferentes: ambíguo, sai do conjunto.
    rotulos_por_texto = dados.groupby("relato")["tipo_falha"].nunique()
    conflitantes = rotulos_por_texto[rotulos_por_texto > 1].index
    removidos_conflito = int(dados["relato"].isin(conflitantes).sum())
    dados = dados[~dados["relato"].isin(conflitantes)]

    # 4) Duplicatas exatas: iriam parar no treino e no teste ao mesmo tempo.
    antes = len(dados)
    dados = dados.drop_duplicates().reset_index(drop=True)

    indicadores = {
        "registros_brutos": total_inicial,
        "removidos_ausentes_ou_vazios": removidos_vazios,
        "removidos_rotulo_invalido": rotulo_invalido,
        "removidos_rotulos_conflitantes": removidos_conflito,
        "duplicatas_removidas": antes - len(dados),
        "registros_finais": len(dados),
        "classes": dados["tipo_falha"].nunique(),
    }
    return dados, indicadores


def main() -> None:
    dados, indicadores = preparar_dados()
    DESTINO.parent.mkdir(parents=True, exist_ok=True)
    dados.to_csv(DESTINO, index=False, encoding="utf-8")

    print("=== RELATÓRIO DE QUALIDADE — RELATOS DE MANUTENÇÃO ===")
    for nome, valor in indicadores.items():
        print(f"{nome}: {valor}")
    print("\nDistribuição das classes:")
    print(dados["tipo_falha"].value_counts().to_string())
    print(f"\nArquivo gerado: {DESTINO}")


if __name__ == "__main__":
    main()
