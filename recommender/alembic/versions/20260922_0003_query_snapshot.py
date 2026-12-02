"""One-row-per-context query vectors for offline hybrid retrieval evaluation.

Revision ID: 20260922_0003
Revises: 20260920_0002
Create Date: 2026-09-22 00:00:00
"""
from __future__ import annotations

from alembic import op
import sqlalchemy as sa


revision = "20260922_0003"
down_revision = "20260920_0002"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "music_recommendation_query_snapshot",
        sa.Column("context_id", sa.Text(), nullable=False),
        sa.Column("recommendation_id", sa.Text(), nullable=True),
        sa.Column("driver_id", sa.Text(), nullable=False),
        sa.Column("target_effect", sa.Text(), nullable=True),
        sa.Column("audio_arm", sa.Text(), nullable=True),
        sa.Column(
            "audio_retrieval_used",
            sa.Boolean(),
            nullable=False,
            server_default=sa.text("FALSE"),
        ),
        sa.Column("lyrics_query_text", sa.Text(), nullable=False),
        sa.Column("audio_query_text", sa.Text(), nullable=True),
        sa.Column("lyrics_query_embedding", sa.ARRAY(sa.Float()), nullable=True),
        sa.Column("audio_query_embedding", sa.ARRAY(sa.Float()), nullable=True),
        sa.Column("vector_namespace", sa.Text(), nullable=False),
        sa.Column("lyrics_collection", sa.Text(), nullable=True),
        sa.Column("lyrics_embedding_provider", sa.Text(), nullable=False),
        sa.Column("lyrics_embedding_model", sa.Text(), nullable=False),
        sa.Column("lyrics_embedding_model_version", sa.Text(), nullable=False),
        sa.Column("lyrics_prompt_version", sa.Text(), nullable=False),
        sa.Column("lyrics_embedding_dimensions", sa.Integer(), nullable=True),
        sa.Column("audio_collection", sa.Text(), nullable=True),
        sa.Column("audio_embedding_provider", sa.Text(), nullable=True),
        sa.Column("audio_embedding_model", sa.Text(), nullable=True),
        sa.Column("audio_embedding_model_version", sa.Text(), nullable=True),
        sa.Column("audio_prompt_version", sa.Text(), nullable=True),
        sa.Column("audio_embedding_dimensions", sa.Integer(), nullable=True),
        sa.Column(
            "created_at",
            sa.TIMESTAMP(timezone=True),
            nullable=False,
            server_default=sa.text("NOW()"),
        ),
        sa.PrimaryKeyConstraint("context_id"),
    )
    op.create_index(
        "idx_music_recommendation_query_snapshot_created",
        "music_recommendation_query_snapshot",
        ["created_at"],
    )
    op.create_index(
        "idx_music_recommendation_query_snapshot_effect",
        "music_recommendation_query_snapshot",
        ["target_effect", "created_at"],
    )


def downgrade() -> None:
    op.drop_table("music_recommendation_query_snapshot")
