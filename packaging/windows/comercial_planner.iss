; Instalador de Comercial Planner 2.0 (edición de implementación de LATTIMEX) · Inno Setup 6. Lo ejecuta build.ps1.
; Se instala para el usuario actual (sin permisos de administrador) en %LOCALAPPDATA%\Programs\ComercialPlanner.
; Los datos (mapa, base SQLite, archivos y resultados) quedan en %LOCALAPPDATA%\ComercialPlanner. Desde 2.0.5 el
; desinstalador pregunta si también se borran (sin preguntar, en desinstalación silenciosa, se conservan).
; Instalación limpia: sin operaciones, flota, operarios ni telemetría de ejemplo.
; Archivo en UTF-8 con BOM: Inno Setup 6 lo necesita para los acentos de los mensajes.
; Sin firma de código por ahora (decisión del autor, 23-nov-2026): Windows puede mostrar «editor desconocido».

#define AppName "Comercial Planner"
#define AppVersion "2.0.12"

[Setup]
AppId={{B7C1E5A2-4D3F-4A8E-9F21-6C0D2E7A5B93}
AppName={#AppName}
AppVersion={#AppVersion}
AppVerName={#AppName} {#AppVersion}
AppPublisher=LATTIMEX
AppPublisherURL=https://lattimex.com
DefaultDirName={localappdata}\Programs\ComercialPlanner
DefaultGroupName={#AppName}
DisableProgramGroupPage=yes
PrivilegesRequired=lowest
OutputDir=..\..\dist
OutputBaseFilename=ComercialPlanner-{#AppVersion}-setup
SetupIconFile=..\..\lattimex\assets\lattimex.ico
UninstallDisplayIcon={app}\ComercialPlanner.exe
UninstallDisplayName={#AppName} {#AppVersion}
LicenseFile=..\..\packaging\windows\LICENCIA.txt
Compression=lzma2/max
SolidCompression=yes
WizardStyle=modern
; Marca v3 (PLAN DE NEGOCIOS/Identidad_LATTIMEX/v3): panel noche con el logo vertical inverso y franja ámbar; ícono de app.
WizardImageFile=wizard_grande_100.bmp,wizard_grande_150.bmp,wizard_grande_200.bmp
WizardSmallImageFile=wizard_chico_100.bmp,wizard_chico_150.bmp,wizard_chico_200.bmp
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible

[Languages]
; El instalador pregunta el idioma (español o inglés); el Planner sigue el de Windows y se cambia con ES | EN.
Name: "es"; MessagesFile: "compiler:Languages\Spanish.isl"
Name: "en"; MessagesFile: "compiler:Default.isl"

[CustomMessages]
es.LaunchApp=Iniciar Comercial Planner
es.DesktopIcon=Crear un acceso directo en el escritorio
es.BorrarDatos=¿Borrar también los datos de Comercial Planner?%n%nSe borran las guías, operaciones, corridas, flota, operarios, usuarios, CEDIS, mapas, imágenes, modelos 3D, documentos, bitácora y la configuración guardados en:%n%1%n%nElija «Sí» para dejar el equipo limpio, como antes de instalar.%nElija «No» si va a reinstalar o actualizar y quiere conservarlos.%n%nBorrarlos no se puede deshacer.
es.NoSeBorro=No se pudieron borrar todos los datos. Cierre el Planner y borre a mano la carpeta:%n%1
en.LaunchApp=Start Comercial Planner
en.DesktopIcon=Create a desktop shortcut
en.BorrarDatos=Also delete the Comercial Planner data?%n%nThis deletes the shipments, operations, runs, fleet, drivers, users, depots, maps, images, 3D models, documents, audit log and settings stored in:%n%1%n%nChoose “Yes” to leave the computer clean, as before installing.%nChoose “No” if you will reinstall or update and want to keep them.%n%nDeleting them cannot be undone.
en.NoSeBorro=Not all the data could be deleted. Close the Planner and delete this folder by hand:%n%1

[Tasks]
Name: "desktopicon"; Description: "{cm:DesktopIcon}"

[Files]
Source: "..\..\dist\ComercialPlanner\*"; DestDir: "{app}"; Flags: ignoreversion recursesubdirs createallsubdirs

[Icons]
Name: "{autoprograms}\{#AppName}"; Filename: "{app}\ComercialPlanner.exe"
Name: "{autodesktop}\{#AppName}"; Filename: "{app}\ComercialPlanner.exe"; Tasks: desktopicon

[Run]
Filename: "{app}\ComercialPlanner.exe"; Description: "{cm:LaunchApp}"; Flags: nowait postinstall skipifsilent

[UninstallRun]
; Cierra el Planner si quedó abierto: con el servidor corriendo la base de datos queda bloqueada y no se borra.
Filename: "{sys}\taskkill.exe"; Parameters: "/F /IM ComercialPlanner.exe"; Flags: runhidden; RunOnceId: "CerrarPlanner"

[Code]
procedure CurUninstallStepChanged(CurUninstallStep: TUninstallStep);
var
  Datos: String;
begin
  if CurUninstallStep = usPostUninstall then
  begin
    Datos := ExpandConstant('{localappdata}\ComercialPlanner');
    if DirExists(Datos) and (not UninstallSilent) then
      if MsgBox(FmtMessage(CustomMessage('BorrarDatos'), [Datos]), mbConfirmation, MB_YESNO or MB_DEFBUTTON2) = IDYES then
        if not DelTree(Datos, True, True, True) then
          MsgBox(FmtMessage(CustomMessage('NoSeBorro'), [Datos]), mbError, MB_OK);
  end;
end;
