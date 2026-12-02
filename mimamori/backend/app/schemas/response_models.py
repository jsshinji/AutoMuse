from __future__ import annotations

from datetime import datetime
from typing import Literal

from pydantic import BaseModel, Field


TargetEffect = Literal["calm_down", "refresh_up"]
EnergyLevel = Literal["low", "medium", "high"]
Valence = Literal["positive", "neutral", "negative"]
PlaybackResult = Literal["ok", "failed", "skipped_by_policy"]
ProviderStatus = Literal[
    "success",
    "rate_limited",
    "timeout",
    "unauthorized",
    "invalid_device",
    "error",
]
ExecutedAction = Literal["play", "pause", "switch", "none"]
ObservationResult = Literal["accepted", "duplicate", "rejected"]


class Decision(BaseModel):
    target_effect: TargetEffect
    reason: list[str]
    confidence: float = Field(ge=0, le=1)


class MusicStrategy(BaseModel):
    tempo_bpm_range: tuple[int, int]
    energy_level: EnergyLevel
    valence: Valence
    genre_bias: list[str] = Field(default_factory=list)
    avoid: list[str] = Field(default_factory=list)


class Recommendation(BaseModel):
    track_id: str
    title: str
    artist: str
    album: str | None = None
    image_url: str | None = None
    external_url: str | None = None
    why: str


class PlaybackAction(BaseModel):
    action: Literal["play", "pause", "switch", "none"]
    autoplay: bool
    device_id: str | None = None
    track_id: str | None = None


class ToolCallTrace(BaseModel):
    name: str
    status: Literal["ok", "timeout", "error"]
    latency_ms: int | None = Field(default=None, ge=0)


class Trace(BaseModel):
    rule_hits: list[str] = Field(default_factory=list)
    tool_calls: list[ToolCallTrace] = Field(default_factory=list)


class MusicDecisionResponse(BaseModel):
    context_id: str
    decision: Decision
    music_strategy: MusicStrategy
    recommendations: list[Recommendation] = Field(default_factory=list)
    playback_action: PlaybackAction
    degraded: bool = False
    trace: Trace | None = None


class MusicPlaybackExecuteResponse(BaseModel):
    context_id: str
    result: PlaybackResult
    provider_status: ProviderStatus
    action_executed: ExecutedAction = "none"
    track_id: str | None = None
    latency_ms: int = Field(ge=0)
    message: str | None = None
    idempotency_key: str | None = None


class MusicObservationIngestResponse(BaseModel):
    context_id: str
    observe_at_sec: Literal[30, 120]
    result: ObservationResult
    stored_at_utc: datetime
    message: str | None = None
