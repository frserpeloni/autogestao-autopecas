$ErrorActionPreference = "Stop"
$Root = Split-Path -Parent $PSScriptRoot
$Dist = Join-Path $Root "dist"
$Stage = Join-Path $env:TEMP ("sermax-autogestao-installer-" + [guid]::NewGuid().ToString("N"))
$App = Join-Path $Stage "app"
$Runtime = Join-Path $Stage "runtime"
$Payload = Join-Path $Stage "payload.zip"
$Setup = Join-Path $Dist "SERMAX-AUTOGESTAO-INSTALAR.exe"
$Portable = Join-Path $Dist "SERMAX-AUTOGESTAO-PORTATIL.zip"
$PythonVersion = "3.12.10"
$EmbeddedUrl = "https://www.python.org/ftp/python/$PythonVersion/python-$PythonVersion-embed-amd64.zip"

New-Item -ItemType Directory -Force -Path $Dist, $App, $Runtime | Out-Null
try {
    Get-ChildItem -LiteralPath $Root -Force |
        Where-Object { $_.Name -notin @(".git", ".venv", "data", "dist", "__pycache__", "node_modules", ".pytest_cache", ".mypy_cache", "agents", "tests") } |
        ForEach-Object { Copy-Item -LiteralPath $_.FullName -Destination $App -Recurse -Force }

    $EmbeddedZip = Join-Path $Stage "python-embedded.zip"
    Invoke-WebRequest -Uri $EmbeddedUrl -OutFile $EmbeddedZip
    Expand-Archive -LiteralPath $EmbeddedZip -DestinationPath $Runtime -Force

    $SitePackages = Join-Path $Runtime "Lib\site-packages"
    New-Item -ItemType Directory -Force -Path $SitePackages | Out-Null
    python -m pip install --disable-pip-version-check --only-binary=:all: --target $SitePackages --platform win_amd64 --python-version 3.12 --implementation cp --abi cp312 -r (Join-Path $Root "requirements.txt")
    if ($LASTEXITCODE -ne 0) { throw "Falha ao preparar as dependências do runtime interno." }

    @("python312.zip", ".", "..\app", "Lib\site-packages", "import site") |
        Set-Content -LiteralPath (Join-Path $Runtime "python312._pth") -Encoding Ascii

    $PortableStage = Join-Path $Stage "portable"
    New-Item -ItemType Directory -Force -Path $PortableStage | Out-Null
    Copy-Item -LiteralPath $App -Destination $PortableStage -Recurse -Force
    Copy-Item -LiteralPath $Runtime -Destination $PortableStage -Recurse -Force
    if (Test-Path $Portable) { Remove-Item -LiteralPath $Portable -Force }
    Compress-Archive -Path (Join-Path $PortableStage "*") -DestinationPath $Portable -CompressionLevel Optimal

    Compress-Archive -Path (Join-Path $PortableStage "*") -DestinationPath $Payload -CompressionLevel Optimal
    $InstallSource = Join-Path $Stage "installer-source"
    New-Item -ItemType Directory -Force -Path $InstallSource | Out-Null
    Copy-Item -LiteralPath $Payload -Destination (Join-Path $InstallSource "payload.zip") -Force
    Copy-Item -LiteralPath (Join-Path $PSScriptRoot "install_windows.cmd") -Destination (Join-Path $InstallSource "install_windows.cmd") -Force

    $Sed = Join-Path $Stage "sermax-installer.sed"
    $SourcePath = $InstallSource.Replace("\", "\\")
    $SetupPath = $Setup.Replace("\", "\\")
    @"
[Version]
Class=IEXPRESS
SEDVersion=3
[Options]
PackagePurpose=InstallApp
ShowInstallProgramWindow=1
HideExtractAnimation=1
UseLongFileName=1
InsideCompressed=1
CAB_FixedSize=0
CAB_ResvCodeSigning=0
RebootMode=N
InstallPrompt=
DisplayLicense=
FinishMessage=SERMAX AUTOGESTAO instalado.
TargetName=$SetupPath
FriendlyName=SERMAX AUTOGESTAO
AppLaunched=install_windows.cmd
PostInstallCmd=<None>
AdminQuietInstCmd=
UserQuietInstCmd=
SourceFiles=SourceFiles
[SourceFiles]
SourceFiles0=$SourcePath
[SourceFiles0]
%FILE0%=
%FILE1%=
[Strings]
FILE0="payload.zip"
FILE1="install_windows.cmd"
"@ | Set-Content -LiteralPath $Sed -Encoding Ascii

    $IExpress = Join-Path $env:WINDIR "System32\iexpress.exe"
    if (-not (Test-Path $IExpress)) { throw "IExpress não está disponível neste runner Windows." }
    & $IExpress /N /Q $Sed
    if ($LASTEXITCODE -ne 0 -or -not (Test-Path $Setup)) {
        Write-Host "IExpress exit code: $LASTEXITCODE"
        if (Test-Path $Setup) { Remove-Item -LiteralPath $Setup -Force }
        throw "Falha ao gerar o instalador autoextraível. Consulte o log detalhado do IExpress em $env:TEMP. "
    }

    & (Join-Path $Runtime "python.exe") -c "import fastapi, sqlalchemy, alembic, uvicorn; print('runtime-ok')"
    if ($LASTEXITCODE -ne 0) { throw "O runtime interno não conseguiu importar as dependências principais." }
    Write-Host "Instalador gerado: $Setup" -ForegroundColor Green
    Write-Host "Pacote portátil gerado: $Portable" -ForegroundColor Green
}
finally {
    if (Test-Path $Stage) { Remove-Item -LiteralPath $Stage -Recurse -Force }
}
