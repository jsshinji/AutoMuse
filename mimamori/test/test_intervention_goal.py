"""GoalEvaluator unit tests (intervention loop, Phase A / A2).

The cases that matter most here are the ones that separate this module from
``scoring.py``: a band predicate rather than a point target, a window clamped
to the effect start, and the fact that ``achieved`` carries no claim about the
track's effect.
"""

from __future__ import annotations

import pytest

from app.services.intervention.goal import (
    GoalParams,
    TargetBand,
    band_for,
    distance_to_target,
    evaluate,
    window_bounds,
)
from app.services.playback_observation.scoring import TensionSample


CALM = TargetBand(1.0, 2.0)
REFRESH = TargetBand(2.5, 3.5)


def params(**overrides: object) -> GoalParams:
    base: dict[str, object] = {
        "evaluation_window_sec": 30.0,
        "effect_start_sec": 60.0,
        "min_valid_samples": 3,
        "min_coverage_ratio": 0.6,
        "progress_threshold": 0.5,
        "calm_down": CALM,
        "refresh_up": REFRESH,
    }
    base.update(overrides)
    return GoalParams(**base)  # type: ignore[arg-type]


def samples(
    levels: list[float | None],
    *,
    start_ms: int = 60_000,
    step_ms: int = 5_000,
) -> list[TensionSample]:
    """One sample per step. ``None`` means present but unusable."""

    return [
        TensionSample(
            offset_ms=start_ms + index * step_ms,
            fusion_level=None if level is None else int(level),
            usable=level is not None,
        )
        for index, level in enumerate(levels)
    ]


# --------------------------------------------------------------------------
# distance_to_target
# --------------------------------------------------------------------------


class TestDistanceToTarget:
    @pytest.mark.parametrize("value", [1.0, 1.5, 2.0])
    def test_inside_the_band_is_zero(self, value: float) -> None:
        assert distance_to_target(value, CALM) == 0.0

    def test_above_the_band_measures_from_the_high_edge(self) -> None:
        assert distance_to_target(4.5, CALM) == pytest.approx(2.5)

    def test_below_the_band_measures_from_the_low_edge(self) -> None:
        assert distance_to_target(1.5, REFRESH) == pytest.approx(1.0)

    def test_never_negative(self) -> None:
        for value in (0.0, 1.0, 2.5, 3.5, 5.0):
            assert distance_to_target(value, REFRESH) >= 0.0

    def test_overshooting_calm_down_is_not_penalised(self) -> None:
        """The behaviour that differs from scoring.oriented_gain.

        With the single-point target of 2.0 that scoring.py uses, reaching 1.0
        scores *worse* than reaching exactly 2.0. Inside a band both are simply
        arrival.
        """

        assert distance_to_target(1.0, CALM) == distance_to_target(2.0, CALM) == 0.0

    def test_degenerate_band_behaves_like_a_point(self) -> None:
        point = TargetBand(2.0, 2.0)
        assert distance_to_target(2.0, point) == 0.0
        assert distance_to_target(3.0, point) == pytest.approx(1.0)
        assert distance_to_target(1.0, point) == pytest.approx(1.0)


class TestBandFor:
    def test_known_effects(self) -> None:
        assert band_for("calm_down", params()) == CALM
        assert band_for("refresh_up", params()) == REFRESH

    @pytest.mark.parametrize("effect", [None, "", "unknown_effect"])
    def test_unknown_effects_have_no_band(self, effect: str | None) -> None:
        assert band_for(effect, params()) is None


# --------------------------------------------------------------------------
# window_bounds
# --------------------------------------------------------------------------


class TestWindowBounds:
    def test_full_window_once_past_the_effect_start(self) -> None:
        assert window_bounds(120_000, params()) == (90_000, 120_000)

    def test_window_is_clamped_to_the_effect_start(self) -> None:
        """At 75s the naive window would be [45s, 75s], reaching 15 seconds
        into the previous track's carry-over."""

        assert window_bounds(75_000, params()) == (60_000, 75_000)

    def test_exactly_at_the_effect_start_is_an_empty_window(self) -> None:
        start, end = window_bounds(60_000, params())
        assert start == end == 60_000

    def test_before_the_effect_start_is_inverted(self) -> None:
        start, end = window_bounds(30_000, params())
        assert start > end

    def test_default_first_evaluation_needs_no_clamping(self) -> None:
        """The 90s default is chosen so the clamp never has to fire."""

        assert window_bounds(90_000, params()) == (60_000, 90_000)


# --------------------------------------------------------------------------
# evaluate: unknown paths
# --------------------------------------------------------------------------


class TestUnknown:
    def test_missing_target_effect(self) -> None:
        result = evaluate(
            samples([4, 4, 4, 4]),
            now_offset_ms=90_000,
            target_effect=None,
            baseline_distance=2.5,
            params=params(),
        )
        assert result.result == "unknown"
        assert result.unknown_reason == "target_effect_unknown"

    def test_before_the_effect_window(self) -> None:
        result = evaluate(
            samples([4, 4, 4]),
            now_offset_ms=30_000,
            target_effect="calm_down",
            baseline_distance=2.5,
            params=params(),
        )
        assert result.result == "unknown"
        assert result.unknown_reason == "before_effect_window"

    def test_no_samples_at_all(self) -> None:
        result = evaluate(
            [],
            now_offset_ms=90_000,
            target_effect="calm_down",
            baseline_distance=2.5,
            params=params(),
        )
        assert result.result == "unknown"
        assert result.unknown_reason == "insufficient_samples"
        assert result.window_n == 0
        assert result.coverage_ratio is None

    def test_too_few_usable_samples(self) -> None:
        result = evaluate(
            samples([4, 4]),
            now_offset_ms=90_000,
            target_effect="calm_down",
            baseline_distance=2.5,
            params=params(),
        )
        assert result.result == "unknown"
        assert result.unknown_reason == "insufficient_samples"
        assert result.window_n == 2

    def test_low_coverage(self) -> None:
        # 3 usable out of 7 present = 0.43, under the 0.6 floor, but the usable
        # count alone would have passed.
        result = evaluate(
            samples([4, None, 4, None, 4, None, None]),
            now_offset_ms=90_000,
            target_effect="calm_down",
            baseline_distance=2.5,
            params=params(),
        )
        assert result.result == "unknown"
        assert result.unknown_reason == "low_coverage"
        assert result.coverage_ratio == pytest.approx(3 / 7)

    def test_sample_count_is_checked_before_coverage(self) -> None:
        """Two usable of two present is perfect coverage and still not enough
        evidence; the reason must say so rather than reporting coverage."""

        result = evaluate(
            samples([4, 4]),
            now_offset_ms=90_000,
            target_effect="calm_down",
            baseline_distance=2.5,
            params=params(),
        )
        assert result.unknown_reason == "insufficient_samples"
        assert result.coverage_ratio == pytest.approx(1.0)

    def test_no_reference_at_all_is_unknown_not_plateau(self) -> None:
        """A missing baseline must not be reported as "the track did nothing"."""

        result = evaluate(
            samples([4, 4, 4, 4]),
            now_offset_ms=90_000,
            target_effect="calm_down",
            baseline_distance=None,
            previous_distance=None,
            params=params(),
        )
        assert result.result == "unknown"
        assert result.unknown_reason == "no_progress_reference"
        # The measurement is still reported, only the verdict is withheld.
        assert result.window_mean == pytest.approx(4.0)
        assert result.current_distance == pytest.approx(2.0)


# --------------------------------------------------------------------------
# evaluate: windowing
# --------------------------------------------------------------------------


class TestWindowing:
    def test_samples_before_the_window_are_excluded(self) -> None:
        """Pre-roll and early-playback samples must not enter the window."""

        early = samples([1, 1, 1, 1], start_ms=-30_000)
        recent = samples([4, 4, 4, 4], start_ms=90_000)

        result = evaluate(
            early + recent,
            now_offset_ms=105_000,
            target_effect="calm_down",
            baseline_distance=2.5,
            params=params(),
        )

        # Window is [75s, 105s]; only the 4s at 90s-105s qualify.
        assert result.window_mean == pytest.approx(4.0)
        assert result.window_total == 4

    def test_samples_after_now_are_excluded(self) -> None:
        result = evaluate(
            samples([2, 2, 2, 5, 5], start_ms=70_000),
            now_offset_ms=80_000,
            target_effect="calm_down",
            baseline_distance=2.5,
            params=params(),
        )
        # Window is [60s, 80s]; the samples at 85s and 90s are in the future.
        assert result.window_n == 3
        assert result.window_mean == pytest.approx(2.0)

    def test_the_clamp_shortens_the_window_rather_than_reaching_back(self) -> None:
        carry_over = samples([5, 5, 5], start_ms=45_000)
        current = samples([2, 2, 2], start_ms=60_000)

        result = evaluate(
            carry_over + current,
            now_offset_ms=75_000,
            target_effect="calm_down",
            baseline_distance=3.0,
            params=params(),
        )

        assert result.window_start_ms == 60_000
        assert result.window_mean == pytest.approx(2.0)


# --------------------------------------------------------------------------
# evaluate: verdicts
# --------------------------------------------------------------------------


class TestVerdicts:
    def test_achieved_inside_the_band(self) -> None:
        result = evaluate(
            samples([2, 2, 1, 2]),
            now_offset_ms=90_000,
            target_effect="calm_down",
            baseline_distance=2.5,
            previous_distance=1.0,
            params=params(),
        )
        assert result.result == "achieved"
        assert result.in_target_band is True
        assert result.current_distance == 0.0

    def test_achieved_on_the_band_edge(self) -> None:
        result = evaluate(
            samples([2, 2, 2, 2]),
            now_offset_ms=90_000,
            target_effect="calm_down",
            baseline_distance=2.5,
            params=params(),
        )
        assert result.result == "achieved"

    def test_achieved_needs_no_progress(self) -> None:
        """D1's headline consequence: arriving is judged on absolute position.

        A driver already at the band gets `achieved` with zero progress, which
        is exactly the case that will also grade `neutral` downstream.
        """

        result = evaluate(
            samples([2, 2, 2, 2]),
            now_offset_ms=90_000,
            target_effect="calm_down",
            baseline_distance=0.0,
            previous_distance=0.0,
            params=params(),
        )
        assert result.result == "achieved"
        assert result.overall_progress == pytest.approx(0.0)
        assert result.recent_progress == pytest.approx(0.0)

    def test_refresh_up_from_below_reaches_the_middle_band(self) -> None:
        """refresh_up is not monotonic: 3 is arrival, 5 is not."""

        arrived = evaluate(
            samples([3, 3, 3, 3]),
            now_offset_ms=90_000,
            target_effect="refresh_up",
            baseline_distance=1.5,
            params=params(),
        )
        overshot = evaluate(
            samples([5, 5, 5, 5]),
            now_offset_ms=90_000,
            target_effect="refresh_up",
            baseline_distance=1.5,
            params=params(),
        )

        assert arrived.result == "achieved"
        assert overshot.result != "achieved"
        assert overshot.current_distance == pytest.approx(1.5)

    def test_improving(self) -> None:
        result = evaluate(
            samples([3, 3, 3, 3]),
            now_offset_ms=90_000,
            target_effect="calm_down",
            baseline_distance=3.0,
            previous_distance=3.0,
            params=params(),
        )
        assert result.result == "improving"
        assert result.recent_progress == pytest.approx(2.0)

    def test_plateau(self) -> None:
        result = evaluate(
            samples([4, 4, 4, 4]),
            now_offset_ms=90_000,
            target_effect="calm_down",
            baseline_distance=2.0,
            previous_distance=2.0,
            params=params(),
        )
        assert result.result == "plateau"
        assert result.recent_progress == pytest.approx(0.0)

    def test_worsening(self) -> None:
        result = evaluate(
            samples([5, 5, 5, 5]),
            now_offset_ms=90_000,
            target_effect="calm_down",
            baseline_distance=2.0,
            previous_distance=2.0,
            params=params(),
        )
        assert result.result == "worsening"
        assert result.recent_progress == pytest.approx(-1.0)

    @pytest.mark.parametrize(
        ("previous", "expected"),
        [
            (2.5, "improving"),  # progress exactly +0.5
            (2.49, "plateau"),  # just under the threshold
            (1.5, "worsening"),  # progress exactly -0.5
            (1.51, "plateau"),
        ],
    )
    def test_threshold_boundaries(self, previous: float, expected: str) -> None:
        result = evaluate(
            samples([4, 4, 4, 4]),
            now_offset_ms=90_000,
            target_effect="calm_down",
            baseline_distance=3.0,
            previous_distance=previous,
            params=params(),
        )
        assert result.result == expected


class TestProgressReferences:
    def test_first_evaluation_falls_back_to_the_intervention_baseline(self) -> None:
        result = evaluate(
            samples([3, 3, 3, 3]),
            now_offset_ms=90_000,
            target_effect="calm_down",
            baseline_distance=3.0,
            previous_distance=None,
            params=params(),
        )
        assert result.recent_progress == result.overall_progress == pytest.approx(2.0)

    def test_the_two_progresses_diverge_after_the_first_evaluation(self) -> None:
        """The reason they may not be swapped: a session that improved a lot
        early and is now flat has large overall and zero recent progress."""

        result = evaluate(
            samples([3, 3, 3, 3], start_ms=100_000),
            now_offset_ms=120_000,
            target_effect="calm_down",
            baseline_distance=3.0,
            previous_distance=1.0,
            params=params(),
        )
        assert result.overall_progress == pytest.approx(2.0)
        assert result.recent_progress == pytest.approx(0.0)
        assert result.result == "plateau"


class TestEvaluationShape:
    def test_directional_flag(self) -> None:
        directional = evaluate(
            samples([4, 4, 4, 4]),
            now_offset_ms=90_000,
            target_effect="calm_down",
            baseline_distance=2.0,
            previous_distance=2.0,
            params=params(),
        )
        achieved = evaluate(
            samples([2, 2, 2, 2]),
            now_offset_ms=90_000,
            target_effect="calm_down",
            baseline_distance=2.5,
            params=params(),
        )

        assert directional.is_directional is True
        assert achieved.is_directional is False

    def test_window_bounds_are_reported_for_the_audit_trail(self) -> None:
        result = evaluate(
            samples([4, 4, 4, 4]),
            now_offset_ms=90_000,
            target_effect="calm_down",
            baseline_distance=2.0,
            previous_distance=2.0,
            params=params(),
        )
        assert (result.window_start_ms, result.window_end_ms) == (60_000, 90_000)

    def test_rule_version_is_carried(self) -> None:
        result = evaluate(
            samples([4, 4, 4, 4]),
            now_offset_ms=90_000,
            target_effect="calm_down",
            baseline_distance=2.0,
            previous_distance=2.0,
            params=params(rule_version="band-v2"),
        )
        assert result.rule_version == "band-v2"


def test_goal_module_does_not_use_the_scoring_targets() -> None:
    """D1 guard: if someone wires oriented_gain in here, this fails.

    The two live side by side on purpose and answer different questions; the
    design document forbids sharing their distance functions.
    """

    import inspect

    from app.services.intervention import goal

    source = inspect.getsource(goal)
    assert "oriented_gain" not in source.split('"""')[-1]
    assert "target_level" not in source
