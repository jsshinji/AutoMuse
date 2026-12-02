from __future__ import annotations

import json
import logging
from typing import Any

from sqlalchemy import text

from tan_recommender.infrastructure.db import get_engine


logger = logging.getLogger(__name__)


def _json_text(value: Any) -> str:
    return json.dumps(value, ensure_ascii=False)


class TrackCatalogRepository:
    async def upsert_tracks(self, tracks: list[dict[str, Any]]) -> int:
        rows: list[dict[str, Any]] = []
        for track in tracks:
            track_id = str(track.get("track_id") or "").strip()
            title = str(track.get("title") or "").strip()
            artist = str(track.get("artist") or "").strip()
            if not track_id or not title or not artist:
                continue

            rows.append(
                {
                    "track_id": track_id,
                    "title": title,
                    "artist": artist,
                    "artist_ids_json": _json_text(track.get("artist_ids") or []),
                    "album": track.get("album"),
                    "external_url": track.get("external_url"),
                    "image_url": track.get("image_url"),
                    "source": track.get("source") or "spotify",
                }
            )

        if not rows:
            return 0

        sql = text(
            """
            INSERT INTO music_track_catalog (
                track_id,
                title,
                artist,
                artist_ids_json,
                album,
                external_url,
                image_url,
                source
            )
            VALUES (
                :track_id,
                :title,
                :artist,
                CAST(:artist_ids_json AS JSONB),
                :album,
                :external_url,
                :image_url,
                :source
            )
            ON CONFLICT (track_id) DO UPDATE SET
                title = EXCLUDED.title,
                artist = EXCLUDED.artist,
                artist_ids_json = EXCLUDED.artist_ids_json,
                album = EXCLUDED.album,
                external_url = EXCLUDED.external_url,
                image_url = EXCLUDED.image_url,
                source = EXCLUDED.source,
                updated_at = NOW()
            """
        )

        try:
            async with get_engine().begin() as conn:
                await conn.execute(sql, rows)
            return len(rows)
        except Exception as exc:  # pragma: no cover - best effort storage
            logger.warning("failed to upsert track catalog rows: %s", exc)
            return 0
