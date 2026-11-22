"""Testes da Fase 2: características, separação sem vazamento e treino."""

import math

import pandas as pd
import pytest

from services import treinamento_relatos, treinamento_sensores
from services.caracteristicas import TODAS, criar_caracteristicas
from services.limpeza_sensores import CLASSES


def leitura(**valores) -> pd.DataFrame:
    base = {"qualidade": "M", "temp_ar_k": 300.0, "temp_processo_k": 310.0,
            "rotacao_rpm": 1500.0, "torque_nm": 40.0, "desgaste_min": 100.0}
    base.update(valores)
    return pd.DataFrame([base])


def test_caracteristicas_fisicas():
    X = criar_caracteristicas(leitura())
    assert list(X.columns) == TODAS
    assert X.loc[0, "potencia_w"] == pytest.approx(40 * 1500 * 2 * math.pi / 60)  # ≈ 6283 W
    assert X.loc[0, "delta_t_k"] == pytest.approx(10.0)
    assert X.loc[0, "desgaste_x_torque"] == pytest.approx(4000.0)
    assert X.loc[0, ["qualidade_L", "qualidade_M", "qualidade_H"]].tolist() == [0, 1, 0]


def test_caracteristicas_coluna_ausente():
    with pytest.raises(ValueError):
        criar_caracteristicas(leitura().drop(columns="torque_nm"))


def test_conversao_de_classes_ida_e_volta():
    numeros = treinamento_sensores.para_numero(CLASSES)
    assert list(treinamento_sensores.para_nome(numeros)) == CLASSES


def test_separacao_estratificada_sem_sobreposicao():
    X, y = treinamento_sensores.carregar_dados()
    X_tr, X_te, y_tr, y_te = treinamento_sensores.separar(X, y)
    assert set(X_tr.index).isdisjoint(X_te.index)
    assert len(X_te) / len(X) == pytest.approx(0.30, abs=0.01)
    # Cada falha aparece no teste com quase a mesma proporção do total.
    for classe in CLASSES:
        assert (y_te == classe).mean() == pytest.approx((y == classe).mean(), abs=0.002)


def test_xgboost_treina_e_preve_classes_validas():
    X, y = treinamento_sensores.carregar_dados()
    amostra = X.sample(1500, random_state=0)
    candidato = treinamento_sensores.candidatos()[-1]  # XGBoost + físicas + pesos
    modelo = candidato.treinar(amostra, y.loc[amostra.index])
    previsto = candidato.prever(modelo, X.head(20))
    assert set(previsto) <= set(CLASSES)


def test_tfidf_aprende_so_com_treino():
    modelo = treinamento_relatos.candidatos()["TF-IDF + Regressão logística"]()
    treino = pd.Series(["motor quente", "ferramenta gasta", "eixo travou",
                        "inversor desarmou", "tudo normal"])
    modelo.fit(treino, pd.Series(CLASSES[::-1]))
    vocabulario = modelo.named_steps["tfidf"].vocabulary_
    assert "quente" in vocabulario
    # Palavra que só existe no teste não entra no vocabulário (sem vazamento).
    modelo.predict(pd.Series(["palavra_inedita no teste"]))
    assert "palavra_inedita" not in vocabulario


def test_modelo_de_texto_completo():
    resultado = treinamento_relatos.executar(gerar_arquivos=False)
    # Com ~40 relatos por classe, o modelo escolhido deve passar bem do acaso (0,2).
    assert resultado["final"]["f1_macro"] > 0.6
