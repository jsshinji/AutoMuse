"""A-I-02: POST /poc/music/decision integration (FastAPI TestClient).

The remote recommender client is mocked via a FastAPI dependency override so
the endpoint can be exercised without a running recommender service.
"""

from __future__ import annotations

from unittest.mock import AsyncMock

import pytest
from fastapi.testclient import TestClient

from app.api.routes_decision import get_service
from app.main import app
from app.services.decision_service import DecisionService
from builders import make_recommender_response


def _decision_body() -> dict:
    return {
        "context_id": "ctx-api-0001",
        "timestamp_utc": "2026-06-16T12:00:00Z",
        "intent": "music_mood_regulation",
        "event_type": "stress_high",
        "execution_mode": "autoplay",
        "policy_constraints": {"avoid_high_arousal": True, "autoplay_allowed": True},
        "user_profile": {
            "driver_id": "driver_001",
            "age_band": "30-39",
            "music_preferences": {
                "preferred_genres": ["jazz"],
                "disliked_genres": ["hard_metal"],
                "familiar_artists": ["artist_a"],
            },
            "driving_preferences": {
                "prefers_calm_voice": True,
                "music_during_highway": True,
            },
        },
        "current_state": {
            "emotion": {"label": "anxious", "score": 0.7},
            "fatigue": {"score": 0.3},
            "stress": {"score": 0.68},
            "vitals": {"heart_rate_bpm": 90},
        },
        "driving_context": {
            "road_type": "urban",
            "speed_kmh": 40,
            "traffic_density": "low",
            "continuous_drive_min": 20,
        },
        "environment": {"weather": "clear", "local_time": "19:20", "cabin_mode": "normal"},
    }


def _stub_service(recommender_response=None) -> DecisionService:
    svc = DecisionService()
    svc._recommender = AsyncMock()
    svc._recommender.decide = AsyncMock(
        return_value=recommender_response or make_recommender_response()
    )
    svc._repo = AsyncMock()
    svc._repo.save_snapshot_and_items = AsyncMock(return_value=None)
    return svc


@pytest.fixture
def client():
    c = TestClient(app)
    yield c
    app.dependency_overrides.clear()


def test_decision_happy_path(client: TestClient) -> None:
    app.dependency_overrides[get_service] = lambda: _stub_service()
    response = client.post("/poc/music/decision", json=_decision_body())

    assert response.status_code == 200
    data = response.json()
    assert data["context_id"] == "ctx-api-0001"
    assert data["decision"]["target_effect"] == "calm_down"
    assert len(data["recommendations"]) == 1
    assert data["degraded"] is False


def test_decision_degraded_when_no_candidates(client: TestClient) -> None:
    app.dependency_overrides[get_service] = lambda: _stub_service(
        make_recommender_response(recommendations=[])
    )
    response = client.post("/poc/music/decision", json=_decision_body())

    assert response.status_code == 200
    data = response.json()
    assert data["degraded"] is True
    assert data["playback_action"]["action"] == "none"


def test_decision_validation_error_returns_400(client: TestClient) -> None:
    body = _decision_body()
    del body["current_state"]  # required field missing
    response = client.post("/poc/music/decision", json=body)

    assert response.status_code == 400
    assert response.json()["error"]["code"] == "VALIDATION_ERROR"


def test_decision_bad_enum_returns_400(client: TestClient) -> None:
    body = _decision_body()
    body["event_type"] = "not_a_real_event"
    response = client.post("/poc/music/decision", json=body)

    assert response.status_code == 400
