from __future__ import annotations

import httpx

from app.infra.settings import Settings, get_settings


class RecommenderSpotifyTokenClient:
    """Read the driver's current Spotify access token from TAN_recommender."""

    def __init__(self, settings: Settings | None = None) -> None:
        self._settings = settings or get_settings()

    async def get_access_token(self, driver_id: str | None = None) -> str | None:
        effective_driver_id = driver_id or self._settings.spotify_default_driver_id
        try:
            async with httpx.AsyncClient(
                timeout=self._settings.recommender_timeout_ms / 1000
            ) as client:
                response = await client.get(
                    f"{self._settings.recommender_base_url}/v1/spotify/player-token",
                    params={"driver_id": effective_driver_id},
                )
                response.raise_for_status()
                payload = response.json()
        except (httpx.HTTPError, ValueError):
            return None

        if not isinstance(payload, dict) or not payload.get("available"):
            return None
        token = payload.get("access_token")
        return token if isinstance(token, str) and token else None
