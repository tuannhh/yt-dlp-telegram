# Dang ky / go tac vu chay luc BAT MAY (truoc khi dang nhap Windows) duoi tai khoan SYSTEM. Bo cai dat goi file nay.
param(
    [Parameter(Mandatory)][string]$Exe,
    [switch]$Remove,
    [string]$Name = 'MISADownloadTool'
)
$ErrorActionPreference = 'Continue'
function Stop-App {
    Stop-ScheduledTask -TaskName $Name -ErrorAction SilentlyContinue
    # Dung ca tien trinh giam sat lan tien trinh con cua ban .exe
    Get-CimInstance Win32_Process -Filter "Name='MISADownloadTool.exe'" | Where-Object { $_.ExecutablePath -eq $Exe } |
        ForEach-Object { Stop-Process -Id $_.ProcessId -Force -ErrorAction SilentlyContinue }
}
Stop-App
if ($Remove) {
    if (Get-ScheduledTask -TaskName $Name -ErrorAction SilentlyContinue) { Unregister-ScheduledTask -TaskName $Name -Confirm:$false }
    exit 0
}
$action = New-ScheduledTaskAction -Execute $Exe -WorkingDirectory (Split-Path $Exe)
$trigger = New-ScheduledTaskTrigger -AtStartup
$trigger.Delay = 'PT30S'   # cho mang len
$principal = New-ScheduledTaskPrincipal -UserId 'SYSTEM' -LogonType ServiceAccount -RunLevel Highest
$settings = New-ScheduledTaskSettingsSet -AllowStartIfOnBatteries -DontStopIfGoingOnBatteries `
    -StartWhenAvailable -RestartCount 999 -RestartInterval (New-TimeSpan -Minutes 1) `
    -ExecutionTimeLimit ([TimeSpan]::Zero) -MultipleInstances IgnoreNew
Register-ScheduledTask -TaskName $Name -Action $action -Trigger $trigger -Principal $principal -Settings $settings `
    -Description 'MISA Download Tool (web localhost:4800) + bot Telegram. Chay luc bat may, khong can dang nhap.' -Force | Out-Null
Start-ScheduledTask -TaskName $Name
