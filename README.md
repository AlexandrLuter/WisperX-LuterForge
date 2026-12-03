**English** · [Русский](README.ru.md)

# WisperX LuterForge · Local transcripts and subtitles on Windows

WisperX LuterForge turns audio and video into transcripts and SRT subtitles on your PC. To [transcribe new recordings automatically](#automate-transcription-with-a-watched-folder), drop them in `Listener Folder`. The app picks them up and moves the originals to `Output` alongside the results.

Double-click `START.bat` in File Explorer. The console shows the progress and requires no commands. Setup and the first model downloads need an internet connection. [Quick start](#-quick-start)

![WisperX LuterForge banner showing an audio waveform aligned to an SRT file and a video subtitle track](assets/readme/hero.svg)

![A user opens START.bat in File Explorer and finds an SRT and an MP4 copy in Output. The second chapter shows the watched folder moving a sample recording alongside its transcript.](assets/readme/demo-en.gif)

Double-click `START.bat` and pick up the SRT and the MP4 copy with a separate subtitle track from `Output`. In the second chapter, `START_LISTENER.bat` starts automatic transcription. The sample video disappears from `Listener Folder` and turns up alongside its transcript in `Output`. Waiting times are shortened. [Results in screenshots](assets/readme/demo-en.png) · [Try it in File Explorer](#caption-a-short-tutorial)

## 📥 Quick start

Use Windows 10 or 11 (64-bit) and a writable folder. Allow about 20–25 GB of free space for the first portable setup and model downloads. An NVIDIA GPU can accelerate processing. A CPU can run the transcription, too.

1. Select **Code → Download ZIP** and extract the archive. You can also clone the repository with Git.

   ```powershell
   git clone https://github.com/AlexandrLuter/WisperX-LuterForge.git
   Set-Location WisperX-LuterForge
   ```

2. Double-click `START.bat`. On the first installation, select **1 · Portable** or **2 · Standard**. Setup prepares Python, the transcription packages and FFmpeg. The app creates `config.json`, `Input` and `Output` if they are missing.
3. To transcribe without speaker labels, open the generated `config.json` in Notepad and change `"diarization": true` to `"diarization": false`. This works without a token. If you need speaker labels, keep `true` and [get a free Hugging Face token](#enable-speaker-labels).
4. Put an audio or video file in `Input` and double-click `START.bat`. Open `Output\<file-name>\` for `transcript.txt` and `subtitles.srt`. You can also drag a single recording onto `START.bat`. [Try it with the sample tutorial](#caption-a-short-tutorial)

### Portable setup (1 · Portable)

Choose this if you want to keep the app and its dependencies together. Python, packages and model caches live inside the project folder.

### Standard setup (2 · Standard)

Choose this if you prefer a per-user installation and shared caches. The runtime goes in `%LOCALAPPDATA%\WisperXLuterForge`. By default, your settings and results stay in the project folder.

---

## ✨ Features

### Make transcripts and captions

- **Audio and video inputs.** Open common formats such as WAV, MP3, M4A, MP4, MOV and MKV directly. FFmpeg extracts the audio from video for transcription.
- **Aligned speech timestamps.** WhisperX uses a language-specific alignment model when one is available. The result gives you time ranges to check against the recording.
- **Editable exports.** Use `write_txt`, `write_md` and `write_srt` to save plain text, timestamped Markdown and SRT captions.
- **Switchable subtitle tracks.** Set `embed_mode` to `"soft"` to copy the video and add a separate subtitle track. With a compatible MP4, the track uses `mov_text`.
- **Burned-in subtitles.** Set `embed_mode` to `"burn"` to make captions visible in the picture. FFmpeg re-encodes the video.
- **Keep an existing subtitle track.** Set `skip_videos_with_subtitles` to `true` to skip new embedding when a subtitle stream is already present. The transcript still runs.
- **Speech-language detection.** Leave `language` empty for automatic detection or enter a code such as `"en"` when you know the recording's language.
- **Speaker labels.** The app tags turns with labels such as `SPEAKER_00` so you can follow who is speaking. [Enable speaker labels and get a token](#enable-speaker-labels)
- **Compressed audio copies.** Enable `compress_media_output` to save an AAC-encoded `.m4a` for an audio input. Set its bitrate with `audio_bitrate`.

### Batch processing and automation

- **Process a batch in one run.** Put your audio and video in `Input` and double-click `START.bat`. The app processes the files in order.
- **Transcribe new recordings automatically.** Open `START_LISTENER.bat` once and leave it running. It picks up supported audio and video files that appear in `Listener Folder` and moves each successfully processed original to `Output` alongside its transcript. [Set up folder automation](#automate-transcription-with-a-watched-folder)
- **Skip completed files.** With `skip_existing: true`, the app skips a recording if its output folder already contains a transcript, an SRT or a completion marker. Use distinct file names. For example, `lesson.mp4` and `lesson.wav` share the same output folder name.
- **Per-file output folders.** Find the exports together by source name under `Output`, or change the location with `output_dir`.
- **Keep the original file in place.** With `START.bat` or the local MCP server, your editor or sync app can still find the source at its original path.

### File Explorer and console

- **Double-click or drag to start.** Double-click `START.bat` to process everything in `Input`. Drag a recording onto the BAT file to process that file directly.
- **Transcribe from the right-click menu.** Right-click a supported audio or video file in File Explorer and choose **Send to WisperX LuterForge**. The app processes the file from its current folder. To add the command, double-click `Turn_ON_Context_Export.bat` in `System bat files`. Run `Turn_OFF_Context_Export.bat` from the same folder to remove it.
- **Choose where to install dependencies.** Portable keeps them with the project. Standard uses Windows user folders. [Compare Portable and Standard](#portable-setup-1--portable)
- **CPU and CUDA.** Select devices independently with `asr_device_preference` for recognition and `torch_device_preference` for alignment and diarization. `"auto"` uses CUDA where the respective runtime can use it.
- **English and Russian console.** Set `console_language` to `"en"` or `"ru"`. This changes console messages independently of the speech language.
- **Stage progress and diagnostics.** Follow the current stage and elapsed time in the console. Run `START.bat --verbose` for detailed diagnostics.

### Connect AI assistants

- **Local transcription over MCP.** Connect Codex, Claude Code or another client that supports local MCP servers. The assistant can queue audio or video from your PC, wait for the results and use the transcript to draft notes. It submits one job per file. [Set up the local MCP connection](#local-mcp-setup)

![Audio is extracted from the MP4 and aligned to timestamps, then exported as an SRT and a separate track in the video copy](assets/readme/workflow-en.gif)

[Static workflow](assets/readme/workflow-en.svg)

---

## 📖 Use cases

### Caption a short tutorial

Use the [sample tutorial in English](assets/readme/tutorial-en.mp4). One run gives you an editable SRT and a copy of the video for checking captions during playback.

1. In `config.json`, set `console_language` and `language` to `"en"`, `diarization` to `false`, `write_srt` to `true` and `embed_mode` to `"soft"`. If you already processed the sample, set `output_dir` to a new folder before running it with different settings. The existing outputs can cause `skip_existing` to skip the sample.
2. Copy `tutorial-en.mp4` from `assets\readme` to `Input` and double-click `START.bat`. To process a single file directly, drag it onto `START.bat`.

3. Open `subtitles.srt` in `Output\tutorial-en`, or in the `tutorial-en` subfolder under your custom `output_dir`. The first cue includes the instruction to open the project folder. Open `tutorial-en.subbed.mp4` from the same folder and select the subtitle track in a compatible player.

<details>
<summary>Check the MP4 subtitle stream from PowerShell</summary>

After setup, FFprobe is available under `Core\bin`. The English sample produces a `mov_text` stream. If you changed `output_dir` or another input produced an MKV copy, use the actual path to the output file.

```powershell
.\Core\bin\ffprobe.exe -v error -select_streams s -show_entries stream=codec_name -of csv=p=0 .\Output\tutorial-en\tutorial-en.subbed.mp4
```

</details>

### Automate transcription with a watched folder

If you regularly receive meeting recordings or video lessons, set up a local watched folder. Start it once and let it process incoming recordings as they arrive.

1. After quick start, double-click `START_LISTENER.bat`. The app creates `Listener Folder` if it is missing, then watches it while the listener is running.
2. Set up your recording or export workflow to drop finished audio and video into `Listener Folder`. To test it, copy one finished recording with a unique name into the folder.
3. Open `Output\<file-name>\`. After a successful run the app moves the source there and saves the transcript alongside it. Send a copy to the watched folder if another app still needs the file at its original path.

### Ask an AI assistant for notes from a recording

Connect the [local MCP server](#local-mcp-setup) to Codex on the Windows computer where WisperX LuterForge runs. Give the assistant the path and say what you need.

> Transcribe `C:\Videos\meeting.mp4` with WisperX LuterForge. Wait for the result, read the full transcript and list the decisions with timestamps.

The assistant queues the file and reads the transcript once it is ready. You can inspect the job files under `Output\agents\<job_id>\`. WisperX processes the recording locally. The MCP client receives the transcript and handles it according to its own settings.

### Mark speaker turns in a meeting

1. [Get a token and enable model access](#enable-speaker-labels).
2. Set `diarization` and `write_md` to `true` in `config.json`. If you know the speaker count, set `diarization_min_speakers` and `diarization_max_speakers`.
3. Drag the recording onto `START.bat`. Compare the labels and timestamps in `transcript.md` with the audio, especially where voices overlap.

## 🛠️ Configuration and help

The app reads `config.json` beside `START.bat`. To configure it before the first launch, save a copy of the [example file](config.example.json) as `config.json`. If the file already exists, edit it directly. Set `"console_language": "en"` for English console messages.

[Data and network access](#data-and-network-access) · [Local MCP setup](#local-mcp-setup) · [Accessibility](ACCESSIBILITY.md) · [Report a problem](https://github.com/AlexandrLuter/WisperX-LuterForge/issues)

### Enable speaker labels

The Hugging Face token and access to pyannote Community-1 are free. The model identifies changes in who is speaking.

1. Sign in to Hugging Face and accept the terms on the [pyannote Community-1 model page](https://huggingface.co/pyannote/speaker-diarization-community-1).
2. Open [Access Tokens](https://huggingface.co/settings/tokens) and create a token that can read the model.
3. Set the Windows environment variable `HF_TOKEN` and set `"diarization": true` in `config.json`. Then open `START.bat` from File Explorer.

### Data and network access

Transcription runs on your PC. When you use `START.bat`, recordings, transcripts and logs are stored on disk. Setup downloads dependencies, and the libraries can fetch models on the first run or when you change the model or language. Setting `HF_HUB_OFFLINE=1` disables calls to Hugging Face Hub and requires the needed Hub models to be cached. Other downloads, such as PyTorch fetching Silero, can still occur. Dependencies can send usage metadata. [pyannote telemetry documentation](https://github.com/pyannote/pyannote-audio#telemetry)

A connected MCP client receives the transcript when it calls `read_result`. How that text is handled depends on the client.

<details>
<summary>Installation, performance and logs</summary>

- **First run takes longer.** Portable setup uses Python 3.11.9, WhisperX 3.8.5, FFmpeg 7.1.1 and PyTorch 2.8.0 with CUDA 12.8. The first use of a model can download weights afterward. Setup errors are logged in `Core\bootstrap.log`.
- **Setup cannot find `Get-FileHash` or `Expand-Archive`.** In the PowerShell window you are using, run `$env:PSModulePath = "$env:SystemRoot\System32\WindowsPowerShell\v1.0\Modules"` and retry `START.bat`. The setting applies to that window and its child processes.
- **Recognition uses too much memory.** Try a smaller `model`, reduce `batch_size_gpu` or set `asr_device_preference` to `"cpu"`. The separate `torch_device_preference` controls alignment and diarization.
- **A rerun skips the file.** Set `skip_existing` to `false` or use a new output directory. Review `Output\wisperx_luterforge.log` for processing errors.
- **See available flags.** Run `./START.bat --help` after setup. Run `./START.bat --verbose` to get more detailed output.

</details>

### Local MCP setup

Run `SETUP_MCP.bat` once. In your client, add a local server with the stdio transport. Use `cmd.exe` with arguments `/d`, `/c`, `START_MCP.bat` and set the project folder as the working directory. Clients that require a full script path can use the absolute path to `START_MCP.bat`. [Local stdio servers in Claude Code](https://code.claude.com/docs/en/mcp#option-3-add-a-local-stdio-server)

<details>
<summary>Codex configuration and job options</summary>

Add this block to [Codex `config.toml`](https://learn.chatgpt.com/docs/extend/mcp?surface=cli) and replace `cwd` with your project folder.

```toml
[mcp_servers.wisperx]
command = "cmd.exe"
args = ["/d", "/c", "START_MCP.bat"]
cwd = 'C:\Tools\WisperX LuterForge'
```

For timestamps, the assistant sets `timestamps: true` in `submit_transcription`. To request an SRT, it also adds `"srt"` to `formats`. The client checks status with `get_job` and reads the completed transcript with `read_result` until `next_offset` is `null`. A failed job points to its log.

Job IDs are valid for the current session. Files in `Output\agents\<job_id>\` remain on disk across restarts. Use `START.bat` to add a subtitle track to a video copy.

</details>

## Credits and license

WisperX LuterForge was created by [Alexandr Luter](https://github.com/AlexandrLuter). It uses [WhisperX](https://github.com/m-bain/whisperX), [pyannote.audio](https://github.com/pyannote/pyannote-audio) and [FFmpeg](https://ffmpeg.org/) under their own license terms. The repository has no separate license for the WisperX LuterForge source code.
