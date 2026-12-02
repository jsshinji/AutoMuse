"""Replays a scenario onto the bus on its own timeline, at a chosen speed."""

from __future__ import annotations

import asyncio
import logging
import time
from datetime import timedelta
from typing import Protocol

from tan_ui.bus import EventBus
from tan_ui.events import SourceInfo, iso, parse_iso
from tan_ui.scenario import MarkerEntry, Scenario

logger = logging.getLogger(__name__)

TIME_EPSILON_MS = 0.5
MIN_SLEEP_SEC = 0.001


class Clock(Protocol):
    def monotonic(self) -> float: ...

    async def sleep(self, seconds: float) -> None: ...


class SystemClock:
    def monotonic(self) -> float:
        return time.monotonic()

    async def sleep(self, seconds: float) -> None:
        await asyncio.sleep(seconds)


class ReplaySource:
    """Emits a scenario's entries when the scenario clock reaches their ``t_ms``.

    The scenario clock runs at ``speed`` times wall-clock speed and can be paused.
    Event timestamps are the scenario's own (``recorded_at + t_ms``), so deadlines
    and start times inside the recorded data stay consistent with the clock.

    With a ``playlist`` the source plays each scenario in turn, forever (the
    attract loop). Without ``speed``, each one runs at its own default speed.
    """

    def __init__(
        self,
        bus: EventBus,
        scenario: Scenario,
        *,
        speed: float | None = None,
        loop: bool = False,
        clock: Clock | None = None,
        tick_sec: float = 1.0,
        playlist: list[Scenario] | None = None,
        attract: bool = False,
    ) -> None:
        self.bus = bus
        self.playlist = playlist or [scenario]
        self.scenario = self.playlist[0]
        self.fixed_speed = speed
        self.speed = speed or self.scenario.header.default_speed
        self.loop = loop or len(self.playlist) > 1
        self.attract = attract
        self.clock = clock or SystemClock()
        self.tick_sec = tick_sec
        self.paused = False
        self.finished = False
        self._base = parse_iso(scenario.header.recorded_at)
        self._anchor_pos_ms = 0.0
        self._anchor_wall = self.clock.monotonic()
        self._running = asyncio.Event()
        self._running.set()
        self._task: asyncio.Task[None] | None = None

    # --- control -----------------------------------------------------------

    @property
    def source_info(self) -> SourceInfo:
        header = self.scenario.header
        return SourceInfo(
            mode="replay",
            scenario=header.id,
            title=header.title,
            origin=header.origin,
            speed=self.speed,
            paused=self.paused,
            attract=self.attract,
        )

    async def start(self) -> None:
        self._task = asyncio.create_task(self._run(), name=f"replay:{self.scenario.header.id}")

    async def stop(self) -> None:
        if self._task is not None:
            self._task.cancel()
            try:
                await self._task
            except asyncio.CancelledError:
                pass
            self._task = None

    async def wait(self) -> None:
        if self._task is not None:
            await self._task

    def pause(self) -> None:
        if self.paused:
            return
        self._anchor(self.position_ms)
        self.paused = True
        self._running.clear()
        self.bus.update_source(self.source_info, ts=self._ts(self.position_ms))

    def resume(self) -> None:
        if not self.paused:
            return
        self._anchor(self._anchor_pos_ms)
        self.paused = False
        self._running.set()
        self.bus.update_source(self.source_info, ts=self._ts(self.position_ms))

    def set_speed(self, speed: float) -> None:
        if speed <= 0:
            raise ValueError("speed must be positive")
        self._anchor(self.position_ms)
        self.speed = speed
        self.fixed_speed = speed
        self.bus.update_source(self.source_info, ts=self._ts(self.position_ms))

    @property
    def position_ms(self) -> float:
        if self.paused:
            pos = self._anchor_pos_ms
        else:
            elapsed = self.clock.monotonic() - self._anchor_wall
            pos = self._anchor_pos_ms + elapsed * 1000.0 * self.speed
        return min(pos, float(self.scenario.header.duration_ms))

    # --- run loop ----------------------------------------------------------

    async def _run(self) -> None:
        try:
            index = 0
            while True:
                self._select(self.playlist[index])
                await self._play_once()
                if not self.loop:
                    self.finished = True
                    return
                index = (index + 1) % len(self.playlist)
        except asyncio.CancelledError:
            raise
        except Exception:  # pragma: no cover - a broken replay must not kill the service
            logger.exception("replay failed")

    async def _play_once(self) -> None:
        self.finished = False
        self._anchor(0.0)
        self.bus.reset(self.source_info, ts=self._ts(0))
        for entry in self.scenario.entries:
            await self._wait_until(entry.t_ms)
            ts = self._ts(entry.t_ms)
            if isinstance(entry, MarkerEntry):
                self.bus.publish(
                    "demo.stage", {"stage": entry.stage, "caption": entry.caption}, ts=ts
                )
            else:
                self.bus.publish(entry.type, entry.data, ts=ts)  # type: ignore[arg-type]
        await self._wait_until(self.scenario.header.duration_ms)
        self.bus.publish("clock.tick", {"ended": True}, ts=self._ts(self.position_ms))

    async def _wait_until(self, target_ms: float) -> None:
        last_tick = self.clock.monotonic()
        while True:
            await self._running.wait()
            pos = self.position_ms
            # Sub-millisecond leftovers are float noise; sleeping on them can stall
            # (a tiny increment may not change a large monotonic value at all).
            if pos >= target_ms - TIME_EPSILON_MS:
                return
            remaining_wall = (target_ms - pos) / 1000.0 / self.speed
            await self.clock.sleep(max(min(remaining_wall, self.tick_sec), MIN_SLEEP_SEC))
            now = self.clock.monotonic()
            if now - last_tick >= self.tick_sec and self.position_ms < target_ms:
                last_tick = now
                self.bus.publish("clock.tick", {}, ts=self._ts(self.position_ms))

    def _select(self, scenario: Scenario) -> None:
        self.scenario = scenario
        self._base = parse_iso(scenario.header.recorded_at)
        if self.fixed_speed is None:
            self.speed = scenario.header.default_speed

    def _anchor(self, pos_ms: float) -> None:
        self._anchor_pos_ms = pos_ms
        self._anchor_wall = self.clock.monotonic()

    def _ts(self, pos_ms: float) -> str:
        return iso(self._base + timedelta(milliseconds=pos_ms))
