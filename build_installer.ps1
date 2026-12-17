# Dong goi MISA Download Tool thanh bo cai dat .exe (PyInstaller + Inno Setup).
# Can: .venv da cai du thu vien + pyinstaller, Inno Setup 6, ffmpeg/ffprobe/node (tu PATH hoac tham so).
param(
    [string]$Work = 'D:\yt-dlp-build',          # thu muc ghi file build (nen o ngoai thu muc dong bo Drive)
    [string]$Ver = (Get-Date -Format 'yyyy.MM.dd'),   # so ban; moi lan phat hanh phai lon hon ban truoc (vd 2026.12.17.1)
    [switch]$Release                                   # tao GitHub Release v<Ver> kem bo cai (can gh dang nhap) de cac may tu cap nhat
)
$ErrorActionPreference = 'Continue'   # lenh native ghi INFO ra stderr; kiem tra bang $LASTEXITCODE
$root = Split-Path -Parent $PSCommandPath
$py = "$root\.venv\Scripts\python.exe"
$dist = "$Work\dist"; $stage = "$Work\stage"; $out = "$Work\installer"
New-Item -ItemType Directory -Force $Work, $out | Out-Null

function Find-Exe($n) { $c = Get-Command $n -ErrorAction SilentlyContinue; if (-not $c) { throw "Khong tim thay $n trong PATH" }; $c.Source }
$ffmpeg = Find-Exe 'ffmpeg.exe'; $ffprobe = Join-Path (Split-Path $ffmpeg) 'ffprobe.exe'; $node = Find-Exe 'node.exe'
if (-not (Test-Path $ffprobe)) { throw "Khong thay ffprobe.exe canh $ffmpeg" }
$iscc = @("$env:LOCALAPPDATA\Programs\Inno Setup 6\ISCC.exe", "${env:ProgramFiles(x86)}\Inno Setup 6\ISCC.exe", "$env:ProgramFiles\Inno Setup 6\ISCC.exe") | Where-Object { Test-Path $_ } | Select-Object -First 1
if (-not $iscc) { throw 'Chua cai Inno Setup 6 (winget install JRSoftware.InnoSetup)' }

# python3t.dll: cryptography (google-auth) can khi chay Python ban free-threaded/abi3t
$base = & $py -c "import sys;print(sys.base_prefix)"
$extra = @(); $t = Get-ChildItem $base -Recurse -Filter python3t.dll -ErrorAction SilentlyContinue | Select-Object -First 1
if ($t) { $extra = @('--add-binary', "$($t.FullName);.") }

# file VERSION duoc dong goi vao .exe; ung dung so no voi tag cua GitHub Release de biet co ban moi
[IO.File]::WriteAllText("$root\VERSION", $Ver)

Write-Host '== PyInstaller'
Push-Location $root
& $py -m PyInstaller --noconfirm --clean --noconsole --name MISADownloadTool --icon "$root\installer\app.ico" `
    --distpath $dist --workpath "$Work\work" --specpath $Work `
    --add-data "$root\web;web" --add-data "$root\VERSION;." @extra `
    --collect-all yt_dlp --collect-all yt_dlp_ejs --collect-all curl_cffi --collect-all certifi `
    --collect-all Cryptodome --collect-data googleapiclient --collect-all telegram `
    --hidden-import mutagen --hidden-import brotli --hidden-import websockets --hidden-import dotenv `
    --exclude-module tkinter `
    app.py
if ($LASTEXITCODE -ne 0) { throw 'PyInstaller loi' }
Pop-Location

Write-Host '== Gop file cai dat'
if (Test-Path $stage) { Remove-Item $stage -Recurse -Force }
Copy-Item "$dist\MISADownloadTool" $stage -Recurse
New-Item -ItemType Directory "$stage\bin" | Out-Null
Copy-Item $ffmpeg, $ffprobe, $node "$stage\bin"

Write-Host '== Inno Setup'
& $iscc "/DSrc=$stage" "/DAppVer=$Ver" "/DOut=$out" "$root\installer\MISADownloadTool.iss"
if ($LASTEXITCODE -ne 0) { throw 'Inno Setup loi' }
$setup = "$out\MISADownloadTool-Setup-$Ver.exe"
Write-Host "Xong: $setup"

if ($Release) {
    Write-Host "== GitHub Release v$Ver"
    & gh release create "v$Ver" $setup --repo tuannhh/yt-dlp-telegram --title "MISA Download Tool $Ver" --notes "Ban cai dat MISA Download Tool $Ver. Cac may dang cai se thay thong bao cap nhat trong Thiet lap, Cai dat chung."
    if ($LASTEXITCODE -ne 0) { throw 'Tao GitHub Release loi' }
}
