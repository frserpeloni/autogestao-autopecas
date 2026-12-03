$ErrorActionPreference = "Stop"
$Root = Split-Path -Parent $PSScriptRoot
Set-Location $Root
$Python = Join-Path $Root ".venv\Scripts\python.exe"
if (-not (Test-Path $Python)) { throw "Ambiente virtual ausente. Execute scripts\setup_windows.ps1 primeiro." }
& $Python -m unittest discover -s agents/tests -v
if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }
