"""A-U-05: PlaybackService.execute (FR-04 play / pause / switch + idempotency).

The PlayerClient (which would reach Spotify) is replaced with a mock so these
tests exercise only the service's validation, policy and idempotency logic.

Note: PlaybackService uses a module-level idempotency store, so each test uses
a unique context_id / idempotency_key to stay isolated.
"""

from __future__ import annotations

from unittest.mock import AsyncMock
from uuid import UUID

import pytest

from app.adapters.player_client import PlayerCommandResult
from app.schemas.request_models import MusicPlaybackExecuteRequest
from app.services.playback_service import PlaybackService
from app.services.playback_observation.service import SystemPlaybackBinding


def _service(*, ok: bool = True) -> PlaybackService:
    svc = PlaybackService()
    result = PlayerCommandResult(
        ok=ok,
        latency_ms=12,
        provider_status="success" if ok else "error",
        message="done" if ok else "boom",
    )
    svc._player = AsyncMock()
    svc._player.play = AsyncMock(return_value=result)
    svc._player.pause = AsyncMock(return_value=result)
    svc._player.switch = AsyncMock(return_value=result)
    return svc


def _request(**overrides) -> MusicPlaybackExecuteRequest:
    payload = {
        "context_id": "ctx-pb-default",
        "device_id": "device-1",
        "action": "play",
        "track_id": "spotify:track:001",
        "autoplay": True,
        "policy_constraints": {"avoid_high_arousal": False, "autoplay_allowed": True},
    }
    payload.update(overrides)
    return MusicPlaybackExecuteRequest.model_validate(payload)


@pytest.mark.asyncio
async def test_play_happy_path() -> None:
    svc = _service(ok=True)
    resp = await svc.execute(_request(context_id="ctx-pb-happy", idempotency_key="k-happy"))
    assert resp.result == "ok"
    assert resp.action_executed == "play"
    assert resp.provider_status == "success"
    assert resp.latency_ms == 12
    svc._player.play.assert_awaited_once()


@pytest.mark.asyncio
async def test_default_idempotency_key_is_generated() -> None:
    svc = _service()
    resp = await svc.execute(
        _request(context_id="ctx-pb-key", track_id="spotify:track:777")
    )
    assert resp.idempotency_key == "ctx-pb-key:play:spotify:track:777"


@pytest.mark.asyncio
async def test_duplicate_key_returns_conflict() -> None:
    svc = _service()
    first = await svc.execute(_request(context_id="ctx-pb-dup", idempotency_key="k-dup"))
    second = await svc.execute(_request(context_id="ctx-pb-dup", idempotency_key="k-dup"))
    assert first.result == "ok"
    assert second.result == "failed"
    assert second.message == "idempotency conflict"


@pytest.mark.asyncio
async def test_play_without_track_id_fails() -> None:
    svc = _service()
    resp = await svc.execute(
        _request(context_id="ctx-pb-notrk", track_id=None, idempotency_key="k-notrk")
    )
    assert resp.result == "failed"
    assert resp.message == "track_id required for play/switch"
    svc._player.play.assert_not_awaited()


@pytest.mark.asyncio
async def test_autoplay_blocked_by_policy() -> None:
    svc = _service()
    resp = await svc.execute(
        _request(
            context_id="ctx-pb-policy",
            idempotency_key="k-policy",
            autoplay=True,
            policy_constraints={"avoid_high_arousal": False, "autoplay_allowed": False},
        )
    )
    assert resp.result == "skipped_by_policy"
    assert resp.action_executed == "none"
    svc._player.play.assert_not_awaited()


@pytest.mark.asyncio
async def test_pause_does_not_require_track_id() -> None:
    svc = _service()
    resp = await svc.execute(
        _request(
            context_id="ctx-pb-pause",
            action="pause",
            track_id=None,
            idempotency_key="k-pause",
        )
    )
    assert resp.result == "ok"
    svc._player.pause.assert_awaited_once()


@pytest.mark.asyncio
async def test_switch_uses_switch_command() -> None:
    svc = _service()
    resp = await svc.execute(
        _request(context_id="ctx-pb-switch", action="switch", idempotency_key="k-switch")
    )
    assert resp.result == "ok"
    assert resp.action_executed == "switch"
    svc._player.switch.assert_awaited_once()


@pytest.mark.asyncio
async def test_provider_failure_returns_failed() -> None:
    svc = _service(ok=False)
    resp = await svc.execute(
        _request(context_id="ctx-pb-fail", idempotency_key="k-fail")
    )
    assert resp.result == "failed"
    assert resp.action_executed == "none"
    assert resp.provider_status == "error"


@pytest.mark.asyncio
async def test_intervention_binding_is_forwarded_to_the_observer(monkeypatch) -> None:
    class FakeObservation:
        def __init__(self) -> None:
            self.notes = []

        def note_system_playback(self, track_id, *, binding=None) -> None:
            self.notes.append((track_id, binding))

    observer = FakeObservation()
    monkeypatch.setattr(
        "app.services.playback_service.get_observation_service",
        lambda: observer,
    )
    binding = SystemPlaybackBinding(
        track_id="spotify:track:001",
        context_id="ctx-pb-binding",
        driver_id="driver_001",
        target_effect="calm_down",
        intervention_id=UUID("77777777-7777-7777-7777-777777777777"),
        attempt_no=2,
    )
    service = _service()

    response = await service.execute(
        _request(context_id="ctx-pb-binding", idempotency_key="k-binding"),
        binding=binding,
    )

    assert response.result == "ok"
    assert observer.notes == [("spotify:track:001", binding)]
