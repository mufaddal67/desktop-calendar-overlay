; Desktop Calendar installer (Inno Setup 6).
;
; Installs for the current user only, so no admin prompt:
;   %LOCALAPPDATA%\Programs\Desktop Calendar
; and adds what a proper Windows app has:
;   - a Start menu entry, found by Windows Search
;   - an entry in Settings > Apps, with an uninstaller
;   - start at sign-in (on by default, can be turned off here or in the app)
;   - an optional desktop shortcut
;
; Built by .github/workflows/build.yml from the PyInstaller one-folder build
; in dist\DesktopCalendar. Build by hand with:
;   iscc /DAppVersion=1.5.0 installer\DesktopCalendar.iss

#ifndef AppVersion
  #define AppVersion "1.6.0"
#endif
#define AppName "Desktop Calendar"
#define AppExe "DesktopCalendar.exe"
#define AppPublisher "mufaddal67"
#define AppURL "https://desktop-calendar-overlay-website.vercel.app/"

[Setup]
; Never change AppId: Windows uses it to find the installed app on upgrade.
AppId={{6F3C2A51-8E4B-4C0D-9A7E-1D2B5C3E4F60}
AppName={#AppName}
AppVersion={#AppVersion}
AppVerName={#AppName} {#AppVersion}
AppPublisher={#AppPublisher}
AppPublisherURL={#AppURL}
AppSupportURL=https://github.com/mufaddal67/desktop-calendar-overlay/issues
AppUpdatesURL=https://github.com/mufaddal67/desktop-calendar-overlay/releases/latest
DefaultDirName={localappdata}\Programs\{#AppName}
DefaultGroupName={#AppName}
DisableProgramGroupPage=yes
DisableDirPage=auto
PrivilegesRequired=lowest
PrivilegesRequiredOverridesAllowed=dialog
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible
OutputDir=..\dist
OutputBaseFilename=DesktopCalendar-Setup
SetupIconFile=..\assets\icon.ico
UninstallDisplayIcon={app}\{#AppExe}
UninstallDisplayName={#AppName}
WizardStyle=modern
Compression=lzma2/max
SolidCompression=yes
; The app holds this mutex while it runs, so setup can close it first.
AppMutex=DesktopCalendar_SingleInstance
CloseApplications=force
RestartApplications=no

[Languages]
Name: "english"; MessagesFile: "compiler:Default.isl"

[Tasks]
Name: "startup"; Description: "Start {#AppName} when I sign in to Windows"; GroupDescription: "Start-up:"
Name: "desktopicon"; Description: "Create a desktop shortcut"; GroupDescription: "Shortcuts:"; Flags: unchecked

[Files]
Source: "..\dist\DesktopCalendar\*"; DestDir: "{app}"; Flags: ignoreversion recursesubdirs createallsubdirs

[InstallDelete]
; Remove files from an older version before copying the new ones.
Type: filesandordirs; Name: "{app}\_internal"

[Icons]
Name: "{userprograms}\{#AppName}"; Filename: "{app}\{#AppExe}"; WorkingDir: "{app}"; Comment: "Your calendar on the desktop"; AppUserModelID: "mufaddal67.DesktopCalendar"
Name: "{userdesktop}\{#AppName}"; Filename: "{app}\{#AppExe}"; WorkingDir: "{app}"; Tasks: desktopicon

[Registry]
; Same value name the app uses (src/ui/startup.py), so the tick box in the
; app and this choice stay in step.
Root: HKCU; Subkey: "Software\Microsoft\Windows\CurrentVersion\Run"; ValueType: string; ValueName: "DesktopCalendar"; ValueData: """{app}\{#AppExe}"" --background"; Tasks: startup; Flags: uninsdeletevalue
; Lets "DesktopCalendar" be typed into Win+R.
Root: HKCU; Subkey: "Software\Microsoft\Windows\CurrentVersion\App Paths\{#AppExe}"; ValueType: string; ValueName: ""; ValueData: "{app}\{#AppExe}"; Flags: uninsdeletekey
Root: HKCU; Subkey: "Software\Microsoft\Windows\CurrentVersion\App Paths\{#AppExe}"; ValueType: string; ValueName: "Path"; ValueData: "{app}"

[Run]
Filename: "{app}\{#AppExe}"; Description: "Open {#AppName} now"; Flags: nowait postinstall skipifsilent
; A silent install is an update started by the app itself: open it again.
Filename: "{app}\{#AppExe}"; Flags: nowait runasoriginaluser; Check: WizardSilent

[UninstallRun]
Filename: "{sys}\taskkill.exe"; Parameters: "/F /IM {#AppExe}"; Flags: runhidden; RunOnceId: "StopApp"

[UninstallDelete]
Type: filesandordirs; Name: "{app}"
