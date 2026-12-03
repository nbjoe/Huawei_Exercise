@echo off
setlocal DisableDelayedExpansion
if not defined UV_PYTHON_INSTALL_DIR set "UV_PYTHON_INSTALL_DIR=%LOCALAPPDATA%\HuaweiExerciseMCP\python"
if not defined UV_CACHE_DIR set "UV_CACHE_DIR=%LOCALAPPDATA%\HuaweiExerciseMCP\uv-cache"
set "UV_PYTHON_NO_REGISTRY=1"
set "PYTHONUTF8=1"
if not exist "%~dp0vendor\uv.exe" (
  echo Extract the Windows Release ZIP before running Install.cmd.
  if /i not "%~1"=="--no-pause" pause
  exit /b 2
)
"%~dp0vendor\uv.exe" --no-config run --no-project --managed-python --python 3.12 "%~dp0scripts\install_mcp.py" %*
set "INSTALL_RESULT=%ERRORLEVEL%"
if /i not "%~1"=="--no-pause" pause
exit /b %INSTALL_RESULT%
