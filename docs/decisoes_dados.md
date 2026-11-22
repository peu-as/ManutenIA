# Decisões de limpeza dos dados (Fase 1)

Este arquivo registra cada decisão tomada na limpeza, com a justificativa.
Serve de base para a seção "Limpeza e preparação dos dados" do relatório.

## 1. Dados de sensores — AI4I 2020

**Fonte:** Matzka, S. *AI4I 2020 Predictive Maintenance Dataset*. UCI Machine Learning Repository, 2020.
<https://archive.ics.uci.edu/dataset/601/ai4i+2020+predictive+maintenance+dataset> (licença CC BY 4.0, confirmar na página ao citar).
O conjunto é **sintético**: simula uma fresadora com regras de falha baseadas em física, como é descrito pelo próprio autor.

**Original:** 10.000 linhas, 14 colunas, nenhum valor ausente, nenhuma linha duplicada.

| Variável original | Nome no projeto | Unidade | Faixa observada |
|---|---|---|---|
| Type | `qualidade` | L, M, H (baixa, média, alta) | L 60%, M 30%, H 10% |
| Air temperature | `temp_ar_k` | K | 295,3 a 304,5 |
| Process temperature | `temp_processo_k` | K | 305,7 a 313,8 |
| Rotational speed | `rotacao_rpm` | rpm | 1.168 a 2.886 |
| Torque | `torque_nm` | N·m | 3,8 a 76,6 |
| Tool wear | `desgaste_min` | min | 0 a 253 |

### Decisões

| Problema encontrado | Linhas | Decisão | Justificativa |
|---|---:|---|---|
| `UDI` e `Product ID` são identificadores | todas | Removidos das características | Não têm significado físico; usá-los seria vazamento (o modelo "decoraria" ids) |
| Mais de um modo de falha na mesma linha | 23 | Mantidas, com um único rótulo por prioridade: potência > sobrecarga > calor > desgaste | São falhas reais e raras; descartar perderia exemplos. A ordem é uma escolha da equipe e pode ser revista |
| `RNF = 1` (falha aleatória) mas `Machine failure = 0` | 18 | Rotuladas `sem_falha` | A máquina não falhou; RNF é aleatória por definição e não depende dos sensores |
| `Machine failure = 1` sem nenhum modo previsível | 9 | Removidas | Não há como saber o tipo de falha; inventar um rótulo seria pior que descartar |
| Classe RNF | 19 | Não vira classe | Falha aleatória (0,1%), impossível de prever pelos sensores |
| Valores extremos de rotação e torque | — | **Mantidos** | Estão dentro da faixa física e são justamente onde ocorrem as falhas de potência (ver `torque_x_rotacao.png`) |
| Leituras fisicamente impossíveis (ex.: torque negativo) | 0 | Seriam removidas | Regra de proteção para dados futuros; o original não tem nenhuma |

**Resultado:** 9.991 linhas, 5 classes. Falhas são só 3,3% dos dados:

| Classe | Registros |
|---|---:|
| sem_falha | 9.661 |
| dissipacao_calor | 106 |
| falha_potencia | 95 |
| sobrecarga | 86 |
| desgaste_ferramenta | 43 |

**Consequência para a Fase 2:** com classes tão desbalanceadas, acurácia engana (um modelo que sempre diz "sem falha" acerta 96,7%). Vamos usar F1 por classe, recall das falhas e matriz de confusão, separar treino e teste de forma estratificada e testar pesos nas classes raras.

### O que os gráficos mostram (`relatorio/figuras/`)

- **Dissipação de calor:** acontece com temperatura do ar alta e rotação baixa (abaixo de ~1.380 rpm).
- **Sobrecarga e desgaste:** ocorrem com a ferramenta muito usada (desgaste acima de ~180 min); a sobrecarga vem junto com torque alto (acima de ~45 N·m).
- **Falha de potência:** aparece nas duas pontas da curva torque x rotação (potência muito alta ou muito baixa). Isso sugere criar a característica `potencia_w = torque × rotação × 2π/60` na Fase 2.

## 2. Relatos de manutenção (texto)

**Fonte:** escritos pela equipe, **fictícios**, imitando anotações de operadores de uma fresadora CNC. Usam as mesmas 5 classes dos sensores.

| Problema encontrado | Linhas | Decisão |
|---|---:|---|
| Relato vazio ou só espaços | 2 | Removidos |
| Rótulo ausente | 1 | Removido |
| Rótulo escrito de outro jeito ("Desgaste da Ferramenta", "SOBRECARGA ") | 3 | Padronizados para o nome da classe |
| Mesmo texto com dois rótulos diferentes | 2 | Removidos (ambíguo) |
| Duplicatas exatas | 3 | Removidas (iriam para treino e teste ao mesmo tempo) |

**Resultado:** 203 relatos, cerca de 40 por classe (ampliado antes da Fase 2). Mais relatos, com vocabulário variado, continuam melhorando o modelo de texto.
