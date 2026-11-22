"""Fase 3 — treina os modelos escolhidos na Fase 2 e grava os artefatos em model/.

Arquivos gerados:
- modelo_sensores.json   XGBoost, no formato próprio da biblioteca (save_model)
- modelo_relatos.joblib  pipeline completo do texto (TF-IDF + classificador)
- metadados.json         ordem das classes, colunas de entrada, faixas válidas e métricas

O modelo salvo é exatamente o que foi medido no teste da Fase 2 (treinado nos
mesmos 70%), então as métricas registradas valem para ele.

Executar: python -m services.salvar_modelos
"""

from datetime import datetime
import json
from pathlib import Path

import joblib
import sklearn
import xgboost

from services.limpeza_sensores import CLASSES, FAIXAS


RAIZ = Path(__file__).resolve().parents[1]
PASTA_MODELO = RAIZ / "model"

ARQUIVO_SENSORES = "modelo_sensores.json"
ARQUIVO_RELATOS = "modelo_relatos.joblib"
ARQUIVO_METADADOS = "metadados.json"


def salvar(
    pasta: Path,
    modelo_sensores,
    colunas_sensores: list[str],
    modelo_relatos,
    metricas: dict | None = None,
    nomes_modelos: dict | None = None,
) -> list[Path]:
    """Grava os três artefatos na pasta indicada e devolve os caminhos."""
    pasta = Path(pasta)
    pasta.mkdir(parents=True, exist_ok=True)

    # O XGBoost tem formato próprio em JSON: portável e legível.
    modelo_sensores.save_model(str(pasta / ARQUIVO_SENSORES))

    # O pipeline de texto guarda o vocabulário do TF-IDF junto com o modelo,
    # então a previsão usa exatamente o vocabulário aprendido no treino.
    joblib.dump(modelo_relatos, pasta / ARQUIVO_RELATOS)

    metadados = {
        "projeto": "ManutenIA",
        "gerado_em": datetime.now().isoformat(timespec="seconds"),
        "classes": CLASSES,
        "colunas_sensores": colunas_sensores,
        "faixas_validas": {k: list(v) for k, v in FAIXAS.items()},
        "modelos": nomes_modelos or {},
        "metricas_teste": metricas or {},
        "versoes": {"xgboost": xgboost.__version__, "scikit-learn": sklearn.__version__},
    }
    (pasta / ARQUIVO_METADADOS).write_text(
        json.dumps(metadados, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    return [pasta / ARQUIVO_SENSORES, pasta / ARQUIVO_RELATOS, pasta / ARQUIVO_METADADOS]


def main() -> None:
    # Importados aqui para que a simples importação deste módulo não treine nada.
    from services import treinamento_relatos, treinamento_sensores

    print("Treinando o modelo de sensores (inclui a validação cruzada)...")
    sensores = treinamento_sensores.executar(gerar_arquivos=False)
    print("\nTreinando o modelo de texto...")
    relatos = treinamento_relatos.executar(gerar_arquivos=False)

    caminhos = salvar(
        PASTA_MODELO,
        modelo_sensores=sensores["modelo"],
        colunas_sensores=sensores["melhor"].colunas,
        modelo_relatos=relatos["modelo"],
        metricas={"sensores": sensores["final"], "relatos": relatos["final"]},
        nomes_modelos={"sensores": sensores["melhor"].nome, "relatos": relatos["melhor"]},
    )
    print("\nArquivos salvos em model/:")
    for caminho in caminhos:
        print(f"- {caminho.name} ({caminho.stat().st_size / 1024:.0f} KB)")


if __name__ == "__main__":
    main()
