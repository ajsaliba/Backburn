@echo off
rem Launcher (D228): runs sentry.ps1 with PowerShell, whatever the PC's script policy. Arguments are passed on.
rem   sentry.cmd -Hub 192.168.1.20 -Seed 0                 train seed 0 and report to the admin PC 192.168.1.20
rem   sentry.cmd -Hub 192.168.1.20,192.168.1.21 -Seed 1    report to two admin PCs
setlocal
set "S=%~dp0sentry.ps1"
if not exist "%S%" set "S=%~dp0deploy\training\sentry.ps1"
powershell -NoProfile -ExecutionPolicy Bypass -File "%S%" %*
set "CODE=%ERRORLEVEL%"
echo.
pause
exit /b %CODE%
