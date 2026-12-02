"""CLAP text tower used to embed audio-retrieval queries.

Text path of ``tool/audio_vdb_builder/src/tan_audio_vdb/embedding/audio_encoders.py``
(copied at TAN_audio_VDBBuilder@8237e1d). The builder is a separate uv project, so
the code is duplicated rather than imported. Query vectors must share the space of
the audio vectors that builder wrote, so keep tokenization, feature extraction and
normalization in sync with it whenever the model or preprocessing changes there.
"""

from __future__ import annotations

import numpy as np


def _unwrap_features(features: object) -> object:
    """Support tensor, transformers v5 output, and tuple return forms."""

    if hasattr(features, "pooler_output"):
        return features.pooler_output
    if isinstance(features, tuple):
        return features[0]
    return features


def l2_normalize(matrix: np.ndarray) -> np.ndarray:
    """L2-normalize each row. Zero rows stay zero instead of becoming NaN."""
    norms = np.linalg.norm(matrix, axis=1, keepdims=True)
    safe = np.where(norms == 0.0, 1.0, norms)
    return matrix / safe


class ClapTextEncoder:
    """LAION-CLAP text tower in the 512-D space shared with the audio tower."""

    def __init__(
        self,
        model_id: str = "laion/larger_clap_general",
        *,
        device: str | None = None,
        batch_size: int = 1,
    ) -> None:
        try:
            import torch
            from transformers import ClapModel, ClapProcessor
        except ImportError as exc:  # pragma: no cover - environment-dependent
            raise RuntimeError("missing dependencies: uv sync --extra clap") from exc

        self._torch = torch
        self._device = device or ("cuda" if torch.cuda.is_available() else "cpu")
        self._batch_size = max(1, batch_size)
        self._processor = ClapProcessor.from_pretrained(model_id)
        self._model = ClapModel.from_pretrained(model_id).to(self._device).eval()
        projection = getattr(self._model.config, "projection_dim", None)
        self.dimensions = int(projection) if projection else 512

    @property
    def device(self) -> str:
        return self._device

    def _numpy(self, features: object) -> np.ndarray:
        tensor = _unwrap_features(features)
        return tensor.detach().cpu().float().numpy()

    def encode_text(self, texts: list[str]) -> np.ndarray:
        outputs: list[np.ndarray] = []
        tokenizer = self._processor.tokenizer
        for start in range(0, len(texts), self._batch_size):
            batch = texts[start : start + self._batch_size]
            inputs = tokenizer(batch, padding=True, truncation=True, return_tensors="pt")
            inputs = {key: value.to(self._device) for key, value in inputs.items()}
            with self._torch.inference_mode():
                outputs.append(self._numpy(self._model.get_text_features(**inputs)))
        return l2_normalize(np.concatenate(outputs, axis=0))
