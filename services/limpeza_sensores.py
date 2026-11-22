"""Fase 1 — limpeza reproduzível dos dados de sensores (AI4I 2020).

Lê o CSV original sem alterá-lo, renomeia as colunas para português,
resolve as inconsistências de rótulo documentadas em docs/decisoes_dados.md
e grava um CSV tratado com uma única coluna-alvo: ``tipo_falha``.
"""

from pathlib import Path

import pandas as pd


RAIZ = Path(__file__).resolve().parents[1]
ORIGEM = RAIZ / "dados" / "brutos" / "ai4i2020.csv"
DESTINO = RAIZ / "dados" / "processados" / "sensores_limpo.csv"

# Nomes originais -> nomes em português, sem espaços nem unidades entre colchetes.
COLUNAS = {
    "UDI": "id",
    "Product ID": "produto",
    "Type": "qualidade",
    "Air temperature [K]": "temp_ar_k",
    "Process temperature [K]": "temp_processo_k",
    "Rotational speed [rpm]": "rotacao_rpm",
    "Torque [Nm]": "torque_nm",
    "Tool wear [min]": "desgaste_min",
    "Machine failure": "falha_maquina",
}
MODOS = ["TWF", "HDF", "PWF", "OSF", "RNF"]

# Quando uma linha tem mais de um modo de falha, fica o primeiro desta lista.
# Ordem escolhida pela equipe: falhas de carga (potência, sobrecarga) antes das
# térmicas e do desgaste. É uma decisão discutível e está documentada.
PRIORIDADE = [
    ("PWF", "falha_potencia"),
    ("OSF", "sobrecarga"),
    ("HDF", "dissipacao_calor"),
    ("TWF", "desgaste_ferramenta"),
]
CLASSES = ["sem_falha"] + [nome for _, nome in PRIORIDADE]

# Faixas fisicamente plausíveis. Valores fora delas indicam erro de leitura,
# não defeito real; valores extremos DENTRO delas são mantidos.
FAIXAS = {
    "temp_ar_k": (250.0, 350.0),
    "temp_processo_k": (250.0, 400.0),
    "rotacao_rpm": (0.0, 10000.0),
    "torque_nm": (0.0, 200.0),
    "desgaste_min": (0.0, 1000.0),
}
SENSORES = list(FAIXAS)


def definir_rotulo(linha: pd.Series) -> str | None:
    """Converte os indicadores binários de falha em um único rótulo.

    Retorna ``None`` quando a linha é inconsistente e não pode ser rotulada.
    """
    for modo, nome in PRIORIDADE:
        if linha[modo] == 1:
            return nome
    # Só RNF (falha aleatória, sem relação com os sensores) ou nenhum modo.
    if linha["falha_maquina"] == 0:
        return "sem_falha"
    # Máquina marcada como falha, mas sem modo previsível: rótulo desconhecido.
    return None


def preparar_dados(origem: Path = ORIGEM) -> tuple[pd.DataFrame, dict]:
    """Lê, valida, limpa e retorna os dados e os indicadores de qualidade."""
    if not origem.is_file():
        raise FileNotFoundError(f"Arquivo não encontrado: {origem}")

    # utf-8-sig remove o BOM que vem no início do arquivo original.
    bruto = pd.read_csv(origem, encoding="utf-8-sig")
    faltantes = (set(COLUNAS) | set(MODOS)) - set(bruto.columns)
    if faltantes:
        raise ValueError(f"Colunas ausentes: {sorted(faltantes)}")

    dados = bruto.rename(columns=COLUNAS)
    total_inicial = len(dados)

    # 1) Ausentes nos sensores ou nos rótulos: não há como imputar o rótulo.
    obrigatorias = SENSORES + ["qualidade", "falha_maquina"] + MODOS
    dados = dados.dropna(subset=obrigatorias)
    removidos_ausentes = total_inicial - len(dados)

    # 2) Duplicatas exatas de leitura (ignorando o id, que é sempre único).
    antes = len(dados)
    dados = dados.drop_duplicates(subset=[c for c in dados.columns if c != "id"])
    duplicatas = antes - len(dados)

    # 3) Leituras fisicamente impossíveis (erro de sensor ou digitação).
    dentro = pd.Series(True, index=dados.index)
    for coluna, (minimo, maximo) in FAIXAS.items():
        dentro &= dados[coluna].between(minimo, maximo)
    fora_faixa = int((~dentro).sum())
    dados = dados[dentro]

    # 4) Qualidade do produto deve ser L, M ou H.
    dados["qualidade"] = dados["qualidade"].astype(str).str.strip().str.upper()
    qualidade_invalida = int((~dados["qualidade"].isin(["L", "M", "H"])).sum())
    dados = dados[dados["qualidade"].isin(["L", "M", "H"])]

    # 5) Inconsistências de rótulo, contadas antes de resolver.
    soma_modos = dados[MODOS].sum(axis=1)
    multiplos_modos = int((dados[["TWF", "HDF", "PWF", "OSF"]].sum(axis=1) > 1).sum())
    rnf_sem_falha = int(((dados["RNF"] == 1) & (dados["falha_maquina"] == 0)).sum())
    falha_sem_modo = int(((dados["falha_maquina"] == 1) & (soma_modos == 0)).sum())

    dados["tipo_falha"] = dados.apply(definir_rotulo, axis=1)
    sem_rotulo = int(dados["tipo_falha"].isna().sum())
    dados = dados.dropna(subset=["tipo_falha"])

    # id e produto são identificadores: não podem virar característica do modelo.
    dados = dados[["qualidade"] + SENSORES + ["tipo_falha"]].reset_index(drop=True)

    indicadores = {
        "registros_brutos": total_inicial,
        "removidos_ausentes": removidos_ausentes,
        "duplicatas_removidas": duplicatas,
        "removidos_fora_da_faixa_fisica": fora_faixa,
        "removidos_qualidade_invalida": qualidade_invalida,
        "linhas_com_varios_modos_resolvidas_por_prioridade": multiplos_modos,
        "rnf_sem_falha_tratadas_como_sem_falha": rnf_sem_falha,
        "removidos_falha_sem_modo_identificavel": sem_rotulo,
        "falha_sem_nenhum_modo_no_original": falha_sem_modo,
        "registros_finais": len(dados),
        "classes": dados["tipo_falha"].nunique(),
    }
    return dados, indicadores


def main() -> None:
    dados, indicadores = preparar_dados()
    DESTINO.parent.mkdir(parents=True, exist_ok=True)
    dados.to_csv(DESTINO, index=False, encoding="utf-8")

    print("=== RELATÓRIO DE QUALIDADE — SENSORES (AI4I 2020) ===")
    for nome, valor in indicadores.items():
        print(f"{nome}: {valor}")
    print("\nDistribuição das classes:")
    print(dados["tipo_falha"].value_counts().to_string())
    print(f"\nArquivo gerado: {DESTINO}")


if __name__ == "__main__":
    main()
