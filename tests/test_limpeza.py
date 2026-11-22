"""Testes de qualidade da Fase 1 (sensores e relatos)."""

import pandas as pd
import pytest

from services import limpeza_relatos, limpeza_sensores
from services.limpeza_sensores import CLASSES, SENSORES


# ---------- Sensores (AI4I 2020) ----------

def linha(**valores):
    """Monta uma linha mínima para testar a regra de rótulo."""
    base = {"falha_maquina": 0, "TWF": 0, "HDF": 0, "PWF": 0, "OSF": 0, "RNF": 0}
    base.update(valores)
    return pd.Series(base)


def test_rotulo_sem_falha():
    assert limpeza_sensores.definir_rotulo(linha()) == "sem_falha"


def test_rotulo_prioridade_varios_modos():
    # HDF e PWF juntos: potência tem prioridade.
    assert limpeza_sensores.definir_rotulo(linha(falha_maquina=1, HDF=1, PWF=1)) == "falha_potencia"


def test_rotulo_rnf_sem_falha_vira_sem_falha():
    assert limpeza_sensores.definir_rotulo(linha(RNF=1)) == "sem_falha"


def test_rotulo_falha_sem_modo_e_descartada():
    assert limpeza_sensores.definir_rotulo(linha(falha_maquina=1)) is None


def test_sensores_tratados():
    dados, ind = limpeza_sensores.preparar_dados()
    assert list(dados.columns) == ["qualidade"] + SENSORES + ["tipo_falha"]
    assert not dados.isna().any().any()
    assert set(dados["tipo_falha"]) == set(CLASSES)
    assert set(dados["qualidade"]) <= {"L", "M", "H"}
    assert ind["registros_finais"] == len(dados)
    # Nenhum identificador pode sobrar como característica (evita vazamento).
    assert "id" not in dados.columns and "produto" not in dados.columns


def test_sensores_numeros_do_original():
    # Números conferidos no CSV original da UCI (10.000 linhas).
    dados, ind = limpeza_sensores.preparar_dados()
    assert ind["registros_brutos"] == 10000
    assert ind["linhas_com_varios_modos_resolvidas_por_prioridade"] == 23
    assert ind["rnf_sem_falha_tratadas_como_sem_falha"] == 18
    assert ind["removidos_falha_sem_modo_identificavel"] == 9


def test_sensores_arquivo_ausente(tmp_path):
    with pytest.raises(FileNotFoundError):
        limpeza_sensores.preparar_dados(tmp_path / "nao_existe.csv")


def test_sensores_remove_leitura_impossivel(tmp_path):
    original = pd.read_csv(limpeza_sensores.ORIGEM, encoding="utf-8-sig").head(50)
    original.loc[0, "Torque [Nm]"] = -5  # torque negativo é erro de leitura
    caminho = tmp_path / "amostra.csv"
    original.to_csv(caminho, index=False)
    _, ind = limpeza_sensores.preparar_dados(caminho)
    assert ind["removidos_fora_da_faixa_fisica"] == 1


# ---------- Relatos de manutenção ----------

def test_normalizar_texto():
    assert limpeza_relatos.normalizar_texto("  Vibração,   ALTA! ") == "vibracao alta"


def test_normalizar_rotulo():
    assert limpeza_relatos.normalizar_rotulo("Desgaste da Ferramenta") == "desgaste_ferramenta"
    assert limpeza_relatos.normalizar_rotulo("SOBRECARGA ") == "sobrecarga"


def test_relatos_tratados():
    dados, ind = limpeza_relatos.preparar_dados()
    assert list(dados.columns) == ["relato", "tipo_falha"]
    assert not dados.isna().any().any()
    assert not dados.duplicated().any()
    assert (dados["relato"].str.len() > 0).all()
    assert set(dados["tipo_falha"]) <= set(CLASSES)
    # Nenhum texto pode ter dois rótulos.
    assert (dados.groupby("relato")["tipo_falha"].nunique() == 1).all()
    assert ind["registros_finais"] == len(dados)
