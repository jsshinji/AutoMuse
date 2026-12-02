"""track the active playback device on an intervention

Phase B task B3. Phase A deliberately left this column out: it never issued a
playback command, so it had nothing to target and a column nothing writes to
would have suggested the feature existed.

The value comes from the ``GET /me/player`` poll the observer already runs, not
from ``GET /me/player/devices``. It is therefore the device the driver is
actually listening on, which is the one a switch has to target, and it costs no
extra Spotify call.
"""

from __future__ import annotations

from alembic import op
import sqlalchemy as sa


revision = "20260903_intervention_device"
down_revision = "20260902_loop_owner_lease"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column(
        "music_intervention_session",
        # Cleared when a command against it fails, so a stale id is never
        # retried; the next poll supplies a fresh one.
        sa.Column("last_device_id", sa.Text(), nullable=True),
    )


def downgrade() -> None:
    op.drop_column("music_intervention_session", "last_device_id")
