@echo off
rem Launcher (D211): runs install.ps1 with PowerShell, whatever the PC's script policy. Arguments are passed on.
setlocal
set "S=%~dp0install.ps1"
if not exist "%S%" set "S=%~dp0deploy\training\install.ps1"
powershell -NoProfile -ExecutionPolicy Bypass -File "%S%" %*
set "CODE=%ERRORLEVEL%"
echo.
pause
exit /b %CODE%
