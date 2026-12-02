from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, Field


class TrackFeatureBuildRequest(BaseModel):
    driver_id: str | None = None
    limit: int = Field(default=200, ge=1, le=2000)
    background: bool = True
    seed_from_catalog: bool = True
    seed_limit: int = Field(default=400, ge=1, le=5000)


class TrackFeatureBuildResponse(BaseModel):
    status: Literal["accepted", "completed", "failed"] = "accepted"
    seeded_tracks: int = 0
    indexed_tracks: int = 0
    queued_missing: int = 0
    processed: int = 0
    succeeded: int = 0
    failed: int = 0
    message: str | None = None
