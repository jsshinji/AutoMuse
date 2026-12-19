"""Player controller and presets, against a fake mimamori.

The fake records every request so the tests check what would reach mimamori,
in the shapes its contracts define.
"""

from __future__ import annotations

import asyncio
import json
from pathlib import Path
from typing import Any

import httpx
import jsonschema
import pytest

from tan_ui.actions import ActionError, PlayerController, auto_action, nearest_checkpoint
from tan_ui.bus import EventBus
from tan_ui.events import SourceInfo
from tan_ui.presets import PRESETS, build_decision_request
from tan_ui.settings import Settings

CONTRACTS = Path(__file__).resolve().parents[3] / "mimamori" / "docs" / "contracts"
PREFIX = "/poc/music"
TRACKS = ["spotify:track:a", "spotify:track:b", "spotify:track:c"]


def decision_body(context_id: str = "ctx-1", *, autoplay: bool = True) -> dict[str, Any]:
    return {
        "context_id": context_id,
        "decision": {"target_effect": "calm_down", "reason": ["r"], "confidence": 0.7},
        "music_strategy": {
            "tempo_bpm_range": [60, 85],
            "energy_level": "low",
            "valence": "positive",
        },
        "recommendations": [
            {"track_id": t, "title": t[-1].upper(), "artist": "x", "why": "w"} for t in TRACKS
        ],
        "playback_action": {
            "action": "play" if autoplay else "none",
            "autoplay": autoplay,
            "track_id": TRACKS[0],
        },
        "degraded": False,
        "trace": {"rule_hits": [], "tool_calls": []},
    }


class FakeMimamori:
    def __init__(self) -> None:
        self.requests: list[tuple[str, str, Any]] = []
        self.token_status = 200
        self.auto_observation = False
        self.execute_result = "ok"

    def calls(self, path: str) -> list[Any]:
        return [body for method, p, body in self.requests if p == PREFIX + path]

    def __call__(self, request: httpx.Request) -> httpx.Response:
        body = json.loads(request.content) if request.content else None
        path = request.url.path
        self.requests.append((request.method, path, body))
        match path.removeprefix(PREFIX):
            case "/player/token":
                if self.token_status != 200:
                    return httpx.Response(self.token_status, json={"detail": "x"})
                return httpx.Response(
                    200,
                    json={
                        "available": True,
                        "access_token": "tok",
                        "expires_in": 3600,
                        "source": "oauth",
                    },
                )
            case "/player/config":
                return httpx.Response(200, json={"auto_observation_enabled": self.auto_observation})
            case "/playback/execute":
                return httpx.Response(
                    200,
                    json={
                        "context_id": body["context_id"],
                        "result": self.execute_result,
                        "provider_status": "success",
                        "track_id": body.get("track_id"),
                        "latency_ms": 5,
                    },
                )
            case "/playback/observation/stop":
                return httpx.Response(200, json={"result": "accepted", "message": "ok"})
            case "/observation/ingest":
                return httpx.Response(
                    200,
                    json={
                        "context_id": body["context_id"],
                        "observe_at_sec": body["observe_at_sec"],
                        "result": "accepted",
                        "stored_at_utc": "2026-12-02T00:00:00Z",
                    },
                )
            case "/decision":
                return httpx.Response(200, json=decision_body(body["context_id"]))
        return httpx.Response(404)


class ManualSleep:
    """Sleeps that only finish when the test releases them."""

    def __init__(self) -> None:
        self.waiting: list[tuple[float, asyncio.Future[None]]] = []

    async def __call__(self, seconds: float) -> None:
        future: asyncio.Future[None] = asyncio.get_running_loop().create_future()
        self.waiting.append((seconds, future))
        await future

    async def release(self) -> float:
        for _ in range(20):
            # A superseded timer's task was cancelled, and its sleep with it.
            self.waiting = [(s, f) for s, f in self.waiting if not f.done()]
            if self.waiting:
                break
            await asyncio.sleep(0)
        seconds, future = self.waiting.pop(0)
        future.set_result(None)
        for _ in range(20):
            await asyncio.sleep(0)
        return seconds


def make(fake: FakeMimamori, sleep: ManualSleep | None = None) -> tuple[EventBus, PlayerController]:
    bus = EventBus()
    bus.reset(SourceInfo(mode="live"))
    client = httpx.AsyncClient(base_url="http://mimamori", transport=httpx.MockTransport(fake))
    controller = PlayerController(bus, Settings(), client, sleep=sleep or ManualSleep())
    return bus, controller


def connect(controller: PlayerController, **playback: Any) -> None:
    controller.report({"device_id": "dev-1", "ready": True, **playback})


def with_decision(bus: EventBus) -> None:
    from tan_ui.live import map_decision

    bus.publish("decision.created", map_decision(decision_body()))


# --- small rules --------------------------------------------------------------------


def test_nearest_checkpoint() -> None:
    assert nearest_checkpoint(None) == 30
    assert nearest_checkpoint(74_000) == 30
    assert nearest_checkpoint(75_000) == 120


def test_auto_action_mirrors_the_player_page() -> None:
    playing = {"track_id": "t", "is_playing": True, "position_ms": 31_000}
    assert auto_action(playing, "t") == ("accept", True, 31_000)
    assert auto_action({**playing, "is_playing": False}, "t")[0] == "skip"
    assert auto_action(playing, "other")[0] == "manual_change"
    assert auto_action(None, "t") == ("skip", False, 0)


# --- presets ------------------------------------------------------------------------------


@pytest.mark.parametrize("preset_id", list(PRESETS))
def test_preset_requests_match_the_mimamori_contract(preset_id: str) -> None:
    schema = json.loads((CONTRACTS / "music_decision_request.schema.json").read_text("utf-8"))
    request = build_decision_request(PRESETS[preset_id], driver_id="driver_001")
    jsonschema.validate(request, schema)
    assert request["trigger_source"] == "operator"


def test_preset_event_types_match_the_mock_screen() -> None:
    types = {
        pid: build_decision_request(p, driver_id="d")["event_type"] for pid, p in PRESETS.items()
    }
    assert types == {
        "stress_high_calm_down": "stress_high",
        "fatigue_high_refresh_up": "fatigue_high",
        "continuous_drive_long_refresh_up": "continuous_drive_long",
        "unsafe_scene_recommend_only": "unsafe_scene",
    }


async def test_trigger_publishes_the_decision_and_autoplays() -> None:
    fake = FakeMimamori()
    bus, controller = make(fake)
    connect(controller)
    result = await controller.trigger("stress_high_calm_down")
    assert result["autoplay"] is True
    assert bus.state.decision["preset"] == "stress_high_calm_down"
    assert bus.state.decision["event_type"] == "stress_high"
    (play,) = fake.calls("/playback/execute")
    assert play["action"] == "play"
    assert play["device_id"] == "dev-1"
    assert play["track_id"] == TRACKS[0]
    assert play["context_id"] == result["context_id"]
    await controller.aclose()


async def test_trigger_without_a_player_only_decides() -> None:
    fake = FakeMimamori()
    bus, controller = make(fake)
    result = await controller.trigger("stress_high_calm_down")
    assert result["player_connected"] is False
    assert bus.state.decision is not None
    assert fake.calls("/playback/execute") == []
    await controller.aclose()


async def test_unknown_preset_is_404() -> None:
    _, controller = make(FakeMimamori())
    with pytest.raises(ActionError) as info:
        await controller.trigger("nope")
    assert info.value.status == 404
    await controller.aclose()


# --- autoplay ----------------------------------------------------------------------------


async def test_stale_or_recommend_only_decisions_do_not_play() -> None:
    fake = FakeMimamori()
    _, controller = make(fake)
    connect(controller)
    from tan_ui.live import map_decision

    await controller.on_decision(map_decision(decision_body("old")), False)
    await controller.on_decision(map_decision(decision_body("ro", autoplay=False)), True)
    assert fake.calls("/playback/execute") == []
    await controller.on_decision(map_decision(decision_body("new")), True)
    assert len(fake.calls("/playback/execute")) == 1
    await controller.aclose()


# --- playback and feedback -------------------------------------------------------------------


async def test_reports_become_playback_events_and_player_health() -> None:
    bus, controller = make(FakeMimamori())
    assert controller.player_health()["player"]["status"] == "off"
    connect(
        controller,
        track_id=TRACKS[1],
        title="B",
        is_playing=True,
        position_ms=5000,
        duration_ms=200_000,
    )
    assert controller.player_health()["player"]["status"] == "ok"
    assert bus.state.playback["track_id"] == TRACKS[1]
    assert bus.state.playback["is_playing"] is True
    controller.report({"device_id": None, "ready": False})
    assert controller.device_id is None
    assert controller.player_health()["player"]["status"] == "off"
    await controller.aclose()


async def test_next_reports_the_skip_then_plays_the_following_track() -> None:
    fake = FakeMimamori()
    bus, controller = make(fake)
    with_decision(bus)
    connect(controller, track_id=TRACKS[2], is_playing=True, position_ms=40_000)
    await controller.step(1)
    assert fake.calls("/playback/observation/stop") == [
        {"end_reason": "user_skip", "position_ms": 40_000}
    ]
    assert fake.calls("/playback/execute")[-1]["track_id"] == TRACKS[0]  # wraps around
    await controller.step(-1)
    assert len(fake.calls("/playback/observation/stop")) == 1  # back is not a skip
    await controller.aclose()


async def test_skip_feedback_is_recorded_then_moves_on() -> None:
    fake = FakeMimamori()
    bus, controller = make(fake)
    with_decision(bus)
    connect(controller, track_id=TRACKS[0], is_playing=True, position_ms=80_000)
    outcome = await controller.feedback("skip")
    (ingest,) = fake.calls("/observation/ingest")
    assert ingest["user_action"] == "skip"
    assert ingest["observe_at_sec"] == 120
    assert ingest["source"] == "manual"
    assert ingest["playback_snapshot"] == {
        "is_playing": True,
        "track_id": TRACKS[0],
        "position_ms": 80_000,
    }
    assert outcome["next"] == "ok"
    assert fake.calls("/playback/execute")[-1]["track_id"] == TRACKS[1]
    assert bus.state.feedback[-1]["kind"] == "skip"
    await controller.aclose()


async def test_commands_need_a_connected_player() -> None:
    bus, controller = make(FakeMimamori())
    with_decision(bus)
    with pytest.raises(ActionError) as info:
        await controller.play()
    assert info.value.status == 409
    assert info.value.detail == "player_not_connected"
    await controller.aclose()


async def test_failed_playback_is_reported() -> None:
    fake = FakeMimamori()
    fake.execute_result = "failed"
    bus, controller = make(fake)
    with_decision(bus)
    connect(controller)
    with pytest.raises(ActionError) as info:
        await controller.play()
    assert info.value.status == 502
    await controller.aclose()


async def test_nothing_is_sent_in_replay() -> None:
    fake = FakeMimamori()
    bus, controller = make(fake)
    connect(controller)
    bus.reset(SourceInfo(mode="replay", scenario="s"))
    for action in (
        controller.play(),
        controller.feedback("accept"),
        controller.trigger("stress_high_calm_down"),
    ):
        with pytest.raises(ActionError) as info:
            await action
        assert info.value.detail == "replay_mode"
    # The cockpit's own reports are still taken, but not shown over the scenario.
    connect(controller, track_id="spotify:track:z", is_playing=True)
    assert bus.state.playback is None
    assert fake.requests == []
    await controller.aclose()


async def test_token_errors_are_mapped() -> None:
    fake = FakeMimamori()
    _, controller = make(fake)
    assert (await controller.token())["access_token"] == "tok"
    fake.token_status = 404
    with pytest.raises(ActionError) as info:
        await controller.token()
    assert (info.value.status, info.value.detail) == (404, "spotify_not_logged_in")
    fake.token_status = 409
    with pytest.raises(ActionError) as info:
        await controller.token()
    assert info.value.status == 409
    await controller.aclose()


# --- automatic observation -------------------------------------------------------------------


async def test_auto_observation_at_30_and_120_seconds() -> None:
    fake = FakeMimamori()
    fake.auto_observation = True
    sleep = ManualSleep()
    bus, controller = make(fake, sleep)
    with_decision(bus)
    connect(controller, track_id=TRACKS[0], is_playing=True, position_ms=0)
    await controller.play()
    assert await sleep.release() == 30
    connect(controller, track_id=TRACKS[0], is_playing=True, position_ms=30_000)
    assert await sleep.release() == 90
    rows = fake.calls("/observation/ingest")
    assert [(r["observe_at_sec"], r["user_action"], r["source"]) for r in rows] == [
        (30, "accept", "auto"),
        (120, "accept", "auto"),
    ]
    await controller.aclose()


async def test_driver_answer_wins_and_a_new_play_supersedes() -> None:
    fake = FakeMimamori()
    fake.auto_observation = True
    sleep = ManualSleep()
    bus, controller = make(fake, sleep)
    with_decision(bus)
    connect(controller, track_id=TRACKS[0], is_playing=True, position_ms=10_000)
    await controller.play()
    await controller.feedback("accept")  # answers checkpoint 30
    await sleep.release()
    assert [r["source"] for r in fake.calls("/observation/ingest")] == ["manual"]
    await controller.play(TRACKS[1])  # cancels the first play's timers
    assert await sleep.release() == 30  # the new play's first checkpoint
    auto = [r for r in fake.calls("/observation/ingest") if r["source"] == "auto"]
    assert [(r["observe_at_sec"], r["playback_snapshot"]["track_id"]) for r in auto] == [
        (30, TRACKS[1])
    ]
    await controller.aclose()
