@echo off
chcp 65001 >nul
setlocal EnableExtensions
pushd "%~dp0"

set "PYTHONUTF8=1"
set "PIP_DISABLE_PIP_VERSION_CHECK=1"
set "TORCH_INDEX=https://download.pytorch.org/whl/cu128"
set "TORCH_MODE=cuda"

if /I "%~1"=="cpu" (
  set "TORCH_INDEX=https://download.pytorch.org/whl/cpu"
  set "TORCH_MODE=cpu"
) else if not "%~1"=="" (
  echo [ERROR] Unknown option: %~1
  echo Usage: setup_env.bat [cpu]
  goto :fail
)

where py >nul 2>nul || (
  echo [ERROR] Python launcher not found. Please install 64-bit Python 3.10-3.12 first.
  goto :fail
)

if not exist ".venv\Scripts\python.exe" (
  echo [1/5] Creating virtual environment (.venv)...
  py -3.12 -m venv ".venv" 2>nul || py -3 -m venv ".venv" || goto :fail
) else (
  echo [1/5] Reusing existing .venv
)
set "PY=.venv\Scripts\python.exe"

echo [2/5] Upgrading pip / setuptools / wheel...
"%PY%" -m pip install --upgrade pip setuptools wheel || goto :fail

echo [3/5] Installing PyTorch (%TORCH_MODE%)...
if /I "%TORCH_MODE%"=="cpu" (
  "%PY%" -m pip install torch torchvision --index-url "%TORCH_INDEX%" || goto :fail
) else (
  "%PY%" -m pip install torch torchvision --index-url "%TORCH_INDEX%" || goto :fail
)

echo [4/5] Installing desktop dependencies...
"%PY%" -m pip install -r requirements.txt || goto :fail

echo [5/5] Installing upstream MatAnyone 2 runtime and downloading official weights...
"%PY%" scripts\setup_upstream.py || goto :fail

echo.
echo [SUCCESS] Setup complete! Launch the app via start_desktop.bat
popd
exit /b 0

:fail
echo.
echo [ERROR] Setup failed. Please check the error output above.
popd
exit /b 1
