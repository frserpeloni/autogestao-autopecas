$ErrorActionPreference = "Stop"
$AppRoot = Split-Path -Parent $PSScriptRoot
$InstallRoot = Split-Path -Parent $AppRoot
$Python = Join-Path $InstallRoot "runtime\python.exe"
$DataRoot = Join-Path $env:LOCALAPPDATA "SERMAX AUTOGESTAO\data"
$DatabasePath = Join-Path $DataRoot "autogestao.sqlite3"

if (-not (Test-Path $Python)) { throw "Python interno do SERMAX não encontrado. Reinstale a versão atual." }
if (-not (Test-Path $DatabasePath)) { throw "Banco local não encontrado. Nenhum dado foi alterado." }

$running = Get-CimInstance Win32_Process | Where-Object {
    $_.ProcessId -ne $PID -and
    $_.CommandLine -and
    $_.CommandLine.Contains($AppRoot) -and
    $_.Name -match "python|powershell|pwsh"
}
if ($running) { throw "Feche o SERMAX AUTOGESTÃO antes de recuperar a senha. Nenhum dado foi alterado." }

$company = Read-Host "Código da empresa [tiger]"
if ([string]::IsNullOrWhiteSpace($company)) { $company = "tiger" }
$username = Read-Host "Usuário administrador [admin]"
if ([string]::IsNullOrWhiteSpace($username)) { $username = "admin" }
$securePassword = Read-Host "Nova senha do administrador, mínimo 12 caracteres" -AsSecureString
$ptr = [IntPtr]::Zero
try {
    $ptr = [Runtime.InteropServices.Marshal]::SecureStringToBSTR($securePassword)
    $password = [Runtime.InteropServices.Marshal]::PtrToStringBSTR($ptr)
    if ($password.Length -lt 12) { throw "A senha precisa ter pelo menos 12 caracteres." }

    $env:AUTOGESTAO_ENV = "production"
    $env:AUTOGESTAO_DATABASE_URL = "sqlite:///" + ($DatabasePath -replace "\\", "/")
    $env:PYTHONPATH = $AppRoot
    $env:AUTOGESTAO_BOOTSTRAP_COMPANY = $company.Trim()
    $env:AUTOGESTAO_BOOTSTRAP_USERNAME = $username.Trim()
    $env:AUTOGESTAO_BOOTSTRAP_PASSWORD = $password

    Push-Location $AppRoot
    try {
        & $Python (Join-Path $PSScriptRoot "reset_admin_password.py")
        if ($LASTEXITCODE -ne 0) { throw "A recuperação não foi concluída." }
    }
    finally { Pop-Location }
    Write-Host "Recuperação concluída. Abra o SERMAX e entre com a nova senha." -ForegroundColor Green
}
finally {
    Remove-Item Env:AUTOGESTAO_BOOTSTRAP_COMPANY,Env:AUTOGESTAO_BOOTSTRAP_USERNAME,Env:AUTOGESTAO_BOOTSTRAP_PASSWORD -ErrorAction SilentlyContinue
    if ($ptr -ne [IntPtr]::Zero) { [Runtime.InteropServices.Marshal]::ZeroFreeBSTR($ptr) }
    $password = $null
}
