; Builds Masri-AI-Studio-Setup.exe with Inno Setup 6. "stage" is made by tools/make_setup.ps1.
[Setup]
AppId={{6B0B7A0E-52E1-4B0B-9A53-6C1D3C1E8F27}
AppName=Masri AI Studio
AppVersion=1.0.0
AppPublisher=Sherif Alnimr
AppPublisherURL=https://github.com/sherifalnimr/masri-ai-studio
DefaultDirName={localappdata}\Programs\MasriAIStudio
DisableProgramGroupPage=yes
DisableDirPage=yes
PrivilegesRequired=lowest
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible
MinVersion=10.0.17763
OutputDir=..
OutputBaseFilename=Masri-AI-Studio-Setup
SetupIconFile=icon.ico
UninstallDisplayIcon={app}\icon.ico
WizardStyle=modern
Compression=lzma2
SolidCompression=yes
LicenseFile=before-you-install.txt

[Languages]
Name: "en"; MessagesFile: "compiler:Default.isl"
Name: "ar"; MessagesFile: "compiler:Languages\Arabic.isl"

[CustomMessages]
en.Preparing=Downloading Python, the libraries and the voices (about 3.7 GB). A black window shows the progress...
ar.Preparing=بننزّل الأدوات والأصوات (حوالي 3.7 جيجا). فيه نافذة سودا بتوضّح التقدم...
en.Failed=The installation did not finish. Check the internet connection and free space, then run this setup again. It continues from where it stopped.
ar.Failed=التركيب ما كملش. اتأكد من الإنترنت والمساحة الفاضية، وشغّل ملف التركيب تاني وهيكمّل من مكانه.
en.Open=Open Masri AI Studio
ar.Open=افتح Masri AI Studio

[InstallDelete]
Type: filesandordirs; Name: "{app}\app"

[Files]
Source: "..\stage\*"; DestDir: "{app}\app"; Flags: recursesubdirs ignoreversion
Source: "runtime.py"; DestDir: "{app}"; Flags: ignoreversion
Source: "install.ps1"; DestDir: "{app}"; Flags: ignoreversion
Source: "start.cmd"; DestDir: "{app}"; Flags: ignoreversion
Source: "icon.ico"; DestDir: "{app}"; Flags: ignoreversion

[Icons]
Name: "{autoprograms}\Masri AI Studio"; Filename: "{app}\start.cmd"; IconFilename: "{app}\icon.ico"
Name: "{autodesktop}\Masri AI Studio"; Filename: "{app}\start.cmd"; IconFilename: "{app}\icon.ico"

[Run]
Filename: "{app}\start.cmd"; Description: "{cm:Open}"; Flags: postinstall nowait skipifsilent shellexec; Check: Prepared

[UninstallDelete]
Type: filesandordirs; Name: "{app}"

[Code]
var
  Worked: Boolean;

function Prepared: Boolean;
begin
  Result := Worked;
end;

procedure CurStepChanged(CurStep: TSetupStep);
var
  Code: Integer;
begin
  if CurStep = ssPostInstall then
  begin
    WizardForm.StatusLabel.Caption := CustomMessage('Preparing');
    Worked := Exec(ExpandConstant('{sys}\WindowsPowerShell\v1.0\powershell.exe'),
      '-NoProfile -ExecutionPolicy Bypass -File "' + ExpandConstant('{app}\install.ps1') + '"',
      ExpandConstant('{app}'), SW_SHOWNORMAL, ewWaitUntilTerminated, Code) and (Code = 0);
    if not Worked then
      SuppressibleMsgBox(CustomMessage('Failed'), mbError, MB_OK, IDOK);
  end;
end;

function GetCustomSetupExitCode: Integer;
begin
  if Worked then Result := 0 else Result := 10;
end;
