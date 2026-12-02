"""B-I-05: ingestion endpoints moved to the external pipeline return 410."""

from __future__ import annotations

import pytest
from fastapi.testclient import TestClient

from tan_recommender.app.main import app


@pytest.fixture
def client() -> TestClient:
    return TestClient(app)


def test_user_spotify_sync_returns_410(client: TestClient) -> None:
    response = client.post(
        "/v1/users/driver_001/spotify/sync",
        json={"driver_id": "driver_001", "sources": ["recently_played"], "limit": 50},
    )
    assert response.status_code == 410
    assert response.json()["detail"]["code"] == "INGEST_MOVED_TO_EXTERNAL_PIPELINE"


def test_debug_user_spotify_sync_returns_410(client: TestClient) -> None:
    response = client.post(
        "/v1/debug/users/driver_001/spotify/sync",
        json={"driver_id": "driver_001"},
    )
    assert response.status_code == 410
    assert response.json()["detail"]["code"] == "INGEST_MOVED_TO_EXTERNAL_PIPELINE"


def test_track_features_build_returns_410(client: TestClient) -> None:
    response = client.post("/v1/track-features/build", json={"limit": 100})
    assert response.status_code == 410
    assert response.json()["detail"]["code"] == "INGEST_MOVED_TO_EXTERNAL_PIPELINE"
