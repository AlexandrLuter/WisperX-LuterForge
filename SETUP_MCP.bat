@echo off
setlocal EnableExtensions
call "%~dp0Core\portable_env.bat" choose
if errorlevel 1 goto :failed
call "%CORE%\bootstrap.bat"
if errorlevel 1 goto :failed
if not exist "%WX_UV_EXE%" (
    powershell -NoProfile -ExecutionPolicy Bypass -File "%CORE%\install_uv.ps1" >>"%CORE%\bootstrap.log" 2>&1
    if errorlevel 1 goto :failed
)
if not exist "%WX_MCP_PYTHON%" (
    "%WX_UV_EXE%" venv "%WX_RUNTIME%\.mcp-venv" --python "%WX_PYTHON%" >>"%CORE%\bootstrap.log" 2>&1
    if errorlevel 1 goto :failed
)
"%WX_UV_EXE%" pip install --python "%WX_MCP_PYTHON%" -r "%CORE%\requirements_mcp.txt" >>"%CORE%\bootstrap.log" 2>&1
if errorlevel 1 goto :failed
echo %WX_MSG_SETUP_READY%
exit /b 0

:failed
set "RC=%ERRORLEVEL%"
call "%CORE%\console_env.bat" failure "%RC%" "%CORE%\bootstrap.log"
exit /b %RC%
