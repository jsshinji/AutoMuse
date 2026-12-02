from __future__ import annotations

import pytest
from pydantic import ValidationError

from tan_recommender.application.recommendation_v2.audio_evaluation import (
    EvaluationSample, RecallHit, evaluate,
)


def hit(track: str, score: float, **kwargs) -> RecallHit:
    return RecallHit(track_id=f"spotify:track:{track}", similarity=score, **kwargs)


def test_comparison_reports_ranking_change_dispersion_and_history_coverage() -> None:
    sample = EvaluationSample(
        context_id="c1", target_effect="refresh_up",
        lyrics_hits=[hit("a", 0.9), hit("b", 0.6), hit("a", 0.8)],
        audio_hits=[hit("a", 0.1), hit("b", 0.8), hit("c", 0.99)],
        historical_gains={"spotify:track:b": [0.2, 0.4]},
    )
    report = evaluate([sample], limit=2)
    row = report["comparisons"][0]
    assert row["comparable"]
    assert row["baseline"][0]["track_id"] == "spotify:track:a"
    assert row["hybrid"][0]["track_id"] == "spotify:track:b"
    assert row["hybrid"][0]["score"] == pytest.approx(0.7)
    assert row["rank_changes"][1]["delta"] == 1
    assert row["lyrics_dispersion"]["count"] == 2  # chunks deduplicated
    assert row["lyrics_dispersion"]["mean"] == pytest.approx(0.75)
    assert row["historical_gain"]["hybrid"]["tracks_with_history"] == 1
    assert row["historical_gain"]["hybrid"]["mean_of_track_mean_gain"] == pytest.approx(0.3)


def test_missing_branch_is_not_treated_as_successful_comparison() -> None:
    sample = EvaluationSample(context_id="c1", target_effect="calm_down", lyrics_hits=[hit("a", .9)])
    report = evaluate([sample], limit=1)
    assert report["comparisons"][0]["comparable"] is False
    assert report["comparisons"][0]["hybrid"][0]["score"] == .9
    assert report["by_effect"][0]["mean_overlap_at_k"] is None


def test_union_penalty_and_true_zero_are_distinct() -> None:
    sample = EvaluationSample(
        context_id="c1", target_effect="refresh_up",
        lyrics_hits=[hit("a", .9), hit("b", .8)],
        audio_hits=[hit("b", 0), hit("c", .7)],
    )
    row = evaluate([sample], limit=2)["comparisons"][0]
    assert row["hybrid"][0]["score"] == .45
    assert row["hybrid"][0]["score_detail"]["audio_hit"] == 0
    assert row["hybrid"][1]["score_detail"]["audio_hit"] == 1
    assert row["recall_coverage"]["hybrid_lyrics_only_returned"] == 1


def test_zero_weight_matches_baseline_even_without_lyrics_signal() -> None:
    sample = EvaluationSample(
        context_id="c1", target_effect="refresh_up", audio_hits=[hit("b", .8)],
    )
    row = evaluate([sample], audio_weight=0)["comparisons"][0]
    assert row["baseline"] == row["hybrid"] == []
    assert row["jaccard"] is None


def test_short_results_are_excluded_from_top_k_summary() -> None:
    sample = EvaluationSample(
        context_id="c1", target_effect="refresh_up",
        lyrics_hits=[hit("a", .9)], audio_hits=[hit("a", .2)],
    )
    report = evaluate([sample], limit=10)
    assert report["comparisons"][0]["top_k_complete"] is False
    assert report["by_effect"][0]["comparable_complete_samples"] == 0


@pytest.mark.parametrize("score", [float("nan"), float("inf"), -0.1, 1.1])
def test_invalid_scores_are_rejected(score) -> None:
    with pytest.raises(ValidationError):
        hit("a", score)


def test_duplicate_samples_cannot_bias_aggregate() -> None:
    sample = EvaluationSample(context_id="c1", target_effect="refresh_up")
    with pytest.raises(ValueError, match="duplicate"):
        evaluate([sample, sample])


def test_empty_dataset_is_rejected() -> None:
    with pytest.raises(ValueError, match="at least one"):
        evaluate([])
