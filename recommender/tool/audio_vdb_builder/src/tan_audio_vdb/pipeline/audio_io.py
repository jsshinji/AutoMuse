"""Audio file types, metadata, decoding and model-specific resampling."""

from __future__ import annotations

from dataclasses import dataclass
from math import gcd
from pathlib import Path

import numpy as np

SUPPORTED_SUFFIXES = {".mp3", ".wav"}


@dataclass(frozen=True)
class AudioProbe:
    duration_seconds: float
    sample_rate: int
    channels: int
    sample_width_bits: int | None
    frames: int


def load_mono_audio(path: Path, *, target_sample_rate: int) -> np.ndarray:
    """Decode an audio file, downmix it to mono, and resample when required."""

    try:
        import soundfile as sf
    except ImportError as exc:  # pragma: no cover - environment-dependent
        raise RuntimeError("missing audio dependency: pip install -e '.[audio]'") from exc

    samples, source_sample_rate = sf.read(path, dtype="float32", always_2d=True)
    mono = samples.mean(axis=1, dtype=np.float32)
    if source_sample_rate == target_sample_rate:
        return np.ascontiguousarray(mono, dtype=np.float32)

    try:
        from scipy.signal import resample_poly
    except ImportError as exc:  # pragma: no cover - environment-dependent
        raise RuntimeError("resampling requires scipy: pip install -e '.[audio]'") from exc

    divisor = gcd(source_sample_rate, target_sample_rate)
    resampled = resample_poly(
        mono,
        target_sample_rate // divisor,
        source_sample_rate // divisor,
    )
    return np.ascontiguousarray(resampled, dtype=np.float32)
