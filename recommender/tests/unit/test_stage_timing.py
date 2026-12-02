"""C1: per-stage latency accounting for one /decide call."""

from __future__ import annotations

import pytest

from tan_recommender.application.recommendation_v2.stage_timing import (
    STAGE_EMBEDDING,
    STAGE_LLM_REWRITE,
    StageTimings,
)


def test_measure_records_elapsed_time() -> None:
    timings = StageTimings()
    with timings.measure(STAGE_LLM_REWRITE):
        pass
    assert STAGE_LLM_REWRITE in timings.stages
    assert timings.stages[STAGE_LLM_REWRITE] >= 0.0


def test_measure_records_even_when_the_stage_raises() -> None:
    # A stage that timed out still consumed wall clock, and that is exactly
    # the number Phase C needs.
    timings = StageTimings()
    with pytest.raises(RuntimeError):
        with timings.measure(STAGE_LLM_REWRITE):
            raise RuntimeError("boom")
    assert STAGE_LLM_REWRITE in timings.stages


def test_repeated_stages_accumulate() -> None:
    timings = StageTimings()
    timings.record(STAGE_EMBEDDING, 10.0)
    timings.record(STAGE_EMBEDDING, 5.0)
    assert timings.ms(STAGE_EMBEDDING) == 15


def test_ms_sums_several_stages_and_ignores_unrecorded_ones() -> None:
    timings = StageTimings()
    timings.record(STAGE_LLM_REWRITE, 100.4)
    timings.record(STAGE_EMBEDDING, 20.0)
    assert timings.ms(STAGE_LLM_REWRITE, STAGE_EMBEDDING) == 120
    assert timings.ms("never_ran") == 0


def test_log_fields_are_sorted_and_suffixed() -> None:
    timings = StageTimings()
    timings.record(STAGE_LLM_REWRITE, 100.0)
    timings.record(STAGE_EMBEDDING, 20.0)
    assert timings.as_log_fields() == "embedding_ms=20 llm_rewrite_ms=100"


def test_timings_are_not_shared_between_instances() -> None:
    # The orchestrator's collaborators are long-lived singletons; the collector
    # must be per-request or one call's numbers land on another's.
    first = StageTimings()
    second = StageTimings()
    first.record(STAGE_EMBEDDING, 1.0)
    assert second.stages == {}
