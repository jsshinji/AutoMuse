"""The current UI state, folded from events.

The bus keeps one of these so a screen that connects (or reconnects) late gets the
whole picture in one ``state.sync`` event instead of waiting for the next change.
The web client folds events with the same rules (web/src/state.ts).
"""

from __future__ import annotations

from collections import deque
from datetime import timedelta
from typing import Any

from tan_ui.events import Envelope, SourceInfo, parse_iso

# Statuses for which a Fusion level is a measurement worth plotting.
PLOTTABLE_STATUSES = frozenset({"valid", "degraded"})

# Events stamped with wall-clock time in either mode (health is checked against
# the real services; source changes are the service's own). They must not move
# the clock, which in replay runs on the scenario's timeline.
CLOCKLESS_TYPES = frozenset({"system.health", "source.changed", "state.sync", "demo.control"})


class UiState:
    def __init__(self, source: SourceInfo | None = None, fusion_history_sec: float = 1200.0):
        self.source = source or SourceInfo()
        self.fusion_history_sec = fusion_history_sec
        self.clock_ts: str | None = None
        self.tension: dict[str, Any] | None = None
        self.fusion_history: deque[dict[str, Any]] = deque()
        self.decision: dict[str, Any] | None = None
        self.playback: dict[str, Any] | None = None
        self.intervention: dict[str, Any] | None = None
        self.transitions: list[dict[str, Any]] = []
        self.feedback: list[dict[str, Any]] = []
        self.health: dict[str, Any] | None = None
        # Attract loop and recorder status (operator console, REC light).
        self.control: dict[str, Any] | None = None
        self.stage: str = "idle"
        self.caption: str | None = None

    def apply(self, env: Envelope) -> None:
        if env.type not in CLOCKLESS_TYPES:
            self._advance_clock(env.ts)

        match env.type:
            case "tension.snapshot":
                self.tension = env.data
                level = env.data.get("fusion_level")
                if level is not None and env.data.get("measurement_status") in PLOTTABLE_STATUSES:
                    self.fusion_history.append({"ts": env.ts, "level": level})
                self._prune_history()
            case "decision.created":
                self.decision = env.data
            case "playback.state":
                self.playback = env.data
            case "intervention.updated":
                previous = (self.intervention or {}).get("intervention_id")
                current = env.data.get("intervention_id")
                if current and current != previous:
                    self.transitions = []
                self.intervention = env.data
            case "intervention.transition":
                self.transitions.append(env.data)
            case "feedback.sent":
                self.feedback.append(env.data)
                del self.feedback[:-20]
            case "system.health":
                self.health = env.data
            case "demo.control":
                self.control = env.data
            case "demo.stage":
                self.stage = env.data.get("stage", self.stage)
                self.caption = env.data.get("caption")
            case "source.changed":
                self.source = SourceInfo.model_validate(env.data["source"])
            case _:
                pass

    def to_dict(self) -> dict[str, Any]:
        return {
            "source": self.source.model_dump(),
            "clock_ts": self.clock_ts,
            "tension": self.tension,
            "fusion_history": list(self.fusion_history),
            "decision": self.decision,
            "playback": self.playback,
            "intervention": self.intervention,
            "transitions": list(self.transitions),
            "feedback": list(self.feedback),
            "health": self.health,
            "control": self.control,
            "stage": self.stage,
            "caption": self.caption,
        }

    def _advance_clock(self, ts: str) -> None:
        if self.clock_ts is None or parse_iso(ts) >= parse_iso(self.clock_ts):
            self.clock_ts = ts

    def _prune_history(self) -> None:
        if self.clock_ts is None:
            return
        horizon = parse_iso(self.clock_ts) - timedelta(seconds=self.fusion_history_sec)
        while self.fusion_history and parse_iso(self.fusion_history[0]["ts"]) < horizon:
            self.fusion_history.popleft()
