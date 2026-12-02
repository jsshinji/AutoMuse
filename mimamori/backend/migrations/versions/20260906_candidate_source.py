"""record where each batch of intervention candidates came from

Phase C task C5. B2 fixed the queue when the intervention opened and never
refilled it, so every row had exactly one origin and recording it would have
said nothing. Phase C appends a fresh batch on each re-recommendation, and
without this column the audit cannot tell the tracks chosen before the driver
responded from the ones chosen because of how the driver responded -- which is
the difference Phase C exists to make.

``initial`` for the queue written when the session opens, ``attempt_{n}`` for a
batch appended while attempt *n* was being decided. Backfilled to ``initial``,
which is what every existing row is.
"""

from __future__ import annotations

from alembic import op
import sqlalchemy as sa


revision = "20260906_candidate_source"
down_revision = "20260905_playback_link"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column(
        "music_intervention_candidate",
        sa.Column(
            "source",
            sa.Text(),
            nullable=False,
            server_default="initial",
        ),
    )


def downgrade() -> None:
    op.drop_column("music_intervention_candidate", "source")
