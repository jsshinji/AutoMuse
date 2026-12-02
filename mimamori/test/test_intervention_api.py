"""Read-only intervention endpoints (Phase A / A8).

The behaviour that matters to the tension bridge is asserted here: the
difference between "loop off" and "loop on, nothing running", and the fact
that neither one nor a failure is ever reported as ``active: true``.
"""

from __future__ import annotations

from datetime import UTC, datetime, timedelta
from typing import Any
from uuid import UUID

import pytest
from fastapi.testclient import TestClient

from app.api import routes_intervention
from app.infra.repositories.intervention_repository import InterventionSessionRow
from app.infra.settings import Settings
from app.main import app
from app.services.intervention import coordinator as coordinator_module


T0 = datetime(2026, 9, 1, 12, 0, tzinfo=UTC)
SESSION_ID = UUID("44444444-4444-4444-4444-444444444444")
PREFIX = "/poc/music"


def row(**overrides: Any) -> InterventionSessionRow:
    base: dict[str, Any] = {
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
        "current_fusion_mean": 3.0,
        "current_distance": 1.0,
        "previous_distance": 2.5,
        "attempt_no": 1,
        "max_attempts": 3,
        "consecutive_unknown": 0,
        "verify_rebounds": 0,
        "pending_direction": None,
        "pending_direction_count": 0,
        "target_entered_at_utc": None,
        "suspended_at_utc": None,
        "last_evaluated_at_utc": T0 + timedelta(seconds=90),
        "last_switch_at_utc": T0,
        "candidates_remaining": 2,
        "tension_session_id": None,
        "end_reason": None,
        "completed_at_utc": None,
    }
    base.update(overrides)
    return InterventionSessionRow(**base)


class FakeRepo:
    def __init__(
        self,
        *,
        active: InterventionSessionRow | None = None,
        session: InterventionSessionRow | None = None,
        transitions: list[dict[str, Any]] | None = None,
    ) -> None:
        self.active = active
        self.session = session
        self.transitions = transitions or []

    async def load_active(self, driver_id: str) -> InterventionSessionRow | None:
        return self.active

    async def load(self, intervention_id: UUID) -> InterventionSessionRow | None:
        return self.session

    async def list_transitions(
        self, intervention_id: UUID, *, limit: int = 200
    ) -> list[dict[str, Any]]:
        return self.transitions


@pytest.fixture
def client(monkeypatch: Any):
    def _build(repo: FakeRepo, *, enabled: bool = True) -> TestClient:
        app.dependency_overrides[routes_intervention.get_repository] = lambda: repo
        monkeypatch.setattr(
            routes_intervention,
            "get_settings",
            lambda: Settings(_env_file=None, intervention_loop_enabled=enabled),  # type: ignore[call-arg]
        )
        monkeypatch.setattr(coordinator_module, "_coordinator", None)
        return TestClient(app)

    yield _build
    app.dependency_overrides.clear()


class TestActive:
    def test_disabled_reports_enabled_false(self, client: Any) -> None:
        response = client(FakeRepo(active=row()), enabled=False).get(
            f"{PREFIX}/intervention/active", params={"driver_id": "driver_001"}
        )

        assert response.status_code == 200
        body = response.json()
        assert body["enabled"] is False
        assert body["active"] is False
        # Even with a row in the repository, a disabled loop is never active.
        assert body["intervention"] is None

    def test_enabled_with_nothing_running(self, client: Any) -> None:
        response = client(FakeRepo(active=None)).get(
            f"{PREFIX}/intervention/active", params={"driver_id": "driver_001"}
        )

        body = response.json()
        assert body["enabled"] is True
        assert body["active"] is False
        assert body["intervention"] is None

    def test_active_session_is_summarised(self, client: Any) -> None:
        response = client(FakeRepo(active=row())).get(
            f"{PREFIX}/intervention/active", params={"driver_id": "driver_001"}
        )

        body = response.json()
        assert body["active"] is True
        summary = body["intervention"]
        assert summary["intervention_id"] == str(SESSION_ID)
        assert summary["state"] == "playing"
        assert summary["target_low"] == 1.0
        assert summary["target_high"] == 2.0
        assert summary["target_rule_version"] == "band-v1"
        assert summary["started_at_utc"].endswith("Z")

    def test_phase_a_reports_shadow(self, client: Any) -> None:
        """Callers must not infer that playback is being controlled."""

        body = client(FakeRepo(active=row())).get(f"{PREFIX}/intervention/active").json()
        assert body["shadow"] is True

    def test_the_driver_defaults_when_not_supplied(self, client: Any) -> None:
        body = client(FakeRepo(active=row())).get(f"{PREFIX}/intervention/active").json()
        assert body["driver_id"] == "driver_001"

    def test_no_biometric_samples_are_exposed(self, client: Any) -> None:
        """This endpoint is polled by the bridge; raw Fusion has no business in
        an "is a session running" check."""

        body = client(FakeRepo(active=row())).get(f"{PREFIX}/intervention/active").json()
        assert "fusion_window" not in str(body)
        assert "samples" not in str(body)


class TestTransitions:
    def test_disabled(self, client: Any) -> None:
        response = client(FakeRepo(session=row()), enabled=False).get(
            f"{PREFIX}/intervention/{SESSION_ID}/transitions"
        )
        assert response.json()["result"] == "disabled"

    def test_unknown_session(self, client: Any) -> None:
        response = client(FakeRepo(session=None)).get(
            f"{PREFIX}/intervention/{SESSION_ID}/transitions"
        )
        assert response.json()["result"] == "not_found"

    def test_transitions_are_returned(self, client: Any) -> None:
        repo = FakeRepo(
            session=row(),
            transitions=[
                {
                    "id": 1,
                    "event_type": "shadow_evaluation",
                    "from_state": "playing",
                    "to_state": "playing",
                    "suggested_action": "switch_track",
                    "evaluation_result": "plateau",
                    "occurred_at_utc": T0 + timedelta(seconds=90),
                }
            ],
        )
        response = client(repo).get(f"{PREFIX}/intervention/{SESSION_ID}/transitions")

        body = response.json()
        assert body["result"] == "found"
        assert body["intervention_id"] == str(SESSION_ID)
        assert body["transitions"][0]["suggested_action"] == "switch_track"
        assert body["transitions"][0]["occurred_at_utc"].endswith("Z")

    def test_limit_is_bounded(self, client: Any) -> None:
        # The app maps validation errors to 400 via register_error_handlers,
        # not to FastAPI's default 422.
        response = client(FakeRepo(session=row())).get(
            f"{PREFIX}/intervention/{SESSION_ID}/transitions", params={"limit": 5000}
        )
        assert response.status_code == 400

    def test_a_malformed_id_is_rejected(self, client: Any) -> None:
        response = client(FakeRepo(session=row())).get(
            f"{PREFIX}/intervention/not-a-uuid/transitions"
        )
        assert response.status_code == 400
