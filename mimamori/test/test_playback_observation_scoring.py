from __future__ import annotations

import pytest

from app.services.playback_observation.scoring import (
    RULE_VERSION,
    PlaybackFacts,
    ScoringParams,
    TensionSample,
    compute_measurement,
    compute_window_stats,
    oriented_gain,
    target_level,
)


PARAMS = ScoringParams()


def _samples(
    *,
    baseline_level: int | None = 4,
    effect_level: int | None = 2,
    baseline_count: int = 6,
    usable: bool = True,
    interval_ms: int = 5000,
    track_length_ms: int = 180_000,
) -> list[TensionSample]:
    """A playback trace: baseline before zero, effect after the lag window."""

    samples: list[TensionSample] = []
    for i in range(baseline_count, 0, -1):
        samples.append(
            TensionSample(
                offset_ms=-i * interval_ms,
                fusion_level=baseline_level if usable else None,
                usable=usable and baseline_level is not None,
            )
        )
    offset = 0
    while offset < track_length_ms:
        in_effect = offset >= int(PARAMS.effect_start_sec * 1000)
        level = effect_level if in_effect else baseline_level
        samples.append(
            TensionSample(
                offset_ms=offset,
                fusion_level=level if usable else None,
                usable=usable and level is not None,
            )
        )
        offset += interval_ms
    return samples


def _facts(**overrides: object) -> PlaybackFacts:
    base: dict[str, object] = {
        "driver_id": "driver_001",
        "track_id": "spotify:track:001",
        "is_recommended": True,
        "target_effect": "calm_down",
        "end_reason": "completed",
        "skip_at_ms": None,
        "completion_ratio": 1.0,
    }
    base.update(overrides)
    return PlaybackFacts(**base)  # type: ignore[arg-type]


# --------------------------------------------------------------------------
# target band and oriented gain
# --------------------------------------------------------------------------


def test_target_level_per_effect() -> None:
    assert target_level("calm_down", PARAMS) == 2.0
    assert target_level("refresh_up", PARAMS) == 3.0
    assert target_level(None, PARAMS) is None
    assert target_level("something_else", PARAMS) is None


def test_oriented_gain_reduces_to_a_plain_drop_for_calm_down() -> None:
    # Baseline above the target: moving down by 2 gains exactly 2.
    assert oriented_gain(baseline_mean=5.0, effect_mean=3.0, target=2.0) == 2.0


def test_oriented_gain_is_negative_when_moving_away_from_target() -> None:
    assert oriented_gain(baseline_mean=3.0, effect_mean=5.0, target=2.0) == -2.0


def test_oriented_gain_is_zero_when_there_is_no_room_to_improve() -> None:
    assert oriented_gain(baseline_mean=2.0, effect_mean=2.0, target=2.0) == 0.0


def test_oriented_gain_rewards_rising_toward_the_refresh_band() -> None:
    """A drowsy driver sits low; refresh_up wants the middle, not the top."""

    assert oriented_gain(baseline_mean=1.0, effect_mean=3.0, target=3.0) == 2.0
    # Overshooting past the band is not an improvement.
    assert oriented_gain(baseline_mean=3.0, effect_mean=5.0, target=3.0) == -2.0


def test_oriented_gain_credits_coming_down_to_the_refresh_band_too() -> None:
    assert oriented_gain(baseline_mean=5.0, effect_mean=3.0, target=3.0) == 2.0


# --------------------------------------------------------------------------
# window statistics
# --------------------------------------------------------------------------


def test_window_stats_splits_baseline_and_effect() -> None:
    stats = compute_window_stats(_samples(), PARAMS)

    assert stats.baseline_mean == 4.0
    assert stats.effect_mean == 2.0
    assert stats.baseline_n > 0
    assert stats.effect_n > 0
    assert stats.coverage_ratio == 1.0


def test_window_stats_excludes_the_physiological_lag_window() -> None:
    """Samples between 0 and effect_start belong to neither window."""

    samples = [
        TensionSample(offset_ms=-10_000, fusion_level=4, usable=True),
        TensionSample(offset_ms=-5_000, fusion_level=4, usable=True),
        TensionSample(offset_ms=0, fusion_level=1, usable=True),
        TensionSample(offset_ms=30_000, fusion_level=1, usable=True),
        TensionSample(offset_ms=60_000, fusion_level=2, usable=True),
        TensionSample(offset_ms=65_000, fusion_level=2, usable=True),
    ]

    stats = compute_window_stats(samples, PARAMS)

    assert stats.baseline_n == 2
    assert stats.baseline_mean == 4.0
    # The level-1 samples inside the lag window must not pull the effect mean.
    assert stats.effect_n == 2
    assert stats.effect_mean == 2.0


def test_window_stats_ignores_samples_before_the_baseline_window() -> None:
    samples = [
        TensionSample(offset_ms=-90_000, fusion_level=1, usable=True),
        TensionSample(offset_ms=-10_000, fusion_level=4, usable=True),
    ]

    stats = compute_window_stats(samples, PARAMS)

    assert stats.baseline_n == 1
    assert stats.baseline_mean == 4.0


def test_window_stats_counts_unusable_samples_against_coverage() -> None:
    samples = [
        TensionSample(offset_ms=-10_000, fusion_level=4, usable=True),
        TensionSample(offset_ms=-5_000, fusion_level=None, usable=False),
        TensionSample(offset_ms=60_000, fusion_level=2, usable=True),
        TensionSample(offset_ms=65_000, fusion_level=None, usable=False),
    ]

    stats = compute_window_stats(samples, PARAMS)

    assert stats.coverage_ratio == 0.5


def test_window_stats_ignores_a_level_present_without_usability() -> None:
    """A level from analysis mode or a stopped session must not be consumed."""

    samples = [
        TensionSample(offset_ms=-10_000, fusion_level=4, usable=False),
        TensionSample(offset_ms=60_000, fusion_level=2, usable=False),
    ]

    stats = compute_window_stats(samples, PARAMS)

    assert stats.baseline_n == 0
    assert stats.effect_n == 0
    assert stats.coverage_ratio == 0.0


def test_window_stats_on_empty_input() -> None:
    stats = compute_window_stats([], PARAMS)

    assert stats.baseline_mean is None
    assert stats.effect_mean is None
    assert stats.coverage_ratio is None


# --------------------------------------------------------------------------
# grade branches, in the order of design document section 7
# --------------------------------------------------------------------------


def test_not_recommended_is_discarded() -> None:
    result = compute_measurement(_samples(), _facts(is_recommended=False))

    assert result.provisional_grade == "discarded"
    assert result.unknown_reason == "not_recommended"


@pytest.mark.parametrize("driver_id", ["unknown", "UNKNOWN", "", "  "])
def test_unresolved_driver_is_discarded(driver_id: str) -> None:
    result = compute_measurement(_samples(), _facts(driver_id=driver_id))

    assert result.provisional_grade == "discarded"
    assert result.unknown_reason == "invalid_driver"


def test_missing_track_is_discarded() -> None:
    result = compute_measurement(_samples(), _facts(track_id="  "))

    assert result.provisional_grade == "discarded"
    assert result.unknown_reason == "invalid_track"


def test_skip_within_30s_is_an_early_skip() -> None:
    result = compute_measurement(
        _samples(),
        _facts(end_reason="user_skip", skip_at_ms=12_000, completion_ratio=0.07),
    )

    assert result.provisional_grade == "early_skip"
    assert result.unknown_reason is None
    # Window statistics are still recorded for later re-scoring.
    assert result.baseline_n > 0


def test_skip_exactly_at_30s_is_not_an_early_skip() -> None:
    result = compute_measurement(
        _samples(),
        _facts(end_reason="user_skip", skip_at_ms=30_000, completion_ratio=0.17),
    )

    assert result.provisional_grade == "late_skip"


def test_skip_after_30s_below_half_is_a_late_skip() -> None:
    result = compute_measurement(
        _samples(),
        _facts(end_reason="user_skip", skip_at_ms=70_000, completion_ratio=0.39),
    )

    assert result.provisional_grade == "late_skip"


def test_skip_after_half_the_track_falls_through_to_physiology() -> None:
    """Half-listened then changed is a normal end of listening, not a rejection."""

    result = compute_measurement(
        _samples(),
        _facts(end_reason="user_skip", skip_at_ms=120_000, completion_ratio=0.67),
    )

    assert result.provisional_grade == "good"
    assert result.oriented_gain == pytest.approx(2.0)


def test_skip_without_a_known_position_is_unknown() -> None:
    result = compute_measurement(
        _samples(),
        _facts(end_reason="user_skip", skip_at_ms=None),
    )

    assert result.provisional_grade == "unknown"
    assert result.unknown_reason == "missing_skip_position"


@pytest.mark.parametrize(
    "end_reason", ["pause_timeout", "replaced", "session_lost", "error"]
)
def test_non_user_interruptions_never_earn_a_penalty(end_reason: str) -> None:
    """Pausing, a Bluetooth drop or a system switch is not the track's fault."""

    result = compute_measurement(
        _samples(), _facts(end_reason=end_reason, completion_ratio=0.1)
    )

    assert result.provisional_grade == "unknown"
    assert result.unknown_reason == "non_user_interruption"


def test_missing_target_effect_is_unknown() -> None:
    result = compute_measurement(_samples(), _facts(target_effect=None))

    assert result.provisional_grade == "unknown"
    assert result.unknown_reason == "target_effect_unknown"


def test_too_few_baseline_samples_is_unknown() -> None:
    samples = [
        TensionSample(offset_ms=-5_000, fusion_level=4, usable=True),
    ] + [
        TensionSample(offset_ms=60_000 + i * 5_000, fusion_level=2, usable=True)
        for i in range(10)
    ]

    result = compute_measurement(samples, _facts())

    assert result.provisional_grade == "unknown"
    assert result.unknown_reason == "insufficient_baseline"


def test_too_few_effect_samples_is_unknown() -> None:
    samples = [
        TensionSample(offset_ms=-5_000 * (i + 1), fusion_level=4, usable=True)
        for i in range(6)
    ] + [TensionSample(offset_ms=60_000, fusion_level=2, usable=True)]

    result = compute_measurement(samples, _facts())

    assert result.provisional_grade == "unknown"
    assert result.unknown_reason == "insufficient_effect"


def test_low_coverage_is_unknown_even_with_enough_samples() -> None:
    """Enough usable points in each window, but most of the span is missing."""

    samples: list[TensionSample] = []
    for i in range(3):
        samples.append(
            TensionSample(offset_ms=-25_000 + i * 5_000, fusion_level=4, usable=True)
        )
    for i in range(3):
        samples.append(
            TensionSample(offset_ms=60_000 + i * 5_000, fusion_level=2, usable=True)
        )
    # A long unusable stretch drags coverage below the floor.
    for i in range(30):
        samples.append(
            TensionSample(offset_ms=80_000 + i * 5_000, fusion_level=None, usable=False)
        )

    result = compute_measurement(samples, _facts())

    assert result.provisional_grade == "unknown"
    assert result.unknown_reason == "low_coverage"


def test_unknown_is_never_reported_as_neutral() -> None:
    """The distinction that keeps noise out of the model."""

    result = compute_measurement([], _facts())

    assert result.provisional_grade == "unknown"
    assert result.oriented_gain is None


def test_improvement_is_graded_good() -> None:
    result = compute_measurement(_samples(baseline_level=5, effect_level=2), _facts())

    assert result.provisional_grade == "good"
    assert result.oriented_gain == pytest.approx(3.0)
    assert result.rule_version == RULE_VERSION


def test_no_change_is_graded_neutral() -> None:
    result = compute_measurement(_samples(baseline_level=4, effect_level=4), _facts())

    assert result.provisional_grade == "neutral"
    assert result.oriented_gain == pytest.approx(0.0)


def test_deterioration_is_graded_bad() -> None:
    result = compute_measurement(_samples(baseline_level=2, effect_level=5), _facts())

    assert result.provisional_grade == "bad"
    assert result.oriented_gain == pytest.approx(-3.0)


def test_calm_down_from_an_already_calm_baseline_is_neutral_not_good() -> None:
    """No room to improve must not be credited to the track."""

    result = compute_measurement(
        _samples(baseline_level=2, effect_level=2), _facts(target_effect="calm_down")
    )

    assert result.provisional_grade == "neutral"


def test_the_same_trace_grades_differently_per_target_effect() -> None:
    """The band model, not a signed difference, decides what counts as better.

    Dropping 3 -> 1 leaves a calm_down driver the same distance from the band
    (one above, then one below), while for refresh_up it is a clear slide away
    from the target.
    """

    dropping = _samples(baseline_level=3, effect_level=1)

    assert (
        compute_measurement(dropping, _facts(target_effect="calm_down")).provisional_grade
        == "neutral"
    )
    assert (
        compute_measurement(
            dropping, _facts(target_effect="refresh_up")
        ).provisional_grade
        == "bad"
    )


def test_rising_into_the_refresh_band_is_good_but_not_for_calm_down() -> None:
    rising = _samples(baseline_level=1, effect_level=3)

    assert (
        compute_measurement(rising, _facts(target_effect="refresh_up")).provisional_grade
        == "good"
    )
    # Symmetric around the calm band, so neither better nor worse.
    assert (
        compute_measurement(rising, _facts(target_effect="calm_down")).provisional_grade
        == "neutral"
    )


def test_climbing_far_above_the_calm_band_is_bad() -> None:
    result = compute_measurement(
        _samples(baseline_level=1, effect_level=5), _facts(target_effect="calm_down")
    )

    assert result.provisional_grade == "bad"
    assert result.oriented_gain == pytest.approx(-2.0)


@pytest.mark.parametrize(
    ("gain_levels", "expected"),
    [
        ((4, 3), "good"),  # gain 1.0, above threshold
        ((4, 4), "neutral"),  # gain 0.0
        ((3, 4), "bad"),  # gain -1.0
    ],
)
def test_threshold_boundaries(gain_levels: tuple[int, int], expected: str) -> None:
    baseline, effect = gain_levels
    result = compute_measurement(
        _samples(baseline_level=baseline, effect_level=effect), _facts()
    )

    assert result.provisional_grade == expected


def test_threshold_is_configurable() -> None:
    samples = _samples(baseline_level=4, effect_level=3)  # gain 1.0

    strict = compute_measurement(samples, _facts(), ScoringParams(grade_threshold=2.0))
    loose = compute_measurement(samples, _facts(), ScoringParams(grade_threshold=0.5))

    assert strict.provisional_grade == "neutral"
    assert loose.provisional_grade == "good"


def test_discarded_takes_precedence_over_an_early_skip() -> None:
    """Order matters: an unusable driver id short-circuits before grading."""

    result = compute_measurement(
        _samples(),
        _facts(driver_id="unknown", end_reason="user_skip", skip_at_ms=1_000),
    )

    assert result.provisional_grade == "discarded"


def test_early_skip_takes_precedence_over_insufficient_samples() -> None:
    result = compute_measurement(
        [],
        _facts(end_reason="user_skip", skip_at_ms=5_000, completion_ratio=0.03),
    )

    assert result.provisional_grade == "early_skip"
