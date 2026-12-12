; ============================================================
; Sonic DNA - Inno Setup 6 installer script (Windows x64)
; ONE installer for everything: the desktop app AND the "Stamp this bounce" VST3 plugin.
;
;   app     -> {autopf}\Sonic DNA\                 (C:\Program Files\Sonic DNA)
;   plugin  -> {commoncf64}\VST3\Sonic DNA.vst3    (C:\Program Files\Common Files\VST3, the standard
;              VST3 folder every DAW scans; same pattern as ZENPAN packaging/windows/zenpan.iss)
;
; Compiled by scripts\build_windows.bat (CI only) with:
;   ISCC /DAppVersion=x.y.z /DPluginDir=<folder holding "Sonic DNA.vst3"> scripts\installer_windows.iss
; CI passes the Authenticode-signed VST3 from the plugin_windows job. The VST3 folder needs admin
; rights, so this installer always runs elevated (0.2.0-beta.1 defaulted to a per-user install; a
; per-user copy of the app is removed silently before installing, see [Code]).
; ============================================================

#define AppName      "Sonic DNA"
#ifndef AppVersion
  #define AppVersion "0.2.0-beta.2"
#endif
#ifndef PluginDir
  #define PluginDir  "..\dist-plugin\VST3"
#endif
#define AppPublisher "ACAS Tools"
#define AppURL       "https://acasintelligence.com"
#define AppExeName   "SonicDNA.exe"
#define PluginBundle "Sonic DNA.vst3"

[Setup]
AppId={{B7A4E2C9-5F31-4D6A-8E0B-2C9D4F7A1E53}
AppName={#AppName}
AppVersion={#AppVersion}
AppVerName={#AppName} {#AppVersion}
AppPublisher={#AppPublisher}
AppPublisherURL={#AppURL}
AppSupportURL={#AppURL}
VersionInfoCompany={#AppPublisher}
VersionInfoDescription={#AppName} installer (app + VST3 plugin)
DefaultDirName={autopf}\{#AppName}
DefaultGroupName={#AppName}
AllowNoIcons=yes
OutputDir=..\dist
OutputBaseFilename=SonicDNA_Windows_{#AppVersion}_Setup
Compression=lzma2/ultra64
SolidCompression=yes
WizardStyle=modern
; The VST3 goes to the system-wide Common Files\VST3 folder: admin is required.
PrivilegesRequired=admin
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible
MinVersion=10.0
SetupIconFile=..\assets\SonicDNA.ico
UninstallDisplayIcon={app}\{#AppExeName}
UninstallDisplayName={#AppName} (app + VST3 plugin)
; Update-in-place: the app or a DAW holding the plugin keeps our files open. The Restart Manager
; offers to close them instead of failing with "Access is denied" (*.vst3 as in ZENPAN).
CloseApplications=yes
CloseApplicationsFilter=*.exe,*.dll,*.vst3
RestartApplications=no

[Languages]
Name: "english"; MessagesFile: "compiler:Default.isl"

[Tasks]
Name: "desktopicon"; Description: "{cm:CreateDesktopIcon}"; GroupDescription: "{cm:AdditionalIcons}"; Flags: unchecked

[InstallDelete]
; A clean plugin bundle every time (no stale files from an older build or a hand-copied beta.1 zip).
Type: filesandordirs; Name: "{commoncf64}\VST3\{#PluginBundle}"

[Files]
Source: "..\dist\SonicDNA\*"; DestDir: "{app}"; Flags: ignoreversion recursesubdirs createallsubdirs
Source: "{#PluginDir}\{#PluginBundle}\*"; DestDir: "{commoncf64}\VST3\{#PluginBundle}"; \
    Flags: ignoreversion recursesubdirs createallsubdirs

[UninstallDelete]
Type: filesandordirs; Name: "{commoncf64}\VST3\{#PluginBundle}"

[Icons]
Name: "{group}\{#AppName}";       Filename: "{app}\{#AppExeName}"
Name: "{group}\{cm:UninstallProgram,{#AppName}}"; Filename: "{uninstallexe}"
Name: "{autodesktop}\{#AppName}"; Filename: "{app}\{#AppExeName}"; Tasks: desktopicon

[Run]
Filename: "{app}\{#AppExeName}"; Description: "{cm:LaunchProgram,{#StringChange(AppName, '&', '&&')}}"; Flags: nowait postinstall skipifsilent runasoriginaluser

[Code]
const
  UninstallKey = 'Software\Microsoft\Windows\CurrentVersion\Uninstall\{B7A4E2C9-5F31-4D6A-8E0B-2C9D4F7A1E53}_is1';

{ 0.2.0-beta.1 installed per user by default (HKCU, %LOCALAPPDATA%\Programs\Sonic DNA). This
  installer is per machine, so remove that copy silently first: one app, one Start-menu entry. }
procedure RemovePerUserInstall();
var
  Uninstaller: string;
  ResultCode: Integer;
begin
  if RegQueryStringValue(HKCU, UninstallKey, 'UninstallString', Uninstaller) then
  begin
    Uninstaller := RemoveQuotes(Uninstaller);
    if FileExists(Uninstaller) then
    begin
      Log('Removing the earlier per-user install: ' + Uninstaller);
      Exec(Uninstaller, '/VERYSILENT /SUPPRESSMSGBOXES /NORESTART', '', SW_HIDE,
           ewWaitUntilTerminated, ResultCode);
      Log('Per-user uninstaller exit code: ' + IntToStr(ResultCode));
    end;
  end;
end;

procedure CurStepChanged(CurStep: TSetupStep);
begin
  if CurStep = ssInstall then
    RemovePerUserInstall();
end;
