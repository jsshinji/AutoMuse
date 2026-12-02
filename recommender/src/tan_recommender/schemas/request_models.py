from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, Field


EmotionLabel = Literal["calm", "anxious", "drowsy", "irritated"]
RoadType = Literal["highway", "urban", "local"]
TrafficDensity = Literal["low", "moderate", "high"]
Weather = Literal["clear", "rain", "light_rain", "snow"]
CabinMode = Literal["normal", "quiet", "focus"]
UserAction = Literal["accept", "skip", "manual_change"]


class MusicPreferences(BaseModel):
    preferred_genres: list[str] = Field(default_factory=list)
    disliked_genres: list[str] = Field(default_factory=list)
    familiar_artists: list[str] = Field(default_factory=list)
