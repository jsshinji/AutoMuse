"""FeedbackRecorder: persistence wiring for POST /v1/recommendations/feedback."""

from __future__ import annotations

from unittest.mock import AsyncMock

import pytest

from tan_recommender.application.recommendation_v2.feedback_recorder import FeedbackRecorder
from builders import make_feedback_request


def _recorder() -> FeedbackRecorder:
    recorder = FeedbackRecorder()
    recorder._interactions.record_feedback_interaction = AsyncMock(return_value=1)  # type: ignore[method-assign]
    recorder._interactions.rebuild_user_track_scores = AsyncMock(return_value=0)  # type: ignore[method-assign]
    recorder._feedback_repo.record = AsyncMock(return_value=None)  # type: ignore[method-assign]
    return recorder


@pytest.mark.asyncio
async def test_record_inserts_event_and_rebuilds_scores() -> None:
    recorder = _recorder()
    request = make_feedback_request(driver_id="driver_001", track_id="spotify:track:001")
    result = await recorder.record(request, "LIKE")

    assert result == "accepted"
    recorder._interactions.record_feedback_interaction.assert_awaited_once_with(
        driver_id="driver_001",
        track_id="spotify:track:001",
        context_id=request.context_id,
        user_action=request.user_action,
        mapped_action="LIKE",
        observe_at_sec=request.observe_at_sec,
    )
    recorder._interactions.rebuild_user_track_scores.assert_awaited_once_with(driver_id="driver_001")


@pytest.mark.asyncio
async def test_record_returns_duplicate_when_event_already_exists() -> None:
    recorder = _recorder()
    recorder._interactions.record_feedback_interaction = AsyncMock(return_value=0)  # type: ignore[method-assign]

    result = await recorder.record(make_feedback_request(), "SKIP")

    assert result == "duplicate"
    recorder._interactions.rebuild_user_track_scores.assert_not_called()


@pytest.mark.asyncio
async def test_record_always_writes_detail_table_even_on_duplicate() -> None:
    recorder = _recorder()
    recorder._interactions.record_feedback_interaction = AsyncMock(return_value=0)  # type: ignore[method-assign]

    request = make_feedback_request()
    await recorder.record(request, "DISLIKE")

    recorder._feedback_repo.record.assert_awaited_once_with(request, "DISLIKE")
