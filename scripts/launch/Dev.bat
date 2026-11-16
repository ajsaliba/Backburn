@echo off
rem One-click dev (scripts/launch/launch.py): checks the tools, updates the dependencies, starts the servers,
rem opens the browser. Close this window or press Ctrl+C to stop everything.
title Wildfire RL - Dev
cd /d "%~dp0..\.."
where py >nul 2>nul
if %errorlevel%==0 (
  py -3 scripts\launch\launch.py dev %*
) else (
  python scripts\launch\launch.py dev %*
)
if errorlevel 1 pause
