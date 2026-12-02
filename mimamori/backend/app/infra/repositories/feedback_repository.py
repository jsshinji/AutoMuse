from __future__ import annotations

import json
import logging
from typing import Any

from sqlalchemy import text

from app.infra.db import get_engine


logger = logging.getLogger(__name__)


class FeedbackRepository:
    async def insert_feedback_event(
        self,
        *,
        idempotency_key: str,
        context_id: str,
        driver_id: str,
        observe_at_sec: int,
        user_action: str,
        mapped_action: str,
        track_id: str | None,
        delta: dict[str, Any],
        source: str | None = None,
    ) -> bool:
        sql = text(
            """
            INSERT INTO music_feedback_event (
                idempotency_key,
                context_id,
                driver_id,
                observe_at_sec,
                user_action,
                mapped_action,
                track_id,
                delta_json,
                source
            )
            VALUES (
                :idempotency_key,
                :context_id,
                :driver_id,
                :observe_at_sec,
                :user_action,
                :mapped_action,
                :track_id,
                CAST(:delta_json AS JSONB),
                :source
            )
            ON CONFLICT (idempotency_key) DO NOTHING
            RETURNING id
            """
        )
        params = {
            "idempotency_key": idempotency_key,
            "context_id": context_id,
            "driver_id": driver_id,
            "observe_at_sec": observe_at_sec,
            "user_action": user_action,
            "mapped_action": mapped_action,
            "track_id": track_id,
            "delta_json": json.dumps(delta, ensure_ascii=False),
            "source": source,
        }
        try:
            async with get_engine().begin() as conn:
                result = await conn.execute(sql, params)
                return result.first() is not None
        except Exception as exc:  # pragma: no cover - best effort storage
            logger.warning(
                "failed to save feedback event for context=%s: %s",
                context_id,
                exc,
            )
            return False
