@echo off
rem One-click live (scripts/launch/launch.py): checks the tools, updates the dependencies, starts the servers,
rem opens the browser. Close this window or press Ctrl+C to stop everything.
title Wildfire RL - Live
cd /d "%~dp0..\.."
where py >nul 2>nul
if %errorlevel%==0 (
  py -3 scripts\launch\launch.py live %*
) else (
  python scripts\launch\launch.py live %*
)
if errorlevel 1 pause
