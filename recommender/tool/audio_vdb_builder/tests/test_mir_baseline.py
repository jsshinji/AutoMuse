from __future__ import annotations

import numpy as np

from tan_audio_vdb.eval.mir_baseline import (
    MirFeatures,
    direct_arousal_scores,
    evaluate_direct_arousal,
    feature_document,
)


def test_feature_document_has_neutral_structured_tags() -> None:
    text = feature_document(MirFeatures(140.0, -9.0, 3_500.0, 0.12))
    assert "fast" in text
    assert "high energy" in text
    assert "bright" in text
    assert "refresh_up" not in text
    assert "calm_down" not in text


def test_direct_arousal_orders_high_features_above_low_features() -> None:
    features = [
        MirFeatures(70.0, -22.0, 1_000.0, 0.02),
        MirFeatures(80.0, -20.0, 1_200.0, 0.03),
        MirFeatures(150.0, -8.0, 4_000.0, 0.14),
        MirFeatures(160.0, -7.0, 4_500.0, 0.16),
    ]
    scores = direct_arousal_scores(features)
    metrics = evaluate_direct_arousal(
        scores,
        ["calm_down", "calm_down", "refresh_up", "refresh_up"],
        top_k=2,
    )
    assert metrics["pairwise_accuracy"] == 1.0
    assert metrics["separation"] > 0
    assert np.isfinite(scores).all()
