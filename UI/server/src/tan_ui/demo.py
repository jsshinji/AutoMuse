"""Exhibition controls: the attract loop and the recorder's housekeeping.

Attract loop (UI/docs/03-screens.md §5): while it is switched on and the live
source has gone ``attract_idle_sec`` without a new decision or an active
intervention, the bus switches to an endless replay of the scenario library.
It leaves the loop when the operator acts (switch to live, trigger a preset) or,
with ``auto_exit``, when TAN_tension reports a valid measurement for
``attract_presence_sec`` (someone sat down). With ``auto_exit`` a valid live
measurement also counts as activity, so the loop does not start under a seated
driver.

Both screens learn the state from ``demo.control`` events.
"""

from __future__ import annotations

import asyncio
import contextlib
import logging
from typing import Any

import httpx

from tan_ui.bus import EventBus
from tan_ui.events import Envelope
from tan_ui.live import map_tension_snapshot
from tan_ui.recorder import Recorder
from tan_ui.replay import Clock, SystemClock
from tan_ui.scenario import Scenario, ScenarioError, find_scenario, list_scenarios
from tan_ui.settings import Settings
from tan_ui.sources import SourceManager

logger = logging.getLogger(__name__)

TENSION_PATH = "/api/v1/driver-state/latest"
# How often the operator console's recording counter refreshes.
RECORDING_STATUS_SEC = 5.0


class DemoController:
    def __init__(
        self,
        bus: EventBus,
        settings: Settings,
        manager: SourceManager,
        recorder: Recorder,
        *,
        clock: Clock | None = None,
        tension_transport: httpx.AsyncBaseTransport | None = None,
        tick_sec: float = 1.0,
    ) -> None:
        self.bus = bus
        self.settings = settings
        self.manager = manager
        self.recorder = recorder
        self.clock = clock or SystemClock()
        self.tick_sec = tick_sec
        self.enabled = settings.attract_enabled or settings.initial_mode == "attract"
        self.auto_exit = settings.attract_auto_exit
        self.last_activity = self.clock.monotonic()
        self.last_error: str | None = None
        self._valid_since: float | None = None
        self._status_at = 0.0
        self._tension = httpx.AsyncClient(
            base_url=settings.tension_base_url,
            timeout=settings.http_timeout_ms / 1000.0,
            transport=tension_transport,
        )
        self._task: asyncio.Task[None] | None = None
        bus.add_listener(self.on_event)

    # --- lifecycle -----------------------------------------------------------

    async def start(self) -> None:
        self.publish()
        self._task = asyncio.create_task(self._run(), name="demo-control")

    async def stop(self) -> None:
        if self._task is not None:
            self._task.cancel()
            with contextlib.suppress(asyncio.CancelledError):
                await self._task
            self._task = None
        self.recorder.stop()
        await self._tension.aclose()

    async def _run(self) -> None:
        while True:
            await self.clock.sleep(self.tick_sec)
            try:
                await self.tick()
            except Exception:  # pragma: no cover - the loop must outlive one bad tick
                logger.exception("demo control tick failed")

    # --- state ---------------------------------------------------------------

    def snapshot(self) -> dict[str, Any]:
        return {
            "attract": {
                "enabled": self.enabled,
                "running": self.manager.attract,
                "auto_exit": self.auto_exit,
                "idle_sec": self.settings.attract_idle_sec,
                "error": self.last_error,
            },
            "recording": self.recorder.status(),
        }

    def publish(self) -> None:
        self.bus.publish("demo.control", self.snapshot())

    def on_event(self, env: Envelope) -> None:
        # Anything that means "someone is using it" restarts the idle timer.
        if env.type == "decision.created" or (
            env.type == "source.changed" and env.data.get("reset")
        ):
            self.last_activity = self.clock.monotonic()
        if env.type == "source.changed":
            # "running" follows the source. Listeners may not publish, so later.
            with contextlib.suppress(RuntimeError):
                asyncio.get_running_loop().call_soon(self.publish)

    def on_source_switch(self) -> None:
        """SourceManager hook: a recording never spans two sources."""
        if self.recorder.stop() is not None:
            self.publish()

    # --- operator ------------------------------------------------------------

    async def configure(
        self, *, enabled: bool | None = None, auto_exit: bool | None = None, start: bool = False
    ) -> dict[str, Any]:
        if enabled is not None:
            self.enabled = enabled
        if auto_exit is not None:
            self.auto_exit = auto_exit
        if start:
            self.enabled = True
            await self.start_attract()
        elif enabled is False and self.manager.attract:
            await self.manager.use_live()
        self.last_activity = self.clock.monotonic()
        self.publish()
        return self.snapshot()

    async def leave_attract(self) -> None:
        """An operator action needs the live source: drop out of the loop first."""
        if self.manager.attract:
            await self.manager.use_live()

    def start_recording(self) -> dict[str, Any]:
        status = self.recorder.start()
        self.publish()
        return status

    def stop_recording(self) -> dict[str, Any]:
        header = self.recorder.stop()
        self.publish()
        return {"saved": header["id"] if header else None, **self.recorder.status()}

    # --- the loop ------------------------------------------------------------

    async def tick(self) -> None:
        if self.recorder.over_limit():
            logger.warning("recording reached %.0f s; stopping", self.settings.recording_max_sec)
            self.recorder.stop()
            self.publish()
        elif (
            self.recorder.active
            and self.clock.monotonic() - self._status_at >= RECORDING_STATUS_SEC
        ):
            self._status_at = self.clock.monotonic()
            self.publish()
        if not self.enabled:
            return
        now = self.clock.monotonic()
        if self.manager.attract:
            if self.auto_exit and await self._someone_present(now):
                logger.info("valid measurement; leaving the attract loop")
                await self.manager.use_live()
                self.last_activity = self.clock.monotonic()
            return
        self._valid_since = None
        if not self.manager.live:
            return  # the operator chose a replay: leave it alone
        intervention = self.bus.state.intervention or {}
        # With presence detection on, a valid measurement means someone is seated:
        # starting the loop would only bounce straight back to live.
        seated = (self.bus.state.tension or {}).get("measurement_status") == "valid"
        if self.recorder.active or intervention.get("active") or (self.auto_exit and seated):
            self.last_activity = now
            return
        if now - self.last_activity >= self.settings.attract_idle_sec:
            await self.start_attract()

    async def start_attract(self) -> None:
        scenarios = self.playlist()
        if not scenarios:
            self.last_error = "no_scenarios"
            logger.error("attract loop has no usable scenario in %s", self.settings.scenarios_dir)
            self.publish()
            return
        self.last_error = None
        await self.manager.use_attract(scenarios, speed=self.settings.attract_speed)

    def playlist(self) -> list[Scenario]:
        directory = self.settings.scenarios_dir
        ids = self.settings.attract_scenario_ids or [
            s.id for s in list_scenarios(directory) if s.error is None
        ]
        scenarios: list[Scenario] = []
        for scenario_id in ids:
            try:
                scenarios.append(find_scenario(directory, scenario_id))
            except ScenarioError as exc:
                logger.error("attract loop skips %s: %s", scenario_id, exc)
        return scenarios

    async def _someone_present(self, now: float) -> bool:
        try:
            response = await self._tension.get(TENSION_PATH)
            response.raise_for_status()
            status = map_tension_snapshot(response.json()).get("measurement_status")
        except (httpx.HTTPError, ValueError):
            status = None
        if status != "valid":
            self._valid_since = None
            return False
        if self._valid_since is None:
            self._valid_since = now
        return now - self._valid_since >= self.settings.attract_presence_sec
