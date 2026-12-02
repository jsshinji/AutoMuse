"""B-U-08: RecommendationServiceCompat feedback mapping & decide delegation (FR-11)."""

from __future__ import annotations

from unittest.mock import AsyncMock

import pytest

from tan_recommender.compatibility.api_compat.recommendation_service import (
    RecommendationServiceCompat,
)
from tan_recommender.schemas.recommender_service_models import (
    RecommendationFeedbackRequest,
    RecommendationFeedbackStateDelta,
)


def _feedback(user_action: str) -> RecommendationFeedbackRequest:
    return RecommendationFeedbackRequest(
        recommendation_id="rec-1",
        context_id="ctx-1",
        driver_id="driver_001",
        track_id="spotify:track:001",
        user_action=user_action,
        observe_at_sec=30,
        state_delta=RecommendationFeedbackStateDelta(
            heart_rate_bpm_delta=-3.0,
            stress_score_delta=-0.1,
            emotion_score_delta=0.1,
        ),
    )


@pytest.mark.asyncio
@pytest.mark.parametrize(
    ("action", "expected"),
    [("accept", "LIKE"), ("manual_change", "DISLIKE"), ("skip", "SKIP")],
)
async def test_feedback_action_mapping(action: str, expected: str) -> None:
    svc = RecommendationServiceCompat()
    svc._feedback_recorder.record = AsyncMock(return_value="accepted")  # type: ignore[method-assign]
    resp = await svc.ingest_feedback(_feedback(action))
    assert resp.mapped_action == expected
    assert resp.result == "accepted"
    assert resp.context_id == "ctx-1"
    svc._feedback_recorder.record.assert_awaited_once()
    call_args = svc._feedback_recorder.record.call_args.args
    assert call_args[1] == expected


@pytest.mark.asyncio
async def test_feedback_result_reflects_duplicate_from_recorder() -> None:
    svc = RecommendationServiceCompat()
    svc._feedback_recorder.record = AsyncMock(return_value="duplicate")  # type: ignore[method-assign]
    resp = await svc.ingest_feedback(_feedback("accept"))
    assert resp.result == "duplicate"
    assert resp.mapped_action == "LIKE"


@pytest.mark.asyncio
async def test_decide_delegates_to_orchestrator() -> None:
    svc = RecommendationServiceCompat()
    svc._orchestrator.decide = AsyncMock(return_value="DELEGATED")  # type: ignore[method-assign]
    result = await svc.decide(object())  # type: ignore[arg-type]
    assert result == "DELEGATED"
    svc._orchestrator.decide.assert_awaited_once()
