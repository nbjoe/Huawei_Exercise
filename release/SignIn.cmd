@echo off
setlocal DisableDelayedExpansion
set "APP_DIR=%LOCALAPPDATA%\HuaweiExerciseMCP\v1.1"
set "PYTHONUTF8=1"
if not exist "%APP_DIR%\.venv\Scripts\python.exe" (
  echo Run Install.cmd before signing in.
  pause
  exit /b 2
)
pushd "%APP_DIR%" || exit /b 2
"%APP_DIR%\.venv\Scripts\python.exe" -m scripts.auth_login
set "LOGIN_RESULT=%ERRORLEVEL%"
popd
pause
exit /b %LOGIN_RESULT%
