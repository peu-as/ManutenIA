"""Testes da Fase 3: salvar, carregar e prever.

Os modelos são treinados rapidamente numa pasta temporária, então os testes
não dependem dos arquivos em model/ nem os sobrescrevem.
"""

import pytest

from services import salvar_modelos, treinamento_relatos, treinamento_sensores
from services.limpeza_sensores import CLASSES
from services.previsao import EntradaInvalida, ManutenIA


LEITURA_NORMAL = {"qualidade": "M", "temp_ar_k": 300.1, "temp_processo_k": 310.2,
                  "rotacao_rpm": 1500, "torque_nm": 40, "desgaste_min": 50}


@pytest.fixture(scope="module")
def pasta_modelo(tmp_path_factory):
    pasta = tmp_path_factory.mktemp("model")
    X, y = treinamento_sensores.carregar_dados()
    amostra = X.sample(3000, random_state=0)
    candidato = treinamento_sensores.candidatos()[-1]
    modelo_s = candidato.treinar(amostra, y.loc[amostra.index])

    textos, rotulos = treinamento_relatos.carregar_dados()
    modelo_r = treinamento_relatos.candidatos()["TF-IDF + Regressão logística"]().fit(textos, rotulos)

    salvar_modelos.salvar(pasta, modelo_s, candidato.colunas, modelo_r)
    return pasta


@pytest.fixture(scope="module")
def ia(pasta_modelo):
    return ManutenIA(pasta_modelo)


def test_tres_arquivos_salvos(pasta_modelo):
    for nome in ["modelo_sensores.json", "modelo_relatos.joblib", "metadados.json"]:
        assert (pasta_modelo / nome).is_file()


def test_modelo_ausente(tmp_path):
    with pytest.raises(FileNotFoundError, match="salvar_modelos"):
        ManutenIA(tmp_path)


def test_previsao_sensores_formato(ia):
    r = ia.prever_sensores(LEITURA_NORMAL)
    assert r["classe"] in CLASSES
    assert 0 <= r["confianca"] <= 1
    assert sum(r["probabilidades"].values()) == pytest.approx(1, abs=1e-3)
    assert r["acao_sugerida"]


def test_aceita_virgula_decimal_e_qualidade_minuscula(ia):
    leitura = {**LEITURA_NORMAL, "temp_ar_k": "300,1", "qualidade": "m"}
    assert ia.prever_sensores(leitura)["classe"] in CLASSES


@pytest.mark.parametrize("campo, valor", [
    ("torque_nm", -5),          # fora da faixa física
    ("rotacao_rpm", "rapido"),  # não numérico
    ("qualidade", "X"),         # categoria inválida
    ("desgaste_min", None),     # ausente
])
def test_sensores_entrada_invalida(ia, campo, valor):
    with pytest.raises(EntradaInvalida):
        ia.prever_sensores({**LEITURA_NORMAL, campo: valor})


def test_processo_mais_frio_que_o_ar_e_recusado(ia):
    with pytest.raises(EntradaInvalida):
        ia.prever_sensores({**LEITURA_NORMAL, "temp_processo_k": 295.0})


def test_previsao_relato(ia):
    r = ia.prever_relato("Alarme de temperatura, fluido de refrigeração quente")
    assert r["classe"] in CLASSES
    assert list(r["probabilidades"]) == CLASSES


def test_relato_com_e_sem_acento_da_o_mesmo_resultado(ia):
    a = ia.prever_relato("rotação caiu e o motor desarmou")
    b = ia.prever_relato("ROTACAO caiu e o motor desarmou!")
    assert a["probabilidades"] == b["probabilidades"]


@pytest.mark.parametrize("texto", ["", "   ", "!!!", None, "x" * 501])
def test_relato_invalido(ia, texto):
    with pytest.raises(EntradaInvalida):
        ia.prever_relato(texto)
