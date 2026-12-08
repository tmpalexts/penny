; Installer per utente di Penny & Friends — nessuna richiesta di amministratore.
#define MyAppName "Penny & Friends"
#define MyAppExeName "Penny.exe"
#ifndef MyArch
  #define MyArch "x86_64"
#endif
#ifndef MyAppVersion
  #define MyAppVersion "1.0.0"
#endif
#define MyAppPublisher "Penny & Friends contributors"
#define MyAppURL "https://github.com/tmpalexts/penny"
#define DistDir "..\..\dist\Penny"

[Setup]
AppId={{7D0C5E3B-22D1-4E47-9B5D-50454E4E5946}
AppName={#MyAppName}
AppVersion={#MyAppVersion}
AppPublisher={#MyAppPublisher}
AppPublisherURL={#MyAppURL}
AppSupportURL={#MyAppURL}/issues
DefaultDirName={localappdata}\Programs\Penny & Friends
DefaultGroupName=Penny & Friends
DisableProgramGroupPage=yes
PrivilegesRequired=lowest
OutputDir=..\..\dist\desktop
OutputBaseFilename=Penny-Setup-{#MyAppVersion}-windows-{#MyArch}
SetupIconFile=..\icons\penny.ico
UninstallDisplayIcon={app}\{#MyAppExeName}
Compression=lzma2/max
SolidCompression=yes
WizardStyle=modern
LicenseFile=..\..\LICENSE
VersionInfoVersion={#MyAppVersion}
VersionInfoProductName={#MyAppName}
VersionInfoCompany={#MyAppPublisher}
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible

[Languages]
Name: "italian"; MessagesFile: "compiler:Languages\Italian.isl"
Name: "english"; MessagesFile: "compiler:Default.isl"

[Tasks]
Name: "desktopicon"; Description: "Crea un collegamento sul desktop"; GroupDescription: "Collegamenti:"; Flags: unchecked

[Files]
Source: "{#DistDir}\*"; DestDir: "{app}"; Flags: ignoreversion recursesubdirs createallsubdirs

[Icons]
Name: "{group}\Penny & Friends"; Filename: "{app}\{#MyAppExeName}"
Name: "{autodesktop}\Penny & Friends"; Filename: "{app}\{#MyAppExeName}"; Tasks: desktopicon

[Run]
Filename: "{app}\{#MyAppExeName}"; Description: "Avvia Penny & Friends"; Flags: nowait postinstall skipifsilent

[UninstallDelete]
Type: filesandordirs; Name: "{app}"