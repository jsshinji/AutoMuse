from __future__ import annotations

from tan_recommender.infrastructure.repositories.interaction_repository import InteractionRepository
from tan_recommender.infrastructure.repositories.recommendation_feedback_repository import (
    RecommendationFeedbackRepository,
)
from tan_recommender.schemas.recommender_service_models import RecommendationFeedbackRequest


class FeedbackRecorder:
    def __init__(self) -> None:
        self._interactions = InteractionRepository()
        self._feedback_repo = RecommendationFeedbackRepository()

    async def record(
        self,
        request: RecommendationFeedbackRequest,
        mapped_action: str,
    ) -> str:
        inserted = await self._interactions.record_feedback_interaction(
            driver_id=request.driver_id,
            track_id=request.track_id,
            context_id=request.context_id,
            user_action=request.user_action,
            mapped_action=mapped_action,
            observe_at_sec=request.observe_at_sec,
        )
        if inserted:
            await self._interactions.rebuild_user_track_scores(driver_id=request.driver_id)

        await self._feedback_repo.record(request, mapped_action)

        return "accepted" if inserted else "duplicate"
