"""ManutenIA — servidor web (FastAPI).

Páginas:
  GET  /                    formulário de sensores, campo de relato, resultado e histórico
  POST /prever/sensores     recebe o formulário e redireciona (POST/Redirect/GET)
  POST /prever/relato       idem, para o relato do operador
  GET  /fabrica             planta 3D, lista de equipamentos e painel de diagnóstico de cada um
  GET  /equipamentos/{tag}  ficha técnica de cada equipamento (a fresadora usa "/")
API JSON (documentada em /docs):
  GET  /api/saude
  GET  /api/equipamentos
  POST /api/equipamentos/{tag}/diagnostico   modelo treinado (FR-01) ou sistema especialista
  POST /api/prever/sensores
  POST /api/prever/relato

Executar:
  python -m uvicorn main_api:app --reload --host 127.0.0.1 --port 8000
"""

import csv
import io
from datetime import datetime
from pathlib import Path
import socket
import uuid

import pandas as pd
import qrcode
from fastapi import Depends, FastAPI, File, Form, HTTPException, Request, UploadFile
from fastapi.responses import HTMLResponse, RedirectResponse, Response
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates
from pydantic import BaseModel, Field

from services.equipamentos import (
    EQUIPAMENTOS,
    ESTADOS,
    PLANTA,
    SETORES,
    buscar_equipamento,
    equipamentos_por_setor,
)
from services.sistema_especialista import DadosInvalidos, diagnosticar, resumo_entrada
from services.previsao import (
    ACOES,
    CAMPOS_SENSORES,
    NOMES_LEGIVEIS,
    TAMANHO_MAXIMO_RELATO,
    EntradaInvalida,
    ManutenIA,
)


RAIZ = Path(__file__).resolve().parent
PASTA_STATIC = RAIZ / "static"
PASTA_STATIC.mkdir(exist_ok=True)
HISTORICO = RAIZ / "historico.csv"
# Diagnósticos do sistema especialista (equipamentos sem modelo treinado), com a tag de cada um.
HISTORICO_EQUIPAMENTOS = RAIZ / "historico_equipamentos.csv"
PASTA_FIGURAS = RAIZ / "relatorio" / "figuras"
PASTA_RESULTADOS = RAIZ / "relatorio" / "resultados"
EXEMPLO_LOTE = RAIZ / "dados" / "exemplos" / "exemplo_lote.csv"
MAX_BYTES_LOTE = 1_000_000
PORTA = 8000
MAX_HISTORICO_NA_TELA = 10
# Equipamento cuja interface dedicada é a página "/" (o classificador já existente).
FRESADORA = buscar_equipamento("FR-01")

app = FastAPI(
    title="ManutenIA",
    description="Classificação de falhas em fresadora por sensores e por relato do operador.",
    version="1.0",
)
app.mount("/static", StaticFiles(directory=str(PASTA_STATIC)), name="static")
PASTA_FIGURAS.mkdir(parents=True, exist_ok=True)
# Figuras geradas na análise e no treino, mostradas na página /metricas.
app.mount("/figuras", StaticFiles(directory=str(PASTA_FIGURAS)), name="figuras")
templates = Jinja2Templates(directory=str(RAIZ / "templates"))

# Resultado mostrado após o redirecionamento, guardado por navegador (cookie).
# Fica só na memória: some quando o servidor reinicia.
telas: dict[str, dict] = {}

# Leituras de exemplo para a demonstração (botões "Exemplo" na página).
EXEMPLOS = {
    "Operação normal": {"qualidade": "M", "temp_ar_k": 300.1, "temp_processo_k": 310.2,
                        "rotacao_rpm": 1500, "torque_nm": 40, "desgaste_min": 50},
    "Calor": {"qualidade": "L", "temp_ar_k": 302.8, "temp_processo_k": 311.0,
              "rotacao_rpm": 1300, "torque_nm": 55, "desgaste_min": 80},
    "Sobrecarga": {"qualidade": "L", "temp_ar_k": 299.0, "temp_processo_k": 309.5,
                   "rotacao_rpm": 1350, "torque_nm": 60, "desgaste_min": 220},
    "Potência": {"qualidade": "M", "temp_ar_k": 300.0, "temp_processo_k": 310.0,
                 "rotacao_rpm": 2800, "torque_nm": 5, "desgaste_min": 30},
}

# Relatos de exemplo (fictícios) para os botões do campo de texto.
EXEMPLOS_RELATO = {
    "Motor desarmou": "o motor desarmou quando aumentei a rotação",
    "Superaquecimento": "alarme de temperatura e fluido de corte muito quente",
    "Rebarba na peça": "peça com rebarba e acabamento ruim, ferramenta parece cega",
    "Tudo normal": "máquina operando normalmente, sem ruídos nem alarmes",
}

# Textos didáticos da página: o que mede cada sensor e a faixa vista no treino (AI4I 2020).
# "tipico" é a faixa do dataset; a validação aceita uma faixa física mais larga.
GUIA_SENSORES = [
    {"campo": "temp_ar_k", "nome": "Temperatura do ar", "unidade": "K",
     "explicacao": "Temperatura do ambiente em volta da máquina.",
     "tipico": (295, 305), "kelvin": True},
    {"campo": "temp_processo_k", "nome": "Temperatura do processo", "unidade": "K",
     "explicacao": "Temperatura na região de corte, normalmente uns 10 K acima da do ar.",
     "tipico": (305, 314), "kelvin": True},
    {"campo": "rotacao_rpm", "nome": "Rotação do eixo", "unidade": "rpm",
     "explicacao": "Voltas por minuto da ferramenta. Rotação baixa ventila menos.",
     "tipico": (1170, 2890), "kelvin": False},
    {"campo": "torque_nm", "nome": "Torque", "unidade": "N·m",
     "explicacao": "Força de giro que o motor faz para cortar. Maior torque, mais esforço.",
     "tipico": (4, 77), "kelvin": False},
    {"campo": "desgaste_min", "nome": "Uso da ferramenta", "unidade": "min",
     "explicacao": "Minutos de corte desde a última troca da ferramenta.",
     "tipico": (0, 253), "kelvin": False},
]

# Legenda das falhas: o que é, como aparece nos sensores (regras do AI4I 2020) e o que fazer.
GUIA_FALHAS = [
    {"classe": "sem_falha", "sigla": "OK", "nome": NOMES_LEGIVEIS["sem_falha"],
     "o_que_e": "A máquina está operando dentro do esperado.",
     "sinal": "Leituras dentro das faixas usuais.",
     "acao": ACOES["sem_falha"]},
    {"classe": "dissipacao_calor", "sigla": "HDF", "nome": NOMES_LEGIVEIS["dissipacao_calor"],
     "o_que_e": "O calor do corte não é retirado e a máquina superaquece.",
     "sinal": "ΔT (processo − ar) abaixo de 8,6 K com rotação abaixo de 1.380 rpm.",
     "acao": ACOES["dissipacao_calor"]},
    {"classe": "falha_potencia", "sigla": "PWF", "nome": NOMES_LEGIVEIS["falha_potencia"],
     "o_que_e": "O motor trabalha com potência baixa ou alta demais e desarma.",
     "sinal": "Potência (torque × rotação) abaixo de 3,5 kW ou acima de 9 kW.",
     "acao": ACOES["falha_potencia"]},
    {"classe": "sobrecarga", "sigla": "OSF", "nome": NOMES_LEGIVEIS["sobrecarga"],
     "o_que_e": "Uma ferramenta já gasta é forçada com torque alto e não aguenta.",
     "sinal": "Uso × torque acima de 11.000 (L), 12.000 (M) ou 13.000 (H) min·N·m.",
     "acao": ACOES["sobrecarga"]},
    {"classe": "desgaste_ferramenta", "sigla": "TWF", "nome": NOMES_LEGIVEIS["desgaste_ferramenta"],
     "o_que_e": "A ferramenta chega ao fim da vida útil e quebra ou perde o corte.",
     "sinal": "Uso da ferramenta entre ~200 e 240 min (o momento exato é sorteado).",
     "acao": ACOES["desgaste_ferramenta"]},
]


# ---------- inicialização ----------

def carregar_ia() -> ManutenIA | None:
    """Carrega os modelos. Sem eles, o site abre e explica o que fazer."""
    try:
        return ManutenIA()
    except FileNotFoundError as erro:
        print("AVISO:", erro)
        return None


def descobrir_ip_local() -> str:
    """IPv4 da máquina na rede local (o connect UDP não envia nenhum dado)."""
    try:
        with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as conexao:
            conexao.connect(("8.8.8.8", 80))
            return conexao.getsockname()[0]
    except OSError:
        return "127.0.0.1"


def criar_qrcode() -> str:
    endereco = f"http://{descobrir_ip_local()}:{PORTA}"
    qrcode.make(endereco).save(PASTA_STATIC / "qrcode.png")
    return endereco


app.state.ia = carregar_ia()
app.state.endereco_rede = criar_qrcode()


# ---------- apoio ----------

def obter_sessao(request: Request) -> str:
    try:
        return str(uuid.UUID(request.cookies.get("sessao", "")))
    except (ValueError, TypeError):
        return str(uuid.uuid4())


def registrar_historico(origem: str, entrada: str, resultado: dict) -> None:
    """Acrescenta uma linha ao historico.csv (somente dados de teste/fictícios)."""
    novo = not HISTORICO.is_file()
    with HISTORICO.open("a", newline="", encoding="utf-8") as arquivo:
        escritor = csv.writer(arquivo)
        if novo:
            escritor.writerow(["data_hora", "origem", "entrada", "classe", "confianca"])
        escritor.writerow([datetime.now().isoformat(timespec="seconds"), origem,
                           entrada, resultado["classe"], resultado["confianca"]])


def ler_historico(limite: int = MAX_HISTORICO_NA_TELA) -> list[dict]:
    if not HISTORICO.is_file():
        return []
    with HISTORICO.open(encoding="utf-8") as arquivo:
        linhas = list(csv.DictReader(arquivo))
    for linha in linhas:
        linha["nome"] = NOMES_LEGIVEIS.get(linha["classe"], linha["classe"])
    return linhas[-limite:][::-1]


def ler_tabela(nome: str) -> list[dict]:
    """Lê uma tabela de métricas gerada na Fase 2 (lista vazia se ainda não existir)."""
    caminho = PASTA_RESULTADOS / nome
    if not caminho.is_file():
        return []
    tabela = pd.read_csv(caminho, encoding="utf-8")
    if tabela.columns[0].startswith("Unnamed"):
        tabela = tabela.rename(columns={tabela.columns[0]: "classe"})
    return tabela.to_dict(orient="records")


def contagem_uso() -> list[dict]:
    """Quantas vezes cada falha foi prevista no app (lido do historico.csv)."""
    if not HISTORICO.is_file():
        return []
    historico = pd.read_csv(HISTORICO, encoding="utf-8")
    historico = historico[historico["classe"] != "lote"]
    if historico.empty:
        return []
    contagem = historico["classe"].value_counts()
    maximo = int(contagem.max())
    return [{"classe": c, "nome": NOMES_LEGIVEIS.get(c, c), "quantidade": int(n),
             "largura": round(100 * n / maximo, 1)} for c, n in contagem.items()]


def ultimo_diagnostico() -> dict | None:
    """Última classificação do historico.csv (ignora os lotes), para mostrar na planta."""
    if not HISTORICO.is_file():
        return None
    ultimo = None
    with HISTORICO.open(encoding="utf-8") as arquivo:
        for linha in csv.DictReader(arquivo):
            if linha.get("classe") and linha["classe"] != "lote":
                ultimo = linha
    if ultimo is None:
        return None
    try:
        confianca = round(float(ultimo["confianca"]) * 100)
    except (TypeError, ValueError):
        confianca = None
    return {"classe": ultimo["classe"], "nome": NOMES_LEGIVEIS.get(ultimo["classe"], ultimo["classe"]),
            "confianca": confianca, "quando": formatar_data(ultimo.get("data_hora"))}


def formatar_data(texto: str | None) -> str:
    try:
        return datetime.fromisoformat(texto).strftime("%d/%m/%Y %H:%M")
    except (TypeError, ValueError):
        return texto or ""


def registrar_diagnostico_equipamento(tag: str, entrada: str, diagnostico: dict) -> None:
    """Acrescenta uma linha ao historico_equipamentos.csv (somente dados de teste/fictícios)."""
    novo = not HISTORICO_EQUIPAMENTOS.is_file()
    principal = diagnostico["hipoteses"][0] if diagnostico["hipoteses"] else None
    with HISTORICO_EQUIPAMENTOS.open("a", newline="", encoding="utf-8") as arquivo:
        escritor = csv.writer(arquivo)
        if novo:
            escritor.writerow(["data_hora", "equipamento", "origem", "entrada", "resultado", "aderencia"])
        escritor.writerow([datetime.now().isoformat(timespec="seconds"), tag, "especialista", entrada,
                           principal["id"] if principal else "sem_indicios",
                           principal["aderencia"] if principal else ""])


def situacao_equipamentos() -> dict[str, dict]:
    """Último diagnóstico de cada equipamento, para a planta 3D e a lista.

    Fresadora: historico.csv (modelo treinado). Demais: historico_equipamentos.csv.
    """
    situacao = {}
    ultimo = ultimo_diagnostico()
    if FRESADORA and ultimo:
        texto = ultimo["nome"] + (f" ({ultimo['confianca']}%)" if ultimo["confianca"] is not None else "")
        situacao[FRESADORA.tag] = {"estado": "ok" if ultimo["classe"] == "sem_falha" else "alerta",
                                   "classe": ultimo["classe"], "texto": texto, "quando": ultimo["quando"]}
    if HISTORICO_EQUIPAMENTOS.is_file():
        with HISTORICO_EQUIPAMENTOS.open(encoding="utf-8") as arquivo:
            for linha in csv.DictReader(arquivo):
                e = buscar_equipamento(linha.get("equipamento") or "")
                if e is None or e.ia_ativa:
                    continue
                falha = next((f for f in e.falhas if f.id == linha.get("resultado")), None)
                situacao[e.tag] = {"estado": "alerta" if falha else "ok", "classe": "",
                                   "texto": falha.nome if falha else "Sem indícios de falha",
                                   "quando": formatar_data(linha.get("data_hora"))}
    return situacao


def limpar_json(valor):
    """Converte números do NumPy (vindos do modelo) em tipos que o JSON aceita."""
    if isinstance(valor, dict):
        return {str(k): limpar_json(v) for k, v in valor.items()}
    if isinstance(valor, (list, tuple)):
        return [limpar_json(v) for v in valor]
    if hasattr(valor, "item") and not isinstance(valor, (str, bytes)):
        return valor.item()
    return valor


def contexto_planta(destaque: str | None = None) -> dict:
    """Dados comuns às páginas que desenham a planta (aba Fábrica e ficha do equipamento)."""
    # O historico.csv ainda não tem coluna de equipamento: hoje todas as classificações
    # são da fresadora. Quando outros equipamentos tiverem IA, inclua a tag no histórico.
    ultimo = ultimo_diagnostico()
    diagnosticos = {FRESADORA.tag: ultimo} if FRESADORA and ultimo else {}
    situacao = situacao_equipamentos()
    dados_js = {
        e.tag: {"tag": e.tag, "nome": e.nome, "tipo": e.tipo, "setor": e.setor, "setor_nome": e.setor_nome,
                "ia": e.ia_ativa, "tipo_ia": e.tipo_ia, "url": e.url,
                "x": e.x, "y": e.y, "largura": e.largura, "altura": e.altura,
                "ultimo": diagnosticos.get(e.tag), "situacao": situacao.get(e.tag)}
        for e in EQUIPAMENTOS
    }
    cena_js = {
        "planta": PLANTA,
        "setores": [{"id": s.id, "nome": s.nome, "x": s.x, "y": s.y, "largura": s.largura,
                     "altura": s.altura, "sala": s.sala} for s in SETORES],
        "equipamentos": list(dados_js.values()),
    }
    return {"planta": PLANTA, "setores": SETORES, "equipamentos": EQUIPAMENTOS,
            "diagnosticos": diagnosticos, "situacao": situacao, "dados_js": dados_js,
            "cena_js": cena_js, "destaque": destaque}


def resumo_leitura(leitura: dict) -> str:
    return (f"{leitura['qualidade']} | ar {leitura['temp_ar_k']:g} K | proc {leitura['temp_processo_k']:g} K | "
            f"{leitura['rotacao_rpm']:g} rpm | {leitura['torque_nm']:g} N·m | {leitura['desgaste_min']:g} min")


def exigir_ia(request: Request) -> ManutenIA:
    ia = request.app.state.ia
    if ia is None:
        raise HTTPException(503, "Modelos não carregados. Execute: python -m services.salvar_modelos")
    return ia


def redirecionar(sessao: str) -> RedirectResponse:
    # 303 faz o navegador abrir a página com GET: atualizar (F5) não reenvia o formulário.
    resposta = RedirectResponse(url="/#resultado", status_code=303)
    resposta.set_cookie("sessao", sessao, httponly=True, samesite="lax")
    return resposta


# ---------- páginas ----------

@app.get("/", response_class=HTMLResponse)
async def pagina_inicial(request: Request):
    sessao = obter_sessao(request)
    tela = telas.pop(sessao, {})  # mostra o resultado uma vez e limpa
    contexto = {
        "campos": CAMPOS_SENSORES,
        "exemplos": EXEMPLOS,
        "exemplos_relato": EXEMPLOS_RELATO,
        "guia_sensores": GUIA_SENSORES,
        "guia_falhas": GUIA_FALHAS,
        "nomes": NOMES_LEGIVEIS,
        "valores": tela.get("valores", EXEMPLOS["Operação normal"]),
        "relato": tela.get("relato", ""),
        "resultado": tela.get("resultado"),
        "origem": tela.get("origem"),
        "erro": tela.get("erro"),
        "modelo_ok": request.app.state.ia is not None,
        "historico": ler_historico(),
        "endereco_rede": request.app.state.endereco_rede,
        "max_relato": TAMANHO_MAXIMO_RELATO,
        "equipamento": FRESADORA,  # trilha "Fábrica / Usinagem / Fresadora CNC"
    }
    resposta = templates.TemplateResponse(request=request, name="index.html", context=contexto)
    resposta.set_cookie("sessao", sessao, httponly=True, samesite="lax")
    return resposta


class FormularioPrevisao:
    """Campos do formulário único da página (sensores + relato).

    Os três botões enviam o mesmo formulário para rotas diferentes; cada rota
    usa só o que precisa, e a página volta com tudo o que foi digitado.
    """

    def __init__(
        self,
        qualidade: str = Form(""),
        temp_ar_k: str = Form(""),
        temp_processo_k: str = Form(""),
        rotacao_rpm: str = Form(""),
        torque_nm: str = Form(""),
        desgaste_min: str = Form(""),
        relato: str = Form(""),
    ):
        self.valores = {"qualidade": qualidade, "temp_ar_k": temp_ar_k, "temp_processo_k": temp_processo_k,
                        "rotacao_rpm": rotacao_rpm, "torque_nm": torque_nm, "desgaste_min": desgaste_min}
        self.relato = relato[: TAMANHO_MAXIMO_RELATO * 2]


def executar_modelo(ia: ManutenIA, origem: str, valores: dict, relato: str) -> tuple[dict, str]:
    """Roda o modelo treinado da fresadora; devolve (resultado, resumo da entrada para o histórico)."""
    if origem == "sensores":
        return ia.prever_sensores(valores), resumo_leitura(ia.validar_sensores(valores))
    if origem == "relato":
        return ia.prever_relato(relato), relato.strip()[:120]
    resultado = ia.prever_combinado(valores, relato)
    return resultado, resumo_leitura(ia.validar_sensores(valores)) + " + " + relato.strip()[:80]


def processar_formulario(request: Request, formulario: FormularioPrevisao, origem: str) -> RedirectResponse:
    sessao = obter_sessao(request)
    tela = {"valores": formulario.valores, "relato": formulario.relato, "origem": origem}
    ia = request.app.state.ia
    if ia is None:
        tela["erro"] = "Modelos não carregados. Execute: python -m services.salvar_modelos"
    else:
        try:
            resultado, entrada = executar_modelo(ia, origem, formulario.valores, formulario.relato)
            tela["resultado"] = resultado
            registrar_historico(origem, entrada, resultado)
        except EntradaInvalida as erro:
            tela["erro"] = str(erro)
    telas[sessao] = tela
    return redirecionar(sessao)


@app.post("/prever/sensores")
async def prever_sensores_formulario(request: Request, formulario: FormularioPrevisao = Depends()):
    return processar_formulario(request, formulario, "sensores")


@app.post("/prever/relato")
async def prever_relato_formulario(request: Request, formulario: FormularioPrevisao = Depends()):
    return processar_formulario(request, formulario, "relato")


@app.post("/prever/combinado")
async def prever_combinado_formulario(request: Request, formulario: FormularioPrevisao = Depends()):
    return processar_formulario(request, formulario, "combinado")


@app.post("/prever/lote")
async def prever_lote(request: Request, arquivo: UploadFile = File(...)):
    """Recebe um CSV de leituras e devolve o mesmo CSV com a falha prevista em cada linha."""
    sessao = obter_sessao(request)
    ia = request.app.state.ia
    try:
        if ia is None:
            raise EntradaInvalida("Modelos não carregados. Execute: python -m services.salvar_modelos")
        conteudo = await arquivo.read(MAX_BYTES_LOTE + 1)
        if len(conteudo) > MAX_BYTES_LOTE:
            raise EntradaInvalida("Arquivo grande demais (máximo de 1 MB).")
        try:
            # sep=None descobre sozinho se o separador é vírgula ou ponto e vírgula (Excel em português).
            tabela = pd.read_csv(io.BytesIO(conteudo), sep=None, engine="python", encoding="utf-8-sig")
        except (UnicodeDecodeError, pd.errors.ParserError, pd.errors.EmptyDataError, csv.Error):
            raise EntradaInvalida("Não consegui ler o arquivo. Envie um CSV em UTF-8.") from None
        resultado = ia.prever_lote(tabela)
    except EntradaInvalida as erro:
        telas[sessao] = {"erro": f"Lote: {erro}", "origem": "lote"}
        return redirecionar(sessao)

    registrar_historico("lote", f"{arquivo.filename} ({len(resultado)} linhas)",
                        {"classe": "lote", "confianca": ""})
    saida = resultado.to_csv(index=False, sep=";", decimal=",").encode("utf-8-sig")
    return Response(content=saida, media_type="text/csv",
                    headers={"Content-Disposition": 'attachment; filename="manutenia_resultado_lote.csv"'})


@app.get("/exemplo_lote.csv")
async def exemplo_lote():
    """CSV de exemplo para testar a previsão em lote."""
    return Response(content=EXEMPLO_LOTE.read_bytes(), media_type="text/csv",
                    headers={"Content-Disposition": 'attachment; filename="exemplo_lote.csv"'})


@app.get("/metricas", response_class=HTMLResponse)
async def pagina_metricas(request: Request):
    contexto = {
        "comparacao_sensores": ler_tabela("comparacao_sensores.csv"),
        "por_classe_sensores": ler_tabela("metricas_sensores_por_classe.csv"),
        "comparacao_relatos": ler_tabela("comparacao_relatos.csv"),
        "por_classe_relatos": ler_tabela("metricas_relatos_por_classe.csv"),
        "uso": contagem_uso(),
        "guia_falhas": GUIA_FALHAS,
        "nomes": NOMES_LEGIVEIS,
        "metadados": request.app.state.ia.metadados if request.app.state.ia else None,
    }
    return templates.TemplateResponse(request=request, name="metricas.html", context=contexto)


@app.get("/fabrica", response_class=HTMLResponse)
async def pagina_fabrica(request: Request):
    """Planta 3D + lista lado a lado; embaixo, o painel de diagnóstico do equipamento escolhido."""
    contexto = contexto_planta()
    contexto.update({
        "grupos": equipamentos_por_setor(),
        "estados": ESTADOS,
        "guia_sensores": GUIA_SENSORES,
        "exemplos": EXEMPLOS,
        "exemplos_relato": EXEMPLOS_RELATO,
        "max_relato": TAMANHO_MAXIMO_RELATO,
        "modelo_ok": request.app.state.ia is not None,
        "nomes": NOMES_LEGIVEIS,
    })
    return templates.TemplateResponse(request=request, name="fabrica.html", context=contexto)


@app.get("/equipamentos/{tag}", response_class=HTMLResponse)
async def pagina_equipamento(request: Request, tag: str):
    """Página dedicada do equipamento. Se ele já tem interface própria (fresadora), redireciona."""
    equipamento = buscar_equipamento(tag)
    if equipamento is None:
        return templates.TemplateResponse(request=request, name="equipamento.html",
                                          context={"e": None, "tag": tag}, status_code=404)
    if equipamento.rota:
        return RedirectResponse(url=equipamento.rota, status_code=303)
    contexto = contexto_planta(destaque=equipamento.tag)
    contexto["e"] = equipamento
    return templates.TemplateResponse(request=request, name="equipamento.html", context=contexto)


# Abrir /prever/... pelo endereço (GET) não deve dar erro 405: volta para o início.
@app.get("/prever/sensores")
@app.get("/prever/relato")
@app.get("/prever/combinado")
@app.get("/prever/lote")
async def prever_por_get():
    return RedirectResponse(url="/", status_code=303)


# ---------- API JSON ----------

class LeituraSensores(BaseModel):
    qualidade: str = Field(..., examples=["M"], description="Qualidade do produto: L, M ou H")
    temp_ar_k: float = Field(..., examples=[300.1])
    temp_processo_k: float = Field(..., examples=[310.2])
    rotacao_rpm: float = Field(..., examples=[1500])
    torque_nm: float = Field(..., examples=[40])
    desgaste_min: float = Field(..., examples=[50])


class Relato(BaseModel):
    texto: str = Field(..., min_length=1, max_length=TAMANHO_MAXIMO_RELATO,
                       examples=["o motor desarmou quando aumentei a rotação"])


class Previsao(BaseModel):
    classe: str
    nome: str
    confianca: float
    probabilidades: dict[str, float]
    acao_sugerida: str


@app.get("/api/saude")
async def saude(request: Request):
    """Saúde do SERVIDOR: diz se está no ar e se os modelos foram carregados."""
    return {"status": "ok", "modelos_carregados": request.app.state.ia is not None}


@app.get("/api/equipamentos")
async def api_equipamentos():
    """Cadastro da planta: tag, setor, o que monitorar, falhas típicas, status da IA e página dedicada."""
    return [e.como_dict() for e in EQUIPAMENTOS]


class PedidoDiagnostico(BaseModel):
    """FR-01 (modelo treinado): modo, valores e relato. Demais (sistema especialista):
    variaveis, sintomas, sintomas_ausentes e relato."""
    modo: str = Field("sensores", description="FR-01: sensores, relato ou combinado")
    valores: dict[str, str | float] = Field(default_factory=dict, description="FR-01: leituras dos sensores",
                                            examples=[EXEMPLOS["Operação normal"]])
    variaveis: dict[str, str] = Field(default_factory=dict, examples=[{"pressao_succao": "abaixo"}],
                                      description="Demais: id da leitura -> abaixo, normal ou acima")
    sintomas: list[str] = Field(default_factory=list, examples=[["ruido_cascalho"]],
                                description="Demais: ids dos sinais observados")
    sintomas_ausentes: list[str] = Field(default_factory=list, description="Demais: sinais conferidos e ausentes")
    relato: str = Field("", max_length=TAMANHO_MAXIMO_RELATO * 2)


@app.post("/api/equipamentos/{tag}/diagnostico")
async def api_diagnostico(tag: str, pedido: PedidoDiagnostico, request: Request):
    """Diagnóstico de um equipamento: modelo treinado (FR-01) ou sistema especialista (demais)."""
    equipamento = buscar_equipamento(tag)
    if equipamento is None:
        raise HTTPException(404, "Equipamento não encontrado.")
    if equipamento.ia_ativa:
        ia = exigir_ia(request)
        if pedido.modo not in ("sensores", "relato", "combinado"):
            raise HTTPException(422, "Modo inválido: use sensores, relato ou combinado.")
        try:
            resultado, entrada = executar_modelo(ia, pedido.modo, pedido.valores, pedido.relato)
        except EntradaInvalida as erro:
            raise HTTPException(422, str(erro)) from None
        registrar_historico(pedido.modo, entrada, resultado)
        return {"tipo": "modelo", "equipamento": equipamento.tag, "modo": pedido.modo,
                "resultado": limpar_json(resultado)}
    try:
        diagnostico = diagnosticar(equipamento, pedido.variaveis, pedido.sintomas,
                                   pedido.sintomas_ausentes, pedido.relato)
    except DadosInvalidos as erro:
        raise HTTPException(422, str(erro)) from None
    registrar_diagnostico_equipamento(equipamento.tag,
                                      resumo_entrada(pedido.variaveis, pedido.sintomas, pedido.relato),
                                      diagnostico)
    return diagnostico


@app.post("/api/prever/sensores", response_model=Previsao)
async def api_prever_sensores(leitura: LeituraSensores, request: Request):
    ia = exigir_ia(request)
    try:
        return ia.prever_sensores(leitura.model_dump())
    except EntradaInvalida as erro:
        raise HTTPException(422, str(erro)) from None


@app.post("/api/prever/relato", response_model=Previsao)
async def api_prever_relato(relato: Relato, request: Request):
    ia = exigir_ia(request)
    try:
        return ia.prever_relato(relato.texto)
    except EntradaInvalida as erro:
        raise HTTPException(422, str(erro)) from None


if __name__ == "__main__":
    import uvicorn

    uvicorn.run("main_api:app", host="127.0.0.1", port=PORTA, reload=True)
