@echo off
powershell.exe -NoProfile -ExecutionPolicy Bypass -File "%~dp0start_lan_server.ps1" %*
exit /b %errorlevel%
