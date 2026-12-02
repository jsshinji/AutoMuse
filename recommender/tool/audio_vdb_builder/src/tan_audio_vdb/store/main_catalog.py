"""Read-only track catalog from the TAN_recommender main music database."""

from __future__ import annotations

from dataclasses import dataclass

from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncEngine


@dataclass(frozen=True, slots=True)
class CatalogTrack:
    spotify_track_id: str
    title: str
    artists: tuple[str, ...]
    album: str
    playlists: tuple[str, ...]
    # Track IDs that the song's lyrics vectors carry. Lyrics and audio results
    # merge only on the same track ID, so another release of the same song
    # would not merge with them.
    lyrics_track_ids: tuple[str, ...]


# Tables are owned by the main database tool (schema ``music``); only read here.
CATALOG_SQL = """
WITH track_artist_names AS (
  SELECT ta.spotify_track_id, array_agg(a.name ORDER BY ta.artist_order) AS names
  FROM music.track_artists ta
  JOIN music.artists a ON a.spotify_artist_id = ta.spotify_artist_id
  GROUP BY ta.spotify_track_id
),
track_playlists AS (
  SELECT pi.spotify_track_id, array_agg(DISTINCT p.name ORDER BY p.name) AS names
  FROM music.playlist_items pi
  JOIN music.playlists p ON p.spotify_playlist_id = pi.spotify_playlist_id
  WHERE pi.spotify_track_id IS NOT NULL
  GROUP BY pi.spotify_track_id
),
song_lyrics_tracks AS (
  SELECT l.song_id, array_agg(DISTINCT e.metadata->>'spotify_track_id') AS track_ids
  FROM music.embeddings e
  JOIN music.lyrics_chunks lc ON lc.id = e.chunk_id
  JOIN music.lyrics l ON l.id = lc.lyrics_id
  WHERE e.status = 'upserted' AND COALESCE(e.metadata->>'spotify_track_id', '') <> ''
  GROUP BY l.song_id
)
SELECT
  t.spotify_track_id,
  t.name AS title,
  COALESCE(al.name, '') AS album,
  COALESCE(tan.names, ARRAY[]::text[]) AS artists,
  COALESCE(tp.names, ARRAY[]::text[]) AS playlists,
  COALESCE(slt.track_ids, ARRAY[]::text[]) AS lyrics_track_ids
FROM music.tracks t
LEFT JOIN music.albums al ON al.spotify_album_id = t.spotify_album_id
LEFT JOIN track_artist_names tan ON tan.spotify_track_id = t.spotify_track_id
LEFT JOIN track_playlists tp ON tp.spotify_track_id = t.spotify_track_id
LEFT JOIN song_lyrics_tracks slt ON slt.song_id = t.song_id
ORDER BY t.spotify_track_id
"""


async def load_catalog(engine: AsyncEngine) -> dict[str, CatalogTrack]:
    async with engine.connect() as connection:
        await connection.execute(text("SET TRANSACTION READ ONLY"))
        rows = (await connection.execute(text(CATALOG_SQL))).mappings().all()
        await connection.rollback()
    return {
        row["spotify_track_id"]: CatalogTrack(
            spotify_track_id=row["spotify_track_id"],
            title=row["title"],
            artists=tuple(row["artists"]),
            album=row["album"],
            playlists=tuple(row["playlists"]),
            lyrics_track_ids=tuple(sorted(row["lyrics_track_ids"])),
        )
        for row in rows
    }
