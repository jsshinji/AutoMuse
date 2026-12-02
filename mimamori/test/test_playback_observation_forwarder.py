from __future__ import annotations

from datetime import UTC, datetime
from typing import Any
from uuid import UUID, uuid4

import pytest

from app.schemas.recommender_service_models import (
    RecommendationEffectOutcomeRequest,
    RecommendationEffectOutcomeResponse,
)
from app.services.playback_observation.forwarder import (
    EffectOutcomeForwarder,
    build_request,
)


T0 = datetime(2026, 8, 3, 12, 0, 0, tzinfo=UTC)
SESSION_ID = UUID("11111111-1111-1111-1111-111111111111")


def _row(**overrides: Any) -> dict[str, Any]:
    row: dict[str, Any] = {
        "play_session_id": SESSION_ID,
        "context_id": "ctx-1",
        "driver_id": "driver_001",
        "track_id": "spotify:track:aaa",
        "target_effect": "calm_down",
        "baseline_mean": 4.5,
        "baseline_n": 6,
        "effect_mean": 2.0,
        "effect_n": 24,
        "coverage_ratio": 0.9,
        "oriented_gain": 2.5,
        "skip_at_ms": None,
        "completion_ratio": 1.0,
        "end_reason": "completed",
        "provisional_grade": "good",
        "unknown_reason": None,
        "rule_version": "v1",
        "scored_at": T0,
        "forward_attempts": 0,
        "start_reason": "autoplay",
        "prev_track_id": "spotify:track:bbb",
        "played_ms": 180_000,
        "track_duration_ms": 180_000,
        "is_recommended": True,
        "started_at_utc": T0,
        "ended_at_utc": T0,
    }
    row.update(overrides)
    return row


class FakeSender:
    def __init__(
        self,
        *,
        result: str = "accepted",
        error: Exception | None = None,
        message: str | None = None,
    ) -> None:
        self.result = result
        self.error = error
        self.message = message
        self.sent: list[RecommendationEffectOutcomeRequest] = []

    async def ingest_effect_outcome(
        self, request: RecommendationEffectOutcomeRequest
    ) -> RecommendationEffectOutcomeResponse:
        self.sent.append(request)
        if self.error is not None:
            raise self.error
        return RecommendationEffectOutcomeResponse(
            play_session_id=request.play_session_id,
            result=self.result,  # type: ignore[arg-type]
            event_key=f"outcome:{request.play_session_id}",
            baseline_band=4,
            message=self.message,
        )


class FakeRepo:
    def __init__(self, pending: list[dict[str, Any]] | None = None) -> None:
        self.pending = pending or []
        self.forwarded: list[UUID] = []
        self.failures: list[tuple[UUID, str]] = []
        self.list_args: dict[str, Any] = {}

    async def list_pending_forward(
        self, *, limit: int, max_attempts: int
    ) -> list[dict[str, Any]]:
        self.list_args = {"limit": limit, "max_attempts": max_attempts}
        return self.pending[:limit]

    async def mark_forwarded(self, *, play_session_id: UUID) -> bool:
        self.forwarded.append(play_session_id)
        return True

    async def record_forward_failure(
        self, *, play_session_id: UUID, error: str
    ) -> bool:
        self.failures.append((play_session_id, error))
        return True


def _forwarder(
    sender: FakeSender,
    repo: FakeRepo,
    **kwargs: Any,
) -> EffectOutcomeForwarder:
    return EffectOutcomeForwarder(
        sender=sender,
        repository=repo,  # type: ignore[arg-type]
        **kwargs,
    )


# --------------------------------------------------------------------------
# build_request
# --------------------------------------------------------------------------


def test_build_request_maps_the_measurement_onto_the_contract() -> None:
    request = build_request(_row())

    assert request.play_session_id == str(SESSION_ID)
    assert request.driver_id == "driver_001"
    assert request.track_id == "spotify:track:aaa"
    assert request.target_effect == "calm_down"
    assert request.baseline_mean == 4.5
    assert request.effect_mean == 2.0
    assert request.oriented_gain == 2.5
    assert request.provisional_grade == "good"
    assert request.rule_version == "v1"
    assert request.occurred_at_utc == T0


def test_build_request_carries_non_contract_fields_in_metadata() -> None:
    """prev_track_id in particular: it is the carry-over control variable."""

    request = build_request(_row())

    assert request.metadata["prev_track_id"] == "spotify:track:bbb"
    assert request.metadata["start_reason"] == "autoplay"
    assert request.metadata["played_ms"] == 180_000
    assert request.metadata["started_at_utc"] == "2026-08-03T12:00:00Z"


def test_build_request_prefers_the_session_end_time() -> None:
    later = datetime(2026, 8, 3, 13, 0, tzinfo=UTC)
    request = build_request(_row(ended_at_utc=later, scored_at=T0))

    assert request.occurred_at_utc == later


def test_build_request_falls_back_to_scored_at() -> None:
    request = build_request(_row(ended_at_utc=None, scored_at=T0))

    assert request.occurred_at_utc == T0


def test_build_request_tolerates_a_measurement_free_unknown() -> None:
    request = build_request(
        _row(
            provisional_grade="unknown",
            unknown_reason="low_coverage",
            baseline_mean=None,
            effect_mean=None,
            oriented_gain=None,
            coverage_ratio=None,
            baseline_n=0,
            effect_n=0,
            target_effect=None,
            prev_track_id=None,
        )
    )

    assert request.provisional_grade == "unknown"
    assert request.unknown_reason == "low_coverage"
    assert request.oriented_gain is None
    assert "prev_track_id" not in request.metadata


def test_build_request_rejects_an_out_of_range_measurement() -> None:
    """A corrupted row must fail loudly rather than be delivered as fact."""

    with pytest.raises(Exception):
        build_request(_row(baseline_mean=42.0))


# --------------------------------------------------------------------------
# forward_row
# --------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_a_delivered_row_is_marked_forwarded() -> None:
    sender, repo = FakeSender(), FakeRepo()

    result = await _forwarder(sender, repo).forward_row(_row())

    assert result == "delivered"
    assert repo.forwarded == [SESSION_ID]
    assert repo.failures == []
    assert len(sender.sent) == 1


@pytest.mark.asyncio
async def test_a_duplicate_counts_as_delivered() -> None:
    """The recommender already has it, so there is nothing left to retry."""

    sender, repo = FakeSender(result="duplicate"), FakeRepo()

    result = await _forwarder(sender, repo).forward_row(_row())

    assert result == "delivered"
    assert repo.forwarded == [SESSION_ID]


@pytest.mark.asyncio
async def test_a_transport_failure_leaves_the_row_pending() -> None:
    sender = FakeSender(error=RuntimeError("connection refused"))
    repo = FakeRepo()

    result = await _forwarder(sender, repo).forward_row(_row())

    assert result == "failed"
    assert repo.forwarded == []
    assert len(repo.failures) == 1
    assert "RuntimeError" in repo.failures[0][1]


@pytest.mark.asyncio
async def test_an_explicit_rejection_is_recorded_as_a_failure() -> None:
    sender = FakeSender(result="rejected", message="unsupported rule_version")
    repo = FakeRepo()

    result = await _forwarder(sender, repo).forward_row(_row())

    assert result == "rejected"
    assert repo.forwarded == []
    assert "unsupported rule_version" in repo.failures[0][1]


@pytest.mark.asyncio
async def test_an_unencodable_row_burns_an_attempt_instead_of_retrying_forever() -> None:
    """Retrying a row the contract will always reject would block the queue."""

    sender, repo = FakeSender(), FakeRepo()

    result = await _forwarder(sender, repo).forward_row(_row(baseline_mean=42.0))

    assert result == "rejected"
    assert sender.sent == []
    assert repo.forwarded == []
    assert repo.failures[0][1].startswith("encode:")


@pytest.mark.asyncio
async def test_a_string_session_id_is_accepted() -> None:
    sender, repo = FakeSender(), FakeRepo()

    result = await _forwarder(sender, repo).forward_row(
        _row(play_session_id=str(SESSION_ID))
    )

    assert result == "delivered"
    assert repo.forwarded == [SESSION_ID]


# --------------------------------------------------------------------------
# sweep
# --------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_an_empty_queue_is_a_no_op() -> None:
    sender, repo = FakeSender(), FakeRepo([])

    result = await _forwarder(sender, repo).sweep()

    assert result.attempted == 0
    assert result.delivered == 0
    assert sender.sent == []


@pytest.mark.asyncio
async def test_a_sweep_drains_the_batch() -> None:
    rows = [_row(play_session_id=uuid4()) for _ in range(3)]
    sender, repo = FakeSender(), FakeRepo(rows)

    result = await _forwarder(sender, repo).sweep()

    assert result.delivered == 3
    assert result.attempted == 3
    assert len(repo.forwarded) == 3


@pytest.mark.asyncio
async def test_a_sweep_respects_the_batch_size_and_attempt_ceiling() -> None:
    rows = [_row(play_session_id=uuid4()) for _ in range(10)]
    sender, repo = FakeSender(), FakeRepo(rows)

    result = await _forwarder(sender, repo, batch_size=4, max_attempts=3).sweep()

    assert result.delivered == 4
    assert repo.list_args == {"limit": 4, "max_attempts": 3}


@pytest.mark.asyncio
async def test_a_sweep_stops_on_the_first_transport_failure() -> None:
    """No point hammering an unreachable recommender with the whole backlog."""

    rows = [_row(play_session_id=uuid4()) for _ in range(5)]
    sender = FakeSender(error=RuntimeError("connection refused"))
    repo = FakeRepo(rows)

    result = await _forwarder(sender, repo).sweep()

    assert result.failed == 1
    assert result.delivered == 0
    assert result.attempted == 1
    assert len(sender.sent) == 1


@pytest.mark.asyncio
async def test_a_sweep_keeps_going_past_a_rejected_row() -> None:
    """A bad row is this row's problem; the rest of the backlog is deliverable."""

    rows = [
        _row(play_session_id=uuid4(), baseline_mean=42.0),
        _row(play_session_id=uuid4()),
        _row(play_session_id=uuid4()),
    ]
    sender, repo = FakeSender(), FakeRepo(rows)

    result = await _forwarder(sender, repo).sweep()

    assert result.rejected == 1
    assert result.delivered == 2
    assert result.attempted == 3


# --------------------------------------------------------------------------
# The intervention link reaches the recommender (Phase B / B4)
#
# Decision D2's filter reads metadata_json->>'attempt_no'. If it never arrives,
# COALESCE(..., 1) makes every attempt look like the first and the filter
# silently matches everything -- the exact bias D2 exists to keep out.
# --------------------------------------------------------------------------


def test_the_intervention_link_travels_in_the_metadata() -> None:
    from uuid import UUID

    from app.services.playback_observation.forwarder import build_request

    row = _row()
    row.update(
        {
            "intervention_id": UUID("99999999-9999-9999-9999-999999999999"),
            "attempt_no": 2,
            "policy_switch_reason": "plateau",
        }
    )

    request = build_request(row)

    assert request.metadata["attempt_no"] == 2
    assert request.metadata["policy_switch_reason"] == "plateau"
    # A raw UUID would fail validation on the recommender side, a long way from
    # the cause.
    assert request.metadata["intervention_id"] == "99999999-9999-9999-9999-999999999999"
    assert isinstance(request.metadata["intervention_id"], str)


def test_playback_outside_an_intervention_carries_no_link() -> None:
    """Absent rather than null, so the recommender's COALESCE fallback treats
    ordinary playback as attempt 1 and keeps scoring it."""

    from app.services.playback_observation.forwarder import build_request

    request = build_request(_row())

    assert "attempt_no" not in request.metadata
    assert "intervention_id" not in request.metadata
