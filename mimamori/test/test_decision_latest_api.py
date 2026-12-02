"""GET /poc/music/decision/latest: the full stored decision, read-only.

The repository is replaced with an in-memory fake so the lookup order
(database snapshot first, in-memory copy as fallback) is exercised without a
database.
"""

from __future__ import annotations

import pytest
from fastapi.testclient import TestClient

from app.infra import latest_decision
from app.infra.latest_decision import find_decision_response, latest_decision_store
from app.main import app
from app.schemas.response_models import (
    Decision,
    MusicDecisionResponse,
    MusicStrategy,
    PlaybackAction,
    Recommendation,
    ToolCallTrace,
    Trace,
)


def _response(context_id: str, target_effect: str = "calm_down") -> MusicDecisionResponse:
    return MusicDecisionResponse(
        context_id=context_id,
        decision=Decision(
            target_effect=target_effect,
            reason=["stress_score>=0.6", "highway"],
            confidence=0.82,
        ),
        music_strategy=MusicStrategy(
            tempo_bpm_range=(60, 85),
            energy_level="low",
            valence="positive",
            genre_bias=["jazz", "lofi"],
            avoid=["hard_metal"],
        ),
        recommendations=[
            Recommendation(
                track_id="spotify:track:latest001",
                title="Latest Track",
                artist="Latest Artist",
                why="calm tempo",
            )
        ],
        playback_action=PlaybackAction(
            action="play", autoplay=True, track_id="spotify:track:latest001"
        ),
        trace=Trace(
            rule_hits=["R-STRESS-HIGH"],
            tool_calls=[ToolCallTrace(name="recommender.decide", status="ok", latency_ms=120)],
        ),
    )


class FakeRepository:
    def __init__(self, rows: list[MusicDecisionResponse] | None = None) -> None:
        self.rows = rows or []

    async def get_latest_decision_response(self) -> MusicDecisionResponse | None:
        return self.rows[-1] if self.rows else None

    async def get_decision_response_by_context(
        self, context_id: str
    ) -> MusicDecisionResponse | None:
        return next((row for row in self.rows if row.context_id == context_id), None)


@pytest.fixture(autouse=True)
def _clean_store():
    latest_decision_store.clear()
    yield
    latest_decision_store.clear()


@pytest.fixture
def repository(monkeypatch: pytest.MonkeyPatch) -> FakeRepository:
    fake = FakeRepository()
    monkeypatch.setattr(latest_decision, "RecommendationRepository", lambda: fake)
    return fake


def test_latest_returns_the_full_decision(repository: FakeRepository) -> None:
    repository.rows.append(_response("ctx-a1-001"))
    client = TestClient(app)

    response = client.get("/poc/music/decision/latest")

    assert response.status_code == 200
    data = response.json()
    assert data["context_id"] == "ctx-a1-001"
    assert data["decision"]["reason"] == ["stress_score>=0.6", "highway"]
    assert data["decision"]["confidence"] == 0.82
    assert data["music_strategy"]["tempo_bpm_range"] == [60, 85]
    assert data["music_strategy"]["genre_bias"] == ["jazz", "lofi"]
    assert data["trace"]["rule_hits"] == ["R-STRESS-HIGH"]
    assert data["playback_action"]["autoplay"] is True


def test_latest_by_context_id(repository: FakeRepository) -> None:
    repository.rows.extend([_response("ctx-a1-old"), _response("ctx-a1-new", "refresh_up")])
    client = TestClient(app)

    response = client.get("/poc/music/decision/latest", params={"context_id": "ctx-a1-old"})

    assert response.status_code == 200
    assert response.json()["context_id"] == "ctx-a1-old"
    assert response.json()["decision"]["target_effect"] == "calm_down"


def test_latest_returns_404_when_nothing_is_stored(repository: FakeRepository) -> None:
    client = TestClient(app)

    assert client.get("/poc/music/decision/latest").status_code == 404
    assert (
        client.get("/poc/music/decision/latest", params={"context_id": "ctx-none"}).status_code
        == 404
    )


def test_latest_rejects_an_empty_context_id(repository: FakeRepository) -> None:
    client = TestClient(app)

    response = client.get("/poc/music/decision/latest", params={"context_id": ""})

    # The app maps request validation errors to 400 (app/api/errors.py).
    assert response.status_code == 400


@pytest.mark.asyncio
async def test_memory_copy_is_the_fallback_without_a_database() -> None:
    latest_decision_store.save(_response("ctx-a1-memory"))
    empty = FakeRepository()

    newest = await find_decision_response(repository=empty)
    same = await find_decision_response("ctx-a1-memory", repository=empty)
    other = await find_decision_response("ctx-a1-other", repository=empty)

    assert newest is not None and newest.context_id == "ctx-a1-memory"
    assert same is not None and same.context_id == "ctx-a1-memory"
    # A context lookup never answers with a different decision.
    assert other is None


@pytest.mark.asyncio
async def test_database_snapshot_wins_over_the_memory_copy() -> None:
    latest_decision_store.save(_response("ctx-a1-memory"))
    stored = FakeRepository([_response("ctx-a1-db")])

    newest = await find_decision_response(repository=stored)

    assert newest is not None and newest.context_id == "ctx-a1-db"
