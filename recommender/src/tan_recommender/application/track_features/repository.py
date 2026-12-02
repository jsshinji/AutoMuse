from __future__ import annotations

import json
from typing import Any

from sqlalchemy import text

from tan_recommender.infrastructure.db import get_engine


def _json_text(value: Any) -> str:
    return json.dumps(value, ensure_ascii=False)


class TrackFeatureRepository:
    async def seed_known_metadata(
        self,
        *,
        limit: int,
        driver_id: str | None = None,
    ) -> int:
        if driver_id:
            sql = text(
                """
                WITH recent AS (
                    SELECT
                        e.track_id,
                        MAX(e.event_at) AS last_event_at
                    FROM music_user_track_event e
                    WHERE e.driver_id = :driver_id
                    GROUP BY e.track_id
                    ORDER BY MAX(e.event_at) DESC
                    LIMIT :limit
                ),
                seeded AS (
                    INSERT INTO music_track_feature (
                        track_id,
                        title,
                        artist,
                        album,
                        source,
                        metadata_json,
                        feature_status
                    )
                    SELECT
                        c.track_id,
                        c.title,
                        c.artist,
                        c.album,
                        c.source,
                        jsonb_build_object(
                            'artist_ids',
                            COALESCE(c.artist_ids_json, '[]'::jsonb)
                        ),
                        'pending'
                    FROM recent r
                    JOIN music_track_catalog c ON c.track_id = r.track_id
                    ON CONFLICT (track_id) DO UPDATE SET
                        title = EXCLUDED.title,
                        artist = EXCLUDED.artist,
                        album = EXCLUDED.album,
                        source = EXCLUDED.source,
                        metadata_json = COALESCE(music_track_feature.metadata_json, '{}'::jsonb)
                            || EXCLUDED.metadata_json,
                        feature_status = CASE
                            WHEN music_track_feature.embedding_vector_json IS NULL THEN 'pending'
                            ELSE music_track_feature.feature_status
                        END,
                        last_error = CASE
                            WHEN music_track_feature.embedding_vector_json IS NULL THEN NULL
                            ELSE music_track_feature.last_error
                        END,
                        updated_at = NOW()
                    RETURNING track_id
                )
                SELECT COUNT(*)::INTEGER FROM seeded
                """
            )
            params = {"driver_id": driver_id, "limit": limit}
        else:
            sql = text(
                """
                WITH latest_catalog AS (
                    SELECT
                        c.track_id,
                        c.title,
                        c.artist,
                        c.album,
                        c.source,
                        c.artist_ids_json
                    FROM music_track_catalog c
                    ORDER BY c.updated_at DESC
                    LIMIT :limit
                ),
                seeded AS (
                    INSERT INTO music_track_feature (
                        track_id,
                        title,
                        artist,
                        album,
                        source,
                        metadata_json,
                        feature_status
                    )
                    SELECT
                        c.track_id,
                        c.title,
                        c.artist,
                        c.album,
                        c.source,
                        jsonb_build_object(
                            'artist_ids',
                            COALESCE(c.artist_ids_json, '[]'::jsonb)
                        ),
                        'pending'
                    FROM latest_catalog c
                    ON CONFLICT (track_id) DO UPDATE SET
                        title = EXCLUDED.title,
                        artist = EXCLUDED.artist,
                        album = EXCLUDED.album,
                        source = EXCLUDED.source,
                        metadata_json = COALESCE(music_track_feature.metadata_json, '{}'::jsonb)
                            || EXCLUDED.metadata_json,
                        feature_status = CASE
                            WHEN music_track_feature.embedding_vector_json IS NULL THEN 'pending'
                            ELSE music_track_feature.feature_status
                        END,
                        last_error = CASE
                            WHEN music_track_feature.embedding_vector_json IS NULL THEN NULL
                            ELSE music_track_feature.last_error
                        END,
                        updated_at = NOW()
                    RETURNING track_id
                )
                SELECT COUNT(*)::INTEGER FROM seeded
                """
            )
            params = {"limit": limit}

        try:
            async with get_engine().begin() as conn:
                result = await conn.execute(sql, params)
                count = result.scalar_one_or_none()
                return int(count or 0)
        except Exception:
            return 0

    async def count_missing(self) -> int:
        sql = text(
            """
            SELECT COUNT(*)::INTEGER
            FROM music_track_feature
            WHERE embedding_vector_json IS NULL
              AND feature_status IN ('pending', 'failed')
            """
        )
        try:
            async with get_engine().connect() as conn:
                result = await conn.execute(sql)
                count = result.scalar_one_or_none()
                return int(count or 0)
        except Exception:
            return 0

    async def list_missing(self, *, limit: int) -> list[dict[str, Any]]:
        sql = text(
            """
            SELECT
                track_id,
                title,
                artist,
                album,
                source,
                genres_json,
                tags_json,
                metadata_json
            FROM music_track_feature
            WHERE embedding_vector_json IS NULL
              AND feature_status IN ('pending', 'failed')
            ORDER BY updated_at ASC, track_id ASC
            LIMIT :limit
            """
        )
        try:
            async with get_engine().connect() as conn:
                result = await conn.execute(sql, {"limit": limit})
                return [dict(row._mapping) for row in result.fetchall()]
        except Exception:
            return []

    async def list_ready_rows(
        self,
        *,
        limit: int,
        driver_id: str | None = None,
    ) -> list[dict[str, Any]]:
        if driver_id:
            sql = text(
                """
                WITH recent AS (
                    SELECT
                        e.track_id,
                        MAX(e.event_at) AS last_event_at
                    FROM music_user_track_event e
                    WHERE e.driver_id = :driver_id
                    GROUP BY e.track_id
                    ORDER BY MAX(e.event_at) DESC
                    LIMIT :limit
                )
                SELECT
                    f.track_id,
                    f.title,
                    f.artist,
                    f.album,
                    f.source,
                    f.embedding_vector_json,
                    f.embedding_model,
                    f.updated_at
                FROM recent r
                JOIN music_track_feature f ON f.track_id = r.track_id
                WHERE f.embedding_vector_json IS NOT NULL
                ORDER BY r.last_event_at DESC, f.track_id
                """
            )
            params = {"driver_id": driver_id, "limit": limit}
        else:
            sql = text(
                """
                SELECT
                    track_id,
                    title,
                    artist,
                    album,
                    source,
                    embedding_vector_json,
                    embedding_model,
                    updated_at
                FROM music_track_feature
                WHERE embedding_vector_json IS NOT NULL
                ORDER BY updated_at DESC, track_id
                LIMIT :limit
                """
            )
            params = {"limit": limit}
        try:
            async with get_engine().connect() as conn:
                result = await conn.execute(sql, params)
                return [dict(row._mapping) for row in result.fetchall()]
        except Exception:
            return []

    async def mark_building(self, track_id: str) -> None:
        sql = text(
            """
            UPDATE music_track_feature
            SET
                feature_status = 'building',
                updated_at = NOW()
            WHERE track_id = :track_id
              AND embedding_vector_json IS NULL
            """
        )
        try:
            async with get_engine().begin() as conn:
                await conn.execute(sql, {"track_id": track_id})
        except Exception:
            return

    async def load_playlist_context_terms(self, track_id: str, limit: int = 6) -> list[str]:
        sql = text(
            """
            SELECT DISTINCT metadata_json->>'playlist_name' AS playlist_name
            FROM music_user_track_event
            WHERE track_id = :track_id
              AND metadata_json ? 'playlist_name'
              AND COALESCE(metadata_json->>'playlist_name', '') <> ''
            ORDER BY metadata_json->>'playlist_name'
            LIMIT :limit
            """
        )
        try:
            async with get_engine().connect() as conn:
                result = await conn.execute(sql, {"track_id": track_id, "limit": limit})
                return [str(row[0]) for row in result.fetchall() if row and row[0]]
        except Exception:
            return []

    async def save_feature_success(
        self,
        *,
        track_id: str,
        genres: list[str],
        tags: list[str],
        lyrics_text: str | None,
        lyrics_language: str | None,
        metadata: dict[str, Any],
        embedding_vector: list[float],
        embedding_model: str,
    ) -> None:
        sql = text(
            """
            UPDATE music_track_feature
            SET
                genres_json = CAST(:genres_json AS JSONB),
                tags_json = CAST(:tags_json AS JSONB),
                lyrics_text = :lyrics_text,
                lyrics_language = :lyrics_language,
                metadata_json = COALESCE(metadata_json, '{}'::jsonb) || CAST(:metadata_json AS JSONB),
                embedding_vector_json = CAST(:embedding_vector_json AS JSONB),
                embedding_model = :embedding_model,
                feature_status = 'ready',
                last_error = NULL,
                built_at = NOW(),
                updated_at = NOW()
            WHERE track_id = :track_id
            """
        )
        params = {
            "track_id": track_id,
            "genres_json": _json_text(genres),
            "tags_json": _json_text(tags),
            "lyrics_text": lyrics_text,
            "lyrics_language": lyrics_language,
            "metadata_json": _json_text(metadata),
            "embedding_vector_json": _json_text(embedding_vector),
            "embedding_model": embedding_model,
        }
        async with get_engine().begin() as conn:
            await conn.execute(sql, params)

    async def save_feature_failure(self, *, track_id: str, error_message: str) -> None:
        sql = text(
            """
            UPDATE music_track_feature
            SET
                feature_status = 'failed',
                last_error = :last_error,
                updated_at = NOW()
            WHERE track_id = :track_id
            """
        )
        params = {
            "track_id": track_id,
            "last_error": (error_message or "unknown error")[:500],
        }
        async with get_engine().begin() as conn:
            await conn.execute(sql, params)
