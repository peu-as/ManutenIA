"""Fase 2 — características físicas calculadas a partir dos sensores.

Todas são fórmulas fixas (não aprendem nada dos dados), então podem ser
aplicadas antes da separação treino/teste sem risco de vazamento.
"""

import math

import pandas as pd

from services.limpeza_sensores import SENSORES


# Características originais e as criadas pela equipe.
FISICAS = ["potencia_w", "delta_t_k", "desgaste_x_torque"]
QUALIDADE = ["qualidade_L", "qualidade_M", "qualidade_H"]
TODAS = SENSORES + FISICAS + QUALIDADE


def criar_caracteristicas(dados: pd.DataFrame) -> pd.DataFrame:
    """Recebe as colunas limpas dos sensores e devolve a tabela de entrada do modelo.

    - potencia_w: potência mecânica no eixo, P = T · ω = torque · rotação · 2π/60.
    - delta_t_k: diferença entre a temperatura do processo e a do ar.
      Pouca diferença significa que o calor não está sendo dissipado.
    - desgaste_x_torque: esforço acumulado na ferramenta (min · N·m).
    - qualidade_L/M/H: variante do produto em colunas 0/1 (one-hot com
      categorias fixas, para que uma única linha nova gere as mesmas colunas).
    """
    faltantes = (set(SENSORES) | {"qualidade"}) - set(dados.columns)
    if faltantes:
        raise ValueError(f"Colunas ausentes: {sorted(faltantes)}")

    saida = dados[SENSORES].astype(float).copy()
    saida["potencia_w"] = saida["torque_nm"] * saida["rotacao_rpm"] * 2 * math.pi / 60
    saida["delta_t_k"] = saida["temp_processo_k"] - saida["temp_ar_k"]
    saida["desgaste_x_torque"] = saida["desgaste_min"] * saida["torque_nm"]

    qualidade = dados["qualidade"].astype(str).str.strip().str.upper()
    for nivel in ["L", "M", "H"]:
        saida[f"qualidade_{nivel}"] = (qualidade == nivel).astype(int)
    return saida[TODAS]
