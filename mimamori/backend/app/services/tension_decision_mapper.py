from __future__ import annotations

from datetime import UTC, datetime

from pydantic import ValidationError

from app.integrations.tension_config import TensionDriverContextConfig
from app.schemas.request_models import MusicDecisionRequest
from app.schemas.tension_models import TensionDriverState


class TensionDecisionMappingError(RuntimeError):
    """A validated snapshot cannot be mapped into a Decision request."""


def make_tension_context_id(snapshot: TensionDriverState) -> str:
    if snapshot.session_id is None:
        raise TensionDecisionMappingError("actionable snapshot requires session_id")
    return f"ctx-tension-{snapshot.session_id.hex}-{snapshot.sequence}"


def build_tension_decision_request(
    *,
    snapshot: TensionDriverState,
    context: TensionDriverContextConfig,
    now_utc: datetime | None = None,
    local_time: str | None = None,
) -> MusicDecisionRequest:
    fusion_level = snapshot.measurement.fusion.level
    if fusion_level is None:
        raise TensionDecisionMappingError("snapshot has no Fusion level")

    stress_score = context.fusion_to_stress.get(fusion_level)
    if stress_score is None:
        raise TensionDecisionMappingError(
            f"Fusion level {fusion_level} is missing from fusion_to_stress"
        )

    now_utc = now_utc or datetime.now(UTC)
    if now_utc.tzinfo is None or now_utc.utcoffset() is None:
        raise TensionDecisionMappingError("now_utc must be timezone-aware")
    now_utc = now_utc.astimezone(UTC)
    effective_local_time = local_time or datetime.now().astimezone().strftime("%H:%M")

    fallback = context.fallback_current_state
    decision_policy = context.decision_policy
    payload = {
        "context_id": make_tension_context_id(snapshot),
        "timestamp_utc": now_utc,
        "intent": "music_mood_regulation",
        "event_type": "stress_high",
        "execution_mode": decision_policy.execution_mode,
        "policy_constraints": {
            "avoid_high_arousal": decision_policy.avoid_high_arousal,
            "autoplay_allowed": decision_policy.autoplay_allowed,
        },
        "user_profile": {
            "driver_id": context.driver_id,
            "age_band": context.age_band,
            "music_preferences": context.music_preferences.model_dump(),
            "driving_preferences": context.driving_preferences.model_dump(),
        },
        "current_state": {
            "emotion": {
                "label": fallback.emotion_label_stress,
                "score": fallback.emotion_score_stress,
            },
            "fatigue": {"score": fallback.fatigue_score},
            "stress": {"score": stress_score},
            "vitals": {"heart_rate_bpm": fallback.heart_rate_bpm},
        },
        "driving_context": context.driving_context.model_dump(),
        "environment": {
            **context.environment.model_dump(),
            "local_time": effective_local_time,
        },
    }
    try:
        return MusicDecisionRequest.model_validate(payload)
    except ValidationError as exc:
        raise TensionDecisionMappingError(
            "mapped snapshot does not satisfy MusicDecisionRequest"
        ) from exc


def tension_field_source_manifest() -> dict[str, str]:
    return {
        "current_state.stress.score": "TAN_tension.fusion_level_mapping",
        "current_state.emotion.label": "mimamori.config.derived",
        "current_state.emotion.score": "mimamori.config.derived",
        "current_state.fatigue.score": "mimamori.config.fallback",
        "current_state.vitals.heart_rate_bpm": "mimamori.config.fallback",
        "user_profile": "mimamori.config",
        "driving_context": "mimamori.config",
        "environment": "mimamori.config_and_bridge_clock",
    }
