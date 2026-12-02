"""B-I-01: health check."""

from __future__ import annotations

from fastapi.testclient import TestClient

from tan_recommender.app.main import app


def test_healthz_ok() -> None:
    client = TestClient(app)
    response = client.get("/healthz")
    assert response.status_code == 200
    assert response.json() == {"status": "ok"}


def test_app_title() -> None:
    assert app.title == "EOS Music Recommender Service"
