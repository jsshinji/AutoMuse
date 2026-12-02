#!/usr/bin/env python3
"""M2b Scheme C preparation: extract MIR tags and a direct signal baseline."""

from __future__ import annotations

import argparse
import json
import time
from pathlib import Path

from tan_audio_vdb.eval.audio_retrieval import load_labeled_tracks
from tan_audio_vdb.eval.mir_baseline import (
    MirFeatures,
    direct_arousal_scores,
    evaluate_direct_arousal,
    extract_mir_features,
    feature_payload,
)


def make_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--audio-root", type=Path, default=Path("audio"))
    parser.add_argument("--manifest", type=Path, default=Path("audio/manifest.jsonl"))
    parser.add_argument("--output", type=Path, default=Path("audio/m2b-mir-baseline.json"))
    parser.add_argument("--cache", type=Path, default=Path("audio/cache/m2b/mir-features.jsonl"))
    parser.add_argument("--top-k", type=int, default=10)
    return parser


def load_cache(path: Path) -> dict[str, MirFeatures]:
    if not path.exists():
        return {}
    result: dict[str, MirFeatures] = {}
    with path.open(encoding="utf-8") as handle:
        for line in handle:
            row = json.loads(line)
            values = dict(row["features"])
            values.pop("document", None)
            result[row["spotify_track_id"]] = MirFeatures(**values)
    return result


def write_cache(path: Path, rows: list[dict]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8", newline="\n") as handle:
        for row in rows:
            handle.write(json.dumps(row, ensure_ascii=False) + "\n")


def main() -> int:
    args = make_parser().parse_args()
    tracks = load_labeled_tracks(args.manifest)
    cached = load_cache(args.cache)
    rows: list[dict] = []
    features: list[MirFeatures] = []
    started = time.perf_counter()
    misses = 0
    for index, track in enumerate(tracks, start=1):
        item = cached.get(track.spotify_track_id)
        if item is None:
            item = extract_mir_features(args.audio_root / track.audio_file)
            misses += 1
        features.append(item)
        rows.append(
            {
                "spotify_track_id": track.spotify_track_id,
                "audio_file": track.audio_file,
                "title": track.title,
                "artists": track.artists,
                "target_effect": track.target_effect,
                "features": feature_payload(item),
            }
        )
        source = "cache" if track.spotify_track_id in cached else "extracted"
        print(f"  [{index:02d}/{len(tracks):02d}] {source} {track.title}")
    elapsed = time.perf_counter() - started
    write_cache(args.cache, rows)
    scores = direct_arousal_scores(features)
    metrics = evaluate_direct_arousal(
        scores,
        [track.target_effect for track in tracks],
        top_k=args.top_k,
    )
    for row, score in zip(rows, scores, strict=True):
        row["direct_arousal_score"] = float(score)
    payload = {
        "kind": "MIR direct-signal lower bound and Scheme C textification input",
        "track_count": len(tracks),
        "performance": {
            "elapsed_seconds": elapsed,
            "cache_hits": len(tracks) - misses,
            "cache_misses": misses,
        },
        "metrics": metrics,
        "tracks": rows,
    }
    args.output.write_text(json.dumps(payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(f"MIR baseline: {len(tracks)} tracks in {elapsed:.2f}s")
    print(
        f"  separation={metrics['separation']:+.4f} "
        f"pairwise_accuracy={metrics['pairwise_accuracy']:.1%}"
    )
    print(f"  output={args.output}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
