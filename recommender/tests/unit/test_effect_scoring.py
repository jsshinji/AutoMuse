"""Effect score aggregation: residualisation, grading, decay, layers, UCB.

Phase 3 of the self-improving reranker.
"""

from __future__ import annotations

import math
from datetime import UTC, datetime, timedelta

import pytest

from tan_recommender.application.recommendation_v2.effect_scoring import (
    Aggregate,
    EffectEvent,
    EffectScoringParams,
    TrackAttributes,
    artist_key,
    build_statistics,
    compute_band_stats,
    decay_weight,
    explore_bonus,
    grade_distribution,
    grade_from_residual,
    grade_shift,
    residualize,
    score_candidate,
    score_candidates,
    score_event,
)


NOW = datetime(2026, 8, 3, 12, 0, tzinfo=UTC)
PARAMS = EffectScoringParams()

TRACK_A = "spotify:track:aaa"
TRACK_B = "spotify:track:bbb"
TRACK_C = "spotify:track:ccc"


def _event(
    *,
    track_id: str = TRACK_A,
    driver_id: str = "driver_001",
    grade: str = "good",
    gain: float | None = 2.0,
    band: int | None = 5,
    target: str | None = "calm_down",
    age_days: float = 0.0,
) -> EffectEvent:
    return EffectEvent(
        track_id=track_id,
        driver_id=driver_id,
        provisional_grade=grade,
        occurred_at_utc=NOW - timedelta(days=age_days),
        target_effect=target,
        baseline_band=band,
        oriented_gain=gain,
    )


def _attrs(artist: str = "Artist A", genres: tuple[str, ...] = ("jazz",)) -> TrackAttributes:
    return TrackAttributes(artist=artist, genres=genres)


# --------------------------------------------------------------------------
# artist key
# --------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("artist", "expected"),
    [
        ("Artist A", "artist a"),
        ("Artist A, Artist B", "artist a"),
        ("  Spaced  ", "spaced"),
        (None, "_unknown"),
        ("", "_unknown"),
        (", B", "_unknown"),
    ],
)
def test_artist_key_matches_the_existing_reranker_bucketing(
    artist: str | None, expected: str
) -> None:
    assert artist_key(artist) == expected


# --------------------------------------------------------------------------
# Baseline band statistics and residualisation
# --------------------------------------------------------------------------


def test_band_stats_group_by_effect_and_band() -> None:
    events = [
        _event(gain=2.0, band=5, target="calm_down"),
        _event(gain=1.0, band=5, target="calm_down"),
        _event(gain=0.0, band=3, target="calm_down"),
        _event(gain=1.0, band=5, target="refresh_up"),
    ]

    stats = compute_band_stats(events)

    assert stats[("calm_down", 5)].n == 2
    assert stats[("calm_down", 5)].mean_gain == 1.5
    assert stats[("calm_down", 3)].n == 1
    assert stats[("refresh_up", 5)].n == 1


def test_band_stats_ignore_skips_and_unknowns() -> None:
    """Only physiological outcomes describe the natural drift."""

    events = [
        _event(gain=2.0, grade="good"),
        _event(gain=None, grade="early_skip"),
        _event(gain=None, grade="unknown"),
        _event(gain=3.0, grade="bad"),
    ]

    stats = compute_band_stats(events)

    assert stats[("calm_down", 5)].n == 2
    assert stats[("calm_down", 5)].mean_gain == 2.5


def test_residualisation_subtracts_the_band_mean() -> None:
    """The point of Phase 3: strip out the settling that happens anyway."""

    band_events = [_event(gain=2.0) for _ in range(20)]
    stats = compute_band_stats(band_events)

    residual, applied = residualize(_event(gain=3.0), stats, PARAMS)

    assert applied is True
    assert residual == pytest.approx(1.0)


def test_a_track_matching_the_band_average_residualises_to_zero() -> None:
    """Peak-triggered settling earns nothing once the bias is removed."""

    stats = compute_band_stats([_event(gain=2.0) for _ in range(20)])

    residual, applied = residualize(_event(gain=2.0), stats, PARAMS)

    assert applied is True
    assert residual == pytest.approx(0.0)


def test_residualisation_is_skipped_below_the_evidence_floor() -> None:
    stats = compute_band_stats([_event(gain=2.0) for _ in range(5)])

    residual, applied = residualize(_event(gain=3.0), stats, PARAMS)

    assert applied is False
    assert residual == 3.0


def test_residualisation_floor_is_configurable() -> None:
    stats = compute_band_stats([_event(gain=2.0) for _ in range(5)])
    lenient = EffectScoringParams(residualize_min_n=3)

    residual, applied = residualize(_event(gain=3.0), stats, lenient)

    assert applied is True
    assert residual == pytest.approx(1.0)


def test_residualisation_needs_a_band() -> None:
    stats = compute_band_stats([_event(gain=2.0) for _ in range(20)])

    residual, applied = residualize(_event(gain=3.0, band=None), stats, PARAMS)

    assert applied is False
    assert residual == 3.0


def test_residualisation_of_a_missing_gain_is_none() -> None:
    residual, applied = residualize(_event(gain=None), {}, PARAMS)

    assert residual is None
    assert applied is False


def test_residualisation_does_not_cross_target_effects() -> None:
    """calm_down and refresh_up have different natural drift."""

    stats = compute_band_stats(
        [_event(gain=2.0, target="calm_down") for _ in range(20)]
    )

    residual, applied = residualize(
        _event(gain=3.0, target="refresh_up"), stats, PARAMS
    )

    assert applied is False
    assert residual == 3.0


# --------------------------------------------------------------------------
# Grading
# --------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("residual", "expected"),
    [(1.0, "good"), (0.5, "good"), (0.49, "neutral"), (0.0, "neutral"), (-0.5, "bad")],
)
def test_grade_thresholds(residual: float, expected: str) -> None:
    assert grade_from_residual(residual, PARAMS) == expected


def test_a_raw_good_can_become_neutral_after_residualisation() -> None:
    """The correction that keeps peak-triggered luck out of the ranking."""

    stats = compute_band_stats([_event(gain=2.0) for _ in range(20)])

    scored = score_event(_event(gain=2.2, grade="good"), stats, PARAMS, now=NOW)

    assert scored is not None
    assert scored.event.provisional_grade == "good"
    assert scored.grade == "neutral"
    assert scored.base_score == 0.0
    assert scored.residualized is True


def test_a_raw_neutral_can_become_bad_after_residualisation() -> None:
    stats = compute_band_stats([_event(gain=2.0) for _ in range(20)])

    scored = score_event(_event(gain=1.0, grade="neutral"), stats, PARAMS, now=NOW)

    assert scored is not None
    assert scored.grade == "bad"
    assert scored.base_score == -1.0


@pytest.mark.parametrize(
    ("grade", "expected"), [("early_skip", -2.0), ("late_skip", -1.0)]
)
def test_skip_scores_are_terminal_and_need_no_residual(
    grade: str, expected: float
) -> None:
    scored = score_event(_event(grade=grade, gain=None), {}, PARAMS, now=NOW)

    assert scored is not None
    assert scored.grade == grade
    assert scored.base_score == expected
    assert scored.residual is None


@pytest.mark.parametrize("grade", ["unknown", "discarded"])
def test_non_scoring_grades_produce_no_event(grade: str) -> None:
    """Never folded in as neutral: that would feed noise to the model."""

    assert score_event(_event(grade=grade, gain=None), {}, PARAMS, now=NOW) is None


def test_an_unrecognised_grade_is_not_silently_scored() -> None:
    assert score_event(_event(grade="excellent"), {}, PARAMS, now=NOW) is None


def test_a_physiological_grade_without_a_gain_is_dropped() -> None:
    assert score_event(_event(grade="good", gain=None), {}, PARAMS, now=NOW) is None


# --------------------------------------------------------------------------
# Decay
# --------------------------------------------------------------------------


def test_a_fresh_event_has_full_weight() -> None:
    assert decay_weight(NOW, now=NOW, params=PARAMS) == pytest.approx(1.0)


def test_weight_halves_at_the_half_life() -> None:
    at_half_life = NOW - timedelta(days=PARAMS.half_life_days)

    assert decay_weight(at_half_life, now=NOW, params=PARAMS) == pytest.approx(0.5)


def test_weight_is_zero_past_the_window() -> None:
    old = NOW - timedelta(days=PARAMS.window_days + 1)

    assert decay_weight(old, now=NOW, params=PARAMS) == 0.0


def test_a_future_timestamp_does_not_earn_more_than_full_weight() -> None:
    """Clock skew between the two services must not inflate a score."""

    future = NOW + timedelta(hours=6)

    assert decay_weight(future, now=NOW, params=PARAMS) == pytest.approx(1.0)


def test_grading_is_independent_of_the_window() -> None:
    """An event too old to weigh is still graded, so replay stays comparable."""

    ancient = _event(age_days=PARAMS.window_days + 10, gain=3.0)

    scored = score_event(ancient, {}, PARAMS, now=NOW)

    assert scored is not None
    assert scored.grade == "good"
    assert scored.weight == 0.0


# --------------------------------------------------------------------------
# Aggregate and layers
# --------------------------------------------------------------------------


def test_shrinkage_pulls_a_thin_mean_toward_zero() -> None:
    agg = Aggregate()
    agg.add(1.0, 1.0)

    # One observation of +1 with k=3 gives 1/(1+3), not 1.0.
    assert agg.mean(3.0) == pytest.approx(0.25)


def test_shrinkage_relaxes_as_evidence_accumulates() -> None:
    agg = Aggregate()
    for _ in range(20):
        agg.add(1.0, 1.0)

    assert agg.mean(3.0) == pytest.approx(20 / 23)


def test_a_single_bad_playback_is_not_fatal() -> None:
    agg = Aggregate()
    agg.add(1.0, -2.0)

    assert agg.mean(3.0) == pytest.approx(-0.5)


def _statistics(events: list[EffectEvent], attributes: dict[str, TrackAttributes], **kw):
    params = EffectScoringParams(**kw) if kw else PARAMS
    return build_statistics(events, attributes, params, now=NOW)


def test_track_evidence_drives_the_score() -> None:
    events = [_event(track_id=TRACK_A, gain=3.0, band=None) for _ in range(5)]
    attrs = {TRACK_A: _attrs()}

    stats = _statistics(events, attrs)
    score = score_candidate(TRACK_A, stats, attrs, driver_id="driver_001")

    assert score.effect_mean > 0
    assert score.n_track_effective == pytest.approx(5.0)


def test_an_unseen_track_falls_back_to_its_artist() -> None:
    """Track evidence is far too sparse to rank on alone."""

    events = [_event(track_id=TRACK_A, gain=3.0, band=None) for _ in range(5)]
    attrs = {
        TRACK_A: _attrs("Artist A", ("jazz",)),
        TRACK_B: _attrs("Artist A", ("jazz",)),
    }

    stats = _statistics(events, attrs)
    score = score_candidate(TRACK_B, stats, attrs, driver_id="driver_001")

    assert score.n_track_effective == 0.0
    assert score.effect_mean > 0
    layers = {layer.layer: layer for layer in score.layers}
    assert layers["track"].n_global == 0.0
    assert layers["artist"].n_global == pytest.approx(5.0)


def test_an_unseen_artist_falls_back_to_genre() -> None:
    events = [_event(track_id=TRACK_A, gain=3.0, band=None) for _ in range(5)]
    attrs = {
        TRACK_A: _attrs("Artist A", ("jazz",)),
        TRACK_C: _attrs("Totally Different", ("jazz",)),
    }

    stats = _statistics(events, attrs)
    score = score_candidate(TRACK_C, stats, attrs, driver_id="driver_001")

    layers = {layer.layer: layer for layer in score.layers}
    assert layers["track"].n_global == 0.0
    assert layers["artist"].n_global == 0.0
    assert layers["genre"].n_global == pytest.approx(5.0)
    assert score.effect_mean > 0


def test_a_track_with_no_evidence_anywhere_scores_zero() -> None:
    """The correct starting state for every track in the catalogue."""

    stats = _statistics([], {})
    score = score_candidate(TRACK_A, stats, {}, driver_id="driver_001")

    assert score.effect_mean == 0.0
    assert all(layer.n_global == 0.0 for layer in score.layers)


def test_the_provisional_grade_is_advisory_and_the_residual_decides() -> None:
    """mimamori's grade is a record of its local view, not an instruction.

    A row labelled ``bad`` whose gain is strongly positive scores as good, which
    is the whole point of recomputing rather than trusting the sender.
    """

    scored = score_event(_event(grade="bad", gain=3.0, band=None), {}, PARAMS, now=NOW)

    assert scored is not None
    assert scored.event.provisional_grade == "bad"
    assert scored.grade == "good"
    assert scored.base_score == 1.0


def test_track_evidence_outweighs_genre_evidence() -> None:
    """Layer priors: specific evidence should dominate generalisation."""

    events = [_event(track_id=TRACK_A, gain=3.0, band=None) for _ in range(5)]
    events += [
        _event(track_id=TRACK_B, gain=-3.0, band=None, grade="bad") for _ in range(5)
    ]
    attrs = {
        TRACK_A: _attrs("Artist A", ("jazz",)),
        TRACK_B: _attrs("Artist B", ("jazz",)),
    }

    stats = _statistics(events, attrs)
    score_a = score_candidate(TRACK_A, stats, attrs, driver_id="driver_001")

    layers = {layer.layer: layer for layer in score_a.layers}
    # Its own track evidence is positive while the shared genre is mixed.
    assert layers["track"].blended > layers["genre"].blended


def test_multi_genre_tracks_do_not_accumulate_extra_evidence() -> None:
    """Summing genres would let a many-genre track look better evidenced."""

    events = [_event(track_id=TRACK_A, gain=3.0, band=None) for _ in range(4)]
    one_genre = {TRACK_A: _attrs("A", ("jazz",)), TRACK_B: _attrs("B", ("jazz",))}
    many_genres = {
        TRACK_A: _attrs("A", ("jazz", "lofi", "chill")),
        TRACK_B: _attrs("B", ("jazz", "lofi", "chill")),
    }

    single = score_candidate(
        TRACK_B, _statistics(events, one_genre), one_genre, driver_id="d"
    )
    multi = score_candidate(
        TRACK_B, _statistics(events, many_genres), many_genres, driver_id="d"
    )

    genre_single = next(x for x in single.layers if x.layer == "genre")
    genre_multi = next(x for x in multi.layers if x.layer == "genre")
    assert genre_multi.n_global == pytest.approx(genre_single.n_global)


def test_personal_evidence_takes_over_as_it_accumulates() -> None:
    events = [
        _event(track_id=TRACK_A, driver_id="other", gain=3.0, band=None, grade="bad")
        for _ in range(10)
    ]
    events += [
        _event(track_id=TRACK_A, driver_id="mine", gain=3.0, band=None, grade="good")
        for _ in range(20)
    ]
    attrs = {TRACK_A: _attrs()}

    stats = _statistics(events, attrs)
    mine = score_candidate(TRACK_A, stats, attrs, driver_id="mine")
    other = score_candidate(TRACK_A, stats, attrs, driver_id="other")

    # Same global pool, opposite personal histories.
    assert mine.effect_mean > other.effect_mean
    track_mine = next(x for x in mine.layers if x.layer == "track")
    assert track_mine.beta > 0.7


def test_a_driver_with_no_history_leans_on_the_global_prior() -> None:
    events = [
        _event(track_id=TRACK_A, driver_id="other", gain=3.0, band=None)
        for _ in range(10)
    ]
    attrs = {TRACK_A: _attrs()}

    stats = _statistics(events, attrs)
    score = score_candidate(TRACK_A, stats, attrs, driver_id="newcomer")

    track = next(x for x in score.layers if x.layer == "track")
    assert track.beta == 0.0
    assert track.blended == pytest.approx(track.mean_global)
    assert score.effect_mean > 0


def test_recent_evidence_outweighs_stale_evidence() -> None:
    fresh = [_event(track_id=TRACK_A, gain=3.0, band=None, age_days=0) for _ in range(3)]
    stale = [
        _event(track_id=TRACK_B, gain=3.0, band=None, age_days=20) for _ in range(3)
    ]
    attrs = {TRACK_A: _attrs("A", ()), TRACK_B: _attrs("B", ())}

    stats = _statistics(fresh + stale, attrs)
    a = score_candidate(TRACK_A, stats, attrs, driver_id="d")
    b = score_candidate(TRACK_B, stats, attrs, driver_id="d")

    assert a.effect_mean > b.effect_mean


# --------------------------------------------------------------------------
# Exploration
# --------------------------------------------------------------------------


def test_an_unobserved_track_gets_the_largest_bonus() -> None:
    unseen = explore_bonus(n_track_effective=0.0, total_weight=100.0, params=PARAMS)
    seen = explore_bonus(n_track_effective=20.0, total_weight=100.0, params=PARAMS)

    assert unseen > seen


def test_the_bonus_shrinks_as_evidence_accumulates() -> None:
    bonuses = [
        explore_bonus(n_track_effective=n, total_weight=100.0, params=PARAMS)
        for n in (0, 1, 5, 20, 100)
    ]

    assert bonuses == sorted(bonuses, reverse=True)


def test_the_bonus_is_zero_with_no_history_at_all() -> None:
    assert explore_bonus(
        n_track_effective=0.0, total_weight=0.0, params=PARAMS
    ) == pytest.approx(0.0)


def test_the_bonus_scales_with_the_exploration_constant() -> None:
    quiet = EffectScoringParams(explore_c=0.0)
    loud = EffectScoringParams(explore_c=2.0)

    assert explore_bonus(n_track_effective=0.0, total_weight=100.0, params=quiet) == 0.0
    assert explore_bonus(
        n_track_effective=0.0, total_weight=100.0, params=loud
    ) == pytest.approx(2 * math.sqrt(math.log(101)))


def test_a_negatively_scored_track_keeps_a_bonus_so_it_can_be_retried() -> None:
    """Without this the loop self-locks and the catalogue keeps shrinking."""

    events = [
        _event(track_id=TRACK_A, grade="early_skip", gain=None) for _ in range(2)
    ]
    attrs = {TRACK_A: _attrs()}

    stats = _statistics(events, attrs)
    score = score_candidate(TRACK_A, stats, attrs, driver_id="d")

    assert score.effect_mean < 0
    assert score.explore_bonus > 0


# --------------------------------------------------------------------------
# Batch scoring and traces
# --------------------------------------------------------------------------


def test_score_candidates_returns_one_entry_per_track() -> None:
    stats = _statistics([], {})

    scores = score_candidates([TRACK_A, TRACK_B], stats, {}, driver_id="d")

    assert set(scores) == {TRACK_A, TRACK_B}


def test_the_trace_exposes_every_layer() -> None:
    events = [_event(track_id=TRACK_A, gain=3.0, band=None) for _ in range(3)]
    attrs = {TRACK_A: _attrs()}

    stats = _statistics(events, attrs)
    trace = score_candidate(TRACK_A, stats, attrs, driver_id="d").as_trace()

    assert [layer["layer"] for layer in trace["layers"]] == ["track", "artist", "genre"]
    assert "effect_mean" in trace and "explore_bonus" in trace


def test_grade_distribution_counts_final_grades_and_skips() -> None:
    events = [
        _event(gain=3.0, band=None, grade="good"),
        _event(gain=0.0, band=None, grade="neutral"),
        _event(grade="early_skip", gain=None),
        _event(grade="unknown", gain=None),
    ]

    stats = _statistics(events, {})
    counts = grade_distribution(stats)

    assert counts["good"] == 1
    assert counts["neutral"] == 1
    assert counts["early_skip"] == 1
    assert counts["skipped"] == 1


def test_grade_shift_reports_what_residualisation_moved() -> None:
    """If nothing moves, the debiasing is not earning its complexity."""

    events = [
        _event(track_id=f"t{i}", gain=2.0, grade="good") for i in range(20)
    ]
    attrs = {f"t{i}": _attrs() for i in range(20)}

    stats = _statistics(events, attrs)
    shift = grade_shift(events, stats)

    # Every event sits exactly at its band mean, so all become neutral.
    assert shift.get("good->neutral") == 20
    assert "unchanged" not in shift


def test_grade_shift_reports_unchanged_when_debiasing_is_inactive() -> None:
    events = [_event(track_id=f"t{i}", gain=2.0, grade="good") for i in range(5)]
    attrs = {f"t{i}": _attrs() for i in range(5)}

    stats = _statistics(events, attrs)
    shift = grade_shift(events, stats)

    assert shift.get("unchanged") == 5
