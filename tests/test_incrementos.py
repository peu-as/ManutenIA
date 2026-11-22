"""Testes da Fase 5: previsão combinada, previsão em lote e página de métricas."""

import io

import pandas as pd
import pytest

import main_api
from services.limpeza_sensores import CLASSES
from services.previsao import EntradaInvalida
from tests.test_api import cliente  # noqa: F401  (fixture reaproveitada)
from tests.test_previsao import LEITURA_NORMAL, ia, pasta_modelo  # noqa: F401


# ---------- previsão combinada ----------

def test_combinado_e_media_ponderada(ia):  # noqa: F811
    texto = "alarme de temperatura e fluido quente"
    s = ia.prever_sensores(LEITURA_NORMAL)
    r = ia.prever_relato(texto)
    c = ia.prever_combinado(LEITURA_NORMAL, texto, peso_sensores=0.6)
    for classe in CLASSES:
        esperado = 0.6 * s["probabilidades"][classe] + 0.4 * r["probabilidades"][classe]
        assert c["probabilidades"][classe] == pytest.approx(esperado, abs=1e-3)
    assert c["sensores"]["classe"] == s["classe"] and c["relato"]["classe"] == r["classe"]
    assert c["concordam"] == (s["classe"] == r["classe"])


def test_combinado_exige_as_duas_entradas(ia):  # noqa: F811
    with pytest.raises(EntradaInvalida):
        ia.prever_combinado(LEITURA_NORMAL, "")
    with pytest.raises(EntradaInvalida):
        ia.prever_combinado({**LEITURA_NORMAL, "torque_nm": ""}, "motor quente")


def test_formulario_combinado(cliente):  # noqa: F811
    pagina = cliente.post("/prever/combinado", data={**LEITURA_NORMAL, "relato": "motor quente e alarme térmico"})
    assert "Resultado combinado" in pagina.text
    assert "Sensores:" in pagina.text and "Relato:" in pagina.text


# ---------- previsão em lote ----------

def test_lote_marca_linha_invalida_sem_parar(ia):  # noqa: F811
    tabela = pd.DataFrame([LEITURA_NORMAL, {**LEITURA_NORMAL, "torque_nm": -1}])
    saida = ia.prever_lote(tabela)
    assert saida.loc[0, "falha_prevista"] in CLASSES and saida.loc[0, "erro"] == ""
    assert saida.loc[1, "falha_prevista"] == "" and "faixa" in saida.loc[1, "erro"]


def test_lote_sem_colunas_obrigatorias(ia):  # noqa: F811
    with pytest.raises(EntradaInvalida, match="Faltando"):
        ia.prever_lote(pd.DataFrame({"torque_nm": [40]}))


def test_rota_lote_devolve_csv(cliente):  # noqa: F811
    exemplo = main_api.EXEMPLO_LOTE.read_bytes()
    r = cliente.post("/prever/lote", files={"arquivo": ("lote.csv", exemplo, "text/csv")})
    assert r.status_code == 200
    assert "attachment" in r.headers["content-disposition"]
    resultado = pd.read_csv(io.BytesIO(r.content), sep=";", decimal=",", encoding="utf-8-sig")
    assert len(resultado) == 11
    assert {"maquina", "falha_prevista", "confianca", "erro"} <= set(resultado.columns)
    assert resultado["erro"].notna().sum() == 1  # a linha com torque negativo


def test_rota_lote_aceita_ponto_e_virgula(cliente):  # noqa: F811
    csv_excel = pd.DataFrame([LEITURA_NORMAL]).to_csv(index=False, sep=";")
    r = cliente.post("/prever/lote", files={"arquivo": ("excel.csv", csv_excel.encode(), "text/csv")})
    assert r.status_code == 200


def test_rota_lote_arquivo_invalido_mostra_erro(cliente):  # noqa: F811
    pagina = cliente.post("/prever/lote", files={"arquivo": ("x.csv", b"a,b\n1,2\n", "text/csv")})
    assert "Lote:" in pagina.text and "colunas" in pagina.text


def test_exemplo_lote_para_download(cliente):  # noqa: F811
    r = cliente.get("/exemplo_lote.csv")
    assert r.status_code == 200 and "qualidade" in r.text


# ---------- métricas ----------

def test_pagina_metricas(cliente):  # noqa: F811
    cliente.post("/prever/sensores", data=LEITURA_NORMAL)
    pagina = cliente.get("/metricas")
    assert pagina.status_code == 200
    assert "Modelo de sensores" in pagina.text and "Uso do sistema" in pagina.text
    assert "escolhido" in pagina.text
