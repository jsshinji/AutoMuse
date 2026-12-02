-- Add the token table expected by TAN recommender when the main database
-- was initialized from the upstream API_Test schema under schema `music`.
-- This table is created in `public` because the current service code queries
-- `music_spotify_token` without a schema-qualified name.

CREATE TABLE IF NOT EXISTS public.music_spotify_token (
    driver_id TEXT PRIMARY KEY,
    access_token TEXT NOT NULL,
    token_type TEXT NOT NULL DEFAULT 'Bearer',
    scope TEXT,
    expires_at TIMESTAMPTZ,
    refresh_token TEXT,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE INDEX IF NOT EXISTS idx_music_spotify_token_expires_at
    ON public.music_spotify_token (expires_at);
