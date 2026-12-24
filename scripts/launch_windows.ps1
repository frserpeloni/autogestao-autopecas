$ErrorActionPreference = "Stop"
$AppRoot = Split-Path -Parent $PSScriptRoot
$InstallRoot = Split-Path -Parent $AppRoot
$Python = Join-Path $InstallRoot "runtime\python.exe"
if (-not (Test-Path $Python)) { throw "Runtime Python interno não encontrado. Reinstale o SERMAX AUTOGESTÃO." }

$DataRoot = Join-Path $env:LOCALAPPDATA "SERMAX AUTOGESTAO\data"
New-Item -ItemType Directory -Force -Path $DataRoot | Out-Null
$DatabasePath = Join-Path $DataRoot "autogestao.sqlite3"
$env:AUTOGESTAO_DATABASE_URL = "sqlite:///" + ($DatabasePath -replace "\\", "/")
$env:AUTOGESTAO_ENV = "production"
Remove-Item Env:AUTOGESTAO_AUTO_CREATE_SCHEMA -ErrorAction SilentlyContinue

$SecretPath = Join-Path $DataRoot "auth.secret"
if (-not (Test-Path $SecretPath)) {
    $rng = [System.Security.Cryptography.RandomNumberGenerator]::Create()
    $bytes = New-Object byte[] 48
    try {
        $rng.GetBytes($bytes)
        [System.IO.File]::WriteAllText($SecretPath, [Convert]::ToBase64String($bytes), [System.Text.UTF8Encoding]::new($false))
    } finally {
        [Array]::Clear($bytes, 0, $bytes.Length)
        $rng.Dispose()
    }
}
$env:AUTOGESTAO_AUTH_SECRET = (Get-Content -LiteralPath $SecretPath -Raw).Trim()
if ($env:AUTOGESTAO_AUTH_SECRET.Length -lt 32) { throw "O segredo local está inválido. Faça backup do banco e solicite suporte." }

Set-Location $AppRoot
Write-Host "Preparando o banco local..." -ForegroundColor Green
& $Python -m alembic upgrade head
if ($LASTEXITCODE -ne 0) { throw "Falha ao atualizar o banco de dados. Seus dados foram preservados." }

$UserCount = & $Python -c "from sqlalchemy import select; from backend.app.database import SessionLocal; from backend.app.models import User; db=SessionLocal(); print('1' if db.scalar(select(User.id).limit(1)) is not None else '0'); db.close()"
if ($LASTEXITCODE -ne 0) { throw "Não foi possível verificar o primeiro acesso." }
if (($UserCount | Out-String).Trim() -eq "0" -and $env:SERMAX_SMOKE_TEST -ne "1") {
    Write-Host "Primeiro acesso. Vamos cadastrar o administrador da Tiger Auto Peças." -ForegroundColor Cyan
    $Company = Read-Host "Código da empresa [tiger]"
    if ([string]::IsNullOrWhiteSpace($Company)) { $Company = "tiger" }
    $Username = Read-Host "Usuário administrador [admin]"
    if ([string]::IsNullOrWhiteSpace($Username)) { $Username = "admin" }
    $SecurePassword = Read-Host "Defina uma senha com pelo menos 12 caracteres" -AsSecureString
    $PasswordPtr = [Runtime.InteropServices.Marshal]::SecureStringToBSTR($SecurePassword)
    try { $env:AUTOGESTAO_BOOTSTRAP_PASSWORD = [Runtime.InteropServices.Marshal]::PtrToStringBSTR($PasswordPtr) }
    finally { [Runtime.InteropServices.Marshal]::ZeroFreeBSTR($PasswordPtr) }
    $env:AUTOGESTAO_BOOTSTRAP_COMPANY = $Company
    $env:AUTOGESTAO_BOOTSTRAP_USERNAME = $Username
    try {
        & $Python (Join-Path $AppRoot "scripts\bootstrap_admin.py")
        if ($LASTEXITCODE -ne 0) { throw "Falha no cadastro inicial. Confira os dados e tente novamente." }
    } finally {
        Remove-Item Env:AUTOGESTAO_BOOTSTRAP_PASSWORD -ErrorAction SilentlyContinue
        Remove-Item Env:AUTOGESTAO_BOOTSTRAP_COMPANY -ErrorAction SilentlyContinue
        Remove-Item Env:AUTOGESTAO_BOOTSTRAP_USERNAME -ErrorAction SilentlyContinue
    }
}
Write-Host "SERMAX AUTOGESTÃO disponível em http://127.0.0.1:8765" -ForegroundColor Green
Write-Host "Mantenha esta janela aberta enquanto utilizar o sistema."
if ($env:SERMAX_SMOKE_TEST -ne "1") {
    Start-Sleep -Seconds 2
    Start-Process "http://127.0.0.1:8765"
}
& $Python -m uvicorn backend.app.main:app --host 127.0.0.1 --port 8765
