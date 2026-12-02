"""Fake TAN_tension + mimamori for checking the live path without sensors.

    uv run python tools/fake_upstreams.py --port 18099 [--scale 2] [--loop]

Then start the BFF against it:

    $env:UI_TENSION_BASE_URL="http://127.0.0.1:18099"
    $env:UI_MIMAMORI_BASE_URL="http://127.0.0.1:18099"
    uv run python -m tan_ui

It answers the read-only endpoints the BFF polls, in the shapes the real
services use (including mimamori's ``str(datetime)`` transition timestamps), and
plays one intervention story on the wall clock: tension rises, a decision
arrives, the loop switches track once, then reaches and holds the target band.
Everything it returns is invented. It is a development aid, not a scenario:
nothing here may be shown as a real recording. Write endpoints answer 503.
"""

from __future__ import annotations

import argparse
import random
import time
from datetime import UTC, datetime, timedelta
from itertools import pairwise
from typing import Any

import uvicorn
from fastapi import FastAPI, HTTPException, Request

PREFIX = "/poc/music"
STORY_SEC = 330.0

TRACKS = [
    {
        "track_id": "spotify:track:fake0001",
        "title": "Slow Harbor",
        "artist": "Demo Artist A",
        "why": "ゆったりしたテンポで、気持ちを落ち着けます",
    },
    {
        "track_id": "spotify:track:fake0002",
        "title": "Quiet Lights",
        "artist": "Demo Artist B",
        "why": "やわらかい音色と穏やかな歌声",
    },
    {
        "track_id": "spotify:track:fake0003",
        "title": "Evening Window",
        "artist": "Demo Artist C",
        "why": "なじみのあるジャンルで、ゆるやかに",
    },
]

# (story second, fusion level the story drifts towards)
FUSION_PATH = [(0, 4.2), (30, 4.0), (120, 3.2), (150, 2.6), (210, 1.7), (330, 1.5)]


def mimamori_str(value: datetime) -> str:
    """How mimamori serialises transition times: str(datetime) with Z."""
    return str(value).replace("+00:00", "Z")


def iso(value: datetime) -> str:
    return value.isoformat().replace("+00:00", "Z")


class Story:
    def __init__(self, scale: float, loop: bool) -> None:
        self.scale = scale
        self.loop = loop
        self.t0 = time.monotonic()
        self.wall0 = datetime.now(UTC)
        self.sequence = 0
        self.round = 0
        self.rng = random.Random(7)

    def now(self) -> tuple[float, datetime]:
        """Story seconds since this round began, and the wall-clock time."""
        elapsed = (time.monotonic() - self.t0) * self.scale
        if self.loop and elapsed >= STORY_SEC + 30:
            self.t0 = time.monotonic()
            self.wall0 = datetime.now(UTC)
            self.round += 1
            elapsed = 0.0
        return elapsed, datetime.now(UTC)

    def at(self, story_sec: float) -> datetime:
        return self.wall0 + timedelta(seconds=story_sec / self.scale)

    def fusion(self, s: float) -> float:
        for (t1, v1), (t2, v2) in pairwise(FUSION_PATH):
            if t1 <= s < t2:
                return v1 + (v2 - v1) * (s - t1) / (t2 - t1)
        return FUSION_PATH[-1][1]

    @property
    def context_id(self) -> str:
        return f"ctx-fake-{self.wall0:%Y%m%d-%H%M%S}"

    @property
    def intervention_id(self) -> str:
        return f"00000000-0000-4000-8000-{self.round:012d}"


def create_app(story: Story) -> FastAPI:
    app = FastAPI(title="fake upstreams (TAN_tension + mimamori)")

    @app.get("/healthz")
    async def healthz() -> dict[str, str]:
        return {"status": "ok"}

    # --- TAN_tension -------------------------------------------------------------

    @app.get("/api/v1/driver-state/latest")
    async def driver_state() -> dict[str, Any]:
        s, _ = story.now()
        story.sequence += 1
        level = max(1, min(5, round(story.fusion(s) + story.rng.uniform(-0.6, 0.6))))
        au = max(1, min(5, level + story.rng.choice([-1, 0, 0, 1])))
        rri = max(1, min(5, level + story.rng.choice([-1, 0, 0])))
        return {
            "schema_version": "1.0",
            "session_id": "fake-session",
            "sequence": story.sequence,
            "mode": "realtime",
            "is_live": True,
            "running": True,
            "measurement_status": "valid",
            "freshness": {"age_sec": 0.4, "stale_after_sec": 15},
            "measurement": {
                "au": {"level": au},
                "rri": {"field": "tensionace", "value": 1.0 + rri * 0.3, "level": rri},
                "fusion": {"level": level},
            },
            "quality": {"au": {"valid": True, "confidence": 0.9}, "reasons": []},
        }

    # --- mimamori (read-only) ----------------------------------------------------

    @app.get(f"{PREFIX}/decision/latest")
    async def decision_latest() -> dict[str, Any]:
        s, _ = story.now()
        if s < 30:
            raise HTTPException(status_code=404, detail="No decision response is available yet.")
        return {
            "context_id": story.context_id,
            "decision": {
                "target_effect": "calm_down",
                "reason": ["stress or anxiety elevated"],
                "confidence": 0.78,
            },
            "music_strategy": {
                "tempo_bpm_range": [60, 85],
                "energy_level": "low",
                "valence": "positive",
                "genre_bias": ["jazz", "lofi"],
                "avoid": ["hard_metal"],
            },
            "recommendations": TRACKS,
            "playback_action": {
                "action": "play",
                "autoplay": True,
                "track_id": TRACKS[0]["track_id"],
            },
            "degraded": False,
            "trace": {
                "rule_hits": ["strategy:hybrid", "candidate_source:lyrics"],
                "tool_calls": [],
            },
        }

    def summary(s: float) -> dict[str, Any]:
        attempt = 1 if s < 120 else 2
        state = "playing" if s < 210 else "verifying" if s < 270 else "completed"
        recent = [story.fusion(max(30.0, s - k)) for k in range(0, 30, 5)]
        return {
            "intervention_id": story.intervention_id,
            "driver_id": "driver_001",
            "state": state,
            "target_effect": "calm_down",
            "target_low": 1.0,
            "target_high": 2.0,
            "attempt_no": attempt,
            "max_attempts": 3,
            "candidates_remaining": 3 - attempt,
            "baseline_fusion_mean": 4.0,
            "current_fusion_mean": round(sum(recent) / len(recent), 2) if s >= 90 else None,
            "current_distance": round(max(0.0, story.fusion(s) - 2.0), 2),
            "started_at_utc": iso(story.at(30)),
            "deadline_at_utc": iso(story.at(30 + 900)),
            "end_reason": "target_achieved" if state == "completed" else None,
        }

    @app.get(f"{PREFIX}/intervention/active")
    async def intervention_active() -> dict[str, Any]:
        s, _ = story.now()
        base = {"enabled": True, "driver_id": "driver_001", "shadow": False}
        if s < 30 or s >= 270:
            return {**base, "active": False, "intervention": None}
        return {**base, "active": True, "intervention": summary(s)}

    @app.get(f"{PREFIX}/intervention/{{intervention_id}}/transitions")
    async def transitions(intervention_id: str) -> dict[str, Any]:
        s, _ = story.now()
        if intervention_id != story.intervention_id:
            return {"result": "not_found", "transitions": []}
        rows = [
            (30, "trigger", "idle", "selecting", "session_opened", None, None, 1),
            (
                31,
                "candidate_available",
                "selecting",
                "playing",
                "start_playback",
                None,
                "start_playback",
                1,
            ),
            (120, "evaluation", "playing", "playing", "plateau", "plateau", "switch_track", 2),
            (150, "evaluation", "playing", "playing", "improving", "improving", "none", 2),
            (
                210,
                "evaluation",
                "playing",
                "verifying",
                "entered_target_band",
                "achieved",
                "none",
                2,
            ),
            (240, "evaluation", "verifying", "verifying", "holding_target", "achieved", "none", 2),
            (270, "evaluation", "verifying", "completed", "target_held", "achieved", "none", 2),
        ]
        out = []
        for i, (at, event, frm, to, reason, result, action, attempt) in enumerate(rows):
            if s < at:
                break
            out.append(
                {
                    "id": i + 1,
                    "event_type": event,
                    "from_state": frm,
                    "to_state": to,
                    "reason": reason,
                    "suggested_action": action,
                    "evaluation_result": result,
                    "current_distance": round(max(0.0, story.fusion(at) - 2.0), 2),
                    "attempt_no": attempt,
                    "fusion_window_json": [round(story.fusion(at), 2)] * 6,
                    "occurred_at_utc": mimamori_str(story.at(at)),
                }
            )
        return {"result": "found", "intervention_id": intervention_id, "transitions": out}

    @app.get(f"{PREFIX}/playback/observation/status")
    async def observation_status() -> dict[str, Any]:
        return {"enabled": True, "running": True}

    @app.get(f"{PREFIX}/player/token")
    async def token() -> None:
        raise HTTPException(status_code=404, detail="fake upstream: no Spotify login")

    @app.get(f"{PREFIX}/player/config")
    async def player_config() -> dict[str, Any]:
        return {"auto_observation_enabled": False}

    @app.api_route(f"{PREFIX}/{{path:path}}", methods=["POST"])
    async def refuse_writes(request: Request) -> None:
        raise HTTPException(
            status_code=503, detail=f"fake upstream is read-only: {request.url.path}"
        )

    return app


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--port", type=int, default=18099)
    parser.add_argument("--scale", type=float, default=1.0, help="story speed (2 = twice as fast)")
    parser.add_argument("--loop", action="store_true", help="start the story again after it ends")
    args = parser.parse_args()
    uvicorn.run(create_app(Story(args.scale, args.loop)), host="127.0.0.1", port=args.port)


if __name__ == "__main__":
    main()
