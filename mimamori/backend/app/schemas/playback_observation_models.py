from __future__ import annotations

from typing import Any, Literal

from pydantic import BaseModel, Field


ObservationActionResult = Literal["accepted", "ignored", "disabled"]

# What the client is allowed to report. Everything else is inferred from
# polling; in particular a client may not declare a grade or a "completed" end.
ClientEndReason = Literal["user_skip", "stopped"]


class PlaybackObservationStartRequest(BaseModel):
    """Announce that the system, not the driver, started this track.

    Without this the next track change is indistinguishable from the driver
    pressing next, and the outgoing track would be charged with a skip.
    """

    track_id: str = Field(min_length=1)


class PlaybackObservationStopRequest(BaseModel):
    end_reason: ClientEndReason = "user_skip"
    position_ms: int | None = Field(default=None, ge=0)


class PlaybackObservationActionResponse(BaseModel):
    result: ObservationActionResult
    message: str


class PlaybackObservationStatusResponse(BaseModel):
    """``enabled`` is the configuration; ``running`` is the fact.

    They diverge on a standby instance: observation is switched on, but another
    process holds the owner lease so no loop runs here. Reporting that as
    ``enabled: false`` would make a healthy standby look misconfigured.
    """

    enabled: bool
    running: bool = False
    # Owner lease state, or None when the lease is not in play (observation
    # disabled). ``held`` false with ``enabled`` true means standby.
    owner: dict[str, Any] | None = None
    last_tick_at_utc: str | None = None
    last_error: str | None = None
    buffered_samples: int = 0
    poll_interval_sec: float | None = None
    forwarding_enabled: bool = False
    # pending = still retryable, exhausted = given up on after max attempts.
    forward_backlog: dict[str, int] = Field(default_factory=dict)
    counters: dict[str, int] = Field(default_factory=dict)
    active_session: dict[str, Any] | None = None


class PlaybackObservationSessionResponse(BaseModel):
    result: Literal["found", "not_found"]
    session: dict[str, Any] | None = None


class PlaybackObservationRecentResponse(BaseModel):
    driver_id: str | None = None
    outcomes: list[dict[str, Any]] = Field(default_factory=list)
    # Grade counts plus the unknown-reason breakdown, which is what the Phase 1
    # acceptance criteria are read from.
    grade_distribution: list[dict[str, Any]] = Field(default_factory=list)
