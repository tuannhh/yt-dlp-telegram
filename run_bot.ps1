# Chay MISA Download Tool (web) + bot Telegram, tu khoi dong lai neu loi. Task Scheduler goi file nay luc BAT MAY.
$ErrorActionPreference = 'Continue'
$root = Split-Path -Parent $MyInvocation.MyCommand.Path
Set-Location $root
New-Item -ItemType Directory -Force "$root\logs" | Out-Null
$log = "$root\logs\bot.log"
$py = "$root\.venv\Scripts\python.exe"
$env:PYTHONIOENCODING = 'utf-8'
$env:PYTHONUTF8 = '1'

# Doc FFMPEG_DIR tu .env (tac vu chay duoi SYSTEM nen khong tu tim duoc trong profile nguoi dung)
$ffdir = $null
if (Test-Path "$root\.env") {
    foreach ($l in Get-Content "$root\.env") { if ($l -match '^\s*FFMPEG_DIR\s*=\s*(.+?)\s*$') { $ffdir = $Matches[1] } }
}
if (-not $ffdir) {
    $ff = Get-ChildItem "$env:LOCALAPPDATA\Microsoft\WinGet\Packages" -Recurse -Filter ffmpeg.exe -ErrorAction SilentlyContinue | Select-Object -First 1
    if ($ff) { $ffdir = $ff.DirectoryName }
}
if ($ffdir) { $env:PATH = "$ffdir;$env:PATH" }
$env:PATH = "C:\Program Files\nodejs;C:\Program Files\Git\cmd;$env:PATH"

while ($true) {
    if ((Get-Item $log -ErrorAction SilentlyContinue).Length -gt 5MB) { Move-Item $log "$log.old" -Force }
    # Cho co mang roi cap nhat yt-dlp (site hay doi, can ban moi)
    for ($i = 0; $i -lt 12; $i++) { if (Test-Connection 1.1.1.1 -Count 1 -Quiet) { break }; Start-Sleep 5 }
    git -c safe.directory='*' -C "$root\yt-dlp" pull --ff-only *>> $log
    "[{0}] Khoi dong MISA Download Tool + bot" -f (Get-Date -Format s) | Add-Content $log
    & $py "$root\app.py" *>> $log
    "[{0}] Dung (ma {1}), chay lai sau 15 giay" -f (Get-Date -Format s), $LASTEXITCODE | Add-Content $log
    Start-Sleep -Seconds 15
}
