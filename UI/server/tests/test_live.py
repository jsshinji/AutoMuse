from __future__ import annotations

from collections.abc import Callable
from typing import Any

import httpx

from tan_ui.bus import EventBus
from tan_ui.live import (
    MimamoriCollector,
    TensionCollector,
    infer_stage,
    map_decision,
    map_tension_snapshot,
)

TENSION_PAYLOAD: dict[str, Any] = {
    "schema_version": "1.0",
    "session_id": "s1",
    "sequence": 42,
    "mode": "realtime",
    "is_live": True,
    "running": True,
    "measurement_status": "valid",
    "freshness": {"age_sec": 2.0, "stale_after_sec": 15},
    "measurement": {
        "au": {"level": 3},
        "rri": {"field": "tensionace", "value": 2.0, "level": 2},
        "fusion": {"level": 3},
    },
    "quality": {"au": {"valid": True, "confidence": 0.91}, "reasons": []},
}


def client_for(handler: Callable[[httpx.Request], httpx.Response]) -> httpx.AsyncClient:
    return httpx.AsyncClient(base_url="http://test", transport=httpx.MockTransport(handler))


def events_of(queue: Any) -> list[Any]:
    return [queue.get_nowait() for _ in range(queue.qsize())]


def test_maps_tension_contract_fields() -> None:
    data = map_tension_snapshot(TENSION_PAYLOAD)
    assert data["au_level"] == 3
    assert data["rri_level"] == 2
    assert data["rri_value"] == 2.0
    assert data["fusion_level"] == 3
    assert data["confidence"] == 0.91
    assert data["age_sec"] == 2.0


async def test_tension_publishes_only_new_snapshots() -> None:
    payload = dict(TENSION_PAYLOAD)
    bus = EventBus()
    queue = bus.subscribe()
    collector = TensionCollector(bus, client_for(lambda r: httpx.Response(200, json=payload)))
    await collector.poll_once()
    await collector.poll_once()
    payload["sequence"] = 43
    await collector.poll_once()
    assert [e.data["sequence"] for e in events_of(queue)] == [42, 43]


async def test_tension_reports_unreachable_once() -> None:
    def refuse(_: httpx.Request) -> httpx.Response:
        raise httpx.ConnectError("refused")

    bus = EventBus()
    queue = bus.subscribe()
    collector = TensionCollector(bus, client_for(refuse))
    await collector.poll_once()
    await collector.poll_once()
    events = events_of(queue)
    assert len(events) == 1
    assert events[0].data["measurement_status"] == "unreachable"


class FakeMimamori:
    def __init__(self) -> None:
        self.active: dict[str, Any] = {"enabled": True, "active": False, "driver_id": "d1"}
        self.transitions: dict[str, list[dict[str, Any]]] = {}
        self.latest: dict[str, Any] | None = None

    def __call__(self, request: httpx.Request) -> httpx.Response:
        path = request.url.path
        if path == "/poc/music/intervention/active":
            return httpx.Response(200, json=self.active)
        if path.endswith("/transitions"):
            iid = path.split("/")[-2]
            rows = self.transitions.get(iid)
            if rows is None:
                return httpx.Response(200, json={"result": "not_found", "transitions": []})
            return httpx.Response(200, json={"result": "found", "transitions": rows})
        if path == "/poc/music/decision/latest":
            if self.latest is None:
                return httpx.Response(404, json={"detail": "none"})
            return httpx.Response(200, json=self.latest)
        return httpx.Response(404)


def start_intervention(fake: FakeMimamori, iid: str, state: str) -> None:
    fake.active = {
        "enabled": True,
        "active": True,
        "driver_id": "d1",
        "shadow": False,
        "intervention": {"intervention_id": iid, "state": state, "attempt_no": 1},
    }


async def test_intervention_lifecycle_keeps_final_state_on_screen() -> None:
    fake = FakeMimamori()
    bus = EventBus()
    queue = bus.subscribe()
    collector = MimamoriCollector(bus, client_for(fake), "/poc/music")

    await collector.poll_once()  # loop on, nothing running
    start_intervention(fake, "i1", "playing")
    fake.transitions["i1"] = [{"to_state": "playing", "reason": "start_playback"}]
    await collector.poll_once()
    fake.transitions["i1"].append({"to_state": "completed", "reason": "target_held"})
    fake.active = {"enabled": True, "active": False, "driver_id": "d1"}
    await collector.poll_once()
    await collector.poll_once()  # still nothing active: no further updates

    events = events_of(queue)
    updates = [e.data for e in events if e.type == "intervention.updated"]
    assert [u.get("state") for u in updates] == [None, "playing", "completed"]
    assert updates[-1]["active"] is False
    assert updates[-1]["intervention_id"] == "i1"
    transitions = [e.data["to_state"] for e in events if e.type == "intervention.transition"]
    assert transitions == ["playing", "completed"]
    assert bus.state.intervention["state"] == "completed"


def decision_response(context_id: str, *, autoplay: bool = True) -> dict[str, Any]:
    """The shape of mimamori's MusicDecisionResponse (GET /decision/latest)."""
    return {
        "context_id": context_id,
        "decision": {
            "target_effect": "calm_down",
            "reason": ["stress_score>=0.6"],
            "confidence": 0.8,
        },
        "music_strategy": {
            "tempo_bpm_range": [60, 85],
            "energy_level": "low",
            "valence": "positive",
            "genre_bias": ["jazz"],
            "avoid": [],
        },
        "recommendations": [
            {"track_id": "spotify:track:a", "title": "A", "artist": "x", "why": "calm"},
            {"track_id": "spotify:track:b", "title": "B", "artist": "y", "why": "soft"},
        ],
        "playback_action": {
            "action": "play" if autoplay else "none",
            "autoplay": autoplay,
            "track_id": "spotify:track:a",
        },
        "degraded": False,
        "trace": {"rule_hits": ["strategy:x"], "tool_calls": []},
    }


def test_map_decision_keeps_the_explanation() -> None:
    data = map_decision(decision_response("c1"), event_type="stress_high", preset="p")
    assert data["context_id"] == "c1"
    assert data["event_type"] == "stress_high"
    assert data["preset"] == "p"
    assert data["reason"] == ["stress_score>=0.6"]
    assert data["confidence"] == 0.8
    assert data["music_strategy"]["tempo_bpm_range"] == [60, 85]
    assert data["rule_hits"] == ["strategy:x"]
    assert data["playback_track_id"] == "spotify:track:a"
    assert data["autoplay"] is True
    assert data["playback_action"] == "play"
    assert "partial" not in data


async def test_decision_published_once_per_context() -> None:
    fake = FakeMimamori()
    bus = EventBus()
    queue = bus.subscribe()
    collector = MimamoriCollector(bus, client_for(fake), "/poc/music")
    await collector.poll_once()  # 404: nothing yet
    fake.latest = decision_response("c1")
    await collector.poll_once()
    await collector.poll_once()
    decisions = [e.data for e in events_of(queue) if e.type == "decision.created"]
    assert len(decisions) == 1
    assert decisions[0]["reason"] == ["stress_score>=0.6"]


async def test_only_decisions_newer_than_the_source_are_fresh() -> None:
    fake = FakeMimamori()
    fake.latest = decision_response("old")  # stored before the BFF started
    seen: list[tuple[str, bool]] = []

    async def hook(data: dict[str, Any], fresh: bool) -> None:
        seen.append((data["context_id"], fresh))

    collector = MimamoriCollector(EventBus(), client_for(fake), "/poc/music", hook)
    await collector.poll_once()
    fake.latest = decision_response("new")
    await collector.poll_once()
    assert seen == [("old", False), ("new", True)]


async def test_decision_already_on_the_bus_is_not_repeated() -> None:
    fake = FakeMimamori()
    bus = EventBus()
    seen: list[str] = []

    async def hook(data: dict[str, Any], fresh: bool) -> None:
        seen.append(data["context_id"])

    collector = MimamoriCollector(bus, client_for(fake), "/poc/music", hook)
    await collector.poll_once()  # baseline: nothing stored
    # An operator trigger published this one already.
    bus.publish("decision.created", {"context_id": "c-trigger"})
    fake.latest = decision_response("c-trigger")
    await collector.poll_once()
    assert seen == []


def test_infer_stage() -> None:
    bus = EventBus()
    assert infer_stage(bus.state) == "idle"
    bus.publish("tension.snapshot", {"measurement_status": "valid", "fusion_level": 3})
    assert infer_stage(bus.state) == "sensing"
    bus.publish("decision.created", {"context_id": "c"})
    assert infer_stage(bus.state) == "recommending"
    bus.publish("intervention.updated", {"intervention_id": "i", "state": "playing"})
    assert infer_stage(bus.state) == "playing"
    bus.publish("intervention.updated", {"intervention_id": "i", "state": "verifying"})
    assert infer_stage(bus.state) == "verifying"
    bus.publish("intervention.updated", {"intervention_id": "i", "state": "completed"})
    assert infer_stage(bus.state) == "done"


async def test_poll_forever_logs_network_errors_once(caplog) -> None:
    import asyncio
    import logging

    from tan_ui.live import poll_forever

    calls = 0

    async def failing() -> None:
        nonlocal calls
        calls += 1
        if calls >= 4:
            raise asyncio.CancelledError
        raise httpx.ConnectError("refused")

    with caplog.at_level(logging.WARNING, logger="tan_ui.live"):
        try:
            await poll_forever("tension", 0, failing)
        except asyncio.CancelledError:
            pass
    assert calls == 4
    assert [r.levelname for r in caplog.records] == ["WARNING"]
