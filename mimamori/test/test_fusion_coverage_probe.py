from __future__ import annotations

import json
from datetime import UTC, datetime
from pathlib import Path

import pytest

from app.integrations.tension_client import TensionTransportError
from app.schemas.tension_models import TensionDriverState
from tools.fusion_coverage_probe import (
    USABLE_GATE,
    CoverageSample,
    WindowParams,
    build_parser,
    build_sample,
    build_window_params,
    decide_verdict,
    emit_outputs,
    is_usable,
    main,
    read_recording,
    render_markdown_report,
    run_probe,
    simulate_playback_windows,
    summarize,
    write_recording,
)


_PROJECT_ROOT = Path(__file__).resolve().parents[1]
_EXAMPLES = _PROJECT_ROOT / "docs" / "contracts" / "tension" / "v1" / "examples"


def _example(name: str) -> TensionDriverState:
    payload = json.loads((_EXAMPLES / name).read_text(encoding="utf-8"))
    return TensionDriverState.model_validate(payload)


def _sample(
    index: int,
    *,
    valid: bool = True,
    level: int = 3,
    sequence: int | None = None,
    session: str | None = "session-a",
    error: str | None = None,
) -> CoverageSample:
    if error is not None:
        return CoverageSample(
            index=index,
            sampled_at_utc="2026-08-03T00:00:00Z",
            poll_error=error,
        )
    return CoverageSample(
        index=index,
        sampled_at_utc="2026-08-03T00:00:00Z",
        tension_session_id=session,
        sequence=index if sequence is None else sequence,
        mode="realtime",
        measurement_status="valid" if valid else "degraded",
        is_live=valid,
        running=True,
        au_valid=valid,
        au_success=1 if valid else 0,
        au_confidence=0.92 if valid else 0.71,
        au_age_sec=1.0,
        rri_valid=valid,
        rri_source_status="ok",
        fusion_valid=valid,
        fusion_level=level if valid else None,
        age_sec=2.0,
        reasons=() if valid else ("au_confidence_low",),
        actionable=valid,
        actionable_reason="actionable" if valid else "fusion_invalid",
    )


def _trace(pattern: str, *, level: int = 3) -> list[CoverageSample]:
    """Build a trace from a compact string: ``1`` valid, ``0`` invalid."""

    return [
        _sample(index, valid=flag == "1", level=level)
        for index, flag in enumerate(pattern)
    ]


# --------------------------------------------------------------------------
# build_sample
# --------------------------------------------------------------------------


def test_build_sample_from_valid_contract_example() -> None:
    snapshot = _example("tension_driver_state_v1.valid.json")

    sample = build_sample(
        index=7,
        sampled_at_utc=datetime(2026, 8, 3, tzinfo=UTC),
        snapshot=snapshot,
        max_acceptable_age_sec=15,
    )

    assert sample.index == 7
    assert sample.sampled_at_utc.endswith("Z")
    assert sample.fusion_valid is True
    assert sample.fusion_level is not None
    assert sample.au_valid is True
    assert sample.rri_valid is True
    assert sample.actionable is True
    assert sample.actionable_reason == "actionable"
    assert sample.poll_error is None


@pytest.mark.parametrize(
    ("example", "expected_reason"),
    [
        ("tension_driver_state_v1.degraded.json", "status_not_valid"),
        ("tension_driver_state_v1.waiting.json", "status_not_valid"),
        ("tension_driver_state_v1.stale.json", "status_not_valid"),
        ("tension_driver_state_v1.stopped.json", "status_not_valid"),
        ("tension_driver_state_v1.analysis.json", "not_realtime"),
    ],
)
def test_build_sample_marks_non_actionable_examples(
    example: str, expected_reason: str
) -> None:
    sample = build_sample(
        index=0,
        sampled_at_utc=datetime(2026, 8, 3, tzinfo=UTC),
        snapshot=_example(example),
        max_acceptable_age_sec=15,
    )

    assert sample.actionable is False
    assert sample.actionable_reason == expected_reason
    assert is_usable(sample) is False


@pytest.mark.parametrize(
    "example",
    [
        "tension_driver_state_v1.analysis.json",
        "tension_driver_state_v1.stopped.json",
    ],
)
def test_valid_fusion_outside_realtime_is_never_usable(example: str) -> None:
    """The contract returns a real Fusion level in analysis and stopped states.

    Counting those as coverage would make a recording taken before anyone
    pressed Start look perfect, so ``is_usable`` must reject them.
    """

    sample = build_sample(
        index=0,
        sampled_at_utc=datetime(2026, 8, 3, tzinfo=UTC),
        snapshot=_example(example),
        max_acceptable_age_sec=15,
    )

    assert sample.fusion_valid is True
    assert sample.fusion_level is not None
    assert sample.actionable is False
    assert is_usable(sample) is False


# --------------------------------------------------------------------------
# summarize
# --------------------------------------------------------------------------


def _summarize(samples: list[CoverageSample], **overrides: object) -> object:
    params = WindowParams(**overrides)  # type: ignore[arg-type]
    return summarize(
        samples,
        params=params,
        max_acceptable_age_sec=15,
        generated_at=datetime(2026, 8, 3, tzinfo=UTC),
    )


def test_summarize_computes_validity_rates() -> None:
    report = _summarize(_trace("1010"))

    assert report.total_samples == 4
    assert report.usable_samples == 2
    assert report.usable_rate == 0.5
    assert report.fusion_valid_samples == 2
    assert report.fusion_valid_rate == 0.5
    assert report.au_valid_rate == 0.5
    assert report.rri_valid_rate == 0.5
    assert report.actionable_rate == 0.5


def test_summarize_separates_usable_from_raw_fusion_validity() -> None:
    # A snapshot carrying a valid Fusion but not actionable, e.g. analysis mode.
    misleading = [
        CoverageSample(
            index=i,
            sampled_at_utc="2026-08-03T00:00:00Z",
            measurement_status="valid",
            mode="analysis",
            fusion_valid=True,
            fusion_level=3,
            au_valid=True,
            rri_valid=True,
            actionable=False,
            actionable_reason="not_realtime",
            sequence=i,
        )
        for i in range(120)
    ]

    report = _summarize(misleading)

    assert report.fusion_valid_rate == 1.0
    assert report.usable_rate == 0.0
    assert report.verdict == "INVALID_RUN"
    assert "analysis mode" in report.verdict_reason


def test_summarize_counts_poll_errors_against_the_rate() -> None:
    samples = [_sample(0), _sample(1, error="TensionTimeoutError"), _sample(2)]

    report = _summarize(samples)

    assert report.poll_errors == 1
    assert report.polled_samples == 2
    # An unreachable service is a real loss of coverage, not an excluded sample.
    assert report.usable_rate == pytest.approx(2 / 3)
    assert report.status_distribution["poll_error"] == 1


def test_summarize_measures_invalid_run_structure() -> None:
    # Two dropouts: one of 3 samples, one of 1 sample, at 5s per sample.
    report = _summarize(_trace("11000110111"))

    assert report.invalid_run_count == 2
    assert report.invalid_run_longest_sec == 15.0
    assert report.invalid_run_p50_sec == pytest.approx(10.0)


def test_summarize_detects_duplicate_sequences() -> None:
    samples = [
        _sample(0, sequence=100),
        _sample(1, sequence=100),
        _sample(2, sequence=101),
        _sample(3, sequence=101),
    ]

    report = _summarize(samples)

    assert report.duplicate_sequence_rate == 0.5
    # Four polls at 5s covering two updates means one update per 10s.
    assert report.effective_update_interval_sec == pytest.approx(10.0)


def test_summarize_counts_session_changes() -> None:
    samples = [
        _sample(0, session="a"),
        _sample(1, session="a"),
        _sample(2, session="b"),
        _sample(3, session="b"),
    ]

    assert _summarize(samples).session_changes == 1


def test_summarize_reports_dynamic_range() -> None:
    samples = [_sample(i, level=1 + (i % 3)) for i in range(30)]

    report = _summarize(samples)

    assert report.fusion_level_distinct == 3
    assert report.fusion_level_distribution == {"1": 10, "2": 10, "3": 10}
    assert report.fusion_level_stdev is not None
    assert report.fusion_level_stdev > 0


def test_summarize_flags_flat_signal_as_zero_stdev() -> None:
    report = _summarize([_sample(i, level=3) for i in range(30)])

    assert report.fusion_level_distinct == 1
    assert report.fusion_level_stdev == pytest.approx(0.0)


def test_summarize_reports_au_confidence_near_misses() -> None:
    # Rejected AU at 0.71 sits just under the 0.8 contract bar.
    report = _summarize(_trace("0000"))

    assert report.au_confidence_near_miss_rate == 1.0


def test_summarize_collects_rejection_reasons() -> None:
    report = _summarize(_trace("1001"))

    assert report.reason_distribution == {"au_confidence_low": 2}
    assert report.actionable_reason_distribution["fusion_invalid"] == 2


# --------------------------------------------------------------------------
# simulate_playback_windows
# --------------------------------------------------------------------------


def _params(**overrides: object) -> WindowParams:
    base: dict[str, object] = {
        "interval_sec": 5.0,
        "baseline_window_sec": 30.0,
        "effect_start_sec": 60.0,
        "track_length_sec": 180.0,
    }
    base.update(overrides)
    return WindowParams(**base)  # type: ignore[arg-type]


def test_simulate_marks_fully_valid_trace_as_scorable() -> None:
    result = simulate_playback_windows(_trace("1" * 60), _params())

    assert result.evaluated_windows > 0
    assert result.scorable_rate == 1.0
    assert result.fail_baseline_samples == 0
    assert result.fail_effect_samples == 0
    assert result.fail_coverage_ratio == 0


def test_simulate_marks_fully_invalid_trace_as_unscorable() -> None:
    result = simulate_playback_windows(_trace("0" * 60), _params())

    assert result.evaluated_windows > 0
    assert result.scorable_rate == 0.0
    assert result.fail_baseline_samples == result.evaluated_windows
    assert result.fail_effect_samples == result.evaluated_windows
    assert result.delta_mean is None


def test_simulate_returns_no_windows_when_trace_is_too_short() -> None:
    result = simulate_playback_windows(_trace("1" * 10), _params())

    assert result.evaluated_windows == 0
    assert result.scorable_rate == 0.0


def test_simulate_rejects_effect_window_beyond_track_length() -> None:
    result = simulate_playback_windows(
        _trace("1" * 60),
        _params(effect_start_sec=200.0, track_length_sec=180.0),
    )

    assert result.evaluated_windows == 0
    assert "effect_start_sec" in result.note


def test_simulate_isolates_a_baseline_only_failure() -> None:
    # Six invalid samples at the head kill the baseline of the first window
    # while the effect window stays clean.
    trace = _trace("0" * 6 + "1" * 60)

    result = simulate_playback_windows(trace, _params())

    assert result.fail_baseline_samples > 0
    assert result.fail_effect_samples == 0
    assert result.scorable_rate < 1.0


def test_simulate_measures_delta_between_windows() -> None:
    # Baseline region at level 4, effect region at level 2.
    trace = [_sample(i, level=4) for i in range(18)]
    trace += [_sample(i, level=2) for i in range(18, 60)]

    result = simulate_playback_windows(trace, _params())

    assert result.scorable_windows > 0
    assert result.delta_mean is not None
    assert result.delta_mean < 0
    assert result.above_threshold_rate is not None
    assert result.above_threshold_rate > 0


def test_simulate_reports_zero_threshold_crossings_on_flat_signal() -> None:
    result = simulate_playback_windows(_trace("1" * 60, level=3), _params())

    assert result.delta_mean == pytest.approx(0.0)
    assert result.above_threshold_rate == 0.0


def test_simulate_respects_relaxed_coverage_threshold() -> None:
    trace = _trace("10" * 40)

    strict = simulate_playback_windows(trace, _params(min_coverage_ratio=0.9))
    relaxed = simulate_playback_windows(trace, _params(min_coverage_ratio=0.4))

    assert strict.scorable_rate == 0.0
    assert relaxed.scorable_rate == 1.0


# --------------------------------------------------------------------------
# Verdict
# --------------------------------------------------------------------------


def test_verdict_is_no_go_below_the_usable_gate() -> None:
    report = _summarize(_trace(("1" + "0" * 3) * 20))

    assert report.usable_rate < USABLE_GATE
    assert report.verdict == "NO_GO"
    assert "below" in report.verdict_reason


def test_verdict_is_go_when_both_gates_clear() -> None:
    samples = [_sample(i, level=1 + (i % 4)) for i in range(120)]

    report = _summarize(samples)

    assert report.verdict == "GO"


def test_verdict_is_marginal_when_only_the_raw_rate_clears() -> None:
    # 60% valid overall, but every dropout is a long blackout so few windows
    # survive the coverage and effect-sample checks.
    result = decide_verdict(
        usable_rate=0.6,
        fusion_valid_rate=0.6,
        feasibility=simulate_playback_windows(
            _trace(("1" * 12 + "0" * 8) * 6), _params(min_coverage_ratio=0.95)
        ),
    )

    assert result[0] == "MARGINAL"


def test_verdict_is_inconclusive_for_a_short_recording() -> None:
    report = _summarize(_trace("1" * 10))

    assert report.verdict == "INCONCLUSIVE"


# --------------------------------------------------------------------------
# Recording round trip and rendering
# --------------------------------------------------------------------------


def test_recording_round_trip_preserves_samples(tmp_path: Path) -> None:
    samples = [
        _sample(0),
        _sample(1, valid=False),
        _sample(2, error="TensionTimeoutError"),
    ]
    path = tmp_path / "recording.jsonl"

    write_recording(path, samples)
    restored = read_recording(path)

    assert restored == samples


def test_read_recording_rejects_malformed_json(tmp_path: Path) -> None:
    path = tmp_path / "broken.jsonl"
    path.write_text(
        json.dumps(_sample(0).to_json()) + "\nnot json\n", encoding="utf-8"
    )

    with pytest.raises(ValueError, match="broken.jsonl:2 is not valid JSON"):
        read_recording(path)


def test_read_recording_rejects_a_truncated_sample(tmp_path: Path) -> None:
    path = tmp_path / "truncated.jsonl"
    path.write_text('{"index": 0}\n', encoding="utf-8")

    with pytest.raises(ValueError, match="truncated.jsonl:1 is not a valid"):
        read_recording(path)


def test_render_markdown_report_includes_the_verdict_and_key_sections() -> None:
    report = _summarize([_sample(i, level=1 + (i % 4)) for i in range(120)])

    rendered = render_markdown_report(report)

    assert "## Verdict: **GO**" in rendered
    assert "Simulated playback feasibility" in rendered
    assert "Threshold calibration" in rendered
    assert "Dropout structure" in rendered


def test_emit_outputs_writes_all_three_artifacts(tmp_path: Path) -> None:
    samples = [_sample(i) for i in range(120)]
    report = _summarize(samples)

    recording, summary, markdown = emit_outputs(
        output_dir=tmp_path,
        stem="probe",
        samples=samples,
        report=report,
    )

    assert recording is not None and recording.exists()
    assert summary.exists() and markdown.exists()
    payload = json.loads(summary.read_text(encoding="utf-8"))
    assert payload["verdict"] == report.verdict
    assert payload["window_params"]["baseline_window_sec"] == 30.0
    assert "scorable_rate" in payload["feasibility"]


def test_emit_outputs_skips_the_recording_in_analyze_mode(tmp_path: Path) -> None:
    report = _summarize([_sample(i) for i in range(120)])

    recording, _, _ = emit_outputs(
        output_dir=tmp_path,
        stem="probe",
        samples=None,
        report=report,
    )

    assert recording is None
    assert not (tmp_path / "probe.jsonl").exists()


# --------------------------------------------------------------------------
# run_probe
# --------------------------------------------------------------------------


class _StubClient:
    def __init__(self, snapshots: list[TensionDriverState | Exception]) -> None:
        self._snapshots = snapshots
        self.calls = 0

    async def get_latest_state(self) -> TensionDriverState:
        item = self._snapshots[min(self.calls, len(self._snapshots) - 1)]
        self.calls += 1
        if isinstance(item, Exception):
            raise item
        return item


async def _noop_sleep(_: float) -> None:
    return None


@pytest.mark.asyncio
async def test_run_probe_collects_the_planned_number_of_samples() -> None:
    client = _StubClient([_example("tension_driver_state_v1.valid.json")])

    samples = await run_probe(
        client=client,
        duration_sec=20,
        interval_sec=5,
        max_acceptable_age_sec=15,
        sleep=_noop_sleep,
        clock=lambda: datetime(2026, 8, 3, tzinfo=UTC),
        progress_every=0,
    )

    assert len(samples) == 5
    assert all(sample.fusion_valid for sample in samples)


@pytest.mark.asyncio
async def test_run_probe_records_transport_failures_without_stopping() -> None:
    client = _StubClient(
        [
            _example("tension_driver_state_v1.valid.json"),
            TensionTransportError("down"),
            _example("tension_driver_state_v1.valid.json"),
        ]
    )

    samples = await run_probe(
        client=client,
        duration_sec=10,
        interval_sec=5,
        max_acceptable_age_sec=15,
        sleep=_noop_sleep,
        clock=lambda: datetime(2026, 8, 3, tzinfo=UTC),
        progress_every=0,
    )

    assert len(samples) == 3
    assert samples[1].poll_error == "TensionTransportError"
    assert samples[1].fusion_valid is False


@pytest.mark.asyncio
async def test_run_probe_rejects_invalid_timings() -> None:
    client = _StubClient([_example("tension_driver_state_v1.valid.json")])

    with pytest.raises(ValueError):
        await run_probe(
            client=client,
            duration_sec=0,
            interval_sec=5,
            max_acceptable_age_sec=15,
            sleep=_noop_sleep,
        )

    with pytest.raises(ValueError):
        await run_probe(
            client=client,
            duration_sec=10,
            interval_sec=0,
            max_acceptable_age_sec=15,
            sleep=_noop_sleep,
        )


# --------------------------------------------------------------------------
# CLI
# --------------------------------------------------------------------------


def test_parser_defaults_match_the_design_document() -> None:
    args = build_parser().parse_args([])

    assert args.duration_min == 30.0
    assert args.baseline_window_sec == 30.0
    assert args.effect_start_sec == 60.0
    assert args.min_baseline_samples == 3
    assert args.min_effect_samples == 3
    assert args.min_coverage_ratio == 0.6
    assert args.grade_threshold == 0.5
    assert args.analyze is None


def test_build_window_params_uses_the_resolved_interval() -> None:
    args = build_parser().parse_args(["--min-coverage-ratio", "0.4"])

    params = build_window_params(args, 2.5)

    assert params.interval_sec == 2.5
    assert params.min_coverage_ratio == 0.4


def test_main_analyze_mode_reproduces_a_report(tmp_path: Path) -> None:
    recording = tmp_path / "run.jsonl"
    write_recording(recording, [_sample(i, level=1 + (i % 4)) for i in range(120)])
    out_dir = tmp_path / "out"

    exit_code = main(
        [
            "--analyze",
            str(recording),
            "--output-dir",
            str(out_dir),
        ]
    )

    assert exit_code == 0
    assert (out_dir / "run_reanalyzed.summary.json").exists()
    assert (out_dir / "run_reanalyzed.md").exists()
    # Analyze mode must never rewrite the source recording.
    assert not (out_dir / "run_reanalyzed.jsonl").exists()


def test_main_analyze_mode_can_relax_thresholds(tmp_path: Path) -> None:
    recording = tmp_path / "run.jsonl"
    write_recording(recording, _trace("10" * 80))
    out_dir = tmp_path / "out"

    main(
        [
            "--analyze",
            str(recording),
            "--output-dir",
            str(out_dir),
            "--min-coverage-ratio",
            "0.4",
            "--label",
            "relaxed",
        ]
    )

    payload = json.loads(
        (out_dir / "run_reanalyzed_relaxed.summary.json").read_text(encoding="utf-8")
    )
    assert payload["window_params"]["min_coverage_ratio"] == 0.4
    assert payload["feasibility"]["scorable_rate"] == 1.0


def test_main_reports_a_missing_recording(tmp_path: Path) -> None:
    assert main(["--analyze", str(tmp_path / "absent.jsonl")]) == 2


def test_main_reports_an_empty_recording(tmp_path: Path) -> None:
    empty = tmp_path / "empty.jsonl"
    empty.write_text("", encoding="utf-8")

    assert main(["--analyze", str(empty)]) == 2
