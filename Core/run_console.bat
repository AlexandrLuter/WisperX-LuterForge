@echo off
setlocal EnableExtensions
set "CORE=%~dp0"
set "SETUP_MODE=choose"
if defined WX_RUN_LISTENER set "SETUP_MODE="
call "%CORE%portable_env.bat" %SETUP_MODE%
set "RC=%ERRORLEVEL%"
if not "%RC%"=="0" goto :setup_failed
if /i "%~1"=="--verbose" set "WX_VERBOSE=1"
call "%CORE%\bootstrap.bat"
set "RC=%ERRORLEVEL%"
if not "%RC%"=="0" goto :setup_failed

rem Keep stdout attached to the terminal and capture errors below the Python entry point.
set "WX_LAUNCH_LOG=%TEMP%\wisperx-launch-%RANDOM%-%RANDOM%.log"
"%WX_PYTHON%" "%CORE%\wisperx_luterforge.py" %WX_RUN_LISTENER% %* 2>"%WX_LAUNCH_LOG%"
set "RC=%ERRORLEVEL%"
if not exist "%WX_LAUNCH_LOG%" if not "%RC%"=="0" (
    call "%CORE%\console_env.bat" failure "%RC%" "%CORE%\wisperx_luterforge-startup.log"
    goto :close
)
if not "%RC%"=="0" if not "%RC%"=="130" (
    if exist "%WX_LAUNCH_LOG%" for %%I in ("%WX_LAUNCH_LOG%") do if %%~zI GTR 0 (
        type "%WX_LAUNCH_LOG%" 1>&2
        call "%CORE%\console_env.bat" failure "%RC%" "%WX_LAUNCH_LOG%"
    )
)
if exist "%WX_LAUNCH_LOG%" for %%I in ("%WX_LAUNCH_LOG%") do if %%~zI EQU 0 del "%WX_LAUNCH_LOG%" >nul 2>&1
if not exist "%WX_LAUNCH_LOG%" if not "%RC%"=="0" if not "%RC%"=="1" if not "%RC%"=="2" if not "%RC%"=="3" if not "%RC%"=="130" call "%CORE%\console_env.bat" failure "%RC%" "%WX_LAUNCH_LOG%"
goto :close

:setup_failed
call "%~dp0console_env.bat" failure "%RC%" "%~dp0bootstrap.log"

:close
echo.
echo %WX_MSG_CLOSE%
pause >nul
exit /b %RC%
