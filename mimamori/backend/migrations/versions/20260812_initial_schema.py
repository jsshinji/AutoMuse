"""create the EOS music schema

This replaces the seven migrations that ran from 20260511 to 20260803_02. All
deployed databases were rebuilt from empty at this point, so no device carries
history that needs replaying and the old chain has no remaining value.

The squash also drops what the chain was still carrying but the application
never used:

* ``music_user_tag_profile`` -- from the abandoned local preference-profile
  design. ``FeedbackEngine`` writes ``music_feedback_event`` and forwards to
  TAN_recommender; nothing has ever read or written this table.
* ``music_spotify_token``    -- Spotify OAuth moved to TAN_recommender and the
  local store is ``InMemorySpotifyTokenStore``, so the table was dead on
  arrival for the current design.
* the five Route A collaborative-filtering tables -- created by 20260516 and
  dropped again by 20260608. They cancel out and simply do not appear here.
"""

from __future__ import annotations

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql


revision = "20260812_initial_schema"
down_revision = None
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "music_recommendation_snapshot",
        sa.Column("id", sa.BigInteger(), primary_key=True),
        sa.Column("context_id", sa.Text(), nullable=False),
        sa.Column("driver_id", sa.Text(), nullable=False),
        sa.Column("strategy", sa.Text(), nullable=False),
        sa.Column("event_type", sa.Text(), nullable=False),
        sa.Column("target_effect", sa.Text(), nullable=False),
        sa.Column("autoplay", sa.Boolean(), nullable=False, server_default=sa.text("FALSE")),
        sa.Column("degraded", sa.Boolean(), nullable=False, server_default=sa.text("FALSE")),
        sa.Column("confidence", sa.Float(), nullable=False, server_default="0.0"),
        sa.Column("trace_json", postgresql.JSONB(astext_type=sa.Text()), nullable=True),
        sa.Column("response_json", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column(
            "created_at",
            sa.TIMESTAMP(timezone=True),
            nullable=False,
            server_default=sa.text("NOW()"),
        ),
        sa.UniqueConstraint("context_id"),
    )
    op.create_index(
        "idx_music_recommendation_snapshot_driver",
        "music_recommendation_snapshot",
        ["driver_id", "created_at"],
    )

    op.create_table(
        "music_recommendation_item",
        sa.Column("id", sa.BigInteger(), primary_key=True),
        sa.Column("snapshot_id", sa.BigInteger(), nullable=False),
        sa.Column("rank", sa.Integer(), nullable=False),
        sa.Column("track_id", sa.Text(), nullable=False),
        sa.Column("title", sa.Text(), nullable=False),
        sa.Column("artist", sa.Text(), nullable=False),
        sa.Column("score_final", sa.Float(), nullable=False, server_default="0.0"),
        sa.Column("score_detail_json", postgresql.JSONB(astext_type=sa.Text()), nullable=True),
        sa.Column("why", sa.Text(), nullable=False),
        sa.Column(
            "selected",
            sa.Boolean(),
            nullable=False,
            server_default=sa.text("FALSE"),
        ),
        sa.Column(
            "created_at",
            sa.TIMESTAMP(timezone=True),
            nullable=False,
            server_default=sa.text("NOW()"),
        ),
        sa.ForeignKeyConstraint(
            ["snapshot_id"],
            ["music_recommendation_snapshot.id"],
            ondelete="CASCADE",
        ),
        sa.UniqueConstraint("snapshot_id", "rank", name="uq_music_recommendation_item_rank"),
    )
    op.create_index(
        "idx_music_recommendation_item_snapshot",
        "music_recommendation_item",
        ["snapshot_id"],
    )

    op.create_table(
        "music_feedback_event",
        sa.Column("id", sa.BigInteger(), primary_key=True),
        sa.Column("idempotency_key", sa.Text(), nullable=False),
        sa.Column("context_id", sa.Text(), nullable=False),
        sa.Column("driver_id", sa.Text(), nullable=False),
        sa.Column("observe_at_sec", sa.Integer(), nullable=False),
        sa.Column("user_action", sa.Text(), nullable=False),
        sa.Column("mapped_action", sa.Text(), nullable=False),
        sa.Column("track_id", sa.Text(), nullable=True),
        sa.Column("delta_json", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        # Which pipeline produced the event; nullable because rows predating the
        # automatic observation path carry no source.
        sa.Column("source", sa.Text(), nullable=True),
        sa.Column(
            "created_at",
            sa.TIMESTAMP(timezone=True),
            nullable=False,
            server_default=sa.text("NOW()"),
        ),
        sa.UniqueConstraint("idempotency_key", name="uq_music_feedback_event_idempotency"),
    )
    op.create_index(
        "idx_music_feedback_event_driver",
        "music_feedback_event",
        ["driver_id", "created_at"],
    )
    op.create_index(
        "idx_music_feedback_event_context",
        "music_feedback_event",
        ["context_id"],
    )

    # Self-improving reranker, Phase 1. One row per playback of one track, its
    # Fusion time series, and the measurement derived from it. The raw sample
    # series is kept deliberately: without it a scoring-rule change cannot be
    # replayed against past playbacks. At a 5 second interval a 3 minute track
    # produces roughly 36 rows.
    op.create_table(
        "music_playback_session",
        sa.Column("play_session_id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("context_id", sa.Text(), nullable=False),
        sa.Column("driver_id", sa.Text(), nullable=False),
        sa.Column("track_id", sa.Text(), nullable=False),
        sa.Column("recommendation_id", sa.Text(), nullable=True),
        sa.Column("target_effect", sa.Text(), nullable=True),
        sa.Column("started_at_utc", sa.TIMESTAMP(timezone=True), nullable=False),
        sa.Column("ended_at_utc", sa.TIMESTAMP(timezone=True), nullable=True),
        sa.Column("start_reason", sa.Text(), nullable=False),
        sa.Column("end_reason", sa.Text(), nullable=True),
        sa.Column("track_duration_ms", sa.Integer(), nullable=True),
        sa.Column("played_ms", sa.Integer(), nullable=True),
        sa.Column("skip_at_ms", sa.Integer(), nullable=True),
        sa.Column("completion_ratio", sa.Float(), nullable=True),
        # Control variable for the carry-over effect of the previous track.
        sa.Column("prev_track_id", sa.Text(), nullable=True),
        sa.Column("tension_session_id", postgresql.UUID(as_uuid=True), nullable=True),
        # Non-recommended tracks are still observed, but only for audit.
        sa.Column(
            "is_recommended",
            sa.Boolean(),
            nullable=False,
            server_default=sa.text("false"),
        ),
        sa.Column("state", sa.Text(), nullable=False, server_default="running"),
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
    )
    op.create_index(
        "idx_music_playback_session_driver",
        "music_playback_session",
        ["driver_id", "started_at_utc"],
    )
    op.create_index(
        "idx_music_playback_session_track",
        "music_playback_session",
        ["track_id", "started_at_utc"],
    )
    op.create_index(
        "idx_music_playback_session_state",
        "music_playback_session",
        ["state"],
    )

    op.create_table(
        "music_playback_tension_sample",
        sa.Column("id", sa.BigInteger(), primary_key=True),
        sa.Column(
            "play_session_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("music_playback_session.play_session_id", ondelete="CASCADE"),
            nullable=False,
        ),
        # Relative to playback start. Negative values are the pre-roll baseline.
        sa.Column("offset_ms", sa.Integer(), nullable=False),
        sa.Column("sampled_at_utc", sa.TIMESTAMP(timezone=True), nullable=False),
        sa.Column("fusion_level", sa.SmallInteger(), nullable=True),
        sa.Column("au_level", sa.SmallInteger(), nullable=True),
        sa.Column("rri_level", sa.SmallInteger(), nullable=True),
        sa.Column("rri_value", sa.Float(), nullable=True),
        sa.Column("measurement_status", sa.Text(), nullable=True),
        sa.Column("fusion_valid", sa.Boolean(), nullable=False, server_default=sa.text("false")),
        sa.Column("age_sec", sa.Float(), nullable=True),
        sa.Column("tension_sequence", sa.Integer(), nullable=True),
        sa.Column("tension_session_id", postgresql.UUID(as_uuid=True), nullable=True),
        # actionable mirrors tension_bridge_policy.is_actionable so that the
        # usable predicate stays identical across the two consumers.
        sa.Column("actionable", sa.Boolean(), nullable=False, server_default=sa.text("false")),
        sa.Column("reason", sa.Text(), nullable=True),
        sa.Column(
            "created_at",
            sa.TIMESTAMP(timezone=True),
            nullable=False,
            server_default=sa.text("NOW()"),
        ),
        sa.UniqueConstraint(
            "play_session_id",
            "offset_ms",
            name="uq_music_playback_tension_sample_offset",
        ),
    )
    op.create_index(
        "idx_music_playback_tension_sample_session",
        "music_playback_tension_sample",
        ["play_session_id", "offset_ms"],
    )

    op.create_table(
        "music_playback_outcome",
        sa.Column(
            "play_session_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("music_playback_session.play_session_id", ondelete="CASCADE"),
            primary_key=True,
        ),
        sa.Column("driver_id", sa.Text(), nullable=False),
        sa.Column("track_id", sa.Text(), nullable=False),
        sa.Column("context_id", sa.Text(), nullable=False),
        sa.Column("target_effect", sa.Text(), nullable=True),
        sa.Column("baseline_mean", sa.Float(), nullable=True),
        sa.Column("baseline_n", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("effect_mean", sa.Float(), nullable=True),
        sa.Column("effect_n", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("coverage_ratio", sa.Float(), nullable=True),
        # Not residualised. Residualisation needs cross-driver baseline
        # statistics and happens in TAN_recommender.
        sa.Column("oriented_gain", sa.Float(), nullable=True),
        sa.Column("skip_at_ms", sa.Integer(), nullable=True),
        sa.Column("completion_ratio", sa.Float(), nullable=True),
        sa.Column("end_reason", sa.Text(), nullable=True),
        sa.Column(
            "driving_context_json",
            postgresql.JSONB(astext_type=sa.Text()),
            nullable=False,
            server_default=sa.text("'{}'::jsonb"),
        ),
        # Provisional because grading is only final after residualisation.
        sa.Column("provisional_grade", sa.Text(), nullable=False),
        sa.Column("unknown_reason", sa.Text(), nullable=True),
        sa.Column("rule_version", sa.Text(), nullable=False),
        sa.Column(
            "scored_at",
            sa.TIMESTAMP(timezone=True),
            nullable=False,
            server_default=sa.text("NOW()"),
        ),
        # NULL means still awaiting delivery to TAN_recommender.
        sa.Column("forwarded_at", sa.TIMESTAMP(timezone=True), nullable=True),
        # The delivery sweep drains oldest-first, so a row that can never be
        # delivered would block everything behind it forever. Counting attempts
        # lets the sweep give up on it, and the recorded error keeps the failure
        # visible instead of silent.
        sa.Column("forward_attempts", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("forward_error", sa.Text(), nullable=True),
        sa.Column("forward_last_attempt_at", sa.TIMESTAMP(timezone=True), nullable=True),
    )
    op.create_index(
        "idx_music_playback_outcome_driver",
        "music_playback_outcome",
        ["driver_id", "scored_at"],
    )
    op.create_index(
        "idx_music_playback_outcome_grade",
        "music_playback_outcome",
        ["provisional_grade", "scored_at"],
    )
    op.create_index(
        "idx_music_playback_outcome_pending_forward",
        "music_playback_outcome",
        ["scored_at"],
        postgresql_where=sa.text("forwarded_at IS NULL"),
    )


def downgrade() -> None:
    op.drop_index(
        "idx_music_playback_outcome_pending_forward",
        table_name="music_playback_outcome",
    )
    op.drop_index("idx_music_playback_outcome_grade", table_name="music_playback_outcome")
    op.drop_index("idx_music_playback_outcome_driver", table_name="music_playback_outcome")
    op.drop_table("music_playback_outcome")

    op.drop_index(
        "idx_music_playback_tension_sample_session",
        table_name="music_playback_tension_sample",
    )
    op.drop_table("music_playback_tension_sample")

    op.drop_index("idx_music_playback_session_state", table_name="music_playback_session")
    op.drop_index("idx_music_playback_session_track", table_name="music_playback_session")
    op.drop_index("idx_music_playback_session_driver", table_name="music_playback_session")
    op.drop_table("music_playback_session")

    op.drop_index("idx_music_feedback_event_context", table_name="music_feedback_event")
    op.drop_index("idx_music_feedback_event_driver", table_name="music_feedback_event")
    op.drop_table("music_feedback_event")

    op.drop_index(
        "idx_music_recommendation_item_snapshot",
        table_name="music_recommendation_item",
    )
    op.drop_table("music_recommendation_item")

    op.drop_index(
        "idx_music_recommendation_snapshot_driver",
        table_name="music_recommendation_snapshot",
    )
    op.drop_table("music_recommendation_snapshot")
