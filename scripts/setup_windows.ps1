$ErrorActionPreference = "Stop"
$Root = Split-Path -Parent $PSScriptRoot
Set-Location $Root
if (-not (Get-Command python -ErrorAction SilentlyContinue)) {
    throw "Python não encontrado. Instale Python 3.11 ou superior e habilite o PATH."
}
python -m venv .venv
& .\.venv\Scripts\python.exe -m pip install --upgrade pip
& .\.venv\Scripts\python.exe -m pip install -r requirements-dev.txt
Write-Host "Ambiente virtual preparado em $Root\.venv"
Write-Host "Execute: .\.venv\Scripts\python.exe -m unittest discover -s agents/tests -v"
