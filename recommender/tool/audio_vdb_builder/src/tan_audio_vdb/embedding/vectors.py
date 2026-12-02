"""Encoder identity and vector normalization shared by all encoders."""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np


@dataclass(frozen=True, slots=True)
class EncoderInfo:
    """Identity of an encoder, written into reports for reproducibility."""

    key: str
    model_id: str
    dimensions: int
    sample_rate: int
    deliverable: bool
    license_note: str


def l2_normalize(matrix: np.ndarray) -> np.ndarray:
    """L2-normalize each row. Zero rows stay zero instead of becoming NaN."""
    norms = np.linalg.norm(matrix, axis=1, keepdims=True)
    # A zero norm would give 0/0 -> NaN, which silently poisons every later
    # similarity computation.
    safe = np.where(norms == 0.0, 1.0, norms)
    return matrix / safe
