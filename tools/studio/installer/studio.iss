; Drayspo Studio installer (Inno Setup 6). Built by .github/workflows/release-studio.yml:
;   ISCC.exe /DAppVersion=1.0 /DBuildDir=<repo>\build\dist\DrayspoStudio /O<out> tools\studio\installer\studio.iss
; Installs for you only (no admin prompt) into the folder Studio's own updater uses, adds shortcuts and an
; uninstaller, and can fetch Git and Bun with winget so Preview draft works. Never touches your settings and drafts.

#ifndef AppVersion
  #define AppVersion "0.0"
#endif
#ifndef BuildDir
  #define BuildDir "..\..\..\build\dist\DrayspoStudio"
#endif

[Setup]
AppId={{8C1E6F4A-5B2D-4E77-9A1C-D7A3F0B2C915}
AppName=Drayspo Studio
AppVersion={#AppVersion}
AppVerName=Drayspo Studio v{#AppVersion}
AppPublisher=Dray McFarlane
AppPublisherURL=https://drayspo.com
VersionInfoVersion={#AppVersion}.0.0
PrivilegesRequired=lowest
DefaultDirName={localappdata}\Programs\Drayspo Studio
DisableDirPage=yes
DisableProgramGroupPage=yes
DisableWelcomePage=no
DisableReadyPage=yes
AppMutex=DrayspoStudioRunning
CloseApplications=no
ArchitecturesAllowed=x64
ArchitecturesInstallIn64BitMode=x64
WizardStyle=modern
SetupIconFile=..\studio.ico
UninstallDisplayIcon={app}\DrayspoStudio.exe
UninstallDisplayName=Drayspo Studio
OutputBaseFilename=DrayspoStudio-{#AppVersion}-setup
Compression=lzma2/max
SolidCompression=yes

[Languages]
Name: "english"; MessagesFile: "compiler:Default.isl"

[Messages]
WelcomeLabel2=This installs Drayspo Studio v{#AppVersion} for you, the app that edits and publishes drayspo.com.%n%nIf Studio is already installed, it's updated in place. Your settings and drafts are kept.

[Tasks]
Name: "desktopicon"; Description: "Put a Drayspo Studio shortcut on the desktop"; GroupDescription: "Shortcuts:"
Name: "devtools"; Description: "Also install Git and Bun so Preview draft works (skips any you already have; needs the internet)"; GroupDescription: "Preview draft:"

[InstallDelete]
; A fresh runtime each time, so nothing from an older version is left behind. _previous (rollback) is kept.
Type: filesandordirs; Name: "{app}\_internal"
Type: filesandordirs; Name: "{app}\_update"

[Files]
Source: "{#BuildDir}\*"; DestDir: "{app}"; Flags: ignoreversion recursesubdirs createallsubdirs

[Icons]
Name: "{autoprograms}\Drayspo Studio"; Filename: "{app}\DrayspoStudio.exe"; WorkingDir: "{app}"; Comment: "Edit and publish drayspo.com"
Name: "{autodesktop}\Drayspo Studio"; Filename: "{app}\DrayspoStudio.exe"; WorkingDir: "{app}"; Comment: "Edit and publish drayspo.com"; Tasks: desktopicon

[Run]
Filename: "{app}\DrayspoStudio.exe"; Description: "Launch Drayspo Studio"; Flags: nowait postinstall skipifsilent

[UninstallDelete]
Type: filesandordirs; Name: "{app}\_update"
Type: filesandordirs; Name: "{app}\_previous"
Type: files; Name: "{app}\install.json"

[Code]
var
  ToolNotes: String;

{ True when Exe is in one of the folders on PATH. }
function FileOnPath(const Exe: String): Boolean;
var
  Paths, Dir: String;
  P: Integer;
begin
  Result := False;
  Paths := GetEnv('PATH');
  while (Paths <> '') and (not Result) do
  begin
    P := Pos(';', Paths);
    if P = 0 then
    begin
      Dir := Paths;
      Paths := '';
    end
    else
    begin
      Dir := Copy(Paths, 1, P - 1);
      Delete(Paths, 1, P);
    end;
    Dir := Trim(Dir);
    if (Dir <> '') and FileExists(AddBackslash(Dir) + Exe) then
      Result := True;
  end;
end;

function HasGit: Boolean;
begin
  Result := FileOnPath('git.exe')
    or FileExists(ExpandConstant('{localappdata}\Programs\Git\cmd\git.exe'))
    or FileExists(ExpandConstant('{commonpf64}\Git\cmd\git.exe'))
    or FileExists(ExpandConstant('{commonpf32}\Git\cmd\git.exe'));
end;

function HasBun: Boolean;
begin
  Result := FileOnPath('bun.exe')
    or FileExists(ExpandConstant('{%USERPROFILE}\.bun\bin\bun.exe'));
end;

function WingetPath: String;
begin
  Result := ExpandConstant('{localappdata}\Microsoft\WindowsApps\winget.exe');
  if not FileExists(Result) then
    Result := 'winget';
end;

{ Runs winget for one tool. UserScope=False lets winget pick, which may ask Windows for permission. }
function Winget(const Id, Name: String; UserScope: Boolean): Boolean;
var
  Args: String;
  Code: Integer;
begin
  WizardForm.StatusLabel.Caption := 'Installing ' + Name + ' with winget. This can take a few minutes...';
  Args := 'install --id ' + Id + ' -e --silent --accept-package-agreements --accept-source-agreements';
  if UserScope then
    Args := Args + ' --scope user';
  Result := Exec(WingetPath, Args, '', SW_HIDE, ewWaitUntilTerminated, Code) and (Code = 0);
end;

procedure InstallTool(const Id, Name, Site: String);
begin
  if Winget(Id, Name, True) then
    Exit;
  if Winget(Id, Name, False) then
    Exit;
  ToolNotes := ToolNotes + #13#10 + '- ' + Name + ' couldn''t be installed. Preview draft needs it: get it from ' + Site + '.';
end;

procedure CurStepChanged(CurStep: TSetupStep);
begin
  if (CurStep = ssPostInstall) and WizardIsTaskSelected('devtools') then
  begin
    if not HasGit then
      InstallTool('Git.Git', 'Git', 'git-scm.com');
    if not HasBun then
      InstallTool('Oven-sh.Bun', 'Bun', 'bun.sh');
  end;
end;

procedure CurPageChanged(CurPageID: Integer);
begin
  if (CurPageID = wpFinished) and (ToolNotes <> '') then
  begin
    WizardForm.FinishedLabel.Caption := WizardForm.FinishedLabel.Caption + #13#10 + ToolNotes;
    WizardForm.FinishedLabel.AutoSize := True;
  end;
end;
