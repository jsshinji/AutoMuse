from __future__ import annotations

from collections.abc import Iterator
from typing import Any
from uuid import UUID, uuid4

import pytest
from fastapi.testclient import TestClient

from app.api import routes_playback_observation as routes
from app.main import app
from app.services.playback_observation import service as service_module


PREFIX = "/poc/music/playback/observation"


class StubService:
    def __init__(self) -> None:
        self.system_playbacks: list[str | None] = []
        self.stops: list[tuple[str, int | None]] = []
        self.stop_result = True

    def note_system_playback(self, track_id: str | None) -> None:
        self.system_playbacks.append(track_id)

    async def report_stop(
        self, *, end_reason: str, position_ms: int | None = None
    ) -> bool:
        self.stops.append((end_reason, position_ms))
        return self.stop_result

    def status(self) -> dict[str, Any]:
        return {
            "running": True,
            "last_tick_at_utc": "2026-08-03T12:00:00Z",
            "last_error": None,
            "buffered_samples": 7,
            "poll_interval_sec": 5.0,
            "forwarding_enabled": True,
            "counters": {"ticks": 12, "sessions_started": 1},
            "active_session": {"track_id": "spotify:track:aaa"},
        }


class StubRepo:
    def __init__(self) -> None:
        self.detail: dict[str, Any] | None = None
        self.outcomes: list[dict[str, Any]] = []
        self.distribution: list[dict[str, Any]] = []
        self.list_args: dict[str, Any] = {}
        self.backlog: dict[str, int] = {"pending": 0, "exhausted": 0}
        self.backlog_args: dict[str, Any] = {}

    async def get_session_detail(self, play_session_id: UUID) -> dict[str, Any] | None:
        return self.detail

    async def list_recent_outcomes(
        self, *, driver_id: str | None, limit: int
    ) -> list[dict[str, Any]]:
        self.list_args = {"driver_id": driver_id, "limit": limit}
        return self.outcomes

    async def grade_distribution(
        self, *, driver_id: str | None, since: Any
    ) -> list[dict[str, Any]]:
        return self.distribution

    async def forward_backlog(self, *, max_attempts: int) -> dict[str, int]:
        self.backlog_args = {"max_attempts": max_attempts}
        return self.backlog


@pytest.fixture
def client() -> Iterator[TestClient]:
    with TestClient(app) as test_client:
        yield test_client


@pytest.fixture
def repo() -> Iterator[StubRepo]:
    stub = StubRepo()
    app.dependency_overrides[routes.get_repository] = lambda: stub
    yield stub
    app.dependency_overrides.pop(routes.get_repository, None)


@pytest.fixture
def service() -> Iterator[StubService]:
    stub = StubService()
    service_module.set_observation_service(stub)  # type: ignore[arg-type]
    yield stub
    service_module.set_observation_service(None)


# --------------------------------------------------------------------------
# Disabled state
# --------------------------------------------------------------------------


def test_status_reports_disabled_when_the_supervisor_is_off(client: TestClient) -> None:
    """The default configuration must look exactly like the old behaviour."""

    response = client.get(f"{PREFIX}/status")

    assert response.status_code == 200
    assert response.json()["enabled"] is False
    assert response.json()["running"] is False


def test_start_is_rejected_cleanly_when_disabled(client: TestClient) -> None:
    response = client.post(f"{PREFIX}/start", json={"track_id": "spotify:track:aaa"})

    assert response.status_code == 200
    assert response.json()["result"] == "disabled"
    assert "PLAYBACK_OBSERVATION_ENABLED" in response.json()["message"]


def test_stop_is_rejected_cleanly_when_disabled(client: TestClient) -> None:
    response = client.post(f"{PREFIX}/stop", json={"end_reason": "user_skip"})

    assert response.status_code == 200
    assert response.json()["result"] == "disabled"


# --------------------------------------------------------------------------
# Enabled state
# --------------------------------------------------------------------------


def test_status_exposes_counters_and_the_active_session(
    client: TestClient, service: StubService, repo: StubRepo
) -> None:
    response = client.get(f"{PREFIX}/status")

    body = response.json()
    assert body["enabled"] is True
    assert body["running"] is True
    assert body["buffered_samples"] == 7
    assert body["counters"]["ticks"] == 12
    assert body["active_session"]["track_id"] == "spotify:track:aaa"


def test_status_surfaces_the_forward_backlog(
    client: TestClient, service: StubService, repo: StubRepo
) -> None:
    """Undeliverable measurements have to be visible, not silently stuck."""

    repo.backlog = {"pending": 4, "exhausted": 1}

    body = client.get(f"{PREFIX}/status").json()

    assert body["forwarding_enabled"] is True
    assert body["forward_backlog"] == {"pending": 4, "exhausted": 1}
    assert repo.backlog_args["max_attempts"] == 5


def test_start_marks_a_system_initiated_playback(
    client: TestClient, service: StubService
) -> None:
    response = client.post(f"{PREFIX}/start", json={"track_id": "spotify:track:bbb"})

    assert response.json()["result"] == "accepted"
    assert service.system_playbacks == ["spotify:track:bbb"]


def test_start_requires_a_track_id(client: TestClient, service: StubService) -> None:
    assert client.post(f"{PREFIX}/start", json={}).status_code == 400
    assert client.post(f"{PREFIX}/start", json={"track_id": ""}).status_code == 400


def test_stop_maps_a_user_skip_through(
    client: TestClient, service: StubService
) -> None:
    response = client.post(
        f"{PREFIX}/stop", json={"end_reason": "user_skip", "position_ms": 8_500}
    )

    assert response.json()["result"] == "accepted"
    assert service.stops == [("user_skip", 8_500)]


def test_stop_maps_a_plain_stop_to_a_non_user_interruption(
    client: TestClient, service: StubService
) -> None:
    """A client saying "stopped" must not be recorded as a skip."""

    client.post(f"{PREFIX}/stop", json={"end_reason": "stopped"})

    assert service.stops == [("pause_timeout", None)]


def test_stop_defaults_to_a_user_skip(
    client: TestClient, service: StubService
) -> None:
    client.post(f"{PREFIX}/stop", json={})

    assert service.stops == [("user_skip", None)]


def test_stop_rejects_a_grade_bearing_reason(
    client: TestClient, service: StubService
) -> None:
    """Clients report intent only; they may not declare completion or a grade."""

    for reason in ("completed", "good", "session_lost"):
        response = client.post(f"{PREFIX}/stop", json={"end_reason": reason})
        assert response.status_code == 400
    assert service.stops == []


def test_stop_rejects_a_negative_position(
    client: TestClient, service: StubService
) -> None:
    response = client.post(
        f"{PREFIX}/stop", json={"end_reason": "user_skip", "position_ms": -1}
    )

    assert response.status_code == 400


def test_stop_without_an_active_session_is_ignored(
    client: TestClient, service: StubService
) -> None:
    service.stop_result = False

    response = client.post(f"{PREFIX}/stop", json={"end_reason": "user_skip"})

    assert response.json()["result"] == "ignored"


# --------------------------------------------------------------------------
# Inspection endpoints
# --------------------------------------------------------------------------


def test_session_detail_returns_not_found_for_an_unknown_id(
    client: TestClient, repo: StubRepo
) -> None:
    response = client.get(f"{PREFIX}/{uuid4()}")

    assert response.status_code == 200
    assert response.json()["result"] == "not_found"
    assert response.json()["session"] is None


def test_session_detail_returns_the_row(client: TestClient, repo: StubRepo) -> None:
    repo.detail = {
        "play_session_id": str(uuid4()),
        "track_id": "spotify:track:aaa",
        "provisional_grade": "good",
        "sample_count": 41,
    }

    response = client.get(f"{PREFIX}/{uuid4()}")

    assert response.json()["result"] == "found"
    assert response.json()["session"]["provisional_grade"] == "good"
    assert response.json()["session"]["sample_count"] == 41


def test_session_detail_rejects_a_non_uuid(client: TestClient) -> None:
    assert client.get(f"{PREFIX}/not-a-uuid").status_code == 400


def test_status_route_is_not_shadowed_by_the_session_route(
    client: TestClient,
) -> None:
    """``/status`` must resolve to the status handler, not to a session id."""

    assert client.get(f"{PREFIX}/status").json()["enabled"] is False


def test_recent_returns_outcomes_and_the_grade_distribution(
    client: TestClient, repo: StubRepo
) -> None:
    repo.outcomes = [{"track_id": "spotify:track:aaa", "provisional_grade": "good"}]
    repo.distribution = [
        {"provisional_grade": "good", "unknown_reason": None, "n": 4},
        {"provisional_grade": "unknown", "unknown_reason": "low_coverage", "n": 2},
    ]

    response = client.get(f"{PREFIX}/recent", params={"driver_id": "driver_001"})

    body = response.json()
    assert body["driver_id"] == "driver_001"
    assert len(body["outcomes"]) == 1
    # The unknown-reason breakdown is what the Phase 1 acceptance check reads.
    assert body["grade_distribution"][1]["unknown_reason"] == "low_coverage"
    assert repo.list_args == {"driver_id": "driver_001", "limit": 20}


def test_recent_validates_the_limit(client: TestClient, repo: StubRepo) -> None:
    assert client.get(f"{PREFIX}/recent", params={"limit": 0}).status_code == 400
    assert client.get(f"{PREFIX}/recent", params={"limit": 500}).status_code == 400


# --------------------------------------------------------------------------
# Owner lease visibility (Phase B / B1)
#
# An operator has to be able to tell a healthy standby from a misconfigured
# instance. Both start no loop; only one of them is a problem.
# --------------------------------------------------------------------------


class StubLease:
    def __init__(self, *, held: bool, owner_id: str = "host:1:abcd") -> None:
        self._held = held
        self._owner_id = owner_id

    def status(self) -> dict[str, Any]:
        return {
            "owner_id": self._owner_id,
            "held": self._held,
            "lease_name": "loop_owner",
            "ttl_sec": 60.0,
            "heartbeat_sec": 10.0,
            "renew_failures": 0,
            "last_renewed_at_utc": None,
        }


def test_status_separates_standby_from_disabled(
    client: TestClient, monkeypatch: Any
) -> None:
    """Observation is configured on, but another process owns the lease.

    Reporting this as ``enabled: false`` would make a healthy standby look
    misconfigured, which is exactly the wrong thing to tell someone debugging a
    two-instance deployment.
    """

    from app.infra.settings import Settings

    monkeypatch.setattr(
        routes,
        "get_settings",
        lambda: Settings(_env_file=None, playback_observation_enabled=True),
    )
    monkeypatch.setattr(routes, "get_owner_lease", lambda: StubLease(held=False))

    body = client.get(f"{PREFIX}/status").json()

    assert body["enabled"] is True
    assert body["running"] is False
    assert body["owner"]["held"] is False


def test_status_reports_no_owner_when_observation_is_disabled(
    client: TestClient,
) -> None:
    """No lease is created at all in that case, so there is nothing to report."""

    body = client.get(f"{PREFIX}/status").json()

    assert body["enabled"] is False
    assert body["running"] is False
    assert body["owner"] is None


def test_status_reports_the_owner_while_running(
    client: TestClient, service: StubService, monkeypatch: Any
) -> None:
    monkeypatch.setattr(routes, "get_owner_lease", lambda: StubLease(held=True))

    body = client.get(f"{PREFIX}/status").json()

    assert body["enabled"] is True
    assert body["running"] is True
    assert body["owner"]["held"] is True
    assert body["owner"]["owner_id"] == "host:1:abcd"
