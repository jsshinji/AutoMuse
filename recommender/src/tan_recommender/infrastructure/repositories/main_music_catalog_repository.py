from __future__ import annotations

import logging
from typing import Any

from sqlalchemy import text

from tan_recommender.infrastructure.db import get_engine


logger = logging.getLogger(__name__)


class MainMusicCatalogRepository:
    async def get_tracks_by_ids(
        self,
        track_ids: list[str],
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

        sql = text(
            """
            SELECT
                t.spotify_track_id,
                COALESCE(NULLIF(s.title, ''), NULLIF(t.name, '')) AS title,
                NULLIF(s.primary_artist_text, '') AS artist,
                NULLIF(a.name, '') AS album,
                NULLIF(t.external_url, '') AS external_url,
                a.images_json
            FROM music.tracks t
            LEFT JOIN music.songs s
              ON s.id = t.song_id
            LEFT JOIN music.albums a
              ON a.spotify_album_id = t.spotify_album_id
            WHERE t.spotify_track_id = ANY(:track_ids)
            """
        )
        try:
            async with get_engine().connect() as conn:
                result = await conn.execute(sql, {"track_ids": normalized_ids})
                rows = result.fetchall()
        except Exception as exc:  # pragma: no cover - best effort lookup
            logger.warning("failed to load main music catalog track details: %s", exc)
            return {}

        items: dict[str, dict[str, Any]] = {}
        for row in rows:
            image_url = None
            images = row.images_json
            if isinstance(images, list) and images and isinstance(images[0], dict):
                raw_url = images[0].get("url")
                image_url = str(raw_url) if raw_url else None

            spotify_track_id = str(row.spotify_track_id or "").strip()
            if not spotify_track_id:
                continue
            items[f"spotify:track:{spotify_track_id}"] = {
                "track_id": f"spotify:track:{spotify_track_id}",
                "title": str(row.title) if row.title else None,
                "artist": str(row.artist) if row.artist else None,
                "album": str(row.album) if row.album else None,
                "image_url": image_url,
                "external_url": str(row.external_url) if row.external_url else None,
                "source": "main_db",
            }
        return items
