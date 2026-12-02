from __future__ import annotations

from datetime import UTC, datetime
from types import SimpleNamespace
from typing import Any
from uuid import UUID

import pytest

from app.infra.repositories import playback_observation_repository as repository_module
from app.infra.repositories.playback_observation_repository import (
    PlaybackObservationRepository,
)


class FakeResult:
    def __init__(self, rows: list[dict[str, Any]]) -> None:
        self._rows = [SimpleNamespace(_mapping=row) for row in rows]

    def fetchall(self) -> list[SimpleNamespace]:
        return self._rows


class FakeConnection:
    def __init__(self, rows: list[dict[str, Any]]) -> None:
        self.rows = rows
        self.statement = ""
        self.params: dict[str, Any] = {}

    async def execute(self, statement: Any, params: dict[str, Any]) -> FakeResult:
        self.statement = str(statement)
        self.params = params
        return FakeResult(self.rows)


class FakeConnectContext:
    def __init__(self, connection: FakeConnection) -> None:
        self.connection = connection

    async def __aenter__(self) -> FakeConnection:
        return self.connection

    async def __aexit__(self, *args: Any) -> None:
        return None


class FakeEngine:
    def __init__(self, connection: FakeConnection) -> None:
        self.connection = connection

    def connect(self) -> FakeConnectContext:
        return FakeConnectContext(self.connection)


@pytest.mark.asyncio
async def test_recent_outcomes_casts_the_optional_driver_parameter(monkeypatch) -> None:
    connection = FakeConnection([{"provisional_grade": "neutral"}])
    monkeypatch.setattr(repository_module, "get_engine", lambda: FakeEngine(connection))

    rows = await PlaybackObservationRepository().list_recent_outcomes(
        driver_id="driver_001",
        limit=20,
    )

    assert rows == [{"provisional_grade": "neutral"}]
    assert "CAST(:driver_id AS TEXT)" in connection.statement
    assert connection.params == {"driver_id": "driver_001", "limit": 20}


@pytest.mark.asyncio
async def test_grade_distribution_casts_optional_driver_and_since_parameters(
    monkeypatch,
) -> None:
    connection = FakeConnection(
        [{"provisional_grade": "unknown", "unknown_reason": "non_user_interruption", "n": 2}]
    )
    monkeypatch.setattr(repository_module, "get_engine", lambda: FakeEngine(connection))
    since = datetime(2026, 8, 12, 11, 0, tzinfo=UTC)

    rows = await PlaybackObservationRepository().grade_distribution(
        driver_id=None,
        since=since,
    )

    assert rows[0]["n"] == 2
    assert "CAST(:driver_id AS TEXT)" in connection.statement
    assert "CAST(:since AS TIMESTAMPTZ)" in connection.statement
    assert connection.params == {"driver_id": None, "since": since}


@pytest.mark.asyncio
async def test_finish_session_writes_the_policy_switch_reason(monkeypatch) -> None:
    captured: dict[str, Any] = {}

    async def capture(sql: Any, params: Any, description: str) -> bool:
        captured.update(
            statement=str(sql),
            params=params,
            description=description,
        )
        return True

    repository = PlaybackObservationRepository()
    monkeypatch.setattr(repository, "_execute", capture)

    await repository.finish_session(
        play_session_id=UUID("11111111-1111-1111-1111-111111111111"),
        ended_at_utc=datetime(2026, 8, 31, 8, 0, tzinfo=UTC),
        end_reason="policy_switch",
        policy_switch_reason="worsening",
        played_ms=95_000,
        skip_at_ms=None,
        completion_ratio=0.5,
        track_duration_ms=190_000,
        state="scored",
    )

    assert "policy_switch_reason = :policy_switch_reason" in captured["statement"]
    assert captured["params"]["policy_switch_reason"] == "worsening"
