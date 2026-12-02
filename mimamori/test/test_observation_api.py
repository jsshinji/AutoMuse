"""A-I-04: POST /poc/music/observation/ingest integration.

Downstream feedback persistence requires a DB, but ObservationService treats
it as best-effort, so the endpoint returns ``accepted`` even without one.
"""

from __future__ import annotations

from fastapi.testclient import TestClient

from app.main import app


def _body(**overrides) -> dict:
    payload = {
        "context_id": "ctx-obsapi-001",
        "observe_at_sec": 30,
        "current_state_delta": {
            "heart_rate_bpm_delta": -4.0,
            "stress_score_delta": -0.15,
            "emotion_score_delta": 0.1,
        },
        "user_action": "accept",
    }
    payload.update(overrides)
    return payload


def test_observation_accepted() -> None:
    client = TestClient(app)
    response = client.post("/poc/music/observation/ingest", json=_body())
    assert response.status_code == 200
    data = response.json()
    assert data["result"] == "accepted"
    assert data["observe_at_sec"] == 30


def test_observation_accepts_120s_window() -> None:
    client = TestClient(app)
    response = client.post(
        "/poc/music/observation/ingest", json=_body(observe_at_sec=120)
    )
    assert response.status_code == 200
    assert response.json()["observe_at_sec"] == 120


def test_invalid_observe_at_sec_returns_400() -> None:
    client = TestClient(app)
    response = client.post(
        "/poc/music/observation/ingest", json=_body(observe_at_sec=60)
    )
    assert response.status_code == 400


def test_invalid_user_action_returns_400() -> None:
    client = TestClient(app)
    response = client.post(
        "/poc/music/observation/ingest", json=_body(user_action="love_it")
    )
    assert response.status_code == 400
