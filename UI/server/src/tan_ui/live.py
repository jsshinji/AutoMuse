"""Live source: polls TAN_tension and mimamori and turns changes into UI events.

Read-only towards both services. The one thing it hands on is a new decision, to
``on_decision`` (the player controller), which starts playback when mimamori
said to autoplay -- the job the old player test page did with ``autoplay=1``.
"""

from __future__ import annotations

import asyncio
import logging
from collections.abc import Awaitable, Callable
from datetime import UTC, datetime
from typing import Any

import httpx

from tan_ui.bus import EventBus
from tan_ui.events import SourceInfo, iso
from tan_ui.settings import Settings

logger = logging.getLogger(__name__)

ACTIVE_INTERVENTION_STATES = frozenset(
    {"idle", "selecting", "playing", "evaluating", "verifying", "suspended"}
)

# Transition columns the screens use. The rest (Fusion windows, gain snapshots)
# can be large and would ride along in every state.sync.
TRANSITION_FIELDS = (
    "event_type",
    "from_state",
    "to_state",
    "reason",
    "suggested_action",
    "evaluation_result",
    "current_distance",
    "attempt_no",
    "occurred_at_utc",
)
INTERVENTION_TIME_FIELDS = ("started_at_utc", "deadline_at_utc", "last_evaluated_at_utc")


def normalize_ts(value: Any) -> Any:
    """mimamori timestamps -> ``2026-12-02T05:37:00.123Z``.

    The transition trail is serialised with ``str(datetime)`` (a space, not
    ``T``, and microseconds), which browsers do not all parse. Anything that is
    not a timestamp is passed through unchanged.
    """
    if not isinstance(value, str) or not value:
        return value
    try:
        parsed = datetime.fromisoformat(value)
    except ValueError:
        return value
    if parsed.tzinfo is None:
        parsed = parsed.replace(tzinfo=UTC)
    return iso(parsed)


def map_transition(intervention_id: str, row: dict[str, Any]) -> dict[str, Any]:
    data = {key: row.get(key) for key in TRANSITION_FIELDS if key in row}
    data["occurred_at_utc"] = normalize_ts(row.get("occurred_at_utc"))
    return {"intervention_id": intervention_id, **data}


# Called with a decision.created payload and whether it is new since this source
# started (the first one seen is whatever mimamori last stored, maybe hours old).
DecisionHook = Callable[[dict[str, Any], bool], Awaitable[None]]


async def poll_forever(
    name: str, interval_sec: float, poll_once: Callable[[], Awaitable[None]]
) -> None:
    """Runs ``poll_once`` forever. An unreachable service is normal (it may simply
    not be started), so network errors are logged once per change, not per poll."""
    last_error: str | None = None
    while True:
        try:
            await poll_once()
            if last_error is not None:
                logger.info("%s poll recovered", name)
                last_error = None
        except asyncio.CancelledError:
            raise
        except httpx.HTTPError as exc:
            error = f"{type(exc).__name__}: {exc}"
            if error != last_error:
                logger.warning("%s poll failing: %s", name, error)
                last_error = error
        except Exception:
            logger.exception("%s poll failed", name)
            last_error = None
        await asyncio.sleep(interval_sec)


def _get(mapping: Any, *keys: str) -> Any:
    for key in keys:
        if not isinstance(mapping, dict):
            return None
        mapping = mapping.get(key)
    return mapping


def map_tension_snapshot(payload: dict[str, Any]) -> dict[str, Any]:
    """TAN_tension driver-state v1 -> ``tension.snapshot`` data."""
    measurement = payload.get("measurement") or {}
    quality = payload.get("quality") or {}
    return {
        "measurement_status": payload.get("measurement_status"),
        "mode": payload.get("mode"),
        "is_live": payload.get("is_live"),
        "running": payload.get("running"),
        "session_id": payload.get("session_id"),
        "sequence": payload.get("sequence"),
        "au_level": _get(measurement, "au", "level"),
        "rri_level": _get(measurement, "rri", "level"),
        "rri_value": _get(measurement, "rri", "value"),
        "fusion_level": _get(measurement, "fusion", "level"),
        "confidence": _get(quality, "au", "confidence"),
        "age_sec": _get(payload, "freshness", "age_sec"),
        "reasons": quality.get("reasons") or [],
    }


def map_decision(
    body: dict[str, Any], *, event_type: str | None = None, preset: str | None = None
) -> dict[str, Any]:
    """mimamori ``MusicDecisionResponse`` -> ``decision.created`` data."""
    decision = body.get("decision") or {}
    playback = body.get("playback_action") or {}
    trace = body.get("trace") or {}
    return {
        "context_id": body.get("context_id"),
        "event_type": event_type,
        "preset": preset,
        "target_effect": decision.get("target_effect"),
        "reason": decision.get("reason") or [],
        "confidence": decision.get("confidence"),
        "music_strategy": body.get("music_strategy"),
        "rule_hits": trace.get("rule_hits") or [],
        "recommendations": body.get("recommendations") or [],
        "playback_track_id": playback.get("track_id"),
        "playback_action": playback.get("action"),
        "autoplay": bool(playback.get("autoplay")),
        "degraded": bool(body.get("degraded")),
    }


class TensionCollector:
    def __init__(self, bus: EventBus, client: httpx.AsyncClient) -> None:
        self.bus = bus
        self.client = client
        self._last_key: tuple[Any, ...] | None = None
        self._unreachable = False

    async def poll_once(self) -> None:
        try:
            response = await self.client.get("/api/v1/driver-state/latest")
            response.raise_for_status()
            payload = response.json()
            if not isinstance(payload, dict):
                raise TypeError("driver-state response is not an object")
        except Exception as exc:  # noqa: BLE001 - any failure means unreachable
            if not self._unreachable:
                self._unreachable = True
                self._last_key = None
                self.bus.publish(
                    "tension.snapshot",
                    {"measurement_status": "unreachable", "error": str(exc)[:200]},
                )
            return

        self._unreachable = False
        data = map_tension_snapshot(payload)
        key = (data["session_id"], data["sequence"], data["measurement_status"])
        if key == self._last_key:
            return
        self._last_key = key
        self.bus.publish("tension.snapshot", data)


class MimamoriCollector:
    def __init__(
        self,
        bus: EventBus,
        client: httpx.AsyncClient,
        api_prefix: str,
        on_decision: DecisionHook | None = None,
    ) -> None:
        self.bus = bus
        self.client = client
        self.prefix = api_prefix.rstrip("/")
        self.on_decision = on_decision
        self._last_intervention: dict[str, Any] | None = None
        self._seen_transitions: dict[str, int] = {}
        # Set after the first successful decision poll: what exists then is history.
        self._baseline_taken = False

    async def poll_once(self) -> None:
        await self._poll_intervention()
        await self._poll_decision()

    async def _poll_intervention(self) -> None:
        response = await self.client.get(f"{self.prefix}/intervention/active")
        response.raise_for_status()
        body = response.json()
        summary = body.get("intervention") or {}
        data: dict[str, Any] = {
            "enabled": body.get("enabled", False),
            "active": body.get("active", False),
            "shadow": body.get("shadow", True),
            "driver_id": body.get("driver_id"),
            **summary,
        }
        for key in INTERVENTION_TIME_FIELDS:
            if key in data:
                data[key] = normalize_ts(data[key])

        previous = self._last_intervention or {}
        previous_id = previous.get("intervention_id")
        current_id = data.get("intervention_id")

        if previous_id and previous.get("active") and previous_id != current_id:
            # The intervention on screen is no longer active. /active cannot say
            # how it ended, so read its transitions once more for the final state.
            final_state = await self._emit_new_transitions(previous_id) or {}
            previous = {**previous, "active": False, **final_state}
            self._publish_intervention(previous)

        if current_id:
            # Session first: a new intervention_id clears the transition list on
            # every screen, so transitions sent before it would be wiped.
            self._publish_intervention(data)
            await self._emit_new_transitions(current_id)
            return

        # Nothing active now. An ended intervention stays on screen until another
        # one starts, unless the loop itself was switched on or off.
        if previous_id and previous.get("enabled") == data.get("enabled"):
            return
        self._publish_intervention(data)

    def _publish_intervention(self, data: dict[str, Any]) -> None:
        if data != self._last_intervention:
            self._last_intervention = data
            self.bus.publish("intervention.updated", data)

    async def _emit_new_transitions(self, intervention_id: str) -> dict[str, Any] | None:
        response = await self.client.get(
            f"{self.prefix}/intervention/{intervention_id}/transitions"
        )
        if response.status_code != 200:
            return None
        body = response.json()
        if body.get("result") != "found":
            return None
        rows = body.get("transitions") or []
        seen = self._seen_transitions.get(intervention_id, 0)
        for row in rows[seen:]:
            self.bus.publish("intervention.transition", map_transition(intervention_id, row))
        self._seen_transitions[intervention_id] = len(rows)
        if not rows:
            return None
        last = rows[-1]
        return {"state": last.get("to_state"), "end_reason": last.get("reason")}

    async def _poll_decision(self) -> None:
        # Interface A-1 (architecture §5): the whole stored decision.
        response = await self.client.get(f"{self.prefix}/decision/latest")
        fresh = self._baseline_taken
        if response.status_code == 404:
            self._baseline_taken = True
            return
        response.raise_for_status()
        self._baseline_taken = True
        data = map_decision(response.json())
        context_id = data["context_id"]
        current = (self.bus.state.decision or {}).get("context_id")
        # A decision the operator triggered is already on the bus.
        if not context_id or context_id == current:
            return
        self.bus.publish("decision.created", data)
        if self.on_decision is not None:
            await self.on_decision(data, fresh)


def infer_stage(state: Any) -> str:
    """Where a live run is in the five-stage story, from what has been seen."""
    intervention = state.intervention or {}
    status = intervention.get("state")
    if intervention.get("intervention_id"):
        if status in {"evaluating", "verifying"}:
            return "verifying"
        if status == "completed":
            return "done"
        if status in ACTIVE_INTERVENTION_STATES:
            return "playing"
    if (state.playback or {}).get("is_playing"):
        return "playing"
    if state.decision:
        return "recommending"
    if (state.tension or {}).get("measurement_status") == "valid":
        return "sensing"
    return "idle"


class LiveSource:
    def __init__(
        self, bus: EventBus, settings: Settings, on_decision: DecisionHook | None = None
    ) -> None:
        self.bus = bus
        self.settings = settings
        self.on_decision = on_decision
        self._tasks: list[asyncio.Task[None]] = []
        self._clients: list[httpx.AsyncClient] = []

    @property
    def source_info(self) -> SourceInfo:
        return SourceInfo(mode="live")

    async def start(self) -> None:
        self.bus.reset(self.source_info)
        timeout = self.settings.http_timeout_ms / 1000.0
        tension_client = httpx.AsyncClient(base_url=self.settings.tension_base_url, timeout=timeout)
        mimamori_client = httpx.AsyncClient(
            base_url=self.settings.mimamori_base_url,
            timeout=self.settings.mimamori_timeout_ms / 1000.0,
        )
        self._clients = [tension_client, mimamori_client]
        tension = TensionCollector(self.bus, tension_client)
        mimamori = MimamoriCollector(
            self.bus, mimamori_client, self.settings.mimamori_api_prefix, self.on_decision
        )

        async def tension_then_stage() -> None:
            await tension.poll_once()
            self._update_stage()

        async def mimamori_then_stage() -> None:
            await mimamori.poll_once()
            self._update_stage()

        self._tasks = [
            asyncio.create_task(
                poll_forever("tension", self.settings.tension_poll_sec, tension_then_stage)
            ),
            asyncio.create_task(
                poll_forever("mimamori", self.settings.mimamori_poll_sec, mimamori_then_stage)
            ),
        ]

    async def stop(self) -> None:
        for task in self._tasks:
            task.cancel()
        await asyncio.gather(*self._tasks, return_exceptions=True)
        self._tasks = []
        for client in self._clients:
            await client.aclose()
        self._clients = []

    def _update_stage(self) -> None:
        stage = infer_stage(self.bus.state)
        if stage != self.bus.state.stage:
            self.bus.publish("demo.stage", {"stage": stage, "caption": None})


class HealthMonitor:
    """Checks the real services in either mode, so the operator knows when live is usable."""

    def __init__(
        self,
        bus: EventBus,
        settings: Settings,
        extra: Callable[[], dict[str, dict[str, Any]]] | None = None,
    ) -> None:
        self.bus = bus
        self.settings = settings
        # Statuses the service knows by itself (the cockpit's player), merged in.
        self.extra = extra
        self._task: asyncio.Task[None] | None = None
        self._client: httpx.AsyncClient | None = None

    async def start(self) -> None:
        self._client = httpx.AsyncClient(timeout=self.settings.http_timeout_ms / 1000.0)
        self._task = asyncio.create_task(
            poll_forever("health", self.settings.health_poll_sec, self.check_once)
        )

    async def stop(self) -> None:
        if self._task is not None:
            self._task.cancel()
            await asyncio.gather(self._task, return_exceptions=True)
        if self._client is not None:
            await self._client.aclose()

    async def check_once(self) -> None:
        assert self._client is not None
        s = self.settings
        prefix = s.mimamori_api_prefix.rstrip("/")
        checks = {
            "tension": f"{s.tension_base_url}/healthz",
            "mimamori": f"{s.mimamori_base_url}/healthz",
            "recommender": f"{s.recommender_base_url}/healthz",
            "observation": f"{s.mimamori_base_url}{prefix}/playback/observation/status",
            "intervention": f"{s.mimamori_base_url}{prefix}/intervention/active",
            "spotify": f"{s.mimamori_base_url}{prefix}/player/token",
        }
        results = await asyncio.gather(*(self._check(name, url) for name, url in checks.items()))
        services = dict(results)
        if self.extra is not None:
            services.update(self.extra())
        self.bus.publish("system.health", {"services": services})

    async def _check(self, name: str, url: str) -> tuple[str, dict[str, Any]]:
        assert self._client is not None
        # The token check waits on the recommender (and its fallback) inside mimamori.
        timeout = self.settings.mimamori_timeout_ms / 1000.0 if name == "spotify" else None
        try:
            if timeout is None:
                response = await self._client.get(url)
            else:
                response = await self._client.get(url, timeout=timeout)
        except Exception as exc:  # noqa: BLE001 - any failure means unreachable
            return name, {"status": "down", "detail": type(exc).__name__}
        if name == "spotify":
            return name, _spotify_status(response)
        if response.status_code != 200:
            return name, {"status": "down", "detail": f"HTTP {response.status_code}"}
        if name in {"observation", "intervention"}:
            body = response.json()
            if not body.get("enabled"):
                return name, {"status": "off", "detail": "disabled"}
            if name == "observation" and not body.get("running"):
                return name, {"status": "degraded", "detail": "not running"}
        return name, {"status": "ok", "detail": None}


def _spotify_status(response: httpx.Response) -> dict[str, Any]:
    """mimamori's /player/token, read for its status only (the token is not kept)."""
    if response.status_code == 200:
        return {"status": "ok", "detail": None}
    if response.status_code == 404:
        return {"status": "off", "detail": "not logged in"}
    if response.status_code == 409:
        return {"status": "degraded", "detail": "missing playback scopes"}
    return {"status": "down", "detail": f"HTTP {response.status_code}"}
