"""Testes da Fase 4: rotas da aplicação web e da API JSON.

Usa modelos treinados rapidamente numa pasta temporária e um histórico
temporário, sem tocar em model/ nem em historico.csv.
"""

import pytest
from fastapi.testclient import TestClient

import main_api
from services.limpeza_sensores import CLASSES
from services.previsao import ManutenIA
from tests.test_previsao import LEITURA_NORMAL, pasta_modelo  # noqa: F401  (fixture reaproveitada)


@pytest.fixture()
def cliente(pasta_modelo, tmp_path, monkeypatch):  # noqa: F811
    original = main_api.app.state.ia
    main_api.app.state.ia = ManutenIA(pasta_modelo)
    monkeypatch.setattr(main_api, "HISTORICO", tmp_path / "historico.csv")
    yield TestClient(main_api.app)
    main_api.app.state.ia = original


def test_pagina_inicial(cliente):
    r = cliente.get("/")
    assert r.status_code == 200
    assert "Leitura dos sensores" in r.text and "Relato do operador" in r.text


def test_saude(cliente):
    assert cliente.get("/api/saude").json() == {"status": "ok", "modelos_carregados": True}


def test_api_sensores(cliente):
    r = cliente.post("/api/prever/sensores", json=LEITURA_NORMAL)
    assert r.status_code == 200
    corpo = r.json()
    assert corpo["classe"] in CLASSES and 0 <= corpo["confianca"] <= 1


def test_api_sensores_fora_da_faixa(cliente):
    r = cliente.post("/api/prever/sensores", json={**LEITURA_NORMAL, "torque_nm": -5})
    assert r.status_code == 422
    assert "faixa" in r.json()["detail"]


def test_api_sensores_campo_faltando(cliente):
    leitura = {k: v for k, v in LEITURA_NORMAL.items() if k != "rotacao_rpm"}
    assert cliente.post("/api/prever/sensores", json=leitura).status_code == 422


def test_api_relato(cliente):
    r = cliente.post("/api/prever/relato", json={"texto": "alarme de temperatura e fluido quente"})
    assert r.status_code == 200
    assert r.json()["classe"] in CLASSES


@pytest.mark.parametrize("texto", ["", "x" * 501])
def test_api_relato_invalido(cliente, texto):
    assert cliente.post("/api/prever/relato", json={"texto": texto}).status_code == 422


def test_formulario_sensores_usa_post_redirect_get(cliente):
    r = cliente.post("/prever/sensores", data=LEITURA_NORMAL, follow_redirects=False)
    assert r.status_code == 303 and r.headers["location"].startswith("/")
    pagina = cliente.get("/")  # o cookie da sessão traz o resultado
    assert "Confiança do classificador" in pagina.text
    # Mostrado uma vez: recarregar a página não repete o resultado.
    assert "Confiança do classificador" not in cliente.get("/").text


def test_formulario_com_erro_mostra_mensagem(cliente):
    # O cliente segue o redirecionamento sozinho: a página devolvida já é o GET /.
    pagina = cliente.post("/prever/sensores", data={**LEITURA_NORMAL, "torque_nm": "abc"})
    assert "Não foi possível classificar" in pagina.text


def test_formulario_relato_grava_historico(cliente):
    cliente.post("/prever/relato", data={"relato": "o motor desarmou quando aumentei a rotação"})
    assert main_api.HISTORICO.is_file()
    assert "o motor desarmou" in cliente.get("/").text


def test_get_em_rota_de_formulario_redireciona(cliente):
    r = cliente.get("/prever/sensores", follow_redirects=False)
    assert r.status_code == 303


def test_sem_modelo_api_responde_503(cliente):
    main_api.app.state.ia = None  # a fixture restaura o original no fim
    assert cliente.post("/api/prever/relato", json={"texto": "teste"}).status_code == 503
    assert "salvar_modelos" in cliente.get("/").text
