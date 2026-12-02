@echo off
setlocal

for %%I in ("%~dp0..") do set "ROOT=%%~fI"
call "%ROOT%\Core\console_env.bat"
set "RUN_LOG=%ROOT%\Core\context-export.log"

for %%E in (.mp4 .mkv .mov .avi .webm .m4v .wav .mp3 .m4a .aac .flac .ogg .opus .wma) do (
  reg query "HKCU\Software\Classes\SystemFileAssociations\%%E\shell\WisperXLuterForge" >nul 2>&1
  if not errorlevel 1 (
    reg delete "HKCU\Software\Classes\SystemFileAssociations\%%E\shell\WisperXLuterForge" /f >>"%RUN_LOG%" 2>&1 || goto :failed
  )
)

echo %WX_MSG_CONTEXT_OFF%
echo.
echo %WX_MSG_CLOSE%
pause >nul
exit /b 0

:failed
call "%ROOT%\Core\console_env.bat" failure 1 "%RUN_LOG%"
echo %WX_MSG_CLOSE%
pause >nul
exit /b 1
