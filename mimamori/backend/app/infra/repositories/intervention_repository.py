"""Persistence for the intervention loop (Phase A).

One deliberate difference from the other repositories in this package, and it
matters: **``advance`` does not swallow failures.**

The rest of these repositories are best-effort, because a storage failure there
degrades observation but must never break playback. State advancement is not
like that. If a write is lost while the coordinator moves on, the in-memory
view and the row disagree: counters skip, a session that reached a terminal
state stays active and blocks the driver's partial unique index, and the audit
trail no longer explains the behaviour. So ``advance`` reports success or
failure and lets the coordinator decide.

``append_transition`` stays best-effort. Losing one audit row is regrettable
but self-contained, and it must never be able to stop the loop.
"""

from __future__ import annotations

import json
import logging
from dataclasses import dataclass, field
from datetime import datetime
from typing import Any
from uuid import UUID, uuid4

from sqlalchemy import text

from app.infra.db import get_engine


logger = logging.getLogger(__name__)

# Kept in sync with the partial unique index in the 20260901 migration and
# with state_machine.ACTIVE_STATES.
ACTIVE_STATES = ("idle", "selecting", "playing", "evaluating", "verifying", "suspended")


@dataclass(frozen=True, slots=True)
class InterventionSessionRow:
    intervention_id: UUID
    driver_id: str
    trigger_context_id: str
    state: str
    version: int
    started_at_utc: datetime
    deadline_at_utc: datetime
    target_effect: str | None
    target_low: float | None
    target_high: float | None
    target_rule_version: str
    baseline_fusion_mean: float | None
    baseline_n: int
    current_fusion_mean: float | None
    current_distance: float | None
    previous_distance: float | None
    attempt_no: int
    max_attempts: int
    consecutive_unknown: int
    verify_rebounds: int
    pending_direction: str | None
    pending_direction_count: int
    target_entered_at_utc: datetime | None
    suspended_at_utc: datetime | None
    last_evaluated_at_utc: datetime | None
    last_switch_at_utc: datetime | None
    candidates_remaining: int
    tension_session_id: UUID | None
    end_reason: str | None
    completed_at_utc: datetime | None
    last_device_id: str | None = None
    # Whatever the trigger recorded alongside the session. Phase C reads the
    # decide request out of it so a re-recommendation can be built from the
    # same driving context, refreshed with the current reading.
    metadata: dict[str, Any] = field(default_factory=dict)


@dataclass(frozen=True, slots=True)
class SessionUpdate:
    """The mutable half of a session, as produced by one state machine step.

    Every field is written on every advance. Absolute values rather than
    deltas, so there is no arithmetic left to get wrong here.
    """

    state: str
    attempt_no: int
    consecutive_unknown: int
    verify_rebounds: int
    pending_direction: str | None
    pending_direction_count: int
    target_entered_at_utc: datetime | None
    suspended_at_utc: datetime | None
    last_switch_at_utc: datetime | None
    last_evaluated_at_utc: datetime | None = None
    current_fusion_mean: float | None = None
    current_distance: float | None = None
    previous_distance: float | None = None
    candidates_remaining: int = 0
    end_reason: str | None = None
    completed_at_utc: datetime | None = None
    # None leaves the stored value alone; only an explicit clear writes NULL,
    # which is why it is a sentinel rather than a plain optional.
    last_device_id: str | None = None
    clear_device_id: bool = False


@dataclass(frozen=True, slots=True)
class ClaimedCandidate:
    """A candidate taken off the queue for an attempt.

    ``remaining`` is counted in the same statement that claims the row, so the
    session's cached ``candidates_remaining`` is set from the truth rather than
    decremented and allowed to drift.
    """

    track_id: str
    rank: int
    remaining: int


@dataclass(frozen=True, slots=True)
class TransitionRow:
    intervention_id: UUID
    event_type: str
    from_state: str
    to_state: str
    occurred_at_utc: datetime
    reason: str | None = None
    suggested_action: str | None = None
    evaluation_result: str | None = None
    current_distance: float | None = None
    recent_progress: float | None = None
    overall_progress: float | None = None
    oriented_gain_snapshot: float | None = None
    fusion_window: dict[str, Any] | None = None
    attempt_no: int | None = None
    play_session_id: UUID | None = None


# The verdicts the goal evaluator can produce, mirrored by the recommender
# contract. A switch reason outside this set is not a judgement of the track.
_ATTEMPT_VERDICTS = frozenset(
    {"achieved", "improving", "plateau", "worsening", "unknown"}
)


_SELECT_COLUMNS = """
    intervention_id, driver_id, trigger_context_id, state, version,
    started_at_utc, deadline_at_utc, target_effect, target_low, target_high,
    target_rule_version, baseline_fusion_mean, baseline_n,
    current_fusion_mean, current_distance, previous_distance,
    attempt_no, max_attempts, consecutive_unknown, verify_rebounds,
    pending_direction, pending_direction_count, target_entered_at_utc,
    suspended_at_utc, last_evaluated_at_utc, last_switch_at_utc,
    candidates_remaining, tension_session_id, end_reason, completed_at_utc,
    last_device_id, metadata_json
"""


def _as_metadata(raw: Any) -> dict[str, Any]:
    """Normalise the JSONB column, which asyncpg may hand back as text."""

    if isinstance(raw, dict):
        return raw
    if isinstance(raw, (str, bytes)):
        try:
            parsed = json.loads(raw)
        except ValueError:
            return {}
        return parsed if isinstance(parsed, dict) else {}
    return {}


def _to_row(mapping: Any) -> InterventionSessionRow:
    return InterventionSessionRow(
        intervention_id=mapping["intervention_id"],
        driver_id=str(mapping["driver_id"]),
        trigger_context_id=str(mapping["trigger_context_id"]),
        state=str(mapping["state"]),
        version=int(mapping["version"]),
        started_at_utc=mapping["started_at_utc"],
        deadline_at_utc=mapping["deadline_at_utc"],
        target_effect=mapping["target_effect"],
        target_low=mapping["target_low"],
        target_high=mapping["target_high"],
        target_rule_version=str(mapping["target_rule_version"]),
        baseline_fusion_mean=mapping["baseline_fusion_mean"],
        baseline_n=int(mapping["baseline_n"]),
        current_fusion_mean=mapping["current_fusion_mean"],
        current_distance=mapping["current_distance"],
        previous_distance=mapping["previous_distance"],
        attempt_no=int(mapping["attempt_no"]),
        max_attempts=int(mapping["max_attempts"]),
        consecutive_unknown=int(mapping["consecutive_unknown"]),
        verify_rebounds=int(mapping["verify_rebounds"]),
        pending_direction=mapping["pending_direction"],
        pending_direction_count=int(mapping["pending_direction_count"]),
        target_entered_at_utc=mapping["target_entered_at_utc"],
        suspended_at_utc=mapping["suspended_at_utc"],
        last_evaluated_at_utc=mapping["last_evaluated_at_utc"],
        last_switch_at_utc=mapping["last_switch_at_utc"],
        candidates_remaining=int(mapping["candidates_remaining"]),
        tension_session_id=mapping["tension_session_id"],
        end_reason=mapping["end_reason"],
        completed_at_utc=mapping["completed_at_utc"],
        last_device_id=mapping["last_device_id"],
        metadata=_as_metadata(mapping["metadata_json"]),
    )


class InterventionRepository:
    async def create_if_absent(
        self,
        *,
        driver_id: str,
        trigger_context_id: str,
        target_effect: str | None,
        target_low: float | None,
        target_high: float | None,
        target_rule_version: str,
        baseline_fusion_mean: float | None,
        baseline_n: int,
        current_distance: float | None,
        started_at_utc: datetime,
        deadline_at_utc: datetime,
        max_attempts: int,
        candidates_remaining: int,
        tension_session_id: UUID | None = None,
        metadata: dict[str, Any] | None = None,
    ) -> InterventionSessionRow | None:
        """Open a session, or return the existing one for this trigger.

        Opens in ``selecting``: at trigger time nothing is playing yet. The
        coordinator moves it to ``playing`` when it first observes a
        recommended track, which is also what starts attempt 1.

        Idempotent on ``trigger_context_id``: a redelivered trigger cannot open
        a second intervention. Returns ``None`` when the driver already has a
        *different* active session -- the partial unique index rejects it, and
        that rejection is the intended answer, not an error to retry.
        """

        sql = text(
            f"""
            INSERT INTO music_intervention_session (
                intervention_id, driver_id, trigger_context_id, state,
                target_effect, target_low, target_high, target_rule_version,
                baseline_fusion_mean, baseline_n, current_distance,
                previous_distance, started_at_utc, deadline_at_utc,
                max_attempts, candidates_remaining, tension_session_id,
                metadata_json
            )
            VALUES (
                :intervention_id, :driver_id, :trigger_context_id, 'selecting',
                :target_effect, :target_low, :target_high, :target_rule_version,
                :baseline_fusion_mean, :baseline_n, :current_distance,
                :current_distance, :started_at_utc, :deadline_at_utc,
                :max_attempts, :candidates_remaining, :tension_session_id,
                CAST(:metadata_json AS JSONB)
            )
            ON CONFLICT (trigger_context_id) DO NOTHING
            RETURNING {_SELECT_COLUMNS}
            """
        )
        params: dict[str, Any] = {
            "intervention_id": uuid4(),
            "driver_id": driver_id,
            "trigger_context_id": trigger_context_id,
            "target_effect": target_effect,
            "target_low": target_low,
            "target_high": target_high,
            "target_rule_version": target_rule_version,
            "baseline_fusion_mean": baseline_fusion_mean,
            "baseline_n": baseline_n,
            "current_distance": current_distance,
            "started_at_utc": started_at_utc,
            "deadline_at_utc": deadline_at_utc,
            "max_attempts": max_attempts,
            "candidates_remaining": candidates_remaining,
            "tension_session_id": tension_session_id,
            "metadata_json": json.dumps(metadata or {}, ensure_ascii=False),
        }

        try:
            async with get_engine().begin() as conn:
                row = (await conn.execute(sql, params)).mappings().first()
        except Exception as exc:
            # The driver's partial unique index rejecting a second active
            # session is an expected outcome, not a fault. Everything else is
            # logged and also reported as "no session", because creating an
            # intervention must never be able to fail a /decide call.
            logger.warning(
                "intervention session not created for driver=%s context=%s: %s",
                driver_id,
                trigger_context_id,
                exc,
            )
            return None

        if row is not None:
            return _to_row(row)

        # ON CONFLICT DO NOTHING: the trigger already opened one.
        return await self.load_by_trigger(trigger_context_id)

    async def load_by_trigger(self, trigger_context_id: str) -> InterventionSessionRow | None:
        return await self._load_one(
            f"SELECT {_SELECT_COLUMNS} FROM music_intervention_session "
            "WHERE trigger_context_id = :value",
            {"value": trigger_context_id},
        )

    async def load(self, intervention_id: UUID) -> InterventionSessionRow | None:
        return await self._load_one(
            f"SELECT {_SELECT_COLUMNS} FROM music_intervention_session "
            "WHERE intervention_id = :value",
            {"value": intervention_id},
        )

    async def load_active(self, driver_id: str) -> InterventionSessionRow | None:
        """The driver's active session, if any.

        The partial unique index guarantees there is at most one, so no
        ordering is needed to disambiguate.
        """

        return await self._load_one(
            f"SELECT {_SELECT_COLUMNS} FROM music_intervention_session "
            "WHERE driver_id = :value AND state = ANY(:states)",
            {"value": driver_id, "states": list(ACTIVE_STATES)},
        )

    async def list_active(self) -> list[InterventionSessionRow]:
        """Include sessions whose driver has no observable playback yet."""

        sql = text(
            f"SELECT {_SELECT_COLUMNS} FROM music_intervention_session "
            "WHERE state = ANY(:states) ORDER BY started_at_utc ASC"
        )
        try:
            async with get_engine().connect() as conn:
                rows = (await conn.execute(sql, {"states": list(ACTIVE_STATES)})).mappings().all()
        except Exception as exc:  # pragma: no cover - best effort read
            logger.warning("failed to list active interventions: %s", exc)
            return []
        return [_to_row(row) for row in rows]

    async def advance(
        self,
        *,
        intervention_id: UUID,
        expected_version: int,
        update: SessionUpdate,
    ) -> int | None:
        """Write one state machine step. Returns the new version, or None.

        None means the write did not land: either another tick advanced the
        session first (version mismatch) or the database refused. Both are the
        caller's problem to handle -- see the module docstring for why this one
        is not best-effort.
        """

        sql = text(
            """
            UPDATE music_intervention_session
            SET state = :state,
                attempt_no = :attempt_no,
                consecutive_unknown = :consecutive_unknown,
                verify_rebounds = :verify_rebounds,
                pending_direction = :pending_direction,
                pending_direction_count = :pending_direction_count,
                target_entered_at_utc = :target_entered_at_utc,
                suspended_at_utc = :suspended_at_utc,
                last_switch_at_utc = :last_switch_at_utc,
                last_evaluated_at_utc = COALESCE(:last_evaluated_at_utc, last_evaluated_at_utc),
                current_fusion_mean = COALESCE(:current_fusion_mean, current_fusion_mean),
                current_distance = COALESCE(:current_distance, current_distance),
                previous_distance = COALESCE(:previous_distance, previous_distance),
                candidates_remaining = :candidates_remaining,
                last_device_id = CASE
                    WHEN :clear_device_id THEN NULL
                    ELSE COALESCE(:last_device_id, last_device_id)
                END,
                end_reason = :end_reason,
                completed_at_utc = :completed_at_utc,
                version = version + 1,
                updated_at = NOW()
            WHERE intervention_id = :intervention_id
              AND version = :expected_version
            RETURNING version
            """
        )
        params: dict[str, Any] = {
            "intervention_id": intervention_id,
            "expected_version": expected_version,
            "state": update.state,
            "attempt_no": update.attempt_no,
            "consecutive_unknown": update.consecutive_unknown,
            "verify_rebounds": update.verify_rebounds,
            "pending_direction": update.pending_direction,
            "pending_direction_count": update.pending_direction_count,
            "target_entered_at_utc": update.target_entered_at_utc,
            "suspended_at_utc": update.suspended_at_utc,
            "last_switch_at_utc": update.last_switch_at_utc,
            "last_evaluated_at_utc": update.last_evaluated_at_utc,
            "current_fusion_mean": update.current_fusion_mean,
            "current_distance": update.current_distance,
            "previous_distance": update.previous_distance,
            "candidates_remaining": update.candidates_remaining,
            "last_device_id": update.last_device_id,
            "clear_device_id": update.clear_device_id,
            "end_reason": update.end_reason,
            "completed_at_utc": update.completed_at_utc,
        }

        async with get_engine().begin() as conn:
            row = (await conn.execute(sql, params)).first()

        if row is None:
            logger.warning(
                "intervention advance rejected: id=%s expected_version=%s",
                intervention_id,
                expected_version,
            )
            return None
        return int(row[0])

    async def append_transition(self, transition: TransitionRow) -> bool:
        """Best-effort audit write. One lost row must never stop the loop."""

        sql = text(
            """
            INSERT INTO music_intervention_transition (
                intervention_id, event_type, from_state, to_state, reason,
                suggested_action, evaluation_result, current_distance,
                recent_progress, overall_progress, oriented_gain_snapshot,
                fusion_window_json, attempt_no, play_session_id,
                occurred_at_utc
            )
            VALUES (
                :intervention_id, :event_type, :from_state, :to_state, :reason,
                :suggested_action, :evaluation_result, :current_distance,
                :recent_progress, :overall_progress, :oriented_gain_snapshot,
                CAST(:fusion_window_json AS JSONB), :attempt_no,
                :play_session_id, :occurred_at_utc
            )
            """
        )
        params: dict[str, Any] = {
            "intervention_id": transition.intervention_id,
            "event_type": transition.event_type,
            "from_state": transition.from_state,
            "to_state": transition.to_state,
            "reason": transition.reason,
            "suggested_action": transition.suggested_action,
            "evaluation_result": transition.evaluation_result,
            "current_distance": transition.current_distance,
            "recent_progress": transition.recent_progress,
            "overall_progress": transition.overall_progress,
            "oriented_gain_snapshot": transition.oriented_gain_snapshot,
            "fusion_window_json": json.dumps(
                transition.fusion_window or {}, ensure_ascii=False, default=str
            ),
            "attempt_no": transition.attempt_no,
            "play_session_id": transition.play_session_id,
            "occurred_at_utc": transition.occurred_at_utc,
        }

        try:
            async with get_engine().begin() as conn:
                await conn.execute(sql, params)
            return True
        except Exception as exc:  # pragma: no cover - best effort storage
            logger.warning(
                "failed to append intervention transition for %s: %s",
                transition.intervention_id,
                exc,
            )
            return False

    # ------------------------------------------------------------- candidates

    async def insert_candidates(
        self,
        *,
        intervention_id: UUID,
        track_ids: list[str],
        source: str = "initial",
    ) -> int:
        """Add candidates to the end of this intervention's queue. Idempotent.

        Phase B wrote the queue once, at ranks 0..n-1, and never refilled it.
        Phase C appends a re-recommendation while the intervention is running,
        so ranks continue from ``MAX(rank) + 1`` rather than restarting -- a
        restart would collide with the existing ranks and, with
        ``ON CONFLICT DO NOTHING``, silently write nothing at all.

        Tracks already on the queue are skipped rather than rejected. That is
        the backstop for "one intervention never plays the same track twice":
        a re-recommendation is free to return something already played, and it
        must cost neither an error nor an attempt. Skipping them before ranks
        are assigned is what keeps the ranks contiguous.

        Ordering within the batch is preserved through ``WITH ORDINALITY``, so
        the recommender's ranking survives into the queue.

        ``source`` records which batch a row came from -- ``initial`` for the
        queue written when the session opens, ``attempt_{n}`` for one appended
        during attempt *n* -- so the audit can tell tracks chosen before the
        driver responded from tracks chosen because of how they responded.
        """

        if not track_ids:
            return 0

        sql = text(
            """
            INSERT INTO music_intervention_candidate (
                intervention_id, rank, track_id, state, source
            )
            SELECT
                :intervention_id,
                COALESCE(
                    (
                        SELECT MAX(existing.rank)
                        FROM music_intervention_candidate AS existing
                        WHERE existing.intervention_id = :intervention_id
                    ),
                    -1
                ) + CAST(ROW_NUMBER() OVER (ORDER BY incoming.ordinality) AS INTEGER),
                incoming.track_id,
                'pending',
                :source
            FROM UNNEST(CAST(:track_ids AS text[]))
                WITH ORDINALITY AS incoming(track_id, ordinality)
            WHERE NOT EXISTS (
                SELECT 1
                FROM music_intervention_candidate AS present
                WHERE present.intervention_id = :intervention_id
                  AND present.track_id = incoming.track_id
            )
            ON CONFLICT DO NOTHING
            """
        )
        try:
            async with get_engine().begin() as conn:
                result = await conn.execute(
                    sql,
                    {
                        "intervention_id": intervention_id,
                        "track_ids": list(track_ids),
                        "source": source,
                    },
                )
                written = int(result.rowcount or 0)
        except Exception as exc:
            # Best effort, like the session creation it follows: a queue that
            # failed to write leaves an intervention that can observe its first
            # track but not switch, which is strictly better than failing the
            # recommendation that produced it.
            logger.warning(
                "failed to write candidates for intervention %s: %s",
                intervention_id,
                exc,
            )
            return 0
        return written

    async def claim_next_candidate(
        self,
        *,
        intervention_id: UUID,
        attempt_no: int,
        observed_track_id: str | None = None,
    ) -> ClaimedCandidate | None:
        """Take the next pending candidate, or None when the queue is empty.

        When the cockpit already started playback, only claim that track.
        Recheck the session in case takeover occurred during re-ranking.
        One statement, so two ticks racing cannot claim the same row.
        ``FOR UPDATE SKIP LOCKED`` makes a concurrent claim take the next one
        instead of blocking on it.
        """

        sql = text(
            """
            WITH claimed AS (
                UPDATE music_intervention_candidate
                SET state = 'played',
                    attempt_no = :attempt_no,
                    played_at_utc = NOW()
                WHERE id = (
                    SELECT id FROM music_intervention_candidate
                    WHERE intervention_id = :intervention_id AND state = 'pending'
                      AND (CAST(:observed_track_id AS TEXT) IS NULL
                           OR track_id = :observed_track_id)
                      AND EXISTS (
                          SELECT 1 FROM music_intervention_session AS s
                          WHERE s.intervention_id = :intervention_id AND s.state = 'selecting'
                            -- Older deployments also queued recommendation-only decisions.
                            AND NOT EXISTS (
                                SELECT 1 FROM music_recommendation_snapshot AS r
                                WHERE r.context_id = s.trigger_context_id AND r.autoplay = FALSE
                            )
                      )
                    ORDER BY rank ASC
                    FOR UPDATE SKIP LOCKED
                    LIMIT 1
                )
                RETURNING id, track_id, rank
            )
            SELECT
                claimed.track_id,
                claimed.rank,
                (
                    SELECT COUNT(*) FROM music_intervention_candidate AS candidate
                    WHERE candidate.intervention_id = :intervention_id
                      AND candidate.state = 'pending'
                      AND candidate.id <> claimed.id
                ) AS remaining
            FROM claimed
            """
        )
        async with get_engine().begin() as conn:
            row = (
                await conn.execute(
                    sql,
                    {
                        "intervention_id": intervention_id,
                        "attempt_no": attempt_no,
                        "observed_track_id": observed_track_id,
                    },
                )
            ).mappings().first()

        if row is None:
            return None
        return ClaimedCandidate(
            track_id=str(row["track_id"]),
            rank=int(row["rank"]),
            remaining=int(row["remaining"]),
        )

    async def release_candidate(
        self,
        *,
        intervention_id: UUID,
        track_id: str,
    ) -> bool:
        """Put a claimed candidate back on the queue.

        Used when the playback command failed: the failure was the player, not
        the track, and keeping the claim would spend one of only three attempts
        on something that never played a note.

        Deliberately restricted to rows still marked ``played`` for this
        intervention, so it cannot resurrect a track that genuinely ran.
        """

        sql = text(
            """
            UPDATE music_intervention_candidate
            SET state = 'pending', attempt_no = NULL, played_at_utc = NULL
            WHERE intervention_id = :intervention_id
              AND track_id = :track_id
              AND state = 'played'
            RETURNING id
            """
        )
        try:
            async with get_engine().begin() as conn:
                row = (
                    await conn.execute(
                        sql,
                        {"intervention_id": intervention_id, "track_id": track_id},
                    )
                ).first()
        except Exception as exc:
            logger.warning(
                "failed to release candidate %s for intervention %s: %s",
                track_id,
                intervention_id,
                exc,
            )
            return False
        return row is not None

    async def count_pending_candidates(self, intervention_id: UUID) -> int:
        sql = text(
            "SELECT COUNT(*) FROM music_intervention_candidate "
            "WHERE intervention_id = :intervention_id AND state = 'pending'"
        )
        try:
            async with get_engine().connect() as conn:
                row = (
                    await conn.execute(sql, {"intervention_id": intervention_id})
                ).first()
        except Exception as exc:  # pragma: no cover - best effort read
            logger.warning("failed to count pending candidates: %s", exc)
            return 0
        return int(row[0]) if row is not None else 0

    async def list_candidates(self, intervention_id: UUID) -> list[dict[str, Any]]:
        sql = text(
            """
            SELECT rank, track_id, state, attempt_no, played_at_utc, source
            FROM music_intervention_candidate
            WHERE intervention_id = :intervention_id
            ORDER BY rank ASC
            """
        )
        try:
            async with get_engine().connect() as conn:
                rows = (
                    await conn.execute(sql, {"intervention_id": intervention_id})
                ).mappings().all()
        except Exception as exc:  # pragma: no cover - best effort read
            logger.warning("failed to list candidates: %s", exc)
            return []
        return [dict(row) for row in rows]

    async def list_attempt_results(
        self,
        intervention_id: UUID,
    ) -> list[tuple[str, str]]:
        """What each finished attempt of this intervention played, and how it went.

        Read from ``music_playback_session`` rather than from the candidate
        queue, because the queue records only that a track was claimed.
        ``policy_switch_reason`` is the verdict the loop acted on when it moved
        off that track, which is exactly the real-time reading Phase C uses to
        order the next batch of candidates.

        Anything that ended for another reason -- the driver skipped, the
        session was lost, the track is still playing -- reports ``unknown``.
        That is deliberately not ``plateau``: an attempt nobody could judge is
        not evidence against its artist.
        """

        sql = text(
            """
            SELECT track_id, policy_switch_reason
            FROM music_playback_session
            WHERE intervention_id = :intervention_id
              AND attempt_no IS NOT NULL
              AND ended_at_utc IS NOT NULL
            ORDER BY attempt_no ASC
            """
        )
        try:
            async with get_engine().connect() as conn:
                rows = (
                    await conn.execute(sql, {"intervention_id": intervention_id})
                ).mappings().all()
        except Exception as exc:  # pragma: no cover - best effort read
            # The switch proceeds without the history; it only orders
            # candidates.
            logger.warning("failed to read attempt results: %s", exc)
            return []

        results: list[tuple[str, str]] = []
        for row in rows:
            reason = row["policy_switch_reason"]
            verdict = reason if reason in _ATTEMPT_VERDICTS else "unknown"
            results.append((str(row["track_id"]), verdict))
        return results

    # ----------------------------------------------------------------- metrics

    # Evaluations from both modes. The event type records whether the loop
    # could act at the time, which Phase D needs to separate observed-only data
    # from data collected while it was steering.
    EVALUATION_EVENT_TYPES = ("shadow_evaluation", "evaluation")

    async def metrics_summary(self, *, since: datetime) -> dict[str, Any]:
        """Aggregates for Phase D, read from the audit trail.

        Derived from stored rows rather than from process counters, so they
        survive a restart and describe the whole deployment rather than the
        current owner's uptime.
        """

        return {
            "since_utc": since.isoformat().replace("+00:00", "Z"),
            "terminal_states": await self._count_by(
                "SELECT end_reason AS key, state AS state, COUNT(*) AS n "
                "FROM music_intervention_session "
                "WHERE completed_at_utc IS NOT NULL AND completed_at_utc >= :since "
                "GROUP BY 1, 2 ORDER BY 3 DESC",
                {"since": since},
            ),
            "evaluation_results": await self._count_by(
                "SELECT evaluation_result AS key, suggested_action AS state, "
                "COUNT(*) AS n FROM music_intervention_transition "
                "WHERE event_type = ANY(:kinds) AND occurred_at_utc >= :since "
                "GROUP BY 1, 2 ORDER BY 3 DESC",
                {"since": since, "kinds": list(self.EVALUATION_EVENT_TYPES)},
            ),
            "transition_reasons": await self._count_by(
                "SELECT reason AS key, event_type AS state, COUNT(*) AS n "
                "FROM music_intervention_transition "
                "WHERE event_type <> ANY(:kinds) AND occurred_at_utc >= :since "
                "GROUP BY 1, 2 ORDER BY 3 DESC",
                {"since": since, "kinds": list(self.EVALUATION_EVENT_TYPES)},
            ),
            "evaluation_interval_sec": await self._evaluation_intervals(since),
        }

    async def _evaluation_intervals(self, since: datetime) -> dict[str, float] | None:
        """What the evaluation cadence actually was, not what was configured.

        The observation loop sleeps ``poll_interval_sec`` *after* finishing its
        work, so its period is the interval plus however long a tick took. The
        2026-08-30 acceptance measured 34.4-34.6s against a configured 30s.
        Phase D has to calibrate against the measured value, so it is reported
        here rather than assumed.
        """

        sql = text(
            """
            WITH gaps AS (
                SELECT EXTRACT(EPOCH FROM (
                           occurred_at_utc
                           - LAG(occurred_at_utc) OVER (
                               PARTITION BY intervention_id
                               ORDER BY occurred_at_utc
                             )
                       )) AS gap_sec
                FROM music_intervention_transition
                WHERE event_type = ANY(:kinds) AND occurred_at_utc >= :since
            )
            SELECT COUNT(*) AS n,
                   MIN(gap_sec) AS min_sec,
                   AVG(gap_sec) AS mean_sec,
                   PERCENTILE_CONT(0.5) WITHIN GROUP (ORDER BY gap_sec) AS p50_sec,
                   MAX(gap_sec) AS max_sec
            FROM gaps
            WHERE gap_sec IS NOT NULL
            """
        )
        try:
            async with get_engine().connect() as conn:
                row = (
                    await conn.execute(
                        sql,
                        {"since": since, "kinds": list(self.EVALUATION_EVENT_TYPES)},
                    )
                ).mappings().first()
        except Exception as exc:  # pragma: no cover - best effort read
            logger.warning("failed to compute evaluation intervals: %s", exc)
            return None

        if row is None or not row["n"]:
            return None
        return {
            "samples": int(row["n"]),
            "min_sec": round(float(row["min_sec"]), 2),
            "mean_sec": round(float(row["mean_sec"]), 2),
            "p50_sec": round(float(row["p50_sec"]), 2),
            "max_sec": round(float(row["max_sec"]), 2),
        }

    async def _count_by(
        self,
        sql: str,
        params: dict[str, Any],
    ) -> list[dict[str, Any]]:
        try:
            async with get_engine().connect() as conn:
                rows = (await conn.execute(text(sql), params)).mappings().all()
        except Exception as exc:  # pragma: no cover - best effort read
            logger.warning("failed to aggregate intervention metrics: %s", exc)
            return []
        return [dict(row) for row in rows]

    async def list_transitions(
        self,
        intervention_id: UUID,
        *,
        limit: int = 200,
    ) -> list[dict[str, Any]]:
        sql = text(
            """
            SELECT id, event_type, from_state, to_state, reason,
                   suggested_action, evaluation_result, current_distance,
                   recent_progress, overall_progress, oriented_gain_snapshot,
                   fusion_window_json, attempt_no, play_session_id,
                   occurred_at_utc
            FROM music_intervention_transition
            WHERE intervention_id = :intervention_id
            ORDER BY occurred_at_utc ASC, id ASC
            LIMIT :limit
            """
        )
        try:
            async with get_engine().connect() as conn:
                rows = (
                    await conn.execute(
                        sql, {"intervention_id": intervention_id, "limit": limit}
                    )
                ).mappings().all()
        except Exception as exc:  # pragma: no cover - best effort read
            logger.warning("failed to list intervention transitions: %s", exc)
            return []
        return [dict(row) for row in rows]

    async def _load_one(
        self,
        sql: str,
        params: dict[str, Any],
    ) -> InterventionSessionRow | None:
        try:
            async with get_engine().connect() as conn:
                row = (await conn.execute(text(sql), params)).mappings().first()
        except Exception as exc:  # pragma: no cover - best effort read
            logger.warning("failed to load intervention session: %s", exc)
            return None
        return _to_row(row) if row is not None else None
