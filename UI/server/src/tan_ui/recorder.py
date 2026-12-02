"""Writes the live event stream to a scenario file (04-demo-mode §4).

Recording is off until the operator starts it, only runs in live mode, and stops
when the source changes. Identifiers (driver, context and intervention ids) are
replaced with demo values as events arrive, so the raw file never holds them.
The result is a raw recording in ``scenarios/recorded/``: it still needs a human
review before it may be shown (tools/promote_recording.py).
"""

from __future__ import annotations

import json
import logging
from collections.abc import Callable
from datetime import datetime
from pathlib import Path
from typing import Any, ClassVar

from tan_ui.bus import EventBus
from tan_ui.events import SCENARIO_EVENT_TYPES, Envelope, iso, parse_iso, utc_now
from tan_ui.scenario import FORMAT, parse_scenario
from tan_ui.settings import Settings

logger = logging.getLogger(__name__)

DEMO_DRIVER_ID = "driver_demo"


class RecorderError(Exception):
    def __init__(self, status: int, detail: str) -> None:
        super().__init__(detail)
        self.status = status
        self.detail = detail


class Anonymizer:
    """Replaces identifiers with stable demo values, consistently within one file."""

    PREFIX: ClassVar[dict[str, str]] = {
        "context_id": "ctx-demo",
        "intervention_id": "iv-demo",
        "session_id": "session-demo",
    }

    def __init__(self) -> None:
        self._maps: dict[str, dict[str, str]] = {key: {} for key in self.PREFIX}

    def __call__(self, value: Any) -> Any:
        if isinstance(value, dict):
            return {key: self._field(key, item) for key, item in value.items()}
        if isinstance(value, list):
            return [self(item) for item in value]
        return value

    def _field(self, key: str, value: Any) -> Any:
        if key == "driver_id" and value is not None:
            return DEMO_DRIVER_ID
        if key in self.PREFIX and isinstance(value, str) and value:
            mapping = self._maps[key]
            if value not in mapping:
                mapping[value] = f"{self.PREFIX[key]}-{len(mapping) + 1:03d}"
            return mapping[value]
        return self(value)


class Recorder:
    def __init__(
        self,
        bus: EventBus,
        settings: Settings,
        *,
        now: Callable[[], datetime] = utc_now,
    ) -> None:
        self.bus = bus
        self.settings = settings
        self.now = now
        self.directory = settings.recordings_dir
        self.id: str | None = None
        self.started_at: datetime | None = None
        self.last_file: str | None = None
        self.entries = 0
        self._part: Path | None = None
        self._handle: Any = None
        self._last_t = 0
        self._anonymize = Anonymizer()
        bus.add_listener(self.on_event)

    @property
    def active(self) -> bool:
        return self._handle is not None

    def status(self) -> dict[str, Any]:
        return {
            "allowed": self.settings.recording_allowed,
            "active": self.active,
            "id": self.id if self.active else None,
            "started_at": iso(self.started_at) if self.active and self.started_at else None,
            "entries": self.entries if self.active else 0,
            "max_sec": self.settings.recording_max_sec,
            "last_file": self.last_file,
        }

    # --- control -------------------------------------------------------------

    def start(self) -> dict[str, Any]:
        if not self.settings.recording_allowed:
            raise RecorderError(403, "recording_disabled")
        if self.bus.state.source.mode != "live":
            raise RecorderError(409, "replay_mode")
        if self.active:
            raise RecorderError(409, "already_recording")
        started = self.now()
        self.directory.mkdir(parents=True, exist_ok=True)
        self.id = f"rec_{started:%Y%m%d_%H%M%S}"
        self.started_at = started
        self.entries = 0
        self._last_t = 0
        self._anonymize = Anonymizer()
        self._part = self.directory / f"{self.id}.jsonl.part"
        self._handle = self._part.open("w", encoding="utf-8")
        self._seed()
        logger.info("recording started: %s", self.id)
        return self.status()

    def stop(self) -> dict[str, Any] | None:
        """Finish the file. Returns the header written, or None if not recording."""
        if not self.active or self.started_at is None or self._part is None:
            return None
        self._handle.close()
        self._handle = None
        duration = max(self._last_t, self._ms(self.now()))
        header = {
            "kind": "header",
            "format": FORMAT,
            "id": self.id,
            "title": f"録画 {self.started_at:%Y-%m-%d %H:%M}",
            "origin": "recorded",
            "recorded_at": iso(self.started_at),
            "duration_ms": duration,
            "default_speed": 4.0,
            "notes": "UI recorder (raw). Review before use: 04-demo-mode §4.",
        }
        body = self._part.read_text(encoding="utf-8")
        final = self.directory / f"{self.id}.jsonl"
        final.write_text(json.dumps(header, ensure_ascii=False) + "\n" + body, encoding="utf-8")
        self._part.unlink()
        # A file that does not load is a bug here, not something to find on site.
        parse_scenario(final.read_text(encoding="utf-8"), name=final.name)
        self.last_file = final.name
        logger.info("recording saved: %s (%d entries)", final.name, self.entries)
        return header

    def over_limit(self) -> bool:
        if not self.active or self.started_at is None:
            return False
        return (self.now() - self.started_at).total_seconds() >= self.settings.recording_max_sec

    # --- events --------------------------------------------------------------

    def on_event(self, env: Envelope) -> None:
        if not self.active or env.source.mode != "live":
            return
        if env.type == "demo.stage":
            self._write(
                {
                    "kind": "marker",
                    "t_ms": self._t(env.ts),
                    "stage": env.data.get("stage", "idle"),
                    "caption": env.data.get("caption"),
                }
            )
        elif env.type in SCENARIO_EVENT_TYPES:
            self._write(
                {
                    "kind": "event",
                    "t_ms": self._t(env.ts),
                    "type": env.type,
                    "data": self._anonymize(env.data),
                }
            )

    def _seed(self) -> None:
        """Start the file with the current picture, so it replays on its own."""
        state = self.bus.state
        self._write({"kind": "marker", "t_ms": 0, "stage": state.stage, "caption": None})
        for type_, data in (
            ("tension.snapshot", state.tension),
            ("decision.created", state.decision),
            ("playback.state", state.playback),
            ("intervention.updated", state.intervention),
        ):
            if data:
                self._write(
                    {"kind": "event", "t_ms": 0, "type": type_, "data": self._anonymize(data)}
                )
        for row in state.transitions:
            self._write(
                {
                    "kind": "event",
                    "t_ms": 0,
                    "type": "intervention.transition",
                    "data": self._anonymize(row),
                }
            )

    def _t(self, ts: str) -> int:
        # Never backwards: scenario entries must be time-ordered.
        self._last_t = max(self._last_t, self._ms(parse_iso(ts)))
        return self._last_t

    def _ms(self, when: datetime) -> int:
        assert self.started_at is not None
        return max(0, round((when - self.started_at).total_seconds() * 1000))

    def _write(self, entry: dict[str, Any]) -> None:
        self._handle.write(json.dumps(entry, ensure_ascii=False) + "\n")
        self._handle.flush()
        self.entries += 1
