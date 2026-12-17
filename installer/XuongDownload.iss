; Bo cai dat Xuong Download. Build bang build_installer.ps1 (truyen /DSrc=<thu muc dist> /DVer=<ban> /DOut=<thu muc xuat>)
#ifndef AppVer
  #define AppVer "1.0.0"
#endif
[Setup]
AppId={{6B0E2F34-8D6F-4C0B-9B6E-5C1D1B7C3A10}
AppName=Xuong Download
AppVersion={#AppVer}
AppPublisher=MISA
DefaultDirName={autopf}\Xuong Download
DefaultGroupName=Xuong Download
DisableProgramGroupPage=yes
OutputDir={#Out}
OutputBaseFilename=XuongDownload-Setup-{#AppVer}
Compression=lzma2/max
SolidCompression=yes
PrivilegesRequired=admin
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible
UninstallDisplayName=Xuong Download
WizardStyle=modern
SetupLogging=yes

[Languages]
Name: "english"; MessagesFile: "compiler:Default.isl"

[Files]
Source: "{#Src}\*"; DestDir: "{app}"; Flags: ignoreversion recursesubdirs createallsubdirs
Source: "task.ps1"; DestDir: "{app}"; Flags: ignoreversion

[INI]
Filename: "{app}\Xuong Download.url"; Section: "InternetShortcut"; Key: "URL"; String: "http://localhost:4800/"

[Icons]
Name: "{autoprograms}\Xuong Download"; Filename: "{app}\Xuong Download.url"
Name: "{autodesktop}\Xuong Download"; Filename: "{app}\Xuong Download.url"; Tasks: desktopicon

[Tasks]
Name: "desktopicon"; Description: "Tao bieu tuong tren man hinh Desktop"; Flags: unchecked

[InstallDelete]
; ban yt-dlp tai ve truoc do co the cu hon ban dong goi moi
Type: files; Name: "{commonappdata}\XuongDownload\yt-dlp-update.zip"

[Dirs]
; chi SYSTEM va Administrators doc/ghi: du lieu chua token Telegram va dang nhap Google Drive
Name: "{commonappdata}\XuongDownload"; Permissions: system-full admins-full

[Run]
Filename: "powershell.exe"; Parameters: "-NoProfile -ExecutionPolicy Bypass -File ""{app}\task.ps1"" -Exe ""{app}\XuongDownload.exe"""; Flags: runhidden waituntilterminated; StatusMsg: "Dang dang ky tac vu chay khi bat may..."
Filename: "http://localhost:4800/"; Description: "Mo Xuong Download de nhap Telegram / Google Drive"; Flags: shellexec postinstall skipifsilent nowait

[UninstallRun]
Filename: "powershell.exe"; Parameters: "-NoProfile -ExecutionPolicy Bypass -File ""{app}\task.ps1"" -Exe ""{app}\XuongDownload.exe"" -Remove"; Flags: runhidden waituntilterminated; RunOnceId: "RemoveTask"

[Code]
procedure CurStepChanged(CurStep: TSetupStep);
var R: Integer;
begin
  // Cap nhat de len ban dang chay: dung tien trinh cu truoc khi chep file
  if CurStep = ssInstall then
    Exec('powershell.exe', '-NoProfile -ExecutionPolicy Bypass -Command "Stop-ScheduledTask -TaskName XuongDownload -ErrorAction SilentlyContinue; Get-Process XuongDownload -ErrorAction SilentlyContinue | Stop-Process -Force"', '', SW_HIDE, ewWaitUntilTerminated, R);
end;
