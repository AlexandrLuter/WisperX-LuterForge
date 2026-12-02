"""Isolated transcription worker; uses the existing portable WhisperX runtime."""
import json
import logging
import msvcrt
import os
import sys
import time
from pathlib import Path
from tempfile import TemporaryDirectory

import wisperx_luterforge as engine


def run(request, output):
    core = Path(__file__).resolve().parent
    engine.configure_portable_environment(core.parent, core)
    cfg = engine.AppConfig()
    # Read credentials/tool paths only; interactive output defaults must not leak into jobs.
    config = core.parent / 'config.json'
    if config.exists():
        saved = json.loads(config.read_text(encoding='utf-8-sig'))
        for key in ('hf_token', 'ffmpeg_path', 'ffprobe_path'):
            setattr(cfg, key, saved.get(key, getattr(cfg, key)))
    options = request['options']
    cfg.model = options['model']
    cfg.language = options['language']
    cfg.diarization = options['diarization']
    cfg.diarization_min_speakers = options['min_speakers']
    cfg.diarization_max_speakers = options['max_speakers']
    cfg.batch_size_gpu = options['batch_size']
    cfg.batch_size_cpu = min(options['batch_size'], 32)
    cfg.vad_method = options['vad']
    if cfg.diarization and not (cfg.hf_token or os.environ.get('HF_TOKEN')):
        raise ValueError('Diarization requires HF_TOKEN or hf_token in config.json and access to the gated pyannote models.')
    os.environ['TORCH_FORCE_NO_WEIGHTS_ONLY_LOAD'] = '1'
    os.environ.pop('TORCH_FORCE_WEIGHTS_ONLY_LOAD', None)
    os.environ['HF_HUB_DISABLE_SYMLINKS_WARNING'] = '1'
    engine.apply_console_noise_controls(cfg)
    engine.apply_torch_safe_load_workarounds()
    ffmpeg, ffprobe = engine.which_ffmpeg(core)
    ffmpeg, ffprobe = cfg.ffmpeg_path or ffmpeg, cfg.ffprobe_path or ffprobe
    engine.ensure_ffmpeg_works(ffmpeg, ffprobe)
    device, compute = engine.detect_asr_device(options['device'], cfg.asr_compute_type_gpu, cfg.asr_compute_type_cpu)
    torch_device = 'cuda' if options['device'] != 'cpu' and engine.torch_cuda_usable() else 'cpu'
    session = engine.WisperXLuterForgeSession(cfg, device, torch_device, compute)
    session.load_models()
    with TemporaryDirectory(prefix='whisperx-agent-') as temp:
        wav = Path(temp) / 'audio.wav'
        engine.extract_wav(ffmpeg, Path(request['path']), wav)
        try:
            result = session.transcribe(wav, align=options['timestamps'])
        except Exception as error:
            if session.asr_device != 'cuda' or not engine.is_cuda_runtime_error(error):
                raise
            session.force_cpu_fallback()
            result = session.transcribe(wav, align=options['timestamps'])
    used = bool(result.get('diarization_used', False))
    warnings = []
    if options['diarization'] and not used:
        warnings.append('Diarization was requested but unavailable; no speaker labels were produced. See job.log.')
    segments = []
    for segment in result.get('segments', []):
        item = {'text': segment.get('text', '').strip()}
        if options['timestamps']:
            item.update(start=segment.get('start', 0), end=segment.get('end', 0))
        if used and segment.get('speaker'):
            item['speaker'] = segment['speaker']
        segments.append(item)
    text = '\n'.join((f"{s['speaker']}: " if 'speaker' in s else '') + s['text'] for s in segments)
    artifacts = {}
    for fmt in options['formats']:
        path = output / ('subtitles.srt' if fmt == 'srt' else f'transcript.{fmt}')
        if fmt == 'srt':
            engine.write_srt(segments, path, '', include_speakers=used)
        elif fmt == 'md' and options['timestamps']:
            engine.write_md(segments, path, '', include_speakers=used)
        elif fmt in ('txt', 'md'):
            path.write_text(('# Transcript\n\n' if fmt == 'md' else '') + text + '\n', encoding='utf-8')
        else:
            path.write_text(json.dumps({'language': result.get('language'), 'segments': segments}, ensure_ascii=False, indent=2), encoding='utf-8')
        artifacts[fmt] = str(path)
    return {'language': result.get('language'), 'diarization_used': used, 'timestamps': options['timestamps'],
            'warnings': warnings, 'segments': segments, 'text': text, 'artifacts': artifacts,
            'device': session.asr_device}


if __name__ == '__main__':
    output = Path(sys.argv[1]).resolve()
    logging.basicConfig(level=logging.INFO)
    # Multiple MCP hosts share one GPU; Windows releases this lock if a worker dies.
    with (Path(__file__).resolve().parent / 'agent-worker.lock').open('a+b') as guard:
        while True:
            try:
                guard.seek(0)
                msvcrt.locking(guard.fileno(), msvcrt.LK_NBLCK, 1)
                break
            except OSError as error:
                if error.errno not in (13, 36):
                    raise
                time.sleep(1)
        result = run(json.loads((output / 'request.json').read_text(encoding='utf-8')), output)
    (output / 'result.json').write_text(json.dumps(result, ensure_ascii=False), encoding='utf-8')
