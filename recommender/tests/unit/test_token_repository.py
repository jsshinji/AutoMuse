"""B-U-07: Spotify token snapshot semantics and in-memory DB fallback."""

from __future__ import annotations

from datetime import datetime, timedelta, timezone

import pytest
from sqlalchemy.exc import OperationalError

import tan_recommender.infrastructure.repositories.spotify_token_repository as repo_mod
from tan_recommender.infrastructure.repositories.spotify_token_repository import (
    SpotifyTokenRepository,
    SpotifyTokenSnapshot,
)


def _snapshot(driver_id: str, expires_at) -> SpotifyTokenSnapshot:
    return SpotifyTokenSnapshot(
        driver_id=driver_id,
        access_token="tok",
        token_type="Bearer",
        scope="streaming",
        expires_at=expires_at,
        refresh_token="refresh",
    )


def test_no_expiry_is_not_expired() -> None:
    snap = _snapshot("d", None)
    assert snap.is_expired is False
    assert snap.expires_in is None


def test_future_expiry_is_not_expired() -> None:
    snap = _snapshot("d", datetime.now(timezone.utc) + timedelta(hours=1))
    assert snap.is_expired is False
    assert snap.expires_in is not None and snap.expires_in > 0


def test_past_expiry_is_expired() -> None:
    snap = _snapshot("d", datetime.now(timezone.utc) - timedelta(hours=1))
    assert snap.is_expired is True
    assert snap.expires_in == 0


def test_expiry_within_30s_grace_is_expired() -> None:
    # is_expired uses a +30s grace window.
    snap = _snapshot("d", datetime.now(timezone.utc) + timedelta(seconds=10))
    assert snap.is_expired is True


def _raise_engine() -> object:
    raise OperationalError("connect", {}, Exception("no db"))


@pytest.mark.asyncio
async def test_memory_fallback_save_and_load(monkeypatch: pytest.MonkeyPatch) -> None:
    # When the DB is unavailable, tokens are kept in process memory.
    monkeypatch.setattr(repo_mod, "get_engine", _raise_engine)
    repo = SpotifyTokenRepository()

    snap = _snapshot("driver_mem_test", datetime.now(timezone.utc) + timedelta(hours=1))
    await repo.save_snapshot(snap)

    loaded = await repo.get_snapshot("driver_mem_test")
    assert loaded is not None
    assert loaded.access_token == "tok"


@pytest.mark.asyncio
async def test_get_access_token_none_when_expired(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(repo_mod, "get_engine", _raise_engine)
    repo = SpotifyTokenRepository()

    expired = _snapshot("driver_exp_test", datetime.now(timezone.utc) - timedelta(hours=1))
    await repo.save_snapshot(expired)

    assert await repo.get_access_token("driver_exp_test") is None
