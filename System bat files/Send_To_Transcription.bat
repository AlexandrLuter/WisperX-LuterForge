@echo off
setlocal EnableExtensions
if not "%~1"=="" "%~dp0..\START.bat" %*

for %%I in ("%~dp0..") do set "ROOT=%%~fI"
call "%ROOT%\Core\console_env.bat"
echo %WX_MSG_NO_FILE% 1>&2
echo %WX_MSG_CLOSE%
pause >nul
exit /b 1
