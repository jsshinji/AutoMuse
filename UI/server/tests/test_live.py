from __future__ import annotations

from collections.abc import Callable
from typing import Any

import httpx

from tan_ui.bus import EventBus
from tan_ui.live import MimamoriCollector, TensionCollector, infer_stage, map_tension_snapshot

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
        if path == "/poc/music/player/latest-recommendations":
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


async def test_decision_published_once_per_context() -> None:
    fake = FakeMimamori()
    bus = EventBus()
    queue = bus.subscribe()
    collector = MimamoriCollector(bus, client_for(fake), "/poc/music")
    await collector.poll_once()  # 404: nothing yet
    fake.latest = {"context_id": "c1", "target_effect": "calm_down", "recommendations": []}
    await collector.poll_once()
    await collector.poll_once()
    decisions = [e.data for e in events_of(queue) if e.type == "decision.created"]
    assert len(decisions) == 1
    assert decisions[0]["partial"] is True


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
