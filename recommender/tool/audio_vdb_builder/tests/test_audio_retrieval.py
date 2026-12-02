from __future__ import annotations

import json
import shutil
import uuid
from pathlib import Path

import numpy as np

from tan_audio_vdb.eval.audio_retrieval import (
    balanced_sample,
    evaluate_effect_retrieval,
    load_labeled_tracks,
)
from tan_audio_vdb.pipeline.index_build import EFFECT_ANCHORS


def test_anchor_query_set_is_balanced() -> None:
    assert set(EFFECT_ANCHORS) == {"calm_down", "refresh_up"}
    assert len(EFFECT_ANCHORS["calm_down"]) == len(EFFECT_ANCHORS["refresh_up"])
    assert len(EFFECT_ANCHORS["calm_down"]) >= 4


def test_effect_retrieval_reports_perfect_separation() -> None:
    queries = np.array([[1.0, 0.0], [0.0, 1.0]], dtype=np.float32)
    audio = np.array([[1.0, 0.0], [0.9, 0.1], [0.0, 1.0], [0.1, 0.9]], dtype=np.float32)
    metrics = evaluate_effect_retrieval(
        queries,
        ["calm_down", "refresh_up"],
        audio,
        ["calm_down", "calm_down", "refresh_up", "refresh_up"],
        top_k=2,
    )
    assert metrics["mean_separation"] > 0
    assert metrics["positive_separation_rate"] == 1.0
    assert metrics["pairwise_accuracy"] == 1.0
    assert metrics["precision_at_2"] == 1.0
    assert metrics["by_effect"]["calm_down"]["mean_separation"] > 0
    assert metrics["by_effect"]["refresh_up"]["mean_separation"] > 0


def test_manifest_uses_only_explicitly_labeled_playlists() -> None:
    root = Path.cwd() / ".test-tmp" / f"audio-retrieval-{uuid.uuid4().hex}"
    root.mkdir(parents=True)
    manifest = root / "manifest.jsonl"
    rows = [
        {
            "audio_file": "calm.wav",
            "spotify_track_id": "calm",
            "title": "Calm",
            "artists": [],
            "playlist": "心を落ち着くリスト",
        },
        {
            "audio_file": "refresh.wav",
            "spotify_track_id": "refresh",
            "title": "Refresh",
            "artists": [],
            "playlist": "元気を出す",
        },
        {
            "audio_file": "ambiguous.wav",
            "spotify_track_id": "ambiguous",
            "title": "Ambiguous",
            "artists": [],
            "playlist": "エモいリスト",
        },
    ]
    try:
        manifest.write_text(
            "".join(json.dumps(row, ensure_ascii=False) + "\n" for row in rows),
            encoding="utf-8",
        )
        tracks = load_labeled_tracks(manifest)
        assert {track.spotify_track_id for track in tracks} == {"calm", "refresh"}
        assert len(balanced_sample(tracks, per_effect=1, seed=1)) == 2
    finally:
        shutil.rmtree(root)
