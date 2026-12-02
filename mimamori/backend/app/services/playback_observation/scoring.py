"""Scoring rules for a finished playback. Pure functions, no IO.

Implements section 7 of the design document. Two things about this module are
deliberate and easy to get wrong if changed casually:

* The grade produced here is **provisional**. Final grading uses residualised
  gain, which requires baseline statistics across all drivers and therefore
  lives in TAN_recommender. What this module emits is the raw measurement plus
  a locally-derived grade for the operations dashboard.
* "Improvement" is distance to a target Fusion band, not a plain difference,
  because ``refresh_up`` is not a monotonic direction: when a driver is drowsy
  Fusion sits low, and the goal is the middle of the range, not the top of it.
"""

from __future__ import annotations

import statistics
from dataclasses import dataclass
from typing import Literal


RULE_VERSION = "v1"

Grade = Literal[
    "good",
    "neutral",
    "bad",
    "early_skip",
    "late_skip",
    "unknown",
    "discarded",
]

TargetEffect = Literal["calm_down", "refresh_up"]

# Interruptions the user did not drive. Pausing, leaving the car, a Bluetooth
# drop and a closed browser all look like a skip in the data, so they must never
# earn the -2 that a real early skip does.
NON_USER_END_REASONS = frozenset(
    {"pause_timeout", "replaced", "session_lost", "error"}
)

# A driver id the feedback path could not resolve. Accumulating scores in this
# bucket would be meaningless.
INVALID_DRIVER_IDS = frozenset({"", "unknown"})


@dataclass(frozen=True, slots=True)
class TensionSample:
    """One Fusion observation, positioned relative to playback start."""

    offset_ms: int
    fusion_level: int | None
    usable: bool


@dataclass(frozen=True, slots=True)
class ScoringParams:
    baseline_window_sec: float = 30.0
    effect_start_sec: float = 60.0
    min_baseline_samples: int = 3
    min_effect_samples: int = 3
    min_coverage_ratio: float = 0.6
    grade_threshold: float = 0.5
    early_skip_sec: float = 30.0
    late_skip_completion: float = 0.5
    target_level_calm_down: float = 2.0
    target_level_refresh_up: float = 3.0


@dataclass(frozen=True, slots=True)
class PlaybackFacts:
    """Everything about the playback that is not a Fusion sample."""

    driver_id: str
    track_id: str
    is_recommended: bool
    target_effect: str | None
    end_reason: str
    skip_at_ms: int | None = None
    completion_ratio: float | None = None


@dataclass(frozen=True, slots=True)
class WindowStats:
    baseline_mean: float | None
    baseline_n: int
    effect_mean: float | None
    effect_n: int
    coverage_ratio: float | None


@dataclass(frozen=True, slots=True)
class OutcomeMeasurement:
    baseline_mean: float | None
    baseline_n: int
    effect_mean: float | None
    effect_n: int
    coverage_ratio: float | None
    oriented_gain: float | None
    provisional_grade: Grade
    unknown_reason: str | None
    rule_version: str = RULE_VERSION


def target_level(target_effect: str | None, params: ScoringParams) -> float | None:
    if target_effect == "calm_down":
        return params.target_level_calm_down
    if target_effect == "refresh_up":
        return params.target_level_refresh_up
    return None


def oriented_gain(
    *,
    baseline_mean: float,
    effect_mean: float,
    target: float,
) -> float:
    """Positive means the driver moved closer to the target band.

    For ``calm_down`` with a raised baseline this reduces to
    ``baseline - effect``, matching intuition. When the baseline already sits at
    the target there is no room to improve and the result is near zero, which
    correctly grades as neutral rather than crediting the track.
    """

    return abs(baseline_mean - target) - abs(effect_mean - target)


def compute_window_stats(
    samples: list[TensionSample],
    params: ScoringParams,
) -> WindowStats:
    baseline_start_ms = -int(params.baseline_window_sec * 1000)
    effect_start_ms = int(params.effect_start_sec * 1000)

    baseline_levels: list[float] = []
    effect_levels: list[float] = []
    span_total = 0
    span_usable = 0

    for sample in samples:
        if sample.offset_ms < baseline_start_ms:
            continue

        span_total += 1
        if sample.usable and sample.fusion_level is not None:
            span_usable += 1
            if sample.offset_ms < 0:
                baseline_levels.append(float(sample.fusion_level))
            elif sample.offset_ms >= effect_start_ms:
                effect_levels.append(float(sample.fusion_level))

    return WindowStats(
        baseline_mean=statistics.fmean(baseline_levels) if baseline_levels else None,
        baseline_n=len(baseline_levels),
        effect_mean=statistics.fmean(effect_levels) if effect_levels else None,
        effect_n=len(effect_levels),
        coverage_ratio=(span_usable / span_total) if span_total else None,
    )


def _discard_reason(facts: PlaybackFacts) -> str | None:
    if not facts.is_recommended:
        return "not_recommended"
    if facts.driver_id.strip().lower() in INVALID_DRIVER_IDS:
        return "invalid_driver"
    if not facts.track_id.strip():
        return "invalid_track"
    return None


def _skip_grade(
    facts: PlaybackFacts,
    params: ScoringParams,
) -> tuple[Grade, str | None] | None:
    """Skip classification, or None when this was not a user-driven skip."""

    if facts.end_reason != "user_skip":
        return None
    if facts.skip_at_ms is None:
        return ("unknown", "missing_skip_position")

    if facts.skip_at_ms < int(params.early_skip_sec * 1000):
        return ("early_skip", None)

    completion = facts.completion_ratio
    if completion is not None and completion < params.late_skip_completion:
        return ("late_skip", None)

    # Skipped after listening to at least half the track. That is a normal
    # end of listening, so fall through to the physiological judgement.
    return None


def _unknown_reason(
    stats: WindowStats,
    facts: PlaybackFacts,
    params: ScoringParams,
) -> str | None:
    if facts.end_reason in NON_USER_END_REASONS:
        return "non_user_interruption"
    if target_level(facts.target_effect, params) is None:
        return "target_effect_unknown"
    if stats.baseline_n < params.min_baseline_samples:
        return "insufficient_baseline"
    if stats.effect_n < params.min_effect_samples:
        return "insufficient_effect"
    if stats.coverage_ratio is None or stats.coverage_ratio < params.min_coverage_ratio:
        return "low_coverage"
    return None


def compute_measurement(
    samples: list[TensionSample],
    facts: PlaybackFacts,
    params: ScoringParams | None = None,
) -> OutcomeMeasurement:
    """Grade a finished playback following section 7 of the design document.

    Window statistics are always computed, even for a skip, because they are
    informative for later re-scoring. Only the grade short-circuits.
    """

    params = params or ScoringParams()
    stats = compute_window_stats(samples, params)

    def result(
        grade: Grade,
        unknown_reason: str | None,
        gain: float | None = None,
    ) -> OutcomeMeasurement:
        return OutcomeMeasurement(
            baseline_mean=stats.baseline_mean,
            baseline_n=stats.baseline_n,
            effect_mean=stats.effect_mean,
            effect_n=stats.effect_n,
            coverage_ratio=stats.coverage_ratio,
            oriented_gain=gain,
            provisional_grade=grade,
            unknown_reason=unknown_reason,
        )

    discard = _discard_reason(facts)
    if discard is not None:
        return result("discarded", discard)

    skip = _skip_grade(facts, params)
    if skip is not None:
        return result(*skip)

    unknown = _unknown_reason(stats, facts, params)
    if unknown is not None:
        return result("unknown", unknown)

    target = target_level(facts.target_effect, params)
    assert target is not None  # guarded by _unknown_reason
    assert stats.baseline_mean is not None and stats.effect_mean is not None

    gain = oriented_gain(
        baseline_mean=stats.baseline_mean,
        effect_mean=stats.effect_mean,
        target=target,
    )

    if gain >= params.grade_threshold:
        return result("good", None, gain)
    if gain <= -params.grade_threshold:
        return result("bad", None, gain)
    return result("neutral", None, gain)
