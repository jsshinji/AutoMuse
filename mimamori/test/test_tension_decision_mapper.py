from __future__ import annotations

import json
from datetime import UTC, datetime
from pathlib import Path

import pytest

from app.integrations.tension_config import TensionDriverContextConfig
from app.schemas.request_models import MusicDecisionRequest
from app.schemas.tension_models import TensionDriverState
from app.services.tension_decision_mapper import (
    TensionDecisionMappingError,
    build_tension_decision_request,
    make_tension_context_id,
    tension_field_source_manifest,
)


_PROJECT_ROOT = Path(__file__).resolve().parents[1]
_EXAMPLES = _PROJECT_ROOT / "docs" / "contracts" / "tension" / "v1" / "examples"
_CONTEXT_EXAMPLE = (
    _PROJECT_ROOT / "backend" / "config" / "tension_driver_context.example.json"
)


def _state(*, level: int = 4, sequence: int = 42) -> TensionDriverState:
    payload = json.loads(
        (_EXAMPLES / "tension_driver_state_v1.valid.json").read_text(encoding="utf-8")
    )
    payload["sequence"] = sequence
    payload["measurement"]["fusion"]["level"] = level
    return TensionDriverState.model_validate(payload)


def _context() -> TensionDriverContextConfig:
    payload = json.loads(_CONTEXT_EXAMPLE.read_text(encoding="utf-8"))
    payload["fusion_to_stress"] = {
        "1": 0.0,
        "2": 0.25,
        "3": 0.5,
        "4": 0.75,
        "5": 1.0,
    }
    payload["trigger_policy"]["enter_fusion_level"] = 4
    payload["trigger_policy"]["exit_fusion_level"] = 2
    return TensionDriverContextConfig.model_validate(payload)


def test_mapper_builds_valid_typed_request_with_traceable_context_id() -> None:
    snapshot = _state(level=4, sequence=73)
    now = datetime(2026, 7, 25, 3, 4, 5, tzinfo=UTC)

    request = build_tension_decision_request(
        snapshot=snapshot,
        context=_context(),
        now_utc=now,
        local_time="12:04",
    )

    assert isinstance(request, MusicDecisionRequest)
    assert request.context_id == f"ctx-tension-{snapshot.session_id.hex}-73"
    assert request.timestamp_utc == now
    assert request.event_type == "stress_high"
    assert request.current_state.stress.score == 0.75
    assert request.current_state.emotion.label == "anxious"
    assert request.current_state.fatigue.score == 0.0
    assert request.current_state.vitals.heart_rate_bpm == 70
    assert request.execution_mode == "recommend_only"
    assert request.policy_constraints.autoplay_allowed is False
    assert request.environment.local_time == "12:04"


def test_context_id_is_deterministic_for_same_snapshot() -> None:
    snapshot = _state(sequence=99)

    assert make_tension_context_id(snapshot) == make_tension_context_id(snapshot)


def test_mapper_rejects_missing_fusion_mapping() -> None:
    payload = json.loads(_CONTEXT_EXAMPLE.read_text(encoding="utf-8"))
    context = TensionDriverContextConfig.model_validate(payload)

    with pytest.raises(TensionDecisionMappingError, match="missing"):
        build_tension_decision_request(
            snapshot=_state(level=4),
            context=context,
            now_utc=datetime(2026, 7, 25, tzinfo=UTC),
        )


def test_mapper_rejects_naive_utc_clock_value() -> None:
    with pytest.raises(TensionDecisionMappingError, match="timezone-aware"):
        build_tension_decision_request(
            snapshot=_state(),
            context=_context(),
            now_utc=datetime(2026, 7, 25),
        )


def test_field_source_manifest_does_not_claim_fallbacks_are_tension_data() -> None:
    sources = tension_field_source_manifest()

    assert sources["current_state.stress.score"].startswith("TAN_tension")
    assert sources["current_state.fatigue.score"] == "mimamori.config.fallback"
    assert sources["current_state.vitals.heart_rate_bpm"] == (
        "mimamori.config.fallback"
    )
