"""A-U-06: ObservationService.ingest (FR-05 best-effort feedback)."""

from __future__ import annotations

from datetime import datetime, timezone
from unittest.mock import AsyncMock

import pytest

from app.schemas.request_models import MusicObservationIngestRequest
from app.services.observation_service import ObservationService


def _request(**overrides) -> MusicObservationIngestRequest:
    payload = {
        "context_id": "ctx-obs-001",
        "observe_at_sec": 30,
        "current_state_delta": {
            "heart_rate_bpm_delta": -5.0,
            "stress_score_delta": -0.2,
            "emotion_score_delta": 0.1,
        },
        "user_action": "accept",
    }
    payload.update(overrides)
    return MusicObservationIngestRequest.model_validate(payload)


@pytest.mark.asyncio
async def test_ingest_returns_accepted() -> None:
    svc = ObservationService()
    svc._feedback = AsyncMock()
    svc._feedback.ingest_feedback = AsyncMock(return_value=None)

    resp = await svc.ingest(_request(observe_at_sec=120))

    assert resp.result == "accepted"
    assert resp.observe_at_sec == 120
    assert resp.message == "observation stored"
    svc._feedback.ingest_feedback.assert_awaited_once()


@pytest.mark.asyncio
async def test_feedback_failure_is_swallowed() -> None:
    svc = ObservationService()
    svc._feedback = AsyncMock()
    svc._feedback.ingest_feedback = AsyncMock(side_effect=RuntimeError("repo down"))

    resp = await svc.ingest(_request())

    # Best effort: the API still reports accepted even if downstream failed.
    assert resp.result == "accepted"


@pytest.mark.asyncio
async def test_supplied_timestamp_is_preserved() -> None:
    svc = ObservationService()
    svc._feedback = AsyncMock()
    svc._feedback.ingest_feedback = AsyncMock(return_value=None)

    ts = datetime(2026, 6, 16, 10, 30, tzinfo=timezone.utc)
    resp = await svc.ingest(_request(ingested_at_utc=ts))

    assert resp.stored_at_utc == ts
