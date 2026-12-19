from __future__ import annotations

from datetime import datetime
from typing import Literal

from pydantic import BaseModel, Field


EmotionLabel = Literal["calm", "anxious", "drowsy", "irritated"]
RoadType = Literal["highway", "urban", "local"]
TrafficDensity = Literal["low", "moderate", "high"]
Weather = Literal["clear", "rain", "light_rain", "snow"]
CabinMode = Literal["normal", "quiet", "focus"]
EventType = Literal[
    "stress_high",
    "fatigue_high",
    "continuous_drive_long",
    "manual_request",
    "unsafe_scene",
]
ExecutionMode = Literal["autoplay", "recommend_only"]


class MusicPreferences(BaseModel):
    preferred_genres: list[str] = Field(default_factory=list)
    disliked_genres: list[str] = Field(default_factory=list)
    familiar_artists: list[str] = Field(default_factory=list)


class DrivingPreferences(BaseModel):
    prefers_calm_voice: bool
    music_during_highway: bool


class UserProfile(BaseModel):
    driver_id: str
    age_band: str
    music_preferences: MusicPreferences
    driving_preferences: DrivingPreferences


class Emotion(BaseModel):
    label: EmotionLabel
    score: float = Field(ge=0, le=1)


class Fatigue(BaseModel):
    score: float = Field(ge=0, le=1)


class Stress(BaseModel):
    score: float = Field(ge=0, le=1)


class Vitals(BaseModel):
    heart_rate_bpm: int = Field(ge=30, le=220)


class CurrentState(BaseModel):
    emotion: Emotion
    fatigue: Fatigue
    stress: Stress
    vitals: Vitals


class DrivingContext(BaseModel):
    road_type: RoadType
    speed_kmh: float = Field(ge=0, le=240)
    traffic_density: TrafficDensity
    continuous_drive_min: int = Field(ge=0, le=1440)


class Environment(BaseModel):
    weather: Weather
    local_time: str
    cabin_mode: CabinMode


class PolicyConstraints(BaseModel):
    avoid_high_arousal: bool = False
    autoplay_allowed: bool = True


class MusicDecisionRequest(BaseModel):
    context_id: str
    timestamp_utc: datetime
    intent: Literal["music_mood_regulation"]
    event_type: EventType
    trigger_source: Literal["operator"] | None = None
    execution_mode: ExecutionMode = "autoplay"
    policy_constraints: PolicyConstraints = Field(default_factory=PolicyConstraints)
    user_profile: UserProfile
    current_state: CurrentState
    driving_context: DrivingContext
    environment: Environment


PlaybackAction = Literal["play", "pause", "switch"]


class MusicPlaybackExecuteRequest(BaseModel):
    context_id: str
    driver_id: str | None = None
    device_id: str
    action: PlaybackAction
    track_id: str | None = None
    autoplay: bool = True
    policy_constraints: PolicyConstraints = Field(default_factory=PolicyConstraints)
    idempotency_key: str | None = None


UserAction = Literal["accept", "skip", "manual_change"]


class CurrentStateDelta(BaseModel):
    heart_rate_bpm_delta: float = Field(ge=-120, le=120)
    stress_score_delta: float = Field(ge=-1, le=1)
    emotion_score_delta: float = Field(ge=-1, le=1)


class PlaybackSnapshot(BaseModel):
    is_playing: bool
    track_id: str | None = None
    position_ms: int | None = Field(default=None, ge=0)


ObservationSource = Literal["manual", "auto"]


class MusicObservationIngestRequest(BaseModel):
    context_id: str
    observe_at_sec: Literal[30, 120]
    current_state_delta: CurrentStateDelta | None = None
    user_action: UserAction
    playback_snapshot: PlaybackSnapshot | None = None
    ingested_at_utc: datetime | None = None
    source: ObservationSource | None = None

