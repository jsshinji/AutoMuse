"""In-process event bus: one source at a time in, every connected screen out."""

from __future__ import annotations

import asyncio
import logging
from collections.abc import Callable
from typing import Any

from tan_ui.events import Envelope, EventType, SourceInfo, iso, utc_now
from tan_ui.state import UiState

logger = logging.getLogger(__name__)

QUEUE_SIZE = 2000


class EventBus:
    def __init__(self, fusion_history_sec: float = 1200.0) -> None:
        self._fusion_history_sec = fusion_history_sec
        self.state = UiState(fusion_history_sec=fusion_history_sec)
        self._subscribers: set[asyncio.Queue[Envelope]] = set()
        # In-process observers (recorder, attract loop). Called synchronously after
        # the state is updated; they must not publish from inside the call.
        self._listeners: list[Callable[[Envelope], None]] = []

    # --- subscribers -------------------------------------------------------

    def subscribe(self) -> asyncio.Queue[Envelope]:
        queue: asyncio.Queue[Envelope] = asyncio.Queue(maxsize=QUEUE_SIZE)
        self._subscribers.add(queue)
        return queue

    def unsubscribe(self, queue: asyncio.Queue[Envelope]) -> None:
        self._subscribers.discard(queue)

    def add_listener(self, listener: Callable[[Envelope], None]) -> None:
        self._listeners.append(listener)

    @property
    def subscriber_count(self) -> int:
        return len(self._subscribers)

    def sync_envelope(self) -> Envelope:
        """The first event a new subscriber receives: the whole current state."""
        return Envelope(
            type="state.sync",
            ts=self.state.clock_ts or iso(utc_now()),
            source=self.state.source,
            data=self.state.to_dict(),
        )

    # --- publishing --------------------------------------------------------

    def publish(
        self,
        type_: EventType,
        data: dict[str, Any] | None = None,
        *,
        ts: str | None = None,
    ) -> Envelope:
        env = Envelope(
            type=type_,
            ts=ts or iso(utc_now()),
            source=self.state.source,
            data=data or {},
        )
        self.state.apply(env)
        self._fan_out(env)
        return env

    def reset(self, source: SourceInfo, *, ts: str | None = None) -> Envelope:
        """Attach a new source: drop everything the old one produced, keep health."""
        health, control = self.state.health, self.state.control
        self.state = UiState(source=source, fusion_history_sec=self._fusion_history_sec)
        self.state.health = health
        self.state.control = control
        return self._announce_source(source, reset=True, ts=ts)

    def update_source(self, source: SourceInfo, *, ts: str | None = None) -> Envelope:
        """Same source, changed attributes (pause, speed): screens keep their state."""
        return self._announce_source(source, reset=False, ts=ts)

    def _announce_source(self, source: SourceInfo, *, reset: bool, ts: str | None) -> Envelope:
        env = Envelope(
            type="source.changed",
            ts=ts or self.state.clock_ts or iso(utc_now()),
            source=source,
            data={"source": source.model_dump(), "reset": reset},
        )
        self.state.apply(env)
        self._fan_out(env)
        return env

    def _fan_out(self, env: Envelope) -> None:
        for listener in list(self._listeners):
            try:
                listener(env)
            except Exception:  # an observer must never break publishing
                logger.exception("bus listener failed")
        for queue in list(self._subscribers):
            try:
                queue.put_nowait(env)
            except asyncio.QueueFull:
                # A stalled screen must not hold the others back: drop its oldest
                # event. It resyncs from state.sync when it reconnects.
                logger.warning("subscriber queue full; dropping oldest event")
                try:
                    queue.get_nowait()
                    queue.put_nowait(env)
                except (asyncio.QueueEmpty, asyncio.QueueFull):
                    pass
