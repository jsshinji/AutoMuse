"""Reads for effect score aggregation (self-improving reranker, Phase 3).

Fetch only. All arithmetic lives in ``application/recommendation_v2/effect_scoring``
so it stays testable and re-parameterisable.
"""

from __future__ import annotations

import json
import logging
from datetime import datetime, timedelta, timezone
from typing import Any

from sqlalchemy import text

from tan_recommender.application.recommendation_v2.effect_scoring import (
    EffectEvent,
    TrackAttributes,
)
from tan_recommender.infrastructure.db import get_engine


logger = logging.getLogger(__name__)


def _as_list(value: Any) -> list[str]:
    if value is None:
        return []
    if isinstance(value, str):
        try:
            value = json.loads(value)
        except json.JSONDecodeError:
            return []
    if not isinstance(value, list):
        return []
    return [str(item).strip().lower() for item in value if str(item).strip()]


class EffectScoreRepository:
    async def fetch_events(
        self,
        *,
        window_days: int,
        now: datetime | None = None,
    ) -> list[EffectEvent]:
        """Scoreable outcomes inside the window.

        ``discarded`` rows are excluded here rather than downstream: their driver
        id is unusable, so they must not even contribute to the baseline band
        statistics.
        """

        reference = now or datetime.now(timezone.utc)
        sql = text(
            """
            SELECT
                track_id, driver_id, provisional_grade, occurred_at_utc,
                target_effect, baseline_band, oriented_gain
            FROM music_track_effect_event
            WHERE occurred_at_utc >= :since
              AND provisional_grade <> 'discarded'
            ORDER BY occurred_at_utc ASC
            """
        )
        params = {"since": reference - timedelta(days=window_days)}

        try:
            async with get_engine().connect() as conn:
                rows = (await conn.execute(sql, params)).fetchall()
        except Exception as exc:  # pragma: no cover - best effort read
            logger.warning("failed to fetch effect events: %s", exc)
            return []

        events: list[EffectEvent] = []
        for row in rows:
            mapping = row._mapping
            events.append(
                EffectEvent(
                    track_id=str(mapping["track_id"]),
                    driver_id=str(mapping["driver_id"]),
                    provisional_grade=str(mapping["provisional_grade"]),
                    occurred_at_utc=mapping["occurred_at_utc"],
                    target_effect=(
                        str(mapping["target_effect"])
                        if mapping["target_effect"] is not None
                        else None
                    ),
                    baseline_band=(
                        int(mapping["baseline_band"])
                        if mapping["baseline_band"] is not None
                        else None
                    ),
                    oriented_gain=(
                        float(mapping["oriented_gain"])
                        if mapping["oriented_gain"] is not None
                        else None
                    ),
                )
            )
        return events

    async def fetch_all_events(self) -> list[EffectEvent]:
        """Every stored outcome, for offline replay over the full history."""

        return await self.fetch_events(window_days=365 * 100)

    async def fetch_track_attributes(
        self,
        track_ids: set[str],
    ) -> dict[str, TrackAttributes]:
        """Artist and genre/tag keys for the artist and genre layers.

        Artist comes from the catalogue, genres and tags from the feature table.
        A track missing from both simply has no generalisation layers, which the
        scoring handles as absent evidence.
        """

        if not track_ids:
            return {}

        sql = text(
            """
            SELECT
                c.track_id,
                c.artist,
                f.genres_json,
                f.tags_json
            FROM music_track_catalog c
            LEFT JOIN music_track_feature f ON f.track_id = c.track_id
            WHERE c.track_id = ANY(:track_ids)
            """
        )
        try:
            async with get_engine().connect() as conn:
                rows = (
                    await conn.execute(sql, {"track_ids": list(track_ids)})
                ).fetchall()
        except Exception as exc:  # pragma: no cover - best effort read
            logger.warning("failed to fetch track attributes: %s", exc)
            return {}

        attributes: dict[str, TrackAttributes] = {}
        for row in rows:
            mapping = row._mapping
            genres = _as_list(mapping["genres_json"]) + _as_list(mapping["tags_json"])
            # Deduplicate while preserving order so a tag repeated as a genre
            # does not double its weight.
            seen: dict[str, None] = {}
            for genre in genres:
                seen.setdefault(genre, None)
            attributes[str(mapping["track_id"])] = TrackAttributes(
                artist=mapping["artist"],
                genres=tuple(seen),
            )
        return attributes
