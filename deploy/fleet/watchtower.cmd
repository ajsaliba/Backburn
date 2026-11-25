@echo off
rem Launcher (D228): the WATCHTOWER hub on an admin PC. Arguments are passed on (--name, --port, --ui-port, --new-token).
setlocal
powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0watchtower.ps1" %*
set "CODE=%ERRORLEVEL%"
echo.
pause
exit /b %CODE%
