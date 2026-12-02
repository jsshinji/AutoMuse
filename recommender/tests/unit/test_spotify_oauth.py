"""B-U-06: Spotify OAuth state store, authorization URL, player-token sourcing."""

from __future__ import annotations

from datetime import datetime, timedelta, timezone
from types import SimpleNamespace
from unittest.mock import AsyncMock

import httpx
import pytest

from tan_recommender.application import spotify_oauth
from tan_recommender.application.spotify_oauth import (
    InMemoryOAuthStateStore,
    InvalidReturnUrlError,
    SpotifyOAuthConfigError,
    SpotifyOAuthService,
    validate_return_url,
)
from tan_recommender.infrastructure.repositories.spotify_token_repository import (
    SpotifyTokenSnapshot,
)


# --- state store ------------------------------------------------------------

def test_state_store_create_and_consume() -> None:
    store = InMemoryOAuthStateStore()
    state = store.create(driver_id="driver_001", return_url="http://x")
    consumed = store.consume(state)
    assert consumed is not None
    assert consumed.driver_id == "driver_001"
    assert consumed.return_url == "http://x"


def test_state_store_consume_is_one_shot() -> None:
    store = InMemoryOAuthStateStore()
    state = store.create(driver_id="d", return_url=None)
    assert store.consume(state) is not None
    assert store.consume(state) is None


def test_state_store_consume_unknown_or_none() -> None:
    store = InMemoryOAuthStateStore()
    assert store.consume(None) is None
    assert store.consume("nope") is None


class _FakeClock:
    def __init__(self) -> None:
        self.now = 1000.0

    def __call__(self) -> float:
        return self.now


def test_state_store_rejects_expired_state() -> None:
    clock = _FakeClock()
    store = InMemoryOAuthStateStore(ttl_seconds=600, clock=clock)
    state = store.create(driver_id="d", return_url=None)
    clock.now += 601
    assert store.consume(state) is None


def test_state_store_purges_expired_states_on_create() -> None:
    clock = _FakeClock()
    store = InMemoryOAuthStateStore(ttl_seconds=600, clock=clock)
    for _ in range(5):
        store.create(driver_id="d", return_url=None)
    clock.now += 601
    store.create(driver_id="d", return_url=None)
    assert len(store._states) == 1


def test_state_store_evicts_oldest_when_full() -> None:
    store = InMemoryOAuthStateStore(max_entries=3)
    first = store.create(driver_id="d1", return_url=None)
    others = [store.create(driver_id=f"d{i}", return_url=None) for i in range(2, 5)]
    assert len(store._states) == 3
    assert store.consume(first) is None
    assert all(store.consume(state) is not None for state in others)


# --- return_url allow-list ---------------------------------------------------

_REDIRECT_URI = "http://192.168.1.20:18090/v1/spotify/callback"


@pytest.mark.parametrize(
    "url",
    [
        "http://127.0.0.1:18080/poc/music/player/test",
        "http://localhost:18080/poc/music/player/test?driver_id=d",
        "http://[::1]:18080/x",
        "https://192.168.1.20/back",
    ],
)
def test_return_url_accepts_loopback_and_own_host(url: str) -> None:
    assert validate_return_url(url, redirect_uri=_REDIRECT_URI) == url


@pytest.mark.parametrize(
    "url",
    [
        "https://evil.example.com/phish",
        "http://127.0.0.1.evil.example.com/",
        "javascript:alert(1)",
        "//evil.example.com/x",
        "/relative/path",
        "ftp://127.0.0.1/x",
    ],
)
def test_return_url_rejects_other_hosts_and_schemes(url: str) -> None:
    with pytest.raises(InvalidReturnUrlError):
        validate_return_url(url, redirect_uri=_REDIRECT_URI)


def test_return_url_blank_means_none() -> None:
    assert validate_return_url(None, redirect_uri=_REDIRECT_URI) is None
    assert validate_return_url("  ", redirect_uri=_REDIRECT_URI) is None


# --- authorization URL ------------------------------------------------------

def _configured_settings(**overrides) -> SimpleNamespace:
    base = dict(
        spotify_client_id="client123",
        spotify_client_secret="secret456",
        spotify_redirect_uri="http://127.0.0.1:18090/v1/spotify/callback",
        spotify_scope="streaming",
        spotify_accounts_base_url="https://accounts.spotify.com",
        spotify_token=None,
    )
    base.update(overrides)
    return SimpleNamespace(**base)


def test_build_authorization_url_includes_client_and_state() -> None:
    svc = SpotifyOAuthService()
    svc._settings = _configured_settings()
    url = svc.build_authorization_url(driver_id="driver_001", return_url=None)
    assert url.startswith("https://accounts.spotify.com/authorize?")
    assert "client_id=client123" in url
    assert "state=" in url


def test_build_authorization_url_rejects_foreign_return_url() -> None:
    svc = SpotifyOAuthService()
    svc._settings = _configured_settings()
    with pytest.raises(InvalidReturnUrlError):
        svc.build_authorization_url(
            driver_id="driver_001",
            return_url="https://evil.example.com/",
        )


def test_build_authorization_url_raises_when_unconfigured() -> None:
    svc = SpotifyOAuthService()
    svc._settings = _configured_settings(spotify_client_id=None)
    with pytest.raises(SpotifyOAuthConfigError):
        svc.build_authorization_url(driver_id="d", return_url=None)


# --- player token sourcing --------------------------------------------------

@pytest.mark.asyncio
async def test_player_token_falls_back_to_static_env() -> None:
    svc = SpotifyOAuthService()
    svc._settings = _configured_settings(spotify_token="static-token-xyz")
    svc.refresh_if_needed = AsyncMock(return_value=None)  # type: ignore[method-assign]

    token = await svc.get_player_token("driver_001")
    assert token.available is True
    assert token.source == "static_env"
    assert token.access_token == "static-token-xyz"


def _expired_snapshot() -> SpotifyTokenSnapshot:
    return SpotifyTokenSnapshot(
        driver_id="driver_001",
        access_token="old-access",
        token_type="Bearer",
        scope="streaming",
        expires_at=datetime.now(timezone.utc) - timedelta(minutes=5),
        refresh_token="refresh-abc",
    )


def _patch_accounts(monkeypatch: pytest.MonkeyPatch, handler) -> None:
    real_client = httpx.AsyncClient

    def factory(*args, **kwargs):
        kwargs["transport"] = httpx.MockTransport(handler)
        return real_client(*args, **kwargs)

    monkeypatch.setattr(spotify_oauth.httpx, "AsyncClient", factory)


@pytest.mark.asyncio
@pytest.mark.parametrize(
    "handler",
    [
        lambda request: httpx.Response(400, json={"error": "invalid_grant"}),
        lambda request: httpx.Response(200, text="not json"),
    ],
)
async def test_player_token_falls_back_when_refresh_fails(
    monkeypatch: pytest.MonkeyPatch, handler
) -> None:
    _patch_accounts(monkeypatch, handler)
    svc = SpotifyOAuthService()
    svc._settings = _configured_settings(spotify_token="static-token-xyz")
    svc._tokens = SimpleNamespace(get_snapshot=AsyncMock(return_value=_expired_snapshot()))

    token = await svc.get_player_token("driver_001")
    assert token.available is True
    assert token.source == "static_env"


@pytest.mark.asyncio
async def test_player_token_unavailable_when_refresh_transport_fails(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        raise httpx.ConnectError("down", request=request)

    _patch_accounts(monkeypatch, handler)
    svc = SpotifyOAuthService()
    svc._settings = _configured_settings(spotify_token=None)
    svc._tokens = SimpleNamespace(get_snapshot=AsyncMock(return_value=_expired_snapshot()))

    token = await svc.get_player_token("driver_001")
    assert token.available is False
    assert token.source == "none"


@pytest.mark.asyncio
async def test_refresh_skipped_when_oauth_unconfigured() -> None:
    svc = SpotifyOAuthService()
    svc._settings = _configured_settings(spotify_client_secret=None)
    svc._tokens = SimpleNamespace(get_snapshot=AsyncMock(return_value=_expired_snapshot()))

    assert await svc.refresh_if_needed("driver_001") is None


@pytest.mark.asyncio
async def test_player_token_unavailable_when_no_source() -> None:
    svc = SpotifyOAuthService()
    svc._settings = _configured_settings(spotify_token=None)
    svc.refresh_if_needed = AsyncMock(return_value=None)  # type: ignore[method-assign]

    token = await svc.get_player_token("driver_001")
    assert token.available is False
    assert token.source == "none"
