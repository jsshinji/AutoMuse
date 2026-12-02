"""B-C-01: decide request/response contract (cross-repo compatibility).

These tests pin the contract the upstream orchestrator (TAN_mimamori) relies on.
Note the intentional asymmetry: the recommender constrains ``candidate_source``
to a ``Literal`` enum, while the upstream side keeps it a forward-compatible
string. New strategy names must therefore be added here first.
"""

from __future__ import annotations

import pytest
from pydantic import ValidationError

from tan_recommender.schemas.recommender_service_models import (
    InterventionContext,
    RecommendationDecideRequest,
    RecommendationDecideResponse,
)
from builders import make_decide_request


def test_request_accepts_historical_item_cf_source() -> None:
    # Upstream still sends the legacy "item_cf" allowed source.
    req = make_decide_request(allowed_sources=["item_cf"])
    assert "item_cf" in req.candidate_policy.allowed_sources


def test_request_defaults_candidate_policy() -> None:
    req = RecommendationDecideRequest.model_validate(
        {
            "request_id": "r",
            "context_id": "c",
            "driver_id": "d",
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
    )
    assert req.candidate_policy.limit == 3
    assert req.event_type == "manual_request"


def test_response_requires_known_candidate_source() -> None:
    base = {
        "request_id": "r",
        "recommendation_id": "rec",
        "candidate_source": "item_cf",
        "confidence": 0.8,
        "recommendations": [],
        "trace": {},
    }
    resp = RecommendationDecideResponse.model_validate(base)
    assert resp.candidate_source == "item_cf"


def test_response_rejects_unknown_candidate_source() -> None:
    base = {
        "request_id": "r",
        "recommendation_id": "rec",
        "candidate_source": "graph_rag_v2",  # not in the Literal enum
        "confidence": 0.8,
    }
    with pytest.raises(ValidationError):
        RecommendationDecideResponse.model_validate(base)


@pytest.mark.parametrize("source", ["item_cf", "cf_seed_fallback", "spotify_search_fallback", "none"])
def test_response_accepts_each_known_source(source: str) -> None:
    resp = RecommendationDecideResponse.model_validate(
        {"request_id": "r", "recommendation_id": "rec", "candidate_source": source}
    )
    assert resp.candidate_source == source


# --- C2: intervention context (optional, additive) ---------------------------

def _bare_request_payload() -> dict:
    return {
        "request_id": "r",
        "context_id": "c",
        "driver_id": "d",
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


def test_request_without_new_fields_still_parses_with_inert_defaults() -> None:
    # Phase C is additive. A caller that predates it must land on values that
    # mean "no intervention", not on anything the pipeline reacts to.
    req = RecommendationDecideRequest.model_validate(_bare_request_payload())
    assert req.intervention_context is None
    assert req.candidate_policy.exclude_track_ids == []


def test_request_accepts_a_full_intervention_context() -> None:
    payload = _bare_request_payload()
    payload["context_id"] = "int-123:attempt:2"
    payload["candidate_policy"] = {"limit": 3, "exclude_track_ids": ["spotify:track:a"]}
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
    req = RecommendationDecideRequest.model_validate(payload)
    assert req.intervention_context is not None
    assert req.intervention_context.intervention_id == "int-123"
    assert req.intervention_context.previous_results[0].result == "plateau"
    assert req.candidate_policy.exclude_track_ids == ["spotify:track:a"]


def test_intervention_context_defaults_are_all_empty() -> None:
    ctx = InterventionContext(intervention_id="int-1", attempt_no=1)
    assert ctx.previous_track_ids == []
    assert ctx.previous_results == []
    assert ctx.remaining_attempts == 0
    assert ctx.baseline_fusion_mean is None
    assert ctx.distance_to_target is None


@pytest.mark.parametrize(
    "field,value",
    [
        ("attempt_no", 0),  # attempts are 1-based
        ("baseline_fusion_mean", 5.5),  # Fusion levels are 1..5
        ("current_fusion_mean", 0.5),
        ("distance_to_target", -0.1),  # never negative
        ("distance_to_target", 4.1),  # bounded by the level range
        ("remaining_attempts", -1),
    ],
)
def test_intervention_context_rejects_out_of_range_values(field: str, value: float) -> None:
    kwargs = {"intervention_id": "int-1", "attempt_no": 1, field: value}
    with pytest.raises(ValidationError):
        InterventionContext(**kwargs)


def test_previous_result_vocabulary_matches_the_loop_evaluation_results() -> None:
    # Mirrors goal.EvaluationResult in TAN_mimamori. A verdict the loop can
    # produce and this cannot parse would drop the re-recommendation.
    for result in ("achieved", "improving", "plateau", "worsening", "unknown"):
        ctx = InterventionContext(
            intervention_id="int-1",
            attempt_no=2,
            previous_results=[{"track_id": "t", "result": result}],
        )
        assert ctx.previous_results[0].result == result


def test_previous_result_rejects_an_unknown_verdict() -> None:
    with pytest.raises(ValidationError):
        InterventionContext(
            intervention_id="int-1",
            attempt_no=2,
            previous_results=[{"track_id": "t", "result": "regressing"}],
        )
