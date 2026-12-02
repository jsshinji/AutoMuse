"""The unauthenticated DB viewer never returns Spotify credentials."""

from __future__ import annotations

from typing import Any

import pytest

import tan_recommender.application.dashboard.db_viewer_service as viewer_mod
from tan_recommender.application.dashboard.db_viewer_service import (
    REDACTED,
    DbViewerService,
)


class _Row:
    def __init__(self, mapping: dict[str, Any]) -> None:
        self._mapping = mapping


class _Result:
    def __init__(self, rows: list[dict[str, Any]]) -> None:
        self._rows = rows

    def fetchall(self) -> list[_Row]:
        return [_Row(r) for r in self._rows]

    def scalar_one_or_none(self) -> int:
        return len(self._rows)


class _Conn:
    def __init__(self, rows: list[dict[str, Any]]) -> None:
        self._rows = rows

    async def __aenter__(self) -> "_Conn":
        return self

    async def __aexit__(self, *exc: object) -> None:
        return None

    async def execute(self, *_args: object, **_kwargs: object) -> _Result:
        return _Result(self._rows)


class _Engine:
    def __init__(self, rows: list[dict[str, Any]]) -> None:
        self._rows = rows

    def connect(self) -> _Conn:
        return _Conn(self._rows)


def _service(monkeypatch: pytest.MonkeyPatch, rows: list[dict[str, Any]]) -> DbViewerService:
    monkeypatch.setattr(viewer_mod, "get_engine", lambda: _Engine(rows))
    # Table reads don't touch Chroma; skip __init__ so no vector store is built.
    return DbViewerService.__new__(DbViewerService)


@pytest.mark.asyncio
async def test_spotify_token_columns_are_redacted(monkeypatch: pytest.MonkeyPatch) -> None:
    rows = [
        {
            "driver_id": "driver_001",
            "access_token": "BQD-real-access-token",
            "token_type": "Bearer",
            "scope": "streaming",
            "expires_at": None,
            "refresh_token": "AQC-real-refresh-token",
        },
        {
            "driver_id": "driver_002",
            "access_token": "BQD-other",
            "token_type": "Bearer",
            "scope": None,
            "expires_at": None,
            "refresh_token": None,
        },
    ]
    response = await _service(monkeypatch, rows).list_table_rows(
        table_name="music_spotify_token", limit=10, offset=0
    )

    first, second = response.rows
    assert first["access_token"] == REDACTED
    assert first["refresh_token"] == REDACTED
    assert first["driver_id"] == "driver_001"
    assert first["scope"] == "streaming"
    # A missing refresh token stays missing rather than looking like a stored one.
    assert second["access_token"] == REDACTED
    assert second["refresh_token"] is None
    assert "real" not in repr(response.model_dump())


@pytest.mark.asyncio
async def test_other_tables_are_returned_unchanged(monkeypatch: pytest.MonkeyPatch) -> None:
    rows = [{"track_id": "t1", "access_token": "not-a-secret-here"}]
    response = await _service(monkeypatch, rows).list_table_rows(
        table_name="music_track_catalog", limit=10, offset=0
    )

    assert response.rows == rows
