from __future__ import annotations

from datetime import datetime
from typing import Any, Literal

from pydantic import BaseModel, Field, field_validator

from app.schemas.request_models import (
    CabinMode,
    EmotionLabel,
    MusicPreferences,
    RoadType,
    TrafficDensity,
    UserAction,
    Weather,
)
from app.schemas.response_models import TargetEffect


class RecommenderSafetyContext(BaseModel):
    unsafe_scene: bool = False
    avoid_high_arousal: bool = False
    autoplay_allowed: bool = True


class RecommenderStateSummary(BaseModel):
    emotion_label: EmotionLabel
    emotion_score: float = Field(ge=0, le=1)
    fatigue_score: float = Field(ge=0, le=1)
    stress_score: float = Field(ge=0, le=1)
    heart_rate_bpm: int = Field(ge=30, le=220)


class RecommenderDrivingSummary(BaseModel):
    road_type: RoadType
    traffic_density: TrafficDensity
    speed_kmh: float = Field(ge=0, le=240)
    continuous_drive_min: int = Field(ge=0, le=1440)
    weather: Weather
    cabin_mode: CabinMode
    local_time: str


KnownCandidateSource = Literal[
    "item_cf",
    "cf_seed_fallback",
    "spotify_search_fallback",
    "none",
]
# Response-side source should be forward-compatible with new recommender strategies.
# Keep it as a string and normalize invalid/empty values to "none".
CandidateSource = str


class RecommenderCandidatePolicy(BaseModel):
    limit: int = Field(default=3, ge=1, le=20)
    allowed_sources: list[KnownCandidateSource] = Field(
        default_factory=lambda: [
            "item_cf",
            "cf_seed_fallback",
            "spotify_search_fallback",
        ]
    )
    # Tracks this intervention has already played. Empty for every caller that
    # is not the intervention loop, and the empty case must behave exactly as
    # the field never existed.
    exclude_track_ids: list[str] = Field(default_factory=list)


# ---------------------------------------------------------------------------
# Intervention context (continuous intervention loop, Phase C)
#
# Optional throughout. A request without ``intervention_context`` must produce
# byte-identical behaviour to one sent before this block existed -- Phase C is
# not allowed to move the non-intervention recommendation path.
#
# This block is duplicated verbatim in TAN_recommender's copy of this module;
# the two must be changed together.
# ---------------------------------------------------------------------------

# Mirrors ``services.intervention.goal.EvaluationResult``.
PreviousAttemptResult = Literal[
    "achieved",
    "improving",
    "plateau",
    "worsening",
    "unknown",
]


class InterventionPreviousAttempt(BaseModel):
    """How one already-played track of this intervention turned out.

    ``result`` is the loop's real-time verdict over a 30 s window, not a
    long-term effect measurement. It says "the driver did not move while this
    played", which is a fair heuristic for ordering the *next* candidate of the
    same intervention and is not evidence about the track. The effect ledger is
    fed by the separate effect-outcome endpoint and must not read this.
    """

    track_id: str = Field(min_length=1)
    attempt_no: int | None = Field(default=None, ge=1)
    result: PreviousAttemptResult


class InterventionContext(BaseModel):
    """What the loop already tried, for a re-recommendation mid-intervention."""

    intervention_id: str = Field(min_length=1)
    attempt_no: int = Field(ge=1)
    # Fusion levels are integers 1..5, so window means live in that range.
    baseline_fusion_mean: float | None = Field(default=None, ge=1, le=5)
    current_fusion_mean: float | None = Field(default=None, ge=1, le=5)
    # Distance to the goal band: zero inside it, never negative, bounded by the
    # level range.
    distance_to_target: float | None = Field(default=None, ge=0, le=4)
    previous_track_ids: list[str] = Field(default_factory=list)
    previous_results: list[InterventionPreviousAttempt] = Field(default_factory=list)
    remaining_attempts: int = Field(default=0, ge=0)


class RecommendationDecideRequest(BaseModel):
    request_id: str
    context_id: str
    driver_id: str
    target_effect: TargetEffect
    event_type: str = "manual_request"
    safety_context: RecommenderSafetyContext = Field(default_factory=RecommenderSafetyContext)
    music_preferences: MusicPreferences = Field(default_factory=MusicPreferences)
    state_summary: RecommenderStateSummary
    driving_summary: RecommenderDrivingSummary
    candidate_policy: RecommenderCandidatePolicy = Field(
        default_factory=RecommenderCandidatePolicy
    )
    # Absent for every caller outside the intervention loop.
    intervention_context: InterventionContext | None = None


class RecommendationCandidate(BaseModel):
    track_id: str
    title: str
    artist: str
    album: str | None = None
    image_url: str | None = None
    external_url: str | None = None
    score: float = Field(ge=0, le=1)
    score_detail: dict[str, float] = Field(default_factory=dict)
    why: str


class RecommenderTrace(BaseModel):
    model_version: str | None = None
    strategy: str | None = None
    fallback_reason: str | None = None
    tool_calls: list[dict[str, Any]] = Field(default_factory=list)


class RecommendationDecideResponse(BaseModel):
    request_id: str
    recommendation_id: str
    candidate_source: CandidateSource = "none"
    degraded: bool = False
    confidence: float = Field(default=0.55, ge=0, le=1)
    recommendations: list[RecommendationCandidate] = Field(default_factory=list)
    trace: RecommenderTrace = Field(default_factory=RecommenderTrace)

    @field_validator("candidate_source", mode="before")
    @classmethod
    def normalize_candidate_source(cls, value: object) -> str:
        if not isinstance(value, str):
            return "none"
        source = value.strip()
        return source if source else "none"


class RecommendationFeedbackStateDelta(BaseModel):
    heart_rate_bpm_delta: float = Field(ge=-120, le=120)
    stress_score_delta: float = Field(ge=-1, le=1)
    emotion_score_delta: float = Field(ge=-1, le=1)


class RecommendationFeedbackPlaybackSnapshot(BaseModel):
    is_playing: bool
    track_id: str | None = None
    position_ms: int | None = Field(default=None, ge=0)


class RecommendationFeedbackRequest(BaseModel):
    recommendation_id: str | None = None
    context_id: str
    driver_id: str
    track_id: str
    user_action: UserAction
    observe_at_sec: Literal[30, 120]
    state_delta: RecommendationFeedbackStateDelta
    playback_snapshot: RecommendationFeedbackPlaybackSnapshot | None = None
    created_at_utc: datetime | None = None


class RecommendationFeedbackResponse(BaseModel):
    context_id: str
    result: Literal["accepted", "duplicate", "rejected"] = "accepted"
    mapped_action: Literal["LIKE", "DISLIKE", "SKIP"]


# ---------------------------------------------------------------------------
# Effect outcome (self-improving reranker, Phase 2)
#
# This block is duplicated verbatim in TAN_recommender's copy of this module;
# the two must be changed together.
# ---------------------------------------------------------------------------

EffectGrade = Literal[
    "good",
    "neutral",
    "bad",
    "early_skip",
    "late_skip",
    "unknown",
    "discarded",
]


class RecommendationEffectOutcomeRequest(BaseModel):
    """One observed playback and what it measured.

    Carries measurement facts, not a final score. ``provisional_grade`` is
    terminal only for the skip, unknown and discarded cases; the physiological
    grades are recomputed from residualised gain on the recommender side, which
    needs baseline statistics across all drivers.
    """

    play_session_id: str = Field(min_length=1)
    context_id: str = Field(min_length=1)
    driver_id: str = Field(min_length=1)
    track_id: str = Field(min_length=1)
    target_effect: TargetEffect | None = None
    # Fusion levels are integers 1..5, so window means live in that range.
    baseline_mean: float | None = Field(default=None, ge=1, le=5)
    baseline_n: int = Field(default=0, ge=0)
    effect_mean: float | None = Field(default=None, ge=1, le=5)
    effect_n: int = Field(default=0, ge=0)
    coverage_ratio: float | None = Field(default=None, ge=0, le=1)
    # Distance moved toward the target band. Bounded by the level range.
    oriented_gain: float | None = Field(default=None, ge=-4, le=4)
    provisional_grade: EffectGrade
    unknown_reason: str | None = None
    end_reason: str | None = None
    completion_ratio: float | None = Field(default=None, ge=0, le=1)
    skip_at_ms: int | None = Field(default=None, ge=0)
    rule_version: str = Field(min_length=1)
    occurred_at_utc: datetime
    metadata: dict[str, Any] = Field(default_factory=dict)


class RecommendationEffectOutcomeResponse(BaseModel):
    play_session_id: str
    result: Literal["accepted", "duplicate", "rejected"] = "accepted"
    event_key: str
    baseline_band: int | None = None
    message: str | None = None


__all__ = [
    "CandidateSource",
    "EffectGrade",
    "RecommendationCandidate",
    "RecommendationDecideRequest",
    "RecommendationDecideResponse",
    "RecommendationEffectOutcomeRequest",
    "RecommendationEffectOutcomeResponse",
    "RecommendationFeedbackPlaybackSnapshot",
    "RecommendationFeedbackRequest",
    "RecommendationFeedbackResponse",
    "RecommendationFeedbackStateDelta",
    "RecommenderCandidatePolicy",
    "RecommenderDrivingSummary",
    "RecommenderSafetyContext",
    "RecommenderStateSummary",
    "RecommenderTrace",
]
