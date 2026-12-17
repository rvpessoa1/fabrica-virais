"""Gerador local de efeitos sonoros (SFX) procedurais livres de direitos autorais."""

from __future__ import annotations

from pathlib import Path

import numpy as np
import soundfile as sf

SFX_SAMPLE_RATE = 24000


def _write_wav(path: Path, samples: np.ndarray) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    peak = float(np.max(np.abs(samples))) or 1.0
    normalized = np.clip(samples / peak * 0.78, -1.0, 1.0).astype(np.float32)
    sf.write(str(path), normalized, SFX_SAMPLE_RATE, subtype="PCM_16")


def _make_whoosh() -> np.ndarray:
    rng = np.random.default_rng(42)
    dur = 0.34
    n = int(SFX_SAMPLE_RATE * dur)
    t = np.linspace(0.0, 1.0, n)
    noise = rng.normal(0.0, 1.0, n)
    # Suavização passa-baixa simples para som de ar macio
    kernel = np.ones(24) / 24.0
    smooth = np.convolve(noise, kernel, mode="same")
    env = np.sin(np.pi * t) ** 1.6
    return smooth * env


def _make_pop() -> np.ndarray:
    dur = 0.11
    n = int(SFX_SAMPLE_RATE * dur)
    t = np.linspace(0.0, dur, n)
    freq = 560.0 * np.exp(-16.0 * t) + 150.0
    phase = 2.0 * np.pi * np.cumsum(freq) / SFX_SAMPLE_RATE
    env = np.exp(-26.0 * t) * np.minimum(1.0, t / 0.006)
    return np.sin(phase) * env


def _make_hammer() -> np.ndarray:
    rng = np.random.default_rng(7)
    dur = 0.18
    n = int(SFX_SAMPLE_RATE * dur)
    t = np.linspace(0.0, dur, n)
    thud = np.sin(2.0 * np.pi * (190.0 * np.exp(-18.0 * t) + 75.0) * t)
    click = np.convolve(rng.normal(0.0, 1.0, n), np.ones(6) / 6.0, mode="same")
    env_thud = np.exp(-22.0 * t)
    env_click = np.exp(-65.0 * t)
    return 0.75 * thud * env_thud + 0.45 * click * env_click


def _make_pencil() -> np.ndarray:
    rng = np.random.default_rng(99)
    dur = 0.24
    n = int(SFX_SAMPLE_RATE * dur)
    t = np.linspace(0.0, 1.0, n)
    noise = rng.normal(0.0, 1.0, n)
    # Passa-alta simples (diferença) para textura leve de grafite
    scratch = np.diff(noise, prepend=noise[0])
    pulse = 0.5 + 0.5 * np.sin(2.0 * np.pi * 6.0 * t)
    env = np.sin(np.pi * t) * pulse
    return scratch * env * 0.4


def _make_ambient_bed() -> np.ndarray:
    """Gera trilha ambiente suave e contínua (acorde quente lo-fi) para fundo de narração."""
    dur = 12.0
    n = int(SFX_SAMPLE_RATE * dur)
    t = np.linspace(0.0, dur, n, endpoint=False)
    # Acorde Am9 suave (110, 164.81, 220, 246.94, 329.63 Hz) com modulação lenta
    freqs = [110.0, 164.81, 220.0, 246.94, 329.63]
    amps = [0.36, 0.26, 0.20, 0.14, 0.10]
    pad = np.zeros(n, dtype=np.float64)
    for idx, (f, a) in enumerate(zip(freqs, amps)):
        lfo = 0.82 + 0.18 * np.sin(2.0 * np.pi * (t / dur) * (idx + 1))
        pad += a * lfo * np.sin(2.0 * np.pi * f * t)
    # Cross-fade curto nas pontas para loop sem estalo
    fade = int(SFX_SAMPLE_RATE * 0.25)
    ramp = np.linspace(0.0, 1.0, fade)
    pad[:fade] *= ramp
    pad[-fade:] *= ramp[::-1]
    return pad * 0.45


def ensure_sfx_pack(sfx_dir: Path) -> dict[str, Path]:
    """Garante existência dos arquivos SFX e trilha ambiente usados pelo Remotion."""
    builders = {
        "whoosh.wav": _make_whoosh,
        "pop.wav": _make_pop,
        "hammer.wav": _make_hammer,
        "pencil.wav": _make_pencil,
        "ambient_bed.wav": _make_ambient_bed,
    }
    paths: dict[str, Path] = {}
    for filename, fn in builders.items():
        target = sfx_dir / filename
        if not target.exists() or target.stat().st_size <= 44:
            _write_wav(target, fn())
        paths[filename] = target
    return paths
