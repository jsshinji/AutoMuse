from __future__ import annotations

import logging
from typing import Literal

from app.infra.repositories.feedback_repository import FeedbackRepository
from app.infra.repositories.recommendation_repository import RecommendationRepository
from app.schemas.recommender_service_models import (
    RecommendationFeedbackPlaybackSnapshot,
    RecommendationFeedbackRequest,
    RecommendationFeedbackResponse,
    RecommendationFeedbackStateDelta,
)
from app.schemas.request_models import MusicObservationIngestRequest
from app.services.music_recommender_client import MusicRecommenderClient


logger = logging.getLogger(__name__)


MappedAction = Literal["LIKE", "DISLIKE", "SKIP"]


class FeedbackEngine:
    def __init__(self) -> None:
        self._feedback_repo = FeedbackRepository()
        self._rec_repo = RecommendationRepository()
        self._recommender_client = MusicRecommenderClient()

    def map_action(self, user_action: str) -> MappedAction:
        if user_action == "accept":
            return "LIKE"
        if user_action == "manual_change":
            return "DISLIKE"
        return "SKIP"

    async def ingest_feedback(self, payload: MusicObservationIngestRequest) -> None:
        metadata = await self._rec_repo.get_snapshot_metadata(payload.context_id)
        driver_id = metadata.driver_id if metadata and metadata.driver_id else "unknown"

        track_id = None
        if payload.playback_snapshot and payload.playback_snapshot.track_id:
            track_id = payload.playback_snapshot.track_id
        elif metadata:
            track_id = metadata.selected_track_id

        mapped_action = self.map_action(payload.user_action)
        idempotency_key = (
            f"{payload.context_id}:{payload.observe_at_sec}:{payload.user_action}:"
            f"{track_id or 'none'}"
        )

        inserted = await self._feedback_repo.insert_feedback_event(
            idempotency_key=idempotency_key,
            context_id=payload.context_id,
            driver_id=driver_id,
            observe_at_sec=payload.observe_at_sec,
            user_action=payload.user_action,
            mapped_action=mapped_action,
            track_id=track_id,
            delta=payload.current_state_delta.model_dump(mode="json") if payload.current_state_delta else {},
            source=payload.source,
        )
        if not inserted:
            return

        if track_id and driver_id != "unknown":
            # TAN_recommender's contract still requires state_delta; auto-detected
            # observations have no real sensor reading, so report a neutral zero
            # rather than failing the forward call.
            state_delta = payload.current_state_delta
            response = await self._recommender_client.ingest_feedback(
                RecommendationFeedbackRequest(
                    recommendation_id=f"rec-{payload.context_id}",
                    context_id=payload.context_id,
                    driver_id=driver_id,
                    track_id=track_id,
                    user_action=payload.user_action,
                    observe_at_sec=payload.observe_at_sec,
                    state_delta=RecommendationFeedbackStateDelta(
                        heart_rate_bpm_delta=state_delta.heart_rate_bpm_delta if state_delta else 0.0,
                        stress_score_delta=state_delta.stress_score_delta if state_delta else 0.0,
                        emotion_score_delta=state_delta.emotion_score_delta if state_delta else 0.0,
                    ),
                    playback_snapshot=(
                        RecommendationFeedbackPlaybackSnapshot(
                            is_playing=payload.playback_snapshot.is_playing,
                            track_id=payload.playback_snapshot.track_id,
                            position_ms=payload.playback_snapshot.position_ms,
                        )
                        if payload.playback_snapshot
                        else None
                    ),
                )
            )
            self._log_remote_feedback(payload.context_id, response)

        logger.info(
            "feedback ingested: context=%s action=%s driver=%s track=%s",
            payload.context_id,
            mapped_action,
            driver_id,
            track_id,
        )

    def _log_remote_feedback(
        self,
        context_id: str,
        response: RecommendationFeedbackResponse,
    ) -> None:
        logger.info(
            "remote recommender feedback accepted: context=%s result=%s mapped_action=%s",
            context_id,
            response.result,
            response.mapped_action,
        )
