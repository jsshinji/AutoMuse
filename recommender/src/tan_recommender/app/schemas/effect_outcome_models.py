from __future__ import annotations

from typing import Any

from pydantic import BaseModel, Field


class EffectOutcomeDebugResponse(BaseModel):
    """Observation-period visibility for the effect-scoring ledger.

    Phase 2 stores outcomes without using them for ranking, so this is how the
    accumulating data gets watched. ``baseline_band_stats`` is the statistic that
    residualisation will subtract in Phase 3, surfaced early so the bias it is
    meant to remove can be seen before anything depends on it.
    """

    driver_id: str | None = None
    total_events: int = 0
    events: list[dict[str, Any]] = Field(default_factory=list)
    grade_distribution: list[dict[str, Any]] = Field(default_factory=list)
    baseline_band_stats: list[dict[str, Any]] = Field(default_factory=list)
