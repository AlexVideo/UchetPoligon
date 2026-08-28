$ErrorActionPreference = "Stop"

$projectRoot = Split-Path -Parent $MyInvocation.MyCommand.Path
Set-Location -LiteralPath $projectRoot

$python = Join-Path $projectRoot ".venv\Scripts\python.exe"
if (-not (Test-Path -LiteralPath $python)) {
    throw "Run start_uchet_poligon.bat first to create the Python environment."
}

$version = (& $python -c "from core.version import __version__; print(__version__)").Trim()
if ($LASTEXITCODE -ne 0 -or -not $version) {
    throw "Could not determine the application version."
}

$env:PYINSTALLER_CONFIG_DIR = Join-Path $projectRoot ".pyinstaller-cache"
$bundle = Join-Path $projectRoot "dist\UchetPoligon-$version"
$zip = Join-Path $projectRoot "dist\UchetPoligon-$version.zip"

Write-Host "Checking build tools..."
& $python -c "import PyInstaller, openpyxl, PyQt6"
if ($LASTEXITCODE -ne 0) {
    Write-Host "Installing missing build tools..."
    & $python -m pip --disable-pip-version-check install -r requirements-build.txt
    if ($LASTEXITCODE -ne 0) {
        throw "Could not install build tools."
    }
}

Write-Host "Building UchetPoligon.exe..."
& $python -m PyInstaller --clean --noconfirm UchetPoligon.spec
if ($LASTEXITCODE -ne 0) {
    throw "PyInstaller failed."
}

$dataTarget = Join-Path $bundle "data"
New-Item -ItemType Directory -Path $dataTarget -Force | Out-Null

$sourceDatabase = Join-Path $projectRoot "data\uchet.db"
if (Test-Path -LiteralPath $sourceDatabase) {
    Copy-Item -LiteralPath $sourceDatabase -Destination (Join-Path $dataTarget "uchet.db") -Force
}

Copy-Item -LiteralPath (Join-Path $projectRoot "README.md") -Destination $bundle -Force
Copy-Item -LiteralPath (Join-Path $projectRoot "CHANGELOG.md") -Destination $bundle -Force

$exe = Join-Path $bundle "UchetPoligon.exe"
$smokeTest = Start-Process `
    -FilePath $exe `
    -ArgumentList "--smoke-test" `
    -WorkingDirectory $bundle `
    -Wait `
    -PassThru
if ($smokeTest.ExitCode -ne 0) {
    throw "The built EXE failed its smoke test."
}

Compress-Archive -Path $bundle -DestinationPath $zip -CompressionLevel Optimal -Force

Write-Host ""
Write-Host "Build completed:"
Write-Host "  $exe"
Write-Host "  $zip"
