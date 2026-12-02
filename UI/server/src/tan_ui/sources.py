"""Which source feeds the bus: live collectors or a scenario replay. One at a time."""

from __future__ import annotations

import asyncio
from collections.abc import Callable

from tan_ui.bus import EventBus
from tan_ui.live import DecisionHook, LiveSource
from tan_ui.replay import Clock, ReplaySource
from tan_ui.scenario import Scenario, ScenarioError, find_scenario
from tan_ui.settings import Settings


class SourceManager:
    def __init__(
        self,
        bus: EventBus,
        settings: Settings,
        *,
        clock: Clock | None = None,
        on_decision: DecisionHook | None = None,
        on_switch: Callable[[], None] | None = None,
    ) -> None:
        self.bus = bus
        self.settings = settings
        self.clock = clock
        self.on_decision = on_decision
        # Called before every source change (the recorder stops there).
        self.on_switch = on_switch
        self.current: LiveSource | ReplaySource | None = None
        self._lock = asyncio.Lock()

    @property
    def replay(self) -> ReplaySource | None:
        return self.current if isinstance(self.current, ReplaySource) else None

    @property
    def live(self) -> bool:
        return isinstance(self.current, LiveSource)

    @property
    def attract(self) -> bool:
        return self.replay is not None and self.replay.attract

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
        return await self._start_replay([scenario], speed=speed, loop=loop, attract=False)

    async def use_attract(
        self, scenarios: list[Scenario], *, speed: float | None = None
    ) -> ReplaySource:
        if not scenarios:
            raise ScenarioError("no scenario for the attract loop")
        return await self._start_replay(scenarios, speed=speed, loop=True, attract=True)

    async def restart_replay(self) -> ReplaySource | None:
        replay = self.replay
        if replay is None:
            return None
        return await self._start_replay(
            replay.playlist, speed=replay.fixed_speed, loop=replay.loop, attract=replay.attract
        )

    async def stop(self) -> None:
        async with self._lock:
            await self._stop_current()

    async def _start_replay(
        self, scenarios: list[Scenario], *, speed: float | None, loop: bool, attract: bool
    ) -> ReplaySource:
        async with self._lock:
            await self._stop_current()
            replay = ReplaySource(
                self.bus,
                scenarios[0],
                speed=speed,
                loop=loop,
                clock=self.clock,
                playlist=scenarios,
                attract=attract,
            )
            self.current = replay
            await replay.start()
            return replay

    async def _stop_current(self) -> None:
        if self.on_switch is not None:
            self.on_switch()
        if self.current is not None:
            await self.current.stop()
            self.current = None
