"""add the continuous intervention loop tables

Phase A of the continuous intervention loop. Two tables:

* ``music_intervention_session``    -- one persistent goal-driven intervention.
* ``music_intervention_transition`` -- its audit trail.

The audit table is not optional even though Phase A only runs in shadow mode.
Shadow mode's entire output *is* the audit trail, and Phase D calibrates the
thresholds from it; without the table Phase A produces nothing.

Two columns from the design document are deliberately absent here:
``last_device_id`` and ``takeover_active``/``takeover_track_id``. They belong
to decisions D4 and D8, which are Phase B and gated on a privacy review
respectively. Creating columns nothing writes to invites a later reader to
assume the feature exists.
"""

from __future__ import annotations

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql


revision = "20260901_intervention_loop"
down_revision = "20260812_initial_schema"
branch_labels = None
depends_on = None


# States in which a session is still being advanced. Kept here rather than
# imported so the migration stays independent of application code.
ACTIVE_STATES = ("idle", "selecting", "playing", "evaluating", "verifying", "suspended")


def upgrade() -> None:
    op.create_table(
        "music_intervention_session",
        sa.Column("intervention_id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("driver_id", sa.Text(), nullable=False),
        sa.Column("tension_session_id", postgresql.UUID(as_uuid=True), nullable=True),
        # The context_id of the trigger that created this session. Unique, so a
        # redelivered trigger cannot open a second intervention.
        sa.Column("trigger_context_id", sa.Text(), nullable=False),
        sa.Column("target_effect", sa.Text(), nullable=True),
        # The achievement band, frozen at creation. Deliberately not the same
        # as scoring.py's single-point target: the band answers "is the driver
        # in the goal range", the point answers "how far did this track move
        # them". See design document section 6.1.
        sa.Column("target_low", sa.Float(), nullable=True),
        sa.Column("target_high", sa.Float(), nullable=True),
        sa.Column("target_rule_version", sa.Text(), nullable=False),
        # The intervention baseline, fixed for the whole session. Distinct from
        # a playback session's own baseline, which for attempt >= 2 falls
        # inside the previous track.
        sa.Column("baseline_fusion_mean", sa.Float(), nullable=True),
        sa.Column("baseline_n", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("current_fusion_mean", sa.Float(), nullable=True),
        sa.Column("current_distance", sa.Float(), nullable=True),
        sa.Column("state", sa.Text(), nullable=False, server_default="idle"),
        sa.Column("attempt_no", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("max_attempts", sa.Integer(), nullable=False, server_default="3"),
        # Bound counters. Without them a driver whose sensor never recovers
        # would idle away the entire duration budget in `playing`.
        sa.Column("consecutive_unknown", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("verify_rebounds", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("started_at_utc", sa.TIMESTAMP(timezone=True), nullable=False),
        sa.Column("deadline_at_utc", sa.TIMESTAMP(timezone=True), nullable=False),
        # When the session entered `suspended`, for the suspend timeout that
        # takes it to the `abandoned` terminal state.
        sa.Column("suspended_at_utc", sa.TIMESTAMP(timezone=True), nullable=True),
        sa.Column("completed_at_utc", sa.TIMESTAMP(timezone=True), nullable=True),
        sa.Column("end_reason", sa.Text(), nullable=True),
        # Optimistic lock. Two ticks must never both advance the same session.
        sa.Column("version", sa.Integer(), nullable=False, server_default="1"),
        sa.Column("last_evaluated_at_utc", sa.TIMESTAMP(timezone=True), nullable=True),
        # When the current track started. The minimum switch interval is
        # measured from here, so a plateau cannot cause a switch seconds after
        # the previous one.
        sa.Column("last_switch_at_utc", sa.TIMESTAMP(timezone=True), nullable=True),
        # Candidates left in this intervention's queue. Phase A never consumes
        # them; Phase B needs the count to tell "try the next track" from
        # "music has run out of options".
        sa.Column("candidates_remaining", sa.Integer(), nullable=False, server_default="0"),
        # Distance at the previous evaluation, for recent_progress.
        sa.Column("previous_distance", sa.Float(), nullable=True),
        # The evaluation result awaiting confirmation, and how many consecutive
        # evaluations have agreed with it.
        sa.Column("pending_direction", sa.Text(), nullable=True),
        sa.Column("pending_direction_count", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("target_entered_at_utc", sa.TIMESTAMP(timezone=True), nullable=True),
        sa.Column(
            "metadata_json",
            postgresql.JSONB(astext_type=sa.Text()),
            nullable=False,
            server_default=sa.text("'{}'::jsonb"),
        ),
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
        sa.UniqueConstraint(
            "trigger_context_id",
            name="uq_music_intervention_session_trigger",
        ),
    )
    op.create_index(
        "idx_music_intervention_session_driver",
        "music_intervention_session",
        ["driver_id", "started_at_utc"],
    )
    op.create_index(
        "idx_music_intervention_session_state",
        "music_intervention_session",
        ["state", "started_at_utc"],
    )
    # At most one active intervention per driver. A plain unique constraint
    # cannot express "only while active", so this is a partial index.
    op.create_index(
        "uq_music_intervention_active_driver",
        "music_intervention_session",
        ["driver_id"],
        unique=True,
        postgresql_where=sa.text(
            "state IN ({})".format(", ".join(f"'{state}'" for state in ACTIVE_STATES))
        ),
    )

    op.create_table(
        "music_intervention_transition",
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
        # transition        -- the state machine moved
        # shadow_evaluation -- an evaluation ran and recorded what it would do
        # escalation_observed -- a trigger arrived while a session was active
        #
        # The latter two do not change state, so from_state == to_state.
        sa.Column("event_type", sa.Text(), nullable=False),
        sa.Column("from_state", sa.Text(), nullable=False),
        sa.Column("to_state", sa.Text(), nullable=False),
        sa.Column("reason", sa.Text(), nullable=True),
        # What the state machine would have done. In Phase A it is never
        # executed; this column is the whole point of the shadow run.
        sa.Column("suggested_action", sa.Text(), nullable=True),
        sa.Column("evaluation_result", sa.Text(), nullable=True),
        sa.Column("current_distance", sa.Float(), nullable=True),
        sa.Column("recent_progress", sa.Float(), nullable=True),
        sa.Column("overall_progress", sa.Float(), nullable=True),
        # The same window scored with scoring.py's single-point formula, for
        # side-by-side comparison only. Never delivered, never used to decide
        # anything. See design document section 6.3.
        sa.Column("oriented_gain_snapshot", sa.Float(), nullable=True),
        sa.Column(
            "fusion_window_json",
            postgresql.JSONB(astext_type=sa.Text()),
            nullable=False,
            server_default=sa.text("'{}'::jsonb"),
        ),
        sa.Column("attempt_no", sa.Integer(), nullable=True),
        sa.Column("play_session_id", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column("occurred_at_utc", sa.TIMESTAMP(timezone=True), nullable=False),
        sa.Column(
            "created_at",
            sa.TIMESTAMP(timezone=True),
            nullable=False,
            server_default=sa.text("NOW()"),
        ),
    )
    op.create_index(
        "idx_music_intervention_transition_session",
        "music_intervention_transition",
        ["intervention_id", "occurred_at_utc"],
    )
    op.create_index(
        "idx_music_intervention_transition_event",
        "music_intervention_transition",
        ["event_type", "occurred_at_utc"],
    )


def downgrade() -> None:
    op.drop_index(
        "idx_music_intervention_transition_event",
        table_name="music_intervention_transition",
    )
    op.drop_index(
        "idx_music_intervention_transition_session",
        table_name="music_intervention_transition",
    )
    op.drop_table("music_intervention_transition")

    op.drop_index(
        "uq_music_intervention_active_driver",
        table_name="music_intervention_session",
    )
    op.drop_index(
        "idx_music_intervention_session_state",
        table_name="music_intervention_session",
    )
    op.drop_index(
        "idx_music_intervention_session_driver",
        table_name="music_intervention_session",
    )
    op.drop_table("music_intervention_session")
