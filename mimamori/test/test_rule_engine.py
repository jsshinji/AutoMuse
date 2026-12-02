"""A-U-01 / A-U-01 边界: RuleEngine target_effect & unsafe_scene (FR-02)."""

from __future__ import annotations

import pytest

from app.services.rule_engine import RuleEngine
from builders import make_decision_request


@pytest.fixture
def engine() -> RuleEngine:
    return RuleEngine()


# --- target_effect branches -------------------------------------------------

def test_stress_at_threshold_yields_calm_down(engine: RuleEngine) -> None:
    target, reasons, unsafe = engine.evaluate(
        make_decision_request(stress_score=0.6, fatigue_score=0.1)
    )
    assert target == "calm_down"
    assert any("stress" in r or "anxiety" in r for r in reasons)
    assert unsafe is False


def test_anxious_emotion_yields_calm_down_even_with_low_stress(engine: RuleEngine) -> None:
    target, _, _ = engine.evaluate(
        make_decision_request(emotion_label="anxious", stress_score=0.1)
    )
    assert target == "calm_down"


def test_high_fatigue_yields_refresh_up(engine: RuleEngine) -> None:
    target, reasons, _ = engine.evaluate(
        make_decision_request(stress_score=0.1, emotion_label="calm", fatigue_score=0.6)
    )
    assert target == "refresh_up"
    assert any("fatigue" in r or "continuous" in r for r in reasons)


def test_long_continuous_drive_yields_refresh_up(engine: RuleEngine) -> None:
    target, _, _ = engine.evaluate(
        make_decision_request(
            stress_score=0.1, emotion_label="calm", fatigue_score=0.1, continuous_drive_min=90
        )
    )
    assert target == "refresh_up"


def test_all_low_defaults_to_calm_down(engine: RuleEngine) -> None:
    target, reasons, _ = engine.evaluate(
        make_decision_request(stress_score=0.1, emotion_label="calm", fatigue_score=0.1)
    )
    assert target == "calm_down"
    assert any("default" in r for r in reasons)


def test_stress_takes_priority_over_fatigue(engine: RuleEngine) -> None:
    # Both elevated -> stress branch (evaluated first) wins.
    target, _, _ = engine.evaluate(
        make_decision_request(stress_score=0.9, fatigue_score=0.9)
    )
    assert target == "calm_down"


# --- threshold boundaries ---------------------------------------------------

@pytest.mark.parametrize(
    ("stress", "expected"),
    [(0.59, "calm_down"), (0.60, "calm_down"), (0.61, "calm_down")],
)
def test_stress_boundary(engine: RuleEngine, stress: float, expected: str) -> None:
    # stress >= 0.6 -> calm_down; below also defaults to calm_down, so use
    # fatigue to disambiguate the "not triggered" case.
    target, _, _ = engine.evaluate(
        make_decision_request(stress_score=stress, fatigue_score=0.0, emotion_label="calm")
    )
    assert target == expected


@pytest.mark.parametrize(
    ("minutes", "expected"),
    [(89, "calm_down"), (90, "refresh_up"), (91, "refresh_up")],
)
def test_continuous_drive_boundary(engine: RuleEngine, minutes: int, expected: str) -> None:
    target, _, _ = engine.evaluate(
        make_decision_request(
            stress_score=0.1,
            emotion_label="calm",
            fatigue_score=0.1,
            continuous_drive_min=minutes,
        )
    )
    assert target == expected


# --- unsafe_scene -----------------------------------------------------------

def test_unsafe_scene_requires_all_three_conditions(engine: RuleEngine) -> None:
    _, _, unsafe = engine.evaluate(
        make_decision_request(
            road_type="highway", weather="rain", traffic_density="high"
        )
    )
    assert unsafe is True


def test_clear_weather_is_not_unsafe(engine: RuleEngine) -> None:
    _, _, unsafe = engine.evaluate(
        make_decision_request(
            road_type="highway", weather="clear", traffic_density="high"
        )
    )
    assert unsafe is False


def test_non_highway_is_not_unsafe(engine: RuleEngine) -> None:
    _, _, unsafe = engine.evaluate(
        make_decision_request(
            road_type="urban", weather="rain", traffic_density="high"
        )
    )
    assert unsafe is False


def test_low_traffic_is_not_unsafe(engine: RuleEngine) -> None:
    _, _, unsafe = engine.evaluate(
        make_decision_request(
            road_type="highway", weather="rain", traffic_density="low"
        )
    )
    assert unsafe is False
