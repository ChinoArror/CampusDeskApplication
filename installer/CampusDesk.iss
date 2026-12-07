; Sign the application payload before compiling a signed installer.
#ifndef PayloadDir
  #define PayloadDir "..\build\windows\CampusDesk.dist"
#endif
#ifndef AppVersion
  #define AppVersion "0.1.1"
#endif
#ifndef ArtifactName
  #ifdef SignRelease
    #define ArtifactName "CampusDesk-" + AppVersion + "-win-x64-Setup"
  #else
    #define ArtifactName "CampusDesk-" + AppVersion + "-win-x64-Setup-unsigned"
  #endif
#endif

[Setup]
AppId={{B40EF1CF-2B32-4F2D-9CCE-1C23DCAAECD1}
AppName=Campus Desk
AppVersion={#AppVersion}
AppPublisher=Campus Desk
DefaultDirName={autopf}\Campus Desk
DisableDirPage=no
DisableProgramGroupPage=yes
UninstallDisplayIcon={app}\CampusDesk.exe
PrivilegesRequired=lowest
PrivilegesRequiredOverridesAllowed=dialog
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible
MinVersion=10.0.10240
OutputDir=..\release\installer
OutputBaseFilename={#ArtifactName}
SetupIconFile=..\assets\icons\campus-desk.ico
Compression=lzma2/fast
SolidCompression=yes
#ifdef SignRelease
SignTool=CampusDesk
SignedUninstaller=yes
#endif

[Tasks]
Name: "startmenu"; Description: "Create a Start menu shortcut"
Name: "desktopicon"; Description: "Create a desktop shortcut"; Flags: unchecked
Name: "autostart"; Description: "{code:AutoStartDescription}"; Flags: unchecked

[Files]
Source: "{#PayloadDir}\*"; DestDir: "{app}"; Excludes: "LICENSE"; Flags: ignoreversion recursesubdirs createallsubdirs
Source: "..\LICENSE"; DestDir: "{app}"; Flags: ignoreversion

[Icons]
Name: "{autoprograms}\Campus Desk"; Filename: "{app}\CampusDesk.exe"; WorkingDir: "{app}"; Tasks: startmenu
Name: "{autodesktop}\Campus Desk"; Filename: "{app}\CampusDesk.exe"; WorkingDir: "{app}"; Tasks: desktopicon

[InstallDelete]
Type: files; Name: "{autoprograms}\Campus Desk.lnk"; Tasks: not startmenu; Check: IsCampusDeskShortcut(ExpandConstant('{autoprograms}\Campus Desk.lnk'))
Type: files; Name: "{autodesktop}\Campus Desk.lnk"; Tasks: not desktopicon; Check: IsCampusDeskShortcut(ExpandConstant('{autodesktop}\Campus Desk.lnk'))

[Registry]
Root: HKA; Subkey: "Software\CampusDesk"; ValueType: string; ValueName: "InstallPath"; ValueData: "{app}"; Flags: uninsdeletevalue uninsdeletekeyifempty
Root: HKA; Subkey: "Software\Microsoft\Windows\CurrentVersion\Run"; ValueType: string; ValueName: "CampusDesk.Installed"; ValueData: """{app}\CampusDesk.exe"""; Tasks: autostart; Flags: uninsdeletevalue
Root: HKA; Subkey: "Software\Microsoft\Windows\CurrentVersion\Run"; ValueType: none; ValueName: "CampusDesk.Installed"; Tasks: not autostart; Flags: deletevalue

[Code]
procedure InitializeWizard;
begin
  { Reserve room for the full themed checkbox at scaled Windows DPI. }
  WizardForm.TasksList.MinItemHeight := ScaleY(28);
  WizardForm.TasksList.Offset := ScaleX(12);
end;

function AutoStartDescription(Param: String): String;
begin
  if IsAdminInstallMode then
    Result := 'Start Campus Desk when any user signs in'
  else
    Result := 'Start Campus Desk when I sign in';
end;

function IsCampusDeskShortcut(const LinkPath: String): Boolean;
var
  Shell: Variant;
  Shortcut: Variant;
  Target: String;
  PreviousDir: String;
begin
  Result := False;
  if not FileExists(LinkPath) then
    Exit;
  try
    Shell := CreateOleObject('WScript.Shell');
    Shortcut := Shell.CreateShortcut(LinkPath);
    Target := Shortcut.TargetPath;
    Result := CompareText(Target, ExpandConstant('{app}\CampusDesk.exe')) = 0;
    if not Result then
      if RegQueryStringValue(HKA, 'Software\CampusDesk', 'InstallPath', PreviousDir) and (PreviousDir <> '') then
        Result := CompareText(Target, AddBackslash(PreviousDir) + 'CampusDesk.exe') = 0;
  except
    Log('Existing shortcut ownership could not be verified.');
  end;
end;

