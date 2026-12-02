@echo off
setlocal

for %%I in ("%~dp0..") do set "ROOT=%%~fI"
set "HELPER=%ROOT%\System bat files\Send_To_Transcription.bat"

call "%ROOT%\Core\console_env.bat"
set "RUN_LOG=%ROOT%\Core\context-export.log"

if not exist "%HELPER%" (
  echo %WX_MSG_HELPER_MISSING% "%HELPER%" 1>&2
  echo %WX_MSG_HELPER_MISSING% "%HELPER%">>"%RUN_LOG%"
  goto :failed
)

reg add "HKCU\Software\Classes\SystemFileAssociations\.mp4\shell\WisperXLuterForge" /ve /d "Send to WisperX LuterForge" /f >>"%RUN_LOG%" 2>&1 || goto :failed
reg add "HKCU\Software\Classes\SystemFileAssociations\.mp4\shell\WisperXLuterForge\command" /ve /d "\"%HELPER%\" \"%%1\"" /f >>"%RUN_LOG%" 2>&1 || goto :failed

reg add "HKCU\Software\Classes\SystemFileAssociations\.mkv\shell\WisperXLuterForge" /ve /d "Send to WisperX LuterForge" /f >>"%RUN_LOG%" 2>&1 || goto :failed
reg add "HKCU\Software\Classes\SystemFileAssociations\.mkv\shell\WisperXLuterForge\command" /ve /d "\"%HELPER%\" \"%%1\"" /f >>"%RUN_LOG%" 2>&1 || goto :failed

reg add "HKCU\Software\Classes\SystemFileAssociations\.mov\shell\WisperXLuterForge" /ve /d "Send to WisperX LuterForge" /f >>"%RUN_LOG%" 2>&1 || goto :failed
reg add "HKCU\Software\Classes\SystemFileAssociations\.mov\shell\WisperXLuterForge\command" /ve /d "\"%HELPER%\" \"%%1\"" /f >>"%RUN_LOG%" 2>&1 || goto :failed

reg add "HKCU\Software\Classes\SystemFileAssociations\.avi\shell\WisperXLuterForge" /ve /d "Send to WisperX LuterForge" /f >>"%RUN_LOG%" 2>&1 || goto :failed
reg add "HKCU\Software\Classes\SystemFileAssociations\.avi\shell\WisperXLuterForge\command" /ve /d "\"%HELPER%\" \"%%1\"" /f >>"%RUN_LOG%" 2>&1 || goto :failed

reg add "HKCU\Software\Classes\SystemFileAssociations\.webm\shell\WisperXLuterForge" /ve /d "Send to WisperX LuterForge" /f >>"%RUN_LOG%" 2>&1 || goto :failed
reg add "HKCU\Software\Classes\SystemFileAssociations\.webm\shell\WisperXLuterForge\command" /ve /d "\"%HELPER%\" \"%%1\"" /f >>"%RUN_LOG%" 2>&1 || goto :failed

reg add "HKCU\Software\Classes\SystemFileAssociations\.m4v\shell\WisperXLuterForge" /ve /d "Send to WisperX LuterForge" /f >>"%RUN_LOG%" 2>&1 || goto :failed
reg add "HKCU\Software\Classes\SystemFileAssociations\.m4v\shell\WisperXLuterForge\command" /ve /d "\"%HELPER%\" \"%%1\"" /f >>"%RUN_LOG%" 2>&1 || goto :failed

reg add "HKCU\Software\Classes\SystemFileAssociations\.wav\shell\WisperXLuterForge" /ve /d "Send to WisperX LuterForge" /f >>"%RUN_LOG%" 2>&1 || goto :failed
reg add "HKCU\Software\Classes\SystemFileAssociations\.wav\shell\WisperXLuterForge\command" /ve /d "\"%HELPER%\" \"%%1\"" /f >>"%RUN_LOG%" 2>&1 || goto :failed

reg add "HKCU\Software\Classes\SystemFileAssociations\.mp3\shell\WisperXLuterForge" /ve /d "Send to WisperX LuterForge" /f >>"%RUN_LOG%" 2>&1 || goto :failed
reg add "HKCU\Software\Classes\SystemFileAssociations\.mp3\shell\WisperXLuterForge\command" /ve /d "\"%HELPER%\" \"%%1\"" /f >>"%RUN_LOG%" 2>&1 || goto :failed

reg add "HKCU\Software\Classes\SystemFileAssociations\.m4a\shell\WisperXLuterForge" /ve /d "Send to WisperX LuterForge" /f >>"%RUN_LOG%" 2>&1 || goto :failed
reg add "HKCU\Software\Classes\SystemFileAssociations\.m4a\shell\WisperXLuterForge\command" /ve /d "\"%HELPER%\" \"%%1\"" /f >>"%RUN_LOG%" 2>&1 || goto :failed

reg add "HKCU\Software\Classes\SystemFileAssociations\.aac\shell\WisperXLuterForge" /ve /d "Send to WisperX LuterForge" /f >>"%RUN_LOG%" 2>&1 || goto :failed
reg add "HKCU\Software\Classes\SystemFileAssociations\.aac\shell\WisperXLuterForge\command" /ve /d "\"%HELPER%\" \"%%1\"" /f >>"%RUN_LOG%" 2>&1 || goto :failed

reg add "HKCU\Software\Classes\SystemFileAssociations\.flac\shell\WisperXLuterForge" /ve /d "Send to WisperX LuterForge" /f >>"%RUN_LOG%" 2>&1 || goto :failed
reg add "HKCU\Software\Classes\SystemFileAssociations\.flac\shell\WisperXLuterForge\command" /ve /d "\"%HELPER%\" \"%%1\"" /f >>"%RUN_LOG%" 2>&1 || goto :failed

reg add "HKCU\Software\Classes\SystemFileAssociations\.ogg\shell\WisperXLuterForge" /ve /d "Send to WisperX LuterForge" /f >>"%RUN_LOG%" 2>&1 || goto :failed
reg add "HKCU\Software\Classes\SystemFileAssociations\.ogg\shell\WisperXLuterForge\command" /ve /d "\"%HELPER%\" \"%%1\"" /f >>"%RUN_LOG%" 2>&1 || goto :failed

reg add "HKCU\Software\Classes\SystemFileAssociations\.opus\shell\WisperXLuterForge" /ve /d "Send to WisperX LuterForge" /f >>"%RUN_LOG%" 2>&1 || goto :failed
reg add "HKCU\Software\Classes\SystemFileAssociations\.opus\shell\WisperXLuterForge\command" /ve /d "\"%HELPER%\" \"%%1\"" /f >>"%RUN_LOG%" 2>&1 || goto :failed

reg add "HKCU\Software\Classes\SystemFileAssociations\.wma\shell\WisperXLuterForge" /ve /d "Send to WisperX LuterForge" /f >>"%RUN_LOG%" 2>&1 || goto :failed
reg add "HKCU\Software\Classes\SystemFileAssociations\.wma\shell\WisperXLuterForge\command" /ve /d "\"%HELPER%\" \"%%1\"" /f >>"%RUN_LOG%" 2>&1 || goto :failed

echo %WX_MSG_CONTEXT_ON%
echo.
echo %WX_MSG_CLOSE%
pause >nul
exit /b 0

:failed
call "%ROOT%\Core\console_env.bat" failure 1 "%RUN_LOG%"
echo %WX_MSG_CLOSE%
pause >nul
exit /b 1
