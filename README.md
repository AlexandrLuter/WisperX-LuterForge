**English** · [Русский](README.ru.md)

# WisperX LuterForge · Local transcripts and subtitles on Windows

Transcribe audio and video on your PC. WisperX LuterForge uses WhisperX to align speech with timestamps and saves transcripts and subtitles from a file, a batch or a watched folder.

Sign in to GitHub with an account that has access to this repository. Follow the [quick start](#-quick-start) on 64-bit Windows. The installer and the initial model downloads need an internet connection.

![WisperX LuterForge banner showing an audio waveform aligned to an SRT file and a video subtitle track](assets/readme/hero.svg)

![Windows terminal recording showing an SRT and MP4 subtitle track, a two-file batch, and a rerun that skips finished files](assets/readme/demo-en.gif)

You have a short tutorial to caption. Use the SRT to edit the captions, or open the second MP4 and select its subtitle track in a compatible player. The terminal recording also shows a two-file batch and what happens when you run it again with completed results in place. The clips use synthetic speech and waiting times are shortened. [Static results](assets/readme/demo-en.png) · [Try the tutorial](#caption-a-short-tutorial)

## 📥 Quick start

Use Windows 10 or 11 (64-bit) and a writable folder. Allow about 20–25 GB of free space for the first portable setup and model downloads. An NVIDIA GPU can accelerate processing. A CPU can run the transcription, too.

1. Sign in, open **Code → Download ZIP**, and extract the archive. If Git is set up with access to the repository, clone it and open the project folder instead.

   ```powershell
   git clone https://github.com/AlexandrLuter/WisperX-LuterForge.git
   Set-Location WisperX-LuterForge
   ```

2. For a fresh setup, copy the example to `config.json`. Open that file and set `"diarization": false` to run the first transcription without speaker labels.

   ```powershell
   Copy-Item .\config.example.json .\config.json
   ```

3. Create `Input` in the project folder and put an audio or video file there. Run `START.bat` from the project folder. On a fresh setup, choose **1** for Portable when the installer asks. It prepares Python, the transcription packages and FFmpeg. Open `Output\<file-name>\` to find `transcript.txt` and `subtitles.srt`. [Reproduce the example from the demo](#caption-a-short-tutorial).

   ```powershell
   ./START.bat
   ```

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
- **Speaker labels.** Enable `diarization` and supply an authorized Hugging Face token. The result tags turns with labels such as `SPEAKER_00`.
- **Compressed audio copies.** Enable `compress_media_output` to save an AAC-encoded `.m4a` for an audio input. Set its bitrate with `audio_bitrate`.

### Process more files

- **Batch processing.** Pass one path or a folder to `START.bat`, or let it scan `Input`. It processes supported files in sequence.
- **Watched folder.** Keep `START_LISTENER.bat` running and drop finished recordings into `Listener Folder`. The listener moves a successfully processed source into its result folder.
- **Skip completed files.** Use `skip_existing` to reuse an output folder already recognized as complete. Use unique source names in a batch or watch folder because this check uses the file name without its extension.
- **Per-file output folders.** Find the exports together by source name under `Output`, or change the location with `output_dir`.
- **Source files stay in place in direct and MCP runs.** Use `START.bat` or the local MCP server when another process still needs the file at its original path.
- **Windows Explorer shortcut.** Run `Turn_ON_Context_Export.bat` in `System bat files` to add **Send to WisperX LuterForge** for supported file types. Use `Turn_OFF_Context_Export.bat` to remove it.
- **Local MCP queue.** A connected client can queue a file by its local path, check job status and read transcript segments in pages. The server processes its queue in order.

### Run and monitor on Windows

- **Portable or standard setup.** Choose **1** to keep Python, packages and caches with the project, or **2** to use Windows user folders and shared caches.
- **CPU and CUDA.** Select devices independently with `asr_device_preference` for recognition and `torch_device_preference` for alignment and diarization. `"auto"` uses CUDA where the respective runtime can use it.
- **English and Russian console.** Set `console_language` to `"en"` or `"ru"`. This changes console messages independently of the speech language.
- **Stage progress and diagnostics.** Follow the current stage and elapsed time in the console. Run `START.bat --verbose` for detailed diagnostics.
- **Local recognition with optional gated models.** The CLI processes media and saves results on your PC. Dependencies and model weights can be downloaded during setup and use. Speaker labeling needs separate access to the pyannote model. [Data and network access](#data-and-network-access)

![Audio is extracted from the MP4 and aligned to timestamps, then exported as an SRT and a separate track in the video copy](assets/readme/workflow-en.gif)

[Static workflow](assets/readme/workflow-en.svg)

---

## 📖 Use cases

### Caption a short tutorial

The [sample MP4](assets/readme/tutorial-en.mp4) contains synthetic English speech. Run it once to get a file for editing captions and a video copy for checking them during playback.

1. In `config.json` set `console_language` and `language` to `"en"`, `diarization` to `false`, `write_srt` to `true` and `embed_mode` to `"soft"`.
2. Run the launcher from the project folder.

   ```powershell
   ./START.bat .\assets\readme\tutorial-en.mp4
   ```

3. Open `Output\tutorial-en\subtitles.srt`. The first cue covers the spoken instructions about opening the project folder and checking the captions. Then open `tutorial-en.subbed.mp4` from the same folder and select the subtitle track in a compatible player.

<details>
<summary>Check the MP4 subtitle stream from PowerShell</summary>

After setup, FFprobe is available under `Core\bin`. The English sample produces a `mov_text` subtitle stream. If another input falls back to an MKV copy, use that output path for the check.

```powershell
.\Core\bin\ffprobe.exe -v error -select_streams s -show_entries stream=codec_name -of csv=p=0 .\Output\tutorial-en\tutorial-en.subbed.mp4
```

</details>

### Transcribe incoming recordings

1. Start `START_LISTENER.bat`.
2. Move a fully saved recording with a unique file name into `Listener Folder`.
3. Look for its transcript and the moved source together under `Output`. Keep a separate copy or use `START.bat` if an editor or sync process needs the original path.

### Mark speaker turns in a meeting

1. Accept the access terms for the [pyannote speaker model](https://huggingface.co/pyannote/speaker-diarization-community-1) and set `HF_TOKEN` in your environment.
2. Set `diarization` and `write_md` to `true` in `config.json`. If you know the speaker count, set `diarization_min_speakers` and `diarization_max_speakers`.
3. Run `START.bat` on the recording. Compare the speaker labels and timestamps in `transcript.md` with the recording, especially where voices overlap.

## 🛠️ Configuration and help

Edit `config.json` beside `START.bat`. The [example configuration](config.example.json) lists settings for model size, devices, folders, output formats and compression. [Data and network access](#data-and-network-access) · [Local MCP setup](#local-mcp-setup) · [Accessibility](ACCESSIBILITY.md) · [Report a problem](https://github.com/AlexandrLuter/WisperX-LuterForge/issues)

### Data and network access

Transcription runs on your PC. Recordings, transcripts and logs remain on local disk during ordinary CLI use. The installer downloads dependencies, and model libraries may fetch weights. The sample runs with `HF_HUB_OFFLINE=1` once the required speech and alignment weights are cached. A different model or language may need further downloads. Dependencies can send usage metadata. If you connect an MCP client, it receives the transcript when it calls `read_result`. What happens to that text next depends on the client. [pyannote telemetry documentation](https://github.com/pyannote/pyannote-audio#telemetry)

<details>
<summary>Installation, performance and logs</summary>

- **First run takes longer.** Portable setup uses Python 3.11.9, WhisperX 3.8.5, FFmpeg 7.1.1 and PyTorch 2.8.0 with CUDA 12.8. The first use of a model can download weights afterward. Setup errors are logged in `Core\bootstrap.log`.
- **Setup cannot find `Get-FileHash` or `Expand-Archive`.** In the PowerShell window you are using, run `$env:PSModulePath = "$env:SystemRoot\System32\WindowsPowerShell\v1.0\Modules"` and retry `START.bat`. The setting applies to that window and its child processes.
- **Recognition uses too much memory.** Try a smaller `model`, reduce `batch_size_gpu` or choose `"cpu"` for recognition. The separate `torch_device_preference` controls the other stages.
- **A rerun skips the file.** Set `skip_existing` to `false` or use a new output directory. Review `Output\wisperx_luterforge.log` for processing errors.
- **See available flags.** Run `./START.bat --help` after setup. Run `./START.bat --verbose` to get more detailed output.

</details>

### Local MCP setup

<details>
<summary>Connect a client and read a transcript</summary>

1. Run `SETUP_MCP.bat` once. Configure a local stdio client to launch `cmd.exe` with `/d`, `/c` and the absolute path to `START_MCP.bat` as its arguments.
2. Call `get_capabilities` for supported settings, then call `submit_transcription` with an absolute path on this Windows PC. Options apply to the job.
3. Poll `get_job` every 5–10 seconds. When the job completes, call `read_result`. Follow `next_offset` until it is `null`. A failed job points to its log.

The server keeps job IDs for the current session. Output remains in `Output\agents\<job_id>\` across restarts. To request an SRT, include `"srt"` in `formats` and set `timestamps` to `true`. Use the main launcher for embedding subtitles into video.

</details>

## Credits and license

WisperX LuterForge was created by [Alexandr Luter](https://github.com/AlexandrLuter). It uses [WhisperX](https://github.com/m-bain/whisperX), [pyannote.audio](https://github.com/pyannote/pyannote-audio) and [FFmpeg](https://ffmpeg.org/) under their own license terms. The repository has no separate license for the WisperX LuterForge source code.
