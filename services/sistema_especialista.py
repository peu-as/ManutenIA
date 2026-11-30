"""Sistema especialista do ManutenIA (IA simbólica, baseada em regras).

Para os equipamentos sem modelo treinado, a base de conhecimento (services/equipamentos.py)
liga cada falha às suas evidências típicas: sinais que o técnico observa e leituras fora
do normal. O motor de inferência compara o que o técnico informou com essas evidências:

    aderência = (evidências confirmadas − evidências contrariadas) ÷ evidências da falha

A aderência vai de 0 a 1 e NÃO é uma probabilidade: é a fração das evidências típicas da
falha que foi confirmada, descontadas as que foram negadas. Cada hipótese vem com a
explicação (o que confirmou, o que contrariou) e com o que ainda falta verificar.

O relato em texto livre também é lido: palavras-chave de cada sinal (sem acento) marcam
o sinal, a menos que venham negadas ("sem ruído", "não vaza", "nem alarme").
"""

from __future__ import annotations

import re

from services.equipamentos import ESTADOS, Equipamento, sem_acentos

NEGACOES = {"sem", "nao", "nem", "nenhum", "nenhuma", "nunca"}
JANELA_NEGACAO = 3  # palavras antes do termo que podem negá-lo


class DadosInvalidos(ValueError):
    """Entrada que não corresponde à base de conhecimento do equipamento."""


def _palavras(texto: str) -> list[str]:
    return re.findall(r"[a-z0-9]+", sem_acentos(texto or "").lower())


def reconhecer_no_relato(e: Equipamento, relato: str) -> list[str]:
    """Ids dos sinais citados no relato, na ordem do cadastro.

    Cada palavra-chave pode ter mais de um termo ("nao segura"); cada termo é o começo
    de uma palavra do relato ("vibr" reconhece "vibração" e "vibrando").
    """
    tokens = _palavras(relato)
    achados = []
    for s in e.sintomas:
        if any(_ocorre(tokens, termo.split()) for termo in s.palavras):
            achados.append(s.id)
    return achados


def _ocorre(tokens: list[str], partes: list[str]) -> bool:
    n = len(partes)
    for i in range(len(tokens) - n + 1):
        if all(tokens[i + j].startswith(partes[j]) for j in range(n)):
            anteriores = tokens[max(0, i - JANELA_NEGACAO):i]
            if partes[0] in NEGACOES or not NEGACOES.intersection(anteriores):
                return True
    return False


def diagnosticar(e: Equipamento, variaveis: dict[str, str] | None = None,
                 sintomas: list[str] | None = None, ausentes: list[str] | None = None,
                 relato: str = "") -> dict:
    """Ordena as falhas do equipamento pela aderência às evidências informadas."""
    if e.ia_ativa:
        raise DadosInvalidos(f"{e.tag} usa o modelo treinado, não o sistema especialista.")

    ids_sintomas = {s.id for s in e.sintomas}
    ids_variaveis = {v.id for v in e.variaveis}
    leituras = {}
    for ref, estado in (variaveis or {}).items():
        if ref not in ids_variaveis:
            raise DadosInvalidos(f"Leitura desconhecida para {e.tag}: '{ref}'.")
        if estado in ("", "nao_medido", None):
            continue
        if estado not in ESTADOS:
            raise DadosInvalidos(f"Estado inválido para '{ref}': use abaixo, normal ou acima.")
        leituras[ref] = estado
    marcados = set(sintomas or [])
    negados = set(ausentes or [])
    desconhecidos = (marcados | negados) - ids_sintomas
    if desconhecidos:
        raise DadosInvalidos(f"Sinais desconhecidos para {e.tag}: {', '.join(sorted(desconhecidos))}.")

    reconhecidos = [s for s in reconhecer_no_relato(e, relato) if s not in marcados and s not in negados]
    observados = marcados | set(reconhecidos)
    nomes_sintomas = {s.id: s.nome for s in e.sintomas}
    nomes_variaveis = {v.id: v.nome for v in e.variaveis}

    hipoteses, descartadas = [], []
    for ordem, falha in enumerate(e.falhas):
        confirmadas, contrarias, verificar = [], [], []
        evidencias = e.evidencias(falha)
        for ev in evidencias:
            if ev.tipo == "sintoma":
                destino = confirmadas if ev.ref in observados else contrarias if ev.ref in negados else verificar
            else:
                lida = leituras.get(ev.ref)
                destino = verificar if lida is None else confirmadas if lida == ev.estado else contrarias
            destino.append(ev)
        if not confirmadas:
            continue
        aderencia = max(0, len(confirmadas) - len(contrarias)) / len(evidencias)
        item = {
            "id": falha.id,
            "nome": falha.nome,
            "descricao": falha.descricao,
            "aderencia": round(aderencia, 3),
            "confirmadas": [ev.rotulo for ev in confirmadas],
            "contrarias": [ev.rotulo for ev in contrarias],
            "a_verificar": [{"tipo": ev.tipo, "ref": ev.ref, "estado": ev.estado, "rotulo": ev.rotulo,
                             "nome": nomes_variaveis[ev.ref] if ev.tipo == "variavel" else ev.rotulo}
                            for ev in verificar],
            "acoes": list(falha.acoes),
            "_ordem": (-aderencia, -len(confirmadas), ordem),
        }
        (hipoteses if aderencia > 0 else descartadas).append(item)

    hipoteses.sort(key=lambda h: h["_ordem"])
    for h in hipoteses + descartadas:
        del h["_ordem"]
    return {
        "tipo": "especialista",
        "equipamento": e.tag,
        "hipoteses": hipoteses,
        "descartadas": [h["nome"] for h in descartadas],
        "reconhecidos_no_relato": [{"id": s, "nome": nomes_sintomas[s]} for s in reconhecidos],
        "evidencias_informadas": len(leituras) + len(observados) + len(negados),
        "sem_indicios": not hipoteses,
        "nota_seguranca": e.nota_seguranca,
    }


def resumo_entrada(variaveis: dict[str, str], sintomas: list[str], relato: str) -> str:
    """Texto curto do que foi informado, para o histórico."""
    partes = []
    leituras = [f"{k}={v}" for k, v in (variaveis or {}).items() if v in ESTADOS]
    if leituras:
        partes.append("leituras: " + ", ".join(leituras))
    if sintomas:
        partes.append("sinais: " + ", ".join(sintomas))
    if relato and relato.strip():
        partes.append("relato: " + relato.strip()[:80])
    return " | ".join(partes)[:200] or "sem dados"
