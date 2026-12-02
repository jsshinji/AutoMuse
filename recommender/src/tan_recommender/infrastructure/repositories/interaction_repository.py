from __future__ import annotations

import json
import logging
from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Any

from sqlalchemy import text

from tan_recommender.infrastructure.db import get_engine


logger = logging.getLogger(__name__)


def _json_text(value: Any) -> str:
    return json.dumps(value, ensure_ascii=False)


def utc_now() -> datetime:
    return datetime.now(timezone.utc)


@dataclass(slots=True)
class ArtistAffinity:
    sum_score: float
    negative_count: int


@dataclass(slots=True)
class DriverPersonalizationSignals:
    track_scores: dict[str, float] = field(default_factory=dict)
    artist_scores: dict[str, ArtistAffinity] = field(default_factory=dict)


class InteractionRepository:
    async def insert_events(self, events: list[dict[str, Any]]) -> int:
        rows: list[dict[str, Any]] = []
        for event in events:
            event_key = str(event.get("event_key") or "").strip()
            driver_id = str(event.get("driver_id") or "").strip()
            track_id = str(event.get("track_id") or "").strip()
            event_type = str(event.get("event_type") or "").strip()
            event_source = str(event.get("event_source") or "").strip()
            if not event_key or not driver_id or not track_id or not event_type or not event_source:
                continue

            rows.append(
                {
                    "event_key": event_key,
                    "driver_id": driver_id,
                    "track_id": track_id,
                    "event_type": event_type,
                    "event_weight": float(event.get("event_weight") or 0.0),
                    "event_source": event_source,
                    "event_at": event.get("event_at") or utc_now(),
                    "metadata_json": _json_text(event.get("metadata") or {}),
                }
            )

        if not rows:
            return 0

        sql = text(
            """
            INSERT INTO music_user_track_event (
                event_key,
                driver_id,
                track_id,
                event_type,
                event_weight,
                event_source,
                event_at,
                metadata_json
            )
            VALUES (
                :event_key,
                :driver_id,
                :track_id,
                :event_type,
                :event_weight,
                :event_source,
                :event_at,
                CAST(:metadata_json AS JSONB)
            )
            ON CONFLICT (event_key) DO NOTHING
            RETURNING id
            """
        )

        try:
            async with get_engine().begin() as conn:
                result = await conn.execute(sql, rows)
                return len(result.fetchall())
        except Exception as exc:  # pragma: no cover - best effort storage
            logger.warning("failed to insert user track events: %s", exc)
            return 0

    async def rebuild_user_track_scores(self, driver_id: str | None = None) -> int:
        delete_sql = text("DELETE FROM music_user_track_score")
        insert_sql = text(
            """
            INSERT INTO music_user_track_score (
                driver_id,
                track_id,
                score,
                positive_count,
                negative_count,
                last_event_at,
                updated_at
            )
            SELECT
                driver_id,
                track_id,
                SUM(event_weight) AS score,
                SUM(CASE WHEN event_weight > 0 THEN 1 ELSE 0 END)::INTEGER AS positive_count,
                SUM(CASE WHEN event_weight < 0 THEN 1 ELSE 0 END)::INTEGER AS negative_count,
                MAX(event_at) AS last_event_at,
                NOW() AS updated_at
            FROM music_user_track_event
            GROUP BY driver_id, track_id
            HAVING SUM(event_weight) <> 0
            """
        )
        params: dict[str, str] = {}

        if driver_id:
            delete_sql = text("DELETE FROM music_user_track_score WHERE driver_id = :driver_id")
            insert_sql = text(
                """
                INSERT INTO music_user_track_score (
                    driver_id,
                    track_id,
                    score,
                    positive_count,
                    negative_count,
                    last_event_at,
                    updated_at
                )
                SELECT
                    driver_id,
                    track_id,
                    SUM(event_weight) AS score,
                    SUM(CASE WHEN event_weight > 0 THEN 1 ELSE 0 END)::INTEGER AS positive_count,
                    SUM(CASE WHEN event_weight < 0 THEN 1 ELSE 0 END)::INTEGER AS negative_count,
                    MAX(event_at) AS last_event_at,
                    NOW() AS updated_at
                FROM music_user_track_event
                WHERE driver_id = :driver_id
                GROUP BY driver_id, track_id
                HAVING SUM(event_weight) <> 0
                """
            )
            params = {"driver_id": driver_id}

        try:
            async with get_engine().begin() as conn:
                await conn.execute(delete_sql, params)
                result = await conn.execute(insert_sql, params)
                return int(result.rowcount or 0)
        except Exception as exc:  # pragma: no cover - best effort storage
            logger.warning("failed to rebuild user track scores: %s", exc)
            return 0

    async def record_feedback_interaction(
        self,
        *,
        driver_id: str,
        track_id: str,
        context_id: str,
        user_action: str,
        mapped_action: str,
        observe_at_sec: int,
    ) -> int:
        if mapped_action == "LIKE":
            weight = 4.0
        elif mapped_action == "DISLIKE":
            weight = -3.0
        else:
            weight = -1.0

        event = {
            "event_key": f"poc:{context_id}:{track_id}:{observe_at_sec}:{user_action}",
            "driver_id": driver_id,
            "track_id": track_id,
            "event_type": user_action,
            "event_weight": weight,
            "event_source": "poc_observation",
            "event_at": utc_now(),
            "metadata": {
                "context_id": context_id,
                "mapped_action": mapped_action,
                "observe_at_sec": observe_at_sec,
            },
        }
        return await self.insert_events([event])

    async def get_driver_personalization_signals(
        self,
        driver_id: str,
    ) -> DriverPersonalizationSignals:
        sql = text(
            """
            SELECT
                s.track_id,
                s.score,
                s.negative_count,
                c.artist
            FROM music_user_track_score s
            LEFT JOIN music_track_catalog c ON c.track_id = s.track_id
            WHERE s.driver_id = :driver_id
            """
        )

        signals = DriverPersonalizationSignals()
        try:
            async with get_engine().connect() as conn:
                result = await conn.execute(sql, {"driver_id": driver_id})
                rows = result.fetchall()
        except Exception as exc:  # pragma: no cover - best effort storage
            logger.warning("failed to load driver personalization signals: %s", exc)
            return signals

        artist_totals: dict[str, list[float]] = {}
        for row in rows:
            mapping = row._mapping
            track_id = str(mapping["track_id"])
            score = float(mapping["score"] or 0.0)
            negative_count = int(mapping["negative_count"] or 0)
            signals.track_scores[track_id] = score

            artist = mapping["artist"]
            if not artist:
                continue
            artist_key = str(artist).split(",")[0].strip().lower()
            if not artist_key:
                continue
            totals = artist_totals.setdefault(artist_key, [0.0, 0])
            totals[0] += score
            totals[1] += negative_count

        signals.artist_scores = {
            artist_key: ArtistAffinity(sum_score=totals[0], negative_count=int(totals[1]))
            for artist_key, totals in artist_totals.items()
        }
        return signals
