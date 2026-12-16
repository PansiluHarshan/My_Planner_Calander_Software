; Inno Setup script — builds MyPlanner-Setup-<version>.exe, a normal Windows installer.
; Get Inno Setup (free): https://jrsoftware.org/isdl.php   then run build.ps1 (it calls this).
#define AppName "My Planner"
#define AppVersion "1.3.0"
#define AppExe "MyPlanner.exe"

[Setup]
AppId={{B7C2D0A4-5E1F-4B8A-9C33-7A1D2E6F4A10}
AppName={#AppName}
AppVersion={#AppVersion}
AppPublisher=My Planner
DefaultDirName={localappdata}\Programs\{#AppName}
DefaultGroupName={#AppName}
DisableProgramGroupPage=yes
; installs just for the current user, so no admin password is needed
PrivilegesRequired=lowest
OutputDir=..\installer_output
OutputBaseFilename=MyPlanner-Setup-{#AppVersion}
SetupIconFile=..\icon.ico
UninstallDisplayIcon={app}\{#AppExe}
Compression=lzma2
SolidCompression=yes
WizardStyle=modern
ArchitecturesInstallIn64BitMode=x64compatible
; the app hides to the tray instead of closing, so a polite close request is not enough
CloseApplications=force
RestartApplications=no

[Tasks]
Name: "desktopicon"; Description: "Create a &desktop shortcut"; Flags: unchecked
Name: "startup"; Description: "Start My Planner when I sign in to Windows (runs quietly in the tray)"

[Files]
Source: "..\dist\{#AppExe}"; DestDir: "{app}"; Flags: ignoreversion

[Icons]
Name: "{autoprograms}\{#AppName}"; Filename: "{app}\{#AppExe}"
Name: "{autodesktop}\{#AppName}"; Filename: "{app}\{#AppExe}"; Tasks: desktopicon

[Registry]
Root: HKCU; Subkey: "Software\Microsoft\Windows\CurrentVersion\Run"; ValueType: string; ValueName: "MyPlanner"; ValueData: """{app}\{#AppExe}"" --background"; Flags: uninsdeletevalue; Tasks: startup

[UninstallRun]
Filename: "{sys}\taskkill.exe"; Parameters: "/F /IM {#AppExe}"; Flags: runhidden; RunOnceId: "CloseApp"

[Run]
Filename: "{app}\{#AppExe}"; Description: "Launch My Planner"; Flags: nowait postinstall skipifsilent
