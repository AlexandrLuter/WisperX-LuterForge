# -*- coding: utf-8 -*-
"""
WisperX LuterForge (Windows 10/11) — batch transcribe audio/video + optional diarization + SRT/TXT/MD + embed subtitles.

This build focuses on "it just works" diarization on modern PyTorch:
- Fixes PyTorch >=2.6 weights_only restrictions for pyannote checkpoints.
- If safe allowlist is not enough, retries diarization init with a temporary torch.load monkeypatch (weights_only=False).
  SECURITY NOTE: this retry is only triggered after a safe-load failure and is intended for TRUSTED checkpoints
  (e.g., official pyannote models from Hugging Face).
- Auto speaker count by default (min/max = 0), with one automatic retry (2..6) if auto collapses to 0/1 speaker.
- If word-level speaker labels are missing, assigns speaker per segment by time-overlap with diarization annotation.

Config file: ../config.json when launched from Core. Legacy: %APPDATA%\\WisperXLuterForge\\config.json
"""

from __future__ import annotations

import argparse
import atexit
import json
import inspect
import importlib.metadata
import logging
import os
import re
import subprocess
import sys
import time
import traceback
import warnings
from dataclasses import asdict, dataclass
from pathlib import Path
from tempfile import NamedTemporaryFile, TemporaryDirectory, TemporaryFile
from threading import Event, Thread
from typing import Any, Callable, Dict, Iterator, List, Optional, Tuple
from collections import Counter
from contextlib import contextmanager, nullcontext

if __name__ == "__main__" and not os.environ.get("WX_UI_READY"):
    print("WisperX LuterForge ...", flush=True)

from rich.console import Console
from rich.live import Live
from rich.logging import RichHandler
from rich.progress import BarColumn, Progress, SpinnerColumn, TaskProgressColumn, TextColumn, TimeElapsedColumn
from rich.segment import ControlType, Segment, Segments
from rich.text import Text

console = Console()
progress_log = logging.getLogger("wisperx_luterforge.progress")
APP_NAME = "WisperXLuterForge"

AUDIO_EXT = {".wav", ".mp3", ".m4a", ".aac", ".flac", ".ogg", ".opus", ".wma"}
VIDEO_EXT = {".mp4", ".mkv", ".mov", ".avi", ".webm", ".m4v"}


@dataclass
class AppConfig:
    input_dir: str = "Input"
    output_dir: str = "Output"
    listener_dir: str = "Listener Folder"
    listener_poll_seconds: float = 2.0

    # Paths (optional; empty => use ./bin or PATH)
    ffmpeg_path: str = ""   # e.g. "C:\\ffmpeg\\bin\\ffmpeg.exe"
    ffprobe_path: str = ""  # e.g. "C:\\ffmpeg\\bin\\ffprobe.exe"

    # Devices
    asr_device_preference: str = "auto"    # auto | cuda | cpu
    torch_device_preference: str = "auto"  # auto | cuda | cpu

    # ASR compute type (faster-whisper / ctranslate2)
    asr_compute_type_gpu: str = "float16"  # float16 | int8_float16 | int8
    asr_compute_type_cpu: str = "int8"     # int8 | int8_float16 | float32

    # Torch serialization safety (for pyannote checkpoints)
    torch_force_no_weights_only_load: bool = True
    torch_force_weights_only_load: bool = False  # should almost never be true

    # HuggingFace cache tweaks (Windows)
    hf_hub_disable_symlinks_warning: bool = True

    # WhisperX
    model: str = "large-v3"
    language: str = ""  # empty => auto-detect
    language_detection_vad_segments: int = 4
    language_detection_threshold: float = 1.1
    batch_size_gpu: int = 16
    batch_size_cpu: int = 4

    # VAD
    vad_method: str = "silero"  # silero | pyannote

    # Diarization
    diarization: bool = True
    hf_token: str = ""  # best via env HF_TOKEN
    diarization_min_speakers: int = 0  # 0 => auto
    diarization_max_speakers: int = 0  # 0 => auto

    # Auto fallback (no need to set min/max manually)
    diarization_auto_fallback: bool = True
    diarization_auto_fallback_min_speakers: int = 2
    diarization_auto_fallback_max_speakers: int = 6
    diarization_auto_fallback_min_duration_sec: int = 45

    # Behaviour
    console_language: str = "en"
    quiet_console: bool = True
    suppress_python_warnings: bool = True
    suppress_third_party_console_logs: bool = True
    skip_existing: bool = True
    skip_videos_with_subtitles: bool = True

    # Output files
    write_txt: bool = True
    write_md: bool = True
    write_srt: bool = True

    # Embed subtitles into video
    embed_mode: str = "soft"  # off | soft | burn
    prefer_nvenc_for_burnin: bool = False
    compress_media_output: bool = True
    video_max_height: int = 720
    video_x264_crf: int = 21
    video_x264_preset: str = "slow"
    video_nvenc_cq: int = 23
    audio_bitrate: str = "128k"

    # Formatting
    speaker_unknown_label: str = "SPEAKER_00"

    def text(self, en: str, ru: str) -> str:
        return ru if self.console_language == "ru" else en


@dataclass
class RuntimeProbe:
    python_executable: str = sys.executable
    python_version: str = sys.version.split()[0]
    whisperx_version: str = "unknown"
    torch_version: str = "not installed"
    torch_cuda_version: str = "n/a"
    torch_cuda_available: bool = False
    torch_cuda_device_count: int = 0
    torch_cuda_arch_list: List[str] = None  # type: ignore[assignment]
    torch_gpu_name: str = ""
    torch_gpu_capability: str = ""
    ctranslate2_version: str = "not installed"
    ct_cuda_device_count: int = 0
    pyannote_version: str = "not installed"

    def __post_init__(self) -> None:
        if self.torch_cuda_arch_list is None:
            self.torch_cuda_arch_list = []


def collect_runtime_probe() -> RuntimeProbe:
    probe = RuntimeProbe()

    try:
        import whisperx  # type: ignore
        probe.whisperx_version = getattr(whisperx, "__version__", "") or importlib.metadata.version("whisperx")
    except Exception:
        pass

    try:
        import torch  # type: ignore
        probe.torch_version = getattr(torch, "__version__", "unknown")
        probe.torch_cuda_version = getattr(getattr(torch, "version", None), "cuda", None) or "cpu"
        probe.torch_cuda_available = bool(torch.cuda.is_available())
        if probe.torch_cuda_available:
            probe.torch_cuda_device_count = int(torch.cuda.device_count())
            if probe.torch_cuda_device_count > 0:
                try:
                    probe.torch_gpu_name = str(torch.cuda.get_device_name(0))
                except Exception:
                    pass
                try:
                    cap = torch.cuda.get_device_capability(0)
                    probe.torch_gpu_capability = f"sm_{cap[0]}{cap[1]}"
                except Exception:
                    pass
        try:
            probe.torch_cuda_arch_list = list(torch.cuda.get_arch_list())
        except Exception:
            probe.torch_cuda_arch_list = []
    except Exception:
        pass

    try:
        import ctranslate2  # type: ignore
        probe.ctranslate2_version = getattr(ctranslate2, "__version__", "unknown")
        fn = getattr(ctranslate2, "get_cuda_device_count", None)
        if callable(fn):
            probe.ct_cuda_device_count = int(fn())
    except Exception:
        pass

    try:
        probe.pyannote_version = importlib.metadata.version("pyannote.audio")
    except importlib.metadata.PackageNotFoundError:
        pass

    return probe


def explain_device_plan(probe: RuntimeProbe, asr_device: str, torch_device: str, cfg: AppConfig) -> List[str]:
    notes: List[str] = []

    if probe.ct_cuda_device_count <= 0:
        notes.append(cfg.text(
            "CTranslate2 cannot see a CUDA device. ASR will run on CPU.",
            "CTranslate2 не видит CUDA. Распознавание будет работать на CPU.",
        ))
    elif asr_device == "cuda":
        notes.append(cfg.text(
            "CTranslate2 detected %d CUDA device(s).",
            "CTranslate2 обнаружил CUDA-устройств: %d.",
        ) % probe.ct_cuda_device_count)

    if not probe.torch_cuda_available:
        notes.append(cfg.text(
            "PyTorch cannot see CUDA. Alignment and diarization will run on CPU.",
            "PyTorch не видит CUDA. Уточнение таймкодов и разделение по спикерам будут работать на CPU.",
        ))
    else:
        if probe.torch_gpu_name:
            notes.append(
                cfg.text("PyTorch detected GPU: %s %s | CUDA %s.", "PyTorch обнаружил GPU: %s %s | CUDA %s.")
                % (probe.torch_gpu_name, probe.torch_gpu_capability or "", probe.torch_cuda_version)
            )
        if probe.torch_cuda_arch_list:
            archs = ', '.join(probe.torch_cuda_arch_list)
            notes.append(cfg.text("PyTorch architectures: %s", "Архитектуры PyTorch: %s") % archs)
            if probe.torch_gpu_capability and probe.torch_gpu_capability not in probe.torch_cuda_arch_list:
                notes.append(
                    cfg.text(
                        "The PyTorch build does not list the GPU architecture.",
                        "В списке архитектур сборки PyTorch отсутствует архитектура видеокарты.",
                    )
                )

    if asr_device == "cuda" and torch_device == "cpu":
        notes.append(cfg.text(
            "Mixed devices: ASR on GPU, alignment and diarization on CPU.",
            "Распознавание на GPU, уточнение таймкодов и разделение по спикерам на CPU.",
        ))
    elif asr_device == "cpu" and torch_device == "cpu":
        notes.append(cfg.text("All stages use the CPU.", "Все этапы выполняются на CPU."))
    return notes


def log_runtime_probe(probe: RuntimeProbe, asr_device: str, torch_device: str, cfg: AppConfig) -> None:
    logging.info(cfg.text("Runtime", "Окружение"))
    logging.info("  Python      : %s (%s)", probe.python_version, probe.python_executable)
    logging.info("  WhisperX    : %s", probe.whisperx_version)
    logging.info("  CTranslate2 : %s | CUDA devices=%d", probe.ctranslate2_version, probe.ct_cuda_device_count)
    logging.info(
        "  Torch       : %s | torch.version.cuda=%s | cuda_available=%s | device_count=%d",
        probe.torch_version,
        probe.torch_cuda_version,
        probe.torch_cuda_available,
        probe.torch_cuda_device_count,
    )
    if probe.torch_gpu_name:
        logging.info("  Torch GPU   : %s %s", probe.torch_gpu_name, probe.torch_gpu_capability)
    if probe.torch_cuda_arch_list:
        logging.info("  Torch archs : %s", ", ".join(probe.torch_cuda_arch_list))
    logging.info("  pyannote    : %s", probe.pyannote_version)

    logging.info(cfg.text("Device plan", "Распределение по устройствам"))
    logging.info("  ASR         : %s", asr_device)
    logging.info("  Align/diar  : %s", torch_device)
    for note in explain_device_plan(probe, asr_device, torch_device, cfg):
        logging.info("  -> %s", note)


def legacy_user_config_path() -> Path:
    """Old location used by earlier builds (kept for migration)."""
    appdata = os.environ.get("APPDATA")
    if not appdata:
        appdata = str(Path.home() / ".config")
    return Path(appdata) / APP_NAME / "config.json"


def local_config_path(root_dir: Path) -> Path:
    """Primary config location: project root, next to the public folders."""
    return root_dir / "config.json"


def configure_portable_environment(root_dir: Path, core_dir: Path) -> None:
    """Configure portable caches when selected and make bundled binaries available."""
    if os.environ.get("WX_INSTALL_MODE") != "standard":
        cache_dir = core_dir / "cache"
        env_defaults = {
            "HF_HOME": str(cache_dir / "huggingface"),
            "HF_HUB_CACHE": str(cache_dir / "huggingface" / "hub"),
            "TORCH_HOME": str(cache_dir / "torch"),
            "XDG_CACHE_HOME": str(cache_dir),
            "PIP_CACHE_DIR": str(cache_dir / "pip"),
            "UV_CACHE_DIR": str(cache_dir / "uv"),
            "UV_PYTHON_INSTALL_DIR": str(core_dir / "Python"),
            "MPLCONFIGDIR": str(cache_dir / "matplotlib"),
            "NUMBA_CACHE_DIR": str(cache_dir / "numba"),
            "WHISPER_CACHE": str(cache_dir / "whisper"),
            "PYTHONUTF8": "1",
            "PYTHONDONTWRITEBYTECODE": "1",
        }
        for key, value in env_defaults.items():
            os.environ.setdefault(key, value)

        for key in (
            "HF_HOME",
            "HF_HUB_CACHE",
            "TORCH_HOME",
            "XDG_CACHE_HOME",
            "PIP_CACHE_DIR",
            "UV_CACHE_DIR",
            "MPLCONFIGDIR",
            "NUMBA_CACHE_DIR",
            "WHISPER_CACHE",
        ):
            try:
                Path(os.environ[key]).mkdir(parents=True, exist_ok=True)
            except Exception:
                pass

    bin_dir = core_dir / "bin"
    if bin_dir.exists():
        os.environ["PATH"] = f"{bin_dir}{os.pathsep}{os.environ.get('PATH', '')}"
        if os.name == "nt" and hasattr(os, "add_dll_directory"):
            try:
                os.add_dll_directory(str(bin_dir))
            except Exception:
                pass


def _merge_config_dict(data: Dict[str, Any]) -> Dict[str, Any]:
    """Merge user JSON with defaults, ignoring unknown keys (forward-compatible)."""
    defaults = asdict(AppConfig())
    if not isinstance(data, dict):
        return defaults
    allowed = set(defaults.keys())
    cleaned = {k: v for k, v in data.items() if k in allowed}
    return {**defaults, **cleaned}


def normalize_config(cfg: AppConfig) -> AppConfig:
    """Normalize user-editable values so every accepted setting has defined behavior."""
    cfg.console_language = "ru" if str(cfg.console_language).strip().lower() == "ru" else "en"
    cfg.input_dir = str(cfg.input_dir or "Input")
    cfg.output_dir = str(cfg.output_dir or "Output")
    cfg.listener_dir = str(cfg.listener_dir or "Listener Folder")
    cfg.listener_poll_seconds = min(60.0, max(0.2, float(cfg.listener_poll_seconds)))

    cfg.asr_device_preference = str(cfg.asr_device_preference or "auto").strip().lower()
    if cfg.asr_device_preference == "gpu":
        cfg.asr_device_preference = "cuda"
    if cfg.asr_device_preference not in {"auto", "cpu", "cuda"}:
        cfg.asr_device_preference = "auto"

    cfg.torch_device_preference = str(cfg.torch_device_preference or "auto").strip().lower()
    if cfg.torch_device_preference == "gpu":
        cfg.torch_device_preference = "cuda"
    if cfg.torch_device_preference not in {"auto", "cpu", "cuda"}:
        cfg.torch_device_preference = "auto"

    cfg.asr_compute_type_gpu = str(cfg.asr_compute_type_gpu or "float16").strip().lower()
    if cfg.asr_compute_type_gpu not in {"float16", "float32", "int8", "int8_float16"}:
        cfg.asr_compute_type_gpu = "float16"
    cfg.asr_compute_type_cpu = str(cfg.asr_compute_type_cpu or "int8").strip().lower()
    if cfg.asr_compute_type_cpu not in {"int8", "int16", "float32"}:
        cfg.asr_compute_type_cpu = "int8"

    cfg.model = str(cfg.model or "large-v3").strip()
    cfg.language = str(cfg.language or "").strip().lower()
    cfg.language_detection_vad_segments = min(16, max(1, int(cfg.language_detection_vad_segments)))
    cfg.language_detection_threshold = max(0.0, float(cfg.language_detection_threshold))
    cfg.batch_size_gpu = min(128, max(1, int(cfg.batch_size_gpu)))
    cfg.batch_size_cpu = min(32, max(1, int(cfg.batch_size_cpu)))
    cfg.vad_method = str(cfg.vad_method or "silero").strip().lower()
    if cfg.vad_method not in {"silero", "pyannote"}:
        cfg.vad_method = "silero"

    cfg.diarization_min_speakers = min(64, max(0, int(cfg.diarization_min_speakers)))
    cfg.diarization_max_speakers = min(64, max(0, int(cfg.diarization_max_speakers)))
    if cfg.diarization_min_speakers and cfg.diarization_max_speakers:
        cfg.diarization_max_speakers = max(cfg.diarization_min_speakers, cfg.diarization_max_speakers)
    cfg.diarization_auto_fallback_min_speakers = min(64, max(1, int(cfg.diarization_auto_fallback_min_speakers)))
    cfg.diarization_auto_fallback_max_speakers = min(64, max(1, int(cfg.diarization_auto_fallback_max_speakers)))
    cfg.diarization_auto_fallback_max_speakers = max(
        cfg.diarization_auto_fallback_min_speakers,
        cfg.diarization_auto_fallback_max_speakers,
    )
    cfg.diarization_auto_fallback_min_duration_sec = min(
        86400, max(1, int(cfg.diarization_auto_fallback_min_duration_sec))
    )

    cfg.embed_mode = str(cfg.embed_mode or "off").strip().lower()
    if cfg.embed_mode not in {"off", "soft", "burn"}:
        cfg.embed_mode = "off"
    cfg.video_max_height = max(0, int(cfg.video_max_height))
    cfg.video_x264_crf = min(51, max(0, int(cfg.video_x264_crf)))
    cfg.video_x264_preset = str(cfg.video_x264_preset or "slow").strip()
    cfg.video_nvenc_cq = min(51, max(0, int(cfg.video_nvenc_cq)))
    cfg.audio_bitrate = str(cfg.audio_bitrate or "128k").strip()
    cfg.speaker_unknown_label = str(cfg.speaker_unknown_label or "").strip()

    if cfg.torch_force_weights_only_load:
        cfg.torch_force_no_weights_only_load = False
    return cfg


def load_or_create_config(root_dir: Path) -> Tuple[AppConfig, Path]:
    """Load config from ./config.json. If missing, create it with defaults and continue.

    Migration: if legacy %APPDATA% config exists and local config does not, we import it once.
    """
    cfg_path = local_config_path(root_dir)

    if not cfg_path.exists():
        # One-time import from legacy path if present
        legacy = legacy_user_config_path()
        if legacy.exists():
            try:
                data = json.loads(legacy.read_text(encoding="utf-8"))
                merged = _merge_config_dict(data)
                cfg = normalize_config(AppConfig(**merged))
                cfg_path.write_text(json.dumps(asdict(cfg), ensure_ascii=False, indent=2), encoding="utf-8")
                return cfg, cfg_path
            except Exception:
                pass

        cfg = normalize_config(AppConfig())
        cfg_path.write_text(json.dumps(asdict(cfg), ensure_ascii=False, indent=2), encoding="utf-8")
        return cfg, cfg_path

    # Load local
    data = {}
    try:
        data = json.loads(cfg_path.read_text(encoding="utf-8-sig"))
        merged = _merge_config_dict(data)
        cfg = normalize_config(AppConfig(**merged))
        return cfg, cfg_path
    except Exception as e:
        cfg = AppConfig(**_merge_config_dict(data))
        cfg.console_language = str(cfg.console_language).strip().lower()
        console.print(Text(cfg.text(
            "Invalid config %s (%s). Restoring defaults.",
            "Некорректная конфигурация %s (%s). Восстанавливаю настройки по умолчанию.",
        ) % (cfg_path, e), style="yellow"))
        cfg = normalize_config(AppConfig())
        cfg_path.write_text(json.dumps(asdict(cfg), ensure_ascii=False, indent=2), encoding="utf-8")
        return cfg, cfg_path


def supports_live_progress() -> bool:
    if not console.is_interactive or not console.is_terminal or console.is_dumb_terminal:
        return False
    if not console.legacy_windows:
        return True

    import ctypes
    import msvcrt
    from ctypes import wintypes

    kernel = ctypes.WinDLL("kernel32")
    get_mode = kernel.GetConsoleMode
    get_mode.argtypes = (wintypes.HANDLE, ctypes.POINTER(wintypes.DWORD))
    set_mode = kernel.SetConsoleMode
    set_mode.argtypes = (wintypes.HANDLE, wintypes.DWORD)
    try:
        handle = msvcrt.get_osfhandle(console.file.fileno())
    except OSError:
        return False
    mode = wintypes.DWORD()
    if not get_mode(handle, ctypes.byref(mode)):
        return False
    if not set_mode(handle, mode.value | 0x0004):  # ENABLE_VIRTUAL_TERMINAL_PROCESSING
        return False
    atexit.register(set_mode, handle, mode.value)
    console.legacy_windows = False
    return True


class ProgressLine(Live):
    def process_renderables(self, renderables):
        # The cursor stays at column zero of the live row. Erase through the
        # bottom of the viewport so a resize can never leave reflowed fragments.
        control = ((ControlType.CARRIAGE_RETURN,),)
        clear = Segments([Segment("\r\x1b[J", control=control)])
        width = self.console.width - 1
        with self._lock:
            if not self.is_started or width < 1:
                return [clear, *renderables]
            options = self.console.options.update(width=width, height=1)
            rows = self.console.render_lines(self.get_renderable(), options, pad=False)
            if not rows or not rows[0]:
                return [clear, *renderables]
            # Turn off wrapping while writing in case the window changes again
            # between reading its width and sending this frame.
            frame = Segments([
                Segment("\x1b[?7l", control=control),
                *rows[0],
                Segment("\r\x1b[?7h\r", control=control),
            ])
            return [clear, *renderables, frame]


class StageDisplay:
    def __init__(self, cfg: AppConfig) -> None:
        self.cfg = cfg
        self.files_left = 0
        self.pending_files = 0
        self.active_stage: Optional[Tuple[int, str]] = None
        self.stage_index = 0
        self.stage_total = 0
        self.replay_through = 0
        self.progress = Progress(
            SpinnerColumn(),
            TextColumn("[{task.fields[index]}/{task.fields[display].stage_total}] {task.description}", markup=False),
            BarColumn(bar_width=None), TaskProgressColumn(),
            TextColumn("{task.fields[display].remaining}", markup=False), TimeElapsedColumn(),
            console=console, disable=not supports_live_progress(), transient=True,
        )
        self.progress.live = ProgressLine(
            console=console, get_renderable=self.render_progress, refresh_per_second=8, transient=True,
        )

    def render_progress(self):
        tasks = self.progress.tasks
        if tasks and console.width < 55:
            task = tasks[0]
            status = f"{task.percentage:.0f}%" if task.total else f"{int(task.elapsed or 0)}s"
            label = self.stage_label(task.fields["index"], task.description)
            return Text(f"{status} {label}", no_wrap=True, overflow="ellipsis")
        return self.progress.get_renderable()

    @property
    def remaining(self) -> str:
        count = self.files_left + self.pending_files
        return self.cfg.text("Files left: %d", "Осталось файлов: %d") % count if count else ""

    def stage_label(self, index: int, name: str) -> str:
        return f"[{index}/{self.stage_total}] {name}"

    def add_pending(self, count: int, stages: int) -> None:
        self.stage_total += stages
        self.pending_files += count
        active = self.active_stage
        if active is not None and stages and self.progress.disable:
            progress_log.info("%s", self.stage_label(*active))

    def begin_queue(self, total: int) -> None:
        self.stage_index = 0
        self.stage_total = total

    @contextmanager
    def stage(
        self, en: str, ru: str, *, succeeded: Optional[Callable[[], bool]] = None,
    ) -> Iterator[Dict[str, Callable[[float], None]]]:
        self.stage_index += 1
        if self.stage_index <= self.replay_through:
            yield {}
            return
        index, name = self.stage_index, self.cfg.text(en, ru)
        self.active_stage = (index, name)
        task = None
        callbacks = {}
        if self.progress.disable or not self.progress.live.is_started:
            progress_log.info("%s", self.stage_label(index, name))
        else:
            task = self.progress.add_task(name, total=None, index=index, display=self)

            def report(percent: float) -> None:
                if percent == 0:
                    self.progress.reset(task, total=100)
                else:
                    self.progress.update(task, total=100, completed=percent)

            callbacks["progress_callback"] = report

        started = time.monotonic()
        try:
            yield callbacks
            elapsed = time.monotonic() - started
        finally:
            self.active_stage = None
            if task is not None:
                self.progress.remove_task(task)
                self.progress.refresh()
        marker = ("  ✓", "green") if succeeded is None or succeeded() else ("  —", "yellow")
        console.print(Text.assemble(self.stage_label(index, name), f"  {format_duration(elapsed)}", marker))


class ConsoleNoiseFilter(logging.Filter):
    """Keep console output focused while preserving app progress messages."""

    NOISY_LOGGER_PREFIXES = (
        "whisperx",
        "pyannote",
        "torch",
        "torchaudio",
        "torchvision",
        "torchcodec",
        "lightning",
        "pytorch_lightning",
        "speechbrain",
        "transformers",
        "huggingface_hub",
        "faster_whisper",
        "ctranslate2",
        "numba",
        "matplotlib",
    )

    def __init__(self, quiet_console: bool, suppress_third_party: bool, suppress_warnings: bool) -> None:
        super().__init__()
        self.quiet_console = quiet_console
        self.suppress_third_party = suppress_third_party
        self.suppress_warnings = suppress_warnings

    def filter(self, record: logging.LogRecord) -> bool:
        if not self.quiet_console or record.levelno >= logging.ERROR or record.name == progress_log.name:
            return True
        if record.name == "py.warnings":
            return not self.suppress_warnings
        return not self.suppress_third_party and record.name.startswith(self.NOISY_LOGGER_PREFIXES)


class CompactConsoleFormatter(logging.Formatter):
    def formatException(self, exc_info) -> str:
        return ""


def apply_console_noise_controls(cfg: AppConfig) -> None:
    """Silence known third-party console noise before importing ML stacks."""
    if cfg.suppress_python_warnings:
        warnings.filterwarnings("ignore")
    logging.captureWarnings(True)

    if cfg.suppress_third_party_console_logs:
        for name in ConsoleNoiseFilter.NOISY_LOGGER_PREFIXES:
            logging.getLogger(name).setLevel(logging.ERROR)
        # PyTorch configures this child logger during optional pyannote imports.
        logging.getLogger("torch.utils.flop_counter").setLevel(logging.ERROR)


def apply_post_import_noise_controls(cfg: AppConfig) -> None:
    """Keep Torch Hub's direct status prints out of the compact console."""
    if not (cfg.quiet_console and cfg.suppress_third_party_console_logs):
        return

    try:
        import torch  # type: ignore

        hub_load = torch.hub.load
        if not getattr(hub_load, "_wisperx_luterforge_quiet", False):
            def quiet_hub_load(*args, **kwargs):
                kwargs.setdefault("verbose", False)
                return hub_load(*args, **kwargs)

            quiet_hub_load._wisperx_luterforge_quiet = True  # type: ignore[attr-defined]
            torch.hub.load = quiet_hub_load
    except Exception:
        pass


def setup_logging(log_file: Path, cfg: AppConfig) -> None:
    log_file.parent.mkdir(parents=True, exist_ok=True)

    root = logging.getLogger()
    root.setLevel(logging.INFO)
    root.handlers.clear()

    console_handler = RichHandler(
        console=console, rich_tracebacks=not cfg.quiet_console,
        show_level=not cfg.quiet_console, show_time=False, show_path=False,
    )
    console_handler.setLevel(logging.INFO)
    formatter = CompactConsoleFormatter if cfg.quiet_console else logging.Formatter
    console_handler.setFormatter(formatter("%(message)s"))
    console_handler.addFilter(ConsoleNoiseFilter(
        cfg.quiet_console, cfg.suppress_third_party_console_logs, cfg.suppress_python_warnings,
    ))

    file_handler = logging.FileHandler(log_file, encoding="utf-8")
    file_handler.setLevel(logging.INFO)
    file_handler.setFormatter(logging.Formatter(
        "%(asctime)s | %(levelname)s | %(name)s | %(message)s", "%Y-%m-%d %H:%M:%S",
    ))

    root.addHandler(console_handler)
    root.addHandler(file_handler)
    logging.captureWarnings(True)

    # WhisperX installs a stdout handler on its first lazy import if none exists.
    whisperx_logger = logging.getLogger("whisperx")
    whisperx_logger.handlers.clear()
    whisperx_logger.addHandler(logging.NullHandler())
    whisperx_logger.setLevel(logging.NOTSET)
    whisperx_logger.propagate = True


def show_log_location(cfg: AppConfig, log_file: Path) -> None:
    folder = log_file.parent.resolve()
    console.print(Text.assemble(
        cfg.text("Full log in ", "Полный журнал в папке "),
        (str(folder), f"link {folder.as_uri()}"),
        f" ({log_file.name})",
    ))


def report_failure(cfg: AppConfig, log_file: Path, message: str) -> None:
    failure = sys.exception()
    if failure is None:
        logging.error("%s", message)
    else:
        reason = str(failure).splitlines()
        summary = next((line.strip() for line in reason if line.strip()), type(failure).__name__)
        logging.exception("%s (%s)", message, summary[:240])
    show_log_location(cfg, log_file)


def report_startup_failure(cfg: AppConfig, core_dir: Path) -> None:
    message = cfg.text("Could not start WisperX LuterForge", "Не удалось запустить WisperX LuterForge")
    details = traceback.format_exc()
    log_file = core_dir / "wisperx_luterforge-startup.log"
    try:
        with log_file.open("a", encoding="utf-8") as log:
            log.write(details + "\n")
    except OSError:
        try:
            with NamedTemporaryFile(prefix="wisperx-startup-", suffix=".log", delete=False, mode="w", encoding="utf-8") as log:
                log.write(details)
                log_file = Path(log.name)
        except OSError:
            console.print(Text(message, style="red"))
            console.print(Text(details))
            console.print(cfg.text("Could not write a diagnostic log.", "Не удалось записать диагностический журнал."))
            return
    reason = details.strip().splitlines()[-1]
    console.print(Text(f"{message}: {reason}", style="red"))
    show_log_location(cfg, log_file)


def _tail_text(text: str, max_lines: int = 25) -> str:
    lines = [line.rstrip() for line in (text or "").splitlines() if line.strip()]
    if not lines:
        return ""
    return "\n".join(lines[-max_lines:])


def format_duration(seconds: float) -> str:
    seconds = max(0.0, float(seconds))
    if seconds < 60:
        return f"{seconds:.1f}s"
    minutes, rem = divmod(int(round(seconds)), 60)
    if minutes < 60:
        return f"{minutes}m {rem:02d}s"
    hours, minutes = divmod(minutes, 60)
    return f"{hours}h {minutes:02d}m {rem:02d}s"


def run_cmd(
    cmd: List[str], check: bool = True, *,
    duration: float = 0.0, progress_callback: Optional[Callable[[float], None]] = None,
) -> subprocess.CompletedProcess:
    try:
        if progress_callback is not None and duration > 0:
            return run_ffmpeg_with_progress(cmd, check, duration, progress_callback)
        return subprocess.run(
            cmd,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
            encoding="utf-8",
            errors="replace",
            check=check,
        )
    except subprocess.CalledProcessError as e:
        stderr_tail = _tail_text(e.stderr or "")
        stdout_tail = _tail_text(e.stdout or "")
        parts = [f"Command failed with exit code {e.returncode}: {' '.join(cmd)}"]
        if stderr_tail:
            parts.append(f"stderr:\n{stderr_tail}")
        if stdout_tail:
            parts.append(f"stdout:\n{stdout_tail}")
        raise RuntimeError("\n\n".join(parts)) from e


def run_ffmpeg_with_progress(
    cmd: List[str], check: bool, duration: float, report: Callable[[float], None],
) -> subprocess.CompletedProcess:
    cmd = [cmd[0], "-progress", "pipe:1", "-nostats", *cmd[1:]]
    with TemporaryFile() as errors, subprocess.Popen(
        cmd, stdout=subprocess.PIPE, stderr=errors, text=True, encoding="utf-8", errors="replace",
    ) as process:
        assert process.stdout is not None
        try:
            for line in process.stdout:
                key, _, value = line.strip().partition("=")
                if key == "out_time_us" and value.lstrip("-").isdigit():
                    elapsed = int(value) / 1_000_000
                    if elapsed > 0:
                        report(min(100.0, elapsed / duration * 100))
            exit_code = process.wait()
        except BaseException:
            process.kill()
            raise

        errors.seek(0)
        result = subprocess.CompletedProcess(cmd, exit_code, "", errors.read().decode("utf-8", errors="replace"))
        if check:
            result.check_returncode()
        if exit_code == 0:
            report(100.0)
        return result


def which_ffmpeg(core_dir: Path) -> Tuple[str, str]:
    local_ffmpeg = core_dir / "bin" / "ffmpeg.exe"
    local_ffprobe = core_dir / "bin" / "ffprobe.exe"
    if local_ffmpeg.exists() and local_ffprobe.exists():
        return str(local_ffmpeg), str(local_ffprobe)
    return "ffmpeg", "ffprobe"


def ensure_ffmpeg_works(ffmpeg: str, ffprobe: str) -> None:
    run_cmd([ffmpeg, "-version"], check=True)
    run_cmd([ffprobe, "-version"], check=True)


def ffprobe_json(ffprobe: str, media_path: Path) -> Dict[str, Any]:
    cp = run_cmd(
        [
            ffprobe,
            "-hide_banner",
            "-v",
            "error",
            "-print_format",
            "json",
            "-show_streams",
            "-show_format",
            str(media_path),
        ],
        check=True,
    )
    return json.loads(cp.stdout or "{}")


def has_subtitle_stream(info: Dict[str, Any]) -> bool:
    for s in info.get("streams", []) or []:
        if s.get("codec_type") == "subtitle":
            return True
    return False


def is_video_file(path: Path) -> bool:
    return path.suffix.lower() in VIDEO_EXT


def safe_stem(path: Path) -> str:
    stem = re.sub(r"[\\/:*?\"<>|]", "_", path.stem)
    return stem.strip() or "file"


def unique_out_dir(base_out: Path) -> Path:
    if not base_out.exists():
        return base_out
    i = 1
    while True:
        candidate = Path(f"{base_out} ({i})")
        if not candidate.exists():
            return candidate
        i += 1


def srt_time(seconds: float) -> str:
    seconds = max(0.0, float(seconds))
    ms = int(round(seconds * 1000.0))
    h = ms // 3_600_000
    ms -= h * 3_600_000
    m = ms // 60_000
    ms -= m * 60_000
    s = ms // 1000
    ms -= s * 1000
    return f"{h:02d}:{m:02d}:{s:02d},{ms:03d}"


def _segment_speaker_from_words(seg: Dict[str, Any]) -> Optional[str]:
    words = seg.get("words") or []
    if not isinstance(words, list) or not words:
        return None
    speakers = [w.get("speaker") for w in words if isinstance(w, dict) and w.get("speaker")]
    if not speakers:
        return None
    return Counter(speakers).most_common(1)[0][0]


def ensure_segment_speakers_from_words(segments: List[Dict[str, Any]]) -> int:
    filled = 0
    for seg in segments:
        if seg.get("speaker"):
            continue
        sp = _segment_speaker_from_words(seg)
        if sp:
            seg["speaker"] = sp
            filled += 1
    return filled


def summarize_speakers(segments: List[Dict[str, Any]]) -> Tuple[int, List[str]]:
    s = [seg.get("speaker") for seg in segments if seg.get("speaker")]
    uniq = sorted(set(s))
    return len(uniq), uniq


def count_word_speakers(segments: List[Dict[str, Any]]) -> Tuple[int, int]:
    total = 0
    assigned = 0
    for seg in segments or []:
        words = seg.get("words") or []
        if not isinstance(words, list):
            continue
        for w in words:
            if not isinstance(w, dict):
                continue
            if "start" in w and "end" in w:
                total += 1
            if w.get("speaker"):
                assigned += 1
    return assigned, total


def _collect_pyannote_intervals(diarize_obj) -> List[Tuple[float, float, str]]:
    intervals: List[Tuple[float, float, str]] = []
    if diarize_obj is None:
        return intervals
    try:
        it = diarize_obj.itertracks(yield_label=True)
    except Exception:
        return intervals
    try:
        for seg, _track, label in it:
            intervals.append((float(seg.start), float(seg.end), str(label)))
    except Exception:
        return intervals
    intervals.sort(key=lambda t: t[0])
    return intervals


def assign_segment_speakers_by_overlap(segments: List[Dict[str, Any]], diarize_obj) -> int:
    intervals = _collect_pyannote_intervals(diarize_obj)
    if not intervals or not segments:
        return 0

    updated = 0
    j = 0
    n_int = len(intervals)

    for seg in segments:
        if seg.get("speaker"):
            continue
        s0 = float(seg.get("start", 0.0))
        s1 = float(seg.get("end", 0.0))
        if s1 <= s0:
            continue

        while j < n_int and intervals[j][1] <= s0:
            j += 1

        k = j
        acc: Dict[str, float] = {}
        while k < n_int and intervals[k][0] < s1:
            a0, a1, lab = intervals[k]
            ov = max(0.0, min(s1, a1) - max(s0, a0))
            if ov > 0:
                acc[lab] = acc.get(lab, 0.0) + ov
            k += 1

        if acc:
            seg["speaker"] = max(acc.items(), key=lambda kv: kv[1])[0]
            updated += 1

    return updated


def write_srt(
    segments: List[Dict[str, Any]], out_path: Path, unknown_speaker: str, include_speakers: bool = True
) -> None:
    lines: List[str] = []
    idx = 1
    for seg in segments:
        text = (seg.get("text") or "").strip()
        if not text:
            continue
        start = float(seg.get("start", 0.0))
        end = float(seg.get("end", 0.0))
        speaker = (seg.get("speaker") or unknown_speaker) if include_speakers else ""
        caption = f"[{speaker}] {text}" if speaker else text
        lines.append(str(idx))
        lines.append(f"{srt_time(start)} --> {srt_time(end)}")
        lines.append(caption)
        lines.append("")
        idx += 1
    out_path.write_text("\n".join(lines), encoding="utf-8")


def write_txt(
    segments: List[Dict[str, Any]], out_path: Path, unknown_speaker: str, include_speakers: bool = True
) -> None:
    parts: List[str] = []
    for seg in segments:
        text = (seg.get("text") or "").strip()
        if not text:
            continue
        speaker = (seg.get("speaker") or unknown_speaker) if include_speakers else ""
        parts.append(f"{speaker}: {text}" if speaker else text)
    out_path.write_text("\n".join(parts) + "\n", encoding="utf-8")


def write_md(
    segments: List[Dict[str, Any]], out_path: Path, unknown_speaker: str, include_speakers: bool = True
) -> None:
    lines: List[str] = ["# Transcript", ""]
    for seg in segments:
        text = (seg.get("text") or "").strip()
        if not text:
            continue
        start = float(seg.get("start", 0.0))
        end = float(seg.get("end", 0.0))
        speaker = (seg.get("speaker") or unknown_speaker) if include_speakers else ""
        prefix = f"**{speaker}** " if speaker else ""
        lines.append(f"- {prefix}`{srt_time(start)}–{srt_time(end)}` {text}")
    lines.append("")
    out_path.write_text("\n".join(lines), encoding="utf-8")


def detect_asr_device(pref: str, compute_gpu: str, compute_cpu: str) -> Tuple[str, str]:
    """Choose device/compute_type for WhisperX ASR (faster-whisper / CTranslate2).

    Note: ASR runs via CTranslate2 and can use CUDA even if PyTorch CUDA is unusable for torch ops.
    """
    pref = (pref or "auto").strip().lower()
    compute_gpu = (compute_gpu or "float16").strip()
    compute_cpu = (compute_cpu or "int8").strip()

    def ct_cuda_available() -> bool:
        try:
            import ctranslate2  # type: ignore
            fn = getattr(ctranslate2, "get_cuda_device_count", None)
            if callable(fn):
                return fn() > 0
        except Exception:
            pass
        return False

    if pref in ("cuda", "gpu"):
        return ("cuda", compute_gpu) if ct_cuda_available() else ("cpu", compute_cpu)
    if pref == "cpu":
        return "cpu", compute_cpu

    # auto
    return ("cuda", compute_gpu) if ct_cuda_available() else ("cpu", compute_cpu)


def torch_cuda_usable() -> bool:
    """True only if PyTorch CUDA kernels are actually usable on this GPU with the installed torch wheel.

    NOTE: New GPUs (e.g. sm_120) require a torch build that includes that SM (or PTX). If your torch wheel
    only supports up to sm_90, many ops (conv1d, wav2vec2, pyannote) will crash with:
      "no kernel image is available for execution on the device"
    In that case we intentionally run align/diarization on CPU, while ASR can still use GPU (ctranslate2).
    """
    try:
        import torch  # type: ignore
        if not torch.cuda.is_available():
            return False

        # Hard guard: if GPU capability is newer than what this torch build supports, don't use CUDA for torch ops.
        try:
            cap = torch.cuda.get_device_capability(0)
            cap_num = cap[0] * 10 + cap[1]

            max_supported = None
            try:
                arch_list = torch.cuda.get_arch_list()
                sms = []
                for a in arch_list:
                    if isinstance(a, str) and a.startswith("sm_"):
                        try:
                            sms.append(int(a.replace("sm_", "")))
                        except Exception:
                            pass
                if sms:
                    max_supported = max(sms)
            except Exception:
                pass

            if max_supported is not None and cap_num > max_supported:
                import logging
                logging.warning(
                    "Torch CUDA build supports up to sm_%d, but GPU is sm_%d -> using CPU for align/diarization.",
                    max_supported, cap_num
                )
                return False

            if max_supported is None and cap_num > 90:
                import logging
                logging.warning(
                    "GPU is sm_%d (very new). Torch wheel may not support it -> using CPU for align/diarization.",
                    cap_num
                )
                return False
        except Exception:
            pass

        try:
            x = torch.randn((4,), device="cuda")
            _ = (x + 1).sum().item()
            return True
        except Exception as e:
            import logging
            logging.warning(
                "Torch reports CUDA available, but it is not usable for torch ops (%s). Using CPU for align/diarization.",
                e
            )
            return False
    except Exception:
        return False


def apply_torch_safe_load_workarounds() -> List[Any]:
    """Allowlist globals for torch.load(weights_only=True) used by pyannote checkpoints."""
    safe: List[Any] = []
    try:
        import torch  # type: ignore
        if not (hasattr(torch, "serialization") and hasattr(torch.serialization, "add_safe_globals")):
            return safe

        # This is the exact class mentioned in your error:
        try:
            safe.append(torch.torch_version.TorchVersion)  # type: ignore[attr-defined]
        except Exception:
            try:
                from torch.torch_version import TorchVersion  # type: ignore
                safe.append(TorchVersion)
            except Exception:
                pass

        try:
            from omegaconf import DictConfig, ListConfig  # type: ignore
            safe.extend([ListConfig, DictConfig])
        except Exception:
            pass

        try:
            from argparse import Namespace
            safe.append(Namespace)
        except Exception:
            pass

        try:
            from pathlib import PosixPath, WindowsPath
            safe.extend([PosixPath, WindowsPath])
        except Exception:
            pass

        if safe:
            torch.serialization.add_safe_globals(safe)
    except Exception:
        pass
    return safe


def _with_weights_only_false_for_init(fn, *args, **kwargs):
    """Run fn() with temporary torch.load patch forcing weights_only=False when not explicitly set."""
    try:
        import torch  # type: ignore
    except Exception:
        return fn(*args, **kwargs)

    orig_load = torch.load

    def patched_load(*a, **k):
        if "weights_only" not in k:
            k["weights_only"] = False
        return orig_load(*a, **k)

    torch.load = patched_load  # type: ignore[assignment]
    try:
        return fn(*args, **kwargs)
    finally:
        torch.load = orig_load  # type: ignore[assignment]


def resolve_diarization_pipeline():
    """WhisperX changed where DiarizationPipeline lives across versions."""
    try:
        from whisperx.diarize import DiarizationPipeline  # type: ignore
        return DiarizationPipeline
    except Exception:
        pass
    try:
        from whisperx.diarization import DiarizationPipeline  # type: ignore
        return DiarizationPipeline
    except Exception:
        pass
    try:
        import whisperx  # type: ignore
        if hasattr(whisperx, "DiarizationPipeline"):
            return whisperx.DiarizationPipeline
    except Exception:
        pass
    return None


class WisperXLuterForgeSession:
    def __init__(self, cfg: AppConfig, asr_device: str, torch_device: str, compute_type: str):
        self.cfg = cfg
        self.asr_device = asr_device
        self.torch_device = torch_device
        self.compute_type = compute_type
        self.display: Optional[StageDisplay] = None

        self._model = None
        self._align_model = None
        self._align_metadata = None
        self._align_lang: Optional[str] = None
        self._diarize = None
        self._diarize_ready = False

    def stage(self, en: str, ru: str, *, succeeded=None):
        if self.display is None:
            return nullcontext({})
        return self.display.stage(en, ru, succeeded=succeeded)

    def load_models(self, *, show_stage: bool = True) -> None:
        import whisperx  # type: ignore

        bs = self.cfg.batch_size_gpu if self.asr_device == "cuda" else self.cfg.batch_size_cpu
        logging.info(
            self.cfg.text(
                "[Init] Loading WhisperX model=%s | asr_device=%s | compute_type=%s | batch_size=%d | vad=%s",
                "[Инициализация] Модель WhisperX=%s | устройство=%s | тип вычислений=%s | размер пакета=%d | VAD=%s",
            ),
            self.cfg.model, self.asr_device, self.compute_type, bs, self.cfg.vad_method,
        )

        stage = self.stage("Load speech model", "Загрузка модели распознавания") if show_stage else nullcontext()
        with stage:
            self._model = whisperx.load_model(
                self.cfg.model,
                device=self.asr_device,
                compute_type=self.compute_type,
                language=(self.cfg.language or None),
                vad_method=self.cfg.vad_method,
            )

        self._diarize_ready = False

    def force_cpu_fallback(self) -> None:
        """Switch session to CPU and reload models once runtime CUDA errors are detected."""
        if self.asr_device == "cpu" and self.torch_device == "cpu":
            return

        logging.warning(self.cfg.text("Switching WhisperX session to CPU fallback mode.", "Переключение WhisperX на CPU."))
        self.asr_device = "cpu"
        self.torch_device = "cpu"
        self.compute_type = self.cfg.asr_compute_type_cpu

        self._model = None
        self._align_model = None
        self._align_metadata = None
        self._align_lang = None
        self._diarize = None
        self._diarize_ready = False
        self.load_models(show_stage=False)

    def _ensure_align(self, lang: str) -> None:
        import whisperx  # type: ignore
        if self._align_model is not None and self._align_lang == lang:
            return
        logging.info(self.cfg.text(
            "Loading align model for language=%s (device=%s)",
            "Загрузка модели выравнивания для языка %s (устройство=%s)",
        ), lang, self.torch_device)
        align_model, metadata = whisperx.load_align_model(lang, device=self.torch_device)
        self._align_model = align_model
        self._align_metadata = metadata
        self._align_lang = lang

    def _ensure_diarization(self) -> None:
        if self._diarize_ready:
            return

        if not self.cfg.diarization:
            logging.info(self.cfg.text("Diarization: OFF (config)", "Разделение по спикерам выключено в настройках"))
            self._diarize_ready = True
            return

        token = (self.cfg.hf_token or os.environ.get("HF_TOKEN") or "").strip()
        if not token:
            logging.warning(self.cfg.text(
                "Diarization requested but HF token not found. Proceeding WITHOUT diarization.",
                "Токен HF отсутствует. Обработка продолжится без разделения по спикерам.",
            ))
            self.cfg.diarization = False
            self._diarize_ready = True
            return

        try:
            DiarizationPipeline = resolve_diarization_pipeline()
            if DiarizationPipeline is None:
                raise AttributeError("DiarizationPipeline not found in this whisperx install")

            logging.info(self.cfg.text(
                "Initializing diarization pipeline (device=%s)",
                "Инициализация разделения по спикерам (устройство=%s)",
            ), self.torch_device)
            logging.info(self.cfg.text("Diarization auth: HF token detected", "Для разделения по спикерам найден токен HF"))

            safe = apply_torch_safe_load_workarounds()

            def _init():
                # WhisperX changed DiarizationPipeline auth kwarg across versions:
                # older releases: use_auth_token=...
                # newer releases: token=...
                try:
                    sig = inspect.signature(DiarizationPipeline.__init__)
                    params = set(sig.parameters.keys())
                except Exception:
                    params = set()

                kwargs = {"device": self.torch_device}

                if "token" in params:
                    kwargs["token"] = token
                elif "use_auth_token" in params:
                    kwargs["use_auth_token"] = token
                else:
                    # Fallback preference for newer WhisperX builds.
                    kwargs["token"] = token

                return DiarizationPipeline(**kwargs)

            # 1) Best effort: safe_globals context
            try:
                import torch  # type: ignore
                if safe and hasattr(torch, "serialization") and hasattr(torch.serialization, "safe_globals"):
                    with torch.serialization.safe_globals(safe):
                        self._diarize = _init()
                else:
                    self._diarize = _init()
            except Exception as e1:
                msg = str(e1)
                # 2) Hard fallback: force weights_only=False for this init
                if ("Weights only load failed" in msg) or ("Unsupported global" in msg):
                    logging.warning("PyTorch weights_only blocked pyannote checkpoint. Retrying with weights_only=False (trusted HF model).")
                    self._diarize = _with_weights_only_false_for_init(_init)
                else:
                    raise

        except Exception as e:
            logging.warning(self.cfg.text(
                "Diarization unavailable (%s). Proceeding WITHOUT diarization.",
                "Разделение по спикерам недоступно (%s). Обработка продолжится без него.",
            ), e)
            logging.warning("Tip: this is often caused by WhisperX/pyannote API drift (token vs use_auth_token), missing HF access, or gated-model access not yet accepted.")
            self.cfg.diarization = False
            self._diarize = None
        finally:
            self._diarize_ready = True

    def _run_diarization(self, audio, *, min_speakers: int = 0, max_speakers: int = 0, progress_callback=None):
        if self._diarize is None:
            return None
        kwargs = {}
        if min_speakers > 0:
            kwargs["min_speakers"] = int(min_speakers)
        if max_speakers > 0:
            kwargs["max_speakers"] = int(max_speakers)
        if progress_callback is not None:
            kwargs["progress_callback"] = progress_callback
        return self._diarize(audio, **kwargs)

    def _detect_language(self, audio) -> Optional[str]:
        configured = (self.cfg.language or "").strip().lower()
        if configured:
            logging.info(self.cfg.text(
                "[Language] Using configured language=%s",
                "[Язык] Используется язык из настроек: %s",
            ), configured)
            return configured

        detector = getattr(getattr(self._model, "model", None), "detect_language", None)
        if not callable(detector):
            logging.warning(self.cfg.text(
                "[Language] Robust language detector unavailable; falling back to WhisperX default detection.",
                "[Язык] Расширенное определение недоступно. Используется метод WhisperX по умолчанию.",
            ))
            return None

        segments = max(1, int(self.cfg.language_detection_vad_segments or 1))
        threshold = float(self.cfg.language_detection_threshold or 1.1)
        try:
            lang, prob, all_probs = detector(
                audio=audio,
                vad_filter=True,
                language_detection_segments=segments,
                language_detection_threshold=threshold,
            )
        except Exception as e:
            logging.warning(self.cfg.text(
                "[Language] Robust language detection failed (%s); falling back to WhisperX default detection.",
                "[Язык] Ошибка расширенного определения (%s). Используется метод WhisperX по умолчанию.",
            ), e)
            return None

        top = ", ".join(f"{code}:{score:.3f}" for code, score in (all_probs or [])[:5])
        logging.info(
            self.cfg.text(
                "[Language] Auto-detected language=%s (%.3f) using VAD over up to %d speech segment(s)%s",
                "[Язык] Определён язык %s (%.3f) по максимум %d речевым сегментам VAD%s",
            ),
            lang,
            float(prob),
            segments,
            f" | top={top}" if top else "",
        )
        return str(lang)

    def transcribe(
        self, wav_path: Path, *, align: bool = True, planned_diarization: Optional[bool] = None,
    ) -> Dict[str, Any]:
        import whisperx  # type: ignore
        if self._model is None:
            raise RuntimeError("WhisperX model not loaded")

        bs = self.cfg.batch_size_gpu if self.asr_device == "cuda" else self.cfg.batch_size_cpu

        with self.stage("Recognize speech", "Распознавание речи") as report:
            t_audio = time.time()
            audio = whisperx.load_audio(str(wav_path))
            audio_dur = float(len(audio)) / 16000.0 if hasattr(audio, "__len__") else 0.0
            logging.info(self.cfg.text(
                "[ASR] Audio loaded in %s | duration=%.1fs",
                "[Распознавание] Аудио загружено за %s | длительность=%.1f с",
            ), format_duration(time.time() - t_audio), audio_dur)

            language = self._detect_language(audio)

            t_asr = time.time()
            result = self._model.transcribe(audio, batch_size=bs, language=language, **report)
            logging.info(
                self.cfg.text(
                    "[ASR] Transcribed in %s | detected_language=%s | segments=%d",
                    "[Распознавание] Завершено за %s | язык=%s | сегментов=%d",
                ),
                format_duration(time.time() - t_asr),
                result.get("language") or self.cfg.language or "unknown",
                len(result.get("segments", []) or []),
            )

        lang = (self.cfg.language or result.get("language") or "en")

        if not align and not self.cfg.diarization:
            return result

        with self.stage("Align timestamps", "Уточнение таймкодов") as report:
            t_align_load = time.time()
            self._ensure_align(lang)
            logging.info(self.cfg.text(
                "[Align] Model ready in %s | language=%s | device=%s",
                "[Таймкоды] Модель готова за %s | язык=%s | устройство=%s",
            ), format_duration(time.time() - t_align_load), lang, self.torch_device)

            t_align = time.time()
            aligned = whisperx.align(
                result["segments"],
                self._align_model,
                self._align_metadata,
                audio,
                self.torch_device,
                return_char_alignments=False,
                **report,
            )
            logging.info(self.cfg.text("[Align] Done in %s", "[Таймкоды] Готово за %s"), format_duration(time.time() - t_align))

        diarization_requested = self.cfg.diarization if planned_diarization is None else planned_diarization
        used_diar = False

        if diarization_requested:
            with self.stage(
                "Identify speakers", "Разделение по спикерам", succeeded=lambda: used_diar,
            ) as report:
                t_diar_init = time.time()
                self._ensure_diarization()
                logging.info(self.cfg.text(
                    "[Diarization] Pipeline check completed in %s",
                    "[Спикеры] Проверка завершена за %s",
                ), format_duration(time.time() - t_diar_init))
                if self.cfg.diarization and self._diarize is not None:
                    logging.info(self.cfg.text("[Diarization] Running speaker assignment", "[Спикеры] Определение спикеров"))
                    diar_obj = self._run_diarization(
                        audio,
                        min_speakers=self.cfg.diarization_min_speakers,
                        max_speakers=self.cfg.diarization_max_speakers,
                        **report,
                    )
                    if diar_obj is not None:
                        aligned = whisperx.assign_word_speakers(diar_obj, aligned)
                        used_diar = True

                        segs_now = aligned.get("segments", []) or []
                        assigned_w, total_w = count_word_speakers(segs_now)
                        if total_w == 0 or assigned_w == 0:
                            upd = assign_segment_speakers_by_overlap(segs_now, diar_obj)
                            if upd:
                                logging.info(self.cfg.text(
                                    "Assigned speaker for %d segments by overlap fallback",
                                    "По пересечению интервалов спикеры назначены для %d сегментов",
                                ), upd)
                        aligned["segments"] = segs_now

                    # Auto retry if collapsed to 0/1 speaker on long audio
                    if used_diar and self.cfg.diarization_min_speakers == 0 and self.cfg.diarization_max_speakers == 0 and self.cfg.diarization_auto_fallback:
                        segs_tmp = aligned.get("segments", []) or []
                        ensure_segment_speakers_from_words(segs_tmp)
                        n_tmp, _ = summarize_speakers(segs_tmp)

                        if audio_dur >= float(self.cfg.diarization_auto_fallback_min_duration_sec) and n_tmp <= 1:
                            mn = int(self.cfg.diarization_auto_fallback_min_speakers)
                            mx = int(self.cfg.diarization_auto_fallback_max_speakers)
                            logging.info("Auto diarization returned %d speaker(s) on %.1fs audio -> retry diarization with min=%d max=%d", n_tmp, audio_dur, mn, mx)

                            if report:
                                report["progress_callback"](0)
                            diar_obj2 = self._run_diarization(audio, min_speakers=mn, max_speakers=mx, **report)
                            if diar_obj2 is not None:
                                aligned = whisperx.assign_word_speakers(diar_obj2, aligned)

                                segs_now2 = aligned.get("segments", []) or []
                                assigned_w2, total_w2 = count_word_speakers(segs_now2)
                                if total_w2 == 0 or assigned_w2 == 0:
                                    upd2 = assign_segment_speakers_by_overlap(segs_now2, diar_obj2)
                                    if upd2:
                                        logging.info(self.cfg.text(
                                            "Assigned speaker for %d segments by overlap fallback (retry)",
                                            "Повторное определение по пересечению интервалов для %d сегментов",
                                        ), upd2)
                                aligned["segments"] = segs_now2
            if not used_diar:
                progress_log.warning(self.cfg.text("Speaker identification unavailable", "Разделение по спикерам недоступно"))

        segments = aligned.get("segments", []) or []
        filled = ensure_segment_speakers_from_words(segments)
        n, uniq = summarize_speakers(segments)

        if used_diar:
            a, t = count_word_speakers(segments)
            logging.info(self.cfg.text("Word speakers assigned: %d/%d words", "Спикеры назначены для %d/%d слов"), a, t)
            if filled:
                logging.info(self.cfg.text(
                    "Filled speaker for %d segments based on word-level diarization",
                    "По меткам слов спикеры назначены для %d сегментов",
                ), filled)
            logging.info(self.cfg.text(
                "Speakers found in segments: %d%s",
                "Спикеров найдено в сегментах: %d%s",
            ), n, f" -> {', '.join(uniq[:10])}" if n else "")
        else:
            logging.info(self.cfg.text(
                "Speakers found in segments: 0 (diarization not used)",
                "Спикеров найдено в сегментах: 0 (разделение не запускалось)",
            ))

        aligned["segments"] = segments
        aligned["language"] = lang
        aligned["diarization_used"] = used_diar
        return aligned


def is_cuda_runtime_error(exc: Exception) -> bool:
    msg = str(exc).lower()
    markers = (
        "cublas",
        "cudnn",
        "cudart",
        "cuda",
        "no kernel image is available",
        "could not be loaded",
        "failed to load",
    )
    return any(m in msg for m in markers)


def extract_wav(
    ffmpeg: str, input_path: Path, wav_out: Path, *,
    duration: float = 0.0, progress_callback: Optional[Callable[[float], None]] = None,
) -> None:
    cmd = [
        ffmpeg, "-hide_banner", "-y",
        "-i", str(input_path),
        "-vn",
        "-ac", "1",
        "-ar", "16000",
        "-c:a", "pcm_s16le",
        str(wav_out),
    ]
    run_cmd(cmd, duration=duration, progress_callback=progress_callback)


def ffmpeg_has_encoder(ffmpeg: str, encoder_name: str) -> bool:
    try:
        cp = run_cmd([ffmpeg, "-hide_banner", "-encoders"], check=True)
        return encoder_name in (cp.stdout or "")
    except Exception:
        return False


def embed_soft_subtitles(
    ffmpeg: str, video_in: Path, srt_path: Path, video_out: Path, *,
    duration: float = 0.0, progress_callback: Optional[Callable[[float], None]] = None,
) -> None:
    ext = video_out.suffix.lower()
    if ext in {".mp4", ".m4v", ".mov"}:
        cmd = [
            ffmpeg, "-hide_banner", "-y",
            "-i", str(video_in),
            "-i", str(srt_path),
            "-map", "0", "-map", "1:0",
            "-c:v", "copy",
            "-c:a", "copy",
            "-c:s", "mov_text",
            str(video_out),
        ]
    else:
        cmd = [
            ffmpeg, "-hide_banner", "-y",
            "-i", str(video_in),
            "-i", str(srt_path),
            "-map", "0", "-map", "1:0",
            "-c:v", "copy",
            "-c:a", "copy",
            "-c:s", "srt",
            str(video_out),
        ]
    run_cmd(cmd, duration=duration, progress_callback=progress_callback)


def _escape_ffmpeg_filter_value(value: str) -> str:
    escaped: List[str] = []
    for ch in value:
        if ch in "\\':,[];":
            escaped.append("\\" + ch)
        else:
            escaped.append(ch)
    return "".join(escaped)


def _quote_ffmpeg_filter_value(value: str) -> str:
    return f"'{_escape_ffmpeg_filter_value(value)}'"


def _path_for_ffmpeg_filter(p: Path) -> str:
    return str(p).replace("\\", "/")


def _escape_sub_filter_path(p: Path) -> str:
    return _escape_ffmpeg_filter_value(_path_for_ffmpeg_filter(p))


def _burn_filter_chain(srt_path: Path, cfg: AppConfig) -> str:
    filters: List[str] = []
    max_height = max(0, int(cfg.video_max_height or 0))
    if max_height:
        filters.append(f"scale=-2:'min({max_height},ih)':flags=lanczos")
    filters.append(f"subtitles=filename={_quote_ffmpeg_filter_value(_path_for_ffmpeg_filter(srt_path))}")
    return ",".join(filters)


def _audio_encode_args(cfg: AppConfig) -> List[str]:
    bitrate = (cfg.audio_bitrate or "128k").strip()
    return ["-c:a", "aac", "-b:a", bitrate]


def compress_audio_output(
    ffmpeg: str, audio_in: Path, audio_out: Path, cfg: AppConfig, *,
    duration: float = 0.0, progress_callback: Optional[Callable[[float], None]] = None,
) -> None:
    cmd = [
        ffmpeg, "-hide_banner", "-y",
        "-i", str(audio_in),
        "-vn",
        *_audio_encode_args(cfg),
        "-movflags", "+faststart",
        str(audio_out),
    ]
    run_cmd(cmd, duration=duration, progress_callback=progress_callback)


def burn_in_subtitles(
    ffmpeg: str, video_in: Path, srt_path: Path, video_out: Path, cfg: AppConfig, *,
    duration: float = 0.0, progress_callback: Optional[Callable[[float], None]] = None,
) -> None:
    nvenc_available = ffmpeg_has_encoder(ffmpeg, "h264_nvenc") if cfg.prefer_nvenc_for_burnin else False
    use_nvenc = cfg.prefer_nvenc_for_burnin and nvenc_available
    vf = _burn_filter_chain(srt_path, cfg)

    if use_nvenc:
        logging.info("[Embed] Encoder: h264_nvenc (GPU) | preset=p5 | cq=%d", int(cfg.video_nvenc_cq))
        cmd = [
            ffmpeg, "-hide_banner", "-y",
            "-i", str(video_in),
            "-vf", vf,
            "-c:v", "h264_nvenc",
            "-preset", "p5",
            "-cq", str(int(cfg.video_nvenc_cq)),
            "-b:v", "0",
            *_audio_encode_args(cfg),
            "-movflags", "+faststart",
            str(video_out),
        ]
    else:
        if cfg.prefer_nvenc_for_burnin and not nvenc_available:
            logging.warning("[Embed] h264_nvenc is unavailable; falling back to libx264 on CPU")
        logging.info(
            "[Embed] Encoder: libx264 (CPU) | preset=%s | crf=%d",
            (cfg.video_x264_preset or "slow").strip(),
            int(cfg.video_x264_crf),
        )
        cmd = [
            ffmpeg, "-hide_banner", "-y",
            "-i", str(video_in),
            "-vf", vf,
            "-c:v", "libx264",
            "-crf", str(int(cfg.video_x264_crf)),
            "-preset", (cfg.video_x264_preset or "slow").strip(),
            *_audio_encode_args(cfg),
            "-movflags", "+faststart",
            str(video_out),
        ]
    run_cmd(cmd, duration=duration, progress_callback=progress_callback)


def iter_media_files(paths: List[Path]) -> List[Path]:
    found: List[Path] = []

    def add_file(p: Path) -> None:
        if p.suffix.lower() in AUDIO_EXT or p.suffix.lower() in VIDEO_EXT:
            found.append(p)

    for p in paths:
        if not p.exists():
            continue
        if p.is_file():
            add_file(p)
        else:
            for f in p.rglob("*"):
                if f.is_file():
                    add_file(f)

    found.sort(key=lambda x: x.as_posix().lower())
    return found


def move_processed_source(media_path: Path, out_dir: Path) -> None:
    target = out_dir / media_path.name
    if target.exists():
        target = out_dir / f"{media_path.stem}_{int(time.time())}{media_path.suffix}"
    try:
        media_path.replace(target)
    except Exception:
        import shutil
        shutil.move(str(media_path), str(target))


@dataclass(frozen=True)
class MediaPlan:
    path: Path
    output: Path
    skip: bool
    video: bool = False
    duration: float = 0.0
    diarization: bool = False
    save: bool = False
    compress: bool = False
    embed: bool = False

    @property
    def stage_count(self) -> int:
        # The CLI always prepares audio, recognizes speech and aligns timestamps.
        return 0 if self.skip else 3 + sum(map(bool, (self.diarization, self.save, self.compress, self.embed)))


def output_is_complete(output: Path) -> bool:
    return any((output / name).exists() for name in (".wisperx_luterforge.complete", "subtitles.srt", "transcript.txt", "transcript.md"))


def plan_media(path: Path, output_root: Path, cfg: AppConfig, ffprobe: str) -> MediaPlan:
    output = output_root / safe_stem(path)
    if cfg.skip_existing and output_is_complete(output):
        return MediaPlan(path, output, skip=True)

    video = is_video_file(path)
    embed = video and cfg.embed_mode != "off"
    duration = 0.0
    if video:
        try:
            info = ffprobe_json(ffprobe, path)
            if embed and cfg.skip_videos_with_subtitles and has_subtitle_stream(info):
                logging.info(cfg.text(
                    "The video already has subtitles: %s",
                    "Видео уже содержит субтитры: %s",
                ), path.name)
                embed = False
            duration = float(info.get("format", {}).get("duration", 0))
        except (OSError, RuntimeError, ValueError, TypeError) as error:
            logging.warning(cfg.text(
                "Could not read media metadata (%s). Continuing processing.",
                "Не удалось прочитать параметры медиа (%s). Обработка продолжится.",
            ), error)
    return MediaPlan(
        path, output, skip=False, video=video, duration=duration, diarization=cfg.diarization,
        save=cfg.write_srt or cfg.write_txt or cfg.write_md or embed,
        compress=cfg.compress_media_output and path.suffix.lower() in AUDIO_EXT,
        embed=embed,
    )


def process_single_media(
    plan: MediaPlan,
    *,
    cfg: AppConfig,
    session: WisperXLuterForgeSession,
    ffmpeg: str,
    ffprobe: str,
    move_source_to_output: bool,
) -> Optional[Path]:
    media_path = plan.path
    logging.info("\n=== %s ===", media_path)

    if plan.skip or (cfg.skip_existing and output_is_complete(plan.output)):
        logging.info(cfg.text("Skip existing: %s", "Пропуск готового результата: %s"), plan.output)
        if move_source_to_output:
            move_processed_source(media_path, plan.output)
        progress_log.info(cfg.text("Skipped: output already exists", "Пропущен: результат уже есть"))
        return plan.output

    out_dir = unique_out_dir(plan.output)
    out_dir.mkdir(parents=True, exist_ok=True)
    completion_marker = out_dir / ".wisperx_luterforge.complete"
    duration = plan.duration

    with TemporaryDirectory(prefix="wisperxluterforge_") as td:
        wav_path = Path(td) / "audio.wav"

        with session.stage("Prepare audio", "Подготовка аудио") as report:
            if not plan.video and report:
                try:
                    info = ffprobe_json(ffprobe, media_path)
                    duration = float(info.get("format", {}).get("duration", 0))
                except (OSError, RuntimeError, ValueError, TypeError) as error:
                    logging.warning("Could not read audio duration for %s: %s", media_path.name, error)
            t_extract = time.time()
            extract_wav(ffmpeg, media_path, wav_path, duration=duration, **report)
            logging.info(cfg.text("[Extract] WAV prepared in %s", "[Извлечение] WAV готов за %s"), format_duration(time.time() - t_extract))

        t_pipeline = time.time()
        transcription_start = session.display.stage_index if session.display is not None else 0
        try:
            aligned = session.transcribe(wav_path, planned_diarization=plan.diarization)
        except Exception as e:
            if session.asr_device == "cuda" and is_cuda_runtime_error(e):
                logging.warning(cfg.text("[ASR] CUDA runtime error detected: %s", "[Распознавание] Ошибка CUDA: %s"), e)
                progress_log.warning(cfg.text(
                    "Retrying on CPU after a CUDA error", "Повторная обработка на CPU после ошибки CUDA",
                ))
                session.force_cpu_fallback()
                display = session.display
                if display is not None:
                    display.replay_through = display.stage_index - 1
                    display.stage_index = transcription_start
                try:
                    aligned = session.transcribe(wav_path, planned_diarization=plan.diarization)
                finally:
                    if display is not None:
                        display.replay_through = 0
            else:
                raise
        segments = aligned.get("segments", []) or []
        logging.info(cfg.text(
            "[Pipeline] ASR+align+diarization finished in %s | segments=%d",
            "[Распознавание, таймкоды и спикеры] Готово за %s | сегментов=%d",
        ), format_duration(time.time() - t_pipeline), len(segments))
        if plan.save:
            with session.stage("Save transcripts", "Сохранение расшифровки"):
                t_write = time.time()
                include_speakers = bool(cfg.diarization)
                if cfg.write_srt or plan.embed:
                    write_srt(
                        segments,
                        out_dir / "subtitles.srt",
                        cfg.speaker_unknown_label,
                        include_speakers=include_speakers,
                    )
                if cfg.write_txt:
                    write_txt(
                        segments,
                        out_dir / "transcript.txt",
                        cfg.speaker_unknown_label,
                        include_speakers=include_speakers,
                    )
                if cfg.write_md:
                    write_md(
                        segments,
                        out_dir / "transcript.md",
                        cfg.speaker_unknown_label,
                        include_speakers=include_speakers,
                    )
                logging.info(cfg.text(
                    "[Write] Output files written in %s",
                    "[Запись] Файлы сохранены за %s",
                ), format_duration(time.time() - t_write))

        if plan.compress:
            with session.stage("Compress audio", "Сжатие аудио") as report:
                t_audio = time.time()
                compressed_audio = out_dir / f"{media_path.stem}.compressed.m4a"
                compress_audio_output(ffmpeg, media_path, compressed_audio, cfg, duration=duration, **report)
                logging.info(cfg.text(
                    "[Compress] Audio compressed in %s",
                    "[Сжатие] Аудио сжато за %s",
                ), format_duration(time.time() - t_audio))

        if plan.embed:
            srt = out_dir / "subtitles.srt"
            if srt.exists():
                with session.stage("Add video subtitles", "Добавление субтитров к видео") as report:
                    t_embed = time.time()
                    if cfg.embed_mode == "soft":
                        out_video = out_dir / f"{media_path.stem}.subbed{media_path.suffix}"
                        try:
                            embed_soft_subtitles(ffmpeg, media_path, srt, out_video, duration=duration, **report)
                        except Exception as e:
                            logging.warning(cfg.text(
                                "[Embed] Soft embed failed (%s). Fallback to MKV.",
                                "[Субтитры] Не удалось добавить дорожку (%s). Повторная попытка в MKV.",
                            ), e)
                            if report:
                                report["progress_callback"](0)
                            out_video = out_dir / f"{media_path.stem}.subbed.mkv"
                            embed_soft_subtitles(ffmpeg, media_path, srt, out_video, duration=duration, **report)
                    elif cfg.embed_mode == "burn":
                        out_video = out_dir / f"{media_path.stem}.burned.compressed.mp4"
                        burn_in_subtitles(ffmpeg, media_path, srt, out_video, cfg, duration=duration, **report)
                    logging.info(cfg.text(
                        "[Embed] Video subtitle step finished in %s",
                        "[Субтитры] Готово за %s",
                    ), format_duration(time.time() - t_embed))

        if plan.embed and not cfg.write_srt:
            (out_dir / "subtitles.srt").unlink(missing_ok=True)

    if move_source_to_output:
        move_processed_source(media_path, out_dir)

    completion_marker.write_text("ok\n", encoding="ascii")

    logging.info(cfg.text("[Done] %s", "[Готово] %s"), out_dir)
    return out_dir


class UsageError(ValueError):
    pass


class ConsoleArgumentParser(argparse.ArgumentParser):
    def error(self, message: str) -> None:
        self.print_usage()
        raise UsageError(message)


def parse_args(cfg: AppConfig) -> argparse.Namespace:
    ui = cfg.text
    ap = ConsoleArgumentParser(
        description=ui(
            "WisperX LuterForge: batch transcribe audio/video with optional diarization + subtitles embedding",
            "WisperX LuterForge: распознавание речи из аудио и видео, разделение по спикерам и добавление субтитров",
        ),
        formatter_class=argparse.ArgumentDefaultsHelpFormatter,
        add_help=False,
    )
    ap.add_argument("-h", "--help", action="help", help=ui("Show help and exit", "Показать справку и выйти"))
    ap.add_argument("paths", nargs="*", help=ui(
        "Files/folders. If empty, use ./Input",
        "Файлы или папки. По умолчанию используется ./Input",
    ))
    ap.add_argument("--verbose", action="store_true", help=ui(
        "Show detailed diagnostics in the console",
        "Показать подробную диагностику",
    ))

    ap.add_argument("--model", default=None, help=ui(
        "WhisperX model name (e.g. medium, large-v2, large-v3)",
        "Модель WhisperX (например, medium, large-v2, large-v3)",
    ))
    ap.add_argument("--language", default=None, help=ui(
        "Language code (e.g. en, ru). Empty => auto",
        "Язык распознавания (например, en, ru). Пустое значение включает автоопределение",
    ))
    ap.add_argument("--vad", choices=["silero", "pyannote"], default=None, help=ui(
        "VAD backend (default from config)",
        "Детектор речи VAD (по умолчанию из конфигурации)",
    ))

    ap.add_argument("--diarization", choices=["on", "off"], default=None, help=ui(
        "Enable/disable diarization",
        "Включить или выключить разделение по спикерам",
    ))
    ap.add_argument("--hf-token", default=None, help=ui(
        "HuggingFace token (or set env HF_TOKEN)",
        "Токен Hugging Face (или переменная HF_TOKEN)",
    ))
    ap.add_argument("--min-speakers", type=int, default=None, help=ui(
        "Hint diarization: minimum speakers (0=auto)",
        "Минимум спикеров (0 — автоматически)",
    ))
    ap.add_argument("--max-speakers", type=int, default=None, help=ui(
        "Hint diarization: maximum speakers (0=auto)",
        "Максимум спикеров (0 — автоматически)",
    ))
    ap.add_argument("--no-auto-fallback", action="store_true", help=ui(
        "Disable auto fallback when auto speaker count returns 0/1",
        "Отключить повторную попытку, если найдено меньше двух спикеров",
    ))

    ap.add_argument("--embed", choices=["off", "soft", "burn"], default=None, help=ui(
        "Embed subtitles into video",
        "Добавить субтитры к видео",
    ))

    ap.add_argument("--no-skip-existing", action="store_true", help=ui(
        "Do not skip already processed outputs",
        "Обрабатывать файлы повторно",
    ))
    ap.add_argument("--no-skip-subs", action="store_true", help=ui(
        "Do not skip videos with existing subtitle streams",
        "Добавлять субтитры к видео, где уже есть субтитры",
    ))
    ap.add_argument("--output", default=None, help=ui(
        "Output directory (default from config)",
        "Папка результатов (по умолчанию из конфигурации)",
    ))
    ap.add_argument("--listener", action="store_true", help=ui(
        "Run 24/7 listener mode for files in listener folder",
        "Запустить постоянное наблюдение за папкой",
    ))
    ap.add_argument("--listener-dir", default=None, help=ui(
        "Listener folder path (default from config)",
        "Папка для наблюдения (по умолчанию из конфигурации)",
    ))
    ap.add_argument("--poll-seconds", type=float, default=None, help=ui(
        "Listener polling interval in seconds",
        "Интервал проверки папки в секундах",
    ))
    return ap.parse_args()


def process_queue(
    plans: List[MediaPlan],
    *,
    output_root: Path,
    cfg: AppConfig,
    session: WisperXLuterForgeSession,
    display: StageDisplay,
    ffmpeg: str,
    ffprobe: str,
    move_source_to_output: bool,
) -> int:
    failed = 0
    for index, plan in enumerate(plans, start=1):
        display.files_left = len(plans) - index + 1
        progress_log.info(cfg.text("File: %s", "Файл: %s"), plan.path.name)
        stage_end = display.stage_index + plan.stage_count
        try:
            process_single_media(
                plan, cfg=cfg, session=session, ffmpeg=ffmpeg, ffprobe=ffprobe,
                move_source_to_output=move_source_to_output,
            )
        except Exception:
            report_failure(
                cfg, output_root / "wisperx_luterforge.log",
                cfg.text("Could not process %s", "Ошибка обработки файла %s") % plan.path.name,
            )
            failed += 1
        finally:
            if display.stage_index < stage_end:
                first = display.stage_index + 1
                skipped = str(first) if first == stage_end else f"{first}–{stage_end}"
                progress_log.info("[%s/%d] %s", skipped, display.stage_total, cfg.text(
                    "Stages skipped", "Этапы пропущены",
                ))
                display.stage_index = stage_end
    return failed


def main() -> int:
    core_dir = Path(__file__).resolve().parent
    root_dir = core_dir.parent if core_dir.name.lower() == "core" else core_dir
    cfg = AppConfig(console_language=os.environ.get("WX_LANG", "en"))
    log_file = None
    try:
        configure_portable_environment(root_dir, core_dir)
        cfg, cfg_path = load_or_create_config(root_dir)
        args = parse_args(cfg)
        if args.verbose:
            cfg.quiet_console = False
        output_root = Path(args.output).resolve() if args.output else (root_dir / cfg.output_dir).resolve()
        target_log = output_root / "wisperx_luterforge.log"
        setup_logging(target_log, cfg)
        log_file = target_log
        return run_console(args, cfg, cfg_path, core_dir, root_dir, log_file)
    except KeyboardInterrupt:
        console.print(cfg.text("Processing interrupted", "Обработка прервана"))
        return 130
    except UsageError:
        report_startup_failure(cfg, core_dir)
        return 2
    except Exception:
        if log_file is None:
            report_startup_failure(cfg, core_dir)
        else:
            report_failure(cfg, log_file, cfg.text("Processing failed", "Сбой обработки"))
        return 1


def prepare_session(cfg: AppConfig, display: StageDisplay) -> WisperXLuterForgeSession:
    with display.stage("Prepare runtime", "Подготовка к обработке"):
        # Apply allowlist early in app lifecycle
        apply_torch_safe_load_workarounds()

        import whisperx  # noqa: F401  # type: ignore

        apply_post_import_noise_controls(cfg)

        asr_device, compute_type = detect_asr_device(cfg.asr_device_preference, cfg.asr_compute_type_gpu, cfg.asr_compute_type_cpu)
        torch_pref = (cfg.torch_device_preference or 'auto').strip().lower()
        if torch_pref in ('cuda','gpu'):
            torch_device = 'cuda' if torch_cuda_usable() else 'cpu'
        elif torch_pref == 'cpu':
            torch_device = 'cpu'
        else:
            torch_device = 'cuda' if torch_cuda_usable() else 'cpu'

        probe = collect_runtime_probe()
        log_runtime_probe(probe, asr_device, torch_device, cfg)
    session = WisperXLuterForgeSession(cfg, asr_device=asr_device, torch_device=torch_device, compute_type=compute_type)
    session.display = display
    return session


def run_console(args: argparse.Namespace, cfg: AppConfig, cfg_path: Path, core_dir: Path, root_dir: Path, log_file: Path) -> int:
    ui = cfg.text
    display = StageDisplay(cfg)
    output_root = log_file.parent

    # Apply config-controlled environment tweaks (must be before importing pyannote/lightning).
    if cfg.hf_hub_disable_symlinks_warning:
        os.environ["HF_HUB_DISABLE_SYMLINKS_WARNING"] = "1"
    else:
        os.environ.pop("HF_HUB_DISABLE_SYMLINKS_WARNING", None)

    # If something set TORCH_FORCE_WEIGHTS_ONLY_LOAD=1 globally, diarization will keep failing.
    if cfg.torch_force_weights_only_load:
        os.environ["TORCH_FORCE_WEIGHTS_ONLY_LOAD"] = "1"
    else:
        os.environ.pop("TORCH_FORCE_WEIGHTS_ONLY_LOAD", None)

    if cfg.torch_force_no_weights_only_load:
        os.environ["TORCH_FORCE_NO_WEIGHTS_ONLY_LOAD"] = "1"
    else:
        os.environ.pop("TORCH_FORCE_NO_WEIGHTS_ONLY_LOAD", None)

    if args.model:
        cfg.model = args.model
    if args.language is not None:
        cfg.language = args.language
    if args.vad:
        cfg.vad_method = args.vad

    if args.diarization == "on":
        cfg.diarization = True
    if args.diarization == "off":
        cfg.diarization = False
    if args.hf_token is not None:
        cfg.hf_token = args.hf_token

    if args.min_speakers is not None:
        cfg.diarization_min_speakers = max(0, int(args.min_speakers))
    if args.max_speakers is not None:
        cfg.diarization_max_speakers = max(0, int(args.max_speakers))
    if args.no_auto_fallback:
        cfg.diarization_auto_fallback = False

    if args.embed:
        cfg.embed_mode = args.embed
    if args.no_skip_existing:
        cfg.skip_existing = False
    if args.no_skip_subs:
        cfg.skip_videos_with_subtitles = False

    input_dir = (root_dir / cfg.input_dir).resolve()
    listener_dir = Path(args.listener_dir).resolve() if args.listener_dir else (root_dir / cfg.listener_dir).resolve()
    if args.poll_seconds is not None:
        cfg.listener_poll_seconds = max(0.5, float(args.poll_seconds))
    if args.listener:
        listener_dir.mkdir(parents=True, exist_ok=True)
    logging.info(ui("Config: %s", "Конфигурация: %s"), cfg_path)
    logging.info(ui("Output: %s", "Результаты: %s"), output_root)

    bundled_ffmpeg, bundled_ffprobe = which_ffmpeg(core_dir)
    ffmpeg = (cfg.ffmpeg_path or '').strip() or bundled_ffmpeg
    ffprobe = (cfg.ffprobe_path or '').strip() or bundled_ffprobe
    logging.info("ffmpeg: %s", ffmpeg)

    try:
        ensure_ffmpeg_works(ffmpeg, ffprobe)
    except Exception:
        report_failure(cfg, log_file, ui(
            "Could not run FFmpeg or FFprobe", "Не удалось запустить FFmpeg или FFprobe",
        ))
        return 2

    files: List[Path] = []
    missing_inputs = 0
    if not args.listener:
        if args.paths:
            paths = [Path(p).expanduser().resolve() for p in args.paths]
            for path in paths:
                if not path.exists():
                    report_failure(cfg, log_file, ui("Input path does not exist: %s", "Исходный путь не существует: %s") % path)
                    missing_inputs += 1
            if missing_inputs == len(paths):
                return 1
        else:
            paths = [input_dir]
            input_dir.mkdir(parents=True, exist_ok=True)
        files = iter_media_files(paths)
        if args.paths and not files:
            report_failure(cfg, log_file, ui(
                "No supported media found at the supplied paths",
                "По указанным путям не найдено поддерживаемых медиафайлов",
            ))
            return 1
        if not files:
            progress_log.info(ui(
                "No media files found. Add files to Input or drag them onto START.bat.",
                "Файлы для обработки не найдены. Добавьте их в Input или перетащите на START.bat.",
            ))
            return 0
        progress_log.info(ui("Files queued: %d", "Файлов в очереди: %d"), len(files))

    # Prompt token if diarization requested and interactive
    if cfg.diarization:
        token = (cfg.hf_token or os.environ.get("HF_TOKEN") or "").strip()
        if not token and sys.stdin.isatty():
            console.print(Text(ui(
                "Diarization requires HF_TOKEN.",
                "Для разделения по спикерам нужен HF_TOKEN.",
            ), style="yellow"))
            console.print(ui(
                "Enter a Hugging Face token or press Enter to continue without speaker labels.",
                "Введите токен Hugging Face или нажмите Enter, чтобы продолжить без меток спикеров.",
            ))
            entered = (input(ui("HF token: ", "Токен HF: ")) or "").strip()
            if entered:
                cfg.hf_token = entered
                try:
                    saved = json.loads(cfg_path.read_text(encoding="utf-8-sig"))
                    saved["hf_token"] = entered
                    cfg_path.write_text(json.dumps(saved, ensure_ascii=False, indent=2), encoding="utf-8")
                except Exception:
                    pass
            else:
                cfg.diarization = False

    session = None
    pending: Dict[Path, int] = {}

    @contextmanager
    def watch_during_batch(batch: List[Path]):
        if not args.listener:
            yield
            return

        stop = Event()
        current = set(batch)

        def watch() -> None:
            while not stop.wait(min(cfg.listener_poll_seconds, 0.5)):
                try:
                    discovered = {}
                    for path in iter_media_files([listener_dir]):
                        if stop.is_set():
                            break
                        if path not in current and path not in pending:
                            discovered[path] = plan_media(path, output_root, cfg, ffprobe).stage_count
                    if discovered:
                        pending.update(discovered)
                        display.add_pending(len(discovered), sum(discovered.values()))
                except Exception:
                    report_failure(cfg, log_file, ui("Listener scan failed", "Не удалось проверить папку наблюдения"))

        thread = Thread(target=watch, name="wisperx-listener-scan", daemon=True)
        thread.start()
        try:
            yield
        finally:
            stop.set()
            thread.join()

    def run_batch(batch: List[Path]) -> Optional[int]:
        nonlocal session
        plans = [plan_media(path, output_root, cfg, ffprobe) for path in batch]
        additional_stages = sum(plan.stage_count - pending.pop(plan.path, 0) for plan in plans)
        if session is None:
            display.begin_queue(2 + sum(plan.stage_count for plan in plans))
        else:
            display.stage_total += additional_stages
        display.files_left = len(plans)
        display.pending_files = len(pending)
        with display.progress, watch_during_batch(batch):
            if session is None:
                try:
                    prepared = prepare_session(cfg, display)
                except Exception:
                    report_failure(cfg, log_file, ui("Could not prepare WhisperX", "Не удалось подготовить WhisperX"))
                    return None
                prepared.load_models()
                session = prepared
            return process_queue(
                plans, output_root=output_root, cfg=cfg, session=session, display=display,
                ffmpeg=ffmpeg, ffprobe=ffprobe, move_source_to_output=args.listener,
            )

    if args.listener:
        progress_log.info(ui("Watching for files in %s", "Ожидание файлов в %s"), listener_dir)
        logging.info(ui("Listener polling interval: %.1fs", "Интервал проверки папки: %.1f с"), cfg.listener_poll_seconds)
        while True:
            try:
                files = iter_media_files([listener_dir])
                for missing in pending.keys() - set(files):
                    display.stage_total -= pending.pop(missing)
                if not files:
                    time.sleep(cfg.listener_poll_seconds)
                    continue

                failed = run_batch(files)
                if failed is None:
                    time.sleep(max(cfg.listener_poll_seconds, 2.0))
                    continue
                if not failed:
                    progress_log.info(ui("Batch complete. Results: %s", "Очередь обработана. Результаты: %s"), output_root)
                else:
                    logging.error(ui(
                        "Files with errors: %d/%d",
                        "Файлов с ошибками: %d/%d",
                    ), failed, len(files))
            except KeyboardInterrupt:
                progress_log.warning(ui("Folder listener stopped", "Ожидание файлов остановлено"))
                return 130
            except Exception:
                report_failure(cfg, log_file, ui("Listener error", "Ошибка фоновой обработки"))
                time.sleep(max(cfg.listener_poll_seconds, 2.0))

    t0_all = time.monotonic()
    try:
        failed = run_batch(files)
        if failed is None:
            return 3
    except KeyboardInterrupt:
        progress_log.warning(ui("Processing interrupted", "Обработка прервана"))
        return 130
    except Exception:
        report_failure(cfg, log_file, ui("Could not start processing", "Не удалось запустить обработку"))
        return 1

    elapsed = format_duration(time.monotonic() - t0_all)
    if failed:
        logging.error(
            ui("Finished in %s. Files with errors: %d/%d", "Завершено за %s, файлов с ошибками: %d/%d"),
            elapsed, failed, len(files),
        )
        return 1

    progress_log.info(ui("Done in %s. Results: %s", "Готово за %s. Результаты: %s"), elapsed, output_root)
    return int(bool(missing_inputs))


if __name__ == "__main__":
    raise SystemExit(main())
