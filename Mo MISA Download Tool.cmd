@echo off
rem Mo trang MISA Download Tool. Neu dich vu chua chay thi khoi dong tac vu truoc.
powershell -NoProfile -Command "if (-not (Test-NetConnection localhost -Port 4800 -InformationLevel Quiet -WarningAction SilentlyContinue)) { Start-ScheduledTask -TaskName MISADownloadTool -ErrorAction SilentlyContinue; Start-Sleep 6 }"
start "" http://localhost:4800
