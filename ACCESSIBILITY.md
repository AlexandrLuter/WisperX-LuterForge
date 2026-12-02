# Accessibility · Доступность

[English](#english) · [Русский](#русский)

## English

WisperX LuterForge runs in a Windows console. You can start transcription by typing `START.bat` with a file path or with files already in `Input`. Initial setup accepts a keyboard choice. To change the console language, set `console_language` in `config.json`.

A Windows 64-bit console run was checked in English and Russian. A short MP4 produced a stand-alone SRT and a second MP4 with a subtitle track. Transcription stages and errors appear as text. `START.bat --verbose` produces more detail, and `Output/wisperx_luterforge.log` keeps a written record. TXT, Markdown and SRT can be opened in an editor of your choice. Each README also links to static alternatives for the animations.

Live progress redraws the current terminal line. Screen readers, Windows high contrast and large terminal fonts have yet to be tested. Report accessibility issues through the repository’s [Issues](https://github.com/AlexandrLuter/WisperX-LuterForge/issues). Include your Windows version, terminal, console language and the action that caused the problem.

## Русский

WisperX LuterForge работает в консоли Windows. Для расшифровки введите `START.bat` с путём к файлу или заранее положите запись в `Input`. Вариант установки выбирается с клавиатуры. Язык консоли задаётся параметром `console_language` в `config.json`.

Проверен запуск в 64-разрядной Windows с английскими и русскими сообщениями в консоли. Из короткого MP4 получились отдельный SRT и копия MP4 с дорожкой субтитров. Консоль выводит этапы и ошибки текстом. `START.bat --verbose` показывает подробности, а `Output/wisperx_luterforge.log` сохраняет журнал. TXT, Markdown и SRT можно открыть в удобном редакторе. В обеих версиях README есть ссылки на статичные варианты анимаций.

Индикатор прогресса перерисовывает текущую строку. Работу с экранной читалкой, контрастными темами Windows и крупным шрифтом терминала ещё предстоит проверить. О проблемах доступности сообщайте через [Issues](https://github.com/AlexandrLuter/WisperX-LuterForge/issues). Укажите версию Windows, терминал, язык консоли и действие, на котором возникла проблема.
