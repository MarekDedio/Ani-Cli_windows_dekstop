#define MyAppName "AniStream Desktop"
#ifndef MyAppVersion
  #define MyAppVersion "0.1.1"
#endif

[Setup]
AppId={{66D70D4A-3536-4B47-A113-208F157B1A1C}
AppName={#MyAppName}
AppVersion={#MyAppVersion}
AppPublisher=AniStream Desktop
DefaultDirName={localappdata}\Programs\AniStream Desktop
DefaultGroupName=AniStream Desktop
DisableProgramGroupPage=yes
PrivilegesRequired=lowest
OutputDir=..\dist
OutputBaseFilename=AniStream-Desktop-Setup
Compression=lzma
SolidCompression=yes
WizardStyle=modern
UninstallDisplayIcon={app}\AniStream Desktop.exe

[Languages]
Name: "english"; MessagesFile: "compiler:Default.isl"

[Tasks]
Name: "desktopicon"; Description: "Create a desktop shortcut"; Flags: unchecked

[Files]
Source: "..\dist\AniStream Desktop.exe"; DestDir: "{app}"; Flags: ignoreversion

[Icons]
Name: "{autoprograms}\AniStream Desktop"; Filename: "{app}\AniStream Desktop.exe"
Name: "{autodesktop}\AniStream Desktop"; Filename: "{app}\AniStream Desktop.exe"; Tasks: desktopicon

[Run]
Filename: "{app}\AniStream Desktop.exe"; Description: "Launch AniStream Desktop"; Flags: nowait postinstall skipifsilent
