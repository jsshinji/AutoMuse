"""M4: recorder, attract loop, playlists and promotion of recordings."""

from __future__ import annotations

import asyncio
import json
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any

import httpx
import pytest
from conftest import FakeClock, header, tiny_rows, write_rows
from fastapi.testclient import TestClient

from tan_ui.app import create_app
from tan_ui.bus import EventBus
from tan_ui.demo import DemoController
from tan_ui.events import SourceInfo, iso
from tan_ui.promote import cut, review_notes
from tan_ui.recorder import Recorder, RecorderError
from tan_ui.replay import ReplaySource
from tan_ui.scenario import load_scenario, parse_scenario
from tan_ui.settings import Settings
from tan_ui.sources import SourceManager

T0 = datetime(2026, 12, 2, 5, 0, 0, tzinfo=UTC)


class StepClock:
    """Wall clock for the recorder, moved by hand."""

    def __init__(self) -> None:
        self.now = T0

    def __call__(self) -> datetime:
        return self.now

    def advance(self, seconds: float) -> str:
        self.now += timedelta(seconds=seconds)
        return iso(self.now)


def settings_for(scenarios_dir: Path, **overrides: Any) -> Settings:
    base: dict[str, Any] = {
        "scenarios_dir": scenarios_dir,
        "web_dist_dir": scenarios_dir / "no-dist",
        # Nothing listens here.
        "tension_base_url": "http://127.0.0.1:9",
        "mimamori_base_url": "http://127.0.0.1:9",
        "tension_poll_sec": 60.0,
        "mimamori_poll_sec": 60.0,
    }
    base.update(overrides)
    return Settings(**base)


def live_bus() -> EventBus:
    bus = EventBus()
    bus.reset(SourceInfo(mode="live"))
    return bus


async def _spin(times: int = 30) -> None:
    for _ in range(times):
        await asyncio.sleep(0)


# --- recorder ---------------------------------------------------------------------


def test_recording_writes_an_anonymised_replayable_scenario(scenarios_dir: Path) -> None:
    clock = StepClock()
    bus = live_bus()
    bus.publish(
        "decision.created",
        {"context_id": "ctx-real-42", "target_effect": "calm_down"},
        ts=iso(T0),
    )
    recorder = Recorder(bus, settings_for(scenarios_dir), now=clock)
    status = recorder.start()
    assert status["active"] and status["id"] == "rec_20261202_050000"

    bus.publish(
        "tension.snapshot", {"measurement_status": "valid", "fusion_level": 4}, ts=clock.advance(1)
    )
    bus.publish("demo.stage", {"stage": "playing", "caption": None}, ts=clock.advance(1))
    bus.publish(
        "intervention.updated",
        {"intervention_id": "real-uuid", "driver_id": "driver_001", "active": True},
        ts=clock.advance(1),
    )
    bus.publish(
        "feedback.sent", {"context_id": "ctx-real-42", "kind": "accept"}, ts=clock.advance(1)
    )
    bus.publish("tension.snapshot", {"session_id": "tan-session-9"}, ts=clock.advance(0))
    bus.publish("system.health", {"services": {}}, ts=clock.advance(1))  # not recorded
    clock.advance(5)
    saved = recorder.stop()

    assert saved is not None and saved["duration_ms"] == 10_000
    path = scenarios_dir / "recorded" / "rec_20261202_050000.jsonl"
    assert not path.with_suffix(".jsonl.part").exists()
    scenario = load_scenario(path)
    assert scenario.header.origin == "recorded"
    assert scenario.header.recorded_at == "2026-12-02T05:00:00.000Z"
    rows = [e.model_dump() for e in scenario.entries]
    assert [(r["kind"], r.get("type") or r.get("stage"), r["t_ms"]) for r in rows] == [
        ("marker", "idle", 0),
        ("event", "decision.created", 0),
        ("event", "tension.snapshot", 1000),
        ("marker", "playing", 2000),
        ("event", "intervention.updated", 3000),
        ("event", "feedback.sent", 4000),
        ("event", "tension.snapshot", 4000),
    ]
    text = path.read_text(encoding="utf-8")
    for real in ("ctx-real-42", "real-uuid", "driver_001", "tan-session-9"):
        assert real not in text
    assert rows[6]["data"]["session_id"] == "session-demo-001"
    assert rows[1]["data"]["context_id"] == rows[5]["data"]["context_id"] == "ctx-demo-001"
    assert rows[4]["data"]["intervention_id"] == "iv-demo-001"
    assert rows[4]["data"]["driver_id"] == "driver_demo"
    assert recorder.status()["last_file"] == path.name


def test_recorder_refuses_replay_and_disallowed(scenarios_dir: Path) -> None:
    bus = EventBus()
    bus.reset(SourceInfo(mode="replay", scenario="tiny"))
    with pytest.raises(RecorderError) as replay:
        Recorder(bus, settings_for(scenarios_dir)).start()
    assert replay.value.status == 409

    with pytest.raises(RecorderError) as off:
        Recorder(live_bus(), settings_for(scenarios_dir, recording_allowed=False)).start()
    assert off.value.status == 403 and off.value.detail == "recording_disabled"


def test_recorder_limit(scenarios_dir: Path) -> None:
    clock = StepClock()
    recorder = Recorder(live_bus(), settings_for(scenarios_dir, recording_max_sec=60), now=clock)
    recorder.start()
    clock.advance(59)
    assert not recorder.over_limit()
    clock.advance(1)
    assert recorder.over_limit()


# --- playlists ----------------------------------------------------------------------


async def test_playlist_cycles_through_scenarios(
    scenarios_dir: Path, fake_clock: FakeClock
) -> None:
    rows = tiny_rows()
    rows[0] = header(id="other", title="Other", default_speed=5.0)
    write_rows(scenarios_dir / "other.jsonl", rows)
    first, second = (load_scenario(scenarios_dir / f"{n}.jsonl") for n in ("tiny", "other"))

    bus = EventBus()
    queue = bus.subscribe()
    replay = ReplaySource(bus, first, playlist=[first, second], attract=True, clock=fake_clock)
    await replay.start()
    seen: list[tuple[str | None, float | None]] = []
    while len(seen) < 3:
        await fake_clock.sleep(0.5)
        while not queue.empty():
            env = queue.get_nowait()
            if env.type == "source.changed" and env.data["reset"]:
                seen.append((env.source.scenario, env.source.speed))
                assert env.source.attract
    await replay.stop()
    # Each at its own default speed, round and round.
    assert seen == [("tiny", 2.0), ("other", 5.0), ("tiny", 2.0)]


# --- attract loop -------------------------------------------------------------------


def tension_transport(status: str) -> httpx.MockTransport:
    def handler(_: httpx.Request) -> httpx.Response:
        return httpx.Response(200, json={"measurement_status": status, "measurement": {}})

    return httpx.MockTransport(handler)


async def make_demo(
    scenarios_dir: Path, clock: FakeClock, presence: str = "waiting", **overrides: Any
) -> tuple[EventBus, SourceManager, DemoController]:
    settings = settings_for(scenarios_dir, attract_enabled=True, attract_idle_sec=60, **overrides)
    bus = EventBus()
    manager = SourceManager(bus, settings)
    recorder = Recorder(bus, settings)
    demo = DemoController(
        bus, settings, manager, recorder, clock=clock, tension_transport=tension_transport(presence)
    )
    manager.on_switch = demo.on_source_switch
    await manager.use_live()
    return bus, manager, demo


async def test_attract_starts_after_idle_and_not_during_an_intervention(
    scenarios_dir: Path,
) -> None:
    clock = FakeClock()
    bus, manager, demo = await make_demo(scenarios_dir, clock)
    try:
        clock.now += 59
        await demo.tick()
        assert manager.live

        bus.publish("intervention.updated", {"intervention_id": "x", "active": True})
        clock.now += 120
        await demo.tick()
        assert manager.live, "an active intervention keeps the live source"

        bus.publish("intervention.updated", {"intervention_id": "x", "active": False})
        clock.now += 60
        await demo.tick()
        assert manager.attract
        await _spin()
        assert bus.state.source.attract and bus.state.source.scenario == "tiny"
        assert bus.state.control["attract"]["running"] is True
    finally:
        await manager.stop()
        await demo.stop()


async def test_a_decision_restarts_the_idle_timer(scenarios_dir: Path) -> None:
    clock = FakeClock()
    bus, manager, demo = await make_demo(scenarios_dir, clock)
    try:
        clock.now += 50
        bus.publish("decision.created", {"context_id": "c"})
        clock.now += 50
        await demo.tick()
        assert manager.live
        clock.now += 10
        await demo.tick()
        assert manager.attract
    finally:
        await manager.stop()
        await demo.stop()


async def test_attract_leaves_when_someone_sits_down(scenarios_dir: Path) -> None:
    clock = FakeClock()
    bus, manager, demo = await make_demo(scenarios_dir, clock, presence="valid")
    try:
        await demo.configure(start=True)
        assert manager.attract
        await demo.tick()  # first valid measurement
        assert manager.attract
        clock.now += 5
        await demo.tick()
        assert manager.live
        await _spin()
        assert bus.state.control["attract"] == {
            "enabled": True,
            "running": False,
            "auto_exit": True,
            "idle_sec": 60.0,
            "error": None,
        }
    finally:
        await manager.stop()
        await demo.stop()


async def test_no_auto_exit_and_no_attract_while_recording(scenarios_dir: Path) -> None:
    clock = FakeClock()
    _, manager, demo = await make_demo(scenarios_dir, clock, presence="valid")
    try:
        await demo.configure(start=True, auto_exit=False)
        clock.now += 30
        await demo.tick()
        assert manager.attract, "auto exit is off"

        await demo.configure(enabled=False)
        assert manager.live, "switching the loop off returns to live"
        await demo.configure(enabled=True)
        demo.start_recording()
        clock.now += 600
        await demo.tick()
        assert manager.live, "a recording is never cut short by the loop"
        await demo.leave_attract()
        assert demo.recorder.active
        demo.stop_recording()
    finally:
        await manager.stop()
        await demo.stop()


async def test_switching_source_stops_a_recording(scenarios_dir: Path) -> None:
    clock = FakeClock()
    bus, manager, demo = await make_demo(scenarios_dir, clock)
    try:
        demo.start_recording()
        await manager.use_replay("tiny")
        assert not demo.recorder.active
        assert bus.state.control["recording"]["last_file"].startswith("rec_")
    finally:
        await manager.stop()
        await demo.stop()


async def test_attract_without_scenarios_reports_an_error(tmp_path: Path) -> None:
    clock = FakeClock()
    bus, manager, demo = await make_demo(tmp_path, clock)
    try:
        await demo.start_attract()
        assert manager.live
        assert bus.state.control["attract"]["error"] == "no_scenarios"
    finally:
        await manager.stop()
        await demo.stop()


# --- app ----------------------------------------------------------------------------


def test_recording_and_attract_endpoints(scenarios_dir: Path) -> None:
    settings = settings_for(scenarios_dir)
    app = create_app(settings, start_health=False, start_demo=False)
    with TestClient(app) as client:
        state = client.get("/ui/state").json()
        assert state["control"]["recording"]["active"] is False
        assert state["control"]["attract"]["enabled"] is False

        started = client.post("/ui/actions/recording", json={"action": "start"})
        assert started.status_code == 200 and started.json()["active"] is True
        again = client.post("/ui/actions/recording", json={"action": "start"})
        assert again.status_code == 409
        stopped = client.post("/ui/actions/recording", json={"action": "stop"}).json()
        assert stopped["saved"].startswith("rec_") and stopped["active"] is False

        attract = client.post("/ui/actions/attract", json={"start": True}).json()
        assert attract["attract"]["running"] is True
        source = client.get("/ui/state").json()["source"]
        assert source["mode"] == "replay" and source["attract"] is True
        refused = client.post("/ui/actions/recording", json={"action": "start"})
        assert refused.status_code == 409 and refused.json()["detail"] == "replay_mode"


def test_initial_attract_mode(scenarios_dir: Path) -> None:
    settings = settings_for(scenarios_dir, initial_mode="attract")
    with TestClient(create_app(settings, start_health=False, start_demo=False)) as client:
        state = client.get("/ui/state").json()
        assert state["source"]["attract"] is True
        assert state["control"]["attract"]["enabled"] is True


# --- promotion ----------------------------------------------------------------------


def recording_rows() -> list[dict[str, Any]]:
    return [
        header(id="rec_x", origin="recorded", duration_ms=100_000),
        {"kind": "marker", "t_ms": 0, "stage": "sensing", "caption": None},
        {"kind": "event", "t_ms": 1000, "type": "tension.snapshot", "data": {"fusion_level": 4}},
        {
            "kind": "event",
            "t_ms": 2000,
            "type": "decision.created",
            "data": {
                "context_id": "ctx-demo-001",
                "recommendations": [{"track_id": "t1", "title": "Song", "artist": "Band"}],
            },
        },
        {"kind": "marker", "t_ms": 3000, "stage": "playing", "caption": None},
        {
            "kind": "event",
            "t_ms": 3000,
            "type": "playback.state",
            "data": {"track_id": "t1", "title": "Song", "artist": "Band", "image_url": "https://x"},
        },
        {
            "kind": "event",
            "t_ms": 4000,
            "type": "intervention.updated",
            "data": {"intervention_id": "iv-demo-001", "state": "playing"},
        },
        {
            "kind": "event",
            "t_ms": 5000,
            "type": "intervention.transition",
            "data": {"intervention_id": "iv-demo-001", "to_state": "playing"},
        },
        {"kind": "event", "t_ms": 50_000, "type": "tension.snapshot", "data": {"fusion_level": 2}},
        {"kind": "event", "t_ms": 90_000, "type": "tension.snapshot", "data": {"fusion_level": 1}},
    ]


def test_cut_seeds_state_and_shifts_times() -> None:
    recording = parse_scenario("\n".join(json.dumps(r) for r in recording_rows()))
    rows = cut(recording, scenario_id="calm_demo", title="T", start_ms=10_000, end_ms=60_000)
    text = "\n".join(json.dumps(r, ensure_ascii=False) for r in rows)
    scenario = parse_scenario(text)

    assert scenario.header.id == "calm_demo" and scenario.header.duration_ms == 50_000
    assert scenario.header.recorded_at == "2026-12-01T00:00:10.000Z"
    entries = [
        (e.kind, getattr(e, "type", None) or getattr(e, "stage", None), e.t_ms)
        for e in scenario.entries
    ]
    assert entries == [
        ("marker", "playing", 0),
        ("event", "tension.snapshot", 0),
        ("event", "decision.created", 0),
        ("event", "playback.state", 0),
        ("event", "intervention.updated", 0),
        ("event", "intervention.transition", 0),
        ("event", "tension.snapshot", 40_000),
    ]
    playback = rows[4]["data"]
    assert playback["image_url"] is None
    notes = review_notes(rows)
    assert "  - Song / Band" in notes


def test_cut_rejects_a_window_outside_the_recording() -> None:
    recording = parse_scenario("\n".join(json.dumps(r) for r in recording_rows()))
    with pytest.raises(ValueError):
        cut(recording, scenario_id="x", title="T", start_ms=50_000, end_ms=200_000)


async def test_a_seated_driver_keeps_the_loop_away(scenarios_dir: Path) -> None:
    clock = FakeClock()
    bus, manager, demo = await make_demo(scenarios_dir, clock)
    try:
        bus.publish("tension.snapshot", {"measurement_status": "valid", "fusion_level": 3})
        clock.now += 300
        await demo.tick()
        assert manager.live
        await demo.configure(auto_exit=False)
        clock.now += 60
        await demo.tick()
        assert manager.attract, "without presence detection only the idle time counts"
    finally:
        await manager.stop()
        await demo.stop()


def test_env_file_is_the_servers_own() -> None:
    env_file = Path(Settings.model_config["env_file"])
    assert env_file.name == ".env" and env_file.parent.name == "server"
    assert (env_file.parent / "src" / "tan_ui" / "settings.py").is_file()
