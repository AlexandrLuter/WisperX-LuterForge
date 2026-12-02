@echo off
setlocal EnableExtensions

if /i "%~1"=="check" (
  set "WX_RUNTIME=%~2"
  set "PY=%~2\.venv\Scripts\python.exe"
  set "BOOTSTRAP_LOG=NUL"
  goto :check_venv
)

call "%~dp0portable_env.bat"
if errorlevel 1 exit /b 1
cd /d "%ROOT%"

set "BOOTSTRAP_LOG=%CORE%\bootstrap.log"
set "PY=%WX_PYTHON%"
set "UV=%WX_UV_EXE%"
set "RUN_STEP=%CORE%\run_step.ps1"

echo [BOOTSTRAP] WisperX LuterForge bootstrap (%WX_INSTALL_MODE%) > "%BOOTSTRAP_LOG%"
echo [BOOTSTRAP] Root: %ROOT%>> "%BOOTSTRAP_LOG%"
echo [BOOTSTRAP] Core: %CORE%>> "%BOOTSTRAP_LOG%"
echo [BOOTSTRAP] Log: %BOOTSTRAP_LOG%>> "%BOOTSTRAP_LOG%"

for %%F in (ffmpeg.exe ffprobe.exe avcodec-61.dll avdevice-61.dll avfilter-10.dll avformat-61.dll avutil-59.dll postproc-58.dll swresample-5.dll swscale-8.dll ffmpeg-LICENSE.txt) do if not exist "%CORE%\bin\%%F" goto :install_ffmpeg
goto :check_existing
:install_ffmpeg
set "RUN_COMMAND=powershell -NoProfile -ExecutionPolicy Bypass -File "%CORE%\install_ffmpeg.ps1""
call :run_step "%WX_MSG_FFMPEG%"
if errorlevel 1 exit /b 11

:check_existing
call :check_python
if errorlevel 1 goto :prepare_environment
call :configure_ffmpeg_dlls
if errorlevel 1 exit /b 12
call :check_venv
if "%ERRORLEVEL%"=="0" (
  echo [BOOTSTRAP] Existing environment is ready.>> "%BOOTSTRAP_LOG%"
  exit /b 0
)

:prepare_environment
echo %WX_MSG_PREPARE%
echo [BOOTSTRAP] Preparing compatible Python dependencies...>> "%BOOTSTRAP_LOG%"
echo %WX_MSG_FIRST_RUN%
echo [BOOTSTRAP] First launch can take 10-30 minutes depending on internet speed.>> "%BOOTSTRAP_LOG%"

call :check_python
if not errorlevel 1 goto :install_runtime
call :create_venv
if errorlevel 1 exit /b %ERRORLEVEL%

:install_runtime
call :configure_ffmpeg_dlls
if errorlevel 1 exit /b 12
call :install_packages
if not "%ERRORLEVEL%"=="0" exit /b %ERRORLEVEL%

call :check_venv
if not "%ERRORLEVEL%"=="0" (
  echo %WX_MSG_VALIDATION_FAIL%
  echo %WX_MSG_BOOT_FAIL% "%BOOTSTRAP_LOG%".
  exit /b 10
)

echo %WX_MSG_SETUP_READY%
echo [BOOTSTRAP] Environment is ready.>> "%BOOTSTRAP_LOG%"
exit /b 0

:check_python
if not exist "%PY%" exit /b 1
"%PY%" -c "import sys,pathlib; import os; expected=pathlib.Path(os.environ['WX_RUNTIME'], '.venv').resolve(); raise SystemExit(0 if pathlib.Path(sys.prefix).resolve() == expected and sys.version_info[:2] == (3, 11) else 2)" >> "%BOOTSTRAP_LOG%" 2>&1
exit /b %ERRORLEVEL%

:configure_ffmpeg_dlls
rem Python's Windows DLL loader does not search PATH for extension dependencies.
"%PY%" -c "import os, sysconfig; from pathlib import Path; folder=ascii(str(Path(os.environ['CORE'], 'bin'))); hook=Path(sysconfig.get_path('purelib'), 'wisperx_ffmpeg.pth'); line=f'import os; os.add_dll_directory({folder}) if os.path.isdir({folder}) else None'+chr(10); hook.is_file() and hook.read_text(encoding='ascii') == line or hook.write_text(line, encoding='ascii')" >> "%BOOTSTRAP_LOG%" 2>&1
exit /b %ERRORLEVEL%

:check_venv
call :check_python
if errorlevel 1 exit /b 1
"%PY%" -c "from importlib.metadata import version; expected={'torch':'2.8.0+cu128','torchvision':'0.23.0+cu128','torchaudio':'2.8.0+cu128','torchcodec':'0.7.0','whisperx':'3.8.5'}; actual={pkg:version(pkg) for pkg in expected}; print(actual); raise SystemExit(actual != expected)" >> "%BOOTSTRAP_LOG%" 2>&1
if errorlevel 1 exit /b 1
"%PY%" -c "import importlib.util; import torchcodec; mods=['numpy','soundfile','rich','ctranslate2','faster_whisper','pyannote.audio','huggingface_hub','transformers']; missing=[m for m in mods if importlib.util.find_spec(m) is None]; print('missing', missing); raise SystemExit(bool(missing))" >> "%BOOTSTRAP_LOG%" 2>&1
exit /b %ERRORLEVEL%

:create_venv
if not exist "%WX_RUNTIME%" mkdir "%WX_RUNTIME%"
if /i "%WX_INSTALL_MODE%"=="standard" (
  call :system_venv
  if not errorlevel 1 exit /b 0
)
call :ensure_uv
if exist "%UV%" (
  set "RUN_COMMAND="%UV%" python install 3.11.9"
  if /i "%WX_INSTALL_MODE%"=="portable" set "RUN_COMMAND="%UV%" python install --no-bin 3.11.9"
  call :run_step "%WX_MSG_UV_PYTHON%"
  if not errorlevel 1 (
    set "RUN_COMMAND="%UV%" venv --clear --seed --managed-python --python 3.11.9 "%WX_RUNTIME%\.venv""
    call :run_step "%WX_MSG_UV_VENV%"
    if not errorlevel 1 exit /b 0
  )
  echo [WARN] uv Python setup failed.>> "%BOOTSTRAP_LOG%"
)
if /i "%WX_INSTALL_MODE%"=="portable" (
  call :system_venv
  if not errorlevel 1 exit /b 0
)
echo %WX_MSG_VENV_FAIL%
echo %WX_MSG_BOOT_FAIL% "%BOOTSTRAP_LOG%".
exit /b 3

:system_venv
py -3.11 -c "import sys; print(sys.version)" >> "%BOOTSTRAP_LOG%" 2>&1
if "%ERRORLEVEL%"=="0" (
  set "RUN_COMMAND=py -3.11 -m venv --clear "%WX_RUNTIME%\.venv""
  call :run_step "%WX_MSG_SYSTEM_VENV%"
  if errorlevel 1 exit /b 1
  exit /b 0
)

python -c "import sys; raise SystemExit(0 if sys.version_info[:2] == (3, 11) else 1)" >> "%BOOTSTRAP_LOG%" 2>&1
if "%ERRORLEVEL%"=="0" (
  set "RUN_COMMAND=python -m venv --clear "%WX_RUNTIME%\.venv""
  call :run_step "Creating local virtual environment via python.exe"
  if errorlevel 1 exit /b 1
  exit /b 0
)

exit /b 1

:ensure_uv
if exist "%UV%" exit /b 0
set "RUN_COMMAND=powershell -NoProfile -ExecutionPolicy Bypass -File "%CORE%\install_uv.ps1""
call :run_step "%WX_MSG_UV_DOWNLOAD%"
exit /b 0

:install_packages
if not exist "%PY%" (
  echo %WX_MSG_PY_MISSING% "%PY%"
  exit /b 4
)
call :ensure_pip
if not "%ERRORLEVEL%"=="0" exit /b 9

set "RUN_COMMAND="%PY%" -m pip install pip setuptools wheel --disable-pip-version-check --progress-bar on"
call :run_step "%WX_MSG_PACKAGING%"
if not "%ERRORLEVEL%"=="0" exit /b 5

set "TORCH_PACKAGES=torch==2.8.0+cu128 torchvision==0.23.0+cu128 torchaudio==2.8.0+cu128"
set "TORCH_INDEX=https://download.pytorch.org/whl/cu128"
set "RUN_COMMAND="%PY%" -m pip install --upgrade %TORCH_PACKAGES% --index-url %TORCH_INDEX% --disable-pip-version-check --progress-bar on"
if exist "%UV%" set "RUN_COMMAND="%UV%" pip install --python "%PY%" --index %TORCH_INDEX% %TORCH_PACKAGES%"
call :run_step "%WX_MSG_TORCH%"
if not "%ERRORLEVEL%"=="0" exit /b 6

set "RUN_COMMAND="%PY%" -m pip install -r "%CORE%\requirements_runtime_no_torch.txt" -r "%CORE%\requirements.txt" --disable-pip-version-check --progress-bar on"
call :run_step "%WX_MSG_PACKAGES%"
if errorlevel 1 exit /b 7

set "RUN_COMMAND="%PY%" -m pip check --disable-pip-version-check"
call :run_step "%WX_MSG_PACKAGE_CHECK%"
exit /b %ERRORLEVEL%

:ensure_pip
"%PY%" -m pip --version >> "%BOOTSTRAP_LOG%" 2>&1
if "%ERRORLEVEL%"=="0" exit /b 0
echo %WX_MSG_PIP_MISSING%
echo [BOOTSTRAP] pip is missing in the new venv. Bootstrapping pip...>> "%BOOTSTRAP_LOG%"
set "RUN_COMMAND="%PY%" -m ensurepip --upgrade"
call :run_step "%WX_MSG_ENSURE_PIP%"
if not "%ERRORLEVEL%"=="0" exit /b %ERRORLEVEL%
"%PY%" -m pip --version >> "%BOOTSTRAP_LOG%" 2>&1
exit /b %ERRORLEVEL%

:run_step
powershell -NoProfile -ExecutionPolicy Bypass -File "%RUN_STEP%" -Title "%~1" -LogPath "%BOOTSTRAP_LOG%"
set "STEP_EXIT=%ERRORLEVEL%"
set "RUN_COMMAND="
exit /b %STEP_EXIT%
