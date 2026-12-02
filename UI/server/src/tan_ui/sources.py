"""Which source feeds the bus: live collectors or a scenario replay. One at a time."""

from __future__ import annotations

import asyncio

from tan_ui.bus import EventBus
from tan_ui.live import DecisionHook, LiveSource
from tan_ui.replay import Clock, ReplaySource
from tan_ui.scenario import find_scenario
from tan_ui.settings import Settings


class SourceManager:
    def __init__(
        self,
        bus: EventBus,
        settings: Settings,
        *,
        clock: Clock | None = None,
        on_decision: DecisionHook | None = None,
    ) -> None:
        self.bus = bus
        self.settings = settings
        self.clock = clock
        self.on_decision = on_decision
        self.current: LiveSource | ReplaySource | None = None
        self._lock = asyncio.Lock()

    @property
    def replay(self) -> ReplaySource | None:
        return self.current if isinstance(self.current, ReplaySource) else None

    async def use_live(self) -> None:
        async with self._lock:
            await self._stop_current()
            self.current = LiveSource(self.bus, self.settings, self.on_decision)
            await self.current.start()

    async def use_replay(
        self, scenario_id: str, *, speed: float | None = None, loop: bool = False
    ) -> ReplaySource:
        # Load first: a bad scenario id must leave the current source running.
        scenario = find_scenario(self.settings.scenarios_dir, scenario_id)
        async with self._lock:
            await self._stop_current()
            replay = ReplaySource(self.bus, scenario, speed=speed, loop=loop, clock=self.clock)
            self.current = replay
            await replay.start()
            return replay

    async def restart_replay(self) -> ReplaySource | None:
        replay = self.replay
        if replay is None:
            return None
        return await self.use_replay(
            replay.scenario.header.id, speed=replay.speed, loop=replay.loop
        )

    async def stop(self) -> None:
        async with self._lock:
            await self._stop_current()

    async def _stop_current(self) -> None:
        if self.current is not None:
            await self.current.stop()
            self.current = None
