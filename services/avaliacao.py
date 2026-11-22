"""Fase 2 — funções de avaliação compartilhadas pelos dois modelos."""

from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
from sklearn.metrics import (
    accuracy_score,
    classification_report,
    confusion_matrix,
    f1_score,
)

from services.limpeza_sensores import CLASSES


RAIZ = Path(__file__).resolve().parents[1]
FIGURAS = RAIZ / "relatorio" / "figuras"
RESULTADOS = RAIZ / "relatorio" / "resultados"


def resumo(y_real, y_previsto) -> dict:
    """Métricas principais. F1 macro dá o mesmo peso a todas as classes."""
    falhas = [c for c in CLASSES if c != "sem_falha"]
    return {
        "acuracia": round(accuracy_score(y_real, y_previsto), 4),
        "f1_macro": round(f1_score(y_real, y_previsto, average="macro", labels=CLASSES, zero_division=0), 4),
        "f1_falhas": round(f1_score(y_real, y_previsto, average="macro", labels=falhas, zero_division=0), 4),
    }


def relatorio_por_classe(y_real, y_previsto) -> pd.DataFrame:
    """Precisão, recall e F1 de cada classe, em tabela."""
    texto = classification_report(
        y_real, y_previsto, labels=CLASSES, output_dict=True, zero_division=0
    )
    tabela = pd.DataFrame(texto).T.loc[CLASSES, ["precision", "recall", "f1-score", "support"]]
    tabela.columns = ["precisao", "recall", "f1", "exemplos_no_teste"]
    tabela["exemplos_no_teste"] = tabela["exemplos_no_teste"].astype(int)
    return tabela.round(3)


def figura_matriz_confusao(y_real, y_previsto, titulo: str, arquivo: str) -> Path:
    matriz = confusion_matrix(y_real, y_previsto, labels=CLASSES)
    fig, ax = plt.subplots(figsize=(6.4, 5.2))
    ax.imshow(np.log1p(matriz), cmap="Blues")  # escala log: a classe sem_falha é enorme
    for i in range(len(CLASSES)):
        for j in range(len(CLASSES)):
            cor = "white" if matriz[i, j] > matriz.max() / 4 else "black"
            ax.text(j, i, matriz[i, j], ha="center", va="center", color=cor, fontsize=10)
    ax.set_xticks(range(len(CLASSES)), CLASSES, rotation=35, ha="right")
    ax.set_yticks(range(len(CLASSES)), CLASSES)
    ax.set_xlabel("Classe prevista")
    ax.set_ylabel("Classe real")
    ax.set_title(titulo, fontsize=11)
    fig.tight_layout()
    FIGURAS.mkdir(parents=True, exist_ok=True)
    destino = FIGURAS / arquivo
    fig.savefig(destino, dpi=150)
    plt.close(fig)
    return destino


def figura_importancia(nomes: list[str], importancias, titulo: str, arquivo: str) -> Path:
    serie = pd.Series(importancias, index=nomes).sort_values()
    fig, ax = plt.subplots(figsize=(7, 0.4 * len(serie) + 1))
    ax.barh(serie.index, serie.values, color="#4C78A8")
    ax.set_title(titulo, fontsize=11)
    ax.set_xlabel("Importância (ganho médio no XGBoost)")
    ax.spines[["top", "right"]].set_visible(False)
    fig.tight_layout()
    FIGURAS.mkdir(parents=True, exist_ok=True)
    destino = FIGURAS / arquivo
    fig.savefig(destino, dpi=150)
    plt.close(fig)
    return destino
