from __future__ import annotations

import logging

import httpx

from app.infra.settings import get_settings
from app.schemas.recommender_service_models import (
    RecommendationDecideRequest,
    RecommendationDecideResponse,
    RecommendationEffectOutcomeRequest,
    RecommendationEffectOutcomeResponse,
    RecommendationFeedbackRequest,
    RecommendationFeedbackResponse,
)


logger = logging.getLogger(__name__)


class MusicRecommenderClient:
    def __init__(self) -> None:
        self._settings = get_settings()

    async def decide(
        self,
        request: RecommendationDecideRequest,
    ) -> RecommendationDecideResponse:
        try:
            async with httpx.AsyncClient(
                timeout=self._settings.recommender_timeout_ms / 1000
            ) as client:
                response = await client.post(
                    f"{self._settings.recommender_base_url}/v1/recommendations/decide",
                    json=request.model_dump(mode="json"),
                )
                response.raise_for_status()
                return RecommendationDecideResponse.model_validate(response.json())
        except Exception as exc:
            logger.warning("remote recommender decide failed: %s", exc)
            raise

    async def ingest_feedback(
        self,
        request: RecommendationFeedbackRequest,
    ) -> RecommendationFeedbackResponse:
        try:
            async with httpx.AsyncClient(
                timeout=self._settings.recommender_timeout_ms / 1000
            ) as client:
                response = await client.post(
                    f"{self._settings.recommender_base_url}/v1/recommendations/feedback",
                    json=request.model_dump(mode="json"),
                )
                response.raise_for_status()
                return RecommendationFeedbackResponse.model_validate(response.json())
        except Exception as exc:
            logger.warning("remote recommender feedback failed: %s", exc)
            raise

    async def ingest_effect_outcome(
        self,
        request: RecommendationEffectOutcomeRequest,
    ) -> RecommendationEffectOutcomeResponse:
        """Deliver one observed playback outcome.

        Raises on any failure so the caller leaves the row pending and the sweep
        retries it. The remote endpoint is idempotent on ``play_session_id``, so
        re-delivery after an ambiguous timeout is safe.
        """

        try:
            async with httpx.AsyncClient(
                timeout=self._settings.recommender_timeout_ms / 1000
            ) as client:
                response = await client.post(
                    f"{self._settings.recommender_base_url}"
                    "/v1/recommendations/effect-outcome",
                    json=request.model_dump(mode="json"),
                )
                response.raise_for_status()
                return RecommendationEffectOutcomeResponse.model_validate(response.json())
        except Exception as exc:
            logger.warning("remote recommender effect outcome failed: %s", exc)
            raise
