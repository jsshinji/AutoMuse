"""PostgreSQL build ledger: which clip of each track is already in the index."""

from __future__ import annotations

import json
import re
from dataclasses import dataclass
from typing import Any

from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncEngine

_IDENTIFIER = re.compile(r"^[A-Za-z_][A-Za-z0-9_]*$")


@dataclass(frozen=True, slots=True)
class LedgerEntry:
    spotify_track_id: str
    clip_path: str
    clip_sha256: str
    vector_namespace: str
    vector_id: str
    collection_name: str
    model_name: str
    model_version: str
    dimensions: int
    metadata: dict[str, Any]


def quoted_identifier(value: str) -> str:
    if not _IDENTIFIER.fullmatch(value):
        raise ValueError(f"invalid PostgreSQL identifier: {value!r}")
    return f'"{value}"'


async def ensure_ledger(engine: AsyncEngine, schema: str) -> None:
    name = quoted_identifier(schema)
    async with engine.begin() as connection:
        await connection.execute(text(f"CREATE SCHEMA IF NOT EXISTS {name}"))
        await connection.execute(
            text(
                f"""
                CREATE TABLE IF NOT EXISTS {name}.audio_embeddings (
                  id BIGSERIAL PRIMARY KEY,
                  spotify_track_id TEXT NOT NULL,
                  clip_path TEXT NOT NULL,
                  clip_sha256 CHAR(64) NOT NULL,
                  vector_store TEXT NOT NULL DEFAULT 'chroma',
                  vector_namespace TEXT NOT NULL DEFAULT '',
                  vector_id TEXT NOT NULL,
                  collection_name TEXT NOT NULL,
                  model_name TEXT NOT NULL,
                  model_version TEXT NOT NULL DEFAULT '',
                  dimensions INTEGER NOT NULL CHECK (dimensions > 0),
                  status TEXT NOT NULL DEFAULT 'created',
                  metadata JSONB NOT NULL DEFAULT '{{}}'::jsonb,
                  created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
                  updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
                  UNIQUE (vector_store, vector_namespace, vector_id),
                  UNIQUE (spotify_track_id, model_name, model_version)
                )
                """
            )
        )


async def load_upserted(
    engine: AsyncEngine,
    schema: str,
    *,
    collection_name: str,
    model_name: str,
    model_version: str,
) -> dict[str, dict[str, str]]:
    name = quoted_identifier(schema)
    async with engine.connect() as connection:
        result = await connection.execute(
            text(
                f"""
                SELECT spotify_track_id, clip_sha256, vector_id
                FROM {name}.audio_embeddings
                WHERE collection_name = :collection_name
                  AND model_name = :model_name
                  AND model_version = :model_version
                  AND status = 'upserted'
                """
            ),
            {
                "collection_name": collection_name,
                "model_name": model_name,
                "model_version": model_version,
            },
        )
        return {
            str(row.spotify_track_id): {
                "clip_sha256": str(row.clip_sha256),
                "vector_id": str(row.vector_id),
            }
            for row in result
        }


async def mark_upserted(engine: AsyncEngine, schema: str, entries: list[LedgerEntry]) -> None:
    if not entries:
        return
    name = quoted_identifier(schema)
    parameters = [
        {
            "spotify_track_id": entry.spotify_track_id,
            "clip_path": entry.clip_path,
            "clip_sha256": entry.clip_sha256,
            "vector_namespace": entry.vector_namespace,
            "vector_id": entry.vector_id,
            "collection_name": entry.collection_name,
            "model_name": entry.model_name,
            "model_version": entry.model_version,
            "dimensions": entry.dimensions,
            "metadata": json.dumps(entry.metadata, ensure_ascii=False),
        }
        for entry in entries
    ]
    async with engine.begin() as connection:
        await connection.execute(
            text(
                f"""
                INSERT INTO {name}.audio_embeddings (
                  spotify_track_id, clip_path, clip_sha256, vector_store,
                  vector_namespace, vector_id, collection_name, model_name,
                  model_version, dimensions, status, metadata, created_at, updated_at
                ) VALUES (
                  :spotify_track_id, :clip_path, :clip_sha256, 'chroma',
                  :vector_namespace, :vector_id, :collection_name, :model_name,
                  :model_version, :dimensions, 'upserted', CAST(:metadata AS JSONB), NOW(), NOW()
                )
                ON CONFLICT (spotify_track_id, model_name, model_version)
                DO UPDATE SET
                  clip_path = EXCLUDED.clip_path,
                  clip_sha256 = EXCLUDED.clip_sha256,
                  vector_store = EXCLUDED.vector_store,
                  vector_namespace = EXCLUDED.vector_namespace,
                  vector_id = EXCLUDED.vector_id,
                  collection_name = EXCLUDED.collection_name,
                  dimensions = EXCLUDED.dimensions,
                  status = 'upserted',
                  metadata = EXCLUDED.metadata,
                  updated_at = NOW()
                """
            ),
            parameters,
        )
