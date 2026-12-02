"""Evaluation-only joint encoders used by the M2b retrieval spike.

MuQ-MuLan weights are CC-BY-NC-4.0: its vectors may appear in evaluation
reports only, never in a collection consumed upstream. Kept apart from
``audio_encoders`` so the customer package never ships this module.
"""

from __future__ import annotations

from typing import Protocol

import numpy as np

from tan_audio_vdb.embedding.audio_encoders import ClapAudioTextEncoder, _unwrap_features
from tan_audio_vdb.embedding.vectors import EncoderInfo, l2_normalize


class AudioTextEncoder(Protocol):
    info: EncoderInfo

    def encode_text(self, texts: list[str]) -> np.ndarray: ...

    def encode_audio(self, waveforms: list[np.ndarray]) -> np.ndarray: ...


class MuQMuLanAudioTextEncoder:
    """MuQ-MuLan evaluation-only reference; never use for M4 output."""

    def __init__(
        self,
        model_id: str = "OpenMuQ/MuQ-MuLan-large",
        *,
        device: str | None = None,
        batch_size: int = 1,
        seed: int = 20260918,
    ) -> None:
        try:
            import torch
            from muq import MuQMuLan
        except ImportError as exc:  # pragma: no cover - environment-dependent
            raise RuntimeError("missing dependencies: pip install muq torch") from exc

        self._torch = torch
        self._device = device or ("cuda" if torch.cuda.is_available() else "cpu")
        self._batch_size = max(1, batch_size)
        self._seed = seed
        self._model = MuQMuLan.from_pretrained(model_id).to(self._device).eval()
        self.info = EncoderInfo(
            key="muq_mulan",
            model_id=model_id,
            dimensions=512,
            sample_rate=24_000,
            deliverable=False,
            license_note="weights CC-BY-NC-4.0 — evaluation only",
        )

    @property
    def device(self) -> str:
        return self._device

    def _numpy(self, features: object) -> np.ndarray:
        tensor = _unwrap_features(features)
        return tensor.detach().cpu().float().numpy()

    def encode_text(self, texts: list[str]) -> np.ndarray:
        outputs: list[np.ndarray] = []
        for start in range(0, len(texts), self._batch_size):
            batch = texts[start : start + self._batch_size]
            with self._torch.inference_mode():
                outputs.append(self._numpy(self._model(texts=batch)))
        return l2_normalize(np.concatenate(outputs, axis=0))

    def encode_audio(self, waveforms: list[np.ndarray]) -> np.ndarray:
        outputs: list[np.ndarray] = []
        self._torch.manual_seed(self._seed)
        for waveform in waveforms:
            batch = self._torch.from_numpy(waveform).unsqueeze(0).to(self._device)
            with self._torch.inference_mode():
                outputs.append(self._numpy(self._model(wavs=batch)))
        return l2_normalize(np.concatenate(outputs, axis=0))


def build_audio_text_encoder(
    key: str,
    *,
    device: str | None = None,
    batch_size: int = 1,
    seed: int = 20260918,
) -> AudioTextEncoder:
    if key == "clap":
        return ClapAudioTextEncoder(device=device, batch_size=batch_size, seed=seed)
    if key == "muq_mulan":
        return MuQMuLanAudioTextEncoder(device=device, batch_size=batch_size, seed=seed)
    raise ValueError(f"unknown encoder: {key!r} (choose clap or muq_mulan)")
