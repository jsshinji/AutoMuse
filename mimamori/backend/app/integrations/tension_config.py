from __future__ import annotations

import json
from pathlib import Path
from typing import Annotated

from pydantic import BaseModel, ConfigDict, Field, HttpUrl, ValidationError, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

from app.infra.settings_meta import Process, Ui
from app.schemas.request_models import (
    CabinMode,
    EmotionLabel,
    ExecutionMode,
    RoadType,
    TrafficDensity,
    Weather,
)


# The Fusion coverage probe reads the TAN_tension connection settings too.
_BRIDGE_AND_PROBE: tuple[Process, ...] = ("tension_bridge", "fusion_probe")


class TensionConfigError(RuntimeError):
    """The bridge or driver context configuration is unusable."""


class TensionBridgeSettings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    tension_bridge_enabled: Annotated[bool, Ui("tension_bridge", tier="switch", risk="caution")] = (
        False
    )
    tension_api_base_url: Annotated[
        HttpUrl, Ui("tension_bridge", tier="connection", restart=_BRIDGE_AND_PROBE)
    ] = "http://127.0.0.1:18081"
    tension_api_timeout_ms: Annotated[
        int,
        Field(ge=1, le=60_000),
        Ui("tension_bridge", tier="connection", restart=_BRIDGE_AND_PROBE),
    ] = 2000
    tension_poll_interval_sec: Annotated[
        float, Field(ge=0.1, le=3600), Ui("tension_bridge", restart=_BRIDGE_AND_PROBE)
    ] = 5
    tension_max_acceptable_age_sec: Annotated[
        float, Field(ge=1, le=3600), Ui("tension_bridge", restart=_BRIDGE_AND_PROBE)
    ] = 15
    tension_bridge_dry_run: Annotated[bool, Ui("tension_bridge", tier="switch", risk="high")] = True

    music_backend_base_url: Annotated[HttpUrl, Ui("tension_bridge", tier="connection")] = (
        "http://127.0.0.1:18080"
    )
    music_backend_timeout_ms: Annotated[
        int, Field(ge=1, le=60_000), Ui("tension_bridge", tier="connection")
    ] = 5000

    tension_decision_cooldown_sec: Annotated[int, Field(ge=0, le=86_400), Ui("tension_bridge")] = 60
    tension_driver_context_file: Annotated[Path, Ui("tension_bridge", tier="connection")] = Path(
        "config/tension_driver_context.json"
    )


class DriverContextModel(BaseModel):
    model_config = ConfigDict(extra="forbid")


class TensionMusicPreferences(DriverContextModel):
    preferred_genres: list[str]
    disliked_genres: list[str]
    familiar_artists: list[str]


class TensionDrivingPreferences(DriverContextModel):
    prefers_calm_voice: bool
    music_during_highway: bool


class TensionFallbackCurrentState(DriverContextModel):
    emotion_label_normal: EmotionLabel
    emotion_label_stress: EmotionLabel
    emotion_score_normal: Annotated[float, Field(ge=0, le=1)]
    emotion_score_stress: Annotated[float, Field(ge=0, le=1)]
    fatigue_score: Annotated[float, Field(ge=0, le=1)]
    heart_rate_bpm: Annotated[int, Field(ge=30, le=220)]


class TensionDrivingContext(DriverContextModel):
    road_type: RoadType
    speed_kmh: Annotated[float, Field(ge=0, le=240)]
    traffic_density: TrafficDensity
    continuous_drive_min: Annotated[int, Field(ge=0, le=1440)]


class TensionEnvironment(DriverContextModel):
    weather: Weather
    cabin_mode: CabinMode


class TensionDecisionPolicy(DriverContextModel):
    execution_mode: ExecutionMode = "recommend_only"
    autoplay_allowed: bool = False
    avoid_high_arousal: bool = True


class TensionTriggerPolicy(DriverContextModel):
    enter_fusion_level: Annotated[int, Field(ge=1, le=5)] | None = None
    exit_fusion_level: Annotated[int, Field(ge=1, le=5)] | None = None
    consecutive_samples: Annotated[int, Field(ge=1, le=100)] = 2
    cooldown_sec: Annotated[int, Field(ge=0, le=86_400)] = 60
    emit_on_startup_high: bool = False
    emit_on_escalation: bool = True

    @model_validator(mode="after")
    def validate_hysteresis(self) -> TensionTriggerPolicy:
        if (
            self.enter_fusion_level is not None
            and self.exit_fusion_level is not None
            and self.exit_fusion_level >= self.enter_fusion_level
        ):
            raise ValueError("exit_fusion_level must be lower than enter_fusion_level")
        return self


class TensionDriverContextConfig(DriverContextModel):
    driver_id: Annotated[str, Field(min_length=1)]
    age_band: Annotated[str, Field(pattern=r"^[0-9]{2}-[0-9]{2}$")]
    music_preferences: TensionMusicPreferences
    driving_preferences: TensionDrivingPreferences
    fallback_current_state: TensionFallbackCurrentState
    driving_context: TensionDrivingContext
    environment: TensionEnvironment
    fusion_to_stress: dict[int, Annotated[float, Field(ge=0, le=1)]]
    decision_policy: TensionDecisionPolicy = Field(default_factory=TensionDecisionPolicy)
    trigger_policy: TensionTriggerPolicy = Field(default_factory=TensionTriggerPolicy)

    @model_validator(mode="after")
    def validate_fusion_mapping(self) -> TensionDriverContextConfig:
        if not self.fusion_to_stress:
            return self

        expected_levels = {1, 2, 3, 4, 5}
        if set(self.fusion_to_stress) != expected_levels:
            raise ValueError("fusion_to_stress must be empty or contain exactly levels 1 through 5")

        scores = [self.fusion_to_stress[level] for level in sorted(expected_levels)]
        if any(left > right for left, right in zip(scores, scores[1:])):
            raise ValueError("fusion_to_stress scores must be monotonically non-decreasing")
        return self

    def validate_send_ready(self) -> None:
        if set(self.fusion_to_stress) != {1, 2, 3, 4, 5}:
            raise TensionConfigError("send mode requires a complete fusion_to_stress mapping")
        enter_level = self.trigger_policy.enter_fusion_level
        if enter_level is None:
            raise TensionConfigError("send mode requires trigger_policy.enter_fusion_level")
        if self.trigger_policy.exit_fusion_level is None:
            raise TensionConfigError("send mode requires trigger_policy.exit_fusion_level")
        if self.fusion_to_stress[enter_level] < 0.6:
            raise TensionConfigError(
                "trigger entry level must map to stress score 0.6 or greater"
            )


def load_tension_driver_context(path: str | Path) -> TensionDriverContextConfig:
    resolved_path = Path(path).expanduser()
    try:
        payload = json.loads(resolved_path.read_text(encoding="utf-8"))
    except FileNotFoundError as exc:
        raise TensionConfigError(f"driver context file not found: {resolved_path}") from exc
    except (OSError, json.JSONDecodeError) as exc:
        raise TensionConfigError(f"failed to read driver context file: {resolved_path}") from exc

    try:
        return TensionDriverContextConfig.model_validate(payload)
    except ValidationError as exc:
        raise TensionConfigError(f"invalid driver context file: {resolved_path}") from exc
