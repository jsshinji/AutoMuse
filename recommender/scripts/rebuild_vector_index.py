from __future__ import annotations

# ruff: noqa: E402 -- the script must add src/ before importing the package

import argparse
import asyncio
import hashlib
import json
import logging
import sys
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Any


def _bootstrap_python_path() -> None:
    repo_root = Path(__file__).resolve().parent.parent
    src_root = (repo_root / "src").resolve()
    if str(src_root) not in sys.path:
        sys.path.insert(0, str(src_root))


_bootstrap_python_path()

import chromadb
from sqlalchemy import text

from tan_recommender.infrastructure.ai.factory import create_embedding_model
from tan_recommender.infrastructure.ai.protocols import EmbeddingModel
from tan_recommender.infrastructure.db import get_engine
from tan_recommender.infrastructure.settings import RecommenderCoreSettings, get_settings


logger = logging.getLogger("rebuild_vector_index")


@dataclass(slots=True)
class RebuildResult:
    collection_name: str
    embedding_model: str
    embedding_model_version: str
    embedding_dimensions: int
    prompt_version: str
    processed: int
    failed: int
    batches: int
    collection_count: int
    stopped_reason: str


FETCH_CHUNKS_SQL = text(
    """
    SELECT
        lc.id AS chunk_id,
        lc.chunk_text,
        l.id AS lyrics_id,
        l.song_id,
        (
            SELECT t.spotify_track_id
            FROM music.tracks t
            WHERE t.song_id = l.song_id
            ORDER BY t.updated_at DESC
            LIMIT 1
        ) AS spotify_track_id
    FROM music.lyrics_chunks lc
    JOIN music.lyrics l ON l.id = lc.lyrics_id
    WHERE lc.id > :after_chunk_id
      AND COALESCE(BTRIM(lc.chunk_text), '') <> ''
    ORDER BY lc.id
    LIMIT :batch_size
    """
)


RESUME_CURSOR_SQL = text(
    """
    SELECT COALESCE(MAX(chunk_id), 0)
    FROM music.embeddings
    WHERE vector_store = 'chroma'
      AND vector_namespace = :vector_namespace
      AND model_name = :model_name
      AND model_version = :model_version
      AND prompt_version = :prompt_version
      AND status = 'upserted'
      AND metadata->>'collection_name' = :collection_name
    """
)


UPSERT_SUCCESS_SQL = text(
    """
    INSERT INTO music.embeddings (
        chunk_id,
        vector_store,
        vector_namespace,
        vector_id,
        model_name,
        model_version,
        prompt_version,
        dimensions,
        purpose,
        status,
        metadata,
        created_at,
        updated_at
    ) VALUES (
        :chunk_id,
        'chroma',
        :vector_namespace,
        :vector_id,
        :model_name,
        :model_version,
        :prompt_version,
        :dimensions,
        'lyrics_semantic',
        'upserted',
        CAST(:metadata AS JSONB),
        NOW(),
        NOW()
    )
    ON CONFLICT (chunk_id, model_name, model_version, prompt_version)
    DO UPDATE SET
        vector_store = EXCLUDED.vector_store,
        vector_namespace = EXCLUDED.vector_namespace,
        vector_id = EXCLUDED.vector_id,
        dimensions = EXCLUDED.dimensions,
        purpose = EXCLUDED.purpose,
        status = 'upserted',
        metadata = EXCLUDED.metadata,
        updated_at = NOW()
    """
)


UPSERT_FAILED_SQL = text(
    """
    INSERT INTO music.embeddings (
        chunk_id,
        vector_store,
        vector_namespace,
        vector_id,
        model_name,
        model_version,
        prompt_version,
        dimensions,
        purpose,
        status,
        metadata,
        created_at,
        updated_at
    ) VALUES (
        :chunk_id,
        'chroma',
        :vector_namespace,
        :vector_id,
        :model_name,
        :model_version,
        :prompt_version,
        :dimensions,
        'lyrics_semantic',
        'failed',
        CAST(:metadata AS JSONB),
        NOW(),
        NOW()
    )
    ON CONFLICT (chunk_id, model_name, model_version, prompt_version)
    DO UPDATE SET
        vector_store = EXCLUDED.vector_store,
        vector_namespace = EXCLUDED.vector_namespace,
        vector_id = EXCLUDED.vector_id,
        dimensions = EXCLUDED.dimensions,
        status = 'failed',
        metadata = EXCLUDED.metadata,
        updated_at = NOW()
    """
)


def _make_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="Rebuild one model-specific lyrics collection in Chroma."
    )
    parser.add_argument("--batch-size", type=int, default=None)
    parser.add_argument(
        "--max-batches",
        type=int,
        default=0,
        help="Stop after this many batches; 0 processes all rows.",
    )
    parser.add_argument(
        "--resume",
        action="store_true",
        help="Resume a partially built collection using music.embeddings metadata.",
    )
    parser.add_argument("--log-level", default="INFO")
    return parser


def _validate_args(args: argparse.Namespace, settings: RecommenderCoreSettings) -> int:
    batch_size = args.batch_size or settings.embedding_batch_size
    if batch_size < 1:
        raise ValueError("batch size must be at least 1")
    if args.max_batches < 0:
        raise ValueError("max batches cannot be negative")
    if not (settings.chroma_host or "").strip():
        raise ValueError("CHROMA_HOST is required by the rebuild command")
    if not (settings.chroma_collection or settings.chroma_collection_name or "").strip():
        raise ValueError("CHROMA_COLLECTION is required by the rebuild command")
    return batch_size


def _vector_id(
    *,
    collection_name: str,
    namespace: str,
    chunk_id: int,
    model_name: str,
    model_version: str,
    prompt_version: str,
) -> str:
    raw = "|".join(
        [
            "chroma",
            collection_name,
            namespace,
            str(chunk_id),
            model_name,
            model_version,
            prompt_version,
        ]
    )
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()


async def _fetch_rows(after_chunk_id: int, batch_size: int) -> list[dict[str, Any]]:
    async with get_engine().connect() as conn:
        result = await conn.execute(
            FETCH_CHUNKS_SQL,
            {"after_chunk_id": after_chunk_id, "batch_size": batch_size},
        )
        return [dict(row._mapping) for row in result.fetchall()]


async def _load_resume_cursor(
    settings: RecommenderCoreSettings,
    collection_name: str,
) -> int:
    async with get_engine().connect() as conn:
        result = await conn.execute(
            RESUME_CURSOR_SQL,
            {
                "vector_namespace": settings.chroma_namespace or "",
                "model_name": settings.effective_embedding_model,
                "model_version": settings.embedding_model_version,
                "prompt_version": settings.embedding_prompt_version,
                "collection_name": collection_name,
            },
        )
        return int(result.scalar_one_or_none() or 0)


def _row_metadata(
    *,
    row: dict[str, Any],
    settings: RecommenderCoreSettings,
    collection_name: str,
) -> dict[str, Any]:
    return {
        "song_id": int(row["song_id"]),
        "lyrics_id": int(row["lyrics_id"]),
        "chunk_id": int(row["chunk_id"]),
        "spotify_track_id": str(row.get("spotify_track_id") or ""),
        "embedding_provider": settings.embedding_provider,
        "embedding_model": settings.effective_embedding_model,
        "embedding_model_version": settings.embedding_model_version,
        "prompt_version": settings.embedding_prompt_version,
        "vector_namespace": settings.chroma_namespace or "",
        "collection_name": collection_name,
    }


async def _record_rows(
    *,
    sql: Any,
    rows: list[dict[str, Any]],
    settings: RecommenderCoreSettings,
    collection_name: str,
    dimensions: int,
    error: str | None = None,
) -> None:
    params: list[dict[str, Any]] = []
    namespace = settings.chroma_namespace or ""
    for row in rows:
        metadata = _row_metadata(
            row=row,
            settings=settings,
            collection_name=collection_name,
        )
        if error:
            metadata["error"] = error[:2000]
        params.append(
            {
                "chunk_id": int(row["chunk_id"]),
                "vector_namespace": namespace,
                "vector_id": _vector_id(
                    collection_name=collection_name,
                    namespace=namespace,
                    chunk_id=int(row["chunk_id"]),
                    model_name=settings.effective_embedding_model,
                    model_version=settings.embedding_model_version,
                    prompt_version=settings.embedding_prompt_version,
                ),
                "model_name": settings.effective_embedding_model,
                "model_version": settings.embedding_model_version,
                "prompt_version": settings.embedding_prompt_version,
                "dimensions": dimensions,
                "metadata": json.dumps(metadata, ensure_ascii=False),
            }
        )
    async with get_engine().begin() as conn:
        await conn.execute(sql, params)


def _open_collection(
    *,
    settings: RecommenderCoreSettings,
    collection_name: str,
    dimensions: int,
) -> Any:
    client = chromadb.HttpClient(
        host=(settings.chroma_host or "").strip(),
        port=int(settings.chroma_port or 8000),
    )
    expected_metadata: dict[str, str | int] = {
        "hnsw:space": "cosine",
        "embedding_provider": settings.embedding_provider,
        "embedding_model": settings.effective_embedding_model,
        "embedding_model_version": settings.embedding_model_version,
        "embedding_dimensions": dimensions,
        "prompt_version": settings.embedding_prompt_version,
    }
    collection = client.get_or_create_collection(
        name=collection_name,
        metadata=expected_metadata,
    )
    actual = collection.metadata if isinstance(collection.metadata, dict) else {}
    mismatches = [
        f"{key}={actual.get(key)!r} (expected {value!r})"
        for key, value in expected_metadata.items()
        if actual.get(key) != value
    ]
    if mismatches:
        raise RuntimeError("collection metadata mismatch: " + ", ".join(mismatches))
    return collection


async def rebuild(args: argparse.Namespace) -> RebuildResult:
    settings = get_settings()
    batch_size = _validate_args(args, settings)
    embedder: EmbeddingModel = create_embedding_model(settings)
    collection_name = (
        settings.chroma_collection or settings.chroma_collection_name or ""
    ).strip()

    probe = await embedder.embed("dimension probe for semantic music retrieval")
    dimensions = len(probe)
    if not dimensions:
        raise RuntimeError("embedding dimension probe returned an empty vector")
    if settings.embedding_dimensions is not None and dimensions != settings.embedding_dimensions:
        raise RuntimeError(
            f"embedding dimension probe mismatch: {dimensions} vs "
            f"{settings.embedding_dimensions}"
        )

    collection = _open_collection(
        settings=settings,
        collection_name=collection_name,
        dimensions=dimensions,
    )
    existing_count = int(collection.count())
    if existing_count and not args.resume:
        raise RuntimeError(
            f"collection {collection_name!r} already contains {existing_count} vectors; "
            "choose a new collection or pass --resume"
        )

    cursor = await _load_resume_cursor(settings, collection_name) if args.resume else 0
    processed = 0
    failed = 0
    batches = 0
    stopped_reason = "no_candidates"

    while True:
        if args.max_batches and batches >= args.max_batches:
            stopped_reason = "max_batches_reached"
            break
        rows = await _fetch_rows(cursor, batch_size)
        if not rows:
            stopped_reason = "no_candidates"
            break

        documents = [str(row["chunk_text"]) for row in rows]
        try:
            vectors = await embedder.embed_many(documents)
            if any(len(vector) != dimensions for vector in vectors):
                raise RuntimeError("embedding dimensions changed within one rebuild")

            namespace = settings.chroma_namespace or ""
            ids = [
                _vector_id(
                    collection_name=collection_name,
                    namespace=namespace,
                    chunk_id=int(row["chunk_id"]),
                    model_name=settings.effective_embedding_model,
                    model_version=settings.embedding_model_version,
                    prompt_version=settings.embedding_prompt_version,
                )
                for row in rows
            ]
            metadatas = [
                _row_metadata(
                    row=row,
                    settings=settings,
                    collection_name=collection_name,
                )
                for row in rows
            ]
            collection.upsert(
                ids=ids,
                embeddings=vectors,
                documents=documents,
                metadatas=metadatas,
            )
            await _record_rows(
                sql=UPSERT_SUCCESS_SQL,
                rows=rows,
                settings=settings,
                collection_name=collection_name,
                dimensions=dimensions,
            )
        except Exception as exc:
            failed += len(rows)
            await _record_rows(
                sql=UPSERT_FAILED_SQL,
                rows=rows,
                settings=settings,
                collection_name=collection_name,
                dimensions=dimensions,
                error=str(exc),
            )
            stopped_reason = f"failed:{type(exc).__name__}"
            logger.exception("vector rebuild batch failed after chunk %s", cursor)
            break

        processed += len(rows)
        batches += 1
        cursor = int(rows[-1]["chunk_id"])
        logger.info(
            "vector rebuild batch=%s processed=%s total=%s cursor=%s",
            batches,
            len(rows),
            processed,
            cursor,
        )

    return RebuildResult(
        collection_name=collection_name,
        embedding_model=settings.effective_embedding_model,
        embedding_model_version=settings.embedding_model_version,
        embedding_dimensions=dimensions,
        prompt_version=settings.embedding_prompt_version,
        processed=processed,
        failed=failed,
        batches=batches,
        collection_count=int(collection.count()),
        stopped_reason=stopped_reason,
    )


def main() -> int:
    parser = _make_parser()
    args = parser.parse_args()
    logging.basicConfig(
        level=getattr(logging, str(args.log_level).upper(), logging.INFO),
        format="%(asctime)s %(levelname)s %(name)s - %(message)s",
    )
    try:
        result = asyncio.run(rebuild(args))
    except KeyboardInterrupt:
        return 130
    except Exception as exc:
        logger.exception("vector rebuild failed: %s", exc)
        return 1
    print(json.dumps(asdict(result), ensure_ascii=False, indent=2))
    return 1 if result.failed else 0


if __name__ == "__main__":
    raise SystemExit(main())
