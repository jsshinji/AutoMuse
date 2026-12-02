"""CLAP text and audio encoder used to build the index and serve queries.

All public encoding methods return explicitly L2-normalized vectors.
"""

from __future__ import annotations

import numpy as np

from tan_audio_vdb.embedding.vectors import EncoderInfo, l2_normalize


def _unwrap_features(features: object) -> object:
    """Support tensor, transformers v5 output, and tuple return forms."""

    if hasattr(features, "pooler_output"):
        return features.pooler_output
    if isinstance(features, tuple):
        return features[0]
    return features


class ClapAudioTextEncoder:
    """LAION-CLAP text and audio towers in their shared 512-D space."""

    def __init__(
        self,
        model_id: str = "laion/larger_clap_general",
        *,
        device: str | None = None,
        batch_size: int = 1,
        seed: int = 20260918,
    ) -> None:
        try:
            import torch
            from transformers import ClapModel, ClapProcessor
        except ImportError as exc:  # pragma: no cover - environment-dependent
            raise RuntimeError("missing dependencies: pip install -e '.[text-eval,audio]'") from exc

        self._torch = torch
        self._device = device or ("cuda" if torch.cuda.is_available() else "cpu")
        self._batch_size = max(1, batch_size)
        self._seed = seed
        self._processor = ClapProcessor.from_pretrained(model_id)
        self._model = ClapModel.from_pretrained(model_id).to(self._device).eval()
        projection = getattr(self._model.config, "projection_dim", None)
        self.info = EncoderInfo(
            key="clap",
            model_id=model_id,
            dimensions=int(projection) if projection else 512,
            sample_rate=48_000,
            deliverable=True,
            license_note="code CC0 / HF weights Apache-2.0",
        )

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

    def encode_audio(self, waveforms: list[np.ndarray]) -> np.ndarray:
        outputs: list[np.ndarray] = []
        extractor = self._processor.feature_extractor
        # CLAP's long-audio fusion path samples crops. Fix both RNGs so a rerun
        # over the same ordered manifest produces the same embeddings.
        np.random.seed(self._seed)
        self._torch.manual_seed(self._seed)
        for start in range(0, len(waveforms), self._batch_size):
            batch = waveforms[start : start + self._batch_size]
            inputs = extractor(
                batch,
                sampling_rate=self.info.sample_rate,
                return_tensors="pt",
            )
            inputs = {key: value.to(self._device) for key, value in inputs.items()}
            with self._torch.inference_mode():
                outputs.append(self._numpy(self._model.get_audio_features(**inputs)))
        return l2_normalize(np.concatenate(outputs, axis=0))
