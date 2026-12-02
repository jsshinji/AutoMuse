"""Spotify login rejects post-login redirects to foreign hosts."""

from __future__ import annotations

import pytest
from fastapi.testclient import TestClient

from tan_recommender.app.main import app


@pytest.fixture
def client() -> TestClient:
    return TestClient(app)


def test_login_rejects_foreign_return_url(client: TestClient) -> None:
    response = client.get(
        "/v1/spotify/login",
        params={"driver_id": "driver_001", "return_url": "https://evil.example.com/"},
        follow_redirects=False,
    )
    assert response.status_code == 400
    assert "evil.example.com" in response.json()["detail"]
