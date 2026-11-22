# ManutenIA - abre o servidor web
# Uso:  .\iniciar.ps1           (so neste computador)
#       .\iniciar.ps1 -Rede     (libera para o celular na mesma rede Wi-Fi, via QR Code)
param([switch]$Rede)

Set-Location $PSScriptRoot
$py = ".\.venv\Scripts\python.exe"
if (-not (Test-Path $py)) { Write-Host "Rode antes: .\preparar.ps1" -ForegroundColor Red; exit 1 }
if (-not (Test-Path "model\modelo_sensores.json")) { Write-Host "Modelos ausentes. Rode antes: .\preparar.ps1" -ForegroundColor Red; exit 1 }

$hostEndereco = if ($Rede) { "0.0.0.0" } else { "127.0.0.1" }
Write-Host "Abra no navegador: http://127.0.0.1:8000   (Ctrl+C para encerrar)" -ForegroundColor Green
# Abre o navegador 3 segundos depois, quando o servidor ja estiver no ar.
Start-Job { Start-Sleep -Seconds 3; Start-Process "http://127.0.0.1:8000" } | Out-Null
& $py -m uvicorn main_api:app --host $hostEndereco --port 8000
