"""The UI event model shared by the live collectors, the replayer and the screens.

See UI/docs/02-architecture.md §3. Live and replay produce the same events; only
``source`` tells them apart.
"""

from __future__ import annotations

from datetime import UTC, datetime
from typing import Any, Literal

from pydantic import BaseModel, Field

EventType = Literal[
    "state.sync",
    "clock.tick",
    "tension.snapshot",
    "decision.created",
    "playback.state",
    "intervention.updated",
    "intervention.transition",
    "feedback.sent",
    "system.health",
    "source.changed",
    "demo.stage",
    "demo.control",
]

# Types a scenario file may contain. The rest are produced by the service itself.
SCENARIO_EVENT_TYPES: frozenset[str] = frozenset(
    {
        "tension.snapshot",
        "decision.created",
        "playback.state",
        "intervention.updated",
        "intervention.transition",
        "feedback.sent",
    }
)

Stage = Literal["idle", "sensing", "deciding", "recommending", "playing", "verifying", "done"]
SourceMode = Literal["live", "replay"]


class SourceInfo(BaseModel):
    mode: SourceMode = "live"
    scenario: str | None = None
    title: str | None = None
    # "recorded" or "composed"; composed scenarios must be labelled on screen.
    origin: Literal["recorded", "composed"] | None = None
    speed: float | None = None
    paused: bool = False
    # The attract loop (03-screens §5): unattended replay of the scenario library.
    attract: bool = False


class Envelope(BaseModel):
    type: EventType
    # Live: wall-clock time. Replay: time on the scenario's own timeline
    # (header.recorded_at + t_ms), so deadlines inside the data stay consistent.
    ts: str
    source: SourceInfo
    data: dict[str, Any] = Field(default_factory=dict)


def utc_now() -> datetime:
    return datetime.now(UTC)


def iso(value: datetime) -> str:
    return value.astimezone(UTC).isoformat(timespec="milliseconds").replace("+00:00", "Z")


def parse_iso(value: str) -> datetime:
    return datetime.fromisoformat(value)
