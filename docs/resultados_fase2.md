# Resultados da Fase 2 — treino e avaliação

Base para as seções "Treinamento", "Métricas" e "Resultados" do relatório.
Todos os números saem de `python -m services.treinamento_sensores` e
`python -m services.treinamento_relatos` (semente 42, reproduzíveis).

## Método (igual para os dois modelos)

1. Separação **70% treino / 30% teste, estratificada** (cada falha mantém sua proporção no teste), feita antes de qualquer ajuste.
2. Comparação dos modelos candidatos **só no treino**, com validação cruzada de 5 partes.
3. Escolha pelo **F1 macro** da validação cruzada. O F1 macro dá o mesmo peso a cada classe; a acurácia não serve aqui porque 96,7% dos registros são "sem falha".
4. O modelo escolhido é treinado no treino inteiro e medido **uma única vez** no teste.

## 1. Modelo de sensores (AI4I 2020)

### Características criadas pela equipe

| Característica | Fórmula | Por quê |
|---|---|---|
| `potencia_w` | torque × rotação × 2π/60 | Falha de potência acontece com potência muito alta ou muito baixa |
| `delta_t_k` | T processo − T ar | Pouca diferença = calor não está sendo dissipado |
| `desgaste_x_torque` | desgaste × torque | Esforço acumulado na ferramenta, ligado à sobrecarga |
| `qualidade_L/M/H` | one-hot da variante do produto | Modelo precisa de números; categorias fixas, sem aprender dos dados |

São fórmulas fixas, então não causam vazamento. O XGBoost (árvores) não precisa de escalonamento; a regressão logística precisa, e o `StandardScaler` dela fica dentro do pipeline, ajustado só no treino.

### Comparação dos candidatos

| Modelo | F1 macro (validação cruzada) | F1 macro (teste) | Acurácia (teste) |
|---|---:|---:|---:|
| Referência: sempre "sem_falha" | 0,197 | 0,197 | 0,967 |
| Regressão logística | 0,610 ± 0,016 | 0,624 | 0,953 |
| XGBoost só com sensores originais | 0,658 ± 0,023 | 0,726 | 0,987 |
| XGBoost + características físicas | 0,735 ± 0,016 | 0,776 | 0,991 |
| **XGBoost + características físicas + pesos (escolhido)** | **0,756 ± 0,017** | **0,808** | **0,993** |

Leituras importantes:
- A referência mostra por que acurácia engana: 96,7% de acerto sem detectar nenhuma falha.
- As **características físicas** foram o maior ganho (+0,08 de F1 macro na validação cruzada). Elas aparecem como as três variáveis mais importantes do modelo (`importancia_sensores.png`).
- Os **pesos nas classes raras** (raiz do peso balanceado) somaram mais +0,02.

### Desempenho por classe no teste (modelo escolhido)

| Classe | Precisão | Recall | F1 | Exemplos no teste |
|---|---:|---:|---:|---:|
| sem_falha | 0,996 | 0,997 | 0,996 | 2.899 |
| falha_potencia | 0,933 | 1,000 | 0,966 | 28 |
| sobrecarga | 1,000 | 1,000 | 1,000 | 26 |
| dissipacao_calor | 0,970 | 1,000 | 0,985 | 32 |
| desgaste_ferramenta | 0,125 | 0,077 | 0,095 | 13 |

**Limitação principal:** o modelo quase não detecta desgaste da ferramenta (1 de 13). No AI4I, essa falha é sorteada num momento aleatório entre ~200 e 240 min de uso, então os sensores dizem "ferramenta velha", mas não *quando* ela vai falhar. É um limite dos dados, não um erro de código. Na prática, a resposta de engenharia é trocar a ferramenta preventivamente antes de ~200 min. Esse ponto rende uma boa discussão na apresentação.

## 2. Modelo de texto (relatos do operador)

203 relatos (cerca de 40 por classe), 61 no teste.

| Modelo | F1 macro (validação cruzada) | F1 macro (teste) |
|---|---:|---:|
| TF-IDF + Naive Bayes | 0,790 ± 0,057 | 0,829 |
| **TF-IDF + Regressão logística (escolhido)** | **0,823 ± 0,048** | **0,910** |
| TF-IDF + XGBoost | 0,488 ± 0,079 | 0,640 |


Leituras importantes:
- O **XGBoost foi o pior em texto**. Com poucos exemplos e milhares de colunas quase sempre zero, árvores aprendem mal; modelos lineares funcionam melhor. Por isso o projeto usa modelos diferentes para sensores e para texto.
- Todos os 5 erros no teste são relatos "sem_falha" classificados como falha, por exemplo *"acabamento das peças excelente e **sem rebarbas**"* → desgaste. O TF-IDF não entende negação: vê "rebarbas" e associa a desgaste. Ideia de melhoria: pares de palavras com "sem" e mais relatos normais que citem peças e sensores.
- Os relatos são escritos pela equipe e o teste tem só 61 frases, então o 0,91 é otimista; a validação cruzada (0,82 ± 0,05) é a estimativa mais honesta.

## Figuras geradas (`relatorio/figuras/`)

- `matriz_confusao_sensores.png`, `importancia_sensores.png`
- `matriz_confusao_relatos.png`
