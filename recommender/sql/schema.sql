-- EOS Music Recommender Service standalone PostgreSQL schema.
-- Safe to run repeatedly on a clean or existing local PoC database.
--
-- Kept in sync with alembic revision 20260812_0001. Covers only the
-- public.music_* tables this service owns; the `music` schema is provisioned
-- by tool/backend/db/postgres.
--
-- For databases created before 20260812_0001, see sql/drop_deprecated_tables.sql.

CREATE TABLE IF NOT EXISTS music_track_catalog (
    track_id TEXT PRIMARY KEY,
    title TEXT NOT NULL,
    artist TEXT NOT NULL,
    artist_ids_json JSONB,
    album TEXT,
    external_url TEXT,
    image_url TEXT,
    source TEXT NOT NULL DEFAULT 'spotify',
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE INDEX IF NOT EXISTS idx_music_track_catalog_artist
    ON music_track_catalog (artist);

CREATE TABLE IF NOT EXISTS music_track_feature (
    track_id TEXT PRIMARY KEY REFERENCES music_track_catalog(track_id) ON DELETE CASCADE,
    title TEXT NOT NULL DEFAULT '',
    artist TEXT NOT NULL DEFAULT '',
    album TEXT,
    source TEXT NOT NULL DEFAULT 'spotify',
    genres_json JSONB NOT NULL DEFAULT '[]'::jsonb,
    tags_json JSONB NOT NULL DEFAULT '[]'::jsonb,
    lyrics_text TEXT,
    lyrics_language TEXT,
    metadata_json JSONB NOT NULL DEFAULT '{}'::jsonb,
    embedding_vector_json JSONB,
    embedding_model TEXT,
    feature_status TEXT NOT NULL DEFAULT 'pending',
    last_error TEXT,
    built_at TIMESTAMPTZ,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE INDEX IF NOT EXISTS idx_music_track_feature_status
    ON music_track_feature (feature_status, updated_at);

CREATE TABLE IF NOT EXISTS music_user_track_event (
    id BIGSERIAL PRIMARY KEY,
    event_key TEXT NOT NULL,
    driver_id TEXT NOT NULL,
    track_id TEXT NOT NULL,
    event_type TEXT NOT NULL,
    event_weight DOUBLE PRECISION NOT NULL DEFAULT 0.0,
    event_source TEXT NOT NULL,
    event_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    metadata_json JSONB,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    CONSTRAINT uq_music_user_track_event_key UNIQUE (event_key)
);

CREATE INDEX IF NOT EXISTS idx_music_user_track_event_driver
    ON music_user_track_event (driver_id, event_at);

CREATE INDEX IF NOT EXISTS idx_music_user_track_event_track
    ON music_user_track_event (track_id);

CREATE TABLE IF NOT EXISTS music_user_track_score (
    driver_id TEXT NOT NULL,
    track_id TEXT NOT NULL,
    score DOUBLE PRECISION NOT NULL DEFAULT 0.0,
    positive_count INTEGER NOT NULL DEFAULT 0,
    negative_count INTEGER NOT NULL DEFAULT 0,
    last_event_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    CONSTRAINT pk_music_user_track_score PRIMARY KEY (driver_id, track_id)
);

CREATE INDEX IF NOT EXISTS idx_music_user_track_score_driver
    ON music_user_track_score (driver_id, score);

CREATE TABLE IF NOT EXISTS music_spotify_token (
    driver_id TEXT PRIMARY KEY,
    access_token TEXT NOT NULL,
    token_type TEXT NOT NULL DEFAULT 'Bearer',
    scope TEXT,
    expires_at TIMESTAMPTZ,
    refresh_token TEXT,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE TABLE IF NOT EXISTS music_recommendation_feedback (
    id BIGSERIAL PRIMARY KEY,
    recommendation_id TEXT,
    context_id TEXT NOT NULL,
    driver_id TEXT NOT NULL,
    track_id TEXT NOT NULL,
    user_action TEXT NOT NULL,
    mapped_action TEXT NOT NULL,
    observe_at_sec INTEGER NOT NULL,
    heart_rate_bpm_delta DOUBLE PRECISION,
    stress_score_delta DOUBLE PRECISION,
    emotion_score_delta DOUBLE PRECISION,
    playback_is_playing BOOLEAN,
    playback_track_id TEXT,
    playback_position_ms INTEGER,
    client_created_at_utc TIMESTAMPTZ,
    received_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    CONSTRAINT uq_music_recommendation_feedback UNIQUE (context_id, track_id, observe_at_sec)
);

CREATE INDEX IF NOT EXISTS idx_music_recommendation_feedback_driver
    ON music_recommendation_feedback (driver_id, received_at);

-- Effect-scoring ledger for the self-improving reranker (Phase 2).
-- Deliberately separate from music_user_track_event: that table's weights use a
-- LIKE=4.0 / DISLIKE=-3.0 / SKIP=-1.0 scale, incompatible with the -2..+1
-- effect scale, and mixing them would contaminate the existing reranker signals.
CREATE TABLE IF NOT EXISTS music_track_effect_event (
    id BIGSERIAL PRIMARY KEY,
    event_key TEXT NOT NULL,
    play_session_id TEXT NOT NULL,
    context_id TEXT NOT NULL,
    driver_id TEXT NOT NULL,
    track_id TEXT NOT NULL,
    target_effect TEXT,
    baseline_band SMALLINT,
    baseline_mean DOUBLE PRECISION,
    baseline_n INTEGER NOT NULL DEFAULT 0,
    effect_mean DOUBLE PRECISION,
    effect_n INTEGER NOT NULL DEFAULT 0,
    coverage_ratio DOUBLE PRECISION,
    oriented_gain DOUBLE PRECISION,
    provisional_grade TEXT NOT NULL,
    unknown_reason TEXT,
    end_reason TEXT,
    completion_ratio DOUBLE PRECISION,
    skip_at_ms INTEGER,
    rule_version TEXT NOT NULL,
    occurred_at_utc TIMESTAMPTZ NOT NULL,
    metadata_json JSONB NOT NULL DEFAULT '{}'::jsonb,
    received_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    CONSTRAINT uq_music_track_effect_event_key UNIQUE (event_key)
);

CREATE INDEX IF NOT EXISTS idx_music_track_effect_event_driver
    ON music_track_effect_event (driver_id, occurred_at_utc);

CREATE INDEX IF NOT EXISTS idx_music_track_effect_event_track
    ON music_track_effect_event (track_id, occurred_at_utc);

CREATE INDEX IF NOT EXISTS idx_music_track_effect_event_band
    ON music_track_effect_event (target_effect, baseline_band);

-- Retrieval provenance for the text x audio hybrid RAG rollout (P1).
-- One row per candidate actually returned by /decide. Without it the fusion
-- scores in score_detail exist only in the response body, so an effect outcome
-- arriving later cannot be attributed to the retrieval configuration that
-- produced it -- which is the whole question the audio branch has to answer.
-- Joins to music_track_effect_event and music_recommendation_feedback on
-- (context_id, track_id).
CREATE TABLE IF NOT EXISTS music_recommendation_retrieval_snapshot (
    id BIGSERIAL PRIMARY KEY,
    context_id TEXT NOT NULL,
    recommendation_id TEXT,
    driver_id TEXT NOT NULL,
    track_id TEXT NOT NULL,
    target_effect TEXT,
    -- 0-based position in the list the driver actually saw.
    rank INTEGER NOT NULL,
    candidate_source TEXT,
    strategy TEXT,
    -- audio_arm is assignment; audio_enabled means audio retrieval returned
    -- usable track hits for this request, including hits with a zero score.
    audio_enabled BOOLEAN NOT NULL DEFAULT FALSE,
    audio_arm TEXT,
    -- The reranker's own arm, recorded so the two experiment layers can be
    -- separated instead of confounded.
    effect_arm TEXT,
    -- NULL means the branch contributed nothing to this row (fallback
    -- candidates, or a branch that was off or failed). 0.0 means it ran and
    -- scored zero. The difference matters when reading the results.
    lyrics_similarity DOUBLE PRECISION,
    audio_similarity DOUBLE PRECISION,
    fusion_weight_lyrics DOUBLE PRECISION,
    fusion_weight_audio DOUBLE PRECISION,
    fused_score DOUBLE PRECISION,
    final_score DOUBLE PRECISION,
    why TEXT,
    lyrics_collection TEXT,
    audio_collection TEXT,
    audio_embedding_model TEXT,
    audio_prompt_version TEXT,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    CONSTRAINT uq_music_recommendation_retrieval_snapshot
        UNIQUE (context_id, track_id)
);

CREATE INDEX IF NOT EXISTS idx_music_recommendation_retrieval_snapshot_created
    ON music_recommendation_retrieval_snapshot (created_at);

CREATE INDEX IF NOT EXISTS idx_music_recommendation_retrieval_snapshot_arm
    ON music_recommendation_retrieval_snapshot (audio_enabled, target_effect, created_at);

-- One row per retrieval context for offline lyrics/audio recall replay. Query
-- vectors are deliberately stored separately from candidate rows so their
-- storage cost does not grow with candidate_policy.limit.
CREATE TABLE IF NOT EXISTS music_recommendation_query_snapshot (
    context_id TEXT PRIMARY KEY,
    recommendation_id TEXT,
    driver_id TEXT NOT NULL,
    target_effect TEXT,
    audio_arm TEXT,
    audio_retrieval_used BOOLEAN NOT NULL DEFAULT FALSE,
    lyrics_query_text TEXT NOT NULL,
    audio_query_text TEXT,
    lyrics_query_embedding DOUBLE PRECISION[],
    audio_query_embedding DOUBLE PRECISION[],
    vector_namespace TEXT NOT NULL,
    lyrics_collection TEXT,
    lyrics_embedding_provider TEXT NOT NULL,
    lyrics_embedding_model TEXT NOT NULL,
    lyrics_embedding_model_version TEXT NOT NULL,
    lyrics_prompt_version TEXT NOT NULL,
    lyrics_embedding_dimensions INTEGER,
    audio_collection TEXT,
    audio_embedding_provider TEXT,
    audio_embedding_model TEXT,
    audio_embedding_model_version TEXT,
    audio_prompt_version TEXT,
    audio_embedding_dimensions INTEGER,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE INDEX IF NOT EXISTS idx_music_recommendation_query_snapshot_created
    ON music_recommendation_query_snapshot (created_at);

CREATE INDEX IF NOT EXISTS idx_music_recommendation_query_snapshot_effect
    ON music_recommendation_query_snapshot (target_effect, created_at);
