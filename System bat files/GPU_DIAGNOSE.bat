@echo off
setlocal EnableExtensions
call "%~dp0..\Core\portable_env.bat"
set "RC=%ERRORLEVEL%"
set "RUN_LOG=%CORE%\bootstrap.log"
if not "%RC%"=="0" goto :failed
call "%CORE%\bootstrap.bat"
set "RC=%ERRORLEVEL%"
if not "%RC%"=="0" goto :failed

set "RUN_LOG=%CORE%\gpu-diagnostics.log"
"%WX_PYTHON%" "%CORE%\gpu_smoke_test.py" >"%RUN_LOG%" 2>&1
set "RC=%ERRORLEVEL%"
type "%RUN_LOG%"
if not "%RC%"=="0" goto :failed
goto :close

:failed
call "%CORE%\console_env.bat" failure "%RC%" "%RUN_LOG%"

:close
echo.
echo %WX_MSG_CLOSE%
pause >nul
exit /b %RC%
