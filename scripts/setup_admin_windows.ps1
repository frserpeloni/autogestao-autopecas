$ErrorActionPreference = "Stop"
$Root = Split-Path -Parent $PSScriptRoot
Set-Location $Root
$Python = Join-Path $Root ".venv\Scripts\python.exe"
if (-not (Test-Path $Python)) {
    throw "Ambiente não preparado. Execute primeiro setup_windows."
}
$env:AUTOGESTAO_ENV = "development"
$env:AUTOGESTAO_AUTO_CREATE_SCHEMA = "false"
$env:AUTOGESTAO_DATABASE_URL = "sqlite:///./data/autogestao_dev.sqlite3"
New-Item -ItemType Directory -Force -Path (Join-Path $Root "data") | Out-Null

$company = Read-Host "Código da empresa (padrão: tiger)"
if ([string]::IsNullOrWhiteSpace($company)) { $company = "tiger" }
$username = Read-Host "Usuário administrador (padrão: admin)"
if ([string]::IsNullOrWhiteSpace($username)) { $username = "admin" }
$securePassword = Read-Host "Defina a senha do administrador (mínimo 12 caracteres)" -AsSecureString
$ptr = [Runtime.InteropServices.Marshal]::SecureStringToBSTR($securePassword)
try {
    $password = [Runtime.InteropServices.Marshal]::PtrToStringBSTR($ptr)
    if ($password.Length -lt 12) { throw "A senha precisa ter pelo menos 12 caracteres." }
    $env:AUTOGESTAO_BOOTSTRAP_COMPANY = $company.Trim()
    $env:AUTOGESTAO_BOOTSTRAP_USERNAME = $username.Trim()
    $env:AUTOGESTAO_BOOTSTRAP_PASSWORD = $password
    & $Python (Join-Path $Root "scripts\bootstrap_admin.py")
    if ($LASTEXITCODE -ne 0) { throw "Não foi possível cadastrar o administrador." }
    Write-Host "Cadastro concluído. Inicie o SERMAX AUTOGESTÃO." -ForegroundColor Green
}
finally {
    Remove-Item Env:AUTOGESTAO_BOOTSTRAP_COMPANY -ErrorAction SilentlyContinue
    Remove-Item Env:AUTOGESTAO_BOOTSTRAP_USERNAME -ErrorAction SilentlyContinue
    Remove-Item Env:AUTOGESTAO_BOOTSTRAP_PASSWORD -ErrorAction SilentlyContinue
    if ($ptr -ne [IntPtr]::Zero) { [Runtime.InteropServices.Marshal]::ZeroFreeBSTR($ptr) }
    $password = $null
}
