from __future__ import annotations

from datetime import datetime

from pydantic import BaseModel, Field


class DashboardDbSummary(BaseModel):
    catalog_tracks: int = 0
    track_features_total: int = 0
    track_features_ready: int = 0
    track_features_pending: int = 0
    track_features_building: int = 0
    track_features_failed: int = 0
    feature_ready_ratio: float = Field(default=0.0, ge=0.0, le=1.0)
    user_events_total: int = 0
    user_scores_total: int = 0
    latest_event_at: datetime | None = None
    latest_feature_built_at: datetime | None = None


class DashboardDriverSummary(BaseModel):
    driver_id: str | None = None
    spotify_authorized: bool = False
    spotify_token_expired: bool | None = None
    spotify_token_expires_in_sec: int | None = None
    spotify_scope: str | None = None
    events_total: int = 0
    events_7d: int = 0
    positive_scores: int = 0
    negative_scores: int = 0
    latest_event_at: datetime | None = None


class DashboardVectorStoreSummary(BaseModel):
    available: bool = False
    init_error: str | None = None
    persist_path: str
    collection_name: str
    indexed_tracks: int | None = None


class DashboardRuntimeSummary(BaseModel):
    openai_embedding_model: str
    openai_scene_rewrite_enabled: bool
    openai_scene_model: str
    recommender_max_per_artist: int


class DashboardSummaryResponse(BaseModel):
    generated_at_utc: datetime
    db: DashboardDbSummary
    driver: DashboardDriverSummary
    vector_store: DashboardVectorStoreSummary
    runtime: DashboardRuntimeSummary

