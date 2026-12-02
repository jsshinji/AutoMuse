"""The shared engine must keep bind parameters out of exception text."""

from __future__ import annotations

import pytest
from sqlalchemy import exc

from tan_recommender.infrastructure import db


@pytest.fixture
def fresh_engine(monkeypatch: pytest.MonkeyPatch):
    monkeypatch.setattr(db, "_engine", None)
    engine = db.get_engine()
    yield engine
    monkeypatch.setattr(db, "_engine", None)


def test_engine_hides_bind_parameters(fresh_engine) -> None:
    assert fresh_engine.sync_engine.hide_parameters is True


def test_statement_error_text_omits_token_values(fresh_engine) -> None:
    error = exc.DBAPIError.instance(
        "INSERT INTO music_spotify_token (access_token) VALUES (:access_token)",
        {"access_token": "secret-access-token"},
        Exception("relation does not exist"),
        Exception,
        hide_parameters=fresh_engine.sync_engine.hide_parameters,
    )
    assert "secret-access-token" not in str(error)
