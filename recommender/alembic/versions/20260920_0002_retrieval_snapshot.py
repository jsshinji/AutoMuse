"""Retrieval provenance snapshot for the text x audio hybrid RAG rollout.

One row per candidate ``/decide`` actually returned. Before this table the
fusion breakdown lived only in ``score_detail`` inside the response body, so an
effect outcome arriving minutes later could not be attributed to the retrieval
configuration that produced it. Measuring whether the audio branch helps is
impossible without that join, which is why this lands before the A/B switch
rather than with it.

Joins to ``music_track_effect_event`` and ``music_recommendation_feedback`` on
``(context_id, track_id)``.

Deliberately not reusing ``music.embeddings``: that table is the resume cursor
for ``rebuild_vector_index.py`` and its SQL does not filter by ``purpose``, so
writing anything else into it corrupts lyrics rebuilds.

Revision ID: 20260920_0002
Revises: 20260812_0001
Create Date: 2026-09-20 00:00:00
"""
from __future__ import annotations

from alembic import op
import sqlalchemy as sa


revision = "20260920_0002"
down_revision = "20260812_0001"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "music_recommendation_retrieval_snapshot",
        sa.Column("id", sa.BigInteger(), autoincrement=True, nullable=False),
        sa.Column("context_id", sa.Text(), nullable=False),
        sa.Column("recommendation_id", sa.Text(), nullable=True),
        sa.Column("driver_id", sa.Text(), nullable=False),
        sa.Column("track_id", sa.Text(), nullable=False),
        sa.Column("target_effect", sa.Text(), nullable=True),
        # 0-based position in the list the driver actually saw.
        sa.Column("rank", sa.Integer(), nullable=False),
        sa.Column("candidate_source", sa.Text(), nullable=True),
        sa.Column("strategy", sa.Text(), nullable=True),
        # audio_arm is assignment; audio_enabled means audio retrieval returned
        # usable track hits for this request, including hits with a zero score.
        sa.Column(
            "audio_enabled",
            sa.Boolean(),
            nullable=False,
            server_default=sa.text("FALSE"),
        ),
        sa.Column("audio_arm", sa.Text(), nullable=True),
        # The reranker's own arm, recorded so the two experiment layers can be
        # separated instead of confounded.
        sa.Column("effect_arm", sa.Text(), nullable=True),
        # NULL means the branch contributed nothing to this row (fallback
        # candidates, or a branch that was off or failed). 0.0 means it ran and
        # scored zero. The difference matters when reading the results.
        sa.Column("lyrics_similarity", sa.Float(), nullable=True),
        sa.Column("audio_similarity", sa.Float(), nullable=True),
        sa.Column("fusion_weight_lyrics", sa.Float(), nullable=True),
        sa.Column("fusion_weight_audio", sa.Float(), nullable=True),
        sa.Column("fused_score", sa.Float(), nullable=True),
        sa.Column("final_score", sa.Float(), nullable=True),
        sa.Column("why", sa.Text(), nullable=True),
        sa.Column("lyrics_collection", sa.Text(), nullable=True),
        sa.Column("audio_collection", sa.Text(), nullable=True),
        sa.Column("audio_embedding_model", sa.Text(), nullable=True),
        sa.Column("audio_prompt_version", sa.Text(), nullable=True),
        sa.Column(
            "created_at",
            sa.TIMESTAMP(timezone=True),
            nullable=False,
            server_default=sa.text("NOW()"),
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint(
            "context_id",
            "track_id",
            name="uq_music_recommendation_retrieval_snapshot",
        ),
    )
    op.create_index(
        "idx_music_recommendation_retrieval_snapshot_created",
        "music_recommendation_retrieval_snapshot",
        ["created_at"],
    )
    op.create_index(
        "idx_music_recommendation_retrieval_snapshot_arm",
        "music_recommendation_retrieval_snapshot",
        ["audio_enabled", "target_effect", "created_at"],
    )


def downgrade() -> None:
    op.drop_table("music_recommendation_retrieval_snapshot")
