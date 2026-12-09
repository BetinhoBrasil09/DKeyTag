; DKeyTag — Instalador para Windows x64 (Inno Setup 6)
; Se compila DESPUÉS de tools/build_exe.py, que deja el portable en
; dist\DKeyTag-Portable\. No sustituye al portable: es ADEMÁS.
; Compilar con: python tools/build_installer.py
#define AppVersion "1.1.10"
#define AppName "DKeyTag"

[Setup]
AppId={{3C17DC41-3105-4AC2-A927-BC8670A2E735}
AppName={#AppName}
AppVersion={#AppVersion}
AppVerName={#AppName} {#AppVersion}
AppPublisher=Betinho Brasil
AppCopyright=© 2026 Betinho Brasil — DKeyTag
AppPublisherURL=https://github.com/BetinhoBrasil09/DKeyTag
DefaultDirName={localappdata}\Programs\{#AppName}
DefaultGroupName={#AppName}
PrivilegesRequired=lowest
PrivilegesRequiredOverridesAllowed=dialog
OutputDir=..\dist
OutputBaseFilename=DKeyTag-Setup-{#AppVersion}
SetupIconFile=..\assets\dkeytag.ico
UninstallDisplayIcon={app}\DKeyTag.exe
WizardStyle=modern
Compression=lzma2
SolidCompression=yes
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible
DisableProgramGroupPage=yes
InfoBeforeFile=info-instalador.txt

[Languages]
Name: "spanish"; MessagesFile: "compiler:Languages\Spanish.isl"
Name: "english"; MessagesFile: "compiler:Default.isl"

[Files]
Source: "..\dist\DKeyTag-Portable\DKeyTag.exe"; DestDir: "{app}"; Flags: ignoreversion
Source: "..\dist\DKeyTag-Portable\bin\ffmpeg.exe"; DestDir: "{app}\bin"; Flags: ignoreversion
Source: "..\dist\DKeyTag-Portable\bin\7z.exe"; DestDir: "{app}\bin"; Flags: ignoreversion skipifsourcedoesntexist
Source: "..\dist\DKeyTag-Portable\bin\7zr.exe"; DestDir: "{app}\bin"; Flags: ignoreversion skipifsourcedoesntexist
Source: "..\dist\DKeyTag-Portable\bin\7z.dll"; DestDir: "{app}\bin"; Flags: ignoreversion skipifsourcedoesntexist
Source: "..\dist\DKeyTag-Portable\LEEME-PORTABLE.txt"; DestDir: "{app}"; Flags: ignoreversion

[Icons]
Name: "{group}\DKeyTag"; Filename: "{app}\DKeyTag.exe"
Name: "{group}\Desinstalar DKeyTag"; Filename: "{uninstallexe}"
Name: "{autodesktop}\DKeyTag"; Filename: "{app}\DKeyTag.exe"; Tasks: desktopicon

[Tasks]
Name: "desktopicon"; Description: "Crear un acceso directo en el escritorio"; GroupDescription: "Accesos directos:"

[Run]
Filename: "{app}\DKeyTag.exe"; Description: "Abrir DKeyTag ahora"; Flags: nowait postinstall skipifsilent
