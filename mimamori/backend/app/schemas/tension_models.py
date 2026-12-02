from __future__ import annotations

from datetime import datetime, timedelta
from typing import Annotated, Literal
from uuid import UUID

from pydantic import (
    BaseModel,
    ConfigDict,
    Field,
    StrictBool,
    StrictFloat,
    StrictInt,
    StrictStr,
    field_validator,
    model_validator,
)


TensionMode = Literal["realtime", "analysis"]
TensionMeasurementStatus = Literal[
    "not_started",
    "waiting",
    "valid",
    "degraded",
    "stale",
    "stopped",
]
TensionReason = Literal[
    "not_started",
    "waiting_for_au",
    "waiting_for_rri",
    "au_face_not_detected",
    "au_confidence_low",
    "au_stale",
    "rri_no_data",
    "rri_setup",
    "rri_stale",
    "fusion_unavailable",
    "stopped",
    "internal_source_error",
]

Level = Annotated[StrictInt, Field(ge=1, le=5)]
NonNegativeNumber = Annotated[StrictInt | StrictFloat, Field(ge=0)]
StaleAfterSeconds = Annotated[StrictInt | StrictFloat, Field(ge=1, le=3600)]


def _require_utc_z(value: object) -> object:
    if value is None:
        return value
    if not isinstance(value, str) or not value.endswith("Z"):
        raise ValueError("timestamp must be an ISO 8601 UTC string ending in Z")
    return value


def _ensure_utc(value: datetime | None) -> datetime | None:
    if value is None:
        return None
    if value.tzinfo is None or value.utcoffset() != timedelta(0):
        raise ValueError("timestamp must use UTC")
    return value


class TensionContractModel(BaseModel):
    model_config = ConfigDict(extra="forbid")


class TensionHealthResponse(TensionContractModel):
    status: Literal["ok"]
    service: Literal["TAN_tension"]
    schema_version: Literal["1.0"]
    server_time_utc: datetime

    @field_validator("server_time_utc", mode="before")
    @classmethod
    def validate_server_time_format(cls, value: object) -> object:
        return _require_utc_z(value)

    @field_validator("server_time_utc")
    @classmethod
    def validate_server_time_utc(cls, value: datetime) -> datetime:
        return _ensure_utc(value)  # type: ignore[return-value]


class TensionFreshness(TensionContractModel):
    updated_at_utc: datetime | None
    server_time_utc: datetime
    age_sec: NonNegativeNumber | None
    stale_after_sec: StaleAfterSeconds

    @field_validator("updated_at_utc", "server_time_utc", mode="before")
    @classmethod
    def validate_timestamp_format(cls, value: object) -> object:
        return _require_utc_z(value)

    @field_validator("updated_at_utc", "server_time_utc")
    @classmethod
    def validate_timestamp_utc(cls, value: datetime | None) -> datetime | None:
        return _ensure_utc(value)


class TensionAuMeasurement(TensionContractModel):
    level: Level | None


class TensionRriMeasurement(TensionContractModel):
    field: StrictStr | None
    value: StrictInt | StrictFloat | None
    level: Level | None
    source_timestamp_raw: StrictStr | None
    received_at_utc: datetime | None

    @field_validator("received_at_utc", mode="before")
    @classmethod
    def validate_received_time_format(cls, value: object) -> object:
        return _require_utc_z(value)

    @field_validator("received_at_utc")
    @classmethod
    def validate_received_time_utc(cls, value: datetime | None) -> datetime | None:
        return _ensure_utc(value)


class TensionFusionMeasurement(TensionContractModel):
    level: Level | None


class TensionMeasurement(TensionContractModel):
    au: TensionAuMeasurement
    rri: TensionRriMeasurement
    fusion: TensionFusionMeasurement


class TensionAuQuality(TensionContractModel):
    valid: StrictBool
    success: Annotated[StrictInt, Field(ge=0, le=1)] | None
    confidence: Annotated[StrictInt | StrictFloat, Field(ge=0, le=1)] | None
    age_sec: NonNegativeNumber | None


class TensionRriQuality(TensionContractModel):
    valid: StrictBool
    source_status: StrictStr | None
    age_sec: NonNegativeNumber | None


class TensionFusionQuality(TensionContractModel):
    valid: StrictBool


class TensionQuality(TensionContractModel):
    au: TensionAuQuality
    rri: TensionRriQuality
    fusion: TensionFusionQuality
    reasons: list[TensionReason]

    @field_validator("reasons")
    @classmethod
    def validate_unique_reasons(cls, value: list[TensionReason]) -> list[TensionReason]:
        if len(value) != len(set(value)):
            raise ValueError("quality.reasons must not contain duplicates")
        return value


class TensionDriverState(TensionContractModel):
    schema_version: Literal["1.0"]
    source: Literal["TAN_tension"]
    session_id: UUID | None
    sequence: Annotated[StrictInt, Field(ge=0)]
    mode: TensionMode
    is_live: StrictBool
    running: StrictBool
    measurement_status: TensionMeasurementStatus
    freshness: TensionFreshness
    measurement: TensionMeasurement
    quality: TensionQuality

    @model_validator(mode="after")
    def validate_contract_invariants(self) -> TensionDriverState:
        au_measurement = self.measurement.au
        rri_measurement = self.measurement.rri
        fusion_measurement = self.measurement.fusion
        au_quality = self.quality.au
        rri_quality = self.quality.rri
        fusion_quality = self.quality.fusion

        if au_quality.valid:
            if au_measurement.level is None:
                raise ValueError("valid AU requires measurement.au.level")
            if au_quality.success != 1:
                raise ValueError("valid AU requires quality.au.success == 1")
            if au_quality.confidence is None or au_quality.confidence < 0.8:
                raise ValueError("valid AU requires confidence >= 0.8")
            if au_quality.age_sec is None:
                raise ValueError("valid AU requires quality.au.age_sec")
        elif au_measurement.level is not None:
            raise ValueError("invalid AU requires measurement.au.level == null")

        if rri_quality.valid:
            required_rri_values = (
                rri_measurement.field,
                rri_measurement.value,
                rri_measurement.level,
                rri_measurement.source_timestamp_raw,
                rri_measurement.received_at_utc,
                rri_quality.age_sec,
            )
            if any(value is None for value in required_rri_values):
                raise ValueError("valid RRI requires all source and measurement fields")
        elif rri_measurement.value is not None or rri_measurement.level is not None:
            raise ValueError("invalid RRI requires value and level to be null")

        if fusion_quality.valid:
            if fusion_measurement.level is None:
                raise ValueError("valid Fusion requires measurement.fusion.level")
            if not au_quality.valid or not rri_quality.valid:
                raise ValueError("valid Fusion requires valid AU and RRI")
        elif fusion_measurement.level is not None:
            raise ValueError("invalid Fusion requires measurement.fusion.level == null")

        if self.mode == "analysis" and self.is_live:
            raise ValueError("analysis mode cannot be live")
        if self.is_live and (self.mode != "realtime" or not self.running):
            raise ValueError("live state requires running realtime mode")
        if self.running and self.session_id is None:
            raise ValueError("running state requires session_id")

        if self.measurement_status == "not_started":
            if self.session_id is not None or self.sequence != 0:
                raise ValueError("not_started requires null session_id and sequence 0")
            if self.is_live or self.running:
                raise ValueError("not_started cannot be live or running")

        if self.measurement_status == "valid":
            if not self.running:
                raise ValueError("valid state must be running")
            if not au_quality.valid or not rri_quality.valid or not fusion_quality.valid:
                raise ValueError("valid state requires valid AU, RRI and Fusion")
            if self.quality.reasons:
                raise ValueError("valid state must not contain quality reasons")

        if self.measurement_status == "stopped" and (self.is_live or self.running):
            raise ValueError("stopped state cannot be live or running")

        return self
