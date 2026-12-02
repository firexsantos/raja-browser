; Inno Setup: installer Windows per-pengguna (tanpa hak admin).
;   iscc /DAppVersion=0.3.0 packaging\windows\raja.iss
#ifndef AppVersion
  #define AppVersion "0.0.0"
#endif

[Setup]
AppId={{2EB15564-C64E-44DA-9E65-B4ABB2665D55}
AppName=Raja Browser
AppVersion={#AppVersion}
AppVerName=Raja Browser {#AppVersion}
AppPublisher=firexsantos
AppPublisherURL=https://github.com/firexsantos/raja-browser
DefaultDirName={localappdata}\Programs\Raja Browser
DefaultGroupName=Raja Browser
DisableProgramGroupPage=yes
PrivilegesRequired=lowest
OutputDir=..\..\dist
OutputBaseFilename=raja-browser-{#AppVersion}-setup
SetupIconFile=..\..\assets\raja.ico
UninstallDisplayIcon={app}\raja-browser.exe
Compression=lzma2/normal
SolidCompression=yes
WizardStyle=modern
CloseApplications=force
RestartApplications=no
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible

[Tasks]
Name: "desktopicon"; Description: "Buat ikon di desktop"; GroupDescription: "Ikon tambahan:"

[InstallDelete]
; bersihkan file versi lama sebelum menyalin versi baru
Type: filesandordirs; Name: "{app}\_internal"

[Files]
Source: "..\..\dist\raja-browser\*"; DestDir: "{app}"; Flags: ignoreversion recursesubdirs createallsubdirs

[Icons]
Name: "{autoprograms}\Raja Browser"; Filename: "{app}\raja-browser.exe"
Name: "{autodesktop}\Raja Browser"; Filename: "{app}\raja-browser.exe"; Tasks: desktopicon

[Run]
Filename: "{app}\raja-browser.exe"; Description: "Jalankan Raja Browser"; Flags: nowait postinstall skipifsilent
