$ErrorActionPreference = "Stop"
$Root = Split-Path -Parent $PSScriptRoot
Set-Location $Root
$Python = Join-Path $Root ".venv\Scripts\python.exe"
if (-not (Test-Path $Python)) { throw "Ambiente virtual ausente. Execute scripts\setup_windows.ps1." }
& $Python -m alembic upgrade head
if ($LASTEXITCODE -ne 0) { throw "Falha na migração. Preserve o backup e não inicie a aplicação." }
Write-Host "Migração concluída."
