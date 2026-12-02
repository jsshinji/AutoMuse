#!/usr/bin/env python3
"""M2b: run text-to-audio arousal retrieval on labeled local recordings."""

from __future__ import annotations

import argparse
import hashlib
import importlib.metadata
import json
import platform
import threading
import time
from dataclasses import asdict
from pathlib import Path

import numpy as np

from tan_audio_vdb.embedding.reference_encoders import build_audio_text_encoder
from tan_audio_vdb.eval.audio_retrieval import (
    balanced_sample,
    evaluate_effect_retrieval,
    load_labeled_tracks,
)
from tan_audio_vdb.eval.scene_texts import SCENE_TEXTS
from tan_audio_vdb.pipeline.audio_io import load_mono_audio
from tan_audio_vdb.pipeline.index_build import EFFECT_ANCHORS


class PeakRssMonitor:
    """Sample process RSS, including native Torch allocations, in the background."""

    def __init__(self) -> None:
        try:
            import psutil
        except ImportError:
            self._process = None
        else:
            self._process = psutil.Process()
        self._stop = threading.Event()
        self._peak = 0
        self._thread: threading.Thread | None = None

    def start(self) -> None:
        if self._process is None:
            return
        self._thread = threading.Thread(target=self._sample, daemon=True)
        self._thread.start()

    def _sample(self) -> None:
        while not self._stop.wait(0.05):
            self._peak = max(self._peak, self._process.memory_info().rss)

    def stop(self) -> int | None:
        if self._process is None:
            return None
        self._peak = max(self._peak, self._process.memory_info().rss)
        self._stop.set()
        if self._thread is not None:
            self._thread.join()
        return self._peak


def package_version(name: str) -> str | None:
    try:
        return importlib.metadata.version(name)
    except importlib.metadata.PackageNotFoundError:
        return None


def make_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--encoder", choices=("clap", "muq_mulan"), default="clap")
    parser.add_argument("--audio-root", type=Path, default=Path("audio"))
    parser.add_argument("--manifest", type=Path, default=Path("audio/manifest.jsonl"))
    parser.add_argument("--report", type=Path, default=None)
    parser.add_argument("--cache-root", type=Path, default=Path("audio/cache/m2b"))
    parser.add_argument("--device", default=None, help="cpu / cuda; default is automatic")
    parser.add_argument("--batch-size", type=int, default=1)
    parser.add_argument(
        "--per-effect",
        type=int,
        default=0,
        help="tracks sampled from each effect; 0 uses all labeled tracks",
    )
    parser.add_argument("--seed", type=int, default=20260918)
    parser.add_argument("--top-k", type=int, default=10)
    parser.add_argument("--query-set", choices=("scene", "anchor"), default="scene")
    return parser


def main() -> int:
    args = make_parser().parse_args()
    memory_monitor = PeakRssMonitor()
    memory_monitor.start()
    tracks = balanced_sample(
        load_labeled_tracks(args.manifest),
        per_effect=args.per_effect or None,
        seed=args.seed,
    )
    if not tracks:
        raise SystemExit("manifest contains no tracks from the two labeled playlists")

    encoder = build_audio_text_encoder(
        args.encoder,
        device=args.device,
        batch_size=args.batch_size,
        seed=args.seed,
    )
    model_cache_key = hashlib.sha256(encoder.info.model_id.encode()).hexdigest()[:12]
    cache_dir = args.cache_root / f"{encoder.info.key}-{model_cache_key}"
    cache_dir.mkdir(parents=True, exist_ok=True)
    cached_embeddings: list[np.ndarray] = []
    load_seconds = 0.0
    audio_seconds = 0.0
    cache_hits = 0
    for position, track in enumerate(tracks, start=1):
        cache_path = cache_dir / f"{track.spotify_track_id}.npy"
        was_cached = cache_path.exists()
        if was_cached:
            embedding = np.load(cache_path)
            if embedding.shape != (encoder.info.dimensions,):
                raise ValueError(f"invalid cached embedding shape in {cache_path}")
            cache_hits += 1
        else:
            started = time.perf_counter()
            waveform = load_mono_audio(
                args.audio_root / track.audio_file,
                target_sample_rate=encoder.info.sample_rate,
            )
            load_seconds += time.perf_counter() - started
            started = time.perf_counter()
            embedding = encoder.encode_audio([waveform])[0]
            audio_seconds += time.perf_counter() - started
            np.save(cache_path, embedding)
        cached_embeddings.append(embedding)
        print(
            f"  [{position:02d}/{len(tracks):02d}] "
            f"{'cache' if was_cached else 'encoded'} "
            f"{track.title}",
            flush=True,
        )
    audio_embeddings = np.stack(cached_embeddings)

    if args.query_set == "scene":
        texts = [scene.text for scene in SCENE_TEXTS]
        effects = [scene.target_effect for scene in SCENE_TEXTS]
    else:
        texts = [text for effect in ("calm_down", "refresh_up") for text in EFFECT_ANCHORS[effect]]
        effects = [effect for effect in ("calm_down", "refresh_up") for _ in EFFECT_ANCHORS[effect]]
    text_started = time.perf_counter()
    text_embeddings = encoder.encode_text(texts)
    text_seconds = time.perf_counter() - text_started
    peak_rss_bytes = memory_monitor.stop()

    metrics = evaluate_effect_retrieval(
        text_embeddings,
        effects,
        audio_embeddings,
        [track.target_effect for track in tracks],
        top_k=args.top_k,
    )
    report = {
        "encoder": asdict(encoder.info),
        "device": encoder.device,
        "environment": {
            "python": platform.python_version(),
            "torch": package_version("torch"),
            "transformers": package_version("transformers"),
            "muq": package_version("muq"),
            "numpy": package_version("numpy"),
            "peak_rss_bytes": peak_rss_bytes,
        },
        "seed": args.seed,
        "query_set": args.query_set,
        "sample": {
            "per_effect": args.per_effect or "all",
            "tracks": [asdict(track) for track in tracks],
        },
        "performance": {
            "decode_and_resample_seconds": load_seconds,
            "audio_encode_seconds": audio_seconds,
            "audio_seconds_per_encoded_track": (
                audio_seconds / (len(tracks) - cache_hits) if len(tracks) > cache_hits else 0.0
            ),
            "text_encode_seconds": text_seconds,
            "cache_hits": cache_hits,
            "cache_misses": len(tracks) - cache_hits,
        },
        "metrics": metrics,
    }
    report_path = args.report or args.audio_root / f"m2b-{args.encoder}-report.json"
    report_path.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

    print(f"M2b {args.encoder} on {encoder.device}: {len(tracks)} labeled tracks")
    print(
        f"  audio={audio_seconds:.2f}s "
        f"({report['performance']['audio_seconds_per_encoded_track']:.2f}s/encoded track) "
        f"text={text_seconds:.2f}s"
    )
    print(
        f"  separation={metrics['mean_separation']:+.6f} "
        f"positive_rate={metrics['positive_separation_rate']:.1%} "
        f"pairwise_accuracy={metrics['pairwise_accuracy']:.1%}"
    )
    print(f"  report={report_path}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
