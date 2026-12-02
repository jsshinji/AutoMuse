"""Effect outcome ingest: idempotency, band derivation, response mapping.

Phase 2 of the self-improving reranker.
"""

from __future__ import annotations

from datetime import UTC, datetime

import pytest

from tan_recommender.application.recommendation_v2.effect_outcome_recorder import (
    EffectOutcomeRecorder,
)
from tan_recommender.infrastructure.repositories.track_effect_event_repository import (
    EffectEventWriteResult,
    baseline_band_of,
    event_key_for,
)
from tan_recommender.schemas.recommender_service_models import (
    RecommendationEffectOutcomeRequest,
)


def _request(**overrides: object) -> RecommendationEffectOutcomeRequest:
    base: dict[str, object] = {
        "play_session_id": "11111111-1111-1111-1111-111111111111",
        "context_id": "ctx-1",
        "driver_id": "driver_001",
        "track_id": "spotify:track:aaa",
        "target_effect": "calm_down",
        "baseline_mean": 4.2,
        "baseline_n": 6,
        "effect_mean": 2.1,
        "effect_n": 24,
        "coverage_ratio": 0.93,
        "oriented_gain": 2.1,
        "provisional_grade": "good",
        "rule_version": "v1",
        "occurred_at_utc": datetime(2026, 8, 3, 12, 0, tzinfo=UTC),
    }
    base.update(overrides)
    return RecommendationEffectOutcomeRequest(**base)  # type: ignore[arg-type]


class FakeRepo:
    def __init__(self, *, inserted: bool = True) -> None:
        self.inserted = inserted
        self.calls: list[RecommendationEffectOutcomeRequest] = []

    async def record(
        self, request: RecommendationEffectOutcomeRequest
    ) -> EffectEventWriteResult:
        self.calls.append(request)
        return EffectEventWriteResult(
            inserted=self.inserted,
            event_key=event_key_for(request.play_session_id),
            baseline_band=baseline_band_of(request.baseline_mean),
        )


# --------------------------------------------------------------------------
# Key and band derivation
# --------------------------------------------------------------------------


def test_event_key_is_derived_from_the_play_session() -> None:
    """This is what makes re-delivery after an ambiguous timeout safe."""

    assert event_key_for("abc") == "outcome:abc"


@pytest.mark.parametrize(
    ("baseline_mean", "expected"),
    [
        (1.0, 1),
        (1.4, 1),
        (1.5, 2),
        (2.5, 2),  # banker's rounding, consistent because it is derived one place
        (3.4, 3),
        (4.6, 5),
        (5.0, 5),
    ],
)
def test_baseline_band_rounds_to_a_fusion_level(
    baseline_mean: float, expected: int
) -> None:
    assert baseline_band_of(baseline_mean) == expected


def test_baseline_band_is_clamped_to_the_level_range() -> None:
    assert baseline_band_of(0.2) == 1
    assert baseline_band_of(9.0) == 5


def test_baseline_band_is_none_without_a_baseline() -> None:
    assert baseline_band_of(None) is None


# --------------------------------------------------------------------------
# Recorder
# --------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_a_new_outcome_is_accepted() -> None:
    repo = FakeRepo(inserted=True)

    response = await EffectOutcomeRecorder(repo).record(_request())  # type: ignore[arg-type]

    assert response.result == "accepted"
    assert response.event_key == "outcome:11111111-1111-1111-1111-111111111111"
    assert response.baseline_band == 4
    assert response.play_session_id == "11111111-1111-1111-1111-111111111111"


@pytest.mark.asyncio
async def test_a_redelivered_outcome_is_reported_as_duplicate() -> None:
    repo = FakeRepo(inserted=False)

    response = await EffectOutcomeRecorder(repo).record(_request())  # type: ignore[arg-type]

    assert response.result == "duplicate"
    # Still a success for the sender: the recommender has the measurement.
    assert response.event_key.startswith("outcome:")


@pytest.mark.asyncio
async def test_the_response_says_the_outcome_is_not_yet_used_for_ranking() -> None:
    """Phase 2 is an observation period; the message must not imply otherwise."""

    response = await EffectOutcomeRecorder(FakeRepo()).record(_request())  # type: ignore[arg-type]

    assert response.message is not None
    assert "not yet used for ranking" in response.message


@pytest.mark.asyncio
@pytest.mark.parametrize("grade", ["unknown", "discarded"])
async def test_non_scoring_grades_are_stored_but_flagged(grade: str) -> None:
    repo = FakeRepo()

    response = await EffectOutcomeRecorder(repo).record(  # type: ignore[arg-type]
        _request(provisional_grade=grade, oriented_gain=None, unknown_reason="low_coverage")
    )

    assert response.result == "accepted"
    assert len(repo.calls) == 1
    assert response.message is not None
    assert "no learning signal" in response.message


@pytest.mark.asyncio
async def test_a_storage_failure_propagates_so_the_sender_can_retry() -> None:
    """Swallowing this would silently lose the measurement."""

    class Failing:
        async def record(self, request: object) -> EffectEventWriteResult:
            raise RuntimeError("db down")

    with pytest.raises(RuntimeError):
        await EffectOutcomeRecorder(Failing()).record(_request())  # type: ignore[arg-type]


# --------------------------------------------------------------------------
# Contract validation
# --------------------------------------------------------------------------


def test_grade_vocabulary_is_closed() -> None:
    with pytest.raises(ValueError):
        _request(provisional_grade="excellent")


def test_window_means_are_bounded_to_the_fusion_range() -> None:
    with pytest.raises(ValueError):
        _request(baseline_mean=0.5)
    with pytest.raises(ValueError):
        _request(effect_mean=6.0)


def test_oriented_gain_is_bounded_by_the_level_range() -> None:
    with pytest.raises(ValueError):
        _request(oriented_gain=5.0)
    with pytest.raises(ValueError):
        _request(oriented_gain=-5.0)


def test_coverage_ratio_is_a_proportion() -> None:
    with pytest.raises(ValueError):
        _request(coverage_ratio=1.4)


def test_identifiers_may_not_be_empty() -> None:
    for field in ("play_session_id", "context_id", "driver_id", "track_id", "rule_version"):
        with pytest.raises(ValueError):
            _request(**{field: ""})


def test_unknown_target_effect_is_rejected() -> None:
    """The contract is frozen: a new effect must fail loudly, not silently."""

    with pytest.raises(ValueError):
        _request(target_effect="energise")


def test_target_effect_may_be_absent_for_an_unknown_outcome() -> None:
    request = _request(
        target_effect=None, provisional_grade="unknown", oriented_gain=None
    )

    assert request.target_effect is None


def test_optional_measurement_fields_default_to_absent() -> None:
    request = RecommendationEffectOutcomeRequest(
        play_session_id="s1",
        context_id="ctx-1",
        driver_id="driver_001",
        track_id="spotify:track:aaa",
        provisional_grade="unknown",
        rule_version="v1",
        occurred_at_utc=datetime(2026, 8, 3, tzinfo=UTC),
    )

    assert request.baseline_mean is None
    assert request.baseline_n == 0
    assert request.oriented_gain is None
    assert request.metadata == {}
