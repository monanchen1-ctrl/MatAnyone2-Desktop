@echo off
setlocal EnableExtensions
pushd "%~dp0"
set "PYTHONUTF8=1"

if not exist ".venv\Scripts\pythonw.exe" (
  echo [ERROR] .venv not found. Please run setup_env.bat first.
  pause
  popd
  exit /b 1
)

start "" "%~dp0.venv\Scripts\pythonw.exe" "%~dp0desktop_app.py" %*
popd
exit /b 0
