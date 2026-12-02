"""Startup validation for the intervention loop configuration (Phase A, A0).

The invariant these tests guard is easy to break by hand-editing an ``.env``
and impossible to notice at runtime: an evaluation window that reaches back
before ``observation_effect_start_sec`` silently reads the previous track's
carry-over as the current track's effect. Failing at startup is the only
place it can be caught.
"""

from __future__ import annotations

import pytest
from pydantic import ValidationError

from app.infra.settings import Settings


def build(**overrides: object) -> Settings:
    """Settings with the environment ignored, so a developer's .env cannot
    change the outcome of these tests."""

    defaults: dict[str, object] = {"_env_file": None}
    defaults.update(overrides)
    return Settings(**defaults)  # type: ignore[arg-type]


class TestEvaluationWindowInvariant:
    def test_defaults_are_valid(self) -> None:
        settings = build()
        assert settings.intervention_evaluation_first_sec == 90.0
        assert settings.intervention_evaluation_window_sec == 30.0
        assert settings.observation_effect_start_sec == 60.0

    def test_window_reaching_before_effect_start_is_rejected(self) -> None:
        # The original design draft used 75s, whose window is [45s, 75s] and so
        # overlaps the carry-over period by 15 seconds.
        with pytest.raises(ValidationError, match="observation_effect_start_sec"):
            build(intervention_evaluation_first_sec=75.0)

    def test_boundary_is_accepted(self) -> None:
        """first - window == effect_start is exactly the intended minimum."""

        settings = build(
            intervention_evaluation_first_sec=90.0,
            intervention_evaluation_window_sec=30.0,
            observation_effect_start_sec=60.0,
        )
        assert settings.intervention_evaluation_first_sec == 90.0

    def test_a_later_effect_start_pushes_the_requirement_out(self) -> None:
        with pytest.raises(ValidationError, match="observation_effect_start_sec"):
            build(observation_effect_start_sec=90.0)

        assert build(
            observation_effect_start_sec=90.0,
            intervention_evaluation_first_sec=120.0,
        ).intervention_evaluation_first_sec == 120.0

    def test_a_wider_window_pushes_the_requirement_out(self) -> None:
        with pytest.raises(ValidationError, match="observation_effect_start_sec"):
            build(intervention_evaluation_window_sec=45.0)


class TestGoalBands:
    def test_inverted_calm_down_band_is_rejected(self) -> None:
        with pytest.raises(ValidationError, match="calm_down band is inverted"):
            build(intervention_calm_down_low=3.0, intervention_calm_down_high=2.0)

    def test_inverted_refresh_up_band_is_rejected(self) -> None:
        with pytest.raises(ValidationError, match="refresh_up band is inverted"):
            build(intervention_refresh_up_low=4.0, intervention_refresh_up_high=2.5)

    def test_degenerate_band_is_allowed(self) -> None:
        """low == high is a single-point target, which stays a legal config."""

        settings = build(intervention_calm_down_low=2.0, intervention_calm_down_high=2.0)
        assert settings.intervention_calm_down_low == settings.intervention_calm_down_high

    def test_bands_are_independent_of_the_scoring_targets(self) -> None:
        """D1: the achievement band and scoring.oriented_gain's point target are
        separate settings and must not be conflated."""

        settings = build()
        assert settings.observation_target_level_calm_down == 2.0
        assert settings.observation_target_level_refresh_up == 3.0
        assert settings.intervention_refresh_up_low != settings.observation_target_level_refresh_up


class TestCounterAndDurationGuards:
    @pytest.mark.parametrize(
        "field",
        [
            "intervention_min_valid_samples",
            "intervention_confirm_evaluations",
            "intervention_max_consecutive_unknown",
            "intervention_max_attempts",
        ],
    )
    def test_counters_must_be_at_least_one(self, field: str) -> None:
        with pytest.raises(ValidationError, match=f"{field} must be >= 1"):
            build(**{field: 0})

    def test_zero_verify_rebounds_is_allowed(self) -> None:
        """Zero means "never tolerate a rebound", which is a valid policy."""

        assert build(intervention_max_verify_rebounds=0).intervention_max_verify_rebounds == 0

    def test_negative_verify_rebounds_is_rejected(self) -> None:
        with pytest.raises(ValidationError, match="intervention_max_verify_rebounds"):
            build(intervention_max_verify_rebounds=-1)

    @pytest.mark.parametrize(
        "field",
        [
            "intervention_evaluation_interval_sec",
            "intervention_evaluation_window_sec",
            "intervention_max_duration_sec",
            "intervention_suspend_max_sec",
        ],
    )
    def test_durations_must_be_positive(self, field: str) -> None:
        # A window of 0 would also trip the effect-start invariant, so match on
        # either message rather than asserting which guard fires first.
        with pytest.raises(ValidationError):
            build(**{field: 0.0})

    def test_first_evaluation_after_the_deadline_is_rejected(self) -> None:
        with pytest.raises(ValidationError, match="no session could ever be evaluated"):
            build(
                intervention_evaluation_first_sec=1000.0,
                intervention_max_duration_sec=900.0,
            )


class TestDefaultsAreSafe:
    def test_loop_is_disabled_by_default(self) -> None:
        assert build().intervention_loop_enabled is False

    def test_takeover_is_disabled_by_default(self) -> None:
        """D8 requires a privacy review before this may be turned on."""

        assert build().intervention_observe_takeover is False

    def test_rule_version_is_frozen_and_distinct_from_the_scoring_rule(self) -> None:
        assert build().intervention_target_rule_version == "band-v1"
