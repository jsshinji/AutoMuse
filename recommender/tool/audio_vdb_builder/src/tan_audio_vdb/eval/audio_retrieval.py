"""Evaluation helpers for M2b text-to-audio arousal retrieval."""

from __future__ import annotations

import json
import random
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import numpy as np

PLAYLIST_EFFECTS = {
    "元気を出す": "refresh_up",
    "心を落ち着くリスト": "calm_down",
}


@dataclass(frozen=True)
class LabeledTrack:
    audio_file: str
    spotify_track_id: str
    title: str
    artists: list[str]
    playlist: str
    target_effect: str


def load_labeled_tracks(manifest: Path) -> list[LabeledTrack]:
    tracks: list[LabeledTrack] = []
    with manifest.open(encoding="utf-8") as handle:
        for line in handle:
            row = json.loads(line)
            effect = PLAYLIST_EFFECTS.get(row.get("playlist"))
            if effect is None:
                continue
            tracks.append(
                LabeledTrack(
                    audio_file=row["audio_file"],
                    spotify_track_id=row["spotify_track_id"],
                    title=row.get("title", ""),
                    artists=list(row.get("artists") or []),
                    playlist=row["playlist"],
                    target_effect=effect,
                )
            )
    return tracks


def balanced_sample(
    tracks: list[LabeledTrack], *, per_effect: int | None, seed: int
) -> list[LabeledTrack]:
    rng = random.Random(seed)
    selected: list[LabeledTrack] = []
    for effect in ("calm_down", "refresh_up"):
        group = [track for track in tracks if track.target_effect == effect]
        if per_effect is not None and per_effect < len(group):
            group = rng.sample(group, per_effect)
        selected.extend(sorted(group, key=lambda track: track.spotify_track_id))
    return selected


def evaluate_effect_retrieval(
    query_embeddings: np.ndarray,
    query_effects: list[str],
    audio_embeddings: np.ndarray,
    audio_effects: list[str],
    *,
    top_k: int = 10,
) -> dict[str, Any]:
    """Measure whether each scene retrieves audio with its intended effect."""

    if len(query_embeddings) != len(query_effects):
        raise ValueError("query embedding/effect count mismatch")
    if len(audio_embeddings) != len(audio_effects):
        raise ValueError("audio embedding/effect count mismatch")
    if not query_effects or not audio_effects:
        raise ValueError("evaluation requires non-empty queries and audio")

    similarities = query_embeddings @ audio_embeddings.T
    per_query: list[dict[str, Any]] = []
    pairwise_correct = 0
    pairwise_total = 0
    for index, effect in enumerate(query_effects):
        matching = np.array([item == effect for item in audio_effects], dtype=bool)
        opposing = ~matching
        if not matching.any() or not opposing.any():
            raise ValueError("evaluation requires both calm_down and refresh_up audio")
        matching_scores = similarities[index, matching]
        opposing_scores = similarities[index, opposing]
        pairwise = matching_scores[:, None] > opposing_scores[None, :]
        pairwise_correct += int(pairwise.sum())
        pairwise_total += int(pairwise.size)
        k = min(top_k, len(audio_effects))
        top = np.argsort(similarities[index])[::-1][:k]
        precision = sum(audio_effects[item] == effect for item in top) / k
        per_query.append(
            {
                "query_index": index,
                "target_effect": effect,
                "matching_mean": float(matching_scores.mean()),
                "opposing_mean": float(opposing_scores.mean()),
                "separation": float(matching_scores.mean() - opposing_scores.mean()),
                f"precision_at_{k}": precision,
            }
        )

    separations = [item["separation"] for item in per_query]
    precision_key = next(key for key in per_query[0] if key.startswith("precision_at_"))
    by_effect: dict[str, dict[str, float]] = {}
    for effect in sorted(set(query_effects)):
        rows = [item for item in per_query if item["target_effect"] == effect]
        by_effect[effect] = {
            "mean_separation": float(np.mean([item["separation"] for item in rows])),
            "positive_separation_rate": float(
                np.mean(np.array([item["separation"] for item in rows]) > 0)
            ),
            precision_key: float(np.mean([item[precision_key] for item in rows])),
        }
    return {
        "query_count": len(query_effects),
        "audio_count": len(audio_effects),
        "mean_separation": float(np.mean(separations)),
        "positive_separation_rate": float(np.mean(np.array(separations) > 0)),
        "pairwise_accuracy": pairwise_correct / pairwise_total,
        precision_key: float(np.mean([item[precision_key] for item in per_query])),
        "by_effect": by_effect,
        "per_query": per_query,
    }
