from __future__ import annotations

from app.adapters.player_client import PlayerClient
from app.infra.idempotency import InMemoryIdempotencyStore
from app.schemas.request_models import MusicPlaybackExecuteRequest
from app.schemas.response_models import MusicPlaybackExecuteResponse
from app.services.playback_observation.service import (
    SystemPlaybackBinding,
    get_observation_service,
)


_idempotency_store = InMemoryIdempotencyStore()


class PlaybackService:
    def __init__(self) -> None:
        self._player = PlayerClient()

    async def execute(
        self,
        payload: MusicPlaybackExecuteRequest,
        *,
        binding: SystemPlaybackBinding | None = None,
    ) -> MusicPlaybackExecuteResponse:
        key = payload.idempotency_key or f"{payload.context_id}:{payload.action}:{payload.track_id}"
        acquired = await _idempotency_store.acquire(key=key, ttl_sec=120)
        if not acquired:
            return MusicPlaybackExecuteResponse(
                context_id=payload.context_id,
                result="failed",
                provider_status="error",
                action_executed="none",
                latency_ms=0,
                message="idempotency conflict",
                idempotency_key=key,
            )

        if payload.action in {"play", "switch"} and not payload.track_id:
            return MusicPlaybackExecuteResponse(
                context_id=payload.context_id,
                result="failed",
                provider_status="error",
                action_executed="none",
                latency_ms=0,
                message="track_id required for play/switch",
                idempotency_key=key,
            )

        if not payload.policy_constraints.autoplay_allowed and payload.autoplay:
            return MusicPlaybackExecuteResponse(
                context_id=payload.context_id,
                result="skipped_by_policy",
                provider_status="success",
                action_executed="none",
                latency_ms=0,
                message="autoplay blocked by policy",
                idempotency_key=key,
            )

        if payload.action in {"play", "switch"}:
            # Tell the observer this playback came from us, so the outgoing
            # track is graded as replaced rather than skipped by the driver.
            observer = get_observation_service()
            if observer is not None:
                observer.note_system_playback(payload.track_id, binding=binding)

        if payload.action == "pause":
            result = await self._player.pause(
                payload.device_id,
                driver_id=payload.driver_id,
            )
        elif payload.action == "play":
            result = await self._player.play(
                payload.device_id,
                payload.track_id or "",
                driver_id=payload.driver_id,
            )
        else:
            result = await self._player.switch(
                payload.device_id,
                payload.track_id or "",
                driver_id=payload.driver_id,
            )

        return MusicPlaybackExecuteResponse(
            context_id=payload.context_id,
            result="ok" if result.ok else "failed",
            provider_status=result.provider_status,
            action_executed=payload.action if result.ok else "none",
            track_id=payload.track_id,
            latency_ms=result.latency_ms,
            message=result.message,
            idempotency_key=key,
        )

