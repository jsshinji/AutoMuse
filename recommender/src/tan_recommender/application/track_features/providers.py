from __future__ import annotations

from typing import Any

import httpx

from tan_recommender.infrastructure.settings import get_settings


class LrclibMetadataClient:
    def __init__(self) -> None:
        self._base_url = get_settings().lrclib_base_url.rstrip("/")

    async def fetch_lyrics(self, track_name: str, artist_name: str) -> tuple[str | None, str | None]:
        if not track_name or not artist_name:
            return None, None

        params = {
            "track_name": track_name,
            "artist_name": artist_name,
        }
        try:
            async with httpx.AsyncClient(timeout=8.0) as client:
                response = await client.get(f"{self._base_url}/get", params=params)
                if response.status_code == 404:
                    return None, None
                response.raise_for_status()
                data: dict[str, Any] = response.json()
        except Exception:
            return None, None

        plain = str(data.get("plainLyrics") or "").strip()
        synced = str(data.get("syncedLyrics") or "").strip()
        lyrics = plain or synced or None
        language = str(data.get("language") or data.get("lang") or "").strip() or None
        if lyrics:
            lyrics = lyrics[:7000]
        return lyrics, language
