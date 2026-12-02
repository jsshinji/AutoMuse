from __future__ import annotations

from typing import Any

from pydantic import BaseModel, Field

from tan_recommender.schemas.sync_models import SpotifySyncRequest, SpotifySyncResponse, SpotifySyncSource


class SpotifySyncSourceDebugDetail(BaseModel):
    source: SpotifySyncSource
    fetched_count: int = 0
    tracks: list[dict[str, Any]] = Field(default_factory=list)


class SpotifySyncDebugResponse(BaseModel):
    started_at_utc: str
    finished_at_utc: str
    duration_ms: int
    request: SpotifySyncRequest
    sync_result: SpotifySyncResponse
    fetched_by_source: list[SpotifySyncSourceDebugDetail] = Field(default_factory=list)
    events_preview: list[dict[str, Any]] = Field(default_factory=list)
    total_fetched_tracks: int = 0
    total_generated_events: int = 0
