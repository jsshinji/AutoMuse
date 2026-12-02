from __future__ import annotations

from dataclasses import dataclass

from app.adapters.recommender_spotify_token_client import RecommenderSpotifyTokenClient
from app.adapters.spotify_client import SpotifyClient


@dataclass
class PlayerCommandResult:
    ok: bool
    latency_ms: int
    provider_status: str
    message: str


class PlayerClient:
    def __init__(self) -> None:
        self._spotify = SpotifyClient()
        self._tokens = RecommenderSpotifyTokenClient()

    async def play(
        self,
        device_id: str,
        track_id: str,
        driver_id: str | None = None,
    ) -> PlayerCommandResult:
        access_token = await self._tokens.get_access_token(driver_id)
        ok, latency, provider_status, message = await self._spotify.start_playback(
            device_id=device_id,
            track_id=track_id,
            access_token=access_token,
        )
        return PlayerCommandResult(
            ok=ok,
            latency_ms=latency,
            provider_status=provider_status,
            message=message,
        )

    async def pause(
        self,
        device_id: str,
        driver_id: str | None = None,
    ) -> PlayerCommandResult:
        access_token = await self._tokens.get_access_token(driver_id)
        ok, latency, provider_status, message = await self._spotify.pause_playback(
            device_id,
            access_token=access_token,
        )
        return PlayerCommandResult(
            ok=ok,
            latency_ms=latency,
            provider_status=provider_status,
            message=message,
        )

    async def switch(
        self,
        device_id: str,
        track_id: str,
        driver_id: str | None = None,
    ) -> PlayerCommandResult:
        return await self.play(
            device_id=device_id,
            track_id=track_id,
            driver_id=driver_id,
        )
