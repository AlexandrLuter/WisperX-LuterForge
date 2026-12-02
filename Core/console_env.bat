@echo off
rem Read only UI settings before the portable Python environment exists.
if /i "%~1"=="failure" goto :failure
if defined WX_UI_READY exit /b 0
if defined WX_STARTUP_STDERR (
    echo WisperX LuterForge ... 1>&2
) else (
    echo WisperX LuterForge ...
)
chcp 65001 >nul
set "WX_LANG=en"
set "WX_VERBOSE=0"
for /f "tokens=1" %%A in ('powershell -NoProfile -NonInteractive -Command "$c = Get-Content -Raw -Encoding UTF8 -LiteralPath (Join-Path $env:ROOT 'config.json') -ErrorAction SilentlyContinue; if ($c) { $c = ConvertFrom-Json $c; if (([string]$c.console_language).Trim() -eq 'ru') { 'ru' } else { 'en' }; if ($c.quiet_console -is [bool] -and -not $c.quiet_console) { 1 } else { 0 } }" 2^>nul') do (
    if "%%A"=="ru" set "WX_LANG=ru"
    if "%%A"=="1" set "WX_VERBOSE=1"
)
set "WX_UI_READY=1"
if "%WX_LANG%"=="ru" goto :ru
set "WX_MSG_CLOSE=Press any key to close."
set "WX_MSG_RUN_FAIL=[ERROR] Operation failed. Exit code:"
set "WX_MSG_BOOT_FAIL=[ERROR] Setup failed. See"
set "WX_MSG_LOG_FOLDER=Full log in folder"
set "WX_MSG_NO_LOG=Could not write a diagnostic log."
set "WX_MSG_SETUP_CHOOSE=[SETUP] Choose where to install WisperX LuterForge dependencies:"
set "WX_MSG_SETUP_PORTABLE=1. Portable - Python, packages and caches stay in the project."
set "WX_MSG_SETUP_STANDARD=2. Standard - use Windows user directories and shared caches."
set "WX_MSG_CHOOSE=Choose 1 or 2:"
set "WX_MSG_NO_FILE=[ERROR] Select a media file first."
set "WX_MSG_PREPARE=[SETUP] Preparing the Python environment..."
set "WX_MSG_FIRST_RUN=The first launch can take 10-30 minutes. Download and installation output follows."
set "WX_MSG_SETUP_READY=[SETUP] Environment is ready."
set "WX_MSG_VALIDATION_FAIL=[ERROR] The environment did not pass validation."
set "WX_MSG_VENV_FAIL=[ERROR] Could not create the Python 3.11 environment."
set "WX_MSG_PY_MISSING=[ERROR] Python executable not found:"
set "WX_MSG_PIP_MISSING=[SETUP] Installing missing pip..."
set "WX_MSG_FFMPEG=Installing FFmpeg, FFprobe and TorchCodec libraries"
set "WX_MSG_UV_PYTHON=Installing local Python 3.11 via uv"
set "WX_MSG_UV_VENV=Creating virtual environment via uv"
set "WX_MSG_SYSTEM_VENV=Creating virtual environment via system Python"
set "WX_MSG_UV_DOWNLOAD=Downloading uv"
set "WX_MSG_PACKAGING=Installing Python packaging tools"
set "WX_MSG_TORCH=Installing PyTorch CUDA 12.8"
set "WX_MSG_PACKAGES=Installing WhisperX and dependencies"
set "WX_MSG_PACKAGE_CHECK=Checking package dependencies"
set "WX_MSG_ENSURE_PIP=Installing pip in the virtual environment"
set "WX_MSG_MCP_MISSING=Run SETUP_MCP.bat first."
set "WX_MSG_HELPER_MISSING=[ERROR] Context menu helper not found:"
set "WX_MSG_CONTEXT_ON=Context menu entry enabled."
set "WX_MSG_CONTEXT_OFF=Context menu entry disabled."
exit /b 0

:ru
set "WX_MSG_CLOSE=Нажмите любую клавишу, чтобы закрыть окно."
set "WX_MSG_RUN_FAIL=[ОШИБКА] Сбой операции. Код завершения:"
set "WX_MSG_BOOT_FAIL=[ОШИБКА] Сбой настройки. Журнал"
set "WX_MSG_LOG_FOLDER=Полный журнал в папке"
set "WX_MSG_NO_LOG=Не удалось записать диагностический журнал."
set "WX_MSG_SETUP_CHOOSE=[НАСТРОЙКА] Выберите, где установить компоненты WisperX LuterForge:"
set "WX_MSG_SETUP_PORTABLE=1. Portable — Python, пакеты и кеши хранятся в папке проекта."
set "WX_MSG_SETUP_STANDARD=2. Standard — используются папки пользователя Windows и общие кеши."
set "WX_MSG_CHOOSE=Выберите 1 или 2:"
set "WX_MSG_NO_FILE=[ОШИБКА] Сначала выберите медиафайл."
set "WX_MSG_PREPARE=[НАСТРОЙКА] Подготовка среды Python..."
set "WX_MSG_FIRST_RUN=Первый запуск может занять 10–30 минут. Далее вывод загрузки и установки."
set "WX_MSG_SETUP_READY=[НАСТРОЙКА] Среда готова."
set "WX_MSG_VALIDATION_FAIL=[ОШИБКА] Среда не прошла проверку."
set "WX_MSG_VENV_FAIL=[ОШИБКА] Не удалось создать среду Python 3.11."
set "WX_MSG_PY_MISSING=[ОШИБКА] Исполняемый файл Python не найден:"
set "WX_MSG_PIP_MISSING=[НАСТРОЙКА] Установка отсутствующего pip..."
set "WX_MSG_FFMPEG=Установка FFmpeg, FFprobe и библиотек TorchCodec"
set "WX_MSG_UV_PYTHON=Установка локального Python 3.11 через uv"
set "WX_MSG_UV_VENV=Создание виртуальной среды через uv"
set "WX_MSG_SYSTEM_VENV=Создание виртуальной среды через системный Python"
set "WX_MSG_UV_DOWNLOAD=Загрузка uv"
set "WX_MSG_PACKAGING=Установка инструментов работы с пакетами Python"
set "WX_MSG_TORCH=Установка PyTorch CUDA 12.8"
set "WX_MSG_PACKAGES=Установка WhisperX и зависимостей"
set "WX_MSG_PACKAGE_CHECK=Проверка зависимостей пакетов"
set "WX_MSG_ENSURE_PIP=Установка pip в виртуальную среду"
set "WX_MSG_MCP_MISSING=Сначала запустите SETUP_MCP.bat."
set "WX_MSG_HELPER_MISSING=[ОШИБКА] Файл запуска из контекстного меню не найден:"
set "WX_MSG_CONTEXT_ON=Пункт контекстного меню включён."
set "WX_MSG_CONTEXT_OFF=Пункт контекстного меню выключен."
exit /b 0

:failure
setlocal
if not defined WX_MSG_RUN_FAIL set "WX_MSG_RUN_FAIL=[ERROR] Operation failed. Exit code:"
if not defined WX_MSG_LOG_FOLDER set "WX_MSG_LOG_FOLDER=Full log in folder"
if not defined WX_MSG_NO_LOG set "WX_MSG_NO_LOG=Could not write a diagnostic log."
set "WX_FAILURE_LOG=%~3"
echo %WX_MSG_RUN_FAIL% %~2 1>&2
if not exist "%WX_FAILURE_LOG%" (echo %WX_MSG_RUN_FAIL% %~2) 2>nul >"%WX_FAILURE_LOG%"
if exist "%WX_FAILURE_LOG%" goto :show_log
set "WX_FAILURE_LOG=%TEMP%\wisperx-startup-%RANDOM%-%RANDOM%.log"
(echo %WX_MSG_RUN_FAIL% %~2) 2>nul >"%WX_FAILURE_LOG%"

:show_log
if exist "%WX_FAILURE_LOG%" (
    for %%I in ("%WX_FAILURE_LOG%") do echo %WX_MSG_LOG_FOLDER% "%%~dpI" ^(%%~nxI^) 1>&2
) else (
    echo %WX_MSG_NO_LOG% 1>&2
)
exit /b %~2
