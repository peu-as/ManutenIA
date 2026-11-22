# ManutenIA — Classificação de falhas em máquinas-ferramenta

**Projeto 3 · Programação para Engenharia Mecânica (ENMEC0170) · DMEC · UFS · 26.2**

Equipe: Pedro Henrique Araujo Santos, Guilherme Sousa Moraes e Ruan Martins dos Santos.
Baseado no projeto didático SaudeIA (prof. Wilson Luciano).

O ManutenIA classifica o **tipo de falha** de uma fresadora de duas formas:

1. **Pelos sensores** (temperatura do ar e do processo, rotação, torque, desgaste da ferramenta), com o dataset público AI4I 2020.
2. **Pelo relato do operador** (texto livre), com TF-IDF, como no SaudeIA.

Classes: `sem_falha`, `desgaste_ferramenta`, `dissipacao_calor`, `falha_potencia`, `sobrecarga`.

> Projeto acadêmico. Os dados de sensores são sintéticos e os relatos são fictícios; o modelo não deve ser usado para decisões reais de manutenção.

## Estrutura

```text
manutenia/
├── dados/
│   ├── brutos/           # ai4i2020.csv (original, não alterar) e relatos_manutencao.csv
│   └── processados/      # gerados pelos scripts de limpeza
├── docs/                 # decisões de limpeza e resultados de cada fase
├── relatorio/            # figuras e tabelas de métricas geradas pelos scripts
├── main_api.py           # aplicação FastAPI
├── templates/, static/   # página HTML, CSS e QR Code
├── services/             # limpeza, análise exploratória, características, treino e avaliação
├── tests/                # testes com pytest
├── model/                # modelos salvos (gerados pelo salvar_modelos, fora do Git)
├── preparar.ps1          # prepara tudo (ambiente, dados, modelos, testes)
├── iniciar.ps1           # abre o app
└── requirements.txt
```

## Passo a passo no VS Code (Windows)

**Antes de começar:** instale o [Python 3.12](https://www.python.org/downloads/) marcando a opção *Add python.exe to PATH*, e o [VS Code](https://code.visualstudio.com/) com a extensão *Python*.

1. **Extraia** o `Codigo.zip` numa pasta sem acentos, por exemplo `C:\Projetos\manutenia`.
2. No VS Code, **File → Open Folder** e escolha essa pasta.
3. Abra o terminal: **Terminal → New Terminal** (ele já abre como PowerShell, na pasta do projeto).
4. **Libere os scripts** só para este terminal:
   ```powershell
   Set-ExecutionPolicy -Scope Process -ExecutionPolicy RemoteSigned
   ```
5. **Prepare tudo de uma vez** (ambiente, bibliotecas, dados, modelos e testes; uns 3 a 5 minutos na primeira vez):
   ```powershell
   .\preparar.ps1
   ```
   No fim deve aparecer `57 passed` e "Tudo pronto!".
6. **Abra o app** (o navegador abre sozinho em http://127.0.0.1:8000):
   ```powershell
   .\iniciar.ps1
   ```
   Para mostrar no celular pela mesma rede Wi-Fi: `.\iniciar.ps1 -Rede` e leia o QR Code no rodapé da página. Para encerrar: `Ctrl+C`.

Os passos 1 a 5 são feitos **uma vez só**. No dia da apresentação, basta abrir a pasta no VS Code, liberar os scripts (passo 4) e rodar `.\iniciar.ps1`.

### Problemas comuns

| Mensagem | Solução |
|---|---|
| `py não é reconhecido` / `python não é reconhecido` | Reinstale o Python marcando *Add python.exe to PATH* e reabra o VS Code |
| `a execução de scripts foi desabilitada` | Rode o comando do passo 4 e tente de novo |
| `Modelos ausentes` na página ou no terminal | Rode `.\preparar.ps1` |
| `[Errno 10048]` / porta em uso | Já tem um servidor aberto: feche o outro terminal ou pressione `Ctrl+C` nele |
| Celular não abre o endereço do QR Code | Confira se estão na mesma rede e libere o Python no Firewall do Windows quando ele perguntar |

### Comandos individuais (o que o `preparar.ps1` faz)

```powershell
py -3.12 -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt

python -m services.limpeza_sensores      # Fase 1: limpeza dos sensores
python -m services.limpeza_relatos       # Fase 1: limpeza dos relatos
python -m services.analise_exploratoria  # Fase 1: figuras
python -m services.treinamento_sensores  # Fase 2: comparação e avaliação
python -m services.treinamento_relatos   # Fase 2: comparação e avaliação
python -m services.salvar_modelos        # Fase 3: grava os modelos em model/
python -m services.previsao              # Fase 3: exemplos de previsão sem retreinar
python -m pytest -q                      # 57 testes automatizados
python -m uvicorn main_api:app --reload --host 127.0.0.1 --port 8000
```

Os resultados estão explicados em `docs/` (decisões de limpeza, resultados dos modelos e incrementos).

## Aplicação web

```powershell
python -m uvicorn main_api:app --reload --host 127.0.0.1 --port 8000
```

- Aplicação: http://127.0.0.1:8000 (sensores com exemplos prontos, relato do operador, previsão combinada, previsão em lote, histórico)
- Métricas: http://127.0.0.1:8000/metricas
- Documentação da API (Swagger): http://127.0.0.1:8000/docs
- Saúde do servidor: http://127.0.0.1:8000/api/saude

| Rota | Método | Função |
|---|---|---|
| `/` | GET | Página principal |
| `/prever/sensores`, `/prever/relato` | POST | Formulários; respondem com redirecionamento 303 (POST/Redirect/GET), então atualizar a página não reenvia os dados |
| `/api/prever/sensores` | POST | JSON com as 6 leituras → falha prevista |
| `/api/prever/relato` | POST | JSON `{"texto": ...}` → falha prevista |
| `/prever/combinado` | POST | Sensores + relato juntos (média ponderada 60/40) |
| `/prever/lote` | POST | Envia um CSV de leituras e baixa o resultado |
| `/exemplo_lote.csv` | GET | CSV de exemplo para o lote |
| `/metricas` | GET | Painel com as métricas dos modelos e o uso do sistema |
| `/api/saude` | GET | Servidor no ar e modelos carregados |

Erros de entrada voltam como 422 com mensagem clara; sem os modelos, a API responde 503 e a página explica o comando que falta. Para abrir no celular na mesma rede, inicie com `--host 0.0.0.0` e leia o QR Code do rodapé. Não exponha o servidor de desenvolvimento à internet.

## Modelos salvos (`model/`)

| Arquivo | Conteúdo |
|---|---|
| `modelo_sensores.json` | XGBoost dos sensores, no formato próprio da biblioteca |
| `modelo_relatos.joblib` | Pipeline de texto completo (limpeza do TF-IDF + regressão logística) |
| `metadados.json` | Ordem das classes, colunas de entrada, faixas físicas válidas e métricas de teste |

Os arquivos são gerados por `salvar_modelos` e não vão para o Git. A previsão (`services/previsao.py`) valida as entradas antes de prever: campos obrigatórios, números, faixas físicas, qualidade L/M/H, processo mais quente que o ar e relato entre 1 e 500 caracteres. Só carregue arquivos `.joblib` gerados pela própria equipe.

## Créditos

- Dataset de sensores: Matzka, S. (2020). *AI4I 2020 Predictive Maintenance Dataset*. UCI Machine Learning Repository. <https://archive.ics.uci.edu/dataset/601/ai4i+2020+predictive+maintenance+dataset>
- Projeto base: SaudeIA, Wilson Luciano, DMEC/UFS (licença MIT).
- Bibliotecas: pandas, NumPy, scikit-learn, XGBoost, matplotlib, FastAPI, Uvicorn, Jinja2, qrcode, pytest.
