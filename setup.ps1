# Nhap token bot + ID Telegram vao .env (khong hien token tren man hinh)
$root = Split-Path -Parent $MyInvocation.MyCommand.Path
$envFile = "$root\.env"
$cfg = @{}
if (Test-Path $envFile) {
    Get-Content $envFile | ForEach-Object { if ($_ -match '^\s*([A-Z_]+)\s*=\s*(.*)$') { $cfg[$Matches[1]] = $Matches[2] } }
}
if (-not $cfg['TELEGRAM_BOT_TOKEN']) {
    $sec = Read-Host 'Dan token bot (lay tu @BotFather)' -AsSecureString
    $cfg['TELEGRAM_BOT_TOKEN'] = [Runtime.InteropServices.Marshal]::PtrToStringAuto([Runtime.InteropServices.Marshal]::SecureStringToBSTR($sec))
}
$cur = $cfg['ALLOWED_USER_IDS']
$ids = Read-Host "ID Telegram duoc phep dung (cach nhau dau phay; hien tai: '$cur'; Enter de giu nguyen)"
if ($ids) { $cfg['ALLOWED_USER_IDS'] = $ids }
if (-not $cfg['DOWNLOAD_DIR']) { $cfg['DOWNLOAD_DIR'] = 'D:\yt-dlp-downloads' }
($cfg.GetEnumerator() | ForEach-Object { "$($_.Key)=$($_.Value)" }) | Set-Content $envFile -Encoding utf8
Write-Host 'Da luu .env'
Restart-ScheduledTask -TaskName 'YtDlpTelegramBot' -ErrorAction SilentlyContinue 2>$null
Start-ScheduledTask -TaskName 'YtDlpTelegramBot' -ErrorAction SilentlyContinue 2>$null
