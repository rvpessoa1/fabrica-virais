"""Agente 3: Narrador contínuo humanizado (Edge Multilingual / Kokoro) + Lip-Sync + Alinhador."""

from __future__ import annotations

import asyncio
import ctypes
import difflib
import json
import os
import re
import shutil
import subprocess
import unicodedata
import wave
from pathlib import Path
from typing import Any, Literal

import numpy as np

from src.config import (
    DEFAULT_EDGE_VOICE,
    DEFAULT_KOKORO_VOICE,
    DEFAULT_VOICE_ENGINE,
    KOKORO_MODEL_PATH,
    KOKORO_VOICES_PATH,
    PIPER_MODEL_PATH,
    WHISPER_MODEL_SIZE,
)
from src.schemas import CaptionWord, SceneBeat, ScriptPlan

VoiceEngine = Literal["kokoro", "edge", "piper"]

# Cadeia de masterização estilo podcast: corte subgraves, calor de voz e compressão suave
PODCAST_AF_FILTER = (
    "highpass=f=75,"
    "equalizer=f=185:width_type=o:width=1.2:g=2.1,"
    "equalizer=f=3600:width_type=o:width=1.4:g=1.2,"
    "acompressor=threshold=-19dB:ratio=2.2:attack=15:release=220:makeup=2dB"
)


class NarratorError(RuntimeError):
    """Erro durante síntese de voz ou transcrição alinhada."""


def _windows_short_path(path: Path) -> str:
    """Retorna caminho curto 8.3 no Windows para evitar erro de acentuação no espeak-ng."""
    raw = str(path)
    if os.name != "nt":
        return raw
    buf = ctypes.create_unicode_buffer(512)
    res = ctypes.windll.kernel32.GetShortPathNameW(raw, buf, 512)
    return buf.value if res and buf.value else raw


def _wav_duration_ms(wav_path: Path) -> int:
    """Calcula a duração exata de um arquivo WAV em milissegundos."""
    with wave.open(str(wav_path), "rb") as wf:
        frames = wf.getnframes()
        rate = wf.getframerate()
    return int(round((frames / float(rate)) * 1000))


def _norm_token(word: str) -> str:
    ascii_str = unicodedata.normalize("NFKD", word).encode("ascii", "ignore").decode("ascii")
    return re.sub(r"[^a-z0-9]", "", ascii_str.lower())


def align_beats_to_captions(
    beats: list[SceneBeat],
    captions: list[CaptionWord],
    total_duration_ms: int,
) -> list[tuple[int, int]]:
    """Alinha o início e fim de cada cena na locução contínua usando âncoras do Whisper."""
    n_beats = len(beats)
    if n_beats == 0:
        return []
    if n_beats == 1:
        return [(0, total_duration_ms)]

    beat_tokens = [
        [t for t in (_norm_token(w) for w in b.narration.split()) if t]
        for b in beats
    ]
    beat_word_counts = [max(1, len(toks)) for toks in beat_tokens]
    total_script_words = sum(beat_word_counts)

    if len(captions) < n_beats:
        # Fallback proporcional caso a transcrição retorne poucas palavras
        ranges: list[tuple[int, int]] = []
        cum = 0
        for count in beat_word_counts:
            start_ms = int(round((cum / total_script_words) * total_duration_ms))
            cum += count
            end_ms = int(round((cum / total_script_words) * total_duration_ms))
            ranges.append((start_ms, max(start_ms + 400, end_ms)))
        return ranges

    cap_norms = [_norm_token(c.text) for c in captions]
    start_indices = [0]
    cum_words = 0

    for i in range(1, n_beats):
        cum_words += beat_word_counts[i - 1]
        expected_idx = int(round((cum_words / total_script_words) * len(captions)))
        prev_idx = start_indices[-1]
        remaining_beats = n_beats - i

        lo = max(prev_idx + 1, expected_idx - 10)
        hi = min(len(captions) - remaining_beats, expected_idx + 10)
        if lo > hi:
            start_indices.append(min(len(captions) - remaining_beats, prev_idx + 1))
            continue

        target_first = beat_tokens[i][0][:4] if beat_tokens[i] else ""
        target_second = beat_tokens[i][1][:4] if len(beat_tokens[i]) > 1 else ""

        best_k = min(max(lo, expected_idx), hi)
        best_score = -1e9

        for k in range(lo, hi + 1):
            score = -0.35 * abs(k - expected_idx)
            pause_ms = max(0, captions[k].startMs - captions[k - 1].endMs)
            score += min(5.5, pause_ms / 95.0)
            if target_first and cap_norms[k][:4] == target_first:
                score += 11.0
                if target_second and k + 1 < len(cap_norms) and cap_norms[k + 1][:4] == target_second:
                    score += 6.5
            if score > best_score:
                best_score = score
                best_k = k

        start_indices.append(best_k)

    beat_ranges: list[tuple[int, int]] = []
    for i in range(n_beats):
        start_ms = 0 if i == 0 else captions[start_indices[i]].startMs
        end_ms = (
            total_duration_ms
            if i == n_beats - 1
            else captions[start_indices[i + 1]].startMs
        )
        beat_ranges.append((start_ms, max(start_ms + 300, end_ms)))
    return beat_ranges


def _load_kokoro() -> Any:
    """Carrega Kokoro-82M ONNX localmente com caminho ASCII seguro para espeakng-loader."""
    if not KOKORO_MODEL_PATH.exists() or not KOKORO_VOICES_PATH.exists():
        raise NarratorError(
            "Modelos Kokoro não encontrados em `models/kokoro/`. "
            "Execute `scripts\\setup.ps1` para baixar `kokoro-v1.0.onnx` e `voices-v1.0.bin`."
        )
    try:
        import espeakng_loader
        from kokoro_onnx import Kokoro
        from kokoro_onnx.config import EspeakConfig
        from phonemizer.backend.espeak.api import EspeakAPI
    except ImportError as exc:
        raise NarratorError(
            "Dependências do Kokoro não instaladas (`kokoro-onnx`, `espeakng-loader`, `soundfile`)."
        ) from exc

    short_data = _windows_short_path(Path(espeakng_loader.get_data_path()))
    short_lib = _windows_short_path(Path(espeakng_loader.get_library_path()))
    EspeakAPI._data_path_argument = staticmethod(  # type: ignore[method-assign]
        lambda data_path, version, tempdir=None: short_data.encode("ascii")
    )
    cfg = EspeakConfig(data_path=short_data, lib_path=short_lib)
    return Kokoro(str(KOKORO_MODEL_PATH), str(KOKORO_VOICES_PATH), espeak_config=cfg)


def _master_wav_with_ffmpeg(raw_audio: Path, out_wav: Path) -> None:
    """Converte e masteriza a voz em WAV 24 kHz mono com EQ quente e compressão leve."""
    ffmpeg_bin = shutil.which("ffmpeg")
    if not ffmpeg_bin:
        if raw_audio != out_wav:
            shutil.copy2(raw_audio, out_wav)
        return

    tmp_out = out_wav.with_name(f"{out_wav.stem}_mastered.wav")
    proc = subprocess.run(
        [
            ffmpeg_bin,
            "-y",
            "-nostdin",
            "-i",
            str(raw_audio),
            "-af",
            PODCAST_AF_FILTER,
            "-ar",
            "24000",
            "-ac",
            "1",
            "-acodec",
            "pcm_s16le",
            str(tmp_out),
        ],
        capture_output=True,
        check=False,
    )
    if proc.returncode != 0 or not tmp_out.exists():
        raise NarratorError(
            f"FFmpeg falhou ao masterizar voz: {proc.stderr.decode('utf-8', errors='ignore')}"
        )
    if raw_audio != out_wav:
        raw_audio.unlink(missing_ok=True)
    shutil.move(str(tmp_out), str(out_wav))


def _synthesize_beat_kokoro(
    kokoro: Any,
    text: str,
    out_wav: Path,
    voice_name: str,
    speed: float = 1.0,
) -> None:
    """Sintetiza texto com Kokoro TTS neural PT-BR."""
    import soundfile as sf

    raw_wav = out_wav.with_name(f"{out_wav.stem}_raw.wav")
    samples, sr = kokoro.create(text, voice=voice_name, speed=speed, lang="pt-br")
    sf.write(str(raw_wav), samples, sr, subtype="PCM_16")
    _master_wav_with_ffmpeg(raw_wav, out_wav)
    if not out_wav.exists() or out_wav.stat().st_size <= 44:
        raise NarratorError(f"Kokoro TTS gerou WAV vazio em {out_wav}.")


async def _edge_save_mp3(text: str, out_mp3: Path, voice_name: str) -> None:
    import edge_tts

    communicate = edge_tts.Communicate(text, voice=voice_name, rate="+0%")
    await communicate.save(str(out_mp3))


def _synthesize_beat_edge(text: str, out_wav: Path, voice_name: str) -> None:
    """Sintetiza texto contínuo com Edge TTS Multilingual e aplica masterização quente."""
    tmp_mp3 = out_wav.with_suffix(".mp3")
    asyncio.run(_edge_save_mp3(text, tmp_mp3, voice_name))
    _master_wav_with_ffmpeg(tmp_mp3, out_wav)


def _load_piper_voice(model_path: Path) -> Any:
    """Carrega o modelo Piper TTS em memória com caminho ASCII seguro para espeak-ng."""
    if not model_path.exists():
        raise NarratorError(f"Modelo de voz Piper não encontrado em {model_path}.")
    try:
        import piper_tts
        from piper_tts import PiperVoice
    except ImportError as exc:
        raise NarratorError("Biblioteca `piper-tts` não instalada.") from exc

    espeak_dir = _windows_short_path(Path(piper_tts.__file__).parent / "espeak-ng-data")
    return PiperVoice.load(str(model_path), espeak_data_dir=espeak_dir)


def _synthesize_beat_piper(voice: Any, text: str, out_wav: Path) -> None:
    raw_wav = out_wav.with_name(f"{out_wav.stem}_raw.wav")
    with wave.open(str(raw_wav), "wb") as wf:
        voice.synthesize_wav(text, wf)
    _master_wav_with_ffmpeg(raw_wav, out_wav)


def _load_audio_16k_mono(audio_path: Path) -> Any:
    """Decodifica WAV para float32 16 kHz via FFmpeg para evitar incompatibilidade do PyAV."""
    ffmpeg_bin = shutil.which("ffmpeg")
    if not ffmpeg_bin:
        return str(audio_path)
    proc = subprocess.run(
        [
            ffmpeg_bin,
            "-nostdin",
            "-i",
            str(audio_path),
            "-f",
            "f32le",
            "-acodec",
            "pcm_f32le",
            "-ac",
            "1",
            "-ar",
            "16000",
            "pipe:1",
        ],
        capture_output=True,
        check=False,
    )
    if proc.returncode != 0 or not proc.stdout:
        raise NarratorError(
            f"FFmpeg falhou ao decodificar áudio: {proc.stderr.decode('utf-8', errors='ignore')}"
        )
    return np.frombuffer(proc.stdout, dtype=np.float32)


def _transcribe_word_timestamps(
    audio_path: Path,
    model_size: str = WHISPER_MODEL_SIZE,
) -> list[CaptionWord]:
    """Extrai timestamps por palavra usando faster-whisper em CPU (int8)."""
    try:
        from faster_whisper import WhisperModel
    except ImportError as exc:
        raise NarratorError("Biblioteca `faster-whisper` não instalada.") from exc

    model = WhisperModel(model_size, device="cpu", compute_type="int8")
    audio_input = _load_audio_16k_mono(audio_path)
    segments, _ = model.transcribe(
        audio_input,
        language="pt",
        word_timestamps=True,
        vad_filter=True,
    )

    captions: list[CaptionWord] = []
    for seg in segments:
        if not seg.words:
            continue
        for w in seg.words:
            clean = w.word.strip()
            if not clean:
                continue
            captions.append(
                CaptionWord(
                    text=clean,
                    startMs=max(0, int(round(w.start * 1000))),
                    endMs=max(1, int(round(w.end * 1000))),
                )
            )
    return captions


def _phonetic_key(word: str) -> str:
    """Normaliza grafemas homófonos do PT-BR (h mudo, ch/x, ç/ss/s/z) para reconciliar legendas."""
    s = _norm_token(word)
    if s.startswith("h"):
        s = s[1:]
    s = s.replace("ch", "x").replace("ss", "s").replace("sc", "s").replace("z", "s")
    return s


def reconcile_caption_orthography(
    script_text: str,
    captions: list[CaptionWord],
) -> list[CaptionWord]:
    """Corrige a ortografia das legendas do Whisper usando o texto original do roteiro."""
    script_words = [w for w in script_text.split() if _norm_token(w)]
    if not script_words or not captions:
        return captions

    script_keys = [_phonetic_key(w) for w in script_words]
    cap_keys = [_phonetic_key(c.text) for c in captions]

    matcher = difflib.SequenceMatcher(a=cap_keys, b=script_keys, autojunk=False)
    corrected = [c.model_copy() for c in captions]

    for tag, i1, i2, j1, j2 in matcher.get_opcodes():
        if tag == "equal":
            for offset in range(i2 - i1):
                corrected[i1 + offset].text = script_words[j1 + offset]
        elif tag == "replace" and (i2 - i1) == (j2 - j1):
            for offset in range(i2 - i1):
                ck = cap_keys[i1 + offset]
                sk = script_keys[j1 + offset]
                ratio = difflib.SequenceMatcher(a=ck, b=sk).ratio()
                if ck == sk or ratio >= 0.58:
                    corrected[i1 + offset].text = script_words[j1 + offset]

    return corrected


def compute_mouth_levels(audio_path: Path, fps: int = 30) -> list[float]:
    """Calcula envelope RMS suavizado (0.0 a 1.0) por frame para lip-sync 2D orgânico."""
    if not audio_path.exists():
        return []
    try:
        with wave.open(str(audio_path), "rb") as wf:
            rate = wf.getframerate()
            nframes = wf.getnframes()
            nchannels = wf.getnchannels()
            sampwidth = wf.getsampwidth()
            raw = wf.readframes(nframes)
    except (wave.Error, EOFError):
        return []

    if sampwidth != 2 or not raw:
        return []

    samples = np.frombuffer(raw, dtype=np.int16).astype(np.float32)
    if nchannels > 1:
        samples = samples.reshape(-1, nchannels).mean(axis=1)
    samples = np.abs(samples) / 32768.0

    samples_per_frame = max(1, int(rate / fps))
    raw_levels: list[float] = []
    for start in range(0, len(samples), samples_per_frame):
        chunk = samples[start : start + samples_per_frame]
        rms = float(np.sqrt(np.mean(chunk * chunk))) if len(chunk) else 0.0
        scaled = 0.0 if rms < 0.015 else min(1.0, (rms - 0.015) * 4.8)
        raw_levels.append(scaled)

    # Suavização temporal leve (attack/decay) para movimento labial fluido
    smoothed: list[float] = []
    prev = 0.0
    for val in raw_levels:
        alpha = 0.65 if val > prev else 0.42
        cur = prev + alpha * (val - prev)
        smoothed.append(round(cur, 3))
        prev = cur
    return smoothed


def run_narrator(
    script: ScriptPlan,
    job_dir: Path,
    voice_engine: VoiceEngine = DEFAULT_VOICE_ENGINE,
    voice_name: str | None = None,
    piper_model: Path = PIPER_MODEL_PATH,
    whisper_size: str = WHISPER_MODEL_SIZE,
) -> tuple[Path, list[tuple[int, int]], list[CaptionWord]]:
    """Sintetiza monólogo contínuo natural (sem cortes robóticos) e alinha cenas/palavras."""
    full_monologue = "\n\n".join(b.narration.strip() for b in script.beats if b.narration.strip())
    if not full_monologue:
        raise NarratorError("Roteiro sem texto de narração.")

    resolved_voice = voice_name or (
        DEFAULT_KOKORO_VOICE if voice_engine == "kokoro" else DEFAULT_EDGE_VOICE
    )
    voiceover_path = job_dir / "voiceover.wav"

    if voice_engine == "kokoro":
        kokoro_instance = _load_kokoro()
        _synthesize_beat_kokoro(kokoro_instance, full_monologue, voiceover_path, resolved_voice)
    elif voice_engine == "edge":
        _synthesize_beat_edge(full_monologue, voiceover_path, resolved_voice)
    else:
        piper_instance = _load_piper_voice(piper_model)
        _synthesize_beat_piper(piper_instance, full_monologue, voiceover_path)

    total_dur_ms = _wav_duration_ms(voiceover_path)
    raw_captions = _transcribe_word_timestamps(voiceover_path, model_size=whisper_size)
    captions = reconcile_caption_orthography(full_monologue, raw_captions)
    beat_ranges = align_beats_to_captions(script.beats, captions, total_dur_ms)

    (job_dir / "captions.json").write_text(
        json.dumps([c.model_dump() for c in captions], indent=2, ensure_ascii=False),
        encoding="utf-8",
    )
    return voiceover_path, beat_ranges, captions
