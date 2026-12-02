from __future__ import annotations

import json
import logging
from dataclasses import dataclass
from typing import Any

from pydantic import ValidationError
from sqlalchemy import text

from app.infra.db import get_engine
from app.schemas.response_models import MusicDecisionResponse


logger = logging.getLogger(__name__)


@dataclass
class SnapshotMetadata:
    driver_id: str | None
    target_effect: str | None
    selected_track_id: str | None


def _json_text(value: Any) -> str:
    return json.dumps(value, ensure_ascii=False)


class RecommendationRepository:
    async def save_snapshot_and_items(
        self,
        *,
        response: MusicDecisionResponse,
        driver_id: str,
        strategy: str,
        event_type: str,
        scored_items: list[dict[str, Any]] | None = None,
    ) -> None:
        engine = get_engine()
        response_json = response.model_dump(mode="json")
        trace_json = response.trace.model_dump(mode="json") if response.trace else None

        snapshot_sql = text(
            """
            INSERT INTO music_recommendation_snapshot (
                context_id,
                driver_id,
                strategy,
                event_type,
                target_effect,
                autoplay,
                degraded,
                confidence,
                trace_json,
                response_json
            )
            VALUES (
                :context_id,
                :driver_id,
                :strategy,
                :event_type,
                :target_effect,
                :autoplay,
                :degraded,
                :confidence,
                CAST(:trace_json AS JSONB),
                CAST(:response_json AS JSONB)
            )
            ON CONFLICT (context_id) DO UPDATE SET
                driver_id = EXCLUDED.driver_id,
                strategy = EXCLUDED.strategy,
                event_type = EXCLUDED.event_type,
                target_effect = EXCLUDED.target_effect,
                autoplay = EXCLUDED.autoplay,
                degraded = EXCLUDED.degraded,
                confidence = EXCLUDED.confidence,
                trace_json = EXCLUDED.trace_json,
                response_json = EXCLUDED.response_json,
                created_at = NOW()
            RETURNING id
            """
        )
        delete_items_sql = text(
            "DELETE FROM music_recommendation_item WHERE snapshot_id = :snapshot_id"
        )
        insert_item_sql = text(
            """
            INSERT INTO music_recommendation_item (
                snapshot_id,
                rank,
                track_id,
                title,
                artist,
                score_final,
                score_detail_json,
                why,
                selected
            )
            VALUES (
                :snapshot_id,
                :rank,
                :track_id,
                :title,
                :artist,
                :score_final,
                CAST(:score_detail_json AS JSONB),
                :why,
                :selected
            )
            """
        )

        try:
            async with engine.begin() as conn:
                result = await conn.execute(
                    snapshot_sql,
                    {
                        "context_id": response.context_id,
                        "driver_id": driver_id,
                        "strategy": strategy,
                        "event_type": event_type,
                        "target_effect": response.decision.target_effect,
                        "autoplay": response.playback_action.autoplay,
                        "degraded": response.degraded,
                        "confidence": response.decision.confidence,
                        "trace_json": _json_text(trace_json),
                        "response_json": _json_text(response_json),
                    },
                )
                snapshot_id = result.scalar_one()
                await conn.execute(delete_items_sql, {"snapshot_id": snapshot_id})

                selected_track_id = response.playback_action.track_id
                rows = scored_items or []
                if not rows:
                    rows = [
                        {
                            "rank": idx,
                            "track_id": rec.track_id,
                            "title": rec.title,
                            "artist": rec.artist,
                            "score_final": 0.0,
                            "score_detail_json": {},
                            "why": rec.why,
                            "selected": rec.track_id == selected_track_id,
                        }
                        for idx, rec in enumerate(response.recommendations)
                    ]

                if rows:
                    await conn.execute(
                        insert_item_sql,
                        [
                            {
                                "snapshot_id": snapshot_id,
                                "rank": row["rank"],
                                "track_id": row["track_id"],
                                "title": row["title"],
                                "artist": row["artist"],
                                "score_final": float(row.get("score_final", 0.0)),
                                "score_detail_json": _json_text(
                                    row.get("score_detail_json", {})
                                ),
                                "why": row["why"],
                                "selected": bool(row.get("selected", False)),
                            }
                            for row in rows
                        ],
                    )
        except Exception as exc:  # pragma: no cover - best effort storage
            logger.warning("failed to save recommendation snapshot: %s", exc)

    async def get_latest_decision_response(self) -> MusicDecisionResponse | None:
        engine = get_engine()
        sql = text(
            """
            SELECT response_json
            FROM music_recommendation_snapshot
            ORDER BY created_at DESC
            LIMIT 1
            """
        )
        try:
            async with engine.connect() as conn:
                result = await conn.execute(sql)
                row = result.first()
                if row is None:
                    return None

                payload = row.response_json
                if isinstance(payload, str):
                    payload = json.loads(payload)
                return MusicDecisionResponse.model_validate(payload)
        except Exception as exc:  # pragma: no cover - best effort storage
            logger.warning("failed to load latest recommendation snapshot: %s", exc)
            return None

    async def get_decision_response_by_context(
        self, context_id: str
    ) -> MusicDecisionResponse | None:
        engine = get_engine()
        sql = text(
            """
            SELECT response_json
            FROM music_recommendation_snapshot
            WHERE context_id = :context_id
            LIMIT 1
            """
        )
        try:
            async with engine.connect() as conn:
                result = await conn.execute(sql, {"context_id": context_id})
                row = result.first()
                if row is None:
                    return None

                payload = row.response_json
                if isinstance(payload, str):
                    payload = json.loads(payload)
                return MusicDecisionResponse.model_validate(payload)
        except (ValidationError, json.JSONDecodeError, Exception) as exc:
            logger.warning(
                "failed to load recommendation by context_id=%s: %s",
                context_id,
                exc,
            )
            return None

    async def get_snapshot_metadata(self, context_id: str) -> SnapshotMetadata | None:
        engine = get_engine()
        sql = text(
            """
            SELECT driver_id, target_effect, response_json
            FROM music_recommendation_snapshot
            WHERE context_id = :context_id
            LIMIT 1
            """
        )
        try:
            async with engine.connect() as conn:
                result = await conn.execute(sql, {"context_id": context_id})
                row = result.first()
                if row is None:
                    return None

                payload = row.response_json
                if isinstance(payload, str):
                    payload = json.loads(payload)

                selected_track_id = None
                if isinstance(payload, dict):
                    playback = payload.get("playback_action")
                    if isinstance(playback, dict):
                        selected_track_id = playback.get("track_id")

                return SnapshotMetadata(
                    driver_id=row.driver_id,
                    target_effect=row.target_effect,
                    selected_track_id=selected_track_id,
                )
        except Exception as exc:  # pragma: no cover - best effort storage
            logger.warning(
                "failed to load snapshot metadata for %s: %s",
                context_id,
                exc,
            )
            return None
