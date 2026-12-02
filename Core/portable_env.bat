@echo off
rem Shared environment for WisperX LuterForge launchers.

set "CORE=%~dp0"
if "%CORE:~-1%"=="\" set "CORE=%CORE:~0,-1%"
for %%I in ("%CORE%\..") do set "ROOT=%%~fI"
call "%CORE%\console_env.bat"

set "PATH=%CORE%\bin;%PATH%"
set "PYTHONUTF8=1"
set "PYTHONDONTWRITEBYTECODE=1"
set "HF_HUB_DISABLE_SYMLINKS_WARNING=1"

if not exist "%CORE%\install-mode.txt" goto :no_mode
findstr.exe /i /x /c:"standard" "%CORE%\install-mode.txt" >nul
if not errorlevel 1 goto :standard
findstr.exe /i /x /c:"portable" "%CORE%\install-mode.txt" >nul
if not errorlevel 1 goto :portable
:no_mode
call "%CORE%\bootstrap.bat" check "%CORE%"
if not errorlevel 1 (
    set "WX_INSTALL_MODE=portable"
    goto :save_mode
)
if defined LOCALAPPDATA (
    call "%CORE%\bootstrap.bat" check "%LOCALAPPDATA%\WisperXLuterForge"
    if not errorlevel 1 (
        set "WX_INSTALL_MODE=standard"
        goto :save_mode
    )
)
if /i not "%~1"=="choose" goto :portable
echo.
echo %WX_MSG_SETUP_CHOOSE%
echo   %WX_MSG_SETUP_PORTABLE%
echo   %WX_MSG_SETUP_STANDARD%
choice /c 12 /n /m "%WX_MSG_CHOOSE% "
if errorlevel 3 exit /b 1
if not errorlevel 1 exit /b 1
if errorlevel 2 (
    set "WX_INSTALL_MODE=standard"
) else (
    set "WX_INSTALL_MODE=portable"
)
:save_mode
(echo %WX_INSTALL_MODE%) >"%CORE%\install-mode.txt" 2>>"%CORE%\bootstrap.log" || exit /b 1
if /i "%WX_INSTALL_MODE%"=="standard" goto :standard

:portable
set "WX_INSTALL_MODE=portable"
set "WX_RUNTIME=%CORE%"
set "WX_UV_EXE=%CORE%\tools\uv\uv.exe"
set "HF_HOME=%CORE%\cache\huggingface"
set "HF_HUB_CACHE=%CORE%\cache\huggingface\hub"
set "TORCH_HOME=%CORE%\cache\torch"
set "XDG_CACHE_HOME=%CORE%\cache"
set "PIP_CACHE_DIR=%CORE%\cache\pip"
set "UV_CACHE_DIR=%CORE%\cache\uv"
set "UV_PYTHON_INSTALL_DIR=%CORE%\Python"
set "MPLCONFIGDIR=%CORE%\cache\matplotlib"
set "NUMBA_CACHE_DIR=%CORE%\cache\numba"
set "WHISPER_CACHE=%CORE%\cache\whisper"

if not exist "%CORE%\cache" mkdir "%CORE%\cache" >nul 2>nul
if not exist "%HF_HOME%" mkdir "%HF_HOME%" >nul 2>nul
if not exist "%HF_HUB_CACHE%" mkdir "%HF_HUB_CACHE%" >nul 2>nul
if not exist "%TORCH_HOME%" mkdir "%TORCH_HOME%" >nul 2>nul
if not exist "%PIP_CACHE_DIR%" mkdir "%PIP_CACHE_DIR%" >nul 2>nul
if not exist "%UV_CACHE_DIR%" mkdir "%UV_CACHE_DIR%" >nul 2>nul
if not exist "%MPLCONFIGDIR%" mkdir "%MPLCONFIGDIR%" >nul 2>nul
if not exist "%NUMBA_CACHE_DIR%" mkdir "%NUMBA_CACHE_DIR%" >nul 2>nul
if not exist "%WHISPER_CACHE%" mkdir "%WHISPER_CACHE%" >nul 2>nul
goto :paths

:standard
set "WX_INSTALL_MODE=standard"
if not defined LOCALAPPDATA (
    echo LOCALAPPDATA is required for standard installation.>>"%CORE%\bootstrap.log"
    exit /b 1
)
set "WX_RUNTIME=%LOCALAPPDATA%\WisperXLuterForge"
set "WX_UV_EXE=%USERPROFILE%\.local\bin\uv.exe"
if defined XDG_DATA_HOME set "WX_UV_EXE=%XDG_DATA_HOME%\..\bin\uv.exe"
if defined XDG_BIN_HOME set "WX_UV_EXE=%XDG_BIN_HOME%\uv.exe"
set "WX_UV_ON_PATH="
for /f "delims=" %%I in ('where.exe $PATH:uv.exe 2^>nul') do if not defined WX_UV_ON_PATH set "WX_UV_ON_PATH=%%I"
if defined WX_UV_ON_PATH set "WX_UV_EXE=%WX_UV_ON_PATH%"
set "WX_UV_ON_PATH="

:paths
set "WX_PYTHON=%WX_RUNTIME%\.venv\Scripts\python.exe"
set "WX_MCP_PYTHON=%WX_RUNTIME%\.mcp-venv\Scripts\python.exe"
exit /b 0
