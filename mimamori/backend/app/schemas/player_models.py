from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, Field

from app.schemas.response_models import Recommendation


class SpotifyTrackResolveRequest(BaseModel):
    title: str = Field(min_length=1)
    artist: str | None = None
    album: str | None = None
    market: str = Field(default="JP", pattern="^[A-Z]{2}$")
    limit: int = Field(default=5, ge=1, le=20)


class SpotifyTrackMetadata(BaseModel):
    track_uri: str
    title: str
    artist: str
    album: str | None = None
    image_url: str | None = None
    external_url: str | None = None
    source: Literal["spotify", "mock"] = "spotify"


class SpotifyTrackResolveResponse(BaseModel):
    result: Literal["matched", "not_found", "mocked"]
    query: SpotifyTrackResolveRequest
    selected: SpotifyTrackMetadata | None = None
    tracks: list[SpotifyTrackMetadata] = Field(default_factory=list)
    message: str | None = None


class SpotifyPlayerTokenResponse(BaseModel):
    available: bool
    access_token: str | None = None
    token_type: str | None = None
    scope: str | None = None
    expires_in: int | None = None
    source: Literal["oauth", "static_env", "none"]


class LatestRecommendationsResponse(BaseModel):
    context_id: str
    target_effect: str
    playback_track_id: str | None = None
    recommendations: list[Recommendation] = Field(default_factory=list)


class PlayerConfigResponse(BaseModel):
    auto_observation_enabled: bool
