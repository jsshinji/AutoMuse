from __future__ import annotations

from app.schemas.recommender_service_models import RecommendationDecideResponse


def test_decide_response_accepts_new_candidate_source_string() -> None:
    payload = {
        "request_id": "ctx-001",
        "recommendation_id": "rec-001",
        "candidate_source": "graph_rag_v2",
        "degraded": False,
        "confidence": 0.8,
        "recommendations": [],
        "trace": {},
    }

    response = RecommendationDecideResponse.model_validate(payload)
    assert response.candidate_source == "graph_rag_v2"


def test_decide_response_normalizes_invalid_candidate_source_to_none() -> None:
    payload = {
        "request_id": "ctx-001",
        "recommendation_id": "rec-001",
        "candidate_source": 123,
        "degraded": False,
        "confidence": 0.8,
        "recommendations": [],
        "trace": {},
    }

    response = RecommendationDecideResponse.model_validate(payload)
    assert response.candidate_source == "none"

