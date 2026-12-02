from __future__ import annotations

import argparse
import hashlib
import json
import logging
import os
from dataclasses import asdict, dataclass
from types import SimpleNamespace
from typing import Any

import chromadb
import psycopg
from dotenv import load_dotenv
from openai import OpenAI


LOGGER = logging.getLogger("sync_chroma_embeddings")


@dataclass(frozen=True)
class Settings:
    pg_dsn: str
    chroma_host: str
    chroma_port: int
    chroma_collection: str
    chroma_namespace: str
    vector_store: str
    embedding_provider: str
    embedding_base_url: str
    embedding_api_key: str
    embedding_model: str
    embedding_model_version: str
    embedding_prompt_version: str
    embedding_dimensions: int | None
    embedding_timeout_seconds: float
    vector_collection_strict_validation: bool
    purpose: str
    batch_size: int
    max_batches: int


@dataclass(frozen=True)
class SyncResult:
    processed_total: int
    batches_completed: int
    stopped_reason: str
    collection_name: str
    namespace: str
    vector_store: str
    embedding_provider: str
    embedding_model: str
    embedding_model_version: str
    embedding_dimensions: int


@dataclass(frozen=True)
class ChromaPreviewResult:
    limit: int
    collection_name: str
    namespace: str
    count: int
    rows: list[dict[str, Any]]


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description=(
            "Pull lyrics chunks from Postgres, embed with an OpenAI-compatible "
            "provider such as Ollama, and upsert to Chroma."
        )
    )
    parser.add_argument("--batch-size", type=int, default=None)
    parser.add_argument("--max-batches", type=int, default=None)
    parser.add_argument("--log-level", default=os.getenv("LOG_LEVEL", "INFO"))
    return parser.parse_args()


def _env_first(*names: str, default: str = "") -> str:
    for name in names:
        value = os.getenv(name)
        if value is not None and value.strip():
            return value.strip()
    return default


def _optional_positive_int(*names: str) -> int | None:
    raw = _env_first(*names)
    if not raw:
        return None
    value = int(raw)
    if value < 1:
        raise ValueError(f"{names[0]} must be at least 1")
    return value


def _env_bool(name: str, default: bool) -> bool:
    raw = os.getenv(name)
    if raw is None:
        return default
    normalized = raw.strip().lower()
    if normalized in {"1", "true", "yes", "on"}:
        return True
    if normalized in {"0", "false", "no", "off"}:
        return False
    raise ValueError(f"{name} must be true or false")


def load_settings(args: argparse.Namespace) -> Settings:
    dotenv_file = os.getenv("DOTENV_FILE", ".env")
    load_dotenv(dotenv_path=dotenv_file)
    pg_dsn = os.getenv("PG_DSN", "").strip()
    if not pg_dsn:
        raise ValueError("Missing PG_DSN")
    configured_provider = _env_first("EMBEDDING_PROVIDER")
    provider = configured_provider.lower() if configured_provider else (
        "openai" if _env_first("OPENAI_API_KEY") else "openai_compatible"
    )
    if provider not in {"openai", "openai_compatible", "ollama"}:
        raise ValueError(f"Unsupported EMBEDDING_PROVIDER: {provider}")
    base_url = _env_first(
        "EMBEDDING_BASE_URL",
        "OPENAI_BASE_URL",
        default=(
            "https://api.openai.com/v1"
            if provider == "openai"
            else "http://127.0.0.1:11434/v1"
        ),
    )
    api_key = _env_first("EMBEDDING_API_KEY", "OPENAI_API_KEY")
    if provider == "openai" and not api_key:
        raise ValueError("Missing EMBEDDING_API_KEY or OPENAI_API_KEY")
    if not api_key:
        api_key = "ollama"

    configured_batch_size = int(_env_first("EMBEDDING_BATCH_SIZE", "EMBED_BATCH_SIZE", default="4"))
    configured_max_batches = int(os.getenv("EMBED_MAX_BATCHES", "50"))
    batch_size = args.batch_size if args.batch_size is not None else configured_batch_size
    max_batches = args.max_batches if args.max_batches is not None else configured_max_batches

    return Settings(
        pg_dsn=pg_dsn,
        chroma_host=os.getenv("CHROMA_HOST", "127.0.0.1"),
        chroma_port=int(os.getenv("CHROMA_PORT", "8000")),
        chroma_collection=os.getenv(
            "CHROMA_COLLECTION",
            "music_lyrics_qwen3_embedding_4b_local_v1_lyrics_v1",
        ),
        chroma_namespace=os.getenv("CHROMA_NAMESPACE", "default"),
        vector_store=os.getenv("VECTOR_STORE", "chroma"),
        embedding_provider=provider,
        embedding_base_url=base_url,
        embedding_api_key=api_key,
        embedding_model=_env_first(
            "EMBEDDING_MODEL",
            "OPENAI_EMBED_MODEL",
            default="qwen3-embedding:4b",
        ),
        embedding_model_version=_env_first(
            "EMBEDDING_MODEL_VERSION",
            "OPENAI_EMBED_MODEL_VERSION",
            default="local-v1",
        ),
        embedding_prompt_version=_env_first(
            "EMBEDDING_PROMPT_VERSION",
            "OPENAI_EMBED_PROMPT_VERSION",
            default="lyrics-v1",
        ),
        embedding_dimensions=_optional_positive_int(
            "EMBEDDING_DIMENSIONS",
            "OPENAI_EMBED_DIMENSIONS",
        ),
        embedding_timeout_seconds=float(
            _env_first("EMBEDDING_TIMEOUT_SECONDS", default="120")
        ),
        vector_collection_strict_validation=_env_bool(
            "VECTOR_COLLECTION_STRICT_VALIDATION",
            True,
        ),
        purpose=os.getenv("EMBED_PURPOSE", "lyrics_semantic"),
        batch_size=max(batch_size, 1),
        max_batches=max(max_batches, 1),
    )


def load_settings_for_runtime(
    batch_size: int | None = None,
    max_batches: int | None = None,
) -> Settings:
    args = SimpleNamespace(batch_size=batch_size, max_batches=max_batches)
    return load_settings(args)


FETCH_SQL = """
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
LEFT JOIN music.embeddings e
  ON e.chunk_id = lc.id
  AND e.vector_store = %(vector_store)s
  AND e.vector_namespace = %(vector_namespace)s
  AND e.model_name = %(model_name)s
  AND e.model_version = %(model_version)s
  AND e.prompt_version = %(prompt_version)s
  AND e.metadata->>'collection_name' = %(collection_name)s
WHERE
  COALESCE(BTRIM(lc.chunk_text), '') <> ''
  AND (
    e.id IS NULL
    OR e.status IN ('created', 'failed')
  )
ORDER BY lc.id
LIMIT %(batch_size)s;
"""


UPSERT_SUCCESS_SQL = """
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
)
VALUES (
  %(chunk_id)s,
  %(vector_store)s,
  %(vector_namespace)s,
  %(vector_id)s,
  %(model_name)s,
  %(model_version)s,
  %(prompt_version)s,
  %(dimensions)s,
  %(purpose)s,
  'upserted',
  %(metadata)s::jsonb,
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
  updated_at = NOW();
"""


UPSERT_FAILED_SQL = """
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
)
VALUES (
  %(chunk_id)s,
  %(vector_store)s,
  %(vector_namespace)s,
  %(vector_id)s,
  %(model_name)s,
  %(model_version)s,
  %(prompt_version)s,
  %(dimensions)s,
  %(purpose)s,
  'failed',
  %(metadata)s::jsonb,
  NOW(),
  NOW()
)
ON CONFLICT (chunk_id, model_name, model_version, prompt_version)
DO UPDATE SET
  status = 'failed',
  metadata = EXCLUDED.metadata,
  updated_at = NOW();
"""


def build_vector_id(
    chunk_id: int,
    vector_store: str,
    collection_name: str,
    namespace: str,
    model_name: str,
    model_version: str,
    prompt_version: str,
) -> str:
    raw = "|".join(
        [
            vector_store,
            collection_name,
            namespace,
            str(chunk_id),
            model_name,
            model_version,
            prompt_version,
        ]
    )
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()


def fetch_candidates(conn: psycopg.Connection[Any], settings: Settings) -> list[dict[str, Any]]:
    with conn.cursor() as cur:
        cur.execute(
            FETCH_SQL,
            {
                "vector_store": settings.vector_store,
                "vector_namespace": settings.chroma_namespace,
                "model_name": settings.embedding_model,
                "model_version": settings.embedding_model_version,
                "prompt_version": settings.embedding_prompt_version,
                "collection_name": settings.chroma_collection,
                "batch_size": settings.batch_size,
            },
        )
        columns = [d.name for d in cur.description]
        return [dict(zip(columns, row)) for row in cur.fetchall()]


def create_embedding_client(settings: Settings) -> OpenAI:
    return OpenAI(
        api_key=settings.embedding_api_key,
        base_url=settings.embedding_base_url,
        timeout=settings.embedding_timeout_seconds,
    )


def embed_texts(
    embedding_client: OpenAI,
    settings: Settings,
    texts: list[str],
) -> list[list[float]]:
    params: dict[str, Any] = {"model": settings.embedding_model, "input": texts}
    if settings.embedding_dimensions:
        params["dimensions"] = settings.embedding_dimensions
    response = embedding_client.embeddings.create(**params)
    ordered = sorted(response.data, key=lambda item: int(getattr(item, "index", 0)))
    vectors = [[float(value) for value in item.embedding] for item in ordered]
    if len(vectors) != len(texts):
        raise RuntimeError(f"Embedding count mismatch: {len(vectors)} vs {len(texts)}")
    if settings.embedding_dimensions is not None:
        invalid = [len(vector) for vector in vectors if len(vector) != settings.embedding_dimensions]
        if invalid:
            raise RuntimeError(
                "Embedding dimension mismatch: "
                f"received {invalid[0]}, expected {settings.embedding_dimensions}"
            )
    return vectors


def probe_embedding_dimensions(
    embedding_client: OpenAI,
    settings: Settings,
) -> int:
    vectors = embed_texts(
        embedding_client,
        settings,
        ["dimension probe for semantic music retrieval"],
    )
    dimensions = len(vectors[0])
    if dimensions < 1:
        raise RuntimeError("Embedding dimension probe returned an empty vector")
    return dimensions


def build_row_metadata(
    row: dict[str, Any],
    settings: Settings,
) -> dict[str, Any]:
    return {
        "song_id": int(row["song_id"]),
        "lyrics_id": int(row["lyrics_id"]),
        "chunk_id": int(row["chunk_id"]),
        "spotify_track_id": str(row.get("spotify_track_id") or ""),
        "embedding_provider": settings.embedding_provider,
        "embedding_model": settings.embedding_model,
        "embedding_model_version": settings.embedding_model_version,
        "prompt_version": settings.embedding_prompt_version,
        "vector_namespace": settings.chroma_namespace,
        "collection_name": settings.chroma_collection,
    }


def upsert_success_rows(
    conn: psycopg.Connection[Any],
    settings: Settings,
    rows: list[dict[str, Any]],
    vectors: list[list[float]],
) -> None:
    with conn.cursor() as cur:
        for row, vector in zip(rows, vectors):
            vector_id = build_vector_id(
                row["chunk_id"],
                settings.vector_store,
                settings.chroma_collection,
                settings.chroma_namespace,
                settings.embedding_model,
                settings.embedding_model_version,
                settings.embedding_prompt_version,
            )
            metadata = build_row_metadata(row, settings)
            cur.execute(
                UPSERT_SUCCESS_SQL,
                {
                    "chunk_id": row["chunk_id"],
                    "vector_store": settings.vector_store,
                    "vector_namespace": settings.chroma_namespace,
                    "vector_id": vector_id,
                    "model_name": settings.embedding_model,
                    "model_version": settings.embedding_model_version,
                    "prompt_version": settings.embedding_prompt_version,
                    "dimensions": len(vector),
                    "purpose": settings.purpose,
                    "metadata": json.dumps(metadata, ensure_ascii=True),
                },
            )
    conn.commit()


def mark_failed_rows(
    conn: psycopg.Connection[Any],
    settings: Settings,
    rows: list[dict[str, Any]],
    error: str,
    dimensions: int,
) -> None:
    with conn.cursor() as cur:
        for row in rows:
            vector_id = build_vector_id(
                row["chunk_id"],
                settings.vector_store,
                settings.chroma_collection,
                settings.chroma_namespace,
                settings.embedding_model,
                settings.embedding_model_version,
                settings.embedding_prompt_version,
            )
            metadata = build_row_metadata(row, settings)
            metadata["error"] = error[:2000]
            cur.execute(
                UPSERT_FAILED_SQL,
                {
                    "chunk_id": row["chunk_id"],
                    "vector_store": settings.vector_store,
                    "vector_namespace": settings.chroma_namespace,
                    "vector_id": vector_id,
                    "model_name": settings.embedding_model,
                    "model_version": settings.embedding_model_version,
                    "prompt_version": settings.embedding_prompt_version,
                    "dimensions": dimensions,
                    "purpose": settings.purpose,
                    "metadata": json.dumps(metadata, ensure_ascii=True),
                },
            )
    conn.commit()


def run_once(
    conn: psycopg.Connection[Any],
    embedding_client: OpenAI,
    chroma_collection: Any,
    settings: Settings,
    dimensions: int,
) -> int:
    rows = fetch_candidates(conn, settings)
    if not rows:
        return 0

    try:
        texts = [row["chunk_text"] for row in rows]
        vectors = embed_texts(embedding_client, settings, texts)
        invalid = [len(vector) for vector in vectors if len(vector) != dimensions]
        if invalid:
            raise RuntimeError(
                f"Embedding dimensions changed within one build: {invalid[0]} vs {dimensions}"
            )

        ids: list[str] = []
        metadatas: list[dict[str, Any]] = []
        documents: list[str] = []
        for row in rows:
            vector_id = build_vector_id(
                row["chunk_id"],
                settings.vector_store,
                settings.chroma_collection,
                settings.chroma_namespace,
                settings.embedding_model,
                settings.embedding_model_version,
                settings.embedding_prompt_version,
            )
            ids.append(vector_id)
            documents.append(row["chunk_text"])
            metadatas.append(build_row_metadata(row, settings))

        chroma_collection.upsert(
            ids=ids,
            embeddings=vectors,
            documents=documents,
            metadatas=metadatas,
        )
        upsert_success_rows(conn, settings, rows, vectors)
    except Exception as exc:  # noqa: BLE001
        conn.rollback()
        mark_failed_rows(conn, settings, rows, str(exc), dimensions)
        raise

    return len(rows)


def expected_collection_metadata(
    settings: Settings,
    dimensions: int | None,
) -> dict[str, str | int]:
    metadata: dict[str, str | int] = {
        "hnsw:space": "cosine",
        "embedding_provider": settings.embedding_provider,
        "embedding_model": settings.embedding_model,
        "embedding_model_version": settings.embedding_model_version,
        "prompt_version": settings.embedding_prompt_version,
    }
    if dimensions is not None:
        metadata["embedding_dimensions"] = dimensions
    return metadata


def validate_collection_metadata(
    collection: Any,
    settings: Settings,
    dimensions: int | None,
) -> None:
    if not settings.vector_collection_strict_validation:
        return
    raw_metadata = getattr(collection, "metadata", None)
    actual = raw_metadata if isinstance(raw_metadata, dict) else {}
    expected = expected_collection_metadata(settings, dimensions)
    mismatches = [
        f"{key}={actual.get(key)!r} (expected {value!r})"
        for key, value in expected.items()
        if actual.get(key) != value
    ]
    if mismatches:
        raise RuntimeError(
            f"Chroma collection {settings.chroma_collection!r} metadata mismatch: "
            + ", ".join(mismatches)
        )


def _open_chroma_collection(
    settings: Settings,
    dimensions: int | None,
    *,
    create: bool,
) -> Any:
    chroma_client = chromadb.HttpClient(
        host=settings.chroma_host,
        port=settings.chroma_port,
    )
    if create:
        collection = chroma_client.get_or_create_collection(
            name=settings.chroma_collection,
            metadata=expected_collection_metadata(settings, dimensions),
        )
    else:
        collection = chroma_client.get_collection(name=settings.chroma_collection)
    validate_collection_metadata(collection, settings, dimensions)
    return collection


def sync_embeddings(
    *,
    batch_size: int | None = None,
    max_batches: int | None = None,
) -> SyncResult:
    settings = load_settings_for_runtime(batch_size=batch_size, max_batches=max_batches)
    embedding_client = create_embedding_client(settings)
    dimensions = probe_embedding_dimensions(embedding_client, settings)
    collection = _open_chroma_collection(settings, dimensions, create=True)

    processed_total = 0
    batches_completed = 0
    stopped_reason = "no_candidates"
    with psycopg.connect(settings.pg_dsn) as conn:
        for batch_idx in range(settings.max_batches):
            try:
                count = run_once(
                    conn,
                    embedding_client,
                    collection,
                    settings,
                    dimensions,
                )
            except Exception as exc:  # noqa: BLE001
                LOGGER.exception("Batch %s failed: %s", batch_idx + 1, exc)
                stopped_reason = f"failed:{type(exc).__name__}"
                break

            if count == 0:
                stopped_reason = "no_candidates"
                break

            processed_total += count
            batches_completed += 1
            LOGGER.info(
                "Batch %s finished. processed=%s total=%s",
                batch_idx + 1,
                count,
                processed_total,
            )
        else:
            stopped_reason = "max_batches_reached"

    return SyncResult(
        processed_total=processed_total,
        batches_completed=batches_completed,
        stopped_reason=stopped_reason,
        collection_name=settings.chroma_collection,
        namespace=settings.chroma_namespace,
        vector_store=settings.vector_store,
        embedding_provider=settings.embedding_provider,
        embedding_model=settings.embedding_model,
        embedding_model_version=settings.embedding_model_version,
        embedding_dimensions=dimensions,
    )


def preview_chroma(limit: int = 25) -> ChromaPreviewResult:
    safe_limit = max(1, min(limit, 100))
    settings = load_settings_for_runtime()
    collection = _open_chroma_collection(
        settings,
        settings.embedding_dimensions,
        create=False,
    )
    payload = collection.get(
        limit=safe_limit,
        offset=0,
        include=["documents", "metadatas"],
    )
    ids = list(payload.get("ids") or [])
    documents = list(payload.get("documents") or [])
    metadatas = list(payload.get("metadatas") or [])

    rows: list[dict[str, Any]] = []
    for index, vector_id in enumerate(ids):
        rows.append(
            {
                "vector_id": vector_id,
                "document": documents[index] if index < len(documents) else None,
                "metadata": metadatas[index] if index < len(metadatas) else None,
            }
        )

    return ChromaPreviewResult(
        limit=safe_limit,
        collection_name=settings.chroma_collection,
        namespace=settings.chroma_namespace,
        count=len(rows),
        rows=rows,
    )


def main() -> None:
    args = parse_args()
    logging.basicConfig(
        level=getattr(logging, args.log_level.upper(), logging.INFO),
        format="%(asctime)s %(levelname)s %(name)s - %(message)s",
    )
    result = sync_embeddings(batch_size=args.batch_size, max_batches=args.max_batches)
    LOGGER.info("Done. result=%s", asdict(result))


if __name__ == "__main__":
    main()
