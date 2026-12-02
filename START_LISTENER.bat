@echo off
setlocal EnableExtensions

if not defined WX_LISTENER_CHILD (
    echo WisperX LuterForge ...
    set "WX_LISTENER_CHILD=1"
    start "WisperX LuterForge" /min cmd /d /c ""%~f0" %*"
    exit /b
)

cd /d "%~dp0"
set "WX_RUN_LISTENER=--listener"
"%~dp0Core\run_console.bat" %*
