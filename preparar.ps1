# ManutenIA - preparacao completa do projeto (rodar uma vez, no terminal do VS Code)
# Uso:  .\preparar.ps1
# Se o Windows bloquear scripts, rode antes:
#   Set-ExecutionPolicy -Scope Process -ExecutionPolicy RemoteSigned

$ErrorActionPreference = "Stop"
Set-Location $PSScriptRoot

function Passo($texto) { Write-Host "`n==> $texto" -ForegroundColor Cyan }
function Rodar($comando) {
    Write-Host "    $comando" -ForegroundColor DarkGray
    Invoke-Expression $comando
    if ($LASTEXITCODE -ne 0) { throw "Falhou: $comando" }
}

Passo "1/5 Criando o ambiente virtual (.venv)"
if (-not (Test-Path ".venv\Scripts\python.exe")) {
    if (Get-Command py -ErrorAction SilentlyContinue) { Rodar "py -3.12 -m venv .venv" }
    else { Rodar "python -m venv .venv" }
} else { Write-Host "    .venv ja existe, mantendo." }
$py = ".\.venv\Scripts\python.exe"

Passo "2/5 Instalando as bibliotecas (pode levar alguns minutos)"
Rodar "$py -m pip install --upgrade pip"
Rodar "$py -m pip install -r requirements.txt"

Passo "3/5 Limpando os dados e gerando as figuras"
Rodar "$py -m services.limpeza_sensores"
Rodar "$py -m services.limpeza_relatos"
Rodar "$py -m services.analise_exploratoria"

Passo "4/5 Treinando, avaliando e salvando os modelos"
Rodar "$py -m services.treinamento_sensores"
Rodar "$py -m services.treinamento_relatos"
Rodar "$py -m services.salvar_modelos"

Passo "5/5 Rodando os testes automatizados"
Rodar "$py -m pytest -q"

Write-Host "`nTudo pronto! Para abrir o app, rode:  .\iniciar.ps1" -ForegroundColor Green
