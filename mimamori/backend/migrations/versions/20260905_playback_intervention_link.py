"""link playback sessions back to the intervention that caused them

Phase B task B4, implementing section 11.2 of the design document.

This is what makes decision D2 actually work. D2 says only attempt 1 feeds the
reranker, and the filter on the TAN_recommender side reads
``metadata_json->>'attempt_no'``. Without these columns that key is never
populated, every attempt looks like attempt 1 to the ``COALESCE(..., 1)``
fallback, and the filter silently does nothing -- the exact bias D2 exists to
keep out of the ranking.

The route to the recommender is already built: the forwarder joins this table
and copies ``_METADATA_FIELDS`` into the outcome's metadata. Adding the columns
here and the names there is the whole change; TAN_recommender's schema is not
touched.
"""

from __future__ import annotations

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql


revision = "20260905_playback_link"
down_revision = "20260904_intervention_candidate"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column(
        "music_playback_session",
        # Nullable on purpose: ordinary playback outside an intervention is
        # still observed and scored exactly as before.
        sa.Column("intervention_id", postgresql.UUID(as_uuid=True), nullable=True),
    )
    op.add_column(
        "music_playback_session",
        sa.Column("attempt_no", sa.Integer(), nullable=True),
    )
    op.add_column(
        "music_playback_session",
        # plateau | worsening | verify_rebound | candidate_exhausted.
        # Distinguishes the reasons behind end_reason='policy_switch'.
        sa.Column("policy_switch_reason", sa.Text(), nullable=True),
    )
    op.create_index(
        "idx_music_playback_session_intervention",
        "music_playback_session",
        ["intervention_id", "attempt_no"],
        postgresql_where=sa.text("intervention_id IS NOT NULL"),
    )


def downgrade() -> None:
    op.drop_index(
        "idx_music_playback_session_intervention",
        table_name="music_playback_session",
    )
    op.drop_column("music_playback_session", "policy_switch_reason")
    op.drop_column("music_playback_session", "attempt_no")
    op.drop_column("music_playback_session", "intervention_id")
