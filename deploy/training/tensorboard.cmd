@echo off
rem Live training curves (D211): open http://localhost:6006 . Close this window to stop TensorBoard.
setlocal
set "PATH=%USERPROFILE%\.local\bin;%PATH%"
set "R=%~dp0"
if not exist "%R%pyproject.toml" set "R=%~dp0..\..\"
cd /d "%R%"
uv run --no-sync tensorboard --logdir experiments
