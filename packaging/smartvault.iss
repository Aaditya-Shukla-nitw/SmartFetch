; Inno Setup script for SmartVault (unsigned direct website installer)
; Build via: iscc /DAppName="SmartVault" /DAppVersion="1.0.0" /DPublisher="SmartVault" packaging\smartvault.iss
; Requires Inno Setup 6+ (https://jrsoftware.org/isinfo.php)

#ifndef AppName
  #define AppName "Smart Fetch"
#endif
#ifndef AppExeName
  #define AppExeName "SmartFetch"
#endif
#ifndef AppVersion
  #define AppVersion "1.0.0"
#endif
#ifndef Publisher
  #define Publisher "Smart Fetch"
#endif
#ifndef DistDir
  #define DistDir "..\dist\" + AppExeName
#endif

[Setup]
AppId={{8E92D6B4-5A7C-4D2E-9F1A-3B8C7E2D1A05}
AppName={#AppName}
AppVersion={#AppVersion}
AppVerName={#AppName} {#AppVersion}
AppPublisher={#Publisher}
VersionInfoVersion={#AppVersion}
VersionInfoCompany={#Publisher}
VersionInfoDescription={#AppName} Setup
VersionInfoProductName={#AppName}
DefaultDirName={localappdata}\Programs\{#AppName}
DefaultGroupName={#AppName}
DisableProgramGroupPage=yes
; Per-user install by default (no UAC admin prompt required)
PrivilegesRequired=lowest
PrivilegesRequiredOverridesAllowed=dialog
OutputDir=..\dist\installers
OutputBaseFilename={#AppExeName}-Setup-{#AppVersion}
SetupIconFile=assets\app_icon.ico
UninstallDisplayIcon={app}\{#AppExeName}.exe
Compression=lzma2/ultra64
SolidCompression=yes
WizardStyle=modern
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible
CloseApplications=yes
RestartApplications=no

[Languages]
Name: "english"; MessagesFile: "compiler:Default.isl"

[Tasks]
Name: "desktopicon"; Description: "{cm:CreateDesktopIcon}"; GroupDescription: "{cm:AdditionalIcons}"; Flags: unchecked

[Files]
Source: "{#DistDir}\*"; DestDir: "{app}"; Flags: ignoreversion recursesubdirs createallsubdirs

[Icons]
Name: "{autoprograms}\{#AppName}"; Filename: "{app}\{#AppExeName}.exe"
Name: "{autodesktop}\{#AppName}"; Filename: "{app}\{#AppExeName}.exe"; Tasks: desktopicon

[Run]
Filename: "{app}\{#AppExeName}.exe"; Description: "{cm:LaunchProgram,{#StringChange(AppName, '&', '&&')}}"; Flags: nowait postinstall skipifsilent

[Code]
procedure CurUninstallStepChanged(CurUninstallStep: TUninstallStep);
var
  DataDir: String;
begin
  if CurUninstallStep = usPostUninstall then
  begin
    DataDir := ExpandConstant('{localappdata}\NextGenFileSystem');
    if DirExists(DataDir) then
    begin
      if MsgBox('Do you also want to delete your local search index, logs, and downloaded AI models?' #13#10 +
                'Your original photos and documents are never touched.',
                mbConfirmation, MB_YESNO or MB_DEFBUTTON2) = IDYES then
      begin
        DelTree(DataDir, True, True, True);
      end;
    end;
  end;
end;
