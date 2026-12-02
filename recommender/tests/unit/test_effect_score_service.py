"""EffectScoreService composition, replay, and the JSON-attribute mapping.

Phase 3 of the self-improving reranker.
"""

from __future__ import annotations

from dataclasses import replace
from datetime import UTC, datetime, timedelta

import pytest

from tan_recommender.application.recommendation_v2.effect_score_service import (
    EffectScoreService,
    build_params,
)
from tan_recommender.application.recommendation_v2.effect_scoring import (
    EffectEvent,
    EffectScoringParams,
    TrackAttributes,
)
from tan_recommender.infrastructure.repositories.effect_score_repository import (
    _as_list,
)


NOW = datetime(2026, 8, 3, 12, 0, tzinfo=UTC)
TRACK_A = "spotify:track:aaa"
TRACK_B = "spotify:track:bbb"


def _event(
    *,
    track_id: str = TRACK_A,
    grade: str = "good",
    gain: float | None = 2.0,
    band: int | None = 5,
    age_days: float = 0.0,
    driver_id: str = "driver_001",
) -> EffectEvent:
    return EffectEvent(
        track_id=track_id,
        driver_id=driver_id,
        provisional_grade=grade,
        occurred_at_utc=NOW - timedelta(days=age_days),
        target_effect="calm_down",
        baseline_band=band,
        oriented_gain=gain,
    )


class FakeRepo:
    def __init__(
        self,
        events: list[EffectEvent] | None = None,
        attributes: dict[str, TrackAttributes] | None = None,
    ) -> None:
        self.events = events or []
        self.attributes = attributes or {}
        self.fetch_calls: list[dict] = []
        self.attribute_requests: list[set[str]] = []

    async def fetch_events(self, *, window_days: int, now=None) -> list[EffectEvent]:
        self.fetch_calls.append({"window_days": window_days, "now": now})
        return self.events

    async def fetch_all_events(self) -> list[EffectEvent]:
        self.fetch_calls.append({"all_history": True})
        return self.events

    async def fetch_track_attributes(
        self, track_ids: set[str]
    ) -> dict[str, TrackAttributes]:
        self.attribute_requests.append(set(track_ids))
        return {k: v for k, v in self.attributes.items() if k in track_ids}


# --------------------------------------------------------------------------
# JSON attribute mapping
# --------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("value", "expected"),
    [
        (None, []),
        ([], []),
        (["Jazz", " LoFi "], ["jazz", "lofi"]),
        ('["Jazz","LoFi"]', ["jazz", "lofi"]),
        ("not json", []),
        ({"a": 1}, []),
        (["", "  ", "ok"], ["ok"]),
    ],
)
def test_genre_json_is_normalised(value: object, expected: list[str]) -> None:
    assert _as_list(value) == expected


# --------------------------------------------------------------------------
# Composition
# --------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_score_uses_the_configured_window() -> None:
    repo = FakeRepo()
    params = EffectScoringParams(window_days=7)

    await EffectScoreService(repo, params).score(  # type: ignore[arg-type]
        track_ids=[TRACK_A], driver_id="driver_001", now=NOW
    )

    assert repo.fetch_calls[0]["window_days"] == 7


@pytest.mark.asyncio
async def test_attributes_are_fetched_for_evidence_tracks_too() -> None:
    """Otherwise the artist and genre layers would always be empty."""

    repo = FakeRepo(events=[_event(track_id=TRACK_A)])

    await EffectScoreService(repo, EffectScoringParams()).score(  # type: ignore[arg-type]
        track_ids=[TRACK_B], driver_id="driver_001", now=NOW
    )

    assert repo.attribute_requests[0] == {TRACK_A, TRACK_B}


@pytest.mark.asyncio
async def test_score_returns_one_entry_per_candidate_with_a_trace() -> None:
    repo = FakeRepo(
        events=[_event(band=None) for _ in range(4)],
        attributes={TRACK_A: TrackAttributes(artist="Artist A", genres=("jazz",))},
    )

    bundle = await EffectScoreService(repo, EffectScoringParams()).score(  # type: ignore[arg-type]
        track_ids=[TRACK_A, TRACK_B], driver_id="driver_001", now=NOW
    )

    assert set(bundle.scores) == {TRACK_A, TRACK_B}
    trace = bundle.trace()
    assert trace["events_in_window"] == 4
    assert trace["events_scored"] == 4
    assert trace["total_weight"] == pytest.approx(4.0)


@pytest.mark.asyncio
async def test_the_trace_reports_which_bands_are_residualising() -> None:
    """The Phase 3 acceptance check reads this to follow a score by hand."""

    repo = FakeRepo(events=[_event(gain=2.0) for _ in range(25)])

    bundle = await EffectScoreService(repo, EffectScoringParams()).score(  # type: ignore[arg-type]
        track_ids=[TRACK_A], driver_id="driver_001", now=NOW
    )

    bands = bundle.trace()["baseline_bands"]
    assert len(bands) == 1
    assert bands[0]["target_effect"] == "calm_down"
    assert bands[0]["baseline_band"] == 5
    assert bands[0]["n"] == 25
    assert bands[0]["mean_gain"] == pytest.approx(2.0)
    assert bands[0]["residualising"] is True


@pytest.mark.asyncio
async def test_the_trace_flags_bands_still_below_the_floor() -> None:
    repo = FakeRepo(events=[_event(gain=2.0) for _ in range(4)])

    bundle = await EffectScoreService(repo, EffectScoringParams()).score(  # type: ignore[arg-type]
        track_ids=[TRACK_A], driver_id="driver_001", now=NOW
    )

    assert bundle.trace()["baseline_bands"][0]["residualising"] is False


@pytest.mark.asyncio
async def test_the_trace_counts_non_scoring_outcomes_separately() -> None:
    repo = FakeRepo(
        events=[
            _event(band=None),
            _event(grade="unknown", gain=None),
            _event(grade="discarded", gain=None),
        ]
    )

    bundle = await EffectScoreService(repo, EffectScoringParams()).score(  # type: ignore[arg-type]
        track_ids=[TRACK_A], driver_id="driver_001", now=NOW
    )

    trace = bundle.trace()
    assert trace["events_scored"] == 1
    assert trace["events_skipped"] == 2
    assert trace["grade_distribution"]["skipped"] == 2


@pytest.mark.asyncio
async def test_an_empty_history_scores_every_candidate_at_zero() -> None:
    repo = FakeRepo()

    bundle = await EffectScoreService(repo, EffectScoringParams()).score(  # type: ignore[arg-type]
        track_ids=[TRACK_A, TRACK_B], driver_id="driver_001", now=NOW
    )

    assert all(score.effect_mean == 0.0 for score in bundle.scores.values())
    # No history means no exploration signal either.
    assert all(score.explore_bonus == 0.0 for score in bundle.scores.values())


# --------------------------------------------------------------------------
# Replay
# --------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_replay_reads_all_history_by_default() -> None:
    repo = FakeRepo(events=[_event(band=None)])

    await EffectScoreService(repo).replay(params=EffectScoringParams(), now=NOW)  # type: ignore[arg-type]

    assert repo.fetch_calls[0] == {"all_history": True}


@pytest.mark.asyncio
async def test_replay_can_be_restricted_to_the_window() -> None:
    repo = FakeRepo(events=[_event(band=None)])

    await EffectScoreService(repo).replay(  # type: ignore[arg-type]
        params=EffectScoringParams(window_days=3), now=NOW, all_history=False
    )

    assert repo.fetch_calls[0]["window_days"] == 3


@pytest.mark.asyncio
async def test_replay_grades_events_older_than_the_window() -> None:
    """The grade distribution must not silently depend on the window."""

    repo = FakeRepo(events=[_event(band=None, gain=3.0, age_days=400)])

    bundle = await EffectScoreService(repo).replay(  # type: ignore[arg-type]
        params=EffectScoringParams(), now=NOW
    )

    assert bundle.trace()["grade_distribution"]["good"] == 1
    # Weighed at zero, so it contributes nothing to any aggregate.
    assert bundle.trace()["total_weight"] == pytest.approx(0.0)


@pytest.mark.asyncio
async def test_replay_shows_a_threshold_change_moving_grades() -> None:
    """The point of the replay script: re-parameterise without re-driving."""

    repo = FakeRepo(events=[_event(band=None, gain=0.4) for _ in range(6)])
    service = EffectScoreService(repo)  # type: ignore[arg-type]

    strict = await service.replay(params=EffectScoringParams(grade_threshold=0.5), now=NOW)
    loose = await service.replay(params=EffectScoringParams(grade_threshold=0.25), now=NOW)

    assert strict.trace()["grade_distribution"].get("neutral") == 6
    assert loose.trace()["grade_distribution"].get("good") == 6


@pytest.mark.asyncio
async def test_replay_scores_no_candidates() -> None:
    repo = FakeRepo(events=[_event(band=None)])

    bundle = await EffectScoreService(repo).replay(  # type: ignore[arg-type]
        params=EffectScoringParams(), now=NOW
    )

    assert bundle.scores == {}


# --------------------------------------------------------------------------
# Settings mapping
# --------------------------------------------------------------------------


def test_build_params_maps_settings_through() -> None:
    from tan_recommender.infrastructure.settings import RecommenderCoreSettings

    settings = RecommenderCoreSettings(
        RECOMMENDER_EFFECT_WINDOW_DAYS=14,
        RECOMMENDER_EFFECT_HALF_LIFE_DAYS=4.0,
        RECOMMENDER_EFFECT_GRADE_THRESHOLD=0.25,
        RECOMMENDER_EFFECT_LAYER_PRIOR_GENRE=0.9,
        RECOMMENDER_EXPLORE_C=2.5,
    )

    params = build_params(settings)

    assert params.window_days == 14
    assert params.half_life_days == 4.0
    assert params.grade_threshold == 0.25
    assert params.layer_prior_genre == 0.9
    assert params.explore_c == 2.5


def test_default_params_match_the_design_document() -> None:
    params = EffectScoringParams()

    assert params.window_days == 30
    assert params.half_life_days == 10.0
    assert params.shrinkage_k == 3.0
    assert params.grade_threshold == 0.5
    assert params.residualize_min_n == 20.0
    assert (params.layer_prior_track, params.layer_prior_artist, params.layer_prior_genre) == (
        1.0,
        0.6,
        0.3,
    )


def test_params_are_replaceable_for_replay() -> None:
    base = EffectScoringParams()

    tweaked = replace(base, grade_threshold=0.1)

    assert tweaked.grade_threshold == 0.1
    assert tweaked.window_days == base.window_days
