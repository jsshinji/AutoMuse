"""C2: the optional intervention context on the /decide request.

The same block exists in TAN_recommender's copy of this module and is asserted
there too. These tests pin the half TAN_mimamori is responsible for sending:
that a request built without an intervention carries values which mean
"no intervention" rather than anything the recommender reacts to, and that the
verdict vocabulary matches the one the loop can actually produce.
"""

from __future__ import annotations

import pytest
from pydantic import ValidationError

from app.schemas.recommender_service_models import (
    InterventionContext,
    RecommendationDecideRequest,
)
from app.services.intervention.goal import EvaluationResult


def _bare_request_payload() -> dict:
    return {
        "request_id": "ctx-001",
        "context_id": "ctx-001",
        "driver_id": "driver_001",
        "target_effect": "calm_down",
        "state_summary": {
            "emotion_label": "calm",
            "emotion_score": 0.1,
            "fatigue_score": 0.1,
            "stress_score": 0.1,
            "heart_rate_bpm": 70,
        },
        "driving_summary": {
            "road_type": "urban",
            "traffic_density": "low",
            "speed_kmh": 30,
            "continuous_drive_min": 10,
            "weather": "clear",
            "cabin_mode": "normal",
            "local_time": "09:00",
        },
    }


def test_request_without_an_intervention_carries_inert_defaults() -> None:
    request = RecommendationDecideRequest.model_validate(_bare_request_payload())
    assert request.intervention_context is None
    assert request.candidate_policy.exclude_track_ids == []


def test_serialised_defaults_do_not_ask_the_recommender_to_do_anything() -> None:
    # The client sends model_dump(mode="json"), so these fields now appear on
    # the wire for every caller. They have to serialise to the "off" values.
    request = RecommendationDecideRequest.model_validate(_bare_request_payload())
    payload = request.model_dump(mode="json")
    assert payload["intervention_context"] is None
    assert payload["candidate_policy"]["exclude_track_ids"] == []


def test_request_carries_a_full_intervention_context() -> None:
    payload = _bare_request_payload()
    payload["context_id"] = "int-123:attempt:2"
    payload["candidate_policy"] = {
        "limit": 3,
        "allowed_sources": ["item_cf", "cf_seed_fallback"],
        "exclude_track_ids": ["spotify:track:a"],
    }
    payload["intervention_context"] = {
        "intervention_id": "int-123",
        "attempt_no": 2,
        "baseline_fusion_mean": 4.8,
        "current_fusion_mean": 4.2,
        "distance_to_target": 2.2,
        "previous_track_ids": ["spotify:track:a"],
        "previous_results": [
            {"track_id": "spotify:track:a", "attempt_no": 1, "result": "plateau"}
        ],
        "remaining_attempts": 2,
    }

    request = RecommendationDecideRequest.model_validate(payload)
    assert request.intervention_context is not None
    assert request.intervention_context.attempt_no == 2
    assert request.intervention_context.remaining_attempts == 2
    assert request.candidate_policy.exclude_track_ids == ["spotify:track:a"]


def test_intervention_context_defaults_are_all_empty() -> None:
    context = InterventionContext(intervention_id="int-1", attempt_no=1)
    assert context.previous_track_ids == []
    assert context.previous_results == []
    assert context.remaining_attempts == 0
    assert context.baseline_fusion_mean is None
    assert context.current_fusion_mean is None
    assert context.distance_to_target is None


@pytest.mark.parametrize(
    "field,value",
    [
        ("attempt_no", 0),  # attempts are 1-based
        ("baseline_fusion_mean", 5.5),  # Fusion levels are 1..5
        ("current_fusion_mean", 0.5),
        ("distance_to_target", -0.1),  # zero inside the band, never negative
        ("distance_to_target", 4.1),  # bounded by the level range
        ("remaining_attempts", -1),
    ],
)
def test_intervention_context_rejects_out_of_range_values(
    field: str, value: float
) -> None:
    kwargs = {"intervention_id": "int-1", "attempt_no": 1, field: value}
    with pytest.raises(ValidationError):
        InterventionContext(**kwargs)


def test_every_loop_evaluation_result_is_a_valid_previous_result() -> None:
    # A verdict the goal evaluator can produce but this cannot carry would drop
    # the whole re-recommendation, so the two vocabularies are pinned together.
    for result in EvaluationResult.__args__:  # type: ignore[attr-defined]
        context = InterventionContext(
            intervention_id="int-1",
            attempt_no=2,
            previous_results=[{"track_id": "spotify:track:a", "result": result}],
        )
        assert context.previous_results[0].result == result


def test_previous_result_rejects_a_verdict_the_loop_never_produces() -> None:
    with pytest.raises(ValidationError):
        InterventionContext(
            intervention_id="int-1",
            attempt_no=2,
            previous_results=[{"track_id": "spotify:track:a", "result": "regressing"}],
        )
