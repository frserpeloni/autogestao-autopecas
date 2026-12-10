$ErrorActionPreference = "Stop"
$Root = Split-Path -Parent $PSScriptRoot
$Dist = Join-Path $Root "dist"
$Stage = Join-Path $env:TEMP ("sermax-autogestao-package-" + [guid]::NewGuid().ToString("N"))
$Zip = Join-Path $Dist "SERMAX-AUTOGESTAO-HOMOLOGACAO.zip"

New-Item -ItemType Directory -Force -Path $Stage | Out-Null
New-Item -ItemType Directory -Force -Path $Dist | Out-Null

try {
    Get-ChildItem -LiteralPath $Root -Force |
        Where-Object { $_.Name -notin @(".git", ".venv", "data", "dist", "__pycache__", "node_modules", ".pytest_cache", ".secrets", "secrets") } |
        ForEach-Object { Copy-Item -LiteralPath $_.FullName -Destination $Stage -Recurse -Force }

    # Never distribute local environment files or private keys.
    Get-ChildItem -LiteralPath $Stage -File -Recurse -Force |
        Where-Object {
            ($_.Name -eq ".env" -or ($_.Name -like ".env.*" -and $_.Name -ne ".env.example")) -or
            $_.Extension -in @(".pem", ".key")
        } |
        Remove-Item -Force

    # Remove generated Python and test caches at every nesting level.
    Get-ChildItem -LiteralPath $Stage -Directory -Recurse -Force |
        Where-Object { $_.Name -in @("__pycache__", ".pytest_cache", ".mypy_cache") } |
        Sort-Object { $_.FullName.Length } -Descending |
        ForEach-Object { Remove-Item -LiteralPath $_.FullName -Recurse -Force }

    Get-ChildItem -LiteralPath $Stage -File -Recurse -Force |
        Where-Object { $_.Extension -in @(".pyc", ".pyo") } |
        Remove-Item -Force

    if (Test-Path $Zip) { Remove-Item -LiteralPath $Zip -Force }
    Compress-Archive -Path (Join-Path $Stage "*") -DestinationPath $Zip -CompressionLevel Optimal
    Write-Host "Pacote de homologação gerado: $Zip" -ForegroundColor Green
    Write-Host "O pacote não inclui banco de dados, ambiente virtual ou credenciais locais."
}
finally {
    if (Test-Path $Stage) { Remove-Item -LiteralPath $Stage -Recurse -Force }
}
