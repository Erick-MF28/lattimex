# Comercial Planner 2.0: aplicación autocontenida e instalador.
#   powershell -ExecutionPolicy Bypass -File packaging\windows\build_comercial.ps1
# Resultado: dist\ComercialPlanner\ComercialPlanner.exe, dist\ComercialPlanner-2.x.y-setup.exe y dist\usb\implementador\implementador.exe (con Inno Setup 6).
$ErrorActionPreference = "Stop"
$Root = Resolve-Path (Join-Path $PSScriptRoot "..\..")
Set-Location $Root
$Venv = Join-Path $Root ".venv-build"
if (-not (Test-Path $Venv)) { py -3.11 -m venv $Venv }
$Py = Join-Path $Venv "Scripts\python.exe"
& $Py -m pip install --upgrade pip | Out-Null
& $Py -m pip install -r requirements.txt pyinstaller ziglang
if ($LASTEXITCODE -ne 0) { throw "No se pudieron instalar las dependencias." }
# 1. Motor: SENDA5, SENDA-TW, P3L, H4, reinserción 3D y empacador de respaldo, compilados para esta máquina.
& $Py -m lattimex build
if ($LASTEXITCODE -ne 0) { throw "Falló la compilación del motor." }
# 2. Licencia en texto para el asistente de instalación.
Get-Content LICENSE -Encoding UTF8 | Set-Content packaging\windows\LICENCIA.txt -Encoding UTF8
# 3. Aplicación autocontenida.
& $Py -m PyInstaller --noconfirm --clean --distpath dist --workpath build\pyinstaller packaging\windows\comercial_planner.spec
if ($LASTEXITCODE -ne 0) { throw "Falló PyInstaller." }
# 4. Instalador.
$Iscc = @("$env:LOCALAPPDATA\Programs\Inno Setup 6\ISCC.exe", "${env:ProgramFiles(x86)}\Inno Setup 6\ISCC.exe", "$env:ProgramFiles\Inno Setup 6\ISCC.exe") |
  Where-Object { Test-Path $_ } | Select-Object -First 1
if ($Iscc) { & $Iscc packaging\windows\comercial_planner.iss; if ($LASTEXITCODE -ne 0) { throw "Falló Inno Setup." } }
else { Write-Host "Aplicación lista en dist\ComercialPlanner\. Instale Inno Setup 6 para generar el instalador." }
# 5. Herramienta del implementador (consola) para la USB: dist\usb\implementador\implementador.exe
& $Py -m PyInstaller --noconfirm --clean --distpath dist\usb --workpath build\pyinstaller_impl packaging\windows\implementador.spec
if ($LASTEXITCODE -ne 0) { throw "Falló PyInstaller (implementador)." }
# 6. Armar la USB: instalador, guía y (si existe en este equipo) el mapa ya preparado.
Copy-Item paper\guia_implementacion.pdf, paper\implementation_guide_en.pdf dist\usb -Force
Get-ChildItem dist\ComercialPlanner-*-setup.exe | Sort-Object LastWriteTime | Select-Object -Last 1 | Copy-Item -Destination dist\usb -Force
$Mapas = Join-Path $env:LOCALAPPDATA "ComercialPlanner\data\maps"
if (Test-Path $Mapas) { New-Item -ItemType Directory -Force dist\usb\mapas | Out-Null; Copy-Item "$Mapas\*" dist\usb\mapas -Force }
New-Item -ItemType Directory -Force dist\usb\implementador\plantillas | Out-Null
Copy-Item herramientas\plantillas\*.csv dist\usb\implementador\plantillas -Force
Copy-Item herramientas\LEEME.md, herramientas\PROMPT_IMAGEN_UNIDAD.md, docs\ESPECIFICACION_IMAGENES.md, docs\ESPECIFICACION_MODELO_3D.md, paper\guia_implementacion.pdf, paper\implementation_guide_en.pdf dist\usb\implementador -Force
