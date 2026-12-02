#!/usr/bin/env python3
"""Build the model-specific CLAP audio collection and PostgreSQL ledger."""

from __future__ import annotations

# ruff: noqa: E402 -- bootstrap src before importing the package

import argparse
import asyncio
import hashlib
import json
import os
import sys
import time
from dataclasses import dataclass
from pathlib import Path
from typing import Any


ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "src"))

import numpy as np
from dotenv import dotenv_values
from sqlalchemy.ext.asyncio import create_async_engine

from tan_audio_vdb.embedding.audio_encoders import ClapAudioTextEncoder
from tan_audio_vdb.pipeline.audio_io import load_mono_audio
from tan_audio_vdb.pipeline.index_build import (
    EFFECT_ANCHORS,
    ManifestTrack,
    audio_document,
    audio_metadata,
    audio_vector_id,
    load_manifest,
    sha256_file,
)
from tan_audio_vdb.store.chroma_audio import (
    AudioVectorRecord,
    ChromaAudioStore,
    expected_collection_metadata,
)
from tan_audio_vdb.store.ledger import (
    LedgerEntry,
    ensure_ledger,
    load_upserted,
    mark_upserted,
)


@dataclass(frozen=True, slots=True)
class BuildConfig:
    chroma_host: str
    chroma_port: int
    namespace: str
    collection_name: str
    database_url: str
    ledger_schema: str
    audio_root: Path
    provider: str
    model_name: str
    model_version: str
    dimensions: int
    prompt_version: str
    target_sample_rate: int


@dataclass(frozen=True, slots=True)
class PlannedTrack:
    track: ManifestTrack
    audio_path: Path
    clip_sha256: str
    vector_id: str


def make_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--env-file", type=Path, default=Path(".env"))
    parser.add_argument("--manifest", type=Path, default=None)
    parser.add_argument("--cache-root", type=Path, default=Path("audio/cache/m4"))
    parser.add_argument("--report", type=Path, default=Path("audio/m4-build-report.json"))
    parser.add_argument("--batch-size", type=int, default=8)
    parser.add_argument("--max-tracks", type=int, default=0)
    parser.add_argument("--device", default=None)
    parser.add_argument("--seed", type=int, default=20260918)
    parser.add_argument("--resume", action="store_true")
    parser.add_argument("--dry-run", action="store_true")
    return parser


def _value(config: dict[str, str | None], name: str, *, default: str = "") -> str:
    value = config.get(name)
    return str(value).strip() if value is not None and str(value).strip() else default


def load_config(path: Path) -> BuildConfig:
    values: dict[str, str | None] = dict(dotenv_values(path))
    values.update(os.environ)
    config = BuildConfig(
        chroma_host=_value(values, "CHROMA_HOST"),
        chroma_port=int(_value(values, "CHROMA_PORT", default="8000")),
        namespace=_value(values, "CHROMA_NAMESPACE"),
        collection_name=_value(values, "AUDIO_COLLECTION"),
        database_url=_value(values, "DATABASE_URL"),
        ledger_schema=_value(values, "LEDGER_SCHEMA", default="audio_vdb"),
        audio_root=Path(_value(values, "AUDIO_ROOT", default="audio")),
        provider=_value(values, "AUDIO_EMBEDDING_PROVIDER"),
        model_name=_value(values, "AUDIO_EMBEDDING_MODEL"),
        model_version=_value(values, "AUDIO_EMBEDDING_MODEL_VERSION"),
        dimensions=int(_value(values, "AUDIO_EMBEDDING_DIMENSIONS", default="0")),
        prompt_version=_value(values, "AUDIO_PROMPT_VERSION"),
        target_sample_rate=int(_value(values, "AUDIO_TARGET_SAMPLE_RATE", default="48000")),
    )
    required = {
        "CHROMA_HOST": config.chroma_host,
        "AUDIO_COLLECTION": config.collection_name,
        "DATABASE_URL": config.database_url,
        "AUDIO_EMBEDDING_PROVIDER": config.provider,
        "AUDIO_EMBEDDING_MODEL": config.model_name,
        "AUDIO_PROMPT_VERSION": config.prompt_version,
    }
    missing = [name for name, value in required.items() if not value]
    if missing:
        raise ValueError("missing settings: " + ", ".join(missing))
    if config.dimensions <= 0:
        raise ValueError("AUDIO_EMBEDDING_DIMENSIONS must be positive")
    if "clap" not in config.provider.lower():
        raise ValueError("AUDIO_EMBEDDING_PROVIDER must be a CLAP provider")
    return config


def make_plan(config: BuildConfig, tracks: list[ManifestTrack]) -> list[PlannedTrack]:
    planned: list[PlannedTrack] = []
    for track in tracks:
        audio_path = config.audio_root / track.audio_file
        if not audio_path.is_file():
            raise FileNotFoundError(audio_path)
        clip_hash = sha256_file(audio_path)
        planned.append(
            PlannedTrack(
                track=track,
                audio_path=audio_path,
                clip_sha256=clip_hash,
                vector_id=audio_vector_id(
                    collection_name=config.collection_name,
                    namespace=config.namespace,
                    spotify_track_id=track.spotify_track_id,
                    model_name=config.model_name,
                    model_version=config.model_version,
                    prompt_version=config.prompt_version,
                ),
            )
        )
    return planned


def _record(config: BuildConfig, item: PlannedTrack, vector: np.ndarray) -> AudioVectorRecord:
    return AudioVectorRecord(
        vector_id=item.vector_id,
        embedding=vector.astype(np.float32, copy=False).tolist(),
        document=audio_document(item.track),
        metadata=audio_metadata(
            item.track,
            clip_sha256=item.clip_sha256,
            collection_name=config.collection_name,
            namespace=config.namespace,
            provider=config.provider,
            model_name=config.model_name,
            model_version=config.model_version,
            prompt_version=config.prompt_version,
        ),
    )


def _ledger_entry(config: BuildConfig, item: PlannedTrack, record: AudioVectorRecord) -> LedgerEntry:
    return LedgerEntry(
        spotify_track_id=item.track.spotify_track_id,
        clip_path=item.track.audio_file,
        clip_sha256=item.clip_sha256,
        vector_namespace=config.namespace,
        vector_id=item.vector_id,
        collection_name=config.collection_name,
        model_name=config.model_name,
        model_version=config.model_version,
        dimensions=config.dimensions,
        metadata=record.metadata,
    )


async def build_index(
    args: argparse.Namespace,
    config: BuildConfig,
    plan: list[PlannedTrack],
) -> dict[str, Any]:
    encoder = ClapAudioTextEncoder(
        model_id=config.model_name,
        device=args.device,
        batch_size=1,
        seed=args.seed,
    )
    if encoder.info.dimensions != config.dimensions:
        raise RuntimeError(
            f"configured/model dimensions differ: {config.dimensions} vs {encoder.info.dimensions}"
        )
    if encoder.info.sample_rate != config.target_sample_rate:
        raise RuntimeError(
            "configured/model sample rates differ: "
            f"{config.target_sample_rate} vs {encoder.info.sample_rate}"
        )

    store = ChromaAudioStore(
        host=config.chroma_host,
        port=config.chroma_port,
        collection_name=config.collection_name,
        metadata=expected_collection_metadata(
            provider=config.provider,
            model_name=config.model_name,
            model_version=config.model_version,
            prompt_version=config.prompt_version,
            dimensions=config.dimensions,
        ),
    )
    starting_count = store.count()
    if starting_count and not args.resume:
        raise RuntimeError(
            f"collection {config.collection_name!r} already has {starting_count} vectors; "
            "pass --resume or choose a new AUDIO_COLLECTION"
        )

    engine = create_async_engine(config.database_url)
    started = time.perf_counter()
    encoded = 0
    cache_hits = 0
    skipped = 0
    try:
        await ensure_ledger(engine, config.ledger_schema)
        ledger = await load_upserted(
            engine,
            config.ledger_schema,
            collection_name=config.collection_name,
            model_name=config.model_name,
            model_version=config.model_version,
        )
        existing_ids = store.existing_ids([item.vector_id for item in plan]) if args.resume else set()
        pending: list[tuple[PlannedTrack, AudioVectorRecord]] = []
        model_key = hashlib.sha256(
            f"{config.model_name}|{config.model_version}|{args.seed}".encode()
        ).hexdigest()[:12]
        cache_dir = args.cache_root / f"clap-{model_key}"
        cache_dir.mkdir(parents=True, exist_ok=True)

        async def flush() -> None:
            nonlocal pending
            if not pending:
                return
            records = [record for _, record in pending]
            store.upsert(records, dimensions=config.dimensions)
            await mark_upserted(
                engine,
                config.ledger_schema,
                [_ledger_entry(config, item, record) for item, record in pending],
            )
            pending = []

        for position, item in enumerate(plan, start=1):
            previous = ledger.get(item.track.spotify_track_id)
            if (
                args.resume
                and previous is not None
                and previous["clip_sha256"] == item.clip_sha256
                and previous["vector_id"] == item.vector_id
                and item.vector_id in existing_ids
            ):
                skipped += 1
                print(f"  [{position:03d}/{len(plan):03d}] resume {item.track.title}", flush=True)
                continue

            cache_path = cache_dir / (
                f"{item.track.spotify_track_id}-{item.clip_sha256[:16]}.npy"
            )
            if cache_path.exists():
                vector = np.load(cache_path)
                cache_hits += 1
                source = "cache"
            else:
                waveform = load_mono_audio(
                    item.audio_path,
                    target_sample_rate=config.target_sample_rate,
                )
                vector = encoder.encode_audio([waveform])[0]
                np.save(cache_path, vector)
                encoded += 1
                source = "encoded"
            if vector.shape != (config.dimensions,):
                raise RuntimeError(f"invalid vector shape in {cache_path}: {vector.shape}")
            norm = float(np.linalg.norm(vector))
            if not np.isfinite(vector).all() or not 0.999 <= norm <= 1.001:
                raise RuntimeError(f"embedding is not finite and L2-normalized: {cache_path}")
            pending.append((item, _record(config, item, vector)))
            print(f"  [{position:03d}/{len(plan):03d}] {source} {item.track.title}", flush=True)
            if len(pending) >= args.batch_size:
                await flush()
        await flush()

        expected_ids = {item.vector_id for item in plan}
        stored_ids = store.existing_ids(list(expected_ids))
        missing_ids = sorted(expected_ids - stored_ids)
        if missing_ids:
            raise RuntimeError(f"post-build verification missing {len(missing_ids)} vectors")

        smoke_queries: dict[str, list[dict[str, Any]]] = {}
        query_vectors = encoder.encode_text(
            [EFFECT_ANCHORS["calm_down"][0], EFFECT_ANCHORS["refresh_up"][0]]
        )
        for effect, vector in zip(("calm_down", "refresh_up"), query_vectors, strict=True):
            matches = store.query(vector.tolist(), n_results=5)
            if any(not row["metadata"].get("spotify_track_id") for row in matches):
                raise RuntimeError("smoke query returned a row without spotify_track_id")
            smoke_queries[effect] = matches
    finally:
        await engine.dispose()

    elapsed = time.perf_counter() - started
    return {
        "status": "pass" if len(plan) >= 100 else "warn",
        "warning": None if len(plan) >= 100 else "Definition of Done requires at least 100 tracks",
        "collection": {
            "name": config.collection_name,
            "namespace": config.namespace,
            "starting_count": starting_count,
            "ending_count": store.count(),
            "verified_vector_count": len(plan),
        },
        "embedding": {
            "provider": config.provider,
            "model": config.model_name,
            "model_version": config.model_version,
            "dimensions": config.dimensions,
            "prompt_version": config.prompt_version,
            "sample_rate": config.target_sample_rate,
            "device": encoder.device,
        },
        "build": {
            "planned": len(plan),
            "encoded": encoded,
            "cache_hits": cache_hits,
            "resume_skips": skipped,
            "elapsed_seconds": elapsed,
        },
        "smoke_queries": smoke_queries,
    }


def main() -> int:
    args = make_parser().parse_args()
    if args.batch_size < 1:
        raise SystemExit("--batch-size must be at least 1")
    if args.max_tracks < 0:
        raise SystemExit("--max-tracks cannot be negative")
    config = load_config(args.env_file)
    manifest = args.manifest or config.audio_root / "manifest.jsonl"
    tracks = load_manifest(manifest)
    if args.max_tracks:
        tracks = tracks[: args.max_tracks]
    plan = make_plan(config, tracks)

    if args.dry_run:
        report: dict[str, Any] = {
            "status": "dry_run",
            "collection": config.collection_name,
            "namespace": config.namespace,
            "model": config.model_name,
            "dimensions": config.dimensions,
            "track_count": len(plan),
            "unique_vector_ids": len({item.vector_id for item in plan}),
            "files": [
                {
                    "spotify_track_id": item.track.spotify_track_id,
                    "audio_file": item.track.audio_file,
                    "clip_sha256": item.clip_sha256,
                    "vector_id": item.vector_id,
                }
                for item in plan
            ],
        }
    else:
        report = asyncio.run(build_index(args, config, plan))
    args.report.parent.mkdir(parents=True, exist_ok=True)
    args.report.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    summary = {
        key: value
        for key, value in report.items()
        if key not in {"files", "smoke_queries"}
    }
    print(json.dumps(summary, ensure_ascii=False, indent=2))
    print(f"report={args.report}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
