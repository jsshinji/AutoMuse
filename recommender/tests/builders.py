"""Test data builders for the TAN_recommender service."""

from __future__ import annotations

from typing import Any

from tan_recommender.application.recommendation_v2.models import RetrievedCandidate
from tan_recommender.application.recommendation_v2.reranker import RerankResult
from tan_recommender.infrastructure.vector_store.chroma_store import VectorMatch
from tan_recommender.schemas.recommender_service_models import (
    RecommendationDecideRequest,
    RecommendationFeedbackRequest,
    RecommendationFeedbackStateDelta,
)


def make_decide_request(
    *,
    request_id: str = "ctx-test-0001",
    context_id: str = "ctx-test-0001",
    driver_id: str = "driver_001",
    target_effect: str = "calm_down",
    event_type: str = "stress_high",
    limit: int = 3,
    allowed_sources: list[str] | None = None,
    preferred_genres: list[str] | None = None,
    disliked_genres: list[str] | None = None,
    unsafe_scene: bool = False,
) -> RecommendationDecideRequest:
    payload: dict[str, Any] = {
        "request_id": request_id,
        "context_id": context_id,
        "driver_id": driver_id,
        "target_effect": target_effect,
        "event_type": event_type,
        "safety_context": {
            "unsafe_scene": unsafe_scene,
            "avoid_high_arousal": False,
            "autoplay_allowed": True,
        },
        "music_preferences": {
            "preferred_genres": preferred_genres if preferred_genres is not None else ["jazz", "lofi"],
            "disliked_genres": disliked_genres if disliked_genres is not None else ["hard_metal"],
            "familiar_artists": ["artist_a"],
        },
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
            "speed_kmh": 40.0,
            "continuous_drive_min": 20,
            "weather": "clear",
            "cabin_mode": "normal",
            "local_time": "12:00",
        },
        "candidate_policy": {
            "limit": limit,
            "allowed_sources": allowed_sources
            if allowed_sources is not None
            else ["item_cf", "cf_seed_fallback", "spotify_search_fallback"],
        },
    }
    return RecommendationDecideRequest.model_validate(payload)


def make_retrieved_candidate(
    *,
    track_id: str = "spotify:track:001",
    title: str = "Evening Drive",
    artist: str = "artist_a",
    score: float = 0.9,
    genres: tuple[str, ...] = (),
) -> RetrievedCandidate:
    return RetrievedCandidate(
        track_id=track_id,
        title=title,
        artist=artist,
        album="PoC Mock",
        image_url=None,
        external_url=None,
        score=score,
        score_detail={"semantic_similarity": score},
        why="chroma semantic match",
        genres=genres,
    )


def make_rerank_result(
    *,
    candidates: list[RetrievedCandidate] | None = None,
    applied: bool = False,
    reason: str = "disabled",
) -> RerankResult:
    return RerankResult(
        candidates=candidates if candidates is not None else [],
        applied=applied,
        reason=reason,
    )


def make_feedback_request(
    *,
    recommendation_id: str | None = "rec-1",
    context_id: str = "ctx-1",
    driver_id: str = "driver_001",
    track_id: str = "spotify:track:001",
    user_action: str = "accept",
    observe_at_sec: int = 30,
    heart_rate_bpm_delta: float = -3.0,
    stress_score_delta: float = -0.1,
    emotion_score_delta: float = 0.1,
) -> RecommendationFeedbackRequest:
    return RecommendationFeedbackRequest(
        recommendation_id=recommendation_id,
        context_id=context_id,
        driver_id=driver_id,
        track_id=track_id,
        user_action=user_action,
        observe_at_sec=observe_at_sec,
        state_delta=RecommendationFeedbackStateDelta(
            heart_rate_bpm_delta=heart_rate_bpm_delta,
            stress_score_delta=stress_score_delta,
            emotion_score_delta=emotion_score_delta,
        ),
    )


def make_vector_match(
    *,
    track_id: str = "spotify:track:001",
    distance: float | None = 0.1,
    metadata: dict[str, Any] | None = None,
    document: str | None = None,
) -> VectorMatch:
    similarity = (1.0 - distance) if distance is not None else 0.0
    return VectorMatch(
        track_id=track_id,
        similarity=max(0.0, min(1.0, similarity)),
        distance=distance,
        metadata=metadata if metadata is not None else {},
        document=document,
    )
