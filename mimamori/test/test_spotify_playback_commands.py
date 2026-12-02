from __future__ import annotations

import pytest

from app.adapters import spotify_client as spotify_client_module


class FakeCommandResponse:
    def __init__(self, status_code: int) -> None:
        self.status_code = status_code


def _client_answering(status_code: int):
    class Client:
        def __init__(self, *args, **kwargs) -> None:
            pass

        async def __aenter__(self):
            return self

        async def __aexit__(self, *args) -> None:
            return None

        async def put(self, *args, **kwargs) -> FakeCommandResponse:
            return FakeCommandResponse(status_code)

    return Client


async def _play(monkeypatch, status_code: int) -> tuple[bool, int, str, str]:
    monkeypatch.setattr(spotify_client_module.httpx, "AsyncClient", _client_answering(status_code))
    return await spotify_client_module.SpotifyClient().start_playback(
        device_id="device-1", track_id="track-1", access_token="remote-token"
    )


async def _pause(monkeypatch, status_code: int) -> tuple[bool, int, str, str]:
    monkeypatch.setattr(spotify_client_module.httpx, "AsyncClient", _client_answering(status_code))
    return await spotify_client_module.SpotifyClient().pause_playback(
        device_id="device-1", access_token="remote-token"
    )


@pytest.mark.asyncio
@pytest.mark.parametrize("status_code", [200, 202, 204])
async def test_play_and_pause_accept_every_spotify_success_code(monkeypatch, status_code: int) -> None:
    # Spotify documents 204 for player commands but also answers 200 or 202.
    for command in (_play, _pause):
        ok, _, provider_status, message = await command(monkeypatch, status_code)

        assert ok is True
        assert provider_status == "success"
        assert "failed" not in message


@pytest.mark.asyncio
@pytest.mark.parametrize(
    ("status_code", "provider_status"),
    [(401, "unauthorized"), (404, "invalid_device"), (429, "rate_limited"), (500, "error")],
)
async def test_play_and_pause_report_spotify_errors(
    monkeypatch, status_code: int, provider_status: str
) -> None:
    for command in (_play, _pause):
        ok, _, status, message = await command(monkeypatch, status_code)

        assert ok is False
        assert status == provider_status
        assert message.endswith(f"failed with HTTP {status_code}")
