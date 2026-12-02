from __future__ import annotations

from tan_recommender.schemas.recommender_service_models import (
    RecommendationDecideRequest,
    RecommendationDecideResponse,
    RecommendationEffectOutcomeRequest,
    RecommendationEffectOutcomeResponse,
    RecommendationFeedbackRequest,
    RecommendationFeedbackResponse,
)

from tan_recommender.application.recommendation_v2.effect_outcome_recorder import (
    EffectOutcomeRecorder,
)
from tan_recommender.application.recommendation_v2.feedback_recorder import FeedbackRecorder
from tan_recommender.application.recommendation_v2.orchestrator import RecommendationOrchestrator


def _map_action(user_action: str) -> str:
    if user_action == "accept":
        return "LIKE"
    if user_action == "manual_change":
        return "DISLIKE"
    return "SKIP"


class RecommendationServiceCompat:
    """Preserves external API schemas while delegating to v2 recommendation internals."""

    def __init__(self) -> None:
        self._orchestrator = RecommendationOrchestrator()
        self._feedback_recorder = FeedbackRecorder()
        self._effect_outcome_recorder = EffectOutcomeRecorder()

    async def decide(self, request: RecommendationDecideRequest) -> RecommendationDecideResponse:
        return await self._orchestrator.decide(request)

    async def ingest_feedback(
        self,
        request: RecommendationFeedbackRequest,
    ) -> RecommendationFeedbackResponse:
        mapped_action = _map_action(request.user_action)
        result = await self._feedback_recorder.record(request, mapped_action)
        return RecommendationFeedbackResponse(
            context_id=request.context_id,
            result=result,
            mapped_action=mapped_action,
        )

    async def ingest_effect_outcome(
        self,
        request: RecommendationEffectOutcomeRequest,
    ) -> RecommendationEffectOutcomeResponse:
        return await self._effect_outcome_recorder.record(request)

