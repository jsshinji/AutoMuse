from __future__ import annotations

import logging

from sqlalchemy import text

from tan_recommender.infrastructure.db import get_engine
from tan_recommender.schemas.recommender_service_models import RecommendationFeedbackRequest


logger = logging.getLogger(__name__)


class RecommendationFeedbackRepository:
    async def record(
        self,
        request: RecommendationFeedbackRequest,
        mapped_action: str,
    ) -> None:
        playback = request.playback_snapshot
        sql = text(
            """
            INSERT INTO music_recommendation_feedback (
                recommendation_id,
                context_id,
                driver_id,
                track_id,
                user_action,
                mapped_action,
                observe_at_sec,
                heart_rate_bpm_delta,
                stress_score_delta,
                emotion_score_delta,
                playback_is_playing,
                playback_track_id,
                playback_position_ms,
                client_created_at_utc
            )
            VALUES (
                :recommendation_id,
                :context_id,
                :driver_id,
                :track_id,
                :user_action,
                :mapped_action,
                :observe_at_sec,
                :heart_rate_bpm_delta,
                :stress_score_delta,
                :emotion_score_delta,
                :playback_is_playing,
                :playback_track_id,
                :playback_position_ms,
                :client_created_at_utc
            )
            ON CONFLICT (context_id, track_id, observe_at_sec) DO UPDATE SET
                recommendation_id = EXCLUDED.recommendation_id,
                user_action = EXCLUDED.user_action,
                mapped_action = EXCLUDED.mapped_action,
                heart_rate_bpm_delta = EXCLUDED.heart_rate_bpm_delta,
                stress_score_delta = EXCLUDED.stress_score_delta,
                emotion_score_delta = EXCLUDED.emotion_score_delta,
                playback_is_playing = EXCLUDED.playback_is_playing,
                playback_track_id = EXCLUDED.playback_track_id,
                playback_position_ms = EXCLUDED.playback_position_ms,
                client_created_at_utc = EXCLUDED.client_created_at_utc,
                received_at = NOW()
            """
        )
        params = {
            "recommendation_id": request.recommendation_id,
            "context_id": request.context_id,
            "driver_id": request.driver_id,
            "track_id": request.track_id,
            "user_action": request.user_action,
            "mapped_action": mapped_action,
            "observe_at_sec": request.observe_at_sec,
            "heart_rate_bpm_delta": request.state_delta.heart_rate_bpm_delta,
            "stress_score_delta": request.state_delta.stress_score_delta,
            "emotion_score_delta": request.state_delta.emotion_score_delta,
            "playback_is_playing": playback.is_playing if playback else None,
            "playback_track_id": playback.track_id if playback else None,
            "playback_position_ms": playback.position_ms if playback else None,
            "client_created_at_utc": request.created_at_utc,
        }

        try:
            async with get_engine().begin() as conn:
                await conn.execute(sql, params)
        except Exception as exc:  # pragma: no cover - best effort storage
            logger.warning("failed to record recommendation feedback detail: %s", exc)
