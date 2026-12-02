"""Export saved query vectors into the hybrid retrieval evaluation format."""

from __future__ import annotations

import argparse
import asyncio
from dataclasses import asdict
import json
from pathlib import Path
import sys
from typing import Any

from sqlalchemy import bindparam, text


sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from tan_recommender.application.recommendation_v2.audio_evaluation import (  # noqa: E402
    EvaluationSample,
)
from tan_recommender.infrastructure.db import get_engine  # noqa: E402
from tan_recommender.infrastructure.settings import get_settings  # noqa: E402
from tan_recommender.infrastructure.vector_store.chroma_store import (  # noqa: E402
    VectorCollectionConfig,
)


_QUERY_SQL = text(
    """
    SELECT
        context_id,
        target_effect,
        lyrics_query_embedding,
        audio_query_embedding
    FROM music_recommendation_query_snapshot
    WHERE target_effect IS NOT NULL
      AND lyrics_query_embedding IS NOT NULL
      AND audio_query_embedding IS NOT NULL
      AND vector_namespace = :vector_namespace
      AND lyrics_collection = :lyrics_collection
      AND lyrics_embedding_provider = :lyrics_embedding_provider
      AND lyrics_embedding_model = :lyrics_embedding_model
      AND lyrics_embedding_model_version = :lyrics_embedding_model_version
      AND lyrics_prompt_version = :lyrics_prompt_version
      AND lyrics_embedding_dimensions = :lyrics_embedding_dimensions
      AND audio_collection = :audio_collection
      AND audio_embedding_provider = :audio_embedding_provider
      AND audio_embedding_model = :audio_embedding_model
      AND audio_embedding_model_version = :audio_embedding_model_version
      AND audio_prompt_version = :audio_prompt_version
      AND audio_embedding_dimensions = :audio_embedding_dimensions
    ORDER BY created_at DESC
    LIMIT :limit
    """
)

_HISTORY_SQL = text(
    """
    SELECT target_effect, track_id, oriented_gain
    FROM music_track_effect_event
    WHERE oriented_gain IS NOT NULL
      AND target_effect IN :target_effects
    ORDER BY occurred_at_utc
    """
).bindparams(bindparam("target_effects", expanding=True))


def collection_configs(settings: Any) -> dict[str, VectorCollectionConfig]:
    return {
        "lyrics": VectorCollectionConfig(
            collection_name=settings.chroma_collection
            or settings.chroma_collection_name
            or "track_features_v1",
            namespace=settings.chroma_namespace or "",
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


def build_payload(
    *,
    rows: list[dict[str, Any]],
    history_rows: list[dict[str, Any]],
    configs: dict[str, VectorCollectionConfig],
    dataset_label: str,
) -> dict[str, Any]:
    gains: dict[str, dict[str, list[float]]] = {}
    for row in history_rows:
        effect = str(row["target_effect"])
        track_id = str(row["track_id"])
        gains.setdefault(effect, {}).setdefault(track_id, []).append(
            float(row["oriented_gain"])
        )

    samples = []
    for row in rows:
        lyrics = list(row["lyrics_query_embedding"])
        audio = list(row["audio_query_embedding"])
        context_id = str(row["context_id"])
        if len(lyrics) != configs["lyrics"].embedding_dimensions:
            raise ValueError(f"{context_id}: stored lyrics vector has the wrong dimension")
        if len(audio) != configs["audio"].embedding_dimensions:
            raise ValueError(f"{context_id}: stored audio vector has the wrong dimension")
        effect = str(row["target_effect"])
        sample = EvaluationSample(
            context_id=context_id,
            target_effect=effect,
            lyrics_embedding=lyrics,
            audio_embedding=audio,
            historical_gains=gains.get(effect, {}),
        )
        samples.append(sample.model_dump(exclude_none=True))

    if not samples:
        raise ValueError(
            "no complete query snapshots match the currently configured collections and models"
        )
    return {
        "dataset_label": dataset_label,
        "collections": {name: asdict(config) for name, config in configs.items()},
        "samples": samples,
    }


async def export_payload(
    *,
    limit: int,
    include_historical_gains: bool,
    dataset_label: str,
) -> dict[str, Any]:
    settings = get_settings()
    configs = collection_configs(settings)
    if not settings.vector_collection_strict_validation:
        raise ValueError("VECTOR_COLLECTION_STRICT_VALIDATION=true is required for export")
    if not configs["lyrics"].embedding_dimensions:
        raise ValueError("EMBEDDING_DIMENSIONS is required for export")

    params = {
        "vector_namespace": configs["lyrics"].namespace,
        "lyrics_collection": configs["lyrics"].collection_name,
        "lyrics_embedding_provider": configs["lyrics"].embedding_provider,
        "lyrics_embedding_model": configs["lyrics"].embedding_model,
        "lyrics_embedding_model_version": configs["lyrics"].embedding_model_version,
        "lyrics_prompt_version": configs["lyrics"].prompt_version,
        "lyrics_embedding_dimensions": configs["lyrics"].embedding_dimensions,
        "audio_collection": configs["audio"].collection_name,
        "audio_embedding_provider": configs["audio"].embedding_provider,
        "audio_embedding_model": configs["audio"].embedding_model,
        "audio_embedding_model_version": configs["audio"].embedding_model_version,
        "audio_prompt_version": configs["audio"].prompt_version,
        "audio_embedding_dimensions": configs["audio"].embedding_dimensions,
        "limit": limit,
    }
    async with get_engine().connect() as conn:
        result = await conn.execute(_QUERY_SQL, params)
        rows = [dict(row._mapping) for row in result.fetchall()]
        history_rows: list[dict[str, Any]] = []
        if include_historical_gains and rows:
            effects = sorted({str(row["target_effect"]) for row in rows})
            history_result = await conn.execute(
                _HISTORY_SQL,
                {"target_effects": effects},
            )
            history_rows = [dict(row._mapping) for row in history_result.fetchall()]

    return build_payload(
        rows=rows,
        history_rows=history_rows,
        configs=configs,
        dataset_label=dataset_label,
    )


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--limit", type=int, default=200)
    parser.add_argument("--dataset-label", default="saved-query-snapshots")
    parser.add_argument("--include-historical-gains", action="store_true")
    args = parser.parse_args()
    try:
        if args.limit < 1:
            raise ValueError("limit must be positive")
        payload = asyncio.run(
            export_payload(
                limit=args.limit,
                include_historical_gains=args.include_historical_gains,
                dataset_label=args.dataset_label,
            )
        )
        args.output.write_text(
            json.dumps(payload, ensure_ascii=False, indent=2),
            encoding="utf-8",
        )
    except (OSError, ValueError, KeyError, TypeError, RuntimeError) as exc:
        parser.exit(2, f"export failed: {exc}\n")
    print(f"Exported {len(payload['samples'])} contexts: {args.output}")


if __name__ == "__main__":
    main()
