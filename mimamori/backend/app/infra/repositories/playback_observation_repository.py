"""Persistence for playback observation (self-improving reranker, Phase 1).

Writes are best-effort in the same style as the other repositories here: a
storage failure degrades observation but must never break playback or
recommendation. Reads used by the dashboard endpoints return empty results
rather than raising.
"""

from __future__ import annotations

import json
import logging
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from typing import Any
from uuid import UUID

from sqlalchemy import text

from app.infra.db import get_engine


logger = logging.getLogger(__name__)


def utc_now() -> datetime:
    return datetime.now(timezone.utc)


@dataclass(frozen=True, slots=True)
class RecommendedTrackMatch:
    context_id: str
    driver_id: str
    target_effect: str | None


@dataclass(frozen=True, slots=True)
class SampleRow:
    offset_ms: int
    sampled_at_utc: datetime
    fusion_level: int | None
    au_level: int | None
    rri_level: int | None
    rri_value: float | None
    measurement_status: str | None
    fusion_valid: bool
    age_sec: float | None
    tension_sequence: int | None
    tension_session_id: UUID | None
    actionable: bool
    reason: str | None


class PlaybackObservationRepository:
    async def find_recommended_track(
        self,
        *,
        track_id: str,
        lookup_window_min: int,
    ) -> RecommendedTrackMatch | None:
        """Most recent recommendation snapshot that offered ``track_id``.

        Bounded in time so a track recommended last week is not credited to a
        drive happening today.
        """

        if not track_id:
            return None

        sql = text(
            """
            SELECT s.context_id, s.driver_id, s.target_effect
            FROM music_recommendation_item i
            JOIN music_recommendation_snapshot s ON s.id = i.snapshot_id
            WHERE i.track_id = :track_id
              AND s.created_at >= :since
            ORDER BY s.created_at DESC
            LIMIT 1
            """
        )
        params = {
            "track_id": track_id,
            "since": utc_now() - timedelta(minutes=lookup_window_min),
        }

        try:
            async with get_engine().connect() as conn:
                row = (await conn.execute(sql, params)).first()
        except Exception as exc:  # pragma: no cover - best effort storage
            logger.warning("failed to look up recommended track %s: %s", track_id, exc)
            return None

        if row is None:
            return None
        return RecommendedTrackMatch(
            context_id=str(row.context_id),
            driver_id=str(row.driver_id),
            target_effect=str(row.target_effect) if row.target_effect else None,
        )

    async def create_session(
        self,
        *,
        play_session_id: UUID,
        context_id: str,
        driver_id: str,
        track_id: str,
        recommendation_id: str | None,
        target_effect: str | None,
        started_at_utc: datetime,
        start_reason: str,
        track_duration_ms: int | None,
        prev_track_id: str | None,
        tension_session_id: UUID | None,
        is_recommended: bool,
        intervention_id: UUID | None = None,
        attempt_no: int | None = None,
    ) -> bool:
        sql = text(
            """
            INSERT INTO music_playback_session (
                play_session_id, context_id, driver_id, track_id,
                recommendation_id, target_effect, started_at_utc, start_reason,
                track_duration_ms, prev_track_id, tension_session_id,
                is_recommended, intervention_id, attempt_no, state
            )
            VALUES (
                :play_session_id, :context_id, :driver_id, :track_id,
                :recommendation_id, :target_effect, :started_at_utc, :start_reason,
                :track_duration_ms, :prev_track_id, :tension_session_id,
                :is_recommended, :intervention_id, :attempt_no, 'running'
            )
            ON CONFLICT (play_session_id) DO NOTHING
            """
        )
        params = {
            "play_session_id": play_session_id,
            "context_id": context_id,
            "driver_id": driver_id,
            "track_id": track_id,
            "recommendation_id": recommendation_id,
            "target_effect": target_effect,
            "started_at_utc": started_at_utc,
            "start_reason": start_reason,
            "track_duration_ms": track_duration_ms,
            "prev_track_id": prev_track_id,
            "tension_session_id": tension_session_id,
            "is_recommended": is_recommended,
            "intervention_id": intervention_id,
            "attempt_no": attempt_no,
        }
        return await self._execute(sql, params, "create playback session")

    async def insert_samples(
        self,
        *,
        play_session_id: UUID,
        samples: list[SampleRow],
    ) -> bool:
        if not samples:
            return True

        sql = text(
            """
            INSERT INTO music_playback_tension_sample (
                play_session_id, offset_ms, sampled_at_utc, fusion_level,
                au_level, rri_level, rri_value, measurement_status, fusion_valid,
                age_sec, tension_sequence, tension_session_id, actionable, reason
            )
            VALUES (
                :play_session_id, :offset_ms, :sampled_at_utc, :fusion_level,
                :au_level, :rri_level, :rri_value, :measurement_status, :fusion_valid,
                :age_sec, :tension_sequence, :tension_session_id, :actionable, :reason
            )
            ON CONFLICT (play_session_id, offset_ms) DO NOTHING
            """
        )
        rows = [
            {
                "play_session_id": play_session_id,
                "offset_ms": sample.offset_ms,
                "sampled_at_utc": sample.sampled_at_utc,
                "fusion_level": sample.fusion_level,
                "au_level": sample.au_level,
                "rri_level": sample.rri_level,
                "rri_value": sample.rri_value,
                "measurement_status": sample.measurement_status,
                "fusion_valid": sample.fusion_valid,
                "age_sec": sample.age_sec,
                "tension_sequence": sample.tension_sequence,
                "tension_session_id": sample.tension_session_id,
                "actionable": sample.actionable,
                "reason": sample.reason,
            }
            for sample in samples
        ]
        return await self._execute(sql, rows, "insert tension samples")

    async def finish_session(
        self,
        *,
        policy_switch_reason: str | None = None,
        play_session_id: UUID,
        ended_at_utc: datetime,
        end_reason: str,
        played_ms: int,
        skip_at_ms: int | None,
        completion_ratio: float | None,
        track_duration_ms: int | None,
        state: str,
    ) -> bool:
        sql = text(
            """
            UPDATE music_playback_session
            SET ended_at_utc = :ended_at_utc,
                end_reason = :end_reason,
                policy_switch_reason = :policy_switch_reason,
                played_ms = :played_ms,
                skip_at_ms = :skip_at_ms,
                completion_ratio = :completion_ratio,
                track_duration_ms = COALESCE(:track_duration_ms, track_duration_ms),
                state = :state,
                updated_at = NOW()
            WHERE play_session_id = :play_session_id
            """
        )
        params = {
            "play_session_id": play_session_id,
            "ended_at_utc": ended_at_utc,
            "end_reason": end_reason,
            "policy_switch_reason": policy_switch_reason,
            "played_ms": played_ms,
            "skip_at_ms": skip_at_ms,
            "completion_ratio": completion_ratio,
            "track_duration_ms": track_duration_ms,
            "state": state,
        }
        return await self._execute(sql, params, "finish playback session")

    async def insert_outcome(
        self,
        *,
        play_session_id: UUID,
        driver_id: str,
        track_id: str,
        context_id: str,
        target_effect: str | None,
        baseline_mean: float | None,
        baseline_n: int,
        effect_mean: float | None,
        effect_n: int,
        coverage_ratio: float | None,
        oriented_gain: float | None,
        skip_at_ms: int | None,
        completion_ratio: float | None,
        end_reason: str | None,
        driving_context: dict[str, Any] | None,
        provisional_grade: str,
        unknown_reason: str | None,
        rule_version: str,
    ) -> bool:
        sql = text(
            """
            INSERT INTO music_playback_outcome (
                play_session_id, driver_id, track_id, context_id, target_effect,
                baseline_mean, baseline_n, effect_mean, effect_n, coverage_ratio,
                oriented_gain, skip_at_ms, completion_ratio, end_reason,
                driving_context_json, provisional_grade, unknown_reason,
                rule_version
            )
            VALUES (
                :play_session_id, :driver_id, :track_id, :context_id, :target_effect,
                :baseline_mean, :baseline_n, :effect_mean, :effect_n, :coverage_ratio,
                :oriented_gain, :skip_at_ms, :completion_ratio, :end_reason,
                CAST(:driving_context_json AS JSONB), :provisional_grade,
                :unknown_reason, :rule_version
            )
            ON CONFLICT (play_session_id) DO UPDATE SET
                baseline_mean = EXCLUDED.baseline_mean,
                baseline_n = EXCLUDED.baseline_n,
                effect_mean = EXCLUDED.effect_mean,
                effect_n = EXCLUDED.effect_n,
                coverage_ratio = EXCLUDED.coverage_ratio,
                oriented_gain = EXCLUDED.oriented_gain,
                skip_at_ms = EXCLUDED.skip_at_ms,
                completion_ratio = EXCLUDED.completion_ratio,
                end_reason = EXCLUDED.end_reason,
                driving_context_json = EXCLUDED.driving_context_json,
                provisional_grade = EXCLUDED.provisional_grade,
                unknown_reason = EXCLUDED.unknown_reason,
                rule_version = EXCLUDED.rule_version,
                scored_at = NOW()
            """
        )
        params = {
            "play_session_id": play_session_id,
            "driver_id": driver_id,
            "track_id": track_id,
            "context_id": context_id,
            "target_effect": target_effect,
            "baseline_mean": baseline_mean,
            "baseline_n": baseline_n,
            "effect_mean": effect_mean,
            "effect_n": effect_n,
            "coverage_ratio": coverage_ratio,
            "oriented_gain": oriented_gain,
            "skip_at_ms": skip_at_ms,
            "completion_ratio": completion_ratio,
            "end_reason": end_reason,
            "driving_context_json": json.dumps(
                driving_context or {}, ensure_ascii=False
            ),
            "provisional_grade": provisional_grade,
            "unknown_reason": unknown_reason,
            "rule_version": rule_version,
        }
        return await self._execute(sql, params, "insert playback outcome")

    async def list_pending_forward(
        self,
        *,
        limit: int,
        max_attempts: int,
    ) -> list[dict[str, Any]]:
        """Outcomes not yet delivered to TAN_recommender.

        Oldest first, so a backlog drains in the order it happened. Two
        exclusions: ``discarded`` grades carry no learning signal and their
        driver id is by definition unusable, and rows past ``max_attempts`` are
        given up on so one undeliverable row cannot block the queue behind it.
        """

        sql = text(
            """
            SELECT
                o.play_session_id, o.driver_id, o.track_id, o.context_id,
                o.target_effect, o.baseline_mean, o.baseline_n, o.effect_mean,
                o.effect_n, o.coverage_ratio, o.oriented_gain, o.skip_at_ms,
                o.completion_ratio, o.end_reason, o.provisional_grade,
                o.unknown_reason, o.rule_version, o.scored_at,
                o.forward_attempts,
                s.start_reason, s.prev_track_id, s.played_ms,
                s.track_duration_ms, s.is_recommended,
                s.intervention_id, s.attempt_no, s.policy_switch_reason,
                s.started_at_utc, s.ended_at_utc
            FROM music_playback_outcome o
            JOIN music_playback_session s
                ON s.play_session_id = o.play_session_id
            WHERE o.forwarded_at IS NULL
              AND o.provisional_grade <> 'discarded'
              AND o.forward_attempts < :max_attempts
            ORDER BY o.scored_at ASC
            LIMIT :limit
            """
        )
        try:
            async with get_engine().connect() as conn:
                result = await conn.execute(
                    sql, {"limit": limit, "max_attempts": max_attempts}
                )
                return [dict(row._mapping) for row in result.fetchall()]
        except Exception as exc:  # pragma: no cover - best effort storage
            logger.warning("failed to list outcomes pending forward: %s", exc)
            return []

    async def record_forward_failure(
        self,
        *,
        play_session_id: UUID,
        error: str,
    ) -> bool:
        sql = text(
            """
            UPDATE music_playback_outcome
            SET forward_attempts = forward_attempts + 1,
                forward_error = :error,
                forward_last_attempt_at = NOW()
            WHERE play_session_id = :play_session_id
            """
        )
        return await self._execute(
            sql,
            {"play_session_id": play_session_id, "error": error[:500]},
            "record outcome forward failure",
        )

    async def mark_forwarded(self, *, play_session_id: UUID) -> bool:
        sql = text(
            """
            UPDATE music_playback_outcome
            SET forwarded_at = NOW()
            WHERE play_session_id = :play_session_id
            """
        )
        return await self._execute(
            sql, {"play_session_id": play_session_id}, "mark outcome forwarded"
        )

    async def forward_backlog(self, *, max_attempts: int) -> dict[str, int]:
        """How much is waiting, and how much has been given up on."""

        sql = text(
            """
            SELECT
                COUNT(*) FILTER (
                    WHERE forward_attempts < :max_attempts
                ) AS pending,
                COUNT(*) FILTER (
                    WHERE forward_attempts >= :max_attempts
                ) AS exhausted
            FROM music_playback_outcome
            WHERE forwarded_at IS NULL
              AND provisional_grade <> 'discarded'
            """
        )
        try:
            async with get_engine().connect() as conn:
                row = (await conn.execute(sql, {"max_attempts": max_attempts})).first()
        except Exception as exc:  # pragma: no cover - best effort storage
            logger.warning("failed to count outcomes pending forward: %s", exc)
            return {"pending": 0, "exhausted": 0}

        if row is None:
            return {"pending": 0, "exhausted": 0}
        return {"pending": int(row.pending or 0), "exhausted": int(row.exhausted or 0)}

    async def close_stale_running_sessions(self, *, end_reason: str = "error") -> int:
        """Close sessions left ``running`` by a previous process.

        The supervisor keeps session state in memory, so anything still running
        at startup can never be completed and would otherwise sit there forever.
        """

        sql = text(
            """
            UPDATE music_playback_session
            SET state = 'discarded',
                end_reason = COALESCE(end_reason, :end_reason),
                ended_at_utc = COALESCE(ended_at_utc, NOW()),
                updated_at = NOW()
            WHERE state = 'running'
            """
        )
        try:
            async with get_engine().begin() as conn:
                result = await conn.execute(sql, {"end_reason": end_reason})
                return int(result.rowcount or 0)
        except Exception as exc:  # pragma: no cover - best effort storage
            logger.warning("failed to close stale playback sessions: %s", exc)
            return 0

    async def get_session_detail(self, play_session_id: UUID) -> dict[str, Any] | None:
        sql = text(
            """
            SELECT
                s.play_session_id, s.context_id, s.driver_id, s.track_id,
                s.recommendation_id, s.target_effect, s.started_at_utc,
                s.ended_at_utc, s.start_reason, s.end_reason, s.track_duration_ms,
                s.played_ms, s.skip_at_ms, s.completion_ratio, s.prev_track_id,
                s.is_recommended, s.state,
                o.baseline_mean, o.baseline_n, o.effect_mean, o.effect_n,
                o.coverage_ratio, o.oriented_gain, o.provisional_grade,
                o.unknown_reason, o.rule_version, o.scored_at, o.forwarded_at,
                (
                    SELECT COUNT(*) FROM music_playback_tension_sample t
                    WHERE t.play_session_id = s.play_session_id
                ) AS sample_count
            FROM music_playback_session s
            LEFT JOIN music_playback_outcome o
                ON o.play_session_id = s.play_session_id
            WHERE s.play_session_id = :play_session_id
            """
        )
        try:
            async with get_engine().connect() as conn:
                row = (await conn.execute(sql, {"play_session_id": play_session_id})).first()
        except Exception as exc:  # pragma: no cover - best effort storage
            logger.warning("failed to load playback session %s: %s", play_session_id, exc)
            return None

        return dict(row._mapping) if row is not None else None

    async def list_recent_outcomes(
        self,
        *,
        driver_id: str | None,
        limit: int,
    ) -> list[dict[str, Any]]:
        sql = text(
            """
            SELECT
                o.play_session_id, o.driver_id, o.track_id, o.context_id,
                o.target_effect, o.baseline_mean, o.baseline_n, o.effect_mean,
                o.effect_n, o.coverage_ratio, o.oriented_gain, o.skip_at_ms,
                o.completion_ratio, o.end_reason, o.provisional_grade,
                o.unknown_reason, o.rule_version, o.scored_at, o.forwarded_at
            FROM music_playback_outcome o
            WHERE (
                CAST(:driver_id AS TEXT) IS NULL
                OR o.driver_id = CAST(:driver_id AS TEXT)
            )
            ORDER BY o.scored_at DESC
            LIMIT :limit
            """
        )
        try:
            async with get_engine().connect() as conn:
                result = await conn.execute(
                    sql, {"driver_id": driver_id, "limit": limit}
                )
                return [dict(row._mapping) for row in result.fetchall()]
        except Exception as exc:  # pragma: no cover - best effort storage
            logger.warning("failed to list playback outcomes: %s", exc)
            return []

    async def grade_distribution(
        self,
        *,
        driver_id: str | None,
        since: datetime | None,
    ) -> list[dict[str, Any]]:
        """Grade counts plus the unknown-reason breakdown.

        This is what the Phase 1 acceptance criteria are checked against.
        """

        sql = text(
            """
            SELECT
                o.provisional_grade,
                o.unknown_reason,
                COUNT(*) AS n
            FROM music_playback_outcome o
            WHERE (
                CAST(:driver_id AS TEXT) IS NULL
                OR o.driver_id = CAST(:driver_id AS TEXT)
            )
              AND (
                CAST(:since AS TIMESTAMPTZ) IS NULL
                OR o.scored_at >= CAST(:since AS TIMESTAMPTZ)
              )
            GROUP BY o.provisional_grade, o.unknown_reason
            ORDER BY n DESC
            """
        )
        try:
            async with get_engine().connect() as conn:
                result = await conn.execute(sql, {"driver_id": driver_id, "since": since})
                return [dict(row._mapping) for row in result.fetchall()]
        except Exception as exc:  # pragma: no cover - best effort storage
            logger.warning("failed to load playback grade distribution: %s", exc)
            return []

    async def delete_samples_older_than(self, *, days: int) -> int:
        sql = text(
            """
            DELETE FROM music_playback_tension_sample
            WHERE sampled_at_utc < NOW() - CAST(:days || ' days' AS INTERVAL)
            """
        )
        try:
            async with get_engine().begin() as conn:
                result = await conn.execute(sql, {"days": str(int(days))})
                return int(result.rowcount or 0)
        except Exception as exc:  # pragma: no cover - best effort storage
            logger.warning("failed to prune tension samples: %s", exc)
            return 0

    async def _execute(
        self,
        sql: Any,
        params: Any,
        description: str,
    ) -> bool:
        try:
            async with get_engine().begin() as conn:
                await conn.execute(sql, params)
                return True
        except Exception as exc:  # pragma: no cover - best effort storage
            logger.warning("failed to %s: %s", description, exc)
            return False
