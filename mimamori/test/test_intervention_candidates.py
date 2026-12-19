"""Candidate queue tests (Phase B / B2).

Same fake-engine pattern as the other repository tests: no database, but the
statements and parameters are asserted. The properties that matter are that a
claim cannot be handed out twice, and that the remaining count comes from the
same statement that claims rather than being decremented separately.
"""

from __future__ import annotations

from typing import Any
from uuid import UUID

import pytest

from app.infra.repositories import intervention_repository as repository_module
from app.infra.repositories.intervention_repository import InterventionRepository


SESSION_ID = UUID("66666666-6666-6666-6666-666666666666")


class FakeResult:
    def __init__(self, rows: list[Any], rowcount: int = 1) -> None:
        self._rows = rows
        self.rowcount = rowcount

    def mappings(self) -> "FakeResult":
        return self

    def first(self) -> Any:
        return self._rows[0] if self._rows else None

    def all(self) -> list[Any]:
        return list(self._rows)


class FakeConnection:
    def __init__(self, results: list[Any]) -> None:
        self._results = results
        self.statements: list[str] = []
        self.params: list[dict[str, Any]] = []

    async def execute(self, statement: Any, params: dict[str, Any] | None = None) -> Any:
        self.statements.append(str(statement))
        self.params.append(params or {})
        index = min(len(self.statements) - 1, len(self._results) - 1)
        return self._results[index]


class FakeContext:
    def __init__(self, connection: FakeConnection, error: Exception | None = None) -> None:
        self.connection = connection
        self.error = error

    async def __aenter__(self) -> FakeConnection:
        if self.error is not None:
            raise self.error
        return self.connection

    async def __aexit__(self, *args: Any) -> None:
        return None


class FakeEngine:
    def __init__(self, connection: FakeConnection, error: Exception | None = None) -> None:
        self.connection = connection
        self.error = error

    def connect(self) -> FakeContext:
        return FakeContext(self.connection, self.error)

    def begin(self) -> FakeContext:
        return FakeContext(self.connection, self.error)


def patch_engine(
    monkeypatch: Any,
    connection: FakeConnection,
    error: Exception | None = None,
) -> None:
    engine = FakeEngine(connection, error)
    monkeypatch.setattr(repository_module, "get_engine", lambda: engine)


class TestInsert:
    @pytest.mark.asyncio
    async def test_candidates_are_written_in_one_statement_in_batch_order(
        self, monkeypatch: Any
    ) -> None:
        connection = FakeConnection([FakeResult([], rowcount=3)])
        patch_engine(monkeypatch, connection)

        written = await InterventionRepository().insert_candidates(
            intervention_id=SESSION_ID, track_ids=["t1", "t2", "t3"]
        )

        assert written == 3
        assert len(connection.statements) == 1
        assert connection.params[0]["track_ids"] == ["t1", "t2", "t3"]
        # WITH ORDINALITY carries the recommender's ranking into the queue.
        assert "WITH ORDINALITY" in connection.statements[0]
        assert "ROW_NUMBER() OVER (ORDER BY incoming.ordinality)" in connection.statements[0]

    @pytest.mark.asyncio
    async def test_a_new_batch_continues_after_the_highest_existing_rank(
        self, monkeypatch: Any
    ) -> None:
        """Phase C appends while the intervention runs.

        Restarting at rank 0 would collide with the existing rows and, under
        ON CONFLICT DO NOTHING, silently write nothing at all.
        """

        connection = FakeConnection([FakeResult([], rowcount=2)])
        patch_engine(monkeypatch, connection)

        await InterventionRepository().insert_candidates(
            intervention_id=SESSION_ID, track_ids=["t4", "t5"], source="attempt_2"
        )

        statement = connection.statements[0]
        assert "MAX(existing.rank)" in statement
        assert "COALESCE" in statement
        assert connection.params[0]["source"] == "attempt_2"

    @pytest.mark.asyncio
    async def test_a_track_already_on_the_queue_is_skipped_not_ranked(
        self, monkeypatch: Any
    ) -> None:
        """The backstop for "one intervention never plays the same track twice".

        Skipping before ranks are assigned is also what keeps them contiguous:
        a duplicate that consumed a rank and was then rejected would leave a
        hole.
        """

        connection = FakeConnection([FakeResult([], rowcount=1)])
        patch_engine(monkeypatch, connection)

        await InterventionRepository().insert_candidates(
            intervention_id=SESSION_ID, track_ids=["t1", "t9"], source="attempt_2"
        )

        statement = connection.statements[0]
        assert "WHERE NOT EXISTS" in statement
        assert "present.track_id = incoming.track_id" in statement

    @pytest.mark.asyncio
    async def test_the_first_batch_defaults_to_the_initial_source(
        self, monkeypatch: Any
    ) -> None:
        connection = FakeConnection([FakeResult([], rowcount=1)])
        patch_engine(monkeypatch, connection)

        await InterventionRepository().insert_candidates(
            intervention_id=SESSION_ID, track_ids=["t1"]
        )

        assert connection.params[0]["source"] == "initial"

    @pytest.mark.asyncio
    async def test_the_insert_is_idempotent(self, monkeypatch: Any) -> None:
        """A redelivered trigger writes the same ranks and changes nothing."""

        connection = FakeConnection([FakeResult([], rowcount=0)])
        patch_engine(monkeypatch, connection)

        written = await InterventionRepository().insert_candidates(
            intervention_id=SESSION_ID, track_ids=["t1", "t2"]
        )

        assert written == 0
        assert "ON CONFLICT DO NOTHING" in connection.statements[0]

    @pytest.mark.asyncio
    async def test_an_empty_list_touches_the_database_at_all(
        self, monkeypatch: Any
    ) -> None:
        connection = FakeConnection([FakeResult([])])
        patch_engine(monkeypatch, connection)

        assert (
            await InterventionRepository().insert_candidates(
                intervention_id=SESSION_ID, track_ids=[]
            )
            == 0
        )
        assert connection.statements == []

    @pytest.mark.asyncio
    async def test_a_write_failure_is_best_effort(self, monkeypatch: Any) -> None:
        """A queue that failed to write leaves an intervention that can observe
        its first track but not switch, which beats failing the recommendation
        that produced it."""

        connection = FakeConnection([FakeResult([])])
        patch_engine(monkeypatch, connection, error=RuntimeError("db down"))

        assert (
            await InterventionRepository().insert_candidates(
                intervention_id=SESSION_ID, track_ids=["t1"]
            )
            == 0
        )


class TestClaim:
    @pytest.mark.asyncio
    async def test_observed_claim_is_scoped_to_track_and_selecting_session(
        self, monkeypatch: Any
    ) -> None:
        connection = FakeConnection([FakeResult([])])
        patch_engine(monkeypatch, connection)
        await InterventionRepository().claim_next_candidate(
            intervention_id=SESSION_ID, attempt_no=1, observed_track_id="t1"
        )
        assert connection.params[0]["observed_track_id"] == "t1"
        assert "track_id = :observed_track_id" in connection.statements[0]
        assert "state = 'selecting'" in connection.statements[0]
        assert "r.autoplay = FALSE" in connection.statements[0]

    @pytest.mark.asyncio
    async def test_claiming_returns_the_track_and_the_true_remainder(
        self, monkeypatch: Any
    ) -> None:
        connection = FakeConnection(
            [FakeResult([{"track_id": "t2", "rank": 1, "remaining": 1}])]
        )
        patch_engine(monkeypatch, connection)

        claimed = await InterventionRepository().claim_next_candidate(
            intervention_id=SESSION_ID, attempt_no=2
        )

        assert claimed is not None
        assert (claimed.track_id, claimed.rank, claimed.remaining) == ("t2", 1, 1)
        assert connection.params[0]["attempt_no"] == 2

    @pytest.mark.asyncio
    async def test_the_claim_is_a_single_statement(self, monkeypatch: Any) -> None:
        """Two ticks racing must not be able to claim the same row, so the
        select and the update cannot be separate round trips."""

        connection = FakeConnection(
            [FakeResult([{"track_id": "t1", "rank": 0, "remaining": 2}])]
        )
        patch_engine(monkeypatch, connection)

        await InterventionRepository().claim_next_candidate(
            intervention_id=SESSION_ID, attempt_no=1
        )

        assert len(connection.statements) == 1
        statement = connection.statements[0]
        assert "FOR UPDATE SKIP LOCKED" in statement
        assert "ORDER BY rank ASC" in statement

    @pytest.mark.asyncio
    async def test_the_remainder_excludes_the_claimed_row_from_the_cte_snapshot(
        self, monkeypatch: Any
    ) -> None:
        """PostgreSQL sibling CTEs share the pre-update snapshot.

        The pending count must therefore explicitly exclude the row returned
        by ``claimed``; otherwise a three-row queue reports three remaining
        immediately after claiming one.
        """

        connection = FakeConnection(
            [FakeResult([{"track_id": "t1", "rank": 0, "remaining": 2}])]
        )
        patch_engine(monkeypatch, connection)

        await InterventionRepository().claim_next_candidate(
            intervention_id=SESSION_ID, attempt_no=1
        )

        statement = connection.statements[0]
        assert "RETURNING id, track_id, rank" in statement
        assert "candidate.id <> claimed.id" in statement

    @pytest.mark.asyncio
    async def test_an_empty_queue_returns_none(self, monkeypatch: Any) -> None:
        connection = FakeConnection([FakeResult([])])
        patch_engine(monkeypatch, connection)

        claimed = await InterventionRepository().claim_next_candidate(
            intervention_id=SESSION_ID, attempt_no=4
        )

        assert claimed is None

    @pytest.mark.asyncio
    async def test_only_pending_rows_are_claimable(self, monkeypatch: Any) -> None:
        """Already-played tracks must never come back around: one intervention
        never plays the same track twice."""

        connection = FakeConnection(
            [FakeResult([{"track_id": "t1", "rank": 0, "remaining": 0}])]
        )
        patch_engine(monkeypatch, connection)

        await InterventionRepository().claim_next_candidate(
            intervention_id=SESSION_ID, attempt_no=1
        )

        assert "state = 'pending'" in connection.statements[0]
        assert "SET state = 'played'" in connection.statements[0]


class TestReads:
    @pytest.mark.asyncio
    async def test_pending_are_counted(self, monkeypatch: Any) -> None:
        connection = FakeConnection([FakeResult([(2,)])])
        patch_engine(monkeypatch, connection)

        assert await InterventionRepository().count_pending_candidates(SESSION_ID) == 2

    @pytest.mark.asyncio
    async def test_counting_degrades_to_zero(self, monkeypatch: Any) -> None:
        connection = FakeConnection([FakeResult([])])
        patch_engine(monkeypatch, connection, error=RuntimeError("db down"))

        assert await InterventionRepository().count_pending_candidates(SESSION_ID) == 0

    @pytest.mark.asyncio
    async def test_the_queue_is_listed_in_rank_order(self, monkeypatch: Any) -> None:
        connection = FakeConnection(
            [FakeResult([{"rank": 0, "track_id": "t1"}, {"rank": 1, "track_id": "t2"}])]
        )
        patch_engine(monkeypatch, connection)

        rows = await InterventionRepository().list_candidates(SESSION_ID)

        assert [row["rank"] for row in rows] == [0, 1]
        assert "ORDER BY rank ASC" in connection.statements[0]


def test_the_migration_enforces_one_track_per_intervention() -> None:
    """Enforced by a constraint rather than in code: a duplicate would silently
    waste one of only three attempts."""

    import importlib.util
    from pathlib import Path

    path = (
        Path(__file__).resolve().parents[1]
        / "backend"
        / "migrations"
        / "versions"
        / "20260904_intervention_candidate.py"
    )
    source = path.read_text(encoding="utf-8")

    assert "uq_music_intervention_candidate_track" in source
    assert "uq_music_intervention_candidate_rank" in source

    spec = importlib.util.spec_from_file_location("candidate_migration", path)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    assert module.down_revision == "20260903_intervention_device"
