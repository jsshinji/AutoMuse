from __future__ import annotations

from typing import Any

from pydantic import BaseModel, Field


class EffectScoreEntry(BaseModel):
    track_id: str
    effect_mean: float
    explore_bonus: float
    n_track_effective: float
    # Per-layer evidence: how much, from whom, and how much it counted. This is
    # what makes a score checkable by hand.
    layers: list[dict[str, Any]] = Field(default_factory=list)


class EffectScoreDebugResponse(BaseModel):
    """Effect scores with the evidence behind them, for inspection."""

    driver_id: str | None = None
    params: dict[str, Any] = Field(default_factory=dict)
    scores: list[EffectScoreEntry] = Field(default_factory=list)
    # Window totals, grade distribution, how much residualisation moved, and the
    # baseline band statistics it subtracted.
    trace: dict[str, Any] = Field(default_factory=dict)
