from __future__ import annotations

import hashlib
import json
import re
from dataclasses import dataclass
from datetime import datetime, timezone
from typing import Any

import psycopg

from .config import Settings


MAX_PLAYLISTS_FOR_DB = 10


def _normalize_text(value: str | None) -> str:
    if not value:
        return ""
    return re.sub(r"\s+", " ", value.strip().lower())


def _build_canonical_key(track: dict[str, Any]) -> str:
    external_ids = track.get("external_ids") or {}
    isrc = (external_ids.get("isrc") or "").strip().upper()
    if isrc:
        return f"isrc:{isrc}"

    title = _normalize_text(track.get("name"))
    artists = ",".join(_normalize_text(artist.get("name")) for artist in (track.get("artists") or []))
    duration_ms = track.get("duration_ms") or 0
    return f"fallback:{title}|{artists}|{duration_ms}"


def _json_dumps(data: Any) -> str:
    if data is None:
        data = {}
    return json.dumps(data, ensure_ascii=False)


@dataclass
class DbWriteResult:
    run_id: int
    playlists_requested: int
    playlists_processed: int
    items_processed: int


@dataclass
class LyricsWriteResult:
    songs_considered: int
    lyrics_written: int
    lyrics_skipped: int


@dataclass
class SavedTracksWriteResult:
    run_id: int
    saved_tracks_requested: int
    saved_tracks_processed: int


class SpotifyDbStore:
    def __init__(self, settings: Settings) -> None:
        self._dsn = settings.pg_dsn

    def write_playlists_snapshot(
        self,
        playlists: list[dict[str, Any]],
        playlist_items_map: dict[str, list[dict[str, Any]]],
    ) -> DbWriteResult:
        now = datetime.now(timezone.utc)
        playlists_requested = min(len(playlists), MAX_PLAYLISTS_FOR_DB)
        selected_playlists = playlists[:playlists_requested]

        with psycopg.connect(self._dsn) as conn:
            with conn.cursor() as cur:
                run_id = self._insert_ingest_run(cur, playlists_requested)
                items_processed = 0
                playlists_processed = 0

                for playlist in selected_playlists:
                    playlist_id = str(playlist.get("id") or "")
                    if not playlist_id:
                        continue
                    items = playlist_items_map.get(playlist_id, [])
                    self._upsert_playlist_bundle(cur, run_id, playlist, items, now)
                    items_processed += len(items)
                    playlists_processed += 1

                cur.execute(
                    """
                    UPDATE music.ingest_runs
                    SET status = 'success',
                        finished_at = NOW(),
                        playlists_processed = %s,
                        items_processed = %s
                    WHERE id = %s
                    """,
                    (playlists_processed, items_processed, run_id),
                )
            conn.commit()

        return DbWriteResult(
            run_id=run_id,
            playlists_requested=playlists_requested,
            playlists_processed=playlists_processed,
            items_processed=items_processed,
        )

    def write_saved_tracks_snapshot(
        self,
        spotify_user: dict[str, Any],
        saved_items: list[dict[str, Any]],
    ) -> SavedTracksWriteResult:
        now = datetime.now(timezone.utc)
        user_id = str(spotify_user.get("id") or "")
        if not user_id:
            raise ValueError("Spotify profile is missing id.")

        with psycopg.connect(self._dsn) as conn:
            with conn.cursor() as cur:
                run_id = self._insert_ingest_run(
                    cur,
                    playlists_requested=0,
                    trigger="dashboard_saved_tracks",
                    metadata={"saved_tracks_requested": len(saved_items)},
                )
                self._upsert_spotify_user(cur, spotify_user)
                saved_tracks_processed = 0

                for item in saved_items:
                    track = item.get("track") or item.get("item") or {}
                    if (track.get("type") or "track") != "track":
                        continue
                    track_id = self._upsert_track_bundle(cur, track)
                    if not track_id:
                        continue

                    cur.execute(
                        """
                        INSERT INTO music.saved_tracks (
                          spotify_user_id,
                          spotify_track_id,
                          run_id,
                          added_at,
                          raw_json,
                          fetched_at
                        )
                        VALUES (%s, %s, %s, %s, %s::jsonb, %s)
                        ON CONFLICT (spotify_user_id, spotify_track_id)
                        DO UPDATE SET
                          run_id = EXCLUDED.run_id,
                          added_at = EXCLUDED.added_at,
                          raw_json = EXCLUDED.raw_json,
                          fetched_at = EXCLUDED.fetched_at
                        """,
                        (
                            user_id,
                            track_id,
                            run_id,
                            item.get("added_at"),
                            _json_dumps(item),
                            now,
                        ),
                    )
                    saved_tracks_processed += 1

                cur.execute(
                    """
                    UPDATE music.ingest_runs
                    SET status = 'success',
                        finished_at = NOW(),
                        items_processed = %s,
                        metadata = metadata || %s::jsonb
                    WHERE id = %s
                    """,
                    (
                        saved_tracks_processed,
                        _json_dumps({"saved_tracks_processed": saved_tracks_processed}),
                        run_id,
                    ),
                )
            conn.commit()

        return SavedTracksWriteResult(
            run_id=run_id,
            saved_tracks_requested=len(saved_items),
            saved_tracks_processed=saved_tracks_processed,
        )

    def preview(self) -> dict[str, Any]:
        with psycopg.connect(self._dsn) as conn:
            with conn.cursor() as cur:
                counts: dict[str, int] = {}
                for table_name in [
                    "ingest_runs",
                    "spotify_users",
                    "playlists",
                    "songs",
                    "albums",
                    "artists",
                    "tracks",
                    "track_artists",
                    "playlist_items",
                    "saved_tracks",
                    "lyrics",
                    "lyrics_chunks",
                    "embeddings",
                    "enrichment_jobs",
                ]:
                    cur.execute(f"SELECT COUNT(*) FROM music.{table_name}")
                    counts[table_name] = int(cur.fetchone()[0])

                cur.execute(
                    """
                    WITH song_lyrics_status AS (
                      SELECT
                        s.id AS song_id,
                        CASE
                          WHEN EXISTS (
                            SELECT 1
                            FROM music.lyrics l
                            WHERE l.song_id = s.id
                              AND (
                                COALESCE(NULLIF(BTRIM(l.plain_text), ''), NULL) IS NOT NULL
                                OR COALESCE(NULLIF(BTRIM(l.synced_text), ''), NULL) IS NOT NULL
                              )
                          ) THEN 'fetched'
                          WHEN EXISTS (
                            SELECT 1
                            FROM music.lyrics l
                            WHERE l.song_id = s.id
                              AND l.source = 'lrclib'
                              AND l.status = 'not_found'
                          ) THEN 'not_found'
                          ELSE 'unsearched'
                        END AS lrclib_status
                      FROM music.songs s
                    )
                    SELECT lrclib_status, COUNT(*)
                    FROM song_lyrics_status
                    GROUP BY lrclib_status
                    """
                )
                lrclib_status_counts = {row[0]: int(row[1]) for row in cur.fetchall()}

                cur.execute(
                    """
                    SELECT id, source, market, started_at, finished_at, status,
                           playlists_requested, playlists_processed, items_processed, error_message
                    FROM music.ingest_runs
                    ORDER BY id DESC
                    LIMIT 10
                    """
                )
                ingest_runs = self._fetch_dicts(cur)

                cur.execute(
                    """
                    SELECT spotify_playlist_id, name, owner_user_id, tracks_total, snapshot_id, updated_at
                    FROM music.playlists
                    ORDER BY updated_at DESC
                    LIMIT 20
                    """
                )
                playlists = self._fetch_dicts(cur)

                cur.execute(
                    """
                    SELECT t.spotify_track_id, t.name, t.song_id, t.spotify_album_id, t.duration_ms, t.popularity, t.updated_at
                    FROM music.tracks t
                    ORDER BY t.updated_at DESC
                    LIMIT 20
                    """
                )
                tracks = self._fetch_dicts(cur)

                cur.execute(
                    """
                    SELECT pi.id,
                           pi.run_id,
                           pi.spotify_playlist_id,
                           p.name AS playlist_name,
                           pi.item_position,
                           pi.item_type,
                           pi.spotify_track_id,
                           pi.item_name,
                           pi.added_at,
                           pi.fetched_at
                    FROM music.playlist_items pi
                    LEFT JOIN music.playlists p
                      ON p.spotify_playlist_id = pi.spotify_playlist_id
                    ORDER BY pi.id DESC
                    LIMIT 50
                    """
                )
                playlist_items = self._fetch_dicts(cur)

                cur.execute(
                    """
                    SELECT st.spotify_user_id,
                           su.display_name,
                           st.spotify_track_id,
                           t.name AS track_name,
                           st.added_at,
                           st.fetched_at,
                           st.run_id
                    FROM music.saved_tracks st
                    JOIN music.tracks t
                      ON t.spotify_track_id = st.spotify_track_id
                    LEFT JOIN music.spotify_users su
                      ON su.spotify_user_id = st.spotify_user_id
                    ORDER BY st.added_at DESC NULLS LAST, st.fetched_at DESC
                    LIMIT 50
                    """
                )
                saved_tracks = self._fetch_dicts(cur)

        return {
            "counts": counts,
            "lrclib_status_counts": {
                "fetched": lrclib_status_counts.get("fetched", 0),
                "not_found": lrclib_status_counts.get("not_found", 0),
                "unsearched": lrclib_status_counts.get("unsearched", 0),
            },
            "ingest_runs": ingest_runs,
            "playlists": playlists,
            "tracks": tracks,
            "playlist_items": playlist_items,
            "saved_tracks": saved_tracks,
        }

    def preview_lyrics_chunks(self, limit: int = 25) -> dict[str, Any]:
        safe_limit = max(1, min(limit, 100))
        with psycopg.connect(self._dsn) as conn:
            with conn.cursor() as cur:
                cur.execute(
                    """
                    SELECT lc.id,
                           lc.lyrics_id,
                           l.song_id,
                           s.title AS song_title,
                           s.primary_artist_text,
                           l.source,
                           l.status AS lyrics_status,
                           lc.chunk_index,
                           lc.chunk_text,
                           lc.token_count,
                           lc.start_ms,
                           lc.end_ms,
                           lc.chunk_hash,
                           lc.metadata,
                           lc.created_at
                    FROM music.lyrics_chunks lc
                    JOIN music.lyrics l
                      ON l.id = lc.lyrics_id
                    JOIN music.songs s
                      ON s.id = l.song_id
                    ORDER BY lc.id DESC
                    LIMIT %s
                    """,
                    (safe_limit,),
                )
                rows = self._fetch_dicts(cur)

        return {
            "limit": safe_limit,
            "rows": rows,
        }

    def preview_embeddings(self, limit: int = 25) -> dict[str, Any]:
        safe_limit = max(1, min(limit, 100))
        with psycopg.connect(self._dsn) as conn:
            with conn.cursor() as cur:
                cur.execute(
                    """
                    SELECT e.id,
                           e.chunk_id,
                           e.vector_store,
                           e.vector_namespace,
                           e.vector_id,
                           e.model_name,
                           e.model_version,
                           e.prompt_version,
                           e.dimensions,
                           e.purpose,
                           e.status,
                           e.metadata,
                           e.created_at,
                           e.updated_at,
                           lc.lyrics_id,
                           l.song_id,
                           s.title AS song_title,
                           s.primary_artist_text,
                           lc.chunk_index,
                           lc.chunk_hash
                    FROM music.embeddings e
                    JOIN music.lyrics_chunks lc
                      ON lc.id = e.chunk_id
                    JOIN music.lyrics l
                      ON l.id = lc.lyrics_id
                    JOIN music.songs s
                      ON s.id = l.song_id
                    ORDER BY e.id DESC
                    LIMIT %s
                    """,
                    (safe_limit,),
                )
                rows = self._fetch_dicts(cur)

        return {
            "limit": safe_limit,
            "rows": rows,
        }

    def list_songs_without_lyrics(self, limit: int = 50) -> list[dict[str, Any]]:
        safe_limit = max(1, min(limit, 200))
        with psycopg.connect(self._dsn) as conn:
            with conn.cursor() as cur:
                cur.execute(
                    """
                    WITH songs_without_lyrics AS (
                      SELECT s.id,
                             s.title,
                             s.primary_artist_text,
                             s.duration_ms
                      FROM music.songs s
                      WHERE NOT EXISTS (
                        SELECT 1
                        FROM music.lyrics l
                        WHERE l.song_id = s.id
                          AND (
                            COALESCE(NULLIF(BTRIM(l.plain_text), ''), NULL) IS NOT NULL
                            OR COALESCE(NULLIF(BTRIM(l.synced_text), ''), NULL) IS NOT NULL
                          )
                      )
                    ),
                    lrclib_attempts AS (
                      SELECT l.song_id,
                             COUNT(*) AS lrclib_attempt_count,
                             MAX(l.fetched_at) AS last_lrclib_fetched_at,
                             (
                               ARRAY_AGG(l.status ORDER BY l.fetched_at DESC NULLS LAST)
                             )[1] AS last_lrclib_status
                      FROM music.lyrics l
                      WHERE l.source = 'lrclib'
                      GROUP BY l.song_id
                    )
                    SELECT swl.id AS song_id,
                           swl.title,
                           swl.primary_artist_text,
                           swl.duration_ms,
                           t.spotify_track_id,
                           t.name AS track_name,
                           a.name AS album_name,
                           t.updated_at,
                           la.lrclib_attempt_count,
                           la.last_lrclib_fetched_at,
                           la.last_lrclib_status
                    FROM songs_without_lyrics swl
                    LEFT JOIN LATERAL (
                      SELECT t2.spotify_track_id,
                             t2.name,
                             t2.spotify_album_id,
                             t2.updated_at
                      FROM music.tracks t2
                      WHERE t2.song_id = swl.id
                      ORDER BY t2.updated_at DESC
                      LIMIT 1
                     ) t ON TRUE
                    LEFT JOIN music.albums a
                      ON a.spotify_album_id = t.spotify_album_id
                    LEFT JOIN lrclib_attempts la
                      ON la.song_id = swl.id
                    ORDER BY
                      CASE WHEN la.last_lrclib_fetched_at IS NULL THEN 0 ELSE 1 END,
                      la.last_lrclib_fetched_at ASC NULLS FIRST,
                      swl.id DESC
                    LIMIT %s
                    """,
                    (safe_limit,),
                )
                return self._fetch_dicts(cur)

    def write_lyrics_from_lrclib_results(self, results: list[dict[str, Any]]) -> LyricsWriteResult:
        lyrics_written = 0
        lyrics_skipped = 0

        with psycopg.connect(self._dsn) as conn:
            with conn.cursor() as cur:
                for result in results:
                    song = result.get("song") or {}
                    song_id = song.get("song_id")
                    if not song_id:
                        lyrics_skipped += 1
                        continue

                    response_items = list(result.get("response") or [])
                    matched = next(
                        (
                            item
                            for item in response_items
                            if str(item.get("plainLyrics") or "").strip()
                        ),
                        None,
                    )
                    if not matched:
                        self._upsert_lyrics_not_found(cur, int(song_id), result)
                        lyrics_skipped += 1
                        continue

                    plain_text = str(matched.get("plainLyrics") or "").strip()
                    synced_text_raw = matched.get("syncedLyrics")
                    synced_text = str(synced_text_raw).strip() if synced_text_raw else None
                    lyrics_hash = hashlib.sha256(
                        f"{plain_text}\n--SYNC--\n{synced_text or ''}".encode("utf-8")
                    ).hexdigest()
                    provider_metadata = {
                        "lrclib_record": matched,
                        "search_request_params": result.get("request_params") or {},
                    }

                    cur.execute(
                        """
                        INSERT INTO music.lyrics (
                          song_id,
                          source,
                          source_ref,
                          language_code,
                          is_synced,
                          plain_text,
                          synced_text,
                          lyrics_hash,
                          license_text,
                          provider_metadata,
                          status,
                          fetched_at
                        )
                        VALUES (
                          %s, 'lrclib', %s, NULL, %s, %s, %s, %s, NULL, %s::jsonb, 'fetched', NOW()
                        )
                        ON CONFLICT (song_id, source, lyrics_hash)
                        DO UPDATE SET
                          source_ref = EXCLUDED.source_ref,
                          is_synced = EXCLUDED.is_synced,
                          plain_text = EXCLUDED.plain_text,
                          synced_text = EXCLUDED.synced_text,
                          provider_metadata = EXCLUDED.provider_metadata,
                          status = 'fetched',
                          fetched_at = NOW()
                        """,
                        (
                            int(song_id),
                            str(matched.get("id") or ""),
                            bool(synced_text),
                            plain_text,
                            synced_text,
                            lyrics_hash,
                            _json_dumps(provider_metadata),
                        ),
                    )
                    lyrics_written += 1

            conn.commit()

        return LyricsWriteResult(
            songs_considered=len(results),
            lyrics_written=lyrics_written,
            lyrics_skipped=lyrics_skipped,
        )

    def _upsert_lyrics_not_found(
        self,
        cur: psycopg.Cursor[Any],
        song_id: int,
        result: dict[str, Any],
    ) -> None:
        lyrics_hash = hashlib.sha256(f"lrclib:not_found:{song_id}".encode("utf-8")).hexdigest()
        provider_metadata = {
            "search_request_params": result.get("request_params") or {},
            "search_response": result.get("response") or [],
            "reason": "no_plain_lyrics_match",
        }
        cur.execute(
            """
            INSERT INTO music.lyrics (
              song_id,
              source,
              source_ref,
              language_code,
              is_synced,
              plain_text,
              synced_text,
              lyrics_hash,
              license_text,
              provider_metadata,
              status,
              fetched_at
            )
            VALUES (
              %s, 'lrclib', NULL, NULL, FALSE, NULL, NULL, %s, NULL, %s::jsonb, 'not_found', NOW()
            )
            ON CONFLICT (song_id, source, lyrics_hash)
            DO UPDATE SET
              provider_metadata = EXCLUDED.provider_metadata,
              status = 'not_found',
              fetched_at = NOW()
            """,
            (
                song_id,
                lyrics_hash,
                _json_dumps(provider_metadata),
            ),
        )

    def _insert_ingest_run(
        self,
        cur: psycopg.Cursor[Any],
        playlists_requested: int,
        *,
        trigger: str = "dashboard_db_page",
        metadata: dict[str, Any] | None = None,
    ) -> int:
        run_metadata = {"trigger": trigger}
        if metadata:
            run_metadata.update(metadata)
        cur.execute(
            """
            INSERT INTO music.ingest_runs (source, market, playlist_limit, status, playlists_requested, metadata)
            VALUES ('spotify', 'JP', %s, 'running', %s, %s::jsonb)
            RETURNING id
            """,
            (
                MAX_PLAYLISTS_FOR_DB,
                playlists_requested,
                _json_dumps(run_metadata),
            ),
        )
        return int(cur.fetchone()[0])

    def _upsert_playlist_bundle(
        self,
        cur: psycopg.Cursor[Any],
        run_id: int,
        playlist: dict[str, Any],
        items: list[dict[str, Any]],
        now: datetime,
    ) -> None:
        owner = playlist.get("owner") or {}
        self._upsert_spotify_user(cur, owner)
        self._upsert_playlist(cur, run_id, playlist)

        for position, item in enumerate(items):
            added_by = item.get("added_by") or {}
            if added_by:
                self._upsert_spotify_user(cur, added_by)

            media = item.get("item") or item.get("track") or item.get("episode") or {}
            item_type = media.get("type") or ("episode" if item.get("episode") else "track")

            track_id = None
            episode_id = None
            if item_type == "track":
                track_id = self._upsert_track_bundle(cur, media)
            elif item_type == "episode":
                episode_id = str(media.get("id") or "")

            cur.execute(
                """
                INSERT INTO music.playlist_items (
                  run_id,
                  spotify_playlist_id,
                  playlist_snapshot_id,
                  item_position,
                  item_type,
                  spotify_track_id,
                  spotify_episode_id,
                  item_name,
                  item_href,
                  item_uri,
                  added_at,
                  added_by_user_id,
                  is_local,
                  raw_json,
                  fetched_at
                )
                VALUES (
                  %s, %s, %s, %s, %s::music.media_item_type, %s, %s, %s, %s, %s, %s, %s, %s, %s::jsonb, %s
                )
                ON CONFLICT (run_id, spotify_playlist_id, item_position)
                DO UPDATE SET
                  playlist_snapshot_id = EXCLUDED.playlist_snapshot_id,
                  item_type = EXCLUDED.item_type,
                  spotify_track_id = EXCLUDED.spotify_track_id,
                  spotify_episode_id = EXCLUDED.spotify_episode_id,
                  item_name = EXCLUDED.item_name,
                  item_href = EXCLUDED.item_href,
                  item_uri = EXCLUDED.item_uri,
                  added_at = EXCLUDED.added_at,
                  added_by_user_id = EXCLUDED.added_by_user_id,
                  is_local = EXCLUDED.is_local,
                  raw_json = EXCLUDED.raw_json,
                  fetched_at = EXCLUDED.fetched_at
                """,
                (
                    run_id,
                    str(playlist.get("id") or ""),
                    playlist.get("snapshot_id"),
                    position,
                    item_type if item_type in {"track", "episode", "unknown"} else "unknown",
                    track_id,
                    episode_id or None,
                    media.get("name") or item.get("name"),
                    media.get("href") or item.get("href"),
                    media.get("uri") or item.get("uri"),
                    item.get("added_at"),
                    added_by.get("id"),
                    bool(item.get("is_local")) if item.get("is_local") is not None else None,
                    _json_dumps(item),
                    now,
                ),
            )

    def _upsert_spotify_user(self, cur: psycopg.Cursor[Any], user: dict[str, Any]) -> None:
        user_id = str(user.get("id") or "")
        if not user_id:
            return
        cur.execute(
            """
            INSERT INTO music.spotify_users (
              spotify_user_id, display_name, href, uri, external_url, raw_json
            )
            VALUES (%s, %s, %s, %s, %s, %s::jsonb)
            ON CONFLICT (spotify_user_id)
            DO UPDATE SET
              display_name = EXCLUDED.display_name,
              href = EXCLUDED.href,
              uri = EXCLUDED.uri,
              external_url = EXCLUDED.external_url,
              raw_json = EXCLUDED.raw_json
            """,
            (
                user_id,
                user.get("display_name"),
                user.get("href"),
                user.get("uri"),
                (user.get("external_urls") or {}).get("spotify"),
                _json_dumps(user),
            ),
        )

    def _upsert_playlist(self, cur: psycopg.Cursor[Any], run_id: int, playlist: dict[str, Any]) -> None:
        cur.execute(
            """
            INSERT INTO music.playlists (
              spotify_playlist_id, name, description, is_public, collaborative, href, uri,
              external_url, owner_user_id, tracks_total, snapshot_id, images_json, raw_json, last_synced_run_id
            )
            VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s::jsonb, %s::jsonb, %s)
            ON CONFLICT (spotify_playlist_id)
            DO UPDATE SET
              name = EXCLUDED.name,
              description = EXCLUDED.description,
              is_public = EXCLUDED.is_public,
              collaborative = EXCLUDED.collaborative,
              href = EXCLUDED.href,
              uri = EXCLUDED.uri,
              external_url = EXCLUDED.external_url,
              owner_user_id = EXCLUDED.owner_user_id,
              tracks_total = EXCLUDED.tracks_total,
              snapshot_id = EXCLUDED.snapshot_id,
              images_json = EXCLUDED.images_json,
              raw_json = EXCLUDED.raw_json,
              last_synced_run_id = EXCLUDED.last_synced_run_id
            """,
            (
                str(playlist.get("id") or ""),
                playlist.get("name") or "unknown playlist",
                playlist.get("description"),
                playlist.get("public"),
                playlist.get("collaborative"),
                playlist.get("href"),
                playlist.get("uri"),
                (playlist.get("external_urls") or {}).get("spotify"),
                (playlist.get("owner") or {}).get("id"),
                (playlist.get("tracks") or {}).get("total"),
                playlist.get("snapshot_id"),
                _json_dumps(playlist.get("images") or []),
                _json_dumps(playlist),
                run_id,
            ),
        )

    def _upsert_track_bundle(self, cur: psycopg.Cursor[Any], track: dict[str, Any]) -> str | None:
        track_id = str(track.get("id") or "")
        if not track_id:
            return None

        song_id = self._upsert_song(cur, track)
        album = track.get("album") or {}
        if album.get("id"):
            self._upsert_album(cur, album)

        for artist in track.get("artists") or []:
            self._upsert_artist(cur, artist)

        cur.execute(
            """
            INSERT INTO music.tracks (
              spotify_track_id, song_id, name, normalized_name, spotify_album_id, duration_ms, explicit,
              popularity, preview_url, track_number, disc_number, is_playable, is_local, linked_from_track_id,
              href, uri, external_url, isrc, available_markets, external_ids_json, raw_json
            )
            VALUES (
              %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s::jsonb, %s::jsonb, %s::jsonb
            )
            ON CONFLICT (spotify_track_id)
            DO UPDATE SET
              song_id = EXCLUDED.song_id,
              name = EXCLUDED.name,
              normalized_name = EXCLUDED.normalized_name,
              spotify_album_id = EXCLUDED.spotify_album_id,
              duration_ms = EXCLUDED.duration_ms,
              explicit = EXCLUDED.explicit,
              popularity = EXCLUDED.popularity,
              preview_url = EXCLUDED.preview_url,
              track_number = EXCLUDED.track_number,
              disc_number = EXCLUDED.disc_number,
              is_playable = EXCLUDED.is_playable,
              is_local = EXCLUDED.is_local,
              linked_from_track_id = EXCLUDED.linked_from_track_id,
              href = EXCLUDED.href,
              uri = EXCLUDED.uri,
              external_url = EXCLUDED.external_url,
              isrc = EXCLUDED.isrc,
              available_markets = EXCLUDED.available_markets,
              external_ids_json = EXCLUDED.external_ids_json,
              raw_json = EXCLUDED.raw_json
            """,
            (
                track_id,
                song_id,
                track.get("name") or "unknown track",
                _normalize_text(track.get("name")),
                album.get("id"),
                track.get("duration_ms"),
                track.get("explicit"),
                track.get("popularity"),
                track.get("preview_url"),
                track.get("track_number"),
                track.get("disc_number"),
                track.get("is_playable"),
                track.get("is_local"),
                (track.get("linked_from") or {}).get("id"),
                track.get("href"),
                track.get("uri"),
                (track.get("external_urls") or {}).get("spotify"),
                (track.get("external_ids") or {}).get("isrc"),
                _json_dumps(track.get("available_markets") or []),
                _json_dumps(track.get("external_ids") or {}),
                _json_dumps(track),
            ),
        )

        cur.execute("DELETE FROM music.track_artists WHERE spotify_track_id = %s", (track_id,))
        for index, artist in enumerate(track.get("artists") or []):
            artist_id = artist.get("id")
            if not artist_id:
                continue
            cur.execute(
                """
                INSERT INTO music.track_artists (spotify_track_id, spotify_artist_id, artist_order, is_primary)
                VALUES (%s, %s, %s, %s)
                ON CONFLICT (spotify_track_id, spotify_artist_id)
                DO UPDATE SET
                  artist_order = EXCLUDED.artist_order,
                  is_primary = EXCLUDED.is_primary
                """,
                (track_id, artist_id, index, index == 0),
            )

        return track_id

    def _upsert_song(self, cur: psycopg.Cursor[Any], track: dict[str, Any]) -> int:
        canonical_key = _build_canonical_key(track)
        external_ids = track.get("external_ids") or {}
        primary_artist_text = ", ".join(artist.get("name") or "" for artist in (track.get("artists") or []))
        cur.execute(
            """
            INSERT INTO music.songs (
              canonical_key, title, normalized_title, primary_artist_text,
              normalized_primary_artist_text, duration_ms, isrc, language_hint
            )
            VALUES (%s, %s, %s, %s, %s, %s, %s, %s)
            ON CONFLICT (canonical_key)
            DO UPDATE SET
              title = EXCLUDED.title,
              normalized_title = EXCLUDED.normalized_title,
              primary_artist_text = EXCLUDED.primary_artist_text,
              normalized_primary_artist_text = EXCLUDED.normalized_primary_artist_text,
              duration_ms = EXCLUDED.duration_ms,
              isrc = COALESCE(EXCLUDED.isrc, music.songs.isrc),
              language_hint = COALESCE(EXCLUDED.language_hint, music.songs.language_hint)
            RETURNING id
            """,
            (
                canonical_key,
                track.get("name") or "unknown track",
                _normalize_text(track.get("name")),
                primary_artist_text,
                _normalize_text(primary_artist_text),
                track.get("duration_ms"),
                external_ids.get("isrc"),
                None,
            ),
        )
        return int(cur.fetchone()[0])

    def _upsert_album(self, cur: psycopg.Cursor[Any], album: dict[str, Any]) -> None:
        cur.execute(
            """
            INSERT INTO music.albums (
              spotify_album_id, name, album_type, release_date, release_date_precision, total_tracks,
              href, uri, external_url, images_json, raw_json
            )
            VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s::jsonb, %s::jsonb)
            ON CONFLICT (spotify_album_id)
            DO UPDATE SET
              name = EXCLUDED.name,
              album_type = EXCLUDED.album_type,
              release_date = EXCLUDED.release_date,
              release_date_precision = EXCLUDED.release_date_precision,
              total_tracks = EXCLUDED.total_tracks,
              href = EXCLUDED.href,
              uri = EXCLUDED.uri,
              external_url = EXCLUDED.external_url,
              images_json = EXCLUDED.images_json,
              raw_json = EXCLUDED.raw_json
            """,
            (
                album.get("id"),
                album.get("name") or "unknown album",
                album.get("album_type"),
                album.get("release_date"),
                album.get("release_date_precision"),
                album.get("total_tracks"),
                album.get("href"),
                album.get("uri"),
                (album.get("external_urls") or {}).get("spotify"),
                _json_dumps(album.get("images") or []),
                _json_dumps(album),
            ),
        )

    def _upsert_artist(self, cur: psycopg.Cursor[Any], artist: dict[str, Any]) -> None:
        cur.execute(
            """
            INSERT INTO music.artists (
              spotify_artist_id, name, normalized_name, href, uri, external_url, raw_json
            )
            VALUES (%s, %s, %s, %s, %s, %s, %s::jsonb)
            ON CONFLICT (spotify_artist_id)
            DO UPDATE SET
              name = EXCLUDED.name,
              normalized_name = EXCLUDED.normalized_name,
              href = EXCLUDED.href,
              uri = EXCLUDED.uri,
              external_url = EXCLUDED.external_url,
              raw_json = EXCLUDED.raw_json
            """,
            (
                artist.get("id"),
                artist.get("name") or "unknown artist",
                _normalize_text(artist.get("name")),
                artist.get("href"),
                artist.get("uri"),
                (artist.get("external_urls") or {}).get("spotify"),
                _json_dumps(artist),
            ),
        )

    def _fetch_dicts(self, cur: psycopg.Cursor[Any]) -> list[dict[str, Any]]:
        columns = [item.name for item in cur.description]
        rows = []
        for row in cur.fetchall():
            record = {}
            for index, value in enumerate(row):
                if isinstance(value, datetime):
                    record[columns[index]] = value.isoformat()
                else:
                    record[columns[index]] = value
            rows.append(record)
        return rows
