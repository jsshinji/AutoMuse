"""add the loop owner lease

Phase B of the continuous intervention loop (task B1).

Phase A ran single-process by convention, documented in the acceptance list as
"do not use --workers". Phase B issues real playback commands, so a second
process no longer means duplicated samples -- it means two processes sending
conflicting commands to one driver's player.

The failure this table exists to stop is silent. ``close_stale_running_sessions``
is an unconditional ``WHERE state = 'running'``: a second instance starting up
marks the first instance's in-flight playback session ``discarded`` while the
first still holds it in memory. Nothing raises, nothing warns, and the data is
wrong afterwards.

One row, so ownership is a row-level fact the database arbitrates rather than
something the processes have to agree on between themselves.
"""

from __future__ import annotations

from alembic import op
import sqlalchemy as sa


revision = "20260902_loop_owner_lease"
down_revision = "20260901_intervention_loop"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "music_loop_owner_lease",
        # Named rather than a bare singleton row, so a future second lease
        # (say, a separate forwarder owner) does not need another table.
        sa.Column("lease_name", sa.Text(), primary_key=True),
        # Unique per process start. Deliberately not host+pid alone: a crashed
        # process restarting onto the same pid must not look like the same
        # owner and silently inherit a lease it never acquired.
        sa.Column("owner_id", sa.Text(), nullable=False),
        sa.Column("acquired_at_utc", sa.TIMESTAMP(timezone=True), nullable=False),
        sa.Column("heartbeat_at_utc", sa.TIMESTAMP(timezone=True), nullable=False),
        # The only field takeover is decided on. A holder that stops
        # heartbeating loses the lease here and nowhere else.
        sa.Column("expires_at_utc", sa.TIMESTAMP(timezone=True), nullable=False),
        sa.Column("hostname", sa.Text(), nullable=True),
        sa.Column("pid", sa.Integer(), nullable=True),
        sa.Column(
            "created_at",
            sa.TIMESTAMP(timezone=True),
            nullable=False,
            server_default=sa.text("NOW()"),
        ),
    )


def downgrade() -> None:
    op.drop_table("music_loop_owner_lease")
