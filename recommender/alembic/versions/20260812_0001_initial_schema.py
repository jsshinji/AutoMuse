"""Initial schema for the recommender service (squashed baseline).

Replaces the previous chain ``20260531_0001`` -> ``20260608_01`` ->
``20260721_01`` -> ``20260803_01``. Those revisions no longer exist; an
existing database must be re-stamped to this revision rather than upgraded
(see docs/operations/deployment.md).

Scope: only ``public.music_*``, the tables this service owns. The ``music``
schema (tracks/songs/albums/lyrics/embeddings/...) is provisioned and migrated
by ``tool/backend/db/postgres`` and is read here as an external dependency —
this chain must never create or drop anything in it.

Three tables from earlier specifications are deliberately absent:
``music_item_similarity`` and ``music_recommendation_model_run`` (item-CF
pipeline, deleted in 9b5ee53) and ``music_user_tag_profile`` (its only writer,
``ProfileRepository``, lost its last caller in the same commit). Databases
provisioned before this revision still carry them; drop them with
``sql/drop_deprecated_tables.sql``.

Revision ID: 20260812_0001
Revises:
Create Date: 2026-08-12 00:00:00
"""
from __future__ import annotations

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql


revision = "20260812_0001"
down_revision = None
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "music_track_catalog",
        sa.Column("track_id", sa.Text(), nullable=False),
        sa.Column("title", sa.Text(), nullable=False),
        sa.Column("artist", sa.Text(), nullable=False),
        sa.Column("artist_ids_json", postgresql.JSONB(astext_type=sa.Text()), nullable=True),
        sa.Column("album", sa.Text(), nullable=True),
        sa.Column("external_url", sa.Text(), nullable=True),
        sa.Column("image_url", sa.Text(), nullable=True),
        sa.Column("source", sa.Text(), nullable=False, server_default="spotify"),
        sa.Column(
            "created_at",
            sa.TIMESTAMP(timezone=True),
            nullable=False,
            server_default=sa.text("NOW()"),
        ),
        sa.Column(
            "updated_at",
            sa.TIMESTAMP(timezone=True),
            nullable=False,
            server_default=sa.text("NOW()"),
        ),
        sa.PrimaryKeyConstraint("track_id"),
    )
    op.create_index(
        "idx_music_track_catalog_artist",
        "music_track_catalog",
        ["artist"],
    )

    op.create_table(
        "music_track_feature",
        sa.Column("track_id", sa.Text(), nullable=False),
        sa.Column("title", sa.Text(), nullable=False, server_default=""),
        sa.Column("artist", sa.Text(), nullable=False, server_default=""),
        sa.Column("album", sa.Text(), nullable=True),
        sa.Column("source", sa.Text(), nullable=False, server_default="spotify"),
        sa.Column(
            "genres_json",
            postgresql.JSONB(astext_type=sa.Text()),
            nullable=False,
            server_default=sa.text("'[]'::jsonb"),
        ),
        sa.Column(
            "tags_json",
            postgresql.JSONB(astext_type=sa.Text()),
            nullable=False,
            server_default=sa.text("'[]'::jsonb"),
        ),
        sa.Column("lyrics_text", sa.Text(), nullable=True),
        sa.Column("lyrics_language", sa.Text(), nullable=True),
        sa.Column(
            "metadata_json",
            postgresql.JSONB(astext_type=sa.Text()),
            nullable=False,
            server_default=sa.text("'{}'::jsonb"),
        ),
        sa.Column(
            "embedding_vector_json",
            postgresql.JSONB(astext_type=sa.Text()),
            nullable=True,
        ),
        sa.Column("embedding_model", sa.Text(), nullable=True),
        sa.Column("feature_status", sa.Text(), nullable=False, server_default="pending"),
        sa.Column("last_error", sa.Text(), nullable=True),
        sa.Column("built_at", sa.TIMESTAMP(timezone=True), nullable=True),
        sa.Column(
            "created_at",
            sa.TIMESTAMP(timezone=True),
            nullable=False,
            server_default=sa.text("NOW()"),
        ),
        sa.Column(
            "updated_at",
            sa.TIMESTAMP(timezone=True),
            nullable=False,
            server_default=sa.text("NOW()"),
        ),
        sa.ForeignKeyConstraint(
            ["track_id"],
            ["music_track_catalog.track_id"],
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("track_id"),
    )
    op.create_index(
        "idx_music_track_feature_status",
        "music_track_feature",
        ["feature_status", "updated_at"],
    )

    op.create_table(
        "music_user_track_event",
        sa.Column("id", sa.BigInteger(), autoincrement=True, nullable=False),
        sa.Column("event_key", sa.Text(), nullable=False),
        sa.Column("driver_id", sa.Text(), nullable=False),
        sa.Column("track_id", sa.Text(), nullable=False),
        sa.Column("event_type", sa.Text(), nullable=False),
        sa.Column("event_weight", sa.Float(), nullable=False, server_default="0.0"),
        sa.Column("event_source", sa.Text(), nullable=False),
        sa.Column(
            "event_at",
            sa.TIMESTAMP(timezone=True),
            nullable=False,
            server_default=sa.text("NOW()"),
        ),
        sa.Column("metadata_json", postgresql.JSONB(astext_type=sa.Text()), nullable=True),
        sa.Column(
            "created_at",
            sa.TIMESTAMP(timezone=True),
            nullable=False,
            server_default=sa.text("NOW()"),
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("event_key", name="uq_music_user_track_event_key"),
    )
    op.create_index(
        "idx_music_user_track_event_driver",
        "music_user_track_event",
        ["driver_id", "event_at"],
    )
    op.create_index(
        "idx_music_user_track_event_track",
        "music_user_track_event",
        ["track_id"],
    )

    op.create_table(
        "music_user_track_score",
        sa.Column("driver_id", sa.Text(), nullable=False),
        sa.Column("track_id", sa.Text(), nullable=False),
        sa.Column("score", sa.Float(), nullable=False, server_default="0.0"),
        sa.Column("positive_count", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("negative_count", sa.Integer(), nullable=False, server_default="0"),
        sa.Column(
            "last_event_at",
            sa.TIMESTAMP(timezone=True),
            nullable=False,
            server_default=sa.text("NOW()"),
        ),
        sa.Column(
            "updated_at",
            sa.TIMESTAMP(timezone=True),
            nullable=False,
            server_default=sa.text("NOW()"),
        ),
        sa.PrimaryKeyConstraint("driver_id", "track_id", name="pk_music_user_track_score"),
    )
    op.create_index(
        "idx_music_user_track_score_driver",
        "music_user_track_score",
        ["driver_id", "score"],
    )

    op.create_table(
        "music_spotify_token",
        sa.Column("driver_id", sa.Text(), nullable=False),
        sa.Column("access_token", sa.Text(), nullable=False),
        sa.Column("token_type", sa.Text(), nullable=False, server_default="Bearer"),
        sa.Column("scope", sa.Text(), nullable=True),
        sa.Column("expires_at", sa.TIMESTAMP(timezone=True), nullable=True),
        sa.Column("refresh_token", sa.Text(), nullable=True),
        sa.Column(
            "created_at",
            sa.TIMESTAMP(timezone=True),
            nullable=False,
            server_default=sa.text("NOW()"),
        ),
        sa.Column(
            "updated_at",
            sa.TIMESTAMP(timezone=True),
            nullable=False,
            server_default=sa.text("NOW()"),
        ),
        sa.PrimaryKeyConstraint("driver_id"),
    )
    op.create_index(
        "idx_music_spotify_token_expires_at",
        "music_spotify_token",
        ["expires_at"],
    )

    op.create_table(
        "music_recommendation_feedback",
        sa.Column("id", sa.BigInteger(), autoincrement=True, nullable=False),
        sa.Column("recommendation_id", sa.Text(), nullable=True),
        sa.Column("context_id", sa.Text(), nullable=False),
        sa.Column("driver_id", sa.Text(), nullable=False),
        sa.Column("track_id", sa.Text(), nullable=False),
        sa.Column("user_action", sa.Text(), nullable=False),
        sa.Column("mapped_action", sa.Text(), nullable=False),
        sa.Column("observe_at_sec", sa.Integer(), nullable=False),
        sa.Column("heart_rate_bpm_delta", sa.Float(), nullable=True),
        sa.Column("stress_score_delta", sa.Float(), nullable=True),
        sa.Column("emotion_score_delta", sa.Float(), nullable=True),
        sa.Column("playback_is_playing", sa.Boolean(), nullable=True),
        sa.Column("playback_track_id", sa.Text(), nullable=True),
        sa.Column("playback_position_ms", sa.Integer(), nullable=True),
        sa.Column("client_created_at_utc", sa.TIMESTAMP(timezone=True), nullable=True),
        sa.Column(
            "received_at",
            sa.TIMESTAMP(timezone=True),
            nullable=False,
            server_default=sa.text("NOW()"),
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint(
            "context_id",
            "track_id",
            "observe_at_sec",
            name="uq_music_recommendation_feedback",
        ),
    )
    op.create_index(
        "idx_music_recommendation_feedback_driver",
        "music_recommendation_feedback",
        ["driver_id", "received_at"],
    )

    # Effect-scoring ledger for the self-improving reranker (Phase 2).
    # Deliberately separate from music_user_track_event: that table's weights
    # use a LIKE=4.0 / DISLIKE=-3.0 / SKIP=-1.0 scale, incompatible with the
    # -2..+1 effect scale, and mixing them would contaminate the existing
    # reranker signals.
    op.create_table(
        "music_track_effect_event",
        sa.Column("id", sa.BigInteger(), autoincrement=True, nullable=False),
        # 'outcome:{play_session_id}'. Makes re-delivery idempotent.
        sa.Column("event_key", sa.Text(), nullable=False),
        sa.Column("play_session_id", sa.Text(), nullable=False),
        sa.Column("context_id", sa.Text(), nullable=False),
        sa.Column("driver_id", sa.Text(), nullable=False),
        sa.Column("track_id", sa.Text(), nullable=False),
        sa.Column("target_effect", sa.Text(), nullable=True),
        # Grouping key for residualisation. Derived from baseline_mean on
        # ingest, kept alongside the raw value so it can be re-derived.
        sa.Column("baseline_band", sa.SmallInteger(), nullable=True),
        sa.Column("baseline_mean", sa.Float(), nullable=True),
        sa.Column("baseline_n", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("effect_mean", sa.Float(), nullable=True),
        sa.Column("effect_n", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("coverage_ratio", sa.Float(), nullable=True),
        # NULL for unknown/discarded outcomes. Not residualised: that needs
        # cross-driver baseline statistics and happens at aggregation time.
        sa.Column("oriented_gain", sa.Float(), nullable=True),
        # What TAN_mimamori concluded locally. Terminal for skip, unknown and
        # discarded; for the physiological grades the final answer is recomputed
        # in Phase 3 from residualised gain, hence "provisional".
        sa.Column("provisional_grade", sa.Text(), nullable=False),
        sa.Column("unknown_reason", sa.Text(), nullable=True),
        sa.Column("end_reason", sa.Text(), nullable=True),
        sa.Column("completion_ratio", sa.Float(), nullable=True),
        sa.Column("skip_at_ms", sa.Integer(), nullable=True),
        sa.Column("rule_version", sa.Text(), nullable=False),
        sa.Column("occurred_at_utc", sa.TIMESTAMP(timezone=True), nullable=False),
        sa.Column(
            "metadata_json",
            postgresql.JSONB(astext_type=sa.Text()),
            nullable=False,
            server_default=sa.text("'{}'::jsonb"),
        ),
        sa.Column(
            "received_at",
            sa.TIMESTAMP(timezone=True),
            nullable=False,
            server_default=sa.text("NOW()"),
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("event_key", name="uq_music_track_effect_event_key"),
    )
    op.create_index(
        "idx_music_track_effect_event_driver",
        "music_track_effect_event",
        ["driver_id", "occurred_at_utc"],
    )
    op.create_index(
        "idx_music_track_effect_event_track",
        "music_track_effect_event",
        ["track_id", "occurred_at_utc"],
    )
    op.create_index(
        "idx_music_track_effect_event_band",
        "music_track_effect_event",
        ["target_effect", "baseline_band"],
    )


def downgrade() -> None:
    op.drop_table("music_track_effect_event")
    op.drop_table("music_recommendation_feedback")
    op.drop_table("music_spotify_token")
    op.drop_table("music_user_track_score")
    op.drop_table("music_user_track_event")
    op.drop_table("music_track_feature")
    op.drop_table("music_track_catalog")
