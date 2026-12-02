from __future__ import annotations

import httpx
import pytest

from app.adapters import recommender_spotify_token_client
from app.adapters import spotify_client as spotify_client_module
from app.adapters.recommender_spotify_token_client import RecommenderSpotifyTokenClient
from app.adapters.spotify_client import SpotifyPlayerState
from app.adapters.spotify_player_state_client import SpotifyPlayerStateClient
from app.infra.settings import Settings


class FakeResponse:
    def __init__(self, payload: object, *, status_code: int = 200) -> None:
        self._payload = payload
        self.status_code = status_code

    def raise_for_status(self) -> None:
        if self.status_code >= 400:
            request = httpx.Request("GET", "http://recommender/v1/spotify/player-token")
            response = httpx.Response(self.status_code, request=request)
            raise httpx.HTTPStatusError("token request failed", request=request, response=response)

    def json(self) -> object:
        return self._payload


class FakeAsyncClient:
    response = FakeResponse({"available": False})
    last_params: dict[str, str] | None = None

    def __init__(self, *args, **kwargs) -> None:
        pass

    async def __aenter__(self) -> FakeAsyncClient:
        return self

    async def __aexit__(self, *args) -> None:
        return None

    async def get(self, url: str, *, params: dict[str, str]) -> FakeResponse:
        self.__class__.last_params = params
        return self.__class__.response


@pytest.mark.asyncio
async def test_token_client_returns_recommender_token_for_default_driver(monkeypatch) -> None:
    FakeAsyncClient.response = FakeResponse(
        {"available": True, "access_token": "remote-token", "source": "oauth"}
    )
    monkeypatch.setattr(recommender_spotify_token_client.httpx, "AsyncClient", FakeAsyncClient)
    client = RecommenderSpotifyTokenClient(
        Settings(recommender_base_url="http://recommender", spotify_default_driver_id="driver-x")
    )

    token = await client.get_access_token()

    assert token == "remote-token"
    assert FakeAsyncClient.last_params == {"driver_id": "driver-x"}


@pytest.mark.asyncio
@pytest.mark.parametrize(
    "payload",
    [
        {"available": False},
        {"available": True, "access_token": ""},
        {"available": True, "access_token": 123},
        [],
    ],
)
async def test_token_client_rejects_unavailable_or_malformed_tokens(
    monkeypatch, payload: object
) -> None:
    FakeAsyncClient.response = FakeResponse(payload)
    monkeypatch.setattr(recommender_spotify_token_client.httpx, "AsyncClient", FakeAsyncClient)

    assert await RecommenderSpotifyTokenClient(Settings()).get_access_token() is None


@pytest.mark.asyncio
async def test_token_client_returns_none_when_recommender_rejects_request(monkeypatch) -> None:
    FakeAsyncClient.response = FakeResponse({"detail": "unavailable"}, status_code=503)
    monkeypatch.setattr(recommender_spotify_token_client.httpx, "AsyncClient", FakeAsyncClient)

    assert await RecommenderSpotifyTokenClient(Settings()).get_access_token() is None


class FakeTokenClient:
    async def get_access_token(self, driver_id: str | None = None) -> str | None:
        return "remote-token"


class FakeSpotifyClient:
    def __init__(self) -> None:
        self.received_token: str | None = None

    async def get_player_state(self, access_token: str | None = None) -> SpotifyPlayerState:
        self.received_token = access_token
        return SpotifyPlayerState(reachable=True, is_playing=False)


@pytest.mark.asyncio
async def test_player_state_client_passes_remote_token_to_spotify() -> None:
    spotify = FakeSpotifyClient()
    client = SpotifyPlayerStateClient(
        token_client=FakeTokenClient(),  # type: ignore[arg-type]
        spotify=spotify,  # type: ignore[arg-type]
    )

    state = await client.get_player_state()

    assert state.reachable is True
    assert spotify.received_token == "remote-token"


class FakeSpotifyResponse:
    status_code = 204


class FakeSpotifyAsyncClient:
    def __init__(self, *args, **kwargs) -> None:
        pass

    async def __aenter__(self) -> FakeSpotifyAsyncClient:
        return self

    async def __aexit__(self, *args) -> None:
        return None

    async def get(self, *args, **kwargs) -> FakeSpotifyResponse:
        return FakeSpotifyResponse()


@pytest.mark.asyncio
async def test_spotify_204_marks_the_active_device_as_unavailable(monkeypatch) -> None:
    monkeypatch.setattr(spotify_client_module.httpx, "AsyncClient", FakeSpotifyAsyncClient)

    state = await spotify_client_module.SpotifyClient().get_player_state(
        access_token="remote-token"
    )

    assert state.reachable is True
    assert state.is_playing is False
    assert state.device_available is False
    assert state.unreachable_reason is None


# --------------------------------------------------------------------------
# Active device extraction (Phase B / B3)
#
# GET /me/player already carries the device; reading it here costs no extra
# Spotify call and gives the one device the driver is actually listening on,
# which is what a switch has to target.
# --------------------------------------------------------------------------


class FakeJsonResponse:
    status_code = 200

    def __init__(self, payload: object) -> None:
        self._payload = payload

    def json(self) -> object:
        return self._payload


def _client_returning(payload: object):
    class Client:
        def __init__(self, *args, **kwargs) -> None:
            pass

        async def __aenter__(self):
            return self

        async def __aexit__(self, *args) -> None:
            return None

        async def get(self, *args, **kwargs) -> FakeJsonResponse:
            return FakeJsonResponse(payload)

    return Client


def _payload(device: object) -> dict:
    return {
        "is_playing": True,
        "progress_ms": 12_000,
        "device": device,
        "item": {"id": "abc", "uri": "spotify:track:abc", "duration_ms": 200_000},
    }


@pytest.mark.asyncio
async def test_the_active_device_id_is_read(monkeypatch) -> None:
    monkeypatch.setattr(
        spotify_client_module.httpx,
        "AsyncClient",
        _client_returning(_payload({"id": "web-sdk-device-001", "name": "Edge"})),
    )

    state = await spotify_client_module.SpotifyClient().get_player_state(
        access_token="remote-token"
    )

    assert state.device_available is True
    assert state.device_id == "web-sdk-device-001"


@pytest.mark.asyncio
async def test_a_204_reports_no_device_id(monkeypatch) -> None:
    monkeypatch.setattr(spotify_client_module.httpx, "AsyncClient", FakeSpotifyAsyncClient)

    state = await spotify_client_module.SpotifyClient().get_player_state(
        access_token="remote-token"
    )

    assert state.device_available is False
    assert state.device_id is None


@pytest.mark.asyncio
@pytest.mark.parametrize(
    "device",
    [None, {}, {"name": "Edge"}, {"id": None}, {"id": ""}, "not-an-object"],
)
async def test_a_missing_or_malformed_device_block_is_tolerated(
    monkeypatch, device: object
) -> None:
    """Playback is still observable without knowing the device; only switching
    needs it, so a missing block must not make the whole reading unusable."""

    monkeypatch.setattr(
        spotify_client_module.httpx, "AsyncClient", _client_returning(_payload(device))
    )

    state = await spotify_client_module.SpotifyClient().get_player_state(
        access_token="remote-token"
    )

    assert state.reachable is True
    assert state.is_playing is True
    assert state.device_id is None
