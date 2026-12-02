"""Real-time goal evaluation for the intervention loop. Pure functions, no IO.

Phase A of the continuous intervention loop
(design sections 6.1-6.6).

Three things about this module are deliberate and easy to get wrong if changed
casually:

* **This is not ``scoring.py``, and must never become it.** ``scoring.py``
  answers "how far did this track move the driver" with a single-point
  ``oriented_gain`` that TAN_recommender residualises and learns from. This
  module answers "is the driver in the goal range right now", which is a band
  predicate driving a control loop. A session can legitimately be ``achieved``
  while its outcome grades ``neutral``: the driver arrived, but the track did
  not move them far. Neither number validates the other. ``TensionSample`` is
  imported from ``scoring`` because it is a plain data carrier; the target and
  gain functions there are not, and must not be, used here.

* **The window never reaches back before the effect start.** The whole design
  assumes music takes about a minute to act, so a window overlapping the first
  60 seconds reads the previous track's carry-over as this track's effect.
  ``window_bounds`` clamps for this, and ``Settings`` refuses to start with a
  configuration that would rely on the clamp.

* **``recent_progress`` and ``overall_progress`` have different baselines.**
  Recent is against the previous evaluation and decides what to do with the
  current track. Overall is against the intervention baseline, which is fixed
  for the whole session, and describes the intervention. Swapping them makes a
  session that has been slowly improving for ten minutes look like it is
  standing still.
"""

from __future__ import annotations

import statistics
from dataclasses import dataclass
from typing import Literal

from app.services.playback_observation.scoring import TensionSample


RULE_VERSION = "band-v1"

EvaluationResult = Literal[
    "achieved",
    "improving",
    "plateau",
    "worsening",
    "unknown",
]

TargetEffect = Literal["calm_down", "refresh_up"]

# Directions that a switch decision may be built on. `achieved` is handled by
# the hold/verify path instead, and `unknown` may never drive an action.
DIRECTIONAL_RESULTS = frozenset({"improving", "plateau", "worsening"})


@dataclass(frozen=True, slots=True)
class TargetBand:
    """The Fusion range that counts as "arrived".

    ``low == high`` degenerates to a single-point target, which stays a legal
    configuration.
    """

    low: float
    high: float

    def contains(self, value: float) -> bool:
        return self.low <= value <= self.high


@dataclass(frozen=True, slots=True)
class GoalParams:
    evaluation_window_sec: float = 30.0
    # Must match observation_effect_start_sec. Windows are clamped to it.
    effect_start_sec: float = 60.0
    min_valid_samples: int = 3
    min_coverage_ratio: float = 0.6
    progress_threshold: float = 0.5
    calm_down: TargetBand = TargetBand(1.0, 2.0)
    refresh_up: TargetBand = TargetBand(2.5, 3.5)
    rule_version: str = RULE_VERSION


@dataclass(frozen=True, slots=True)
class Evaluation:
    """One real-time judgement, plus everything it was derived from.

    The inputs are carried alongside the verdict because the audit trail is
    Phase A's only product: a bare ``plateau`` cannot be re-examined later,
    ``plateau`` with its window and counts can.
    """

    result: EvaluationResult
    window_mean: float | None
    window_n: int
    window_total: int
    coverage_ratio: float | None
    current_distance: float | None
    recent_progress: float | None
    overall_progress: float | None
    in_target_band: bool
    unknown_reason: str | None
    window_start_ms: int
    window_end_ms: int
    rule_version: str = RULE_VERSION

    @property
    def is_directional(self) -> bool:
        return self.result in DIRECTIONAL_RESULTS


def band_for(target_effect: str | None, params: GoalParams) -> TargetBand | None:
    if target_effect == "calm_down":
        return params.calm_down
    if target_effect == "refresh_up":
        return params.refresh_up
    return None


def distance_to_target(value: float, band: TargetBand) -> float:
    """Distance to the goal band. Zero inside it, never negative.

    Unlike ``scoring.oriented_gain`` this is not oriented by a single point, so
    overshooting a ``calm_down`` target into the band's interior is not
    penalised -- being at Fusion 1.2 with a band of [1.0, 2.0] is arriving, not
    overshooting.
    """

    if value < band.low:
        return band.low - value
    if value > band.high:
        return value - band.high
    return 0.0


def window_bounds(now_offset_ms: int, params: GoalParams) -> tuple[int, int]:
    """The sample offset range one evaluation may look at.

    The start is clamped to the effect start, so a window can be shorter than
    ``evaluation_window_sec`` but can never include carry-over from the
    previous track. Returns a start greater than the end when the effect window
    has not begun yet, which callers read as "too early to judge".
    """

    effect_start_ms = int(params.effect_start_sec * 1000)
    start_ms = max(effect_start_ms, now_offset_ms - int(params.evaluation_window_sec * 1000))
    return start_ms, now_offset_ms


def evaluate(
    samples: list[TensionSample],
    *,
    now_offset_ms: int,
    target_effect: str | None,
    baseline_distance: float | None,
    previous_distance: float | None = None,
    params: GoalParams | None = None,
) -> Evaluation:
    """Judge the current window.

    ``previous_distance`` is the distance recorded at the previous evaluation.
    On the first evaluation of a session there is none, and the intervention
    baseline is used instead -- so the first ``recent_progress`` reads "since
    the intervention started", which is the only meaningful reference available
    at that point.
    """

    params = params or GoalParams()
    start_ms, end_ms = window_bounds(now_offset_ms, params)

    def result(
        verdict: EvaluationResult,
        *,
        unknown_reason: str | None = None,
        window_mean: float | None = None,
        window_n: int = 0,
        window_total: int = 0,
        coverage_ratio: float | None = None,
        current_distance: float | None = None,
        recent_progress: float | None = None,
        overall_progress: float | None = None,
        in_target_band: bool = False,
    ) -> Evaluation:
        return Evaluation(
            result=verdict,
            window_mean=window_mean,
            window_n=window_n,
            window_total=window_total,
            coverage_ratio=coverage_ratio,
            current_distance=current_distance,
            recent_progress=recent_progress,
            overall_progress=overall_progress,
            in_target_band=in_target_band,
            unknown_reason=unknown_reason,
            window_start_ms=start_ms,
            window_end_ms=end_ms,
            rule_version=params.rule_version,
        )

    band = band_for(target_effect, params)
    if band is None:
        return result("unknown", unknown_reason="target_effect_unknown")

    if start_ms > end_ms:
        return result("unknown", unknown_reason="before_effect_window")

    in_window = [s for s in samples if start_ms <= s.offset_ms <= end_ms]
    usable = [s for s in in_window if s.usable and s.fusion_level is not None]
    window_total = len(in_window)
    window_n = len(usable)
    coverage = (window_n / window_total) if window_total else None

    if window_n < params.min_valid_samples:
        return result(
            "unknown",
            unknown_reason="insufficient_samples",
            window_n=window_n,
            window_total=window_total,
            coverage_ratio=coverage,
        )

    if coverage is None or coverage < params.min_coverage_ratio:
        return result(
            "unknown",
            unknown_reason="low_coverage",
            window_n=window_n,
            window_total=window_total,
            coverage_ratio=coverage,
        )

    window_mean = statistics.fmean(float(s.fusion_level) for s in usable)  # type: ignore[arg-type]
    current_distance = distance_to_target(window_mean, band)
    in_band = band.contains(window_mean)

    reference = previous_distance if previous_distance is not None else baseline_distance
    recent_progress = (
        reference - current_distance if reference is not None else None
    )
    overall_progress = (
        baseline_distance - current_distance if baseline_distance is not None else None
    )

    common = {
        "window_mean": window_mean,
        "window_n": window_n,
        "window_total": window_total,
        "coverage_ratio": coverage,
        "current_distance": current_distance,
        "recent_progress": recent_progress,
        "overall_progress": overall_progress,
        "in_target_band": in_band,
    }

    if in_band:
        # Arriving is judged on absolute position, never on progress. A driver
        # who was already inside the band has no progress to show and is still
        # where the intervention wants them.
        return result("achieved", **common)

    if recent_progress is None:
        # No reference at all: the session has neither a baseline nor a prior
        # evaluation. Reporting `plateau` here would let a missing baseline
        # look like a track that did nothing.
        return result("unknown", unknown_reason="no_progress_reference", **common)

    if recent_progress >= params.progress_threshold:
        return result("improving", **common)
    if recent_progress <= -params.progress_threshold:
        return result("worsening", **common)
    return result("plateau", **common)
