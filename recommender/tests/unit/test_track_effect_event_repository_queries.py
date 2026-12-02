from __future__ import annotations

from typing import Any

import pytest

from tan_recommender.infrastructure.repositories import (
    track_effect_event_repository as repository_module,
)
from tan_recommender.infrastructure.repositories.track_effect_event_repository import (
    TrackEffectEventRepository,
)


class _Result:
    def scalar_one(self) -> int:
        return 0

    def fetchall(self) -> list[Any]:
        return []


class _Connection:
    def __init__(self, statements: list[str]) -> None:
        self._statements = statements

    async def execute(self, statement: Any, params: dict[str, Any]) -> _Result:
        self._statements.append(str(statement))
        return _Result()


class _ConnectionContext:
    def __init__(self, connection: _Connection) -> None:
        self._connection = connection

    async def __aenter__(self) -> _Connection:
        return self._connection

    async def __aexit__(self, *_args: Any) -> None:
        return None


class _Engine:
    def __init__(self, statements: list[str]) -> None:
        self._connection = _Connection(statements)

    def connect(self) -> _ConnectionContext:
        return _ConnectionContext(self._connection)


@pytest.mark.asyncio
async def test_nullable_debug_filters_have_explicit_postgres_types(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    statements: list[str] = []
    monkeypatch.setattr(
        repository_module,
        "get_engine",
        lambda: _Engine(statements),
    )
    repository = TrackEffectEventRepository()

    assert await repository.count_events(None) == 0
    assert await repository.list_recent(driver_id=None, limit=10) == []
    assert await repository.grade_distribution(driver_id=None, since=None) == []
    assert await repository.baseline_band_stats(since=None) == []

    joined = "\n".join(statements)
    assert joined.count("CAST(:driver_id AS TEXT)") >= 3
    assert joined.count("CAST(:since AS TIMESTAMPTZ)") >= 2
