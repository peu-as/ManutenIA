"""Testes da aba Fábrica: páginas, API, base de conhecimento e motor do sistema especialista.

Executar:  python -m pytest tests/test_fabrica.py -v

Os testes não dependem dos modelos treinados: a fresadora (FR-01) é testada com uma IA
falsa, e os históricos são gravados numa pasta temporária (os arquivos reais não mudam).
"""

from collections import Counter
from itertools import combinations

import pytest
from fastapi.testclient import TestClient

import main_api
from main_api import app
from services.equipamentos import EQUIPAMENTOS, SETORES_POR_ID, buscar_equipamento, sem_acentos
from services.previsao import EntradaInvalida
from services.sistema_especialista import NEGACOES, DadosInvalidos, diagnosticar, reconhecer_no_relato

cliente = TestClient(app)
FRESADORA = buscar_equipamento("FR-01")
BOMBA = buscar_equipamento("BB-01")
ESPECIALISTAS = [e for e in EQUIPAMENTOS if not e.ia_ativa]
CASOS = [(e, f) for e in ESPECIALISTAS for f in e.falhas]  # 37 falhas na base atual
NOMES_CASOS = [f"{e.tag}/{f.id}" for e, f in CASOS]


@pytest.fixture
def trocar_ia():
    """Troca a IA do servidor (app.state.ia) durante o teste e devolve a original no fim.

    Não use monkeypatch.setattr(app.state, ...): desde o pytest 9.2, ele restaura o atributo
    pelo __dict__ do objeto, mas o app.state do Starlette guarda os valores num dicionário
    interno. No fim do teste, o pytest apagaria app.state.ia em vez de restaurá-lo, e os
    testes seguintes (inclusive os de tests/test_incrementos.py) quebrariam.
    """
    original = app.state.ia

    def trocar(nova):
        app.state.ia = nova

    yield trocar
    app.state.ia = original


@pytest.fixture(autouse=True)
def historicos_temporarios(tmp_path, monkeypatch):
    """Nenhum teste escreve em historico.csv ou historico_equipamentos.csv do projeto."""
    monkeypatch.setattr(main_api, "HISTORICO", tmp_path / "historico.csv")
    monkeypatch.setattr(main_api, "HISTORICO_EQUIPAMENTOS", tmp_path / "historico_equipamentos.csv")
    return tmp_path


def entrada_completa(e, falha):
    """Todas as evidências típicas da falha (o mesmo que o botão "Simular um caso")."""
    evidencias = e.evidencias(falha)
    variaveis = {ev.ref: ev.estado for ev in evidencias if ev.tipo == "variavel"}
    sintomas = [ev.ref for ev in evidencias if ev.tipo == "sintoma"]
    return variaveis, sintomas


def hipotese(diagnostico, falha_id):
    return next(h for h in diagnostico["hipoteses"] if h["id"] == falha_id)


class IAFalsa:
    """Imita a interface do ManutenIA (services/previsao.py) sem carregar modelos."""

    def validar_sensores(self, valores):
        if not valores.get("qualidade"):
            raise EntradaInvalida("Informe a qualidade (L, M ou H).")
        return {"qualidade": valores["qualidade"], "temp_ar_k": 300.0, "temp_processo_k": 310.0,
                "rotacao_rpm": 1500.0, "torque_nm": 40.0, "desgaste_min": 100.0}

    def _resultado(self, classe="sem_falha"):
        return {"classe": classe, "nome": "Sem falha", "confianca": 0.9,
                "probabilidades": {classe: 0.9}, "acao_sugerida": "Nenhuma ação."}

    def prever_sensores(self, valores):
        self.validar_sensores(valores)
        return self._resultado()

    def prever_relato(self, texto):
        if not texto.strip():
            raise EntradaInvalida("Escreva o relato antes de classificar.")
        return self._resultado()

    def prever_combinado(self, valores, relato):
        return self._resultado()


# ---------- páginas ----------

def test_aba_fabrica_tem_visor_3d_lista_e_um_painel_por_equipamento():
    resposta = cliente.get("/fabrica")
    assert resposta.status_code == 200
    html = resposta.text
    assert 'id="visor-3d"' in html and 'id="dados-cena"' in html
    assert "/static/fabrica3d.js" in html and "/static/fabrica.js" in html
    for e in EQUIPAMENTOS:
        assert f'data-tag="{e.tag}"' in html, e.tag             # lista lateral
        assert f'id="painel-{e.tag}"' in html, e.tag            # menu de diagnóstico
        assert f'href="#painel-{e.tag}"' in html, e.tag         # link da lista (funciona sem JS)


@pytest.mark.parametrize("e", ESPECIALISTAS, ids=lambda e: e.tag)
def test_painel_especialista_pede_as_leituras_e_os_sinais_do_proprio_equipamento(e):
    html = cliente.get("/fabrica").text
    inicio = html.index(f'id="painel-{e.tag}"')
    painel = html[inicio:html.index("</article>", inicio)]
    for v in e.variaveis:
        assert f'name="var-{v.id}"' in painel, v.id
    for s in e.sintomas:
        assert f'value="{s.id}"' in painel, s.id
    assert painel.count("data-simular=") == len(e.falhas)


def test_painel_da_fresadora_usa_o_modelo_treinado_nos_tres_modos():
    html = cliente.get("/fabrica").text
    inicio = html.index('id="painel-FR-01"')
    painel = html[inicio:html.index("</article>", inicio)]
    for modo in ("sensores", "relato", "combinado"):
        assert f'data-modo="{modo}"' in painel


def test_arquivos_do_3d_sao_servidos_localmente():
    for caminho in ("/static/vendor/three/three-manutenia.min.js", "/static/fabrica3d.js",
                    "/static/fabrica.js", "/static/style.css"):
        assert cliente.get(caminho).status_code == 200, caminho


@pytest.mark.parametrize("e", ESPECIALISTAS, ids=lambda e: e.tag)
def test_ficha_tecnica_leva_ao_diagnostico(e):
    resposta = cliente.get(f"/equipamentos/{e.slug}")
    assert resposta.status_code == 200
    assert e.nome in resposta.text
    assert f'href="{e.url_diagnostico}"' in resposta.text
    assert "sistema especialista" in resposta.text


def test_fresadora_abre_o_classificador_existente():
    resposta = cliente.get("/equipamentos/fr-01", follow_redirects=False)
    assert resposta.status_code == 303
    assert resposta.headers["location"] == "/"


def test_tag_inexistente_responde_404():
    resposta = cliente.get("/equipamentos/xx-99")
    assert resposta.status_code == 404
    assert "não encontrado" in resposta.text


def test_pagina_inicial_tem_trilha_para_a_fabrica():
    resposta = cliente.get("/")
    assert resposta.status_code == 200
    assert 'href="/fabrica"' in resposta.text


# ---------- API ----------

def test_api_equipamentos():
    resposta = cliente.get("/api/equipamentos")
    assert resposta.status_code == 200
    dados = {d["tag"]: d for d in resposta.json()}
    assert set(dados) == {e.tag for e in EQUIPAMENTOS}
    assert all(d["url"] and d["url_diagnostico"] for d in dados.values())
    assert dados["FR-01"]["tipo_ia"] == "Modelo treinado"
    assert {dados[e.tag]["tipo_ia"] for e in ESPECIALISTAS} == {"Sistema especialista"}


def test_api_diagnostico_do_especialista_ordena_e_grava_historico(historicos_temporarios):
    bomba = buscar_equipamento("BB-01")
    cavitacao = next(f for f in bomba.falhas if f.id == "cavitacao")
    variaveis, sintomas = entrada_completa(bomba, cavitacao)

    resposta = cliente.post("/api/equipamentos/bb-01/diagnostico",
                            json={"variaveis": variaveis, "sintomas": sintomas})
    assert resposta.status_code == 200
    dados = resposta.json()
    assert dados["tipo"] == "especialista" and dados["equipamento"] == "BB-01"
    assert dados["hipoteses"][0]["id"] == "cavitacao"
    assert dados["hipoteses"][0]["aderencia"] == 1.0
    assert dados["hipoteses"][0]["acoes"]
    assert dados["nota_seguranca"] == bomba.nota_seguranca

    historico = (historicos_temporarios / "historico_equipamentos.csv").read_text(encoding="utf-8")
    assert "BB-01" in historico and "cavitacao" in historico
    situacao = main_api.situacao_equipamentos()["BB-01"]
    assert situacao["estado"] == "alerta" and situacao["texto"] == cavitacao.nome


def test_api_sem_indicios_marca_o_equipamento_como_ok():
    esteira = buscar_equipamento("ET-01")
    todas_normais = {v.id: "normal" for v in esteira.variaveis}
    dados = cliente.post("/api/equipamentos/ET-01/diagnostico", json={"variaveis": todas_normais}).json()
    assert dados["sem_indicios"] is True and dados["hipoteses"] == []
    assert main_api.situacao_equipamentos()["ET-01"]["estado"] == "ok"


@pytest.mark.parametrize("pedido", [
    {"variaveis": {"leitura_que_nao_existe": "acima"}},
    {"variaveis": {BOMBA.variaveis[0].id: "muito_alta"}},
    {"sintomas": ["sinal_que_nao_existe"]},
    {"sintomas_ausentes": ["sinal_que_nao_existe"]},
], ids=["leitura", "estado", "sinal", "sinal_ausente"])
def test_api_rejeita_dados_fora_da_base_de_conhecimento(pedido):
    resposta = cliente.post("/api/equipamentos/BB-01/diagnostico", json=pedido)
    assert resposta.status_code == 422


def test_api_equipamento_inexistente_responde_404():
    assert cliente.post("/api/equipamentos/XX-99/diagnostico", json={}).status_code == 404


def test_api_fresadora_sem_modelo_responde_503(trocar_ia):
    trocar_ia(None)
    resposta = cliente.post("/api/equipamentos/FR-01/diagnostico", json={"modo": "relato", "relato": "ruído"})
    assert resposta.status_code == 503


def test_api_fresadora_usa_o_modelo_treinado(trocar_ia, historicos_temporarios):
    trocar_ia(IAFalsa())
    resposta = cliente.post("/api/equipamentos/FR-01/diagnostico",
                            json={"modo": "sensores", "valores": {"qualidade": "M"}})
    assert resposta.status_code == 200
    dados = resposta.json()
    assert dados["tipo"] == "modelo" and dados["modo"] == "sensores"
    assert dados["resultado"]["classe"] == "sem_falha"
    assert "sensores" in (historicos_temporarios / "historico.csv").read_text(encoding="utf-8")

    invalido = cliente.post("/api/equipamentos/FR-01/diagnostico", json={"modo": "adivinhar"})
    assert invalido.status_code == 422
    sem_qualidade = cliente.post("/api/equipamentos/FR-01/diagnostico", json={"modo": "sensores"})
    assert sem_qualidade.status_code == 422


# ---------- base de conhecimento ----------

@pytest.mark.parametrize("e", ESPECIALISTAS, ids=lambda e: e.tag)
def test_base_de_conhecimento_consistente(e):
    assert e.sintomas and e.variaveis and e.falhas
    for grupo in (e.sintomas, e.variaveis, e.falhas):
        ids = [item.id for item in grupo]
        assert all(ids) and len(set(ids)) == len(ids), ids
    for f in e.falhas:
        assert f.acoes, f"{e.tag}/{f.id} sem ações"
        assert e.evidencias(f), f"{e.tag}/{f.id} sem evidências"  # também valida cada texto
    # duas falhas com as mesmas evidências seriam impossíveis de distinguir
    repetidas = [c for c, n in Counter(frozenset(f.evidencias) for f in e.falhas).items() if n > 1]
    assert not repetidas, repetidas
    for s in e.sintomas:
        assert s.palavras, f"{e.tag}/{s.id} sem palavras-chave"
        for termo in s.palavras:
            assert termo == sem_acentos(termo).lower().strip() and termo, f"{e.tag}/{s.id}: '{termo}'"


def test_fresadora_continua_com_o_modelo_treinado():
    assert FRESADORA.ia_ativa and FRESADORA.rota == "/"
    assert FRESADORA.tipo_ia == "Modelo treinado"
    assert {e.tipo_ia for e in ESPECIALISTAS} == {"Sistema especialista"}


def test_busca_ignora_maiusculas_e_espacos():
    assert buscar_equipamento(" cp-01 ") is buscar_equipamento("CP-01") is not None


def test_cada_equipamento_cabe_no_proprio_setor():
    for e in EQUIPAMENTOS:
        s = SETORES_POR_ID[e.setor]
        assert s.x <= e.x and e.x + e.largura <= s.x + s.largura, f"{e.tag} sai do setor na horizontal"
        assert s.y <= e.y and e.y + e.altura <= s.y + s.altura, f"{e.tag} sai do setor na vertical"


def test_equipamentos_nao_se_sobrepoem_na_planta():
    folga = 8  # mesma margem da área clicável desenhada em volta de cada máquina
    for a, b in combinations(EQUIPAMENTOS, 2):
        separados = (a.x + a.largura + folga <= b.x - folga or b.x + b.largura + folga <= a.x - folga
                     or a.y + a.altura + folga <= b.y - folga or b.y + b.altura + folga <= a.y - folga)
        assert separados, f"{a.tag} e {b.tag} se sobrepõem na planta"


def test_cena_3d_recebe_todos_os_equipamentos():
    cena = main_api.contexto_planta()["cena_js"]
    assert {d["tag"] for d in cena["equipamentos"]} == {e.tag for e in EQUIPAMENTOS}
    for d in cena["equipamentos"]:
        assert {"x", "y", "largura", "altura", "tipo", "setor"} <= set(d), d["tag"]


def test_fichas_completas():
    for e in EQUIPAMENTOS:
        assert e.funcao and e.monitorar and e.falhas, f"{e.tag} está com a ficha incompleta"


# ---------- motor de inferência ----------

@pytest.mark.parametrize("e,falha", CASOS, ids=NOMES_CASOS)
def test_todas_as_evidencias_da_falha_dao_aderencia_1_e_a_colocam_em_primeiro(e, falha):
    variaveis, sintomas = entrada_completa(e, falha)
    d = diagnosticar(e, variaveis, sintomas)
    assert d["hipoteses"][0]["id"] == falha.id
    assert d["hipoteses"][0]["aderencia"] == 1.0
    assert d["hipoteses"][0]["a_verificar"] == []


def test_evidencia_contrariada_reduz_a_aderencia():
    # aderência = max(0, confirmadas − contrariadas) ÷ evidências da falha
    bomba = buscar_equipamento("BB-01")
    cavitacao = next(f for f in bomba.falhas if f.id == "cavitacao")
    variaveis, sintomas = entrada_completa(bomba, cavitacao)
    n = len(bomba.evidencias(cavitacao))
    assert sintomas, "o caso precisa de pelo menos um sinal"

    negado = sintomas[0]
    d = diagnosticar(bomba, variaveis, sintomas[1:], ausentes=[negado])
    h = hipotese(d, "cavitacao")
    assert h["aderencia"] == round((n - 1 - 1) / n, 3)
    assert len(h["contrarias"]) == 1 and len(h["confirmadas"]) == n - 1

    ref, estado = next(iter(variaveis.items()))
    oposto = "abaixo" if estado == "acima" else "acima"
    d = diagnosticar(bomba, {**variaveis, ref: oposto}, sintomas)
    assert hipotese(d, "cavitacao")["aderencia"] == round((n - 1 - 1) / n, 3)


def test_falta_de_evidencia_vira_pergunta_para_confirmar():
    bomba = buscar_equipamento("BB-01")
    cavitacao = next(f for f in bomba.falhas if f.id == "cavitacao")
    variaveis, sintomas = entrada_completa(bomba, cavitacao)
    d = diagnosticar(bomba, {}, sintomas[:1])
    h = hipotese(d, "cavitacao")
    n = len(bomba.evidencias(cavitacao))
    assert h["aderencia"] == round(1 / n, 3)
    assert len(h["a_verificar"]) == n - 1


@pytest.mark.parametrize("e", ESPECIALISTAS, ids=lambda e: e.tag)
def test_sem_evidencias_ou_com_tudo_normal_nao_ha_hipoteses(e):
    assert diagnosticar(e)["sem_indicios"] is True
    tudo_normal = diagnosticar(e, {v.id: "normal" for v in e.variaveis})
    assert tudo_normal["sem_indicios"] is True and tudo_normal["hipoteses"] == []


def test_motor_rejeita_dados_fora_da_base():
    bomba = buscar_equipamento("BB-01")
    with pytest.raises(DadosInvalidos):
        diagnosticar(bomba, {"nao_existe": "acima"})
    with pytest.raises(DadosInvalidos):
        diagnosticar(bomba, {bomba.variaveis[0].id: "muito"})
    with pytest.raises(DadosInvalidos):
        diagnosticar(bomba, sintomas=["nao_existe"])
    with pytest.raises(DadosInvalidos):
        diagnosticar(FRESADORA)  # a fresadora usa o modelo treinado


# ---------- leitura do relato ----------

@pytest.mark.parametrize("e", ESPECIALISTAS, ids=lambda e: e.tag)
def test_relato_reconhece_cada_palavra_chave_e_respeita_a_negacao(e):
    for s in e.sintomas:
        for termo in s.palavras:
            assert s.id in reconhecer_no_relato(e, f"notei {termo} hoje cedo"), f"{s.id}: '{termo}'"
            if termo.split()[0] not in NEGACOES:
                assert s.id not in reconhecer_no_relato(e, f"sem {termo}"), f"{s.id}: 'sem {termo}'"
                assert s.id not in reconhecer_no_relato(e, f"não tem {termo}"), f"{s.id}: 'não tem {termo}'"


def test_relato_da_bomba_em_linguagem_do_operador():
    bomba = buscar_equipamento("BB-01")
    achados = reconhecer_no_relato(bomba, "Bomba fazendo barulho de cascalho e pingando no selo, sem vibração.")
    assert "ruido_cascalho" in achados and "gotejamento_eixo" in achados
    assert "vibracao_base" not in achados


def test_sinal_negado_pelo_tecnico_vale_mais_que_o_relato():
    bomba = buscar_equipamento("BB-01")
    d = diagnosticar(bomba, relato="está pingando no eixo", ausentes=["gotejamento_eixo"])
    assert d["reconhecidos_no_relato"] == []
    assert all(h["id"] != "selo" for h in d["hipoteses"])
