@echo off
setlocal EnableExtensions
cd /d "%~dp0"
set "WX_RUN_LISTENER="
"%~dp0Core\run_console.bat" %*
