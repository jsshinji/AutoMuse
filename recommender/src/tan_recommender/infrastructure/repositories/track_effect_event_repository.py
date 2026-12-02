"""Storage for the effect-scoring ledger (self-improving reranker, Phase 2).

Unlike the other repositories here, ``record`` does **not** swallow failures.
This is a delivery endpoint: if the row is not stored, TAN_mimamori has to know
so it can retry, otherwise the measurement is silently lost.
"""

from __future__ import annotations

import json
import logging
from dataclasses import dataclass
from datetime import datetime
from typing import Any

from sqlalchemy import text

from tan_recommender.infrastructure.db import get_engine
from tan_recommender.schemas.recommender_service_models import (
    RecommendationEffectOutcomeRequest,
)


logger = logging.getLogger(__name__)


@dataclass(frozen=True, slots=True)
class EffectEventWriteResult:
    inserted: bool
    event_key: str
    baseline_band: int | None


def event_key_for(play_session_id: str) -> str:
    return f"outcome:{play_session_id}"


def baseline_band_of(baseline_mean: float | None) -> int | None:
    """Residualisation grouping key: the Fusion level the playback started from.

    Derived here rather than accepted from the caller so the grouping stays
    consistent with the aggregation that consumes it.
    """

    if baseline_mean is None:
        return None
    return max(1, min(5, round(baseline_mean)))


class TrackEffectEventRepository:
    async def record(
        self,
        request: RecommendationEffectOutcomeRequest,
    ) -> EffectEventWriteResult:
        band = baseline_band_of(request.baseline_mean)
        key = event_key_for(request.play_session_id)

        # xmax = 0 distinguishes a fresh insert from a conflict update, so a
        # re-delivery can be reported as a duplicate instead of looking new.
        sql = text(
            """
            INSERT INTO music_track_effect_event (
                event_key, play_session_id, context_id, driver_id, track_id,
                target_effect, baseline_band, baseline_mean, baseline_n,
                effect_mean, effect_n, coverage_ratio, oriented_gain,
                provisional_grade, unknown_reason, end_reason, completion_ratio,
                skip_at_ms, rule_version, occurred_at_utc, metadata_json
            )
            VALUES (
                :event_key, :play_session_id, :context_id, :driver_id, :track_id,
                :target_effect, :baseline_band, :baseline_mean, :baseline_n,
                :effect_mean, :effect_n, :coverage_ratio, :oriented_gain,
                :provisional_grade, :unknown_reason, :end_reason, :completion_ratio,
                :skip_at_ms, :rule_version, :occurred_at_utc,
                CAST(:metadata_json AS JSONB)
            )
            ON CONFLICT (event_key) DO UPDATE SET
                context_id = EXCLUDED.context_id,
                driver_id = EXCLUDED.driver_id,
                track_id = EXCLUDED.track_id,
                target_effect = EXCLUDED.target_effect,
                baseline_band = EXCLUDED.baseline_band,
                baseline_mean = EXCLUDED.baseline_mean,
                baseline_n = EXCLUDED.baseline_n,
                effect_mean = EXCLUDED.effect_mean,
                effect_n = EXCLUDED.effect_n,
                coverage_ratio = EXCLUDED.coverage_ratio,
                oriented_gain = EXCLUDED.oriented_gain,
                provisional_grade = EXCLUDED.provisional_grade,
                unknown_reason = EXCLUDED.unknown_reason,
                end_reason = EXCLUDED.end_reason,
                completion_ratio = EXCLUDED.completion_ratio,
                skip_at_ms = EXCLUDED.skip_at_ms,
                rule_version = EXCLUDED.rule_version,
                occurred_at_utc = EXCLUDED.occurred_at_utc,
                metadata_json = EXCLUDED.metadata_json,
                received_at = NOW()
            RETURNING (xmax = 0) AS inserted
            """
        )
        params: dict[str, Any] = {
            "event_key": key,
            "play_session_id": request.play_session_id,
            "context_id": request.context_id,
            "driver_id": request.driver_id,
            "track_id": request.track_id,
            "target_effect": request.target_effect,
            "baseline_band": band,
            "baseline_mean": request.baseline_mean,
            "baseline_n": request.baseline_n,
            "effect_mean": request.effect_mean,
            "effect_n": request.effect_n,
            "coverage_ratio": request.coverage_ratio,
            "oriented_gain": request.oriented_gain,
            "provisional_grade": request.provisional_grade,
            "unknown_reason": request.unknown_reason,
            "end_reason": request.end_reason,
            "completion_ratio": request.completion_ratio,
            "skip_at_ms": request.skip_at_ms,
            "rule_version": request.rule_version,
            "occurred_at_utc": request.occurred_at_utc,
            "metadata_json": json.dumps(request.metadata, ensure_ascii=False),
        }

        async with get_engine().begin() as conn:
            result = await conn.execute(sql, params)
            inserted = bool(result.scalar_one())

        return EffectEventWriteResult(inserted=inserted, event_key=key, baseline_band=band)

    async def count_events(self, driver_id: str | None = None) -> int:
        sql = text(
            """
            SELECT COUNT(*) AS n
            FROM music_track_effect_event
            WHERE (CAST(:driver_id AS TEXT) IS NULL OR driver_id = CAST(:driver_id AS TEXT))
            """
        )
        try:
            async with get_engine().connect() as conn:
                return int((await conn.execute(sql, {"driver_id": driver_id})).scalar_one())
        except Exception as exc:  # pragma: no cover - best effort read
            logger.warning("failed to count effect events: %s", exc)
            return 0

    async def list_recent(
        self,
        *,
        driver_id: str | None,
        limit: int,
    ) -> list[dict[str, Any]]:
        sql = text(
            """
            SELECT
                event_key, play_session_id, context_id, driver_id, track_id,
                target_effect, baseline_band, baseline_mean, baseline_n,
                effect_mean, effect_n, coverage_ratio, oriented_gain,
                provisional_grade, unknown_reason, end_reason, completion_ratio,
                skip_at_ms, rule_version, occurred_at_utc, received_at
            FROM music_track_effect_event
            WHERE (CAST(:driver_id AS TEXT) IS NULL OR driver_id = CAST(:driver_id AS TEXT))
            ORDER BY occurred_at_utc DESC
            LIMIT :limit
            """
        )
        try:
            async with get_engine().connect() as conn:
                result = await conn.execute(sql, {"driver_id": driver_id, "limit": limit})
                return [dict(row._mapping) for row in result.fetchall()]
        except Exception as exc:  # pragma: no cover - best effort read
            logger.warning("failed to list effect events: %s", exc)
            return []

    async def grade_distribution(
        self,
        *,
        driver_id: str | None,
        since: datetime | None,
    ) -> list[dict[str, Any]]:
        sql = text(
            """
            SELECT provisional_grade, unknown_reason, COUNT(*) AS n
            FROM music_track_effect_event
            WHERE (CAST(:driver_id AS TEXT) IS NULL OR driver_id = CAST(:driver_id AS TEXT))
              AND (
                  CAST(:since AS TIMESTAMPTZ) IS NULL
                  OR occurred_at_utc >= CAST(:since AS TIMESTAMPTZ)
              )
            GROUP BY provisional_grade, unknown_reason
            ORDER BY n DESC
            """
        )
        try:
            async with get_engine().connect() as conn:
                result = await conn.execute(sql, {"driver_id": driver_id, "since": since})
                return [dict(row._mapping) for row in result.fetchall()]
        except Exception as exc:  # pragma: no cover - best effort read
            logger.warning("failed to load effect grade distribution: %s", exc)
            return []

    async def baseline_band_stats(
        self,
        *,
        since: datetime | None = None,
    ) -> list[dict[str, Any]]:
        """Mean oriented gain per (target_effect, baseline_band).

        This is the statistic residualisation subtracts in Phase 3. Exposed
        during the Phase 2 observation period so the accumulating baseline can be
        watched before anything depends on it.
        """

        sql = text(
            """
            SELECT
                target_effect,
                baseline_band,
                COUNT(*) AS n,
                AVG(oriented_gain) AS mean_oriented_gain,
                STDDEV_POP(oriented_gain) AS stdev_oriented_gain
            FROM music_track_effect_event
            WHERE oriented_gain IS NOT NULL
              AND baseline_band IS NOT NULL
              AND (
                  CAST(:since AS TIMESTAMPTZ) IS NULL
                  OR occurred_at_utc >= CAST(:since AS TIMESTAMPTZ)
              )
            GROUP BY target_effect, baseline_band
            ORDER BY target_effect, baseline_band
            """
        )
        try:
            async with get_engine().connect() as conn:
                result = await conn.execute(sql, {"since": since})
                return [dict(row._mapping) for row in result.fetchall()]
        except Exception as exc:  # pragma: no cover - best effort read
            logger.warning("failed to load baseline band stats: %s", exc)
            return []
