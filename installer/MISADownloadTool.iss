; Bo cai dat MISA Download Tool. Build bang build_installer.ps1 (truyen /DSrc=<thu muc dist> /DVer=<ban> /DOut=<thu muc xuat>)
#ifndef AppVer
  #define AppVer "1.0.0"
#endif
[Setup]
AppId={{6B0E2F34-8D6F-4C0B-9B6E-5C1D1B7C3A10}
AppName=MISA Download Tool
AppVersion={#AppVer}
AppPublisher=MISA
DefaultDirName={autopf}\MISA Download Tool
DefaultGroupName=MISA Download Tool
DisableProgramGroupPage=yes
OutputDir={#Out}
OutputBaseFilename=MISADownloadTool-Setup-{#AppVer}
Compression=lzma2/max
SolidCompression=yes
PrivilegesRequired=admin
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible
UninstallDisplayName=MISA Download Tool
SetupIconFile=app.ico
UninstallDisplayIcon={app}\MISADownloadTool.exe
UsePreviousAppDir=no
WizardStyle=modern
SetupLogging=yes

[Languages]
Name: "english"; MessagesFile: "compiler:Default.isl"

[Files]
Source: "{#Src}\*"; DestDir: "{app}"; Flags: ignoreversion recursesubdirs createallsubdirs
Source: "task.ps1"; DestDir: "{app}"; Flags: ignoreversion
Source: "app.ico"; DestDir: "{app}"; Flags: ignoreversion

[INI]
Filename: "{app}\MISA Download Tool.url"; Section: "InternetShortcut"; Key: "URL"; String: "http://localhost:4800/"

[Icons]
Name: "{autoprograms}\MISA Download Tool"; Filename: "{app}\MISA Download Tool.url"; IconFilename: "{app}\app.ico"
Name: "{autodesktop}\MISA Download Tool"; Filename: "{app}\MISA Download Tool.url"; IconFilename: "{app}\app.ico"; Tasks: desktopicon

[Tasks]
Name: "desktopicon"; Description: "Tao bieu tuong tren man hinh Desktop"; Flags: unchecked

[InstallDelete]
; ban yt-dlp tai ve truoc do co the cu hon ban dong goi moi
Type: files; Name: "{commonappdata}\XuongDownload\yt-dlp-update.zip"

[Dirs]
; chi SYSTEM va Administrators doc/ghi: du lieu chua token Telegram va dang nhap Google Drive
Name: "{commonappdata}\XuongDownload"; Permissions: system-full admins-full

[Run]
Filename: "powershell.exe"; Parameters: "-NoProfile -ExecutionPolicy Bypass -File ""{app}\task.ps1"" -Exe ""{app}\MISADownloadTool.exe"""; Flags: runhidden waituntilterminated; StatusMsg: "Dang dang ky tac vu chay khi bat may..."
Filename: "http://localhost:4800/"; Description: "Mo MISA Download Tool de nhap Telegram / Google Drive"; Flags: shellexec postinstall skipifsilent nowait

[UninstallRun]
Filename: "powershell.exe"; Parameters: "-NoProfile -ExecutionPolicy Bypass -File ""{app}\task.ps1"" -Exe ""{app}\MISADownloadTool.exe"" -Remove"; Flags: runhidden waituntilterminated; RunOnceId: "RemoveTask"

[Code]
procedure CurStepChanged(CurStep: TSetupStep);
var R: Integer;
begin
  if CurStep = ssInstall then
  begin
    // Cap nhat de len ban dang chay: dung tien trinh cu truoc khi chep file
    Exec('powershell.exe', '-NoProfile -ExecutionPolicy Bypass -Command "Stop-ScheduledTask -TaskName MISADownloadTool -ErrorAction SilentlyContinue; Get-Process MISADownloadTool -ErrorAction SilentlyContinue | Stop-Process -Force"', '', SW_HIDE, ewWaitUntilTerminated, R);
    // Don ban cu mang ten "Xuong Download" (tac vu, tien trinh, thu muc cai, shortcut). Du lieu trong ProgramData duoc giu nguyen.
    Exec('powershell.exe', '-NoProfile -ExecutionPolicy Bypass -Command "Stop-ScheduledTask -TaskName XuongDownload -ErrorAction SilentlyContinue; Unregister-ScheduledTask -TaskName XuongDownload -Confirm:$false -ErrorAction SilentlyContinue; Get-Process XuongDownload -ErrorAction SilentlyContinue | Stop-Process -Force"', '', SW_HIDE, ewWaitUntilTerminated, R);
    Sleep(1500);
    DelTree(ExpandConstant('{autopf}\Xuong Download'), True, True, True);
    DeleteFile(ExpandConstant('{autoprograms}\Xuong Download.lnk'));
    DeleteFile(ExpandConstant('{autodesktop}\Xuong Download.lnk'));
  end;
end;
