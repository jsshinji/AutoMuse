"""Phase 0 probe: measure how usable TAN_tension Fusion really is.

The self-improving reranker design (``docs/design/self-improving-reranker/``)
has one blocking pre-condition: under a real driving posture, is
``quality.fusion.valid`` true often enough that a playback can actually be
scored?

This tool answers that question. It is strictly read-only: it polls
``GET /api/v1/driver-state/latest``, records every snapshot, and produces a
report. It never sends a Decision and never depends on
``TENSION_BRIDGE_ENABLED``.

Two modes:

* live recording -- ``uv run python tools/fusion_coverage_probe.py``
* offline re-analysis -- ``... --analyze <recording.jsonl>``

Re-analysis matters: thresholds can be re-explored against an existing
recording without asking anyone to drive again.
"""

from __future__ import annotations

import argparse
import asyncio
import json
import logging
import math
import statistics
import sys
from collections import Counter
from collections.abc import Awaitable, Callable, Sequence
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path
from typing import Any, Protocol


_BACKEND_ROOT = Path(__file__).resolve().parents[1]
if str(_BACKEND_ROOT) not in sys.path:
    sys.path.insert(0, str(_BACKEND_ROOT))


from app.integrations.tension_client import (  # noqa: E402
    TensionClient,
    TensionClientError,
)
from app.integrations.tension_config import TensionBridgeSettings  # noqa: E402
from app.schemas.tension_models import TensionDriverState  # noqa: E402
from app.services.tension_bridge_policy import is_actionable  # noqa: E402


logger = logging.getLogger("fusion_coverage_probe")

SleepCallable = Callable[[float], Awaitable[None]]
ClockCallable = Callable[[], datetime]

SCHEMA_VERSION = "phase0-fusion-coverage-1"

# Defaults mirror the design document. Anything tunable here is also tunable
# from the CLI so a single recording can be re-scored under other assumptions.
DEFAULT_DURATION_MIN = 30.0
DEFAULT_INTERVAL_SEC = 5.0
DEFAULT_MAX_AGE_SEC = 15.0
DEFAULT_BASELINE_WINDOW_SEC = 30.0
DEFAULT_EFFECT_START_SEC = 60.0
DEFAULT_TRACK_LENGTH_SEC = 180.0
DEFAULT_MIN_BASELINE_SAMPLES = 3
DEFAULT_MIN_EFFECT_SAMPLES = 3
DEFAULT_MIN_COVERAGE_RATIO = 0.6
DEFAULT_GRADE_THRESHOLD = 0.5

# Primary gate from the design document: below this the whole approach has no
# signal-to-noise ratio and must be reconsidered. It is applied to the *usable*
# rate rather than the raw one -- see ``is_usable``.
USABLE_GATE = 0.5
# Secondary gate: a usable sample is not the same as "a playback can be scored".
SCORABLE_GATE = 0.5


class TensionStateProvider(Protocol):
    async def get_latest_state(self) -> TensionDriverState: ...


# --------------------------------------------------------------------------
# Sample model
# --------------------------------------------------------------------------


@dataclass(frozen=True, slots=True)
class CoverageSample:
    """One poll reduced to the fields Phase 0 cares about."""

    index: int
    sampled_at_utc: str
    poll_error: str | None = None
    tension_session_id: str | None = None
    sequence: int | None = None
    mode: str | None = None
    measurement_status: str | None = None
    is_live: bool | None = None
    running: bool | None = None
    au_valid: bool = False
    au_success: int | None = None
    au_confidence: float | None = None
    au_age_sec: float | None = None
    rri_valid: bool = False
    rri_source_status: str | None = None
    fusion_valid: bool = False
    fusion_level: int | None = None
    age_sec: float | None = None
    reasons: tuple[str, ...] = ()
    actionable: bool = False
    actionable_reason: str = "poll_error"

    def to_json(self) -> dict[str, Any]:
        payload = {
            "index": self.index,
            "sampled_at_utc": self.sampled_at_utc,
            "poll_error": self.poll_error,
            "tension_session_id": self.tension_session_id,
            "sequence": self.sequence,
            "mode": self.mode,
            "measurement_status": self.measurement_status,
            "is_live": self.is_live,
            "running": self.running,
            "au_valid": self.au_valid,
            "au_success": self.au_success,
            "au_confidence": self.au_confidence,
            "au_age_sec": self.au_age_sec,
            "rri_valid": self.rri_valid,
            "rri_source_status": self.rri_source_status,
            "fusion_valid": self.fusion_valid,
            "fusion_level": self.fusion_level,
            "age_sec": self.age_sec,
            "reasons": list(self.reasons),
            "actionable": self.actionable,
            "actionable_reason": self.actionable_reason,
        }
        return payload

    @classmethod
    def from_json(cls, payload: dict[str, Any]) -> CoverageSample:
        return cls(
            index=int(payload["index"]),
            sampled_at_utc=str(payload["sampled_at_utc"]),
            poll_error=payload.get("poll_error"),
            tension_session_id=payload.get("tension_session_id"),
            sequence=payload.get("sequence"),
            mode=payload.get("mode"),
            measurement_status=payload.get("measurement_status"),
            is_live=payload.get("is_live"),
            running=payload.get("running"),
            au_valid=bool(payload.get("au_valid", False)),
            au_success=payload.get("au_success"),
            au_confidence=payload.get("au_confidence"),
            au_age_sec=payload.get("au_age_sec"),
            rri_valid=bool(payload.get("rri_valid", False)),
            rri_source_status=payload.get("rri_source_status"),
            fusion_valid=bool(payload.get("fusion_valid", False)),
            fusion_level=payload.get("fusion_level"),
            age_sec=payload.get("age_sec"),
            reasons=tuple(payload.get("reasons") or ()),
            actionable=bool(payload.get("actionable", False)),
            actionable_reason=str(payload.get("actionable_reason") or "unknown"),
        )


def build_sample(
    *,
    index: int,
    sampled_at_utc: datetime,
    snapshot: TensionDriverState,
    max_acceptable_age_sec: float,
) -> CoverageSample:
    actionable = is_actionable(
        snapshot,
        max_acceptable_age_sec=max_acceptable_age_sec,
    )
    quality = snapshot.quality
    measurement = snapshot.measurement
    return CoverageSample(
        index=index,
        sampled_at_utc=sampled_at_utc.isoformat().replace("+00:00", "Z"),
        tension_session_id=str(snapshot.session_id) if snapshot.session_id else None,
        sequence=snapshot.sequence,
        mode=snapshot.mode,
        measurement_status=snapshot.measurement_status,
        is_live=snapshot.is_live,
        running=snapshot.running,
        au_valid=quality.au.valid,
        au_success=quality.au.success,
        au_confidence=(
            float(quality.au.confidence) if quality.au.confidence is not None else None
        ),
        au_age_sec=(
            float(quality.au.age_sec) if quality.au.age_sec is not None else None
        ),
        rri_valid=quality.rri.valid,
        rri_source_status=quality.rri.source_status,
        fusion_valid=quality.fusion.valid,
        fusion_level=measurement.fusion.level,
        age_sec=(
            float(snapshot.freshness.age_sec)
            if snapshot.freshness.age_sec is not None
            else None
        ),
        reasons=tuple(quality.reasons),
        actionable=actionable.actionable,
        actionable_reason=actionable.reason,
    )


def is_usable(sample: CoverageSample) -> bool:
    """Whether this sample could actually feed a playback score.

    ``quality.fusion.valid`` alone is not enough. The frozen contract also
    returns a valid Fusion in ``analysis`` mode and in ``stopped`` state, and
    both must never drive business logic. A recording taken before anyone
    pressed Start would otherwise look like perfect coverage.
    """

    return (
        sample.fusion_valid
        and sample.actionable
        and sample.fusion_level is not None
    )


def build_error_sample(
    *,
    index: int,
    sampled_at_utc: datetime,
    error: str,
) -> CoverageSample:
    return CoverageSample(
        index=index,
        sampled_at_utc=sampled_at_utc.isoformat().replace("+00:00", "Z"),
        poll_error=error,
    )


# --------------------------------------------------------------------------
# Analysis -- pure functions over a recorded sample list
# --------------------------------------------------------------------------


@dataclass(frozen=True, slots=True)
class WindowParams:
    interval_sec: float = DEFAULT_INTERVAL_SEC
    baseline_window_sec: float = DEFAULT_BASELINE_WINDOW_SEC
    effect_start_sec: float = DEFAULT_EFFECT_START_SEC
    track_length_sec: float = DEFAULT_TRACK_LENGTH_SEC
    min_baseline_samples: int = DEFAULT_MIN_BASELINE_SAMPLES
    min_effect_samples: int = DEFAULT_MIN_EFFECT_SAMPLES
    min_coverage_ratio: float = DEFAULT_MIN_COVERAGE_RATIO
    grade_threshold: float = DEFAULT_GRADE_THRESHOLD


@dataclass(frozen=True, slots=True)
class WindowFeasibility:
    """How many hypothetical playbacks placed on this trace could be scored."""

    evaluated_windows: int
    scorable_windows: int
    scorable_rate: float
    fail_baseline_samples: int
    fail_effect_samples: int
    fail_coverage_ratio: int
    delta_values: tuple[float, ...] = ()
    delta_mean: float | None = None
    delta_abs_mean: float | None = None
    delta_stdev: float | None = None
    above_threshold_rate: float | None = None
    note: str = ""


@dataclass(frozen=True, slots=True)
class CoverageReport:
    schema_version: str
    generated_at_utc: str
    interval_sec: float
    max_acceptable_age_sec: float
    total_samples: int
    poll_errors: int
    polled_samples: int
    observed_duration_sec: float
    usable_samples: int
    usable_rate: float
    fusion_valid_samples: int
    fusion_valid_rate: float
    au_valid_rate: float
    rri_valid_rate: float
    actionable_rate: float
    duplicate_sequence_rate: float
    effective_update_interval_sec: float | None
    session_changes: int
    status_distribution: dict[str, int]
    reason_distribution: dict[str, int]
    actionable_reason_distribution: dict[str, int]
    fusion_level_distribution: dict[str, int]
    fusion_level_distinct: int
    fusion_level_stdev: float | None
    invalid_run_count: int
    invalid_run_longest_sec: float
    invalid_run_p50_sec: float | None
    invalid_run_p95_sec: float | None
    au_confidence_p05: float | None
    au_confidence_p50: float | None
    au_confidence_near_miss_rate: float | None
    age_sec_p50: float | None
    age_sec_p95: float | None
    age_sec_max: float | None
    window_params: WindowParams
    feasibility: WindowFeasibility
    verdict: str
    verdict_reason: str

    def to_json(self) -> dict[str, Any]:
        payload: dict[str, Any] = {
            key: getattr(self, key)
            for key in self.__slots__  # type: ignore[attr-defined]
            if key not in {"window_params", "feasibility"}
        }
        payload["window_params"] = {
            "interval_sec": self.window_params.interval_sec,
            "baseline_window_sec": self.window_params.baseline_window_sec,
            "effect_start_sec": self.window_params.effect_start_sec,
            "track_length_sec": self.window_params.track_length_sec,
            "min_baseline_samples": self.window_params.min_baseline_samples,
            "min_effect_samples": self.window_params.min_effect_samples,
            "min_coverage_ratio": self.window_params.min_coverage_ratio,
            "grade_threshold": self.window_params.grade_threshold,
        }
        payload["feasibility"] = {
            "evaluated_windows": self.feasibility.evaluated_windows,
            "scorable_windows": self.feasibility.scorable_windows,
            "scorable_rate": self.feasibility.scorable_rate,
            "fail_baseline_samples": self.feasibility.fail_baseline_samples,
            "fail_effect_samples": self.feasibility.fail_effect_samples,
            "fail_coverage_ratio": self.feasibility.fail_coverage_ratio,
            "delta_mean": self.feasibility.delta_mean,
            "delta_abs_mean": self.feasibility.delta_abs_mean,
            "delta_stdev": self.feasibility.delta_stdev,
            "above_threshold_rate": self.feasibility.above_threshold_rate,
            "note": self.feasibility.note,
        }
        return payload


def _percentile(values: Sequence[float], q: float) -> float | None:
    if not values:
        return None
    ordered = sorted(values)
    if len(ordered) == 1:
        return float(ordered[0])
    position = q * (len(ordered) - 1)
    low = math.floor(position)
    high = math.ceil(position)
    if low == high:
        return float(ordered[low])
    weight = position - low
    return float(ordered[low] * (1 - weight) + ordered[high] * weight)


def _rate(numerator: int, denominator: int) -> float:
    if denominator <= 0:
        return 0.0
    return numerator / denominator


def _invalid_runs(samples: Sequence[CoverageSample]) -> list[int]:
    """Lengths (in samples) of consecutive stretches without a usable fusion."""

    runs: list[int] = []
    current = 0
    for sample in samples:
        if is_usable(sample):
            if current:
                runs.append(current)
                current = 0
        else:
            current += 1
    if current:
        runs.append(current)
    return runs


def _samples_for(seconds: float, interval_sec: float) -> int:
    if interval_sec <= 0:
        raise ValueError("interval_sec must be greater than zero")
    return max(1, int(math.ceil(seconds / interval_sec)))


def simulate_playback_windows(
    samples: Sequence[CoverageSample],
    params: WindowParams,
) -> WindowFeasibility:
    """Slide a hypothetical playback over the trace and score its usability.

    Raw fusion validity is not the metric that matters -- what matters is
    whether a 3-minute playback landing anywhere on this trace would have
    produced a scorable outcome instead of ``unknown``. Windows overlap, so the
    resulting rate is a descriptive statistic, not a set of independent trials.
    """

    interval = params.interval_sec
    baseline_len = _samples_for(params.baseline_window_sec, interval)
    effect_lag = _samples_for(params.effect_start_sec, interval)
    track_len = _samples_for(params.track_length_sec, interval)

    if effect_lag >= track_len:
        return WindowFeasibility(
            evaluated_windows=0,
            scorable_windows=0,
            scorable_rate=0.0,
            fail_baseline_samples=0,
            fail_effect_samples=0,
            fail_coverage_ratio=0,
            note="effect_start_sec must be smaller than track_length_sec",
        )

    evaluated = 0
    scorable = 0
    fail_baseline = 0
    fail_effect = 0
    fail_coverage = 0
    deltas: list[float] = []

    total = len(samples)
    for start in range(baseline_len, total - track_len + 1):
        baseline_slice = samples[start - baseline_len : start]
        effect_slice = samples[start + effect_lag : start + track_len]
        whole_slice = samples[start - baseline_len : start + track_len]

        baseline_levels = [
            float(s.fusion_level) for s in baseline_slice if is_usable(s)
        ]
        effect_levels = [float(s.fusion_level) for s in effect_slice if is_usable(s)]
        whole_usable = sum(1 for s in whole_slice if is_usable(s))
        coverage = _rate(whole_usable, len(whole_slice))

        evaluated += 1
        ok = True
        if len(baseline_levels) < params.min_baseline_samples:
            fail_baseline += 1
            ok = False
        if len(effect_levels) < params.min_effect_samples:
            fail_effect += 1
            ok = False
        if coverage < params.min_coverage_ratio:
            fail_coverage += 1
            ok = False

        if ok:
            scorable += 1
            deltas.append(
                statistics.fmean(effect_levels) - statistics.fmean(baseline_levels)
            )

    delta_mean = statistics.fmean(deltas) if deltas else None
    delta_abs_mean = statistics.fmean([abs(d) for d in deltas]) if deltas else None
    delta_stdev = statistics.pstdev(deltas) if len(deltas) > 1 else None
    above = (
        _rate(sum(1 for d in deltas if abs(d) >= params.grade_threshold), len(deltas))
        if deltas
        else None
    )

    return WindowFeasibility(
        evaluated_windows=evaluated,
        scorable_windows=scorable,
        scorable_rate=_rate(scorable, evaluated),
        fail_baseline_samples=fail_baseline,
        fail_effect_samples=fail_effect,
        fail_coverage_ratio=fail_coverage,
        delta_values=tuple(deltas),
        delta_mean=delta_mean,
        delta_abs_mean=delta_abs_mean,
        delta_stdev=delta_stdev,
        above_threshold_rate=above,
        note="windows overlap; treat rates as descriptive, not independent trials",
    )


def decide_verdict(
    *,
    usable_rate: float,
    fusion_valid_rate: float,
    feasibility: WindowFeasibility,
) -> tuple[str, str]:
    if feasibility.evaluated_windows == 0:
        return (
            "INCONCLUSIVE",
            "recording is shorter than one simulated playback window; record longer",
        )
    # A wide gap here almost always means an operator error rather than a
    # sensor problem, so say so instead of blaming the hardware.
    if fusion_valid_rate - usable_rate > 0.2:
        return (
            "INVALID_RUN",
            f"fusion is valid {fusion_valid_rate:.1%} of the time but only "
            f"{usable_rate:.1%} is usable; the recording is probably in analysis "
            "mode, was stopped, or is stale. Check section 3 and record again",
        )
    if usable_rate < USABLE_GATE:
        return (
            "NO_GO",
            f"usable fusion rate {usable_rate:.1%} is below the "
            f"{USABLE_GATE:.0%} gate; reconsider the design "
            "(fallback: RRI level only)",
        )
    if feasibility.scorable_rate < SCORABLE_GATE:
        return (
            "MARGINAL",
            f"usable fusion rate {usable_rate:.1%} clears the gate but only "
            f"{feasibility.scorable_rate:.1%} of simulated playbacks would be "
            "scorable; relax the validity thresholds or shorten the effect window "
            "before starting Phase 1",
        )
    return (
        "GO",
        f"usable fusion rate {usable_rate:.1%} and scorable playback rate "
        f"{feasibility.scorable_rate:.1%} both clear their gates",
    )


def summarize(
    samples: Sequence[CoverageSample],
    *,
    params: WindowParams,
    max_acceptable_age_sec: float,
    generated_at: datetime,
) -> CoverageReport:
    total = len(samples)
    errors = sum(1 for s in samples if s.poll_error)
    polled = total - errors

    usable = sum(1 for s in samples if is_usable(s))
    fusion_valid = sum(1 for s in samples if s.fusion_valid)
    au_valid = sum(1 for s in samples if s.au_valid)
    rri_valid = sum(1 for s in samples if s.rri_valid)
    actionable = sum(1 for s in samples if s.actionable)

    status_counter: Counter[str] = Counter(
        s.measurement_status or "poll_error" for s in samples
    )
    reason_counter: Counter[str] = Counter()
    for sample in samples:
        for reason in sample.reasons:
            reason_counter[reason] += 1
    actionable_reason_counter: Counter[str] = Counter(
        s.actionable_reason for s in samples
    )

    levels = [float(s.fusion_level) for s in samples if is_usable(s)]
    level_counter: Counter[str] = Counter(
        str(int(level)) for level in levels
    )

    # A duplicate sequence means we polled faster than TAN_tension updates.
    # Without this number an inflated validity rate is easy to misread.
    sequences = [s.sequence for s in samples if s.sequence is not None]
    duplicates = 0
    session_changes = 0
    previous_sequence: int | None = None
    previous_session: str | None = None
    first_session_seen = False
    for sample in samples:
        if sample.poll_error:
            continue
        if sample.sequence is not None:
            if previous_sequence is not None and sample.sequence == previous_sequence:
                duplicates += 1
            previous_sequence = sample.sequence
        if not first_session_seen:
            previous_session = sample.tension_session_id
            first_session_seen = True
        elif sample.tension_session_id != previous_session:
            session_changes += 1
            previous_session = sample.tension_session_id

    unique_sequences = len(set(sequences))
    effective_interval = (
        (polled * params.interval_sec) / unique_sequences
        if unique_sequences > 0
        else None
    )

    runs = _invalid_runs(samples)
    run_seconds = [run * params.interval_sec for run in runs]

    au_confidences = [
        s.au_confidence for s in samples if s.au_confidence is not None
    ]
    # "Near miss" = AU rejected but confidence was only just under the 0.8 bar.
    # A high near-miss rate means the bar, not the camera, is the bottleneck.
    au_rejected = [
        s.au_confidence
        for s in samples
        if not s.au_valid and s.au_confidence is not None
    ]
    near_miss = (
        _rate(sum(1 for c in au_rejected if 0.6 <= c < 0.8), len(au_rejected))
        if au_rejected
        else None
    )

    ages = [s.age_sec for s in samples if s.age_sec is not None]

    observed_duration = max(0.0, (total - 1) * params.interval_sec) if total else 0.0

    feasibility = simulate_playback_windows(samples, params)
    verdict, verdict_reason = decide_verdict(
        usable_rate=_rate(usable, total),
        fusion_valid_rate=_rate(fusion_valid, total),
        feasibility=feasibility,
    )

    return CoverageReport(
        schema_version=SCHEMA_VERSION,
        generated_at_utc=generated_at.isoformat().replace("+00:00", "Z"),
        interval_sec=params.interval_sec,
        max_acceptable_age_sec=max_acceptable_age_sec,
        total_samples=total,
        poll_errors=errors,
        polled_samples=polled,
        observed_duration_sec=observed_duration,
        usable_samples=usable,
        usable_rate=_rate(usable, total),
        fusion_valid_samples=fusion_valid,
        fusion_valid_rate=_rate(fusion_valid, total),
        au_valid_rate=_rate(au_valid, total),
        rri_valid_rate=_rate(rri_valid, total),
        actionable_rate=_rate(actionable, total),
        duplicate_sequence_rate=_rate(duplicates, polled),
        effective_update_interval_sec=effective_interval,
        session_changes=session_changes,
        status_distribution=dict(status_counter.most_common()),
        reason_distribution=dict(reason_counter.most_common()),
        actionable_reason_distribution=dict(actionable_reason_counter.most_common()),
        fusion_level_distribution=dict(sorted(level_counter.items())),
        fusion_level_distinct=len(level_counter),
        fusion_level_stdev=statistics.pstdev(levels) if len(levels) > 1 else None,
        invalid_run_count=len(runs),
        invalid_run_longest_sec=max(run_seconds) if run_seconds else 0.0,
        invalid_run_p50_sec=_percentile(run_seconds, 0.5),
        invalid_run_p95_sec=_percentile(run_seconds, 0.95),
        au_confidence_p05=_percentile(au_confidences, 0.05),
        au_confidence_p50=_percentile(au_confidences, 0.5),
        au_confidence_near_miss_rate=near_miss,
        age_sec_p50=_percentile(ages, 0.5),
        age_sec_p95=_percentile(ages, 0.95),
        age_sec_max=max(ages) if ages else None,
        window_params=params,
        feasibility=feasibility,
        verdict=verdict,
        verdict_reason=verdict_reason,
    )


# --------------------------------------------------------------------------
# Rendering
# --------------------------------------------------------------------------


def _fmt_rate(value: float | None) -> str:
    return "-" if value is None else f"{value:.1%}"


def _fmt_num(value: float | None, digits: int = 2) -> str:
    return "-" if value is None else f"{value:.{digits}f}"


def _fmt_distribution(distribution: dict[str, int], total: int) -> str:
    if not distribution:
        return "| (none) | - | - |"
    lines = []
    for key, count in distribution.items():
        lines.append(f"| `{key}` | {count} | {_fmt_rate(_rate(count, total))} |")
    return "\n".join(lines)


def render_markdown_report(report: CoverageReport) -> str:
    params = report.window_params
    feasibility = report.feasibility
    total = report.total_samples

    return f"""# Phase 0 report: TAN_tension Fusion coverage

Generated: `{report.generated_at_utc}`
Schema: `{report.schema_version}`

## Verdict: **{report.verdict}**

{report.verdict_reason}

Gates: usable fusion rate >= {USABLE_GATE:.0%} (design document), scorable
playback rate >= {SCORABLE_GATE:.0%} (derived).

## 1. Recording

| Item | Value |
|---|---|
| Poll interval | {report.interval_sec:g} s |
| Observed duration | {report.observed_duration_sec / 60:.1f} min |
| Total samples | {total} |
| Poll errors | {report.poll_errors} |
| Max acceptable age | {report.max_acceptable_age_sec:g} s |
| Session changes | {report.session_changes} |

## 2. Validity

| Signal | Rate |
|---|---|
| **Usable** (fusion valid AND actionable) | **{_fmt_rate(report.usable_rate)}** |
| Fusion valid (contract flag alone) | {_fmt_rate(report.fusion_valid_rate)} |
| AU valid | {_fmt_rate(report.au_valid_rate)} |
| RRI valid | {_fmt_rate(report.rri_valid_rate)} |
| Actionable (realtime + live + running + fresh) | {_fmt_rate(report.actionable_rate)} |

**Usable is the number that matters.** The frozen contract also returns a valid
Fusion in `analysis` mode and in `stopped` state, so the raw flag can read high
while nothing is actually consumable. A gap between the first two rows of more
than 20 points means the recording itself is wrong, not the sensor.

Fusion requires AU **and** RRI to be valid, so the lower of those two rows is
the ceiling. Whichever is lower is the thing to fix.

### Sampling honesty check

| Item | Value |
|---|---|
| Duplicate-sequence rate | {_fmt_rate(report.duplicate_sequence_rate)} |
| Effective update interval | {_fmt_num(report.effective_update_interval_sec, 1)} s |

A high duplicate rate means we polled faster than TAN_tension updates. The
validity rate above is per poll, not per independent measurement.

## 3. Why samples were rejected

`quality.reasons` (a snapshot can carry several):

| Reason | Count | Share of samples |
|---|---|---|
{_fmt_distribution(report.reason_distribution, total)}

`measurement_status`:

| Status | Count | Share |
|---|---|---|
{_fmt_distribution(report.status_distribution, total)}

Actionability gate outcome:

| Reason | Count | Share |
|---|---|---|
{_fmt_distribution(report.actionable_reason_distribution, total)}

### AU confidence

| Item | Value |
|---|---|
| p05 | {_fmt_num(report.au_confidence_p05)} |
| p50 | {_fmt_num(report.au_confidence_p50)} |
| Near-miss rate among rejected AU (0.6 <= conf < 0.8) | {_fmt_rate(report.au_confidence_near_miss_rate)} |

A high near-miss rate means the 0.8 bar, not the camera placement, is the
bottleneck -- that is a contract conversation with the tension team, not a
hardware problem.

## 4. Dropout structure

| Item | Value |
|---|---|
| Unusable stretches | {report.invalid_run_count} |
| Longest stretch | {report.invalid_run_longest_sec:g} s |
| Median stretch | {_fmt_num(report.invalid_run_p50_sec, 1)} s |
| p95 stretch | {_fmt_num(report.invalid_run_p95_sec, 1)} s |

Structure matters more than the raw rate. 40% loss scattered evenly is
workable; 40% loss as one continuous blackout across the effect window is not.

## 5. Dynamic range

| Item | Value |
|---|---|
| Distinct fusion levels observed | {report.fusion_level_distinct} / 5 |
| Level standard deviation | {_fmt_num(report.fusion_level_stdev)} |

| Level | Count | Share of usable samples |
|---|---|---|
{_fmt_distribution(report.fusion_level_distribution, report.usable_samples)}

If fusion never moves, every playback grades as `neutral` and the reranker
learns nothing regardless of how good coverage is.

## 6. Simulated playback feasibility

A hypothetical playback is slid across the trace at every sample position and
scored against the Phase 1 rules.

| Parameter | Value |
|---|---|
| Baseline window | {params.baseline_window_sec:g} s before start |
| Effect window | from {params.effect_start_sec:g} s to {params.track_length_sec:g} s |
| Min baseline samples | {params.min_baseline_samples} |
| Min effect samples | {params.min_effect_samples} |
| Min coverage ratio | {params.min_coverage_ratio:.0%} |

| Result | Value |
|---|---|
| Evaluated windows | {feasibility.evaluated_windows} |
| **Scorable** | **{feasibility.scorable_windows} ({_fmt_rate(feasibility.scorable_rate)})** |
| Failed: too few baseline samples | {feasibility.fail_baseline_samples} |
| Failed: too few effect samples | {feasibility.fail_effect_samples} |
| Failed: coverage below threshold | {feasibility.fail_coverage_ratio} |

Note: {feasibility.note}.

### Threshold calibration

Across scorable windows, `effect_mean - baseline_mean`:

| Item | Value |
|---|---|
| Mean | {_fmt_num(feasibility.delta_mean)} |
| Mean absolute | {_fmt_num(feasibility.delta_abs_mean)} |
| Standard deviation | {_fmt_num(feasibility.delta_stdev)} |
| Share with abs(delta) >= {params.grade_threshold:g} | {_fmt_rate(feasibility.above_threshold_rate)} |

This is direct evidence for open item #2 in the design document. If almost
nothing clears +/-{params.grade_threshold:g}, the threshold is too wide and every
playback would grade as `neutral`. If almost everything clears it, the
threshold is too narrow and the grades are mostly noise. This recording was
taken without music, so any movement here is the natural drift the
residualisation step is meant to subtract.

## 7. Next step

- `GO` -- record the numbers in the design document and start Phase 1.
- `MARGINAL` -- re-run `--analyze` on this same recording with relaxed
  parameters and see which constraint is actually binding.
- `NO_GO` -- do not start Phase 1. Take section 3 to the tension team first.
- `INVALID_RUN` -- the recording is unusable. Confirm TAN_tension is in
  realtime mode and measurement was started, then record again.
- `INCONCLUSIVE` -- record for longer than one playback window.
"""


# --------------------------------------------------------------------------
# Recording IO
# --------------------------------------------------------------------------


def write_recording(path: Path, samples: Sequence[CoverageSample]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8", newline="\n") as handle:
        for sample in samples:
            handle.write(json.dumps(sample.to_json(), ensure_ascii=False) + "\n")


def read_recording(path: Path) -> list[CoverageSample]:
    samples: list[CoverageSample] = []
    with path.open("r", encoding="utf-8") as handle:
        for line_number, line in enumerate(handle, start=1):
            stripped = line.strip()
            if not stripped:
                continue
            try:
                payload = json.loads(stripped)
            except json.JSONDecodeError as exc:
                raise ValueError(f"{path}:{line_number} is not valid JSON") from exc
            try:
                samples.append(CoverageSample.from_json(payload))
            except (KeyError, TypeError, ValueError) as exc:
                # A recording truncated by a crash mid-write should name the
                # bad line rather than surface a raw KeyError.
                raise ValueError(
                    f"{path}:{line_number} is not a valid coverage sample: {exc}"
                ) from exc
    return samples


# --------------------------------------------------------------------------
# Live probe loop
# --------------------------------------------------------------------------


async def run_probe(
    *,
    client: TensionStateProvider,
    duration_sec: float,
    interval_sec: float,
    max_acceptable_age_sec: float,
    sleep: SleepCallable = asyncio.sleep,
    clock: ClockCallable | None = None,
    progress_every: int = 12,
) -> list[CoverageSample]:
    """Poll until the duration elapses, returning every observation.

    A KeyboardInterrupt is not swallowed here; the caller stops early and still
    reports on whatever was collected, because a 20-minute recording is far
    more useful than a lost one.
    """

    if duration_sec <= 0:
        raise ValueError("duration_sec must be greater than zero")
    if interval_sec <= 0:
        raise ValueError("interval_sec must be greater than zero")

    now = clock or (lambda: datetime.now(UTC))
    planned = max(1, int(math.floor(duration_sec / interval_sec)) + 1)
    samples: list[CoverageSample] = []

    for index in range(planned):
        sampled_at = now()
        try:
            snapshot = await client.get_latest_state()
        except TensionClientError as exc:
            sample = build_error_sample(
                index=index,
                sampled_at_utc=sampled_at,
                error=type(exc).__name__,
            )
            logger.warning("poll failed index=%s error_type=%s", index, type(exc).__name__)
        else:
            sample = build_sample(
                index=index,
                sampled_at_utc=sampled_at,
                snapshot=snapshot,
                max_acceptable_age_sec=max_acceptable_age_sec,
            )
        samples.append(sample)

        if progress_every > 0 and (index + 1) % progress_every == 0:
            valid = sum(1 for s in samples if s.fusion_valid)
            logger.info(
                "progress %s/%s samples elapsed=%.1fmin fusion_valid=%.1f%%",
                index + 1,
                planned,
                (index + 1) * interval_sec / 60,
                _rate(valid, len(samples)) * 100,
            )

        if index + 1 < planned:
            await sleep(interval_sec)

    return samples


# --------------------------------------------------------------------------
# CLI
# --------------------------------------------------------------------------


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description=(
            "Phase 0 probe: measure TAN_tension Fusion coverage under real "
            "conditions. Read-only; never sends a Decision."
        ),
    )
    parser.add_argument(
        "--analyze",
        type=Path,
        help="Re-analyze an existing .jsonl recording instead of polling.",
    )
    parser.add_argument(
        "--duration-min",
        type=float,
        default=DEFAULT_DURATION_MIN,
        help=f"Recording length in minutes (default {DEFAULT_DURATION_MIN:g}).",
    )
    parser.add_argument(
        "--interval-sec",
        type=float,
        default=None,
        help="Poll interval; defaults to TENSION_POLL_INTERVAL_SEC.",
    )
    parser.add_argument(
        "--max-age-sec",
        type=float,
        default=None,
        help="Freshness gate; defaults to TENSION_MAX_ACCEPTABLE_AGE_SEC.",
    )
    parser.add_argument(
        "--tension-base-url",
        help="Override TENSION_API_BASE_URL.",
    )
    parser.add_argument(
        "--output-dir",
        type=Path,
        default=Path("phase0_reports"),
        help="Where to write the recording and report (default ./phase0_reports).",
    )
    parser.add_argument("--label", help="Optional label added to output filenames.")
    parser.add_argument(
        "--baseline-window-sec", type=float, default=DEFAULT_BASELINE_WINDOW_SEC
    )
    parser.add_argument(
        "--effect-start-sec", type=float, default=DEFAULT_EFFECT_START_SEC
    )
    parser.add_argument(
        "--track-length-sec", type=float, default=DEFAULT_TRACK_LENGTH_SEC
    )
    parser.add_argument(
        "--min-baseline-samples", type=int, default=DEFAULT_MIN_BASELINE_SAMPLES
    )
    parser.add_argument(
        "--min-effect-samples", type=int, default=DEFAULT_MIN_EFFECT_SAMPLES
    )
    parser.add_argument(
        "--min-coverage-ratio", type=float, default=DEFAULT_MIN_COVERAGE_RATIO
    )
    parser.add_argument(
        "--grade-threshold", type=float, default=DEFAULT_GRADE_THRESHOLD
    )
    parser.add_argument(
        "--log-level",
        choices=("DEBUG", "INFO", "WARNING", "ERROR"),
        default="INFO",
    )
    return parser


def configure_logging(level: str) -> None:
    logging.basicConfig(
        level=getattr(logging, level),
        format="%(asctime)s %(levelname)s %(name)s %(message)s",
    )
    if level != "DEBUG":
        # One httpx line per poll would be 360 lines over a 30-minute run and
        # would bury the progress output.
        logging.getLogger("httpx").setLevel(logging.WARNING)


def build_window_params(args: argparse.Namespace, interval_sec: float) -> WindowParams:
    return WindowParams(
        interval_sec=interval_sec,
        baseline_window_sec=args.baseline_window_sec,
        effect_start_sec=args.effect_start_sec,
        track_length_sec=args.track_length_sec,
        min_baseline_samples=args.min_baseline_samples,
        min_effect_samples=args.min_effect_samples,
        min_coverage_ratio=args.min_coverage_ratio,
        grade_threshold=args.grade_threshold,
    )


def emit_outputs(
    *,
    output_dir: Path,
    stem: str,
    samples: Sequence[CoverageSample] | None,
    report: CoverageReport,
) -> tuple[Path | None, Path, Path]:
    output_dir.mkdir(parents=True, exist_ok=True)

    recording_path: Path | None = None
    if samples is not None:
        recording_path = output_dir / f"{stem}.jsonl"
        write_recording(recording_path, samples)

    summary_path = output_dir / f"{stem}.summary.json"
    summary_path.write_text(
        json.dumps(report.to_json(), ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )

    report_path = output_dir / f"{stem}.md"
    report_path.write_text(render_markdown_report(report), encoding="utf-8")

    return recording_path, summary_path, report_path


async def _record(
    *,
    base_url: str,
    timeout_ms: int,
    duration_sec: float,
    interval_sec: float,
    max_age_sec: float,
) -> list[CoverageSample]:
    async with TensionClient(base_url=base_url, timeout_ms=timeout_ms) as client:
        return await run_probe(
            client=client,
            duration_sec=duration_sec,
            interval_sec=interval_sec,
            max_acceptable_age_sec=max_age_sec,
        )


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    configure_logging(args.log_level)

    try:
        settings = TensionBridgeSettings()
    except Exception as exc:
        logger.error("invalid environment configuration: %s", exc)
        return 2

    interval_sec = args.interval_sec or float(settings.tension_poll_interval_sec)
    max_age_sec = args.max_age_sec or float(settings.tension_max_acceptable_age_sec)
    params = build_window_params(args, interval_sec)
    generated_at = datetime.now(UTC)
    label = f"_{args.label}" if args.label else ""

    if args.analyze:
        if not args.analyze.exists():
            logger.error("recording not found: %s", args.analyze)
            return 2
        try:
            samples = read_recording(args.analyze)
        except ValueError as exc:
            logger.error("%s", exc)
            return 2
        if not samples:
            logger.error("recording is empty: %s", args.analyze)
            return 2

        report = summarize(
            samples,
            params=params,
            max_acceptable_age_sec=max_age_sec,
            generated_at=generated_at,
        )
        stem = f"{args.analyze.stem}_reanalyzed{label}"
        _, summary_path, report_path = emit_outputs(
            output_dir=args.output_dir,
            stem=stem,
            samples=None,
            report=report,
        )
        logger.info("summary written to %s", summary_path)
        logger.info("report written to %s", report_path)
        logger.info("verdict=%s %s", report.verdict, report.verdict_reason)
        return 0

    base_url = args.tension_base_url or str(settings.tension_api_base_url)
    duration_sec = args.duration_min * 60

    logger.info(
        "starting read-only probe base_url=%s duration_min=%g interval_sec=%g",
        base_url,
        args.duration_min,
        interval_sec,
    )
    logger.info("press Ctrl+C to stop early; a report is still produced")

    samples: list[CoverageSample] = []
    try:
        samples = asyncio.run(
            _record(
                base_url=base_url,
                timeout_ms=settings.tension_api_timeout_ms,
                duration_sec=duration_sec,
                interval_sec=interval_sec,
                max_age_sec=max_age_sec,
            )
        )
    except KeyboardInterrupt:
        logger.info("probe stopped by user; reporting on partial recording")

    if not samples:
        logger.error("no samples collected; is TAN_tension running at %s?", base_url)
        return 1

    report = summarize(
        samples,
        params=params,
        max_acceptable_age_sec=max_age_sec,
        generated_at=generated_at,
    )
    stem = f"fusion_coverage_{generated_at.strftime('%Y%m%d_%H%M%S')}{label}"
    recording_path, summary_path, report_path = emit_outputs(
        output_dir=args.output_dir,
        stem=stem,
        samples=samples,
        report=report,
    )

    logger.info("recording written to %s", recording_path)
    logger.info("summary written to %s", summary_path)
    logger.info("report written to %s", report_path)
    logger.info(
        "usable_rate=%.1f%% fusion_valid_rate=%.1f%% scorable_rate=%.1f%%",
        report.usable_rate * 100,
        report.fusion_valid_rate * 100,
        report.feasibility.scorable_rate * 100,
    )
    logger.info("verdict=%s %s", report.verdict, report.verdict_reason)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
