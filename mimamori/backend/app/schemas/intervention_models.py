from __future__ import annotations

from typing import Any, Literal

from pydantic import BaseModel, Field


class InterventionSummary(BaseModel):
    """The parts of a session an outside caller may act on.

    Deliberately excludes the raw Fusion window: this endpoint is polled by the
    tension bridge and by dashboards, and biometric samples have no business
    being handed out for a "is a session running" check.
    """

    intervention_id: str
    driver_id: str
    state: str
    target_effect: str | None = None
    target_low: float | None = None
    target_high: float | None = None
    target_rule_version: str
    attempt_no: int
    max_attempts: int
    candidates_remaining: int
    baseline_fusion_mean: float | None = None
    current_fusion_mean: float | None = None
    current_distance: float | None = None
    consecutive_unknown: int = 0
    verify_rebounds: int = 0
    started_at_utc: str
    deadline_at_utc: str
    last_evaluated_at_utc: str | None = None
    end_reason: str | None = None


class InterventionActiveResponse(BaseModel):
    """Answer to "is this driver mid-intervention right now".

    ``enabled: false`` means the loop is switched off, which is different from
    "on, but nothing running". The tension bridge treats only ``active: true``
    as a reason to hold back a trigger, and must fall through to posting the
    decision in every other case -- including when this endpoint fails.
    """

    enabled: bool = False
    active: bool = False
    driver_id: str | None = None
    intervention: InterventionSummary | None = None
    # Phase A records what it would do without doing it. Callers should not
    # infer that playback is being controlled.
    shadow: bool = True


class InterventionTransitionsResponse(BaseModel):
    result: Literal["found", "not_found", "disabled"] = "found"
    intervention_id: str | None = None
    transitions: list[dict[str, Any]] = Field(default_factory=list)


class InterventionMetricsResponse(BaseModel):
    """Operational counts for Phase D calibration.

    Two sources, deliberately kept apart. ``runtime`` is this process since it
    took the owner lease, so it resets on restart and on failover. ``history``
    is aggregated from the audit trail, so it describes the deployment.
    """

    enabled: bool = False
    shadow: bool = True
    window_hours: int = 24
    runtime: dict[str, Any] = Field(default_factory=dict)
    history: dict[str, Any] = Field(default_factory=dict)
