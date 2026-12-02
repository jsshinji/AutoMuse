#!/usr/bin/env python3
"""M2b Scheme C: retrieve MIR text documents with the existing text embedding model."""

from __future__ import annotations

import argparse
import asyncio
import hashlib
import json
import os
import time
from pathlib import Path

import numpy as np
from dotenv import dotenv_values

from tan_audio_vdb.embedding.openai_compatible import OpenAICompatibleEmbeddingModel
from tan_audio_vdb.embedding.text_encoders import l2_normalize
from tan_audio_vdb.eval.audio_retrieval import evaluate_effect_retrieval
from tan_audio_vdb.eval.scene_texts import SCENE_TEXTS


def make_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--env-file", type=Path, default=Path(".env"))
    parser.add_argument("--input", type=Path, default=Path("audio/m2b-mir-baseline.json"))
    parser.add_argument("--report", type=Path, default=Path("audio/m2b-scheme-c-report.json"))
    parser.add_argument("--cache-root", type=Path, default=Path("audio/cache/m2b"))
    parser.add_argument("--top-k", type=int, default=10)
    parser.add_argument("--no-cache", action="store_true")
    return parser


def _setting(config: dict[str, str | None], *names: str, default: str = "") -> str:
    for name in names:
        value = config.get(name)
        if value is not None and str(value).strip():
            return str(value).strip()
    return default


def _load_config(path: Path) -> dict[str, str | None]:
    config: dict[str, str | None] = dict(dotenv_values(path))
    config.update(os.environ)
    return config


def _fingerprint(*, base_url: str, model: str, dimensions: int | None, texts: list[str]) -> str:
    payload = json.dumps(
        {"base_url": base_url, "model": model, "dimensions": dimensions, "texts": texts},
        ensure_ascii=False,
        sort_keys=True,
    )
    return hashlib.sha256(payload.encode("utf-8")).hexdigest()[:16]


def main() -> int:
    args = make_parser().parse_args()
    config = _load_config(args.env_file)
    base_url = _setting(config, "EMBEDDING_BASE_URL", "OPENAI_BASE_URL")
    api_key = _setting(config, "EMBEDDING_API_KEY", "OPENAI_API_KEY")
    model = _setting(config, "EMBEDDING_MODEL", "OPENAI_EMBEDDING_MODEL")
    raw_dimensions = _setting(config, "EMBEDDING_DIMENSIONS", "OPENAI_EMBED_DIMENSIONS")
    dimensions = int(raw_dimensions) if raw_dimensions else None
    timeout = float(_setting(config, "EMBEDDING_TIMEOUT_SECONDS", default="30"))
    if not base_url or not model:
        raise SystemExit(".env must define EMBEDDING_BASE_URL and EMBEDDING_MODEL")

    source = json.loads(args.input.read_text(encoding="utf-8"))
    tracks = list(source["tracks"])
    queries = [scene.text for scene in SCENE_TEXTS]
    documents = [str(track["features"]["document"]) for track in tracks]
    texts = queries + documents

    fingerprint = _fingerprint(
        base_url=base_url,
        model=model,
        dimensions=dimensions,
        texts=texts,
    )
    cache_path = args.cache_root / f"scheme-c-{fingerprint}.npy"
    cache_hit = cache_path.exists() and not args.no_cache
    started = time.perf_counter()
    if cache_hit:
        embeddings = np.load(cache_path)
    else:
        client = OpenAICompatibleEmbeddingModel(
            base_url=base_url,
            api_key=api_key,
            model=model,
            dimensions=dimensions,
            timeout_seconds=timeout,
        )
        raw = asyncio.run(client.embed_many(texts))
        embeddings = l2_normalize(np.asarray(raw, dtype=np.float32))
        args.cache_root.mkdir(parents=True, exist_ok=True)
        np.save(cache_path, embeddings)
    elapsed = time.perf_counter() - started

    if embeddings.ndim != 2 or embeddings.shape[0] != len(texts):
        raise RuntimeError(f"invalid cached embedding shape: {embeddings.shape}")
    if not np.isfinite(embeddings).all() or np.any(np.linalg.norm(embeddings, axis=1) == 0):
        raise RuntimeError("embedding output contains non-finite or zero vectors")

    query_count = len(queries)
    metrics = evaluate_effect_retrieval(
        embeddings[:query_count],
        [scene.target_effect for scene in SCENE_TEXTS],
        embeddings[query_count:],
        [str(track["target_effect"]) for track in tracks],
        top_k=args.top_k,
    )
    report = {
        "kind": "M2b Scheme C MIR-text retrieval baseline",
        "embedding": {
            "provider": "openai_compatible",
            "model": model,
            "dimensions": int(embeddings.shape[1]),
        },
        "sample": {
            "query_count": query_count,
            "track_count": len(tracks),
            "track_ids": [track["spotify_track_id"] for track in tracks],
        },
        "performance": {
            "elapsed_seconds": elapsed,
            "cache_hit": cache_hit,
            "input_count": len(texts),
        },
        "metrics": metrics,
    }
    args.report.write_text(
        json.dumps(report, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )
    print(f"Scheme C {model}: {len(tracks)} tracks, {query_count} queries")
    print(
        f"  separation={metrics['mean_separation']:+.6f} "
        f"positive_rate={metrics['positive_separation_rate']:.1%} "
        f"pairwise_accuracy={metrics['pairwise_accuracy']:.1%}"
    )
    print(f"  dimensions={embeddings.shape[1]} cache_hit={cache_hit} elapsed={elapsed:.2f}s")
    print(f"  report={args.report}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
