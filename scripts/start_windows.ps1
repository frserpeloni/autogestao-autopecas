$ErrorActionPreference = "Stop"
$Root = Split-Path -Parent $PSScriptRoot
Set-Location $Root
$Python = Join-Path $Root ".venv\Scripts\python.exe"
if (-not (Test-Path $Python)) {
    throw "Ambiente não preparado. Execute primeiro: .\scripts\setup_windows.ps1"
}
$env:AUTOGESTAO_ENV = "development"
$env:AUTOGESTAO_AUTO_CREATE_SCHEMA = "false"
# Fixar o banco de homologação antes de executar o Alembic.
# Assim, migração e API sempre apontam para o mesmo arquivo SQLite.
$env:AUTOGESTAO_DATABASE_URL = "sqlite:///./data/autogestao_dev.sqlite3"
New-Item -ItemType Directory -Force -Path (Join-Path $Root "data") | Out-Null
Write-Host "Aplicando migrações versionadas do banco..." -ForegroundColor Cyan
& $Python -m alembic upgrade head
if ($LASTEXITCODE -ne 0) { throw "Falha ao aplicar as migrações do banco. O servidor não será iniciado." }
if (-not $env:AUTOGESTAO_AUTH_SECRET) {
    $rng = [System.Security.Cryptography.RandomNumberGenerator]::Create()
    $secretBytes = New-Object byte[] 48
    try {
        $rng.GetBytes($secretBytes)
        $env:AUTOGESTAO_AUTH_SECRET = [Convert]::ToBase64String($secretBytes)
    }
    finally {
        [Array]::Clear($secretBytes, 0, $secretBytes.Length)
        $rng.Dispose()
    }
}
Write-Host "SERMAX AUTOGESTÃO iniciando em http://localhost:8765" -ForegroundColor Green
Write-Host "Para outros computadores da rede, use o IP local deste computador na porta 8765."
& $Python -m uvicorn backend.app.main:app --host 0.0.0.0 --port 8765
