"""add the intervention candidate queue

Phase B task B2. Phase A stored only ``candidates_remaining``, a count, because
shadow mode never consumed a queue. Phase B plays through it, so it has to know
which tracks, in what order, and which have already been tried.

The queue is fixed when the intervention opens and is never refilled while it
runs. That is a deliberate constraint rather than a simplification: the
2026-08-30 acceptance measured ``/decision`` at 173-193 seconds against a local
model, so calling the recommender from inside the loop would put minutes
between "this track has plateaued" and "a different one is playing", by which
time the evaluation that justified the switch is long stale. Context-aware
re-recommendation is Phase C and needs that latency solved first.
"""

from __future__ import annotations

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql


revision = "20260904_intervention_candidate"
down_revision = "20260903_intervention_device"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "music_intervention_candidate",
        sa.Column("id", sa.BigInteger(), primary_key=True),
        sa.Column(
            "intervention_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey(
                "music_intervention_session.intervention_id",
                ondelete="CASCADE",
            ),
            nullable=False,
        ),
        # Position in the recommender's ranking. Consumption follows it.
        sa.Column("rank", sa.Integer(), nullable=False),
        sa.Column("track_id", sa.Text(), nullable=False),
        # pending -> played when claimed for an attempt.
        # skipped is for candidates dropped without being played, so the audit
        # can tell "never reached" from "tried and did not work".
        sa.Column("state", sa.Text(), nullable=False, server_default="pending"),
        sa.Column("attempt_no", sa.Integer(), nullable=True),
        sa.Column("played_at_utc", sa.TIMESTAMP(timezone=True), nullable=True),
        sa.Column(
            "created_at",
            sa.TIMESTAMP(timezone=True),
            nullable=False,
            server_default=sa.text("NOW()"),
        ),
        # Makes the insert idempotent: a redelivered trigger writes the same
        # ranks and changes nothing.
        sa.UniqueConstraint(
            "intervention_id", "rank", name="uq_music_intervention_candidate_rank"
        ),
        # One intervention never plays the same track twice, per design
        # document section 10.1. Enforced here rather than in code because a
        # duplicate would silently waste an attempt from a budget of three.
        sa.UniqueConstraint(
            "intervention_id", "track_id", name="uq_music_intervention_candidate_track"
        ),
    )
    # Supports the claim query, which takes the lowest-ranked pending row.
    op.create_index(
        "idx_music_intervention_candidate_pending",
        "music_intervention_candidate",
        ["intervention_id", "rank"],
        postgresql_where=sa.text("state = 'pending'"),
    )


def downgrade() -> None:
    op.drop_index(
        "idx_music_intervention_candidate_pending",
        table_name="music_intervention_candidate",
    )
    op.drop_table("music_intervention_candidate")
