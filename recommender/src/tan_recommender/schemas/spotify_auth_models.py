from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, Field


class SpotifyPlayerTokenResponse(BaseModel):
    available: bool
    access_token: str | None = None
    token_type: str | None = None
    scope: str | None = None
    expires_in: int | None = None
    source: Literal["oauth", "static_env", "none"] = "none"


class SpotifyTokenStatusResponse(BaseModel):
    driver_id: str
    authorized: bool
    scope: str | None = None
    expires_in: int | None = Field(default=None, ge=0)
