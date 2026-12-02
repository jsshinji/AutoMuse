from __future__ import annotations

import asyncio
from pathlib import Path

from conftest import FakeClock

from tan_ui.bus import EventBus
from tan_ui.replay import ReplaySource
from tan_ui.scenario import load_scenario


async def _spin(times: int = 20) -> None:
    for _ in range(times):
        await asyncio.sleep(0)


async def test_replays_entries_on_the_scenario_timeline(
    scenarios_dir: Path, fake_clock: FakeClock
) -> None:
    bus = EventBus()
    queue = bus.subscribe()
    replay = ReplaySource(bus, load_scenario(scenarios_dir / "tiny.jsonl"), clock=fake_clock)
    await replay.start()
    await replay.wait()

    events = [queue.get_nowait() for _ in range(queue.qsize())]
    content = [(e.type, e.ts) for e in events if e.type != "clock.tick"]
    assert content == [
        ("source.changed", "2026-12-01T00:00:00.000Z"),
        ("demo.stage", "2026-12-01T00:00:00.000Z"),
        ("tension.snapshot", "2026-12-01T00:00:01.000Z"),
        ("decision.created", "2026-12-01T00:00:04.000Z"),
        ("tension.snapshot", "2026-12-01T00:00:08.000Z"),
    ]
    assert all(e.source.mode == "replay" and e.source.origin == "composed" for e in events)
    assert replay.finished
    # Default speed 2x: 10 s of scenario in 5 s of wall time.
    assert abs(fake_clock.now - 5.0) < 1e-6
    assert events[-1].type == "clock.tick" and events[-1].data == {"ended": True}


async def test_speed_compresses_wall_time(scenarios_dir: Path, fake_clock: FakeClock) -> None:
    bus = EventBus()
    replay = ReplaySource(
        bus, load_scenario(scenarios_dir / "tiny.jsonl"), speed=10, clock=fake_clock
    )
    await replay.start()
    await replay.wait()
    assert abs(fake_clock.now - 1.0) < 1e-6


async def test_pause_holds_position_and_resume_continues(
    scenarios_dir: Path, fake_clock: FakeClock
) -> None:
    bus = EventBus()
    replay = ReplaySource(
        bus, load_scenario(scenarios_dir / "tiny.jsonl"), speed=1, clock=fake_clock
    )
    await replay.start()
    while replay.position_ms < 3000:
        await _spin(1)
    replay.pause()
    held = replay.position_ms
    await _spin()
    fake_clock.now += 100  # wall time passing while paused must not count
    assert replay.position_ms == held
    assert bus.state.source.paused is True

    replay.resume()
    await replay.wait()
    assert bus.state.decision == {"context_id": "x"}
    assert bus.state.source.paused is False


async def test_set_speed_keeps_position(scenarios_dir: Path, fake_clock: FakeClock) -> None:
    bus = EventBus()
    replay = ReplaySource(
        bus, load_scenario(scenarios_dir / "tiny.jsonl"), speed=1, clock=fake_clock
    )
    await replay.start()
    while replay.position_ms < 2000:
        await _spin(1)
    before = replay.position_ms
    replay.set_speed(8)
    assert abs(replay.position_ms - before) < 1e-6
    assert bus.state.source.speed == 8
    await replay.wait()


async def test_loop_restarts_with_a_reset(scenarios_dir: Path, fake_clock: FakeClock) -> None:
    bus = EventBus()
    queue = bus.subscribe()
    replay = ReplaySource(
        bus, load_scenario(scenarios_dir / "tiny.jsonl"), speed=10, loop=True, clock=fake_clock
    )
    await replay.start()
    while fake_clock.now < 2.5:
        await _spin(1)
    await replay.stop()
    resets = [
        e for e in (queue.get_nowait() for _ in range(queue.qsize()))
        if e.type == "source.changed" and e.data["reset"]
    ]
    assert len(resets) >= 2
