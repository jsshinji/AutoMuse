"""A-I-03: POST /poc/music/playback/execute integration.

No Spotify token is configured in the test environment, so the SpotifyClient
falls back to its mock playback path. These tests therefore exercise the real
PlaybackService end-to-end without any external call.
"""

from __future__ import annotations

from fastapi.testclient import TestClient

from app.main import app


def _body(**overrides) -> dict:
    payload = {
        "context_id": "ctx-pbapi-001",
        "device_id": "web-sdk-device-001",
        "action": "play",
        "track_id": "spotify:track:001",
        "autoplay": True,
        "policy_constraints": {"avoid_high_arousal": False, "autoplay_allowed": True},
        "idempotency_key": "k-pbapi-001",
    }
    payload.update(overrides)
    return payload


def test_play_returns_ok_via_mock() -> None:
    client = TestClient(app)
    response = client.post("/poc/music/playback/execute", json=_body())
    assert response.status_code == 200
    data = response.json()
    assert data["result"] == "ok"
    assert data["action_executed"] == "play"
    assert data["provider_status"] == "success"


def test_autoplay_blocked_by_policy() -> None:
    client = TestClient(app)
    response = client.post(
        "/poc/music/playback/execute",
        json=_body(
            context_id="ctx-pbapi-policy",
            idempotency_key="k-pbapi-policy",
            policy_constraints={"avoid_high_arousal": False, "autoplay_allowed": False},
        ),
    )
    assert response.status_code == 200
    assert response.json()["result"] == "skipped_by_policy"


def test_play_without_track_id_fails() -> None:
    client = TestClient(app)
    response = client.post(
        "/poc/music/playback/execute",
        json=_body(
            context_id="ctx-pbapi-notrk",
            idempotency_key="k-pbapi-notrk",
            track_id=None,
        ),
    )
    assert response.status_code == 200
    assert response.json()["result"] == "failed"


def test_duplicate_idempotency_key_conflict() -> None:
    client = TestClient(app)
    body = _body(context_id="ctx-pbapi-dup", idempotency_key="k-pbapi-dup")
    first = client.post("/poc/music/playback/execute", json=body)
    second = client.post("/poc/music/playback/execute", json=body)
    assert first.json()["result"] == "ok"
    assert second.json()["result"] == "failed"
    assert second.json()["message"] == "idempotency conflict"


def test_invalid_action_returns_400() -> None:
    client = TestClient(app)
    response = client.post(
        "/poc/music/playback/execute",
        json=_body(action="rewind", idempotency_key="k-pbapi-bad"),
    )
    assert response.status_code == 400
