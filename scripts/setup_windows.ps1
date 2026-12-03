$ErrorActionPreference = "Stop"
$Root = Split-Path -Parent $PSScriptRoot
Set-Location $Root
if (-not (Get-Command python -ErrorAction SilentlyContinue)) {
    throw "Python não encontrado. Instale Python 3.11 ou superior e habilite o PATH."
}
python -m venv .venv
if ($LASTEXITCODE -ne 0) { throw "Falha ao preparar o ambiente virtual." }
$Python = Join-Path $Root ".venv\Scripts\python.exe"
& $Python -m pip install --upgrade pip
if ($LASTEXITCODE -ne 0) { throw "Falha ao atualizar o pip." }
& $Python -m pip install -r requirements.txt
if ($LASTEXITCODE -ne 0) { throw "Falha ao instalar dependências do backend." }
Write-Host "Ambiente virtual preparado em $Root\.venv"
Write-Host "Para validar: .\scripts\test_windows.ps1"
