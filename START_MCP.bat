@echo off
setlocal EnableExtensions
set "WX_STARTUP_STDERR=1"
call "%~dp0Core\portable_env.bat"
set "RC=%ERRORLEVEL%"
if not "%RC%"=="0" (
    call "%CORE%\console_env.bat" failure "%RC%" "%CORE%\bootstrap.log"
    exit /b %RC%
)
set "RUN_LOG=%CORE%\mcp-startup.log"
if not exist "%WX_MCP_PYTHON%" (
    echo %WX_MSG_MCP_MISSING% 1>&2
    echo %WX_MSG_MCP_MISSING%>>"%RUN_LOG%"
    call "%CORE%\console_env.bat" failure 1 "%RUN_LOG%"
    exit /b 1
)
"%WX_MCP_PYTHON%" "%CORE%\agent_mcp.py" 2>>"%RUN_LOG%"
set "RC=%ERRORLEVEL%"
if not "%RC%"=="0" call "%CORE%\console_env.bat" failure "%RC%" "%RUN_LOG%"
exit /b %RC%
