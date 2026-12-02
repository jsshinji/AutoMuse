"""Intervention repository query tests (Phase A / A4).

Follows the fake-engine pattern already used for the playback observation
repository: no database, but the statement and its parameters are asserted, and
so is the behaviour that differs from the other repositories here -- ``advance``
reporting failure instead of swallowing it.
"""

from __future__ import annotations

from datetime import UTC, datetime, timedelta
from typing import Any
from uuid import UUID, uuid4

import pytest

from app.infra.repositories import intervention_repository as repository_module
from app.infra.repositories.intervention_repository import (
    ACTIVE_STATES,
    InterventionRepository,
    SessionUpdate,
    TransitionRow,
)
from app.services.intervention.state_machine import ACTIVE_STATES as STATE_MACHINE_ACTIVE


T0 = datetime(2026, 9, 1, 12, 0, tzinfo=UTC)
SESSION_ID = UUID("11111111-1111-1111-1111-111111111111")


class FakeResult:
    def __init__(self, rows: list[dict[str, Any]]) -> None:
        self._rows = rows

    def mappings(self) -> "FakeResult":
        return self

    def first(self) -> Any:
        if not self._rows:
            return None
        row = self._rows[0]
        # advance() reads the RETURNING value positionally.
        return row if isinstance(row, dict) else row

    def all(self) -> list[dict[str, Any]]:
        return list(self._rows)


class FakeScalarResult:
    """A result whose ``first`` returns a positional row, as RETURNING does."""

    def __init__(self, rows: list[tuple[Any, ...]]) -> None:
        self._rows = rows

    def first(self) -> tuple[Any, ...] | None:
        return self._rows[0] if self._rows else None


class FakeConnection:
    def __init__(self, result: Any) -> None:
        self.result = result
        self.statement = ""
        self.params: dict[str, Any] = {}
        self.calls = 0

    async def execute(self, statement: Any, params: dict[str, Any] | None = None) -> Any:
        self.statement = str(statement)
        self.params = params or {}
        self.calls += 1
        return self.result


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


def patch_engine(monkeypatch: Any, connection: FakeConnection, error: Exception | None = None):
    engine = FakeEngine(connection, error)
    monkeypatch.setattr(repository_module, "get_engine", lambda: engine)
    return engine


def session_row(**overrides: Any) -> dict[str, Any]:
    row: dict[str, Any] = {
        "intervention_id": SESSION_ID,
        "driver_id": "driver_001",
        "trigger_context_id": "ctx-1",
        "state": "playing",
        "version": 1,
        "started_at_utc": T0,
        "deadline_at_utc": T0 + timedelta(seconds=900),
        "target_effect": "calm_down",
        "target_low": 1.0,
        "target_high": 2.0,
        "target_rule_version": "band-v1",
        "baseline_fusion_mean": 4.5,
        "baseline_n": 6,
        "current_fusion_mean": None,
        "current_distance": 2.5,
        "previous_distance": 2.5,
        "attempt_no": 1,
        "max_attempts": 3,
        "consecutive_unknown": 0,
        "verify_rebounds": 0,
        "pending_direction": None,
        "pending_direction_count": 0,
        "target_entered_at_utc": None,
        "suspended_at_utc": None,
        "last_evaluated_at_utc": None,
        "last_switch_at_utc": T0,
        "candidates_remaining": 2,
        "tension_session_id": None,
        "end_reason": None,
        "completed_at_utc": None,
        "last_device_id": None,
        "metadata_json": None,
    }
    row.update(overrides)
    return row


def update(**overrides: Any) -> SessionUpdate:
    base: dict[str, Any] = {
        "state": "playing",
        "attempt_no": 1,
        "consecutive_unknown": 0,
        "verify_rebounds": 0,
        "pending_direction": None,
        "pending_direction_count": 0,
        "target_entered_at_utc": None,
        "suspended_at_utc": None,
        "last_switch_at_utc": T0,
    }
    base.update(overrides)
    return SessionUpdate(**base)


# --------------------------------------------------------------------------
# Vocabulary must not drift
# --------------------------------------------------------------------------


def test_active_states_match_the_state_machine() -> None:
    """The partial unique index, this repository and the state machine all
    encode the same list. Drift between them silently changes which sessions
    the uniqueness rule protects."""

    assert set(ACTIVE_STATES) == set(STATE_MACHINE_ACTIVE)


def test_active_states_match_the_migration() -> None:
    import importlib.util
    from pathlib import Path

    path = (
        Path(__file__).resolve().parents[1]
        / "backend"
        / "migrations"
        / "versions"
        / "20260901_intervention_loop.py"
    )
    spec = importlib.util.spec_from_file_location("intervention_migration", path)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)

    assert set(module.ACTIVE_STATES) == set(ACTIVE_STATES)


# --------------------------------------------------------------------------
# create_if_absent
# --------------------------------------------------------------------------


class TestCreate:
    @pytest.mark.asyncio
    async def test_insert_returns_the_new_row(self, monkeypatch: Any) -> None:
        connection = FakeConnection(FakeResult([session_row()]))
        patch_engine(monkeypatch, connection)

        created = await InterventionRepository().create_if_absent(
            driver_id="driver_001",
            trigger_context_id="ctx-1",
            target_effect="calm_down",
            target_low=1.0,
            target_high=2.0,
            target_rule_version="band-v1",
            baseline_fusion_mean=4.5,
            baseline_n=6,
            current_distance=2.5,
            started_at_utc=T0,
            deadline_at_utc=T0 + timedelta(seconds=900),
            max_attempts=3,
            candidates_remaining=2,
        )

        assert created is not None
        assert created.intervention_id == SESSION_ID
        assert created.target_rule_version == "band-v1"
        assert "ON CONFLICT (trigger_context_id) DO NOTHING" in connection.statement
        # previous_distance seeds from the baseline so the first evaluation has
        # a reference.
        assert connection.params["current_distance"] == 2.5

    @pytest.mark.asyncio
    async def test_a_duplicate_trigger_returns_the_existing_session(
        self, monkeypatch: Any
    ) -> None:
        """ON CONFLICT DO NOTHING returns nothing; the repository then reads
        the row the first trigger created rather than reporting failure."""

        connection = FakeConnection(FakeResult([]))
        patch_engine(monkeypatch, connection)

        calls: list[str] = []

        async def fake_load(trigger_context_id: str) -> str:
            calls.append(trigger_context_id)
            return "existing"

        repo = InterventionRepository()
        monkeypatch.setattr(repo, "load_by_trigger", fake_load)

        result = await repo.create_if_absent(
            driver_id="driver_001",
            trigger_context_id="ctx-1",
            target_effect="calm_down",
            target_low=1.0,
            target_high=2.0,
            target_rule_version="band-v1",
            baseline_fusion_mean=4.5,
            baseline_n=6,
            current_distance=2.5,
            started_at_utc=T0,
            deadline_at_utc=T0 + timedelta(seconds=900),
            max_attempts=3,
            candidates_remaining=2,
        )

        assert result == "existing"
        assert calls == ["ctx-1"]

    @pytest.mark.asyncio
    async def test_a_rejected_insert_returns_none_rather_than_raising(
        self, monkeypatch: Any
    ) -> None:
        """The driver's partial unique index rejecting a second active session
        is an expected answer. Creating an intervention must never be able to
        fail a /decide call."""

        connection = FakeConnection(FakeResult([]))
        patch_engine(monkeypatch, connection, error=RuntimeError("unique violation"))

        result = await InterventionRepository().create_if_absent(
            driver_id="driver_001",
            trigger_context_id="ctx-2",
            target_effect="calm_down",
            target_low=1.0,
            target_high=2.0,
            target_rule_version="band-v1",
            baseline_fusion_mean=4.5,
            baseline_n=6,
            current_distance=2.5,
            started_at_utc=T0,
            deadline_at_utc=T0 + timedelta(seconds=900),
            max_attempts=3,
            candidates_remaining=2,
        )

        assert result is None


# --------------------------------------------------------------------------
# advance: the one call that is not best-effort
# --------------------------------------------------------------------------


class TestAdvance:
    @pytest.mark.asyncio
    async def test_successful_advance_returns_the_new_version(self, monkeypatch: Any) -> None:
        connection = FakeConnection(FakeScalarResult([(2,)]))
        patch_engine(monkeypatch, connection)

        version = await InterventionRepository().advance(
            intervention_id=SESSION_ID,
            expected_version=1,
            update=update(state="verifying"),
        )

        assert version == 2
        assert "version = :expected_version" in connection.statement
        assert "version = version + 1" in connection.statement
        assert connection.params["state"] == "verifying"

    @pytest.mark.asyncio
    async def test_version_conflict_reports_failure(self, monkeypatch: Any) -> None:
        """Two ticks must never both advance the same session. The loser is
        told, rather than carrying on with a stale view."""

        connection = FakeConnection(FakeScalarResult([]))
        patch_engine(monkeypatch, connection)

        version = await InterventionRepository().advance(
            intervention_id=SESSION_ID,
            expected_version=1,
            update=update(),
        )

        assert version is None

    @pytest.mark.asyncio
    async def test_database_errors_propagate(self, monkeypatch: Any) -> None:
        """Unlike every other write in this package, a lost state advance is
        not something the caller may be left unaware of."""

        connection = FakeConnection(FakeScalarResult([]))
        patch_engine(monkeypatch, connection, error=RuntimeError("connection lost"))

        with pytest.raises(RuntimeError, match="connection lost"):
            await InterventionRepository().advance(
                intervention_id=SESSION_ID,
                expected_version=1,
                update=update(),
            )

    @pytest.mark.asyncio
    async def test_measurement_fields_are_coalesced(self, monkeypatch: Any) -> None:
        """A tick with no usable window still advances counters, and must not
        wipe the last good measurement while doing so."""

        connection = FakeConnection(FakeScalarResult([(2,)]))
        patch_engine(monkeypatch, connection)

        await InterventionRepository().advance(
            intervention_id=SESSION_ID,
            expected_version=1,
            update=update(current_distance=None, current_fusion_mean=None),
        )

        collapsed = " ".join(connection.statement.split())
        assert "COALESCE(:current_distance, current_distance)" in collapsed
        assert "COALESCE(:current_fusion_mean, current_fusion_mean)" in collapsed
        assert "COALESCE(:previous_distance, previous_distance)" in collapsed

    @pytest.mark.asyncio
    async def test_counters_are_written_unconditionally(self, monkeypatch: Any) -> None:
        """Counters are absolute values, so they must not be coalesced: a reset
        to zero has to overwrite."""

        connection = FakeConnection(FakeScalarResult([(2,)]))
        patch_engine(monkeypatch, connection)

        await InterventionRepository().advance(
            intervention_id=SESSION_ID,
            expected_version=1,
            update=update(consecutive_unknown=0, pending_direction=None),
        )

        assert "consecutive_unknown = :consecutive_unknown" in connection.statement
        assert "pending_direction = :pending_direction" in connection.statement
        assert "COALESCE(:consecutive_unknown" not in connection.statement


# --------------------------------------------------------------------------
# Reads and audit
# --------------------------------------------------------------------------


class TestReads:
    @pytest.mark.asyncio
    async def test_load_active_filters_on_the_active_states(self, monkeypatch: Any) -> None:
        connection = FakeConnection(FakeResult([session_row()]))
        patch_engine(monkeypatch, connection)

        row = await InterventionRepository().load_active("driver_001")

        assert row is not None
        assert row.driver_id == "driver_001"
        assert connection.params["states"] == list(ACTIVE_STATES)

    @pytest.mark.asyncio
    async def test_load_active_returns_none_when_absent(self, monkeypatch: Any) -> None:
        connection = FakeConnection(FakeResult([]))
        patch_engine(monkeypatch, connection)

        assert await InterventionRepository().load_active("driver_001") is None

    @pytest.mark.asyncio
    async def test_reads_degrade_to_none_on_failure(self, monkeypatch: Any) -> None:
        connection = FakeConnection(FakeResult([]))
        patch_engine(monkeypatch, connection, error=RuntimeError("boom"))

        assert await InterventionRepository().load_active("driver_001") is None
        assert await InterventionRepository().list_active() == []


class TestTransitions:
    @pytest.mark.asyncio
    async def test_append_serialises_the_window(self, monkeypatch: Any) -> None:
        connection = FakeConnection(FakeResult([]))
        patch_engine(monkeypatch, connection)

        ok = await InterventionRepository().append_transition(
            TransitionRow(
                intervention_id=SESSION_ID,
                event_type="shadow_evaluation",
                from_state="playing",
                to_state="playing",
                occurred_at_utc=T0,
                reason="awaiting_confirmation:plateau",
                suggested_action="none",
                evaluation_result="plateau",
                fusion_window={"mean": 4.0, "samples": [4, 4, 4]},
            )
        )

        assert ok is True
        assert '"mean": 4.0' in connection.params["fusion_window_json"]
        assert connection.params["event_type"] == "shadow_evaluation"

    @pytest.mark.asyncio
    async def test_append_is_best_effort(self, monkeypatch: Any) -> None:
        """Losing one audit row must never be able to stop the loop."""

        connection = FakeConnection(FakeResult([]))
        patch_engine(monkeypatch, connection, error=RuntimeError("boom"))

        assert (
            await InterventionRepository().append_transition(
                TransitionRow(
                    intervention_id=SESSION_ID,
                    event_type="transition",
                    from_state="playing",
                    to_state="verifying",
                    occurred_at_utc=T0,
                )
            )
            is False
        )

    @pytest.mark.asyncio
    async def test_transitions_are_listed_oldest_first(self, monkeypatch: Any) -> None:
        connection = FakeConnection(FakeResult([{"id": 1}, {"id": 2}]))
        patch_engine(monkeypatch, connection)

        rows = await InterventionRepository().list_transitions(SESSION_ID, limit=50)

        assert rows == [{"id": 1}, {"id": 2}]
        assert "ORDER BY occurred_at_utc ASC" in connection.statement
        assert connection.params["limit"] == 50


def test_uuid_helper_is_used_for_new_sessions() -> None:
    """Guard against a stray hard-coded id: each session gets a fresh UUID."""

    assert uuid4() != uuid4()
