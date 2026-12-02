"""FeedbackEngine.ingest_feedback: optional current_state_delta + source passthrough."""

from __future__ import annotations

from unittest.mock import AsyncMock

import pytest

from app.infra.repositories.recommendation_repository import SnapshotMetadata
from app.schemas.request_models import MusicObservationIngestRequest
from app.services.feedback_engine import FeedbackEngine


def _request(**overrides) -> MusicObservationIngestRequest:
    payload = {
        "context_id": "ctx-eng-001",
        "observe_at_sec": 30,
        "user_action": "accept",
        "current_state_delta": {
            "heart_rate_bpm_delta": -5.0,
            "stress_score_delta": -0.2,
            "emotion_score_delta": 0.1,
        },
    }
    payload.update(overrides)
    return MusicObservationIngestRequest.model_validate(payload)


def _engine() -> FeedbackEngine:
    engine = FeedbackEngine()
    engine._rec_repo.get_snapshot_metadata = AsyncMock(  # type: ignore[method-assign]
        return_value=SnapshotMetadata(
            driver_id="driver_001",
            target_effect="calm_down",
            selected_track_id="spotify:track:001",
        )
    )
    engine._feedback_repo.insert_feedback_event = AsyncMock(return_value=True)  # type: ignore[method-assign]
    engine._recommender_client.ingest_feedback = AsyncMock(  # type: ignore[method-assign]
        return_value=AsyncMock(result="accepted", mapped_action="LIKE")
    )
    return engine


@pytest.mark.asyncio
async def test_manual_observation_forwards_real_delta_and_source() -> None:
    engine = _engine()
    await engine.ingest_feedback(_request(source="manual"))

    local_call = engine._feedback_repo.insert_feedback_event.call_args.kwargs
    assert local_call["delta"] == {
        "heart_rate_bpm_delta": -5.0,
        "stress_score_delta": -0.2,
        "emotion_score_delta": 0.1,
    }
    assert local_call["source"] == "manual"

    forwarded = engine._recommender_client.ingest_feedback.call_args.args[0]
    assert forwarded.state_delta.heart_rate_bpm_delta == -5.0


@pytest.mark.asyncio
async def test_auto_observation_without_delta_stores_empty_dict_and_zeroes_forward() -> None:
    engine = _engine()
    await engine.ingest_feedback(_request(source="auto", current_state_delta=None))

    local_call = engine._feedback_repo.insert_feedback_event.call_args.kwargs
    assert local_call["delta"] == {}
    assert local_call["source"] == "auto"

    forwarded = engine._recommender_client.ingest_feedback.call_args.args[0]
    assert forwarded.state_delta.heart_rate_bpm_delta == 0.0
    assert forwarded.state_delta.stress_score_delta == 0.0
    assert forwarded.state_delta.emotion_score_delta == 0.0


@pytest.mark.asyncio
async def test_source_defaults_to_none_when_not_supplied() -> None:
    engine = _engine()
    await engine.ingest_feedback(_request())

    local_call = engine._feedback_repo.insert_feedback_event.call_args.kwargs
    assert local_call["source"] is None
