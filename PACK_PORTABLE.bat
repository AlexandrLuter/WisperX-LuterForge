@echo off
setlocal EnableExtensions
chcp 65001 >nul
cd /d "%~dp0"
set "ROOT=%CD%"
call "%ROOT%\Core\console_env.bat"

set "WX_PACK_LOG=%ROOT%\Core\pack.log"
powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0PACK_PORTABLE.ps1" %*
set "RC=%ERRORLEVEL%"

echo.
if not "%RC%"=="0" (
  call "%ROOT%\Core\console_env.bat" failure "%RC%" "%WX_PACK_LOG%"
  echo %WX_MSG_CLOSE%
  pause >nul
  exit /b %RC%
)

echo %WX_MSG_CLOSE%
pause >nul
exit /b 0
