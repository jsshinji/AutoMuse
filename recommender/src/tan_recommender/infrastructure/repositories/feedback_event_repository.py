from __future__ import annotations

import logging

from sqlalchemy import text

from tan_recommender.infrastructure.db import get_engine


logger = logging.getLogger(__name__)


class FeedbackEventRepository:
    async def count_feedback_events(self, driver_id: str) -> int:
        if not driver_id:
            return 0

        sql = text(
            """
            SELECT COUNT(*) AS n
            FROM music_user_track_event
            WHERE driver_id = :driver_id
              AND event_source = 'poc_observation'
            """
        )
        try:
            async with get_engine().connect() as conn:
                result = await conn.execute(sql, {"driver_id": driver_id})
                value = result.scalar_one()
                return int(value)
        except Exception as exc:  # pragma: no cover - best effort storage
            logger.warning(
                "failed to count recommender feedback events for driver=%s: %s",
                driver_id,
                exc,
            )
            return 0
