"""Compare lyrics-only and hybrid recall, from saved hits or precomputed vectors.

See docs/evaluation/audio-retrieval-example.json for a sample input.
No LLM/embedding calls, writes to Chroma/Postgres, or Spotify requests are made.
"""

from __future__ import annotations

import argparse
import asyncio
from dataclasses import asdict
import json
from pathlib import Path
import sys


sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from tan_recommender.application.recommendation_v2.audio_evaluation import (  # noqa: E402
    EvaluationSample, RecallHit, evaluate,
)
from tan_recommender.infrastructure.settings import get_settings  # noqa: E402
from tan_recommender.infrastructure.vector_store.chroma_store import (  # noqa: E402
    ChromaTrackVectorStore, VectorCollectionConfig,
)


async def query_samples(payload: dict, samples: list[EvaluationSample], *, limit: int) -> None:
    settings = get_settings()
    if not settings.vector_collection_strict_validation:
        raise ValueError("VECTOR_COLLECTION_STRICT_VALIDATION=true is required for evaluation")
    if not settings.chroma_host:
        raise ValueError("query mode requires an existing Chroma HTTP server")
    configs = {
        "lyrics": VectorCollectionConfig(
            collection_name=settings.chroma_collection or settings.chroma_collection_name
            or "track_features_v1", namespace=settings.chroma_namespace or "",
            embedding_provider=settings.embedding_provider,
            embedding_model=settings.effective_embedding_model,
            embedding_model_version=settings.embedding_model_version,
            prompt_version=settings.embedding_prompt_version,
            embedding_dimensions=settings.embedding_dimensions,
        ),
        "audio": VectorCollectionConfig(
            collection_name=settings.audio_chroma_collection or "",
            namespace=settings.chroma_namespace or "",
            embedding_provider=settings.audio_embedding_provider,
            embedding_model=settings.audio_embedding_model,
            embedding_model_version=settings.audio_embedding_model_version,
            prompt_version=settings.audio_embedding_prompt_version,
            embedding_dimensions=settings.audio_embedding_dimensions,
        ),
    }
    # A same-sized vector from another model is still invalid. Require the
    # producer's identity in the input, not just a dimension check.
    expected = {branch: asdict(config) for branch, config in configs.items()}
    if payload.get("collections") != expected:
        raise ValueError("input collections/model identity must exactly match configured collections")
    for sample in samples:
        if sample.lyrics_hits or sample.audio_hits:
            raise ValueError("query mode does not accept pre-existing hits")
        for branch, config in configs.items():
            vector = getattr(sample, f"{branch}_embedding")
            if not vector or config.embedding_dimensions != len(vector):
                raise ValueError(f"{sample.context_id}: missing/wrong dimension {branch} vector")
    stores = {
        branch: ChromaTrackVectorStore(config=config, read_only=True)
        for branch, config in configs.items()
    }
    for branch, store in stores.items():
        if not store.available:
            raise RuntimeError(f"{branch} collection unavailable: {store.init_error}")
    # /decide passes max(30, candidate_limit * 10) into retrieve(), which then
    # recalls max(40, retrieval_limit * 6) chunks from EACH collection.
    query_limit = max(40, max(30, limit * 10) * 6)
    for sample in samples:
        for branch, store in stores.items():
            hits = await store.query_similar(
                embedding=getattr(sample, f"{branch}_embedding"), n_results=query_limit,
            )
            setattr(sample, f"{branch}_hits", [
                RecallHit(track_id=h.track_id, similarity=h.similarity,
                          metadata=h.metadata, document=h.document)
                for h in hits
            ])


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--input", type=Path, required=True, help="JSON evaluation dataset")
    parser.add_argument("--output", type=Path, required=True, help="JSON comparison report")
    parser.add_argument("--limit", type=int, default=10)
    parser.add_argument("--audio-weight", type=float, default=0.5)
    parser.add_argument("--query-vectors", action="store_true", help="Query existing collections")
    parser.add_argument("--capture", type=Path, help="Save queried hits for later offline replay")
    args = parser.parse_args()
    try:
        if args.limit < 1 or not 0 <= args.audio_weight <= 1:
            raise ValueError("limit must be positive and audio-weight must be in [0, 1]")
        if args.capture and not args.query_vectors:
            raise ValueError("--capture requires --query-vectors")
        paths = [args.input.resolve(), args.output.resolve()]
        if args.capture:
            paths.append(args.capture.resolve())
        if len(paths) != len(set(paths)):
            raise ValueError("input, output and capture must be different files")
        payload = json.loads(args.input.read_text(encoding="utf-8-sig"))
        samples = [EvaluationSample.model_validate(row) for row in payload["samples"]]
        # Validate empty/duplicate samples before any network access.
        evaluate(samples, limit=args.limit, audio_weight=args.audio_weight)
        if args.query_vectors:
            asyncio.run(query_samples(payload, samples, limit=args.limit))
        report = evaluate(samples, limit=args.limit, audio_weight=args.audio_weight)
        report["collections"] = payload.get("collections")
        report["source"] = "chroma_query_vectors" if args.query_vectors else "saved_hits"
        report["dataset_label"] = payload.get("dataset_label")
        if args.capture:
            capture = {**payload, "samples": [
                s.model_dump(exclude={"lyrics_embedding", "audio_embedding"}) for s in samples
            ]}
            args.capture.write_text(json.dumps(capture, ensure_ascii=False, indent=2), encoding="utf-8")
        args.output.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    except (OSError, ValueError, KeyError, TypeError, RuntimeError) as exc:
        parser.exit(2, f"evaluation failed: {exc}\n")
    print(f"Compared {len(samples)} contexts; report: {args.output}")


if __name__ == "__main__":
    main()
