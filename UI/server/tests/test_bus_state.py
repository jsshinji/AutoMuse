from __future__ import annotations

from tan_ui.bus import QUEUE_SIZE, EventBus
from tan_ui.events import SourceInfo


def test_subscribers_receive_published_events() -> None:
    bus = EventBus()
    queue = bus.subscribe()
    bus.publish("demo.stage", {"stage": "sensing"}, ts="2026-12-01T00:00:00.000Z")
    env = queue.get_nowait()
    assert env.type == "demo.stage"
    assert bus.state.stage == "sensing"


def test_sync_envelope_carries_current_state() -> None:
    bus = EventBus()
    bus.publish("decision.created", {"context_id": "c1"}, ts="2026-12-01T00:00:00.000Z")
    sync = bus.sync_envelope()
    assert sync.type == "state.sync"
    assert sync.data["decision"] == {"context_id": "c1"}


def test_fusion_history_only_plots_measurements() -> None:
    bus = EventBus()
    bus.publish("tension.snapshot", {"measurement_status": "valid", "fusion_level": 3},
                ts="2026-12-01T00:00:00.000Z")
    bus.publish("tension.snapshot", {"measurement_status": "stale", "fusion_level": 5},
                ts="2026-12-01T00:00:01.000Z")
    bus.publish("tension.snapshot", {"measurement_status": "unreachable"},
                ts="2026-12-01T00:00:02.000Z")
    assert [p["level"] for p in bus.state.fusion_history] == [3]


def test_fusion_history_is_pruned_to_window() -> None:
    bus = EventBus(fusion_history_sec=10)
    for second, level in [(0, 4), (5, 3), (20, 2)]:
        bus.publish("tension.snapshot", {"measurement_status": "valid", "fusion_level": level},
                    ts=f"2026-12-01T00:00:{second:02d}.000Z")
    assert [p["level"] for p in bus.state.fusion_history] == [2]


def test_health_and_source_changes_do_not_move_the_clock() -> None:
    bus = EventBus()
    bus.publish("clock.tick", {}, ts="2026-01-01T00:00:00.000Z")
    bus.publish("system.health", {"services": {}}, ts="2026-12-01T00:00:00.000Z")
    bus.update_source(SourceInfo(mode="replay", paused=True), ts="2026-12-01T00:00:00.000Z")
    assert bus.state.clock_ts == "2026-01-01T00:00:00.000Z"


def test_reset_drops_source_state_but_keeps_health() -> None:
    bus = EventBus()
    queue = bus.subscribe()
    bus.publish("system.health", {"services": {"mimamori": {"status": "ok"}}})
    bus.publish("decision.created", {"context_id": "c1"})
    bus.reset(SourceInfo(mode="replay", scenario="tiny"))
    assert bus.state.decision is None
    assert bus.state.health == {"services": {"mimamori": {"status": "ok"}}}
    events = [queue.get_nowait() for _ in range(queue.qsize())]
    assert events[-1].type == "source.changed"
    assert events[-1].data["reset"] is True


def test_new_intervention_clears_previous_transitions() -> None:
    bus = EventBus()
    bus.publish("intervention.updated", {"intervention_id": "a"})
    bus.publish("intervention.transition", {"to_state": "playing"})
    bus.publish("intervention.updated", {"intervention_id": "a", "state": "evaluating"})
    assert len(bus.state.transitions) == 1
    bus.publish("intervention.updated", {"intervention_id": "b"})
    assert bus.state.transitions == []


def test_full_queue_drops_oldest_event() -> None:
    bus = EventBus()
    queue = bus.subscribe()
    for i in range(QUEUE_SIZE + 5):
        bus.publish("clock.tick", {"i": i})
    assert queue.qsize() == QUEUE_SIZE
    assert queue.get_nowait().data["i"] == 5
