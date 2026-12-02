"""B-I-02 / B-I-03: /v1/recommendations/decide and /feedback integration.

The orchestrator is mocked via the module-level ``recommendation_service`` so
the endpoints can be exercised without Chroma / OpenAI / DB.
"""

from __future__ import annotations

from unittest.mock import AsyncMock

import pytest
from fastapi.testclient import TestClient

import tan_recommender.app.main as main_mod
from tan_recommender.app.main import app
from tan_recommender.schemas.recommender_service_models import (
    RecommendationCandidate,
    RecommendationDecideResponse,
    RecommenderTrace,
)


def _decide_body() -> dict:
    return {
        "request_id": "ctx-api-1",
        "context_id": "ctx-api-1",
        "driver_id": "driver_001",
        "target_effect": "calm_down",
        "event_type": "stress_high",
        "safety_context": {"unsafe_scene": False, "avoid_high_arousal": False, "autoplay_allowed": True},
        "music_preferences": {"preferred_genres": ["jazz"], "disliked_genres": [], "familiar_artists": []},
        "state_summary": {
            "emotion_label": "calm",
            "emotion_score": 0.4,
            "fatigue_score": 0.2,
            "stress_score": 0.7,
            "heart_rate_bpm": 80,
        },
        "driving_summary": {
            "road_type": "urban",
            "traffic_density": "low",
            "speed_kmh": 40,
            "continuous_drive_min": 20,
            "weather": "clear",
            "cabin_mode": "normal",
            "local_time": "12:00",
        },
        "candidate_policy": {"limit": 3, "allowed_sources": ["item_cf"]},
    }


def _feedback_body(user_action: str = "accept") -> dict:
    return {
        "recommendation_id": "rec-1",
        "context_id": "ctx-api-1",
        "driver_id": "driver_001",
        "track_id": "spotify:track:001",
        "user_action": user_action,
        "observe_at_sec": 30,
        "state_delta": {"heart_rate_bpm_delta": -3, "stress_score_delta": -0.1, "emotion_score_delta": 0.1},
    }


@pytest.fixture
def client(monkeypatch: pytest.MonkeyPatch):
    stub_response = RecommendationDecideResponse(
        request_id="ctx-api-1",
        recommendation_id="rec-ctx-api-1",
        candidate_source="item_cf",
        degraded=False,
        confidence=0.82,
        recommendations=[
            RecommendationCandidate(
                track_id="spotify:track:001",
                title="Evening Drive",
                artist="artist_a",
                score=0.9,
                why="match",
            )
        ],
        trace=RecommenderTrace(strategy="CHROMA_RAG_TOP_N"),
    )
    monkeypatch.setattr(
        main_mod.recommendation_service, "decide", AsyncMock(return_value=stub_response)
    )
    return TestClient(app)


def test_decide_happy_path(client: TestClient) -> None:
    response = client.post("/v1/recommendations/decide", json=_decide_body())
    assert response.status_code == 200
    data = response.json()
    assert data["candidate_source"] == "item_cf"
    assert data["recommendations"][0]["track_id"] == "spotify:track:001"
    assert data["degraded"] is False


def test_decide_validation_error(client: TestClient) -> None:
    body = _decide_body()
    del body["state_summary"]  # required
    response = client.post("/v1/recommendations/decide", json=body)
    assert response.status_code == 422


def test_decide_rejects_unknown_target_effect(client: TestClient) -> None:
    body = _decide_body()
    body["target_effect"] = "make_me_dance"
    response = client.post("/v1/recommendations/decide", json=body)
    assert response.status_code == 422


def test_feedback_maps_accept_to_like() -> None:
    client = TestClient(app)
    response = client.post("/v1/recommendations/feedback", json=_feedback_body("accept"))
    assert response.status_code == 200
    assert response.json()["mapped_action"] == "LIKE"


def test_feedback_maps_manual_change_to_dislike() -> None:
    client = TestClient(app)
    response = client.post("/v1/recommendations/feedback", json=_feedback_body("manual_change"))
    assert response.status_code == 200
    assert response.json()["mapped_action"] == "DISLIKE"
