"""Cadastro dos equipamentos da planta e base de conhecimento do sistema especialista.

Cada equipamento reúne:
  - identificação: tag, nome, setor e função;
  - variáveis (leituras) e sinais que o técnico pode observar;
  - falhas típicas, cada uma com as EVIDÊNCIAS que a indicam e as AÇÕES sugeridas;
  - tipo de IA: ia_ativa=True = modelo treinado com dados (hoje só a fresadora);
    os demais usam o sistema especialista (services/sistema_especialista.py);
  - posição no desenho da planta (mesmas coordenadas na planta 2D e no modelo 3D).

Evidências de uma falha (tupla de textos):
  "id_do_sinal"            o técnico observou esse sinal
  "id_da_variavel:abaixo"  a leitura está abaixo do normal da máquina
  "id_da_variavel:acima"   a leitura está acima do normal da máquina

Para incluir uma máquina: acrescente um Equipamento em EQUIPAMENTOS com um "tipo"
que já tenha desenho (templates/_planta.html e static/fabrica3d.js). Ao iniciar o
servidor, _validar_cadastro() aponta tags repetidas e evidências que não existem.

A planta é FICTÍCIA (fábrica-modelo de usinagem). Falhas, sinais e ações são uma base
de conhecimento INICIAL, qualitativa e sem valores numéricos: validem com o manual do
fabricante e com quem faz a manutenção antes de usar fora da demonstração.
"""

from __future__ import annotations

import unicodedata
from dataclasses import dataclass


# Tamanho do desenho (unidades da planta). Tudo sem escala.
PLANTA = {"largura": 1000, "altura": 700}

# Tamanho de cada tipo de máquina (vista de cima) e recortes especiais do ícone.
TIPOS = {
    "fresadora": {"tamanho": (130, 100)},
    "torno": {"tamanho": (170, 80)},
    "retificadora": {"tamanho": (110, 80)},
    "furadeira": {"tamanho": (80, 80)},
    "serra_fita": {"tamanho": (200, 64)},
    "prensa": {"tamanho": (110, 100)},
    # Ponte rolante: comprida e fina; o ícone mostra só o carro, e a ficha a desenha deitada.
    "ponte_rolante": {"tamanho": (40, 298), "icone": "-22 101 84 96", "girar_na_ficha": True},
    "compressor": {"tamanho": (150, 80)},
    "bomba": {"tamanho": (130, 60)},
    # Esteira: muito larga; o ícone mostra só a ponta com o motorredutor.
    "esteira": {"tamanho": (330, 50), "icone": "196 -4 138 58"},
}

# Estados que o técnico informa para cada leitura (comparando com o normal da máquina).
ESTADOS = {"abaixo": "abaixo do normal", "normal": "normal", "acima": "acima do normal"}


@dataclass(frozen=True)
class Setor:
    id: str
    nome: str
    x: float
    y: float
    largura: float
    altura: float
    rotulo: tuple[float, float]  # posição do nome do setor no desenho
    sala: bool = False           # True = ambiente fechado, com paredes próprias


@dataclass(frozen=True)
class Variavel:
    """Leitura que o técnico compara com o normal da máquina (placa, manual ou histórico)."""
    id: str
    nome: str


@dataclass(frozen=True)
class Sintoma:
    """Sinal observado. "palavras" = trechos que a IA procura no relato (sem acento)."""
    id: str
    nome: str
    palavras: tuple[str, ...] = ()


@dataclass(frozen=True)
class Falha:
    nome: str
    descricao: str
    id: str = ""
    evidencias: tuple[str, ...] = ()
    acoes: tuple[str, ...] = ()


@dataclass(frozen=True)
class Evidencia:
    tipo: str     # "sintoma" ou "variavel"
    ref: str      # id do sinal ou da variável
    estado: str   # "" para sinais; "abaixo" ou "acima" para leituras
    rotulo: str   # texto mostrado na tela


@dataclass(frozen=True)
class BaseDados:
    """Base pública que pode servir de ponto de partida para treinar um modelo com dados."""
    nome: str
    descricao: str
    limitacao: str
    url: str = ""


@dataclass(frozen=True)
class Equipamento:
    tag: str
    nome: str
    tipo: str
    setor: str
    funcao: str
    variaveis: tuple[Variavel, ...]
    falhas: tuple[Falha, ...]
    x: float
    y: float
    sintomas: tuple[Sintoma, ...] = ()
    ia_ativa: bool = False  # True = modelo treinado com dados (aprendizado de máquina)
    rota: str = ""          # página própria que já existia (fresadora: "/")
    rotulo: tuple[float, float, str] | None = None  # (x, y, alinhamento) do nome na planta 2D
    bases: tuple[BaseDados, ...] = ()
    nota_seguranca: str = ""

    @property
    def slug(self) -> str:
        return self.tag.lower()

    @property
    def url(self) -> str:
        """Ficha técnica (a fresadora mantém a página do classificador)."""
        return self.rota or f"/equipamentos/{self.slug}"

    @property
    def url_diagnostico(self) -> str:
        """Painel de diagnóstico do equipamento, embaixo da planta 3D."""
        return f"/fabrica#painel-{self.tag}"

    @property
    def tipo_ia(self) -> str:
        return "Modelo treinado" if self.ia_ativa else "Sistema especialista"

    @property
    def monitorar(self) -> tuple[str, ...]:
        return tuple(v.nome for v in self.variaveis)

    @property
    def largura(self) -> float:
        return TIPOS[self.tipo]["tamanho"][0]

    @property
    def altura(self) -> float:
        return TIPOS[self.tipo]["tamanho"][1]

    @property
    def setor_nome(self) -> str:
        return SETORES_POR_ID[self.setor].nome

    @property
    def posicao_rotulo(self) -> tuple[float, float, str]:
        """Onde escrever "TAG Nome" na planta 2D (padrão: centralizado logo abaixo)."""
        if self.rotulo:
            return self.rotulo
        return (self.x + self.largura / 2, self.y + self.altura + 24, "middle")

    @property
    def icone_viewbox(self) -> str:
        return TIPOS[self.tipo].get("icone", f"-6 -6 {self.largura + 12} {self.altura + 12}")

    @property
    def girar_na_ficha(self) -> bool:
        return TIPOS[self.tipo].get("girar_na_ficha", False)

    @property
    def detalhe_viewbox(self) -> str:
        largura, altura = (self.altura, self.largura) if self.girar_na_ficha else (self.largura, self.altura)
        return f"-8 -8 {largura + 16} {altura + 16}"

    @property
    def texto_busca(self) -> str:
        """Texto usado pela busca: tag, nome, setor, função, falhas e sinais (sem acento)."""
        partes = [self.tag, self.nome, self.setor_nome, self.funcao,
                  *(f.nome for f in self.falhas), *(s.nome for s in self.sintomas)]
        return sem_acentos(" ".join(partes)).lower()

    def evidencias(self, falha: Falha) -> list[Evidencia]:
        """Converte os textos de evidência da falha (ver o topo do arquivo)."""
        sintomas = {s.id: s for s in self.sintomas}
        variaveis = {v.id: v for v in self.variaveis}
        lista = []
        for texto in falha.evidencias:
            ref, _, estado = texto.partition(":")
            if estado:
                if ref not in variaveis or estado not in ("abaixo", "acima"):
                    raise ValueError(f"{self.tag}/{falha.id}: evidência inválida '{texto}'")
                lista.append(Evidencia("variavel", ref, estado, f"{variaveis[ref].nome} {ESTADOS[estado]}"))
            else:
                if ref not in sintomas:
                    raise ValueError(f"{self.tag}/{falha.id}: sinal '{ref}' não existe")
                lista.append(Evidencia("sintoma", ref, "", sintomas[ref].nome))
        return lista

    def como_dict(self) -> dict:
        return {
            "tag": self.tag,
            "nome": self.nome,
            "tipo": self.tipo,
            "setor": self.setor,
            "setor_nome": self.setor_nome,
            "funcao": self.funcao,
            "tipo_ia": self.tipo_ia,
            "ia_ativa": self.ia_ativa,
            "url": self.url,
            "url_diagnostico": self.url_diagnostico,
            "monitorar": list(self.monitorar),
            "sinais": [s.nome for s in self.sintomas],
            "falhas": [{"nome": f.nome, "descricao": f.descricao, "acoes": list(f.acoes)} for f in self.falhas],
            "bases_de_dados": [{"nome": b.nome, "url": b.url} for b in self.bases],
        }


# ---------- setores (retângulos do desenho) ----------
# Galpão de 940 x 640 unidades: dois setores abertos em cima, corredor no meio,
# duas salas e a expedição embaixo. O corredor (y de 360 a 410) não é setor.

SETORES = (
    Setor("corte", "Corte e conformação", 40, 40, 470, 320, rotulo=(58, 82)),
    Setor("usinagem", "Usinagem", 510, 40, 470, 320, rotulo=(528, 82)),
    Setor("utilidades", "Utilidades", 40, 410, 235, 270, rotulo=(58, 444), sala=True),
    Setor("manutencao", "Manutenção", 275, 410, 235, 270, rotulo=(344, 444), sala=True),
    Setor("expedicao", "Expedição", 510, 410, 470, 270, rotulo=(528, 444)),
)
SETORES_POR_ID = {s.id: s for s in SETORES}


# ---------- bases públicas citadas nas fichas ----------

BASE_AI4I = BaseDados(
    nome="AI4I 2020 Predictive Maintenance (UCI)",
    descricao="Base usada no treino atual da fresadora: 10.000 leituras de temperatura, rotação, "
              "torque e desgaste, com cinco tipos de falha.",
    limitacao="É uma base sintética: o modelo ainda precisa ser conferido com leituras reais da máquina.",
)

BASE_HIDRAULICA = BaseDados(
    nome="Condition monitoring of hydraulic systems (UCI)",
    descricao="Bancada hidráulica de teste com sensores de pressão, vazão, temperatura, potência do "
              "motor e vibração. Registra o estado do resfriador, da válvula, do vazamento interno "
              "da bomba e do acumulador.",
    limitacao="É uma bancada de laboratório, não uma prensa: serve para a unidade hidráulica, "
              "não para o processo de conformação.",
    url="https://archive.ics.uci.edu/dataset/447/condition+monitoring+of+hydraulic+systems",
)

BASE_METROPT3 = BaseDados(
    nome="MetroPT-3 (UCI)",
    descricao="Unidade de produção de ar de um trem de metrô: pressões, corrente do motor, temperatura "
              "do óleo e sinais das válvulas de admissão. As falhas vêm de relatórios reais de "
              "manutenção (vazamentos de ar).",
    limitacao="É o compressor de um trem, não um compressor industrial, e há poucos eventos de falha.",
    url="https://archive.ics.uci.edu/dataset/791/metropt+3+dataset",
)

BASE_CWRU = BaseDados(
    nome="CWRU Bearing Data Center",
    descricao="Vibração de rolamentos de um motor elétrico em bancada, normais e com defeitos "
              "introduzidos na pista interna, na pista externa e na esfera.",
    limitacao="Cobre só rolamentos (não tem cavitação nem selo). Não misture trechos do mesmo sinal "
              "no treino e no teste: isso infla o resultado.",
    url="https://engineering.case.edu/bearingdatacenter",
)


# ---------- equipamentos e base de conhecimento ----------

EQUIPAMENTOS = (
    # ===== Corte e conformação =====
    Equipamento(
        tag="SF-01", nome="Serra de fita", tipo="serra_fita", setor="corte", x=120, y=100,
        funcao="Corta barras e perfis no comprimento com uma lâmina contínua em forma de fita.",
        variaveis=(
            Variavel("tensao_lamina", "Tensão da lâmina"),
            Variavel("corrente_motor", "Corrente do motor de acionamento"),
            Variavel("vazao_fluido", "Vazão do fluido de corte"),
        ),
        sintomas=(
            Sintoma("lamina_partida", "Lâmina partida ou trincada", ("partiu", "partida", "quebrou", "quebrada", "trinca", "rompeu")),
            Sintoma("corte_torto", "Corte saindo torto ou fora do esquadro", ("torto", "torta", "esquadro", "desvi", "inclinad")),
            Sintoma("guias_folga", "Folga ou desgaste visível nas guias da lâmina", ("guia", "folga")),
            Sintoma("dentes_danificados", "Dentes arrancados ou lascados", ("dente", "lascad", "arrancad")),
            Sintoma("vibracao_corte", "Vibração ou trepidação durante o corte", ("vibr", "trepid", "tremend")),
            Sintoma("ruido_corte", "Ruído anormal ou chiado no corte", ("ruid", "barulh", "chiad", "rangend")),
        ),
        falhas=(
            Falha("Quebra da lâmina", "Em geral por fadiga perto da solda da fita ou por tensão excessiva.",
                  id="quebra_lamina", evidencias=("lamina_partida", "tensao_lamina:acima", "vibracao_corte"),
                  acoes=("Trocar a lâmina e inspecionar a solda da fita.",
                         "Ajustar a tensão da lâmina ao valor do manual.",
                         "Conferir o alinhamento dos volantes.")),
            Falha("Corte torto (desvio)", "Lâmina gasta, tensão baixa ou guias desreguladas tiram o corte do esquadro.",
                  id="corte_torto", evidencias=("corte_torto", "tensao_lamina:abaixo", "guias_folga"),
                  acoes=("Ajustar a tensão da lâmina.",
                         "Regular as guias e aproximá-las da peça.",
                         "Trocar a lâmina se os dentes estiverem gastos.")),
            Falha("Desgaste das guias", "As guias deixam de apoiar a lâmina; a vibração e o desvio aumentam.",
                  id="desgaste_guias", evidencias=("guias_folga", "vibracao_corte", "corte_torto"),
                  acoes=("Trocar os elementos de guia (pastilhas ou rolamentos).",
                         "Ajustar a folga das guias à espessura da lâmina.")),
            Falha("Dentes arrancados", "Avanço alto demais, peça mal presa ou pouco fluido de corte.",
                  id="dentes_arrancados",
                  evidencias=("dentes_danificados", "ruido_corte", "corrente_motor:acima", "vazao_fluido:abaixo"),
                  acoes=("Reduzir o avanço para o material cortado.",
                         "Fixar bem a peça na morsa.",
                         "Conferir o fluido de corte e trocar a lâmina.")),
        ),
    ),
    Equipamento(
        tag="PH-01", nome="Prensa hidráulica", tipo="prensa", setor="corte", x=190, y=210,
        funcao="Conforma chapas e peças com a força de um cilindro hidráulico.",
        variaveis=(
            Variavel("pressao", "Pressão do sistema hidráulico"),
            Variavel("temp_oleo", "Temperatura do óleo"),
            Variavel("nivel_oleo", "Nível do óleo no reservatório"),
            Variavel("tempo_ciclo", "Tempo de ciclo"),
        ),
        sintomas=(
            Sintoma("perda_forca", "Prensa perdendo força ou sem completar o curso", ("forca", "fraca", "fraco", "nao completa", "nao fecha")),
            Sintoma("movimento_lento", "Movimento lento ou irregular", ("lent", "devagar", "irregular", "travand")),
            Sintoma("vazamento_externo", "Óleo vazando por mangueiras, conexões ou haste", ("vaza", "pingand", "oleo no chao", "mangueira")),
            Sintoma("ruido_bomba", "Ruído ou chiado na bomba hidráulica", ("ruid", "barulh", "chiad", "bomba")),
            Sintoma("oleo_alterado", "Óleo escuro, leitoso ou com espuma", ("escur", "leitos", "espuma", "contamin", "sujo")),
            Sintoma("trancos", "Trancos ou atraso ao acionar", ("tranco", "solavanc", "atraso", "atrasad", "demora")),
        ),
        falhas=(
            Falha("Vazamento interno", "O óleo passa pelas vedações da bomba ou do cilindro; força e velocidade caem e o óleo aquece.",
                  id="vazamento_interno",
                  evidencias=("perda_forca", "movimento_lento", "pressao:abaixo", "temp_oleo:acima"),
                  acoes=("Fazer o teste de vazamento interno do cilindro e da bomba.",
                         "Trocar as vedações gastas.",
                         "Registrar a pressão máxima antes e depois do reparo.")),
            Falha("Vazamento externo", "Mangueiras, conexões ou a vedação da haste deixam o óleo escapar.",
                  id="vazamento_externo", evidencias=("vazamento_externo", "nivel_oleo:abaixo"),
                  acoes=("Localizar o vazamento com a prensa parada e despressurizada.",
                         "Trocar a mangueira, a conexão ou a vedação da haste.",
                         "Completar o nível com o óleo especificado.")),
            Falha("Superaquecimento do óleo", "Resfriador ineficiente, pouco óleo ou vazamentos; o óleo perde viscosidade.",
                  id="superaquecimento_oleo", evidencias=("temp_oleo:acima", "nivel_oleo:abaixo", "oleo_alterado"),
                  acoes=("Limpar o trocador de calor e conferir o ventilador.",
                         "Completar o nível do óleo.",
                         "Investigar vazamento interno se a temperatura continuar alta.")),
            Falha("Válvula com resposta lenta", "O atraso no acionamento deixa o ciclo irregular.",
                  id="valvula_lenta", evidencias=("trancos", "movimento_lento", "tempo_ciclo:acima"),
                  acoes=("Verificar a bobina e o sinal elétrico da válvula.",
                         "Limpar ou trocar a válvula direcional.",
                         "Conferir se o óleo está contaminado.")),
            Falha("Óleo contaminado", "Partículas e água desgastam a bomba e travam válvulas.",
                  id="oleo_contaminado", evidencias=("oleo_alterado", "ruido_bomba", "trancos"),
                  acoes=("Coletar uma amostra para análise do óleo.",
                         "Trocar os filtros e, se preciso, o óleo.",
                         "Procurar a entrada de água ou sujeira (respiro, vedações).")),
        ),
        bases=(BASE_HIDRAULICA,),
        nota_seguranca="Antes de intervir, alivie a pressão do circuito e trave mecanicamente a parte móvel.",
    ),
    Equipamento(
        tag="PR-01", nome="Ponte rolante", tipo="ponte_rolante", setor="corte", x=430, y=51,
        rotulo=(420, 84, "end"),
        funcao="Movimenta cargas pesadas pelo galpão, correndo sobre trilhos elevados.",
        variaveis=(
            Variavel("carga", "Carga no gancho"),
            Variavel("corrente_elevacao", "Corrente do motor de elevação"),
            Variavel("temp_redutor", "Temperatura do redutor"),
        ),
        sintomas=(
            Sintoma("cabo_danificado", "Cabo de aço com fios rompidos, amassado ou deformado", ("cabo", "fio rompido", "fios rompidos", "amassad", "deformad")),
            Sintoma("carga_desce", "Carga desce sozinha ou para depois do ponto", ("desce sozinha", "escorreg", "nao segura", "passa do ponto")),
            Sintoma("freio_gasto", "Lonas do freio gastas ou cheiro de queimado no freio", ("freio", "lona", "queimad")),
            Sintoma("trancos_translacao", "Trancos ou ruído na translação da ponte", ("tranco", "solavanc", "translac")),
            Sintoma("rodas_raspando", "Ponte andando torta ou rodas raspando no trilho", ("torta", "raspand", "trilho", "desalinh")),
            Sintoma("ruido_redutor", "Ruído anormal no redutor", ("redutor", "engrenag", "ruid", "barulh")),
            Sintoma("vazamento_redutor", "Vazamento de óleo no redutor", ("vaza", "pingand", "oleo")),
        ),
        falhas=(
            Falha("Desgaste do cabo de aço", "Fios rompidos, amassamentos ou redução do diâmetro do cabo.",
                  id="desgaste_cabo", evidencias=("cabo_danificado", "carga:acima"),
                  acoes=("Suspender o uso e inspecionar o cabo em todo o comprimento.",
                         "Trocar o cabo conforme os critérios de descarte do fabricante.",
                         "Conferir polias e tambor.")),
            Falha("Falha no freio de elevação", "A carga desce sozinha ou para depois do ponto comandado.",
                  id="freio_elevacao", evidencias=("carga_desce", "freio_gasto"),
                  acoes=("Baixar a carga com segurança e suspender o uso.",
                         "Ajustar ou trocar as lonas do freio.",
                         "Testar o freio com carga conforme o manual.")),
            Falha("Desgaste de rodas e trilhos", "Ruído, trancos na translação e desalinhamento da ponte.",
                  id="rodas_trilhos", evidencias=("trancos_translacao", "rodas_raspando"),
                  acoes=("Inspecionar as rodas e o alinhamento dos trilhos.",
                         "Trocar rodas gastas e corrigir o trilho.")),
            Falha("Falha no redutor", "Ruído anormal, aquecimento ou vazamento de óleo.",
                  id="redutor",
                  evidencias=("ruido_redutor", "vazamento_redutor", "temp_redutor:acima", "corrente_elevacao:acima"),
                  acoes=("Verificar o nível e o estado do óleo do redutor.",
                         "Inspecionar engrenagens e rolamentos.",
                         "Trocar retentores com vazamento.")),
        ),
        nota_seguranca="Equipamento de içamento: com suspeita de falha, suspenda o uso e peça inspeção "
                       "de profissional habilitado.",
    ),
    # ===== Usinagem =====
    Equipamento(
        tag="FR-01", nome="Fresadora CNC", tipo="fresadora", setor="usinagem", x=540, y=104,
        ia_ativa=True, rota="/",
        funcao="Usina peças com uma ferramenta rotativa de vários gumes. Tem modelos de IA treinados "
               "com dados de sensores e com relatos de operadores.",
        variaveis=(
            Variavel("temperaturas", "Temperatura do ar e do processo (K)"),
            Variavel("rotacao", "Rotação do eixo-árvore (rpm)"),
            Variavel("torque", "Torque (N·m)"),
            Variavel("uso_ferramenta", "Tempo de uso da ferramenta (min)"),
        ),
        falhas=(
            Falha("Falha na dissipação de calor (HDF)", "O calor do corte não é retirado e a máquina superaquece."),
            Falha("Falha de potência (PWF)", "O motor trabalha com potência baixa ou alta demais e desarma."),
            Falha("Sobrecarga (OSF)", "Uma ferramenta já gasta é forçada com torque alto e não aguenta."),
            Falha("Desgaste da ferramenta (TWF)", "A ferramenta chega ao fim da vida útil e quebra ou perde o corte."),
        ),
        bases=(BASE_AI4I,),
    ),
    Equipamento(
        tag="TR-01", nome="Torno CNC", tipo="torno", setor="usinagem", x=730, y=114,
        funcao="Usina peças de revolução: a peça gira presa na placa e a ferramenta avança ao longo dela.",
        variaveis=(
            Variavel("vibracao", "Vibração do cabeçote"),
            Variavel("potencia", "Corrente ou potência do motor principal"),
            Variavel("temp_mancais", "Temperatura dos mancais do eixo-árvore"),
            Variavel("uso_inserto", "Tempo de uso do inserto"),
        ),
        sintomas=(
            Sintoma("acabamento_ruim", "Acabamento ruim ou medida fora da tolerância", ("acabament", "rugos", "medida", "toleranc")),
            Sintoma("marcas_onduladas", "Marcas onduladas na superfície da peça", ("ondulad", "marcas")),
            Sintoma("ruido_agudo", "Ruído agudo (apito) durante o corte", ("agudo", "apito", "assobi")),
            Sintoma("ruido_cabecote", "Ruído ou aquecimento no cabeçote, mesmo sem cortar", ("cabecote", "ronco", "rolament")),
            Sintoma("cavaco_alterado", "Cavaco com cor ou forma diferente do habitual", ("cavaco", "azulad")),
            Sintoma("peca_escorrega", "Peça escorregando ou saindo de centro na placa", ("escorreg", "placa", "castanha", "excentr", "fora de centro")),
        ),
        falhas=(
            Falha("Desgaste do inserto", "A aresta de corte perde o fio: o acabamento piora e o esforço de corte sobe.",
                  id="desgaste_inserto",
                  evidencias=("acabamento_ruim", "cavaco_alterado", "potencia:acima", "uso_inserto:acima"),
                  acoes=("Girar ou trocar a aresta do inserto.",
                         "Conferir os parâmetros de corte do material.",
                         "Anotar a vida real do inserto para planejar as trocas.")),
            Falha("Trepidação (vibração regenerativa)", "Marcas onduladas na superfície e ruído agudo durante o corte.",
                  id="trepidacao", evidencias=("marcas_onduladas", "ruido_agudo", "vibracao:acima"),
                  acoes=("Reduzir o balanço da ferramenta e da peça.",
                         "Ajustar rotação e avanço.",
                         "Usar contraponta ou luneta em peças longas.")),
            Falha("Falha de rolamento do eixo-árvore", "Aquecimento e ruído no cabeçote, com vibração que cresce com o tempo.",
                  id="rolamento_eixo", evidencias=("ruido_cabecote", "temp_mancais:acima", "vibracao:acima"),
                  acoes=("Medir vibração e temperatura com a máquina em vazio.",
                         "Conferir a lubrificação do cabeçote.",
                         "Programar a troca dos rolamentos.")),
            Falha("Fixação deficiente na placa", "Castanhas gastas ou pressão baixa deixam a peça escorregar ou sair de centro.",
                  id="fixacao_placa", evidencias=("peca_escorrega", "acabamento_ruim"),
                  acoes=("Conferir a pressão de fixação da placa.",
                         "Trocar castanhas gastas.",
                         "Limpar a placa e as castanhas.")),
        ),
    ),
    Equipamento(
        tag="RT-01", nome="Retificadora plana", tipo="retificadora", setor="usinagem", x=540, y=244,
        funcao="Dá acabamento fino e tolerâncias apertadas removendo material com um rebolo abrasivo.",
        variaveis=(
            Variavel("vibracao_rebolo", "Vibração do cabeçote do rebolo"),
            Variavel("potencia_rebolo", "Potência do motor do rebolo"),
            Variavel("temp_fluido", "Temperatura do fluido de corte"),
            Variavel("vazao_fluido", "Vazão do fluido de corte"),
        ),
        sintomas=(
            Sintoma("ondulacoes", "Ondulações ou marcas regulares na superfície", ("ondula", "facet", "marcas")),
            Sintoma("manchas_queima", "Manchas de queima (coloração) na peça", ("queima", "mancha", "azulad", "colorac")),
            Sintoma("aspecto_espelhado", "Rebolo com aspecto espelhado ou carregado de material", ("espelhad", "empastad", "carregad")),
            Sintoma("peca_quente", "Peça muito quente ou deformando", ("quente", "deform", "empen")),
        ),
        falhas=(
            Falha("Rebolo desbalanceado", "Vibração e ondulações regulares na superfície retificada.",
                  id="rebolo_desbalanceado", evidencias=("ondulacoes", "vibracao_rebolo:acima"),
                  acoes=("Balancear o rebolo no flange.",
                         "Dressar o rebolo.",
                         "Conferir a montagem do rebolo.")),
            Falha("Rebolo espelhado ou empastado", "Os grãos perdem o corte; a potência sobe e a peça aquece.",
                  id="rebolo_espelhado", evidencias=("aspecto_espelhado", "potencia_rebolo:acima", "peca_quente"),
                  acoes=("Dressar o rebolo.",
                         "Rever a especificação do rebolo para o material.",
                         "Ajustar avanço e profundidade de passe.")),
            Falha("Queima de retificação", "O superaquecimento local mancha a peça e altera a dureza da superfície.",
                  id="queima", evidencias=("manchas_queima", "peca_quente", "potencia_rebolo:acima"),
                  acoes=("Reduzir a profundidade de passe.",
                         "Dressar o rebolo.",
                         "Conferir a refrigeração na zona de corte.")),
            Falha("Refrigeração insuficiente", "Pouco fluido na região de corte, com risco de queima e deformação térmica.",
                  id="refrigeracao", evidencias=("vazao_fluido:abaixo", "temp_fluido:acima", "manchas_queima"),
                  acoes=("Limpar bicos e filtros do fluido.",
                         "Conferir nível e concentração do fluido.",
                         "Verificar a bomba de fluido.")),
        ),
    ),
    Equipamento(
        tag="FC-01", nome="Furadeira de coluna", tipo="furadeira", setor="usinagem", x=750, y=244,
        funcao="Faz furos com broca; o cabeçote e a mesa ficam presos a uma coluna vertical.",
        variaveis=(
            Variavel("corrente_motor", "Corrente do motor"),
            Variavel("vibracao", "Vibração do cabeçote"),
            Variavel("rotacao", "Rotação do eixo sob carga"),
        ),
        sintomas=(
            Sintoma("furo_rebarba", "Furo com rebarba ou acabamento ruim", ("rebarba", "acabament")),
            Sintoma("broca_danificada", "Broca quebrada ou lascada", ("broca quebr", "quebrou", "lascad")),
            Sintoma("cheiro_borracha", "Cheiro de borracha queimada", ("borracha", "cheiro", "queimad")),
            Sintoma("correia_chiando", "Correia chiando ou patinando", ("correia", "chiand", "patin")),
            Sintoma("furo_ovalizado", "Furo ovalizado ou fora de posição", ("ovaliz", "oval", "fora de posic")),
            Sintoma("batimento", "Broca girando com batimento visível", ("batiment", "balanc")),
            Sintoma("motor_quente", "Motor muito quente ao toque", ("motor quente", "esquent", "superaquec")),
        ),
        falhas=(
            Falha("Desgaste ou quebra da broca", "Furo com rebarba, esforço maior no avanço e ruído de corte.",
                  id="broca", evidencias=("furo_rebarba", "broca_danificada", "corrente_motor:acima"),
                  acoes=("Trocar ou reafiar a broca.",
                         "Conferir rotação e avanço para o material.",
                         "Usar fluido de corte.")),
            Falha("Correia patinando ou gasta", "A rotação cai sob carga e surge cheiro de borracha queimada.",
                  id="correia", evidencias=("correia_chiando", "cheiro_borracha", "rotacao:abaixo"),
                  acoes=("Ajustar a tensão da correia.",
                         "Trocar a correia se estiver gasta ou trincada.")),
            Falha("Folga no eixo ou no mandril", "Furo ovalizado ou fora de posição e batimento visível na broca.",
                  id="folga_eixo", evidencias=("furo_ovalizado", "batimento", "vibracao:acima"),
                  acoes=("Medir o batimento do mandril com relógio comparador.",
                         "Trocar o mandril ou ajustar a folga do eixo.",
                         "Conferir a fixação da peça e da mesa.")),
            Falha("Superaquecimento do motor", "Uso contínuo com carga alta ou ventilação obstruída.",
                  id="motor", evidencias=("motor_quente", "corrente_motor:acima"),
                  acoes=("Limpar a ventilação do motor.",
                         "Reduzir o regime de trabalho contínuo.",
                         "Medir a corrente e o isolamento do motor.")),
        ),
    ),
    # ===== Utilidades =====
    Equipamento(
        tag="CP-01", nome="Compressor de ar", tipo="compressor", setor="utilidades", x=62, y=460,
        funcao="Produz o ar comprimido que alimenta as ferramentas pneumáticas e os atuadores da fábrica.",
        variaveis=(
            Variavel("pressao_rede", "Pressão de descarga e da rede"),
            Variavel("temp_oleo", "Temperatura do óleo"),
            Variavel("corrente_motor", "Corrente do motor"),
            Variavel("tempo_carga", "Tempo em carga no ciclo"),
        ),
        sintomas=(
            Sintoma("chiado_ar", "Chiado de ar escapando na rede ou nas ferramentas", ("chiad", "assobi", "escapand", "vazamento de ar", "vazando ar")),
            Sintoma("carga_constante", "Compressor quase sem parar ou entrando em carga a toda hora", ("nao para", "toda hora", "sem parar", "sempre ligad")),
            Sintoma("alarme_temperatura", "Alarme ou desligamento por temperatura", ("alarme", "desarm", "temperatura alta")),
            Sintoma("oleo_no_ar", "Óleo saindo junto com o ar comprimido", ("oleo no ar", "nevoa", "oleo na rede", "ferramenta com oleo")),
            Sintoma("radiador_sujo", "Radiador ou entrada de ar sujos ou obstruídos", ("radiador", "poeira", "obstru", "sujo")),
            Sintoma("nao_carrega", "Não entra em carga ou não alivia", ("nao carrega", "nao alivia", "nao enche", "nao pega pressao")),
        ),
        falhas=(
            Falha("Vazamento de ar", "Na rede ou no compressor: ele passa mais tempo em carga para manter a pressão.",
                  id="vazamento_ar",
                  evidencias=("chiado_ar", "carga_constante", "tempo_carga:acima", "pressao_rede:abaixo"),
                  acoes=("Procurar vazamentos com a fábrica parada (pelo som ou com espuma).",
                         "Trocar conexões e mangueiras com vazamento.",
                         "Medir o tempo em carga com a rede sem consumo.")),
            Falha("Superaquecimento", "Radiador sujo, pouco óleo ou ventilação ruim elevam a temperatura do óleo.",
                  id="superaquecimento", evidencias=("alarme_temperatura", "temp_oleo:acima", "radiador_sujo"),
                  acoes=("Limpar o radiador e conferir o ventilador.",
                         "Conferir nível e estado do óleo.",
                         "Melhorar a ventilação da sala.")),
            Falha("Elemento separador saturado", "Arraste de óleo para a rede e queda de pressão.",
                  id="separador", evidencias=("oleo_no_ar", "pressao_rede:abaixo"),
                  acoes=("Trocar o elemento separador ar-óleo.",
                         "Conferir a linha de retorno de óleo do separador.")),
            Falha("Válvula de admissão travada", "O compressor não entra em carga ou não alivia quando deveria.",
                  id="valvula_admissao", evidencias=("nao_carrega", "corrente_motor:abaixo", "pressao_rede:abaixo"),
                  acoes=("Verificar a válvula de admissão e o atuador.",
                         "Conferir a solenoide e o controlador de pressão.")),
        ),
        bases=(BASE_METROPT3,),
    ),
    Equipamento(
        tag="BB-01", nome="Bomba centrífuga", tipo="bomba", setor="utilidades", x=62, y=584,
        funcao="Faz circular o fluido de refrigeração das máquinas (circuito central).",
        variaveis=(
            Variavel("pressao_succao", "Pressão de sucção"),
            Variavel("pressao_recalque", "Pressão de recalque"),
            Variavel("vazao", "Vazão"),
            Variavel("vibracao_mancais", "Vibração dos mancais"),
            Variavel("temp_mancais", "Temperatura dos mancais"),
        ),
        sintomas=(
            Sintoma("ruido_cascalho", "Ruído de cascalho ou de pedras dentro da bomba", ("cascalho", "pedra", "pedrinha", "crepit")),
            Sintoma("gotejamento_eixo", "Gotejamento ou jato de fluido no eixo", ("gotej", "pingand", "vazand", "selo")),
            Sintoma("ruido_mancal", "Ronco ou chiado vindo do mancal", ("ronco", "rolament", "mancal", "chiad")),
            Sintoma("acoplamento_gasto", "Acoplamento aquecendo ou com desgaste visível", ("acoplament", "elemento elastico")),
            Sintoma("vibracao_base", "Vibração forte ao tocar na bomba ou na base", ("vibr", "tremend")),
        ),
        falhas=(
            Falha("Cavitação", "Pressão de sucção baixa forma bolhas que implodem: ruído de cascalho e queda de vazão e de pressão.",
                  id="cavitacao",
                  evidencias=("ruido_cascalho", "pressao_succao:abaixo", "vazao:abaixo", "pressao_recalque:abaixo"),
                  acoes=("Conferir o nível do reservatório e o filtro de sucção.",
                         "Abrir totalmente a válvula de sucção.",
                         "Verificar se a temperatura do fluido subiu.")),
            Falha("Falha de rolamento", "Vibração e temperatura sobem no mancal, e o ruído muda com o tempo.",
                  id="rolamento", evidencias=("ruido_mancal", "vibracao_mancais:acima", "temp_mancais:acima"),
                  acoes=("Medir vibração e temperatura e acompanhar a tendência.",
                         "Conferir a lubrificação dos mancais.",
                         "Programar a troca dos rolamentos.")),
            Falha("Vazamento no selo mecânico", "Gotejamento ou jato de fluido no eixo da bomba.",
                  id="selo", evidencias=("gotejamento_eixo",),
                  acoes=("Trocar o selo mecânico.",
                         "Verificar se a bomba trabalhou a seco.")),
            Falha("Desalinhamento motor-bomba", "Vibração alta no acoplamento e desgaste precoce de rolamentos e selo.",
                  id="desalinhamento", evidencias=("acoplamento_gasto", "vibracao_base", "vibracao_mancais:acima"),
                  acoes=("Alinhar motor e bomba (régua, relógio comparador ou laser).",
                         "Conferir a base e os chumbadores.")),
        ),
        bases=(BASE_CWRU,),
    ),
    # ===== Expedição =====
    Equipamento(
        tag="ET-01", nome="Esteira transportadora", tipo="esteira", setor="expedicao", x=646, y=520,
        funcao="Leva as peças prontas até a doca de expedição.",
        variaveis=(
            Variavel("velocidade", "Velocidade da correia"),
            Variavel("corrente_motor", "Corrente do motorredutor"),
            Variavel("temp_rolos", "Temperatura de tambores e roletes"),
        ),
        sintomas=(
            Sintoma("correia_lateral", "Correia correndo para um lado ou roçando na estrutura", ("para o lado", "pro lado", "rocand", "desalinh", "torta")),
            Sintoma("correia_patina", "Correia para ou patina com carga", ("patin", "escorreg", "para com carga")),
            Sintoma("rolete_travado", "Rolete travado ou rangendo", ("rolete", "travad", "rangend")),
            Sintoma("correia_danificada", "Bordas desfiadas, emenda abrindo ou cortes na correia", ("desfiad", "emenda", "rasg", "cortad")),
            Sintoma("cheiro_queimado", "Cheiro de borracha queimada", ("queimad", "borracha", "cheiro")),
        ),
        falhas=(
            Falha("Desalinhamento da correia", "A correia corre para um lado e roça na estrutura.",
                  id="desalinhamento", evidencias=("correia_lateral",),
                  acoes=("Alinhar tambores e roletes.",
                         "Ajustar os roletes guia.",
                         "Limpar o material acumulado nos tambores.")),
            Falha("Patinação no tambor de acionamento", "Tensão baixa ou tambor gasto: a correia para com carga.",
                  id="patinacao", evidencias=("correia_patina", "velocidade:abaixo", "cheiro_queimado"),
                  acoes=("Ajustar a tensão da correia.",
                         "Conferir o revestimento do tambor de acionamento.",
                         "Evitar sobrecarga na esteira.")),
            Falha("Rolete travado", "Aquece, desgasta a correia e aumenta o consumo do motor.",
                  id="rolete_travado", evidencias=("rolete_travado", "temp_rolos:acima", "corrente_motor:acima"),
                  acoes=("Trocar o rolete travado.",
                         "Conferir a lubrificação dos mancais dos tambores.")),
            Falha("Desgaste ou rasgo da correia", "Bordas desfiadas, emendas abrindo ou cortes na cobertura.",
                  id="desgaste_correia", evidencias=("correia_danificada", "correia_lateral"),
                  acoes=("Reparar ou refazer a emenda.",
                         "Trocar a correia se o dano for extenso.",
                         "Corrigir a causa (desalinhamento ou roçamento).")),
        ),
    ),
)
EQUIPAMENTOS_POR_TAG = {e.tag: e for e in EQUIPAMENTOS}


# ---------- consultas ----------

def sem_acentos(texto: str) -> str:
    return "".join(c for c in unicodedata.normalize("NFD", texto) if unicodedata.category(c) != "Mn")


def buscar_equipamento(tag: str) -> Equipamento | None:
    """Procura pela tag, sem diferenciar maiúsculas ("cp-01" ou "CP-01")."""
    return EQUIPAMENTOS_POR_TAG.get(tag.strip().upper())


def equipamentos_por_setor() -> list[tuple[Setor, list[Equipamento]]]:
    """Setores que têm equipamentos, na ordem do cadastro."""
    grupos = [(s, [e for e in EQUIPAMENTOS if e.setor == s.id]) for s in SETORES]
    return [(s, itens) for s, itens in grupos if itens]


def _validar_cadastro() -> None:
    """Falha cedo (ao iniciar o servidor) se o cadastro ou a base de conhecimento tiver erro."""
    if len(EQUIPAMENTOS_POR_TAG) != len(EQUIPAMENTOS):
        raise ValueError("Há tags repetidas em EQUIPAMENTOS.")
    for e in EQUIPAMENTOS:
        if e.tipo not in TIPOS:
            raise ValueError(f"{e.tag}: tipo '{e.tipo}' sem desenho. Opções: {', '.join(TIPOS)}")
        if e.setor not in SETORES_POR_ID:
            raise ValueError(f"{e.tag}: setor '{e.setor}' não existe.")
        if e.ia_ativa:
            continue  # diagnóstico pelo modelo treinado, sem regras
        for grupo in (e.falhas, e.sintomas, e.variaveis):
            nomes = [item.id for item in grupo]
            if "" in nomes or len(set(nomes)) != len(nomes):
                raise ValueError(f"{e.tag}: ids vazios ou repetidos em {nomes}")
        usados = set()
        for f in e.falhas:
            if not f.evidencias or not f.acoes:
                raise ValueError(f"{e.tag}/{f.id}: toda falha precisa de evidências e ações.")
            usados.update(ev.ref for ev in e.evidencias(f))
        sobrando = {s.id for s in e.sintomas} | {v.id for v in e.variaveis}
        if sobrando - usados:
            raise ValueError(f"{e.tag}: sinais ou leituras sem uso em nenhuma falha: {sorted(sobrando - usados)}")


_validar_cadastro()
