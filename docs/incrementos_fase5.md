# Incrementos da equipe (Fase 5)

Funcionalidades implementadas **além do exemplo SaudeIA**. Todas estão funcionando no app e cobertas por testes automatizados (`tests/test_incrementos.py`). Esta lista serve para a seção "Incrementos da equipe" do relatório e para o critério 10 da avaliação.

| Incremento | O que faz | Onde está |
|---|---|---|
| Dataset real de Engenharia Mecânica | Troca sintomas por falhas de fresadora (AI4I 2020, 10.000 leituras) | `services/limpeza_sensores.py` |
| Características físicas | Potência no eixo, ΔT processo − ar e desgaste × torque; deram o maior ganho do modelo (+0,08 de F1 macro) | `services/caracteristicas.py` |
| Tratamento de classes raras | Pesos maiores para as falhas (só 3,3% dos dados) e avaliação por F1 macro em vez de acurácia | `services/treinamento_sensores.py` |
| Comparação de modelos com validação cruzada | 5 candidatos para sensores e 3 para texto, escolhidos sem olhar o teste | Fase 2 e página `/metricas` |
| Dois modelos no mesmo app | Sensores (XGBoost) e relato do operador (TF-IDF + regressão logística) | `services/previsao.py` |
| **Previsão combinada** | Junta sensores e relato (média ponderada 60/40 das probabilidades) e avisa quando as duas fontes discordam | botão "Combinar sensores + relato" |
| **Previsão em lote** | Envia um CSV com várias máquinas e baixa o resultado; linhas inválidas recebem a mensagem de erro sem parar o lote; aceita CSV do Excel (ponto e vírgula) | seção "Previsão em lote", `/exemplo_lote.csv` |
| **Painel de métricas** | Página com comparação dos modelos, métricas por classe, matrizes de confusão, importância das variáveis e gráfico de uso do sistema | `/metricas` |
| Ação de manutenção sugerida | Cada falha prevista vem com uma recomendação prática | `services/previsao.py` |
| Validação física das entradas | Recusa leituras impossíveis com mensagem clara (torque negativo, processo mais frio que o ar etc.) | `services/previsao.py` |
| Exemplos prontos para a demonstração | Botões que preenchem leituras típicas de cada falha | página inicial |

## Experimento que não entrou: tratamento de negação

O modelo de texto erra frases como "acabamento excelente e **sem rebarbas**" (vê "rebarbas" e prevê desgaste). Testamos marcar a palavra depois de "sem/não/nenhum" (ex.: `sem nao_rebarbas`).

| Versão | F1 macro (validação cruzada) | F1 macro (teste) |
|---|---:|---:|
| Sem tratamento (mantida) | 0,823 ± 0,048 | 0,910 |
| Com tratamento de negação | 0,820 ± 0,037 | 0,929 |

No teste melhorou um pouco, mas na validação cruzada ficou igual (diferença menor que o desvio). Pela regra do projeto, a decisão é tomada pela validação cruzada, então **não adotamos**. É um bom exemplo, para a apresentação, de por que não escolher pelo resultado do teste.

## Ideia opcional não implementada

Assistente com IA generativa (como o chat das Aulas 04 e 05) explicando a falha prevista. Ficou de fora porque exige chave paga da OpenAI e internet durante a demonstração.
