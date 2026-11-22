"""Fase 1 — análise exploratória: gera as figuras usadas no relatório.

Executar depois da limpeza:
    python -m services.limpeza_sensores
    python -m services.limpeza_relatos
    python -m services.analise_exploratoria
"""

from pathlib import Path

import matplotlib

matplotlib.use("Agg")  # gera arquivos PNG sem abrir janelas
import matplotlib.pyplot as plt
import pandas as pd

from services.limpeza_sensores import CLASSES, DESTINO as SENSORES_CSV, SENSORES
from services.limpeza_relatos import DESTINO as RELATOS_CSV


RAIZ = Path(__file__).resolve().parents[1]
FIGURAS = RAIZ / "relatorio" / "figuras"

NOMES = {
    "temp_ar_k": "Temperatura do ar (K)",
    "temp_processo_k": "Temperatura do processo (K)",
    "rotacao_rpm": "Rotação (rpm)",
    "torque_nm": "Torque (N·m)",
    "desgaste_min": "Desgaste da ferramenta (min)",
}


def carregar(caminho: Path) -> pd.DataFrame:
    if not caminho.is_file():
        raise FileNotFoundError(
            f"{caminho} não existe. Rode antes os módulos de limpeza."
        )
    return pd.read_csv(caminho, encoding="utf-8")


def grafico_classes(dados: pd.DataFrame, coluna: str, titulo: str, arquivo: str) -> Path:
    contagem = dados[coluna].value_counts().reindex(CLASSES, fill_value=0)
    fig, ax = plt.subplots(figsize=(7, 3.6))
    barras = ax.barh(contagem.index[::-1], contagem.values[::-1], color="#4C78A8")
    ax.bar_label(barras, padding=3)
    ax.set_title(titulo)
    ax.set_xlabel("Registros")
    ax.spines[["top", "right"]].set_visible(False)
    fig.tight_layout()
    destino = FIGURAS / arquivo
    fig.savefig(destino, dpi=150)
    plt.close(fig)
    return destino


def grafico_sensores_por_classe(dados: pd.DataFrame) -> Path:
    """Boxplot de cada sensor por tipo de falha: mostra o que separa as classes."""
    fig, eixos = plt.subplots(len(SENSORES), 1, figsize=(8, 2.2 * len(SENSORES)))
    for ax, sensor in zip(eixos, SENSORES):
        grupos = [dados.loc[dados["tipo_falha"] == c, sensor] for c in CLASSES]
        ax.boxplot(grupos, orientation="horizontal", tick_labels=CLASSES, showfliers=False)
        ax.set_title(NOMES[sensor], fontsize=10, loc="left")
        ax.spines[["top", "right"]].set_visible(False)
    fig.tight_layout()
    destino = FIGURAS / "sensores_por_classe.png"
    fig.savefig(destino, dpi=150)
    plt.close(fig)
    return destino


def grafico_torque_rotacao(dados: pd.DataFrame) -> Path:
    """Torque x rotação: a falha de potência aparece nas duas pontas da curva."""
    fig, ax = plt.subplots(figsize=(7, 4.5))
    normais = dados[dados["tipo_falha"] == "sem_falha"]
    ax.scatter(normais["rotacao_rpm"], normais["torque_nm"], s=4, c="#BBBBBB", label="sem_falha")
    for classe in CLASSES[1:]:
        parte = dados[dados["tipo_falha"] == classe]
        ax.scatter(parte["rotacao_rpm"], parte["torque_nm"], s=14, label=classe)
    ax.set_xlabel(NOMES["rotacao_rpm"])
    ax.set_ylabel(NOMES["torque_nm"])
    ax.legend(fontsize=8, markerscale=1.5)
    ax.spines[["top", "right"]].set_visible(False)
    fig.tight_layout()
    destino = FIGURAS / "torque_x_rotacao.png"
    fig.savefig(destino, dpi=150)
    plt.close(fig)
    return destino


def main() -> None:
    FIGURAS.mkdir(parents=True, exist_ok=True)
    sensores = carregar(SENSORES_CSV)
    relatos = carregar(RELATOS_CSV)

    print("=== RESUMO DOS SENSORES ===")
    print(sensores[SENSORES].describe().round(1).to_string())
    proporcao = (sensores["tipo_falha"] != "sem_falha").mean()
    print(f"\nProporção de falhas: {proporcao:.1%}")

    gerados = [
        grafico_classes(sensores, "tipo_falha", "Sensores: registros por tipo de falha", "classes_sensores.png"),
        grafico_classes(relatos, "tipo_falha", "Relatos: registros por tipo de falha", "classes_relatos.png"),
        grafico_sensores_por_classe(sensores),
        grafico_torque_rotacao(sensores),
    ]
    print("\nFiguras geradas:")
    for caminho in gerados:
        print(f"  {caminho.relative_to(RAIZ)}")


if __name__ == "__main__":
    main()
