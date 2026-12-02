"""Operations on mimamori on behalf of the screens: playback, feedback, presets.

This is what the Gradio mock trigger screen and the player test page did, moved
behind the BFF so the screens only talk to one origin (ADR 0002). The Spotify
Web Playback SDK itself runs in the cockpit's browser; it reports its device and
state here, and every command goes to mimamori's existing endpoints:

- ``GET  /player/token``                 token for the SDK
- ``POST /playback/execute``             play / pause on the cockpit's device
- ``POST /playback/observation/stop``    "the driver skipped this", before moving on
- ``POST /observation/ingest``           feedback, by the driver or automatic
- ``POST /decision``                     operator presets

Everything here is live-only. In replay nothing is sent anywhere (architecture §4).
"""

from __future__ import annotations

import asyncio
import logging
import time
from collections.abc import Awaitable, Callable
from typing import Any, Literal

import httpx

from tan_ui.bus import EventBus
from tan_ui.events import iso, utc_now
from tan_ui.live import map_decision
from tan_ui.presets import PRESETS, build_decision_request
from tan_ui.settings import Settings

logger = logging.getLogger(__name__)

# The observation contract only knows these two checkpoints (seconds of play).
CHECKPOINTS = (30, 120)
# A cockpit that has not reported for this long is treated as gone.
PLAYER_STALE_SEC = 90.0
DECISION_TIMEOUT_SEC = 35.0

FeedbackKind = Literal["accept", "skip"]


class ActionError(Exception):
    def __init__(self, status: int, detail: Any) -> None:
        super().__init__(str(detail))
        self.status = status
        self.detail = detail


def nearest_checkpoint(position_ms: int | None) -> int:
    """A tap is filed at whichever checkpoint it is nearer to (player test page rule)."""
    seconds = max(0, round((position_ms or 0) / 1000))
    return 30 if seconds < 75 else 120


def auto_action(playback: dict[str, Any] | None, track_id: str) -> tuple[str, bool, int]:
    """What an automatic observation reports: (user_action, is_playing, position_ms)."""
    if not playback or not playback.get("track_id"):
        return "skip", False, 0
    is_playing = bool(playback.get("is_playing"))
    position = int(playback.get("position_ms") or 0)
    if playback["track_id"] == track_id:
        return ("accept" if is_playing else "skip"), is_playing, position
    return "manual_change", is_playing, position


class PlayerController:
    def __init__(
        self,
        bus: EventBus,
        settings: Settings,
        client: httpx.AsyncClient,
        *,
        sleep: Callable[[float], Awaitable[None]] = asyncio.sleep,
        monotonic: Callable[[], float] = time.monotonic,
    ) -> None:
        self.bus = bus
        self.settings = settings
        self.client = client
        self.prefix = settings.mimamori_api_prefix.rstrip("/")
        self._sleep = sleep
        self._monotonic = monotonic
        self.device_id: str | None = None
        self.ready = False
        self._last_report: float | None = None
        self._auto_generation = 0
        self._auto_tasks: set[asyncio.Task[None]] = set()
        # (context_id, checkpoint) the driver already answered.
        self._answered: set[tuple[str, int]] = set()

    async def aclose(self) -> None:
        self.cancel_auto_observation()
        await asyncio.gather(*self._auto_tasks, return_exceptions=True)
        await self.client.aclose()

    # --- status -------------------------------------------------------------

    def config(self) -> dict[str, Any]:
        return_url = f"http://{self.settings.host}:{self.settings.port}/operator"
        return {
            "driver_id": self.settings.driver_id,
            "spotify_login_url": (
                f"{self.settings.mimamori_base_url}{self.prefix}/player/login"
                f"?{httpx.QueryParams({'driver_id': self.settings.driver_id, 'return_url': return_url})}"
            ),
            "presets": [
                {"id": p.id, "label": p.label, "description": p.description}
                for p in PRESETS.values()
            ],
        }

    def player_health(self) -> dict[str, dict[str, Any]]:
        if not self.device_id or self._last_report is None:
            return {"player": {"status": "off", "detail": "cockpit not connected"}}
        if self._monotonic() - self._last_report > PLAYER_STALE_SEC:
            return {"player": {"status": "degraded", "detail": "no report from cockpit"}}
        if not self.ready:
            return {"player": {"status": "degraded", "detail": "device not ready"}}
        return {"player": {"status": "ok", "detail": None}}

    # --- reports from the cockpit ------------------------------------------

    def report(self, body: dict[str, Any]) -> None:
        """The SDK's device and playback state, as the cockpit sees it."""
        self._last_report = self._monotonic()
        self.ready = bool(body.get("ready")) and bool(body.get("device_id"))
        # A cockpit whose SDK lost its device must not keep receiving commands.
        self.device_id = body.get("device_id") if self.ready else None
        if not self._is_live() or not body.get("track_id"):
            return
        self.bus.publish(
            "playback.state",
            {
                "track_id": body["track_id"],
                "title": body.get("title") or "",
                "artist": body.get("artist") or "",
                "image_url": body.get("image_url"),
                "is_playing": bool(body.get("is_playing")),
                "position_ms": int(body.get("position_ms") or 0),
                "duration_ms": int(body.get("duration_ms") or 0),
            },
        )

    # --- spotify token -------------------------------------------------------

    async def token(self) -> dict[str, Any]:
        try:
            response = await self.client.get(
                f"{self.prefix}/player/token", params={"driver_id": self.settings.driver_id}
            )
        except httpx.HTTPError as exc:
            raise ActionError(502, f"mimamori unreachable: {type(exc).__name__}") from exc
        if response.status_code == 404:
            raise ActionError(404, "spotify_not_logged_in")
        if response.status_code == 409:
            raise ActionError(409, _detail(response))
        if response.status_code != 200:
            raise ActionError(502, f"mimamori HTTP {response.status_code}")
        body = response.json()
        return {
            "access_token": body.get("access_token"),
            "expires_in": body.get("expires_in"),
            "source": body.get("source"),
        }

    # --- playback ------------------------------------------------------------

    async def play(
        self, track_id: str | None = None, context_id: str | None = None
    ) -> dict[str, Any]:
        self._require_live()
        device_id = self._require_device()
        decision = self.bus.state.decision or {}
        track_id = track_id or decision.get("playback_track_id") or _first_track(decision)
        if not track_id:
            raise ActionError(409, "no track to play")
        context_id = context_id or decision.get("context_id") or _make_context_id("ctx-ui-play")
        result = await self._execute("play", context_id, device_id, track_id)
        self._arm_auto_observation(context_id, track_id)
        return result

    async def pause(self) -> dict[str, Any]:
        self._require_live()
        device_id = self._require_device()
        context_id = (self.bus.state.decision or {}).get("context_id") or _make_context_id(
            "ctx-ui-pause"
        )
        return await self._execute("pause", context_id, device_id, None)

    async def step(self, direction: Literal[1, -1]) -> dict[str, Any]:
        """Next or previous recommendation. Forward counts as the driver skipping."""
        self._require_live()
        self._require_device()
        decision = self.bus.state.decision or {}
        tracks = [r["track_id"] for r in decision.get("recommendations") or [] if r.get("track_id")]
        if not tracks:
            raise ActionError(409, "no recommendations")
        playback = self.bus.state.playback or {}
        current = playback.get("track_id")
        index = tracks.index(current) if current in tracks else 0
        target = tracks[(index + direction) % len(tracks)]
        if direction > 0:
            await self._report_skip(playback.get("position_ms"))
        return await self.play(target, decision.get("context_id"))

    async def reset(self) -> dict[str, Any]:
        """Stop playback and end the observation session: back to standby."""
        self._require_live()
        self.cancel_auto_observation()
        paused: dict[str, Any] | None = None
        if self.device_id:
            try:
                paused = await self.pause()
            except ActionError as exc:
                logger.warning("reset: pause failed: %s", exc.detail)
        try:
            await self.client.post(
                f"{self.prefix}/playback/observation/stop", json={"end_reason": "stopped"}
            )
        except httpx.HTTPError as exc:
            logger.warning("reset: observation stop failed: %s", exc)
        return {"paused": paused is not None}

    # --- feedback -------------------------------------------------------------

    async def feedback(
        self,
        kind: FeedbackKind,
        *,
        position_ms: int | None = None,
        is_playing: bool | None = None,
    ) -> dict[str, Any]:
        self._require_live()
        decision = self.bus.state.decision or {}
        context_id = decision.get("context_id")
        if not context_id:
            raise ActionError(409, "no decision to give feedback on")
        playback = self.bus.state.playback or {}
        if position_ms is None:
            position_ms = int(playback.get("position_ms") or 0)
        if is_playing is None:
            is_playing = bool(playback.get("is_playing"))
        checkpoint = nearest_checkpoint(position_ms)
        track_id = playback.get("track_id") or decision.get("playback_track_id")
        result = await self._ingest(
            context_id=context_id,
            checkpoint=checkpoint,
            action=kind,
            source="manual",
            track_id=track_id,
            is_playing=is_playing,
            position_ms=position_ms,
        )
        self._answered.add((context_id, checkpoint))
        outcome: dict[str, Any] = {"result": result, "observe_at_sec": checkpoint}
        if kind == "skip":
            # The feedback is recorded either way; failing to move on is separate.
            try:
                await self.step(1)
                outcome["next"] = "ok"
            except ActionError as exc:
                outcome["next"] = str(exc.detail)
        return outcome

    # --- presets ----------------------------------------------------------------

    async def trigger(self, preset_id: str) -> dict[str, Any]:
        self._require_live()
        preset = PRESETS.get(preset_id)
        if preset is None:
            raise ActionError(404, f"unknown preset: {preset_id}")
        request = build_decision_request(preset, driver_id=self.settings.driver_id)
        try:
            response = await self.client.post(
                f"{self.prefix}/decision", json=request, timeout=DECISION_TIMEOUT_SEC
            )
        except httpx.HTTPError as exc:
            raise ActionError(502, f"mimamori unreachable: {type(exc).__name__}") from exc
        if response.status_code != 200:
            raise ActionError(
                502, {"mimamori_status": response.status_code, "detail": _detail(response)}
            )
        data = map_decision(response.json(), event_type=request["event_type"], preset=preset.id)
        self.bus.publish("decision.created", data)
        await self.on_decision(data, True)
        return {
            "context_id": data["context_id"],
            "target_effect": data["target_effect"],
            "autoplay": data["autoplay"],
            "recommendations": len(data["recommendations"]),
            "player_connected": bool(self.device_id),
        }

    async def on_decision(self, data: dict[str, Any], fresh: bool) -> None:
        """Start the selected track when mimamori said to autoplay a new decision."""
        if not fresh or not data.get("autoplay") or data.get("playback_action") != "play":
            return
        if not self._is_live() or not self.device_id:
            logger.info("autoplay skipped for %s: no cockpit player", data.get("context_id"))
            return
        try:
            await self.play(data.get("playback_track_id"), data.get("context_id"))
        except ActionError as exc:
            logger.warning("autoplay failed for %s: %s", data.get("context_id"), exc.detail)

    # --- automatic observation -----------------------------------------------

    def cancel_auto_observation(self) -> None:
        self._auto_generation += 1
        for task in self._auto_tasks:
            task.cancel()

    def _arm_auto_observation(self, context_id: str, track_id: str) -> None:
        self.cancel_auto_observation()
        # Answers belong to the play they were given in (the player page clears
        # them on every play too): a new track gets its own checkpoints.
        self._answered.clear()
        generation = self._auto_generation
        task = asyncio.create_task(self._auto_observe(generation, context_id, track_id))
        self._auto_tasks.add(task)
        task.add_done_callback(self._auto_tasks.discard)

    async def _auto_observe(self, generation: int, context_id: str, track_id: str) -> None:
        try:
            response = await self.client.get(f"{self.prefix}/player/config")
            enabled = response.status_code == 200 and bool(
                response.json().get("auto_observation_enabled")
            )
        except httpx.HTTPError:
            enabled = False
        if not enabled:
            return
        elapsed = 0
        for checkpoint in CHECKPOINTS:
            await self._sleep(checkpoint - elapsed)
            elapsed = checkpoint
            if generation != self._auto_generation or not self._is_live():
                return
            if (context_id, checkpoint) in self._answered:
                # The driver's own answer for this checkpoint is the one to keep.
                continue
            action, is_playing, position = auto_action(self.bus.state.playback, track_id)
            try:
                await self._ingest(
                    context_id=context_id,
                    checkpoint=checkpoint,
                    action=action,
                    source="auto",
                    track_id=track_id,
                    is_playing=is_playing,
                    position_ms=position,
                )
            except ActionError as exc:
                logger.warning("auto observation @%ss failed: %s", checkpoint, exc.detail)

    # --- mimamori calls ---------------------------------------------------------

    async def _execute(
        self, action: str, context_id: str, device_id: str, track_id: str | None
    ) -> dict[str, Any]:
        payload = {
            "context_id": context_id,
            "driver_id": self.settings.driver_id,
            "device_id": device_id,
            "action": action,
            "track_id": track_id,
            "autoplay": True,
            "policy_constraints": {"avoid_high_arousal": True, "autoplay_allowed": True},
            "idempotency_key": f"{context_id}:{action}:ui:{time.time_ns()}",
        }
        try:
            response = await self.client.post(f"{self.prefix}/playback/execute", json=payload)
        except httpx.HTTPError as exc:
            raise ActionError(502, f"mimamori unreachable: {type(exc).__name__}") from exc
        if response.status_code != 200:
            raise ActionError(
                502, {"mimamori_status": response.status_code, "detail": _detail(response)}
            )
        body = response.json()
        if body.get("result") != "ok":
            raise ActionError(502, {"result": body.get("result"), "message": body.get("message")})
        return {
            "result": body.get("result"),
            "provider_status": body.get("provider_status"),
            "track_id": body.get("track_id"),
        }

    async def _report_skip(self, position_ms: int | None) -> None:
        # Without this the next play reads as system-initiated and the outgoing
        # track is graded "replaced" instead of skipped (player test page note).
        try:
            await self.client.post(
                f"{self.prefix}/playback/observation/stop",
                json={"end_reason": "user_skip", "position_ms": max(0, int(position_ms or 0))},
            )
        except httpx.HTTPError as exc:
            logger.warning("skip report failed: %s", exc)

    async def _ingest(
        self,
        *,
        context_id: str,
        checkpoint: int,
        action: str,
        source: Literal["manual", "auto"],
        track_id: str | None,
        is_playing: bool,
        position_ms: int,
    ) -> str:
        payload = {
            "context_id": context_id,
            "observe_at_sec": checkpoint,
            "user_action": action,
            "source": source,
            "playback_snapshot": {
                "is_playing": is_playing,
                "track_id": track_id,
                "position_ms": max(0, int(position_ms)),
            },
        }
        try:
            response = await self.client.post(f"{self.prefix}/observation/ingest", json=payload)
        except httpx.HTTPError as exc:
            raise ActionError(502, f"mimamori unreachable: {type(exc).__name__}") from exc
        if response.status_code != 200:
            raise ActionError(
                502, {"mimamori_status": response.status_code, "detail": _detail(response)}
            )
        result = response.json().get("result", "accepted")
        if self._is_live():
            self.bus.publish(
                "feedback.sent",
                {
                    "context_id": context_id,
                    "kind": action,
                    "source": source,
                    "track_id": track_id,
                    "observe_at_sec": checkpoint,
                    "result": result,
                },
            )
        return result

    # --- guards --------------------------------------------------------------------

    def _is_live(self) -> bool:
        return self.bus.state.source.mode == "live"

    def _require_live(self) -> None:
        if not self._is_live():
            raise ActionError(409, "replay_mode")

    def _require_device(self) -> str:
        if not self.device_id:
            raise ActionError(409, "player_not_connected")
        return self.device_id


def _first_track(decision: dict[str, Any]) -> str | None:
    recommendations = decision.get("recommendations") or []
    return recommendations[0].get("track_id") if recommendations else None


def _make_context_id(prefix: str) -> str:
    return f"{prefix}-{iso(utc_now()).replace('-', '').replace(':', '').replace('.', '')}"


def _detail(response: httpx.Response) -> Any:
    try:
        body = response.json()
    except ValueError:
        return response.text[:200]
    return body.get("detail", body) if isinstance(body, dict) else body
