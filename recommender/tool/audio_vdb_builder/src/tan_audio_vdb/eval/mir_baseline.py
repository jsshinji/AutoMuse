"""Low-cost MIR features and text documents for the Scheme C baseline."""

from __future__ import annotations

from dataclasses import asdict, dataclass
from pathlib import Path

import numpy as np


@dataclass(frozen=True)
class MirFeatures:
    tempo_bpm: float
    rms_dbfs: float
    spectral_centroid_hz: float
    zero_crossing_rate: float


def extract_mir_features(path: Path, *, sample_rate: int = 22_050) -> MirFeatures:
    try:
        import librosa
    except ImportError as exc:  # pragma: no cover - environment-dependent
        raise RuntimeError("MIR baseline requires librosa: pip install -e '.[audio]'") from exc

    waveform, sample_rate = librosa.load(path, sr=sample_rate, mono=True)
    rms = float(np.sqrt(np.mean(np.square(waveform, dtype=np.float64))))
    rms_dbfs = float(20 * np.log10(max(rms, 1e-12)))
    tempo = float(np.asarray(librosa.feature.tempo(y=waveform, sr=sample_rate)).reshape(-1)[0])
    centroid = float(np.mean(librosa.feature.spectral_centroid(y=waveform, sr=sample_rate)))
    zcr = float(np.mean(librosa.feature.zero_crossing_rate(waveform)))
    return MirFeatures(tempo, rms_dbfs, centroid, zcr)


def _tempo_label(value: float) -> str:
    if value < 90:
        return "slow"
    if value < 130:
        return "moderate"
    return "fast"


def _energy_label(value: float) -> str:
    if value < -18:
        return "low energy"
    if value < -12:
        return "medium energy"
    return "high energy"


def _brightness_label(value: float) -> str:
    if value < 1_800:
        return "dark and warm"
    if value < 3_000:
        return "balanced"
    return "bright"


def _texture_label(value: float) -> str:
    if value < 0.05:
        return "smooth"
    if value < 0.1:
        return "moderately percussive"
    return "highly percussive"


def feature_document(features: MirFeatures) -> str:
    """Turn numeric MIR output into neutral structured text without label leakage."""

    return (
        "Music audio profile. "
        f"Tempo: {features.tempo_bpm:.1f} BPM ({_tempo_label(features.tempo_bpm)}). "
        f"Signal energy: {features.rms_dbfs:.1f} dBFS ({_energy_label(features.rms_dbfs)}). "
        "Timbre brightness: "
        f"{features.spectral_centroid_hz:.0f} Hz "
        f"({_brightness_label(features.spectral_centroid_hz)}). "
        f"Rhythmic texture: {_texture_label(features.zero_crossing_rate)}."
    )


def direct_arousal_scores(features: list[MirFeatures]) -> np.ndarray:
    """Unsupervised signal baseline; higher means more acoustically arousing."""

    matrix = np.array(
        [
            [
                item.tempo_bpm,
                item.rms_dbfs,
                np.log(max(item.spectral_centroid_hz, 1.0)),
                item.zero_crossing_rate,
            ]
            for item in features
        ],
        dtype=np.float64,
    )
    means = matrix.mean(axis=0)
    scales = matrix.std(axis=0)
    scales[scales == 0] = 1.0
    return ((matrix - means) / scales).mean(axis=1)


def evaluate_direct_arousal(scores: np.ndarray, effects: list[str], *, top_k: int = 10) -> dict:
    calm = scores[np.array([effect == "calm_down" for effect in effects])]
    refresh = scores[np.array([effect == "refresh_up" for effect in effects])]
    if not len(calm) or not len(refresh):
        raise ValueError("both effects are required")
    pairwise = refresh[:, None] > calm[None, :]
    k = min(top_k, len(scores))
    refresh_top = np.argsort(scores)[::-1][:k]
    calm_top = np.argsort(scores)[:k]
    return {
        "pairwise_accuracy": float(pairwise.mean()),
        f"refresh_precision_at_{k}": float(
            np.mean([effects[index] == "refresh_up" for index in refresh_top])
        ),
        f"calm_precision_at_{k}": float(
            np.mean([effects[index] == "calm_down" for index in calm_top])
        ),
        "calm_mean_score": float(calm.mean()),
        "refresh_mean_score": float(refresh.mean()),
        "separation": float(refresh.mean() - calm.mean()),
    }


def feature_payload(features: MirFeatures) -> dict:
    return {**asdict(features), "document": feature_document(features)}
