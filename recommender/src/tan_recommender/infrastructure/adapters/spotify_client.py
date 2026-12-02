from __future__ import annotations

import asyncio
import logging
from typing import Any

import httpx

from tan_recommender.infrastructure.settings import get_settings
from tan_recommender.infrastructure.repositories.spotify_token_repository import (
    SpotifyTokenRepository,
)


logger = logging.getLogger(__name__)


def _spotify_track_uri(track_id: str) -> str:
    return track_id if track_id.startswith("spotify:track:") else f"spotify:track:{track_id}"


def _safe_list(value: object) -> list[object]:
    return value if isinstance(value, list) else []


def _spotify_track_dict(item: dict[str, Any], source: str = "spotify") -> dict[str, Any] | None:
    track_uri = str(item.get("uri") or "")
    track_id = str(item.get("id") or "")
    if not track_uri and track_id:
        track_uri = _spotify_track_uri(track_id)
    title = str(item.get("name") or "")
    artists = [artist for artist in _safe_list(item.get("artists")) if isinstance(artist, dict)]
    artist_names = [str(artist.get("name") or "") for artist in artists if artist.get("name")]
    artist_ids = [str(artist.get("uri") or artist.get("id") or "") for artist in artists]
    artist_ids = [artist_id for artist_id in artist_ids if artist_id]

    if not track_uri or not title or not artist_names:
        return None

    album = item.get("album")
    album_name = album.get("name") if isinstance(album, dict) else None
    images = album.get("images", []) if isinstance(album, dict) else []
    image_url = None
    if images and isinstance(images[0], dict):
        image_url = images[0].get("url")
    external_urls = item.get("external_urls", {})
    external_url = external_urls.get("spotify") if isinstance(external_urls, dict) else None

    return {
        "track_id": track_uri,
        "title": title,
        "artist": ", ".join(artist_names),
        "artist_ids": artist_ids,
        "album": str(album_name) if album_name else None,
        "image_url": str(image_url) if image_url else None,
        "external_url": str(external_url) if external_url else None,
        "source": source,
    }


def _mock_track(
    track_id: str,
    title: str,
    artist: str,
    album: str = "PoC Mock",
) -> dict[str, Any]:
    return {
        "track_id": track_id,
        "title": title,
        "artist": artist,
        "artist_ids": [f"spotify:artist:{artist}"],
        "album": album,
        "image_url": None,
        "external_url": None,
        "source": "mock",
    }


def _mock_tracks() -> list[dict[str, Any]]:
    return [
        _mock_track("spotify:track:001", "Evening Drive", "artist_a"),
        _mock_track("spotify:track:002", "Soft Rain", "artist_c"),
        _mock_track("spotify:track:003", "Morning Focus", "artist_d"),
        _mock_track("spotify:track:004", "City Pop Drive", "artist_e"),
    ]


class SpotifyClient:
    def __init__(self) -> None:
        self._settings = get_settings()
        self._token_repo = SpotifyTokenRepository()
        self._track_detail_timeout_sec = 1.2
        self._track_detail_concurrency = 4

    async def _resolve_access_token(
        self,
        driver_id: str | None = None,
    ) -> tuple[str | None, str]:
        if driver_id:
            token = await self._token_repo.get_access_token(driver_id)
            if token:
                return token, "driver_oauth"
        if self._settings.spotify_token:
            return self._settings.spotify_token, "static_env"
        return None, "none"

    async def _access_token(self, driver_id: str | None = None) -> str | None:
        token, _ = await self._resolve_access_token(driver_id)
        return token

    async def _headers(self, driver_id: str | None = None) -> dict[str, str]:
        token = await self._access_token(driver_id) or ""
        return {"Authorization": f"Bearer {token}"} if token else {}

    async def get_tracks_by_ids(
        self,
        track_ids: list[str],
        *,
        driver_id: str | None = None,
    ) -> dict[str, dict[str, Any]]:
        normalized_ids: list[str] = []
        for raw_track_id in track_ids:
            track_id = str(raw_track_id or "").strip()
            if not track_id:
                continue
            if track_id.startswith("spotify:track:"):
                track_id = track_id.removeprefix("spotify:track:")
            if track_id not in normalized_ids:
                normalized_ids.append(track_id)

        if not normalized_ids:
            return {}

        access_token, token_source = await self._resolve_access_token(driver_id)
        if not access_token:
            logger.info(
                "spotify metadata enrichment skipped: no_access_token driver=%s track_count=%s",
                driver_id,
                len(normalized_ids),
            )
            return {}
        if token_source == "static_env":
            logger.info(
                "spotify metadata enrichment using static_env_token driver=%s track_count=%s",
                driver_id,
                len(normalized_ids),
            )

        results: dict[str, dict[str, Any]] = {}
        market = str(self._settings.spotify_market or "").strip() or "JP"
        failed_count = 0
        semaphore = asyncio.Semaphore(self._track_detail_concurrency)

        async def _fetch_one(
            client: httpx.AsyncClient,
            track_id: str,
        ) -> tuple[str, dict[str, Any] | None, bool]:
            async with semaphore:
                try:
                    response = await client.get(
                        f"{self._settings.spotify_base_url}/tracks/{track_id}",
                        params={"market": market},
                        headers={"Authorization": f"Bearer {access_token}"},
                    )
                    response.raise_for_status()
                except httpx.HTTPStatusError as exc:
                    detail = exc.response.text[:200].replace("\r", " ").replace("\n", " ")
                    logger.warning(
                        "spotify track detail http_error driver=%s track_id=%s market=%s status=%s token_source=%s detail=%s",
                        driver_id,
                        track_id,
                        market,
                        exc.response.status_code,
                        token_source,
                        detail,
                    )
                    return track_id, None, True
                except httpx.HTTPError as exc:
                    logger.warning(
                        "spotify track detail request_error driver=%s track_id=%s market=%s token_source=%s error=%s",
                        driver_id,
                        track_id,
                        market,
                        token_source,
                        exc,
                    )
                    return track_id, None, True

                payload = response.json()
                if not isinstance(payload, dict):
                    return track_id, None, False
                track = _spotify_track_dict(payload)
                return track_id, track, False

        timeout = httpx.Timeout(self._track_detail_timeout_sec)
        async with httpx.AsyncClient(timeout=timeout) as client:
            fetched = await asyncio.gather(
                *[_fetch_one(client, track_id) for track_id in normalized_ids]
            )

        for _, track, failed in fetched:
            if failed:
                failed_count += 1
            if track:
                results[str(track["track_id"])] = track
        if not results:
            logger.info(
                "spotify metadata enrichment yielded no track details driver=%s track_count=%s failed_count=%s market=%s token_source=%s",
                driver_id,
                len(normalized_ids),
                failed_count,
                market,
                token_source,
            )
        return results

    async def get_recently_played_tracks(
        self,
        limit: int = 50,
        driver_id: str | None = None,
    ) -> list[dict[str, Any]]:
        if not await self._access_token(driver_id):
            return [
                {**track, "played_at": None}
                for track in _mock_tracks()[: min(limit, len(_mock_tracks()))]
            ]

        async with httpx.AsyncClient(timeout=5.0) as client:
            response = await client.get(
                f"{self._settings.spotify_base_url}/me/player/recently-played",
                params={"limit": min(limit, 50)},
                headers=await self._headers(driver_id),
            )
            response.raise_for_status()
            items = response.json().get("items", [])
            tracks: list[dict[str, Any]] = []
            for item in items if isinstance(items, list) else []:
                if not isinstance(item, dict) or not isinstance(item.get("item"), dict):
                    continue
                track = _spotify_track_dict(item["item"])
                if track:
                    track["played_at"] = item.get("played_at")
                    tracks.append(track)
            return tracks

    async def get_saved_tracks(
        self,
        limit: int = 50,
        driver_id: str | None = None,
    ) -> list[dict[str, Any]]:
        if not await self._access_token(driver_id):
            return [
                {**track, "saved_at": None}
                for track in _mock_tracks()[: min(limit, len(_mock_tracks()))]
            ]

        async with httpx.AsyncClient(timeout=5.0) as client:
            response = await client.get(
                f"{self._settings.spotify_base_url}/me/tracks",
                params={"limit": min(limit, 50)},
                headers=await self._headers(driver_id),
            )
            response.raise_for_status()
            items = response.json().get("items", [])
            tracks: list[dict[str, Any]] = []
            for item in items if isinstance(items, list) else []:
                if not isinstance(item, dict) or not isinstance(item.get("track"), dict):
                    continue
                track = _spotify_track_dict(item["track"])
                if track:
                    track["saved_at"] = item.get("added_at")
                    tracks.append(track)
            return tracks

    async def get_current_user_playlists(
        self,
        limit: int = 50,
        driver_id: str | None = None,
    ) -> list[dict[str, Any]]:
        if not await self._access_token(driver_id):
            return [{"playlist_id": "spotify:playlist:mock001", "name": "Mock Driving Mix"}]

        async with httpx.AsyncClient(timeout=5.0) as client:
            response = await client.get(
                f"{self._settings.spotify_base_url}/me/playlists",
                params={"limit": min(limit, 50)},
                headers=await self._headers(driver_id),
            )
            response.raise_for_status()
            items = response.json().get("items", [])
            playlists: list[dict[str, Any]] = []
            for item in items if isinstance(items, list) else []:
                if not isinstance(item, dict):
                    continue
                playlist_id = str(item.get("uri") or item.get("id") or "")
                if playlist_id and not playlist_id.startswith("spotify:playlist:"):
                    playlist_id = f"spotify:playlist:{playlist_id}"
                if playlist_id:
                    playlists.append(
                        {
                            "playlist_id": playlist_id,
                            "name": str(item.get("name") or ""),
                        }
                    )
            return playlists

    async def get_playlist_tracks(
        self,
        playlist_id: str,
        limit: int = 50,
        driver_id: str | None = None,
    ) -> list[dict[str, Any]]:
        if not await self._access_token(driver_id):
            return [
                {**track, "playlist_id": playlist_id, "playlist_added_at": None}
                for track in _mock_tracks()[: min(limit, len(_mock_tracks()))]
            ]

        spotify_playlist_id = playlist_id.removeprefix("spotify:playlist:")
        async with httpx.AsyncClient(timeout=5.0) as client:
            response = await client.get(
                f"{self._settings.spotify_base_url}/playlists/{spotify_playlist_id}/items",
                params={"limit": min(limit, 50)},
                headers=await self._headers(driver_id),
            )
            response.raise_for_status()
            items = response.json().get("items", [])
            tracks: list[dict[str, Any]] = []
            for item in items if isinstance(items, list) else []:
                if not isinstance(item, dict) or not isinstance(item.get("track"), dict):
                    continue
                track = _spotify_track_dict(item["track"])
                if track:
                    track["playlist_id"] = playlist_id
                    track["playlist_added_at"] = item.get("added_at")
                    tracks.append(track)
            return tracks

    async def get_top_tracks(
        self,
        limit: int = 50,
        driver_id: str | None = None,
    ) -> list[dict[str, Any]]:
        if not await self._access_token(driver_id):
            return [
                {**track, "top_rank": idx}
                for idx, track in enumerate(_mock_tracks()[: min(limit, len(_mock_tracks()))])
            ]

        async with httpx.AsyncClient(timeout=5.0) as client:
            response = await client.get(
                f"{self._settings.spotify_base_url}/me/top/tracks",
                params={"limit": min(limit, 50), "time_range": "medium_term"},
                headers=await self._headers(driver_id),
            )
            response.raise_for_status()
            items = response.json().get("items", [])
            tracks: list[dict[str, Any]] = []
            for idx, item in enumerate(items if isinstance(items, list) else []):
                if not isinstance(item, dict):
                    continue
                track = _spotify_track_dict(item)
                if track:
                    track["top_rank"] = idx
                    tracks.append(track)
            return tracks
