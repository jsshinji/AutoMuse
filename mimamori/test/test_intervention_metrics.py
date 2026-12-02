"""Metrics and audit completeness (Phase B / B7).

The one number here that carries real weight is the measured evaluation
interval. The observation loop sleeps its poll interval *after* finishing a
tick, so its period is that interval plus the tick's own cost -- the 2026-08-30
acceptance saw 34.4-34.6s against a configured 30s. Calibrating Phase D against
the configured value would be calibrating against a number the system never
produces.
"""

from __future__ import annotations

from datetime import UTC, datetime, timedelta
from typing import Any
from uuid import UUID

import pytest
from fastapi.testclient import TestClient

from app.api import routes_intervention
from app.infra.repositories import intervention_repository as repository_module
from app.infra.repositories.intervention_repository import InterventionRepository
from app.infra.settings import Settings
from app.main import app
from app.services.intervention import coordinator as coordinator_module
from app.services.intervention.executor import SwitchOutcome
from test_intervention_coordinator import (
    T0,
    FakeRepo,
    player,
    playback,
    row,
    samples,
)
from test_intervention_live_mode import FakeExecutor, coordinator


PREFIX = "/poc/music"
SESSION_ID = UUID("bbbbbbbb-bbbb-bbbb-bbbb-bbbbbbbbbbbb")


# --------------------------------------------------------------------------
# Runtime counters
# --------------------------------------------------------------------------


class TestRuntimeCounters:
    @pytest.mark.asyncio
    async def test_switch_reasons_are_broken_down(self) -> None:
        executor = FakeExecutor()
        repo = FakeRepo(row(state="selecting", pending_direction="worsening"))
        loop = coordinator(repo, executor=executor)

        await loop.on_tick(
            now=T0 + timedelta(seconds=120),
            session=playback(),
            samples=[],
            player=player(),
        )

        status = loop.status()
        assert status["switches"] == 1
        assert status["switch_reasons"] == {"worsening": 1}

    @pytest.mark.asyncio
    async def test_a_switch_before_the_effect_window_is_counted_separately(self) -> None:
        """`worsening` may pre-empt the minimum interval, which leaves the
        outgoing track with no gradeable samples. Its outcome is `unknown` by
        construction, and without this counter that looks like a sensor fault.
        """

        executor = FakeExecutor()
        repo = FakeRepo(row(state="selecting", pending_direction="worsening"))
        loop = coordinator(repo, executor=executor)

        await loop.on_tick(
            now=T0 + timedelta(seconds=20),
            session=playback(),
            samples=[],
            player=player(),
        )

        assert loop.status()["switches_before_effect_window"] == 1

    @pytest.mark.asyncio
    async def test_a_switch_after_the_effect_window_is_not_counted(self) -> None:
        executor = FakeExecutor()
        repo = FakeRepo(row(state="selecting", pending_direction="plateau"))
        loop = coordinator(repo, executor=executor)

        await loop.on_tick(
            now=T0 + timedelta(seconds=120),
            session=playback(),
            samples=[],
            player=player(),
        )

        assert loop.status()["switches_before_effect_window"] == 0

    @pytest.mark.asyncio
    async def test_a_failed_switch_counts_neither(self) -> None:
        executor = FakeExecutor(SwitchOutcome(result="failed"))
        repo = FakeRepo(row(state="selecting", pending_direction="plateau"))
        loop = coordinator(repo, executor=executor)

        await loop.on_tick(
            now=T0 + timedelta(seconds=120),
            session=playback(),
            samples=[],
            player=player(),
        )

        status = loop.status()
        assert status["switches"] == 0
        assert status["switch_reasons"] == {}


# --------------------------------------------------------------------------
# The event type records whether the loop could act
# --------------------------------------------------------------------------


class TestEvaluationEventType:
    @pytest.mark.asyncio
    async def test_shadow_evaluations_are_labelled_shadow(self) -> None:
        repo = FakeRepo(row())
        loop = coordinator(repo, executor=None, live=False)

        await loop.on_tick(
            now=T0 + timedelta(seconds=90),
            session=playback(),
            samples=samples([4, 4, 4, 4]),
            player=player(),
        )

        assert repo.transitions[0].event_type == "shadow_evaluation"

    @pytest.mark.asyncio
    async def test_live_evaluations_are_labelled_plainly(self) -> None:
        """Phase D needs to separate observed-only data from data collected
        while the loop was steering."""

        repo = FakeRepo(row())
        loop = coordinator(repo, executor=FakeExecutor())

        await loop.on_tick(
            now=T0 + timedelta(seconds=90),
            session=playback(),
            samples=samples([2, 2, 2, 2]),
            player=player(),
        )

        assert repo.transitions[0].event_type == "evaluation"

    def test_the_metrics_query_covers_both_labels(self) -> None:
        assert set(InterventionRepository.EVALUATION_EVENT_TYPES) == {
            "shadow_evaluation",
            "evaluation",
        }


# --------------------------------------------------------------------------
# History, read from the audit trail
# --------------------------------------------------------------------------


class FakeResult:
    def __init__(self, rows: list[Any]) -> None:
        self._rows = rows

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
    def __init__(self, connection: FakeConnection) -> None:
        self.connection = connection

    async def __aenter__(self) -> FakeConnection:
        return self.connection

    async def __aexit__(self, *args: Any) -> None:
        return None


class FakeEngine:
    def __init__(self, connection: FakeConnection) -> None:
        self.connection = connection

    def connect(self) -> FakeContext:
        return FakeContext(self.connection)

    def begin(self) -> FakeContext:
        return FakeContext(self.connection)


class TestHistory:
    @pytest.mark.asyncio
    async def test_the_measured_interval_is_reported(self, monkeypatch: Any) -> None:
        connection = FakeConnection(
            [
                FakeResult([]),  # terminal_states
                FakeResult([]),  # evaluation_results
                FakeResult([]),  # transition_reasons
                FakeResult(
                    [
                        {
                            "n": 12,
                            "min_sec": 34.1,
                            "mean_sec": 34.52,
                            "p50_sec": 34.5,
                            "max_sec": 35.0,
                        }
                    ]
                ),
            ]
        )
        monkeypatch.setattr(
            repository_module, "get_engine", lambda: FakeEngine(connection)
        )

        summary = await InterventionRepository().metrics_summary(
            since=datetime(2026, 9, 3, tzinfo=UTC)
        )

        interval = summary["evaluation_interval_sec"]
        assert interval["samples"] == 12
        assert interval["mean_sec"] == 34.52
        # The configured value is 30; the measured one is not, which is the
        # whole reason this is reported rather than assumed.
        assert interval["mean_sec"] != 30.0

    @pytest.mark.asyncio
    async def test_an_empty_window_reports_no_interval(self, monkeypatch: Any) -> None:
        connection = FakeConnection(
            [FakeResult([]), FakeResult([]), FakeResult([]), FakeResult([{"n": 0}])]
        )
        monkeypatch.setattr(
            repository_module, "get_engine", lambda: FakeEngine(connection)
        )

        summary = await InterventionRepository().metrics_summary(
            since=datetime(2026, 9, 3, tzinfo=UTC)
        )

        assert summary["evaluation_interval_sec"] is None

    @pytest.mark.asyncio
    async def test_the_interval_is_measured_per_intervention(
        self, monkeypatch: Any
    ) -> None:
        """Two sessions running back to back would otherwise contribute one
        enormous gap between them."""

        connection = FakeConnection([FakeResult([{"n": 0}])])
        monkeypatch.setattr(
            repository_module, "get_engine", lambda: FakeEngine(connection)
        )

        await InterventionRepository()._evaluation_intervals(
            datetime(2026, 9, 3, tzinfo=UTC)
        )

        assert "PARTITION BY intervention_id" in connection.statements[0]


# --------------------------------------------------------------------------
# The endpoint
# --------------------------------------------------------------------------


class StubRepo:
    async def metrics_summary(self, *, since: datetime) -> dict[str, Any]:
        return {"since_utc": since.isoformat(), "terminal_states": [{"key": "x"}]}


@pytest.fixture
def client(monkeypatch: Any):
    def _build(*, enabled: bool = True) -> TestClient:
        app.dependency_overrides[routes_intervention.get_repository] = StubRepo
        monkeypatch.setattr(
            routes_intervention,
            "get_settings",
            lambda: Settings(_env_file=None, intervention_loop_enabled=enabled),  # type: ignore[call-arg]
        )
        monkeypatch.setattr(coordinator_module, "_coordinator", None)
        return TestClient(app)

    yield _build
    app.dependency_overrides.clear()


class TestMetricsEndpoint:
    def test_disabled_reports_nothing(self, client: Any) -> None:
        body = client(enabled=False).get(f"{PREFIX}/intervention/metrics").json()

        assert body["enabled"] is False
        assert body["history"] == {}

    def test_history_answers_without_a_running_loop(self, client: Any) -> None:
        """A standby instance holds no lease and runs no loop, but the audit
        trail is in the database and still answers."""

        body = client().get(f"{PREFIX}/intervention/metrics").json()

        assert body["enabled"] is True
        assert body["runtime"] == {}
        assert body["history"]["terminal_states"] == [{"key": "x"}]

    def test_the_window_is_bounded(self, client: Any) -> None:
        response = client().get(
            f"{PREFIX}/intervention/metrics", params={"window_hours": 100_000}
        )
        assert response.status_code == 400

    def test_the_window_travels_to_the_query(self, client: Any) -> None:
        body = client().get(
            f"{PREFIX}/intervention/metrics", params={"window_hours": 1}
        ).json()

        assert body["window_hours"] == 1
        assert body["history"]["since_utc"] is not None


def test_the_metrics_route_is_not_shadowed_by_the_session_route() -> None:
    """``/metrics`` must resolve to the metrics handler, not be read as an
    intervention id."""

    paths = [route.path for route in app.routes]  # type: ignore[attr-defined]
    metrics = f"{PREFIX}/intervention/metrics"
    transitions = f"{PREFIX}/intervention/{{intervention_id}}/transitions"

    assert paths.index(metrics) < paths.index(transitions)
