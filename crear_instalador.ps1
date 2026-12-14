param([string]$NsisCompilerPath)

$ErrorActionPreference = 'Stop'

if (-not $NsisCompilerPath) {
    $compiler = Get-Command makensis.exe -ErrorAction SilentlyContinue
    if ($compiler) {
        $NsisCompilerPath = $compiler.Source
    } else {
        $NsisCompilerPath = Join-Path $PSScriptRoot 'build\nsis-portable\nsis-3.13\makensis.exe'
    }
}
if (-not (Test-Path -LiteralPath $NsisCompilerPath -PathType Leaf)) {
    throw 'No se encontró NSIS. Indica -NsisCompilerPath con la ruta de makensis.exe.'
}
$python = Join-Path $PSScriptRoot '.venv\Scripts\python.exe'
if (-not (Test-Path -LiteralPath $python)) { throw 'Crea el entorno .venv e instala las dependencias.' }
$build = Join-Path $PSScriptRoot 'build'
$dist = Join-Path $PSScriptRoot 'dist'
New-Item -Path $build -ItemType Directory -Force | Out-Null
$configuration = Join-Path $build 'preguntitas-release.json'
$publicKey = & $python (Join-Path $PSScriptRoot 'emitir_codigo_local.py') --public-key
if ($LASTEXITCODE -ne 0) { throw 'No se pudo preparar la firma del vendedor.' }
@{ license_public_key = $publicKey } | ConvertTo-Json | Set-Content -LiteralPath $configuration -Encoding utf8
$entry = Join-Path $PSScriptRoot 'preguntitas.pyw'
$icon = Join-Path $PSScriptRoot 'assets\EvaDestroyer.ico'
$notes = Join-Path $PSScriptRoot 'bibliografia\base_de_conocimiento_unidad_2_data_mining.md'
$examples = Join-Path $PSScriptRoot 'bibliografia\apuntes_prueba.txt'
$name = 'EvaDestroyer'

& $python -c "import comtypes.client; comtypes.client.GetModule('UIAutomationCore.dll')"
if ($LASTEXITCODE -ne 0) { throw 'No se pudo preparar la lectura de controles de Windows.' }
& $python -m PyInstaller --onedir --contents-directory EvaDestroyer-runtime --windowed --noconfirm --exclude-module numpy --hidden-import pystray._win32 `
    --name $name --icon $icon --distpath $dist --workpath $build `
    --specpath $build --paths $PSScriptRoot --collect-submodules winrt --hidden-import comtypes.gen.UIAutomationClient `
    --add-data "${configuration}:." --add-data "${icon}:assets" `
    --add-data "${notes}:bibliografia" --add-data "${examples}:bibliografia" $entry
if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }

& $NsisCompilerPath /INPUTCHARSET UTF8 (Join-Path $PSScriptRoot 'preguntitas.nsi')
if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }

$installer = Join-Path $dist "$name-Instalador.exe"
$archive = Join-Path $dist "$name-WhatsApp.zip"
Compress-Archive -LiteralPath $installer -DestinationPath $archive -Force
Write-Output $archive
