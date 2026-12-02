from __future__ import annotations

from datetime import datetime, timezone
from typing import Any

from fastapi import HTTPException
from sqlalchemy import text

from tan_recommender.infrastructure.db import get_engine

from tan_recommender.app.schemas.db_viewer_models import (
    DbViewerChromaRecordsResponse,
    DbViewerTableInfo,
    DbViewerTableRowsResponse,
    DbViewerTablesResponse,
)
from tan_recommender.infrastructure.vector_store.chroma_store import ChromaTrackVectorStore


_ALLOWED_TABLES: dict[str, str] = {
    "music_track_catalog": "updated_at DESC NULLS LAST, track_id ASC",
    "music_track_feature": "updated_at DESC NULLS LAST, track_id ASC",
    "music_user_track_event": "event_at DESC NULLS LAST, id DESC",
    "music_user_track_score": "updated_at DESC NULLS LAST, driver_id ASC, track_id ASC",
    "music_recommendation_feedback": "received_at DESC NULLS LAST, id DESC",
    "music_spotify_token": "updated_at DESC NULLS LAST, driver_id ASC",
}

# The viewer has no authentication, so credentials never leave the service.
# Rows keep the column with a placeholder, so whether a token exists stays visible.
_SECRET_COLUMNS: dict[str, frozenset[str]] = {
    "music_spotify_token": frozenset({"access_token", "refresh_token"}),
}
REDACTED = "***redacted***"


def _redact_row(table_name: str, row: dict[str, Any]) -> dict[str, Any]:
    secrets = _SECRET_COLUMNS.get(table_name)
    if not secrets:
        return row
    return {
        key: (REDACTED if key in secrets and value else value)
        for key, value in row.items()
    }


def _safe_limit(limit: int, *, max_value: int = 500, default: int = 100) -> int:
    value = int(limit or default)
    return max(1, min(max_value, value))


def _safe_offset(offset: int) -> int:
    return max(0, int(offset or 0))


class DbViewerService:
    def __init__(self) -> None:
        self._vector_store = ChromaTrackVectorStore()

    async def list_tables(self) -> DbViewerTablesResponse:
        rows: list[DbViewerTableInfo] = []
        for table_name in _ALLOWED_TABLES:
            count = await self._count_rows(table_name)
            rows.append(DbViewerTableInfo(table_name=table_name, row_count=count))
        return DbViewerTablesResponse(
            generated_at_utc=datetime.now(timezone.utc),
            tables=rows,
        )

    async def list_table_rows(
        self,
        *,
        table_name: str,
        limit: int,
        offset: int,
    ) -> DbViewerTableRowsResponse:
        normalized = (table_name or "").strip()
        if normalized not in _ALLOWED_TABLES:
            raise HTTPException(
                status_code=400,
                detail=f"table '{normalized}' is not allowed for debug viewer",
            )

        safe_limit = _safe_limit(limit)
        safe_offset = _safe_offset(offset)
        total_rows = await self._count_rows(normalized)
        order_expr = _ALLOWED_TABLES[normalized]

        sql = text(
            f"""
            SELECT *
            FROM {normalized}
            ORDER BY {order_expr}
            LIMIT :limit OFFSET :offset
            """
        )

        rows: list[dict[str, Any]] = []
        try:
            async with get_engine().connect() as conn:
                result = await conn.execute(
                    sql,
                    {"limit": safe_limit, "offset": safe_offset},
                )
                rows = [
                    _redact_row(normalized, dict(row._mapping))
                    for row in result.fetchall()
                ]
        except Exception as exc:
            raise HTTPException(status_code=503, detail=str(exc)) from exc

        return DbViewerTableRowsResponse(
            generated_at_utc=datetime.now(timezone.utc),
            table_name=normalized,
            limit=safe_limit,
            offset=safe_offset,
            total_rows=total_rows,
            rows=rows,
        )

    async def list_chroma_rows(
        self,
        *,
        limit: int,
        offset: int,
        include_embeddings: bool,
    ) -> DbViewerChromaRecordsResponse:
        safe_limit = _safe_limit(limit, max_value=200, default=50)
        safe_offset = _safe_offset(offset)
        include_vector = bool(include_embeddings)

        vector_data = await self._vector_store.list_tracks(
            limit=safe_limit,
            offset=safe_offset,
            include_embeddings=include_vector,
        )
        raw_rows = vector_data.get("items", [])
        rows = raw_rows if isinstance(raw_rows, list) else []

        return DbViewerChromaRecordsResponse(
            generated_at_utc=datetime.now(timezone.utc),
            limit=safe_limit,
            offset=safe_offset,
            include_embeddings=include_vector,
            available=self._vector_store.available,
            init_error=self._vector_store.init_error,
            persist_path=self._vector_store.persist_path,
            collection_name=self._vector_store.collection_name,
            total_rows=vector_data.get("total"),
            rows=rows,
        )

    async def _count_rows(self, table_name: str) -> int:
        sql = text(f"SELECT COUNT(*)::BIGINT FROM {table_name}")
        try:
            async with get_engine().connect() as conn:
                result = await conn.execute(sql)
                value = result.scalar_one_or_none()
        except Exception:
            return 0
        try:
            return int(value or 0)
        except (TypeError, ValueError):
            return 0

