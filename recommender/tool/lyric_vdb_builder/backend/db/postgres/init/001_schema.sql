CREATE SCHEMA IF NOT EXISTS music;
SET search_path TO music, public;

DO $$
BEGIN
  IF NOT EXISTS (SELECT 1 FROM pg_type WHERE typname = 'run_status') THEN
    CREATE TYPE run_status AS ENUM ('running', 'success', 'failed');
  END IF;
  IF NOT EXISTS (SELECT 1 FROM pg_type WHERE typname = 'media_item_type') THEN
    CREATE TYPE media_item_type AS ENUM ('track', 'episode', 'unknown');
  END IF;
  IF NOT EXISTS (SELECT 1 FROM pg_type WHERE typname = 'lyrics_status') THEN
    CREATE TYPE lyrics_status AS ENUM ('fetched', 'not_found', 'failed', 'blocked');
  END IF;
  IF NOT EXISTS (SELECT 1 FROM pg_type WHERE typname = 'embedding_status') THEN
    CREATE TYPE embedding_status AS ENUM ('created', 'upserted', 'failed', 'deleted');
  END IF;
  IF NOT EXISTS (SELECT 1 FROM pg_type WHERE typname = 'job_type') THEN
    CREATE TYPE job_type AS ENUM ('lyrics_fetch', 'lyrics_nlp', 'lyrics_embed');
  END IF;
  IF NOT EXISTS (SELECT 1 FROM pg_type WHERE typname = 'job_status') THEN
    CREATE TYPE job_status AS ENUM ('pending', 'running', 'done', 'failed', 'cancelled');
  END IF;
END $$;

CREATE OR REPLACE FUNCTION music.touch_updated_at()
RETURNS trigger AS $$
BEGIN
  NEW.updated_at = NOW();
  RETURN NEW;
END;
$$ LANGUAGE plpgsql;

CREATE TABLE IF NOT EXISTS ingest_runs (
  id BIGSERIAL PRIMARY KEY,
  source TEXT NOT NULL DEFAULT 'spotify',
  market TEXT NOT NULL DEFAULT 'JP',
  playlist_limit INTEGER NOT NULL DEFAULT 10 CHECK (playlist_limit > 0),
  started_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
  finished_at TIMESTAMPTZ,
  status run_status NOT NULL DEFAULT 'running',
  playlists_requested INTEGER NOT NULL DEFAULT 0,
  playlists_processed INTEGER NOT NULL DEFAULT 0,
  items_processed INTEGER NOT NULL DEFAULT 0,
  error_message TEXT,
  metadata JSONB NOT NULL DEFAULT '{}'::jsonb
);

CREATE TABLE IF NOT EXISTS spotify_users (
  spotify_user_id TEXT PRIMARY KEY,
  display_name TEXT,
  href TEXT,
  uri TEXT,
  external_url TEXT,
  raw_json JSONB NOT NULL DEFAULT '{}'::jsonb,
  updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE TABLE IF NOT EXISTS songs (
  id BIGSERIAL PRIMARY KEY,
  canonical_key TEXT NOT NULL UNIQUE,
  title TEXT NOT NULL,
  normalized_title TEXT NOT NULL,
  primary_artist_text TEXT,
  normalized_primary_artist_text TEXT,
  duration_ms INTEGER CHECK (duration_ms IS NULL OR duration_ms > 0),
  isrc TEXT,
  language_hint TEXT,
  created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
  updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE UNIQUE INDEX IF NOT EXISTS uq_songs_isrc_not_null
  ON songs (isrc)
  WHERE isrc IS NOT NULL;

CREATE TABLE IF NOT EXISTS playlists (
  spotify_playlist_id TEXT PRIMARY KEY,
  name TEXT NOT NULL,
  description TEXT,
  is_public BOOLEAN,
  collaborative BOOLEAN,
  href TEXT,
  uri TEXT,
  external_url TEXT,
  owner_user_id TEXT REFERENCES spotify_users(spotify_user_id),
  tracks_total INTEGER,
  snapshot_id TEXT,
  images_json JSONB NOT NULL DEFAULT '[]'::jsonb,
  raw_json JSONB NOT NULL DEFAULT '{}'::jsonb,
  last_synced_run_id BIGINT REFERENCES ingest_runs(id),
  updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE INDEX IF NOT EXISTS idx_playlists_owner_user_id
  ON playlists (owner_user_id);

CREATE TABLE IF NOT EXISTS albums (
  spotify_album_id TEXT PRIMARY KEY,
  name TEXT NOT NULL,
  album_type TEXT,
  release_date TEXT,
  release_date_precision TEXT,
  total_tracks INTEGER,
  href TEXT,
  uri TEXT,
  external_url TEXT,
  images_json JSONB NOT NULL DEFAULT '[]'::jsonb,
  raw_json JSONB NOT NULL DEFAULT '{}'::jsonb,
  updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE TABLE IF NOT EXISTS artists (
  spotify_artist_id TEXT PRIMARY KEY,
  name TEXT NOT NULL,
  normalized_name TEXT,
  href TEXT,
  uri TEXT,
  external_url TEXT,
  raw_json JSONB NOT NULL DEFAULT '{}'::jsonb,
  updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE TABLE IF NOT EXISTS tracks (
  spotify_track_id TEXT PRIMARY KEY,
  song_id BIGINT REFERENCES songs(id),
  name TEXT NOT NULL,
  normalized_name TEXT,
  spotify_album_id TEXT REFERENCES albums(spotify_album_id),
  duration_ms INTEGER CHECK (duration_ms IS NULL OR duration_ms > 0),
  explicit BOOLEAN,
  popularity INTEGER CHECK (popularity IS NULL OR (popularity >= 0 AND popularity <= 100)),
  preview_url TEXT,
  track_number INTEGER,
  disc_number INTEGER,
  is_playable BOOLEAN,
  is_local BOOLEAN,
  linked_from_track_id TEXT,
  href TEXT,
  uri TEXT,
  external_url TEXT,
  isrc TEXT,
  available_markets JSONB NOT NULL DEFAULT '[]'::jsonb,
  external_ids_json JSONB NOT NULL DEFAULT '{}'::jsonb,
  raw_json JSONB NOT NULL DEFAULT '{}'::jsonb,
  updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE INDEX IF NOT EXISTS idx_tracks_song_id
  ON tracks (song_id);

CREATE INDEX IF NOT EXISTS idx_tracks_isrc
  ON tracks (isrc);

CREATE TABLE IF NOT EXISTS track_artists (
  spotify_track_id TEXT NOT NULL REFERENCES tracks(spotify_track_id) ON DELETE CASCADE,
  spotify_artist_id TEXT NOT NULL REFERENCES artists(spotify_artist_id),
  artist_order SMALLINT NOT NULL CHECK (artist_order >= 0),
  is_primary BOOLEAN NOT NULL DEFAULT FALSE,
  PRIMARY KEY (spotify_track_id, spotify_artist_id)
);

CREATE INDEX IF NOT EXISTS idx_track_artists_artist
  ON track_artists (spotify_artist_id);

CREATE TABLE IF NOT EXISTS playlist_items (
  id BIGSERIAL PRIMARY KEY,
  run_id BIGINT NOT NULL REFERENCES ingest_runs(id) ON DELETE CASCADE,
  spotify_playlist_id TEXT NOT NULL REFERENCES playlists(spotify_playlist_id),
  playlist_snapshot_id TEXT,
  item_position INTEGER NOT NULL CHECK (item_position >= 0),
  item_type media_item_type NOT NULL DEFAULT 'track',
  spotify_track_id TEXT REFERENCES tracks(spotify_track_id),
  spotify_episode_id TEXT,
  item_name TEXT,
  item_href TEXT,
  item_uri TEXT,
  added_at TIMESTAMPTZ,
  added_by_user_id TEXT REFERENCES spotify_users(spotify_user_id),
  is_local BOOLEAN,
  raw_json JSONB NOT NULL DEFAULT '{}'::jsonb,
  fetched_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
  UNIQUE (run_id, spotify_playlist_id, item_position)
);

CREATE INDEX IF NOT EXISTS idx_playlist_items_track_id
  ON playlist_items (spotify_track_id);

CREATE INDEX IF NOT EXISTS idx_playlist_items_playlist_pos
  ON playlist_items (spotify_playlist_id, item_position);

CREATE TABLE IF NOT EXISTS saved_tracks (
  spotify_user_id TEXT NOT NULL REFERENCES spotify_users(spotify_user_id),
  spotify_track_id TEXT NOT NULL REFERENCES tracks(spotify_track_id),
  run_id BIGINT REFERENCES ingest_runs(id) ON DELETE SET NULL,
  added_at TIMESTAMPTZ,
  raw_json JSONB NOT NULL DEFAULT '{}'::jsonb,
  fetched_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
  updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
  PRIMARY KEY (spotify_user_id, spotify_track_id)
);

CREATE INDEX IF NOT EXISTS idx_saved_tracks_track_id
  ON saved_tracks (spotify_track_id);

CREATE INDEX IF NOT EXISTS idx_saved_tracks_added_at
  ON saved_tracks (added_at DESC);

CREATE TABLE IF NOT EXISTS lyrics (
  id BIGSERIAL PRIMARY KEY,
  song_id BIGINT NOT NULL REFERENCES songs(id) ON DELETE CASCADE,
  source TEXT NOT NULL,
  source_ref TEXT,
  language_code VARCHAR(16),
  is_synced BOOLEAN NOT NULL DEFAULT FALSE,
  plain_text TEXT,
  synced_text TEXT,
  lyrics_hash CHAR(64),
  license_text TEXT,
  provider_metadata JSONB NOT NULL DEFAULT '{}'::jsonb,
  status lyrics_status NOT NULL DEFAULT 'fetched',
  fetched_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
  updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
  UNIQUE (song_id, source, lyrics_hash)
);

CREATE INDEX IF NOT EXISTS idx_lyrics_song_source
  ON lyrics (song_id, source);

CREATE TABLE IF NOT EXISTS lyrics_chunks (
  id BIGSERIAL PRIMARY KEY,
  lyrics_id BIGINT NOT NULL REFERENCES lyrics(id) ON DELETE CASCADE,
  chunk_index INTEGER NOT NULL CHECK (chunk_index >= 0),
  chunk_text TEXT NOT NULL,
  token_count INTEGER CHECK (token_count IS NULL OR token_count >= 0),
  start_ms INTEGER CHECK (start_ms IS NULL OR start_ms >= 0),
  end_ms INTEGER CHECK (end_ms IS NULL OR end_ms >= 0),
  chunk_hash CHAR(64),
  metadata JSONB NOT NULL DEFAULT '{}'::jsonb,
  created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
  UNIQUE (lyrics_id, chunk_index)
);

CREATE INDEX IF NOT EXISTS idx_lyrics_chunks_lyrics_id
  ON lyrics_chunks (lyrics_id);

CREATE TABLE IF NOT EXISTS embeddings (
  id BIGSERIAL PRIMARY KEY,
  chunk_id BIGINT NOT NULL REFERENCES lyrics_chunks(id) ON DELETE CASCADE,
  vector_store TEXT NOT NULL,
  vector_namespace TEXT NOT NULL DEFAULT '',
  vector_id TEXT NOT NULL,
  model_name TEXT NOT NULL,
  model_version TEXT NOT NULL DEFAULT '',
  prompt_version TEXT NOT NULL DEFAULT '',
  dimensions INTEGER NOT NULL CHECK (dimensions > 0),
  purpose TEXT NOT NULL DEFAULT 'lyrics_semantic',
  status embedding_status NOT NULL DEFAULT 'created',
  metadata JSONB NOT NULL DEFAULT '{}'::jsonb,
  created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
  updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
  UNIQUE (vector_store, vector_namespace, vector_id),
  UNIQUE (chunk_id, model_name, model_version, prompt_version)
);

CREATE INDEX IF NOT EXISTS idx_embeddings_chunk_id
  ON embeddings (chunk_id);

CREATE TABLE IF NOT EXISTS enrichment_jobs (
  id BIGSERIAL PRIMARY KEY,
  job_type job_type NOT NULL,
  status job_status NOT NULL DEFAULT 'pending',
  priority SMALLINT NOT NULL DEFAULT 100,
  song_id BIGINT REFERENCES songs(id) ON DELETE CASCADE,
  lyrics_id BIGINT REFERENCES lyrics(id) ON DELETE CASCADE,
  chunk_id BIGINT REFERENCES lyrics_chunks(id) ON DELETE CASCADE,
  spotify_track_id TEXT REFERENCES tracks(spotify_track_id) ON DELETE CASCADE,
  run_after TIMESTAMPTZ NOT NULL DEFAULT NOW(),
  attempt_count INTEGER NOT NULL DEFAULT 0,
  max_retries INTEGER NOT NULL DEFAULT 3,
  last_error TEXT,
  payload JSONB NOT NULL DEFAULT '{}'::jsonb,
  dedupe_key TEXT,
  created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
  updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
  CHECK (
    (song_id IS NOT NULL)::int +
    (lyrics_id IS NOT NULL)::int +
    (chunk_id IS NOT NULL)::int +
    (spotify_track_id IS NOT NULL)::int >= 1
  )
);

CREATE UNIQUE INDEX IF NOT EXISTS uq_enrichment_jobs_dedupe_key
  ON enrichment_jobs (dedupe_key)
  WHERE dedupe_key IS NOT NULL;

CREATE INDEX IF NOT EXISTS idx_enrichment_jobs_status_run_after
  ON enrichment_jobs (status, run_after, priority);

CREATE TRIGGER trg_songs_updated_at
BEFORE UPDATE ON songs
FOR EACH ROW EXECUTE FUNCTION music.touch_updated_at();

CREATE TRIGGER trg_spotify_users_updated_at
BEFORE UPDATE ON spotify_users
FOR EACH ROW EXECUTE FUNCTION music.touch_updated_at();

CREATE TRIGGER trg_playlists_updated_at
BEFORE UPDATE ON playlists
FOR EACH ROW EXECUTE FUNCTION music.touch_updated_at();

CREATE TRIGGER trg_albums_updated_at
BEFORE UPDATE ON albums
FOR EACH ROW EXECUTE FUNCTION music.touch_updated_at();

CREATE TRIGGER trg_artists_updated_at
BEFORE UPDATE ON artists
FOR EACH ROW EXECUTE FUNCTION music.touch_updated_at();

CREATE TRIGGER trg_tracks_updated_at
BEFORE UPDATE ON tracks
FOR EACH ROW EXECUTE FUNCTION music.touch_updated_at();

CREATE TRIGGER trg_saved_tracks_updated_at
BEFORE UPDATE ON saved_tracks
FOR EACH ROW EXECUTE FUNCTION music.touch_updated_at();

CREATE TRIGGER trg_lyrics_updated_at
BEFORE UPDATE ON lyrics
FOR EACH ROW EXECUTE FUNCTION music.touch_updated_at();

CREATE TRIGGER trg_embeddings_updated_at
BEFORE UPDATE ON embeddings
FOR EACH ROW EXECUTE FUNCTION music.touch_updated_at();

CREATE TRIGGER trg_enrichment_jobs_updated_at
BEFORE UPDATE ON enrichment_jobs
FOR EACH ROW EXECUTE FUNCTION music.touch_updated_at();
