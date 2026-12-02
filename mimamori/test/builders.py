"""Test data builders for the TAN_mimamori orchestration service.

These helpers produce valid domain objects with sensible defaults so each
test only has to specify the fields it cares about.
"""

from __future__ import annotations

from datetime import datetime, timezone
from typing import Any

from app.schemas.recommender_service_models import (
    RecommendationCandidate,
    RecommendationDecideResponse,
    RecommenderTrace,
)
from app.schemas.request_models import MusicDecisionRequest


def make_decision_request(
    *,
    context_id: str = "ctx-test-0001",
    event_type: str = "stress_high",
    execution_mode: str = "autoplay",
    autoplay_allowed: bool = True,
    avoid_high_arousal: bool = False,
    emotion_label: str = "calm",
    emotion_score: float = 0.4,
    stress_score: float = 0.2,
    fatigue_score: float = 0.2,
    heart_rate_bpm: int = 78,
    road_type: str = "urban",
    speed_kmh: float = 40.0,
    traffic_density: str = "low",
    continuous_drive_min: int = 20,
    weather: str = "clear",
    cabin_mode: str = "normal",
    local_time: str = "12:00",
    preferred_genres: list[str] | None = None,
    disliked_genres: list[str] | None = None,
    familiar_artists: list[str] | None = None,
) -> MusicDecisionRequest:
    """Build a fully-valid ``MusicDecisionRequest``.

    Defaults describe a calm, safe, urban driving scene. Override the knobs to
    drive the rule engine into ``calm_down`` / ``refresh_up`` / ``unsafe_scene``.
    """

    payload: dict[str, Any] = {
        "context_id": context_id,
        "timestamp_utc": datetime(2026, 6, 16, 12, 0, tzinfo=timezone.utc),
        "intent": "music_mood_regulation",
        "event_type": event_type,
        "execution_mode": execution_mode,
        "policy_constraints": {
            "avoid_high_arousal": avoid_high_arousal,
            "autoplay_allowed": autoplay_allowed,
        },
        "user_profile": {
            "driver_id": "driver_001",
            "age_band": "30-39",
            "music_preferences": {
                "preferred_genres": preferred_genres
                if preferred_genres is not None
                else ["jazz", "lofi"],
                "disliked_genres": disliked_genres
                if disliked_genres is not None
                else ["hard_metal"],
                "familiar_artists": familiar_artists
                if familiar_artists is not None
                else ["artist_a"],
            },
            "driving_preferences": {
                "prefers_calm_voice": True,
                "music_during_highway": True,
            },
        },
        "current_state": {
            "emotion": {"label": emotion_label, "score": emotion_score},
            "fatigue": {"score": fatigue_score},
            "stress": {"score": stress_score},
            "vitals": {"heart_rate_bpm": heart_rate_bpm},
        },
        "driving_context": {
            "road_type": road_type,
            "speed_kmh": speed_kmh,
            "traffic_density": traffic_density,
            "continuous_drive_min": continuous_drive_min,
        },
        "environment": {
            "weather": weather,
            "local_time": local_time,
            "cabin_mode": cabin_mode,
        },
    }
    return MusicDecisionRequest.model_validate(payload)


def make_candidate(
    *,
    track_id: str = "spotify:track:001",
    title: str = "Evening Drive",
    artist: str = "artist_a",
    score: float = 0.9,
    why: str = "matches calm scene",
) -> RecommendationCandidate:
    return RecommendationCandidate(
        track_id=track_id,
        title=title,
        artist=artist,
        album="PoC Mock",
        image_url=None,
        external_url=None,
        score=score,
        score_detail={"semantic": score},
        why=why,
    )


def make_recommender_response(
    *,
    recommendations: list[RecommendationCandidate] | None = None,
    candidate_source: str = "item_cf",
    confidence: float = 0.82,
    degraded: bool = False,
    strategy: str = "CHROMA_RAG_TOP_N",
    request_id: str = "ctx-test-0001",
    context_id: str = "ctx-test-0001",
    tool_calls: list[dict[str, object]] | None = None,
) -> RecommendationDecideResponse:
    if recommendations is None:
        recommendations = [make_candidate()]
    return RecommendationDecideResponse(
        request_id=request_id,
        recommendation_id=f"rec-{context_id}",
        candidate_source=candidate_source,
        degraded=degraded,
        confidence=confidence,
        recommendations=recommendations,
        trace=RecommenderTrace(
            model_version="semantic_v3_chroma_rag",
            strategy=strategy,
            fallback_reason=None,
            tool_calls=tool_calls or [],
        ),
    )
