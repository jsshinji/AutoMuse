from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, Field


SpotifySyncSource = Literal[
    "recently_played",
    "saved_tracks",
    "playlists",
    "top_tracks",
]


class SpotifySyncRequest(BaseModel):
    driver_id: str = Field(min_length=1)
    sources: list[SpotifySyncSource] = Field(
        default_factory=lambda: [
            "recently_played",
            "saved_tracks",
            "playlists",
            "top_tracks",
        ]
    )
    limit: int = Field(default=50, ge=1, le=200)


class SpotifySyncResponse(BaseModel):
    driver_id: str
    sources: list[SpotifySyncSource]
    upserted_tracks: int = 0
    inserted_events: int = 0
    status: Literal["ok", "partial", "failed"] = "ok"
    message: str | None = None
