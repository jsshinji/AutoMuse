from __future__ import annotations

import logging
import time
from dataclasses import dataclass

import httpx

from app.infra.settings import get_settings
from app.schemas.player_models import SpotifyTrackMetadata


logger = logging.getLogger(__name__)


@dataclass(frozen=True, slots=True)
class SpotifyPlayerState:
    """Current player state as read from ``GET /me/player``.

    ``reachable`` false means the state could not be read and nothing about
    playback may be inferred. That is deliberately distinct from a reachable
    player with nothing loaded, and unlike the other methods on this client
    there is no mock fallback: fabricating player state would fabricate
    playback measurements.
    """

    reachable: bool
    is_playing: bool = False
    track_id: str | None = None
    progress_ms: int | None = None
    duration_ms: int | None = None
    # False means Spotify answered but reports no active playback device
    # (GET /me/player returned 204). That differs from both an API failure and
    # a reachable device whose playback is merely paused.
    device_available: bool | None = None
    # The device currently playing. Already present in the /me/player payload,
    # so reading it costs nothing, and it is a better switch target than the
    # device list: it is by definition the one the driver is listening to.
    device_id: str | None = None
    unreachable_reason: str | None = None


def _spotify_track_uri(track_id: str) -> str:
    return track_id if track_id.startswith("spotify:track:") else f"spotify:track:{track_id}"


def _provider_status(status_code: int) -> str:
    if status_code in {200, 202, 204}:
        return "success"
    if status_code == 401:
        return "unauthorized"
    if status_code == 404:
        return "invalid_device"
    if status_code == 429:
        return "rate_limited"
    return "error"


def _optional_int(value: object) -> int | None:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return None
    return int(value)


class SpotifyClient:
    def __init__(self) -> None:
        self._settings = get_settings()

    def _access_token(self) -> str | None:
        return self._settings.spotify_token

    def _headers(self, access_token: str | None = None) -> dict[str, str]:
        token = access_token or self._access_token() or ""
        return {"Authorization": f"Bearer {token}"} if token else {}

    async def get_player_state(
        self,
        access_token: str | None = None,
    ) -> SpotifyPlayerState:
        token = access_token or self._access_token()
        if not token:
            return SpotifyPlayerState(reachable=False, unreachable_reason="no_token")

        try:
            async with httpx.AsyncClient(timeout=3.0) as client:
                response = await client.get(
                    f"{self._settings.spotify_base_url}/me/player",
                    headers=self._headers(access_token=token),
                )
        except httpx.TimeoutException:
            return SpotifyPlayerState(reachable=False, unreachable_reason="timeout")
        except httpx.HTTPError as exc:
            logger.debug("spotify player state request failed: %s", exc)
            return SpotifyPlayerState(reachable=False, unreachable_reason="transport")

        # 204 means no active device. The API itself is reachable, but an
        # active observation session should treat the vanished device as lost
        # rather than as an ordinary pause.
        if response.status_code == 204:
            return SpotifyPlayerState(
                reachable=True,
                is_playing=False,
                device_available=False,
            )
        if response.status_code != 200:
            return SpotifyPlayerState(
                reachable=False,
                unreachable_reason=_provider_status(response.status_code),
            )

        try:
            payload = response.json()
        except ValueError:
            return SpotifyPlayerState(reachable=False, unreachable_reason="invalid_payload")
        if not isinstance(payload, dict):
            return SpotifyPlayerState(reachable=False, unreachable_reason="invalid_payload")

        item = payload.get("item")
        item = item if isinstance(item, dict) else {}
        track_uri = str(item.get("uri") or "")
        if not track_uri and item.get("id"):
            track_uri = _spotify_track_uri(str(item["id"]))

        device = payload.get("device")
        device = device if isinstance(device, dict) else {}
        device_id = device.get("id")

        return SpotifyPlayerState(
            reachable=True,
            is_playing=bool(payload.get("is_playing")),
            track_id=track_uri or None,
            progress_ms=_optional_int(payload.get("progress_ms")),
            duration_ms=_optional_int(item.get("duration_ms")),
            device_available=True,
            device_id=str(device_id) if device_id else None,
        )

    async def resolve_track(
        self,
        title: str,
        artist: str | None = None,
        album: str | None = None,
        market: str = "JP",
        limit: int = 5,
    ) -> list[SpotifyTrackMetadata]:
        if not self._access_token():
            return [
                SpotifyTrackMetadata(
                    track_uri="spotify:track:001",
                    title=title,
                    artist=artist or "mock_artist",
                    album=album,
                    image_url=None,
                    external_url=None,
                    source="mock",
                )
            ][:limit]

        query_parts = [f'track:"{title}"']
        if artist:
            query_parts.append(f'artist:"{artist}"')
        if album:
            query_parts.append(f'album:"{album}"')

        items = await self._search_track_items(
            query=" ".join(query_parts),
            market=market,
            limit=limit,
        )
        if not items and artist:
            items = await self._search_track_items(query=title, market=market, limit=limit)

        return [self._to_track_metadata(item) for item in items]

    async def _search_track_items(
        self,
        query: str,
        market: str,
        limit: int,
    ) -> list[dict[str, object]]:
        async with httpx.AsyncClient(timeout=3.0) as client:
            response = await client.get(
                f"{self._settings.spotify_base_url}/search",
                params={"q": query, "type": "track", "market": market, "limit": limit},
                headers=self._headers(),
            )
            response.raise_for_status()
            data = response.json()
            items = data.get("tracks", {}).get("items", [])
            return items if isinstance(items, list) else []

    def _to_track_metadata(self, item: dict[str, object]) -> SpotifyTrackMetadata:
        artists = item.get("artists", [])
        album = item.get("album", {})
        album_name = album.get("name") if isinstance(album, dict) else None
        images = album.get("images", []) if isinstance(album, dict) else []
        image_url = None
        if images and isinstance(images[0], dict):
            image_url = images[0].get("url")
        external_urls = item.get("external_urls", {})
        external_url = external_urls.get("spotify") if isinstance(external_urls, dict) else None

        return SpotifyTrackMetadata(
            track_uri=str(item.get("uri") or ""),
            title=str(item.get("name") or ""),
            artist=", ".join(str(a.get("name") or "") for a in artists if isinstance(a, dict)),
            album=str(album_name) if album_name else None,
            image_url=str(image_url) if image_url else None,
            external_url=str(external_url) if external_url else None,
            source="spotify",
        )

    async def start_playback(
        self,
        device_id: str,
        track_id: str,
        access_token: str | None = None,
    ) -> tuple[bool, int, str, str]:
        token = access_token or self._access_token()
        if not token:
            return True, 0, "success", "mock playback started"

        start = time.perf_counter()
        try:
            async with httpx.AsyncClient(timeout=5.0) as client:
                response = await client.put(
                    f"{self._settings.spotify_base_url}/me/player/play",
                    params={"device_id": device_id} if device_id else None,
                    json={"uris": [_spotify_track_uri(track_id)]},
                    headers=self._headers(access_token=token),
                )
        except httpx.TimeoutException:
            return False, int((time.perf_counter() - start) * 1000), "timeout", "Spotify timed out"
        except httpx.HTTPError as exc:
            return False, int((time.perf_counter() - start) * 1000), "error", str(exc)

        latency = int((time.perf_counter() - start) * 1000)
        provider_status = _provider_status(response.status_code)
        # Spotify answers player commands with 204, but may also send 200 or 202.
        ok = provider_status == "success"
        return (
            ok,
            latency,
            provider_status,
            "Spotify playback command sent"
            if ok
            else f"Spotify playback failed with HTTP {response.status_code}",
        )

    async def pause_playback(
        self,
        device_id: str,
        access_token: str | None = None,
    ) -> tuple[bool, int, str, str]:
        token = access_token or self._access_token()
        if not token:
            return True, 0, "success", "mock playback paused"

        start = time.perf_counter()
        try:
            async with httpx.AsyncClient(timeout=5.0) as client:
                response = await client.put(
                    f"{self._settings.spotify_base_url}/me/player/pause",
                    params={"device_id": device_id} if device_id else None,
                    headers=self._headers(access_token=token),
                )
        except httpx.TimeoutException:
            return False, int((time.perf_counter() - start) * 1000), "timeout", "Spotify timed out"
        except httpx.HTTPError as exc:
            return False, int((time.perf_counter() - start) * 1000), "error", str(exc)

        latency = int((time.perf_counter() - start) * 1000)
        provider_status = _provider_status(response.status_code)
        # Spotify answers player commands with 204, but may also send 200 or 202.
        ok = provider_status == "success"
        return (
            ok,
            latency,
            provider_status,
            "Spotify pause command sent"
            if ok
            else f"Spotify pause failed with HTTP {response.status_code}",
        )
