"""Ingest for observed playback outcomes (self-improving reranker).

Outcomes are stored here and can be inspected. ``effect_score_service``
residualises and aggregates them into effect scores, which the reranker
consumes when ``RECOMMENDER_EFFECT_RERANK_ENABLED`` is on.
"""

from __future__ import annotations

import logging

from tan_recommender.infrastructure.repositories.track_effect_event_repository import (
    TrackEffectEventRepository,
)
from tan_recommender.schemas.recommender_service_models import (
    RecommendationEffectOutcomeRequest,
    RecommendationEffectOutcomeResponse,
)


logger = logging.getLogger(__name__)

# Outcomes that carry no learning signal. They are still stored, because the
# unknown-reason distribution is how coverage problems get diagnosed, but they
# must never be mistaken for a neutral observation.
NON_SCORING_GRADES = frozenset({"unknown", "discarded"})


class EffectOutcomeRecorder:
    def __init__(self, repository: TrackEffectEventRepository | None = None) -> None:
        self._repo = repository or TrackEffectEventRepository()

    async def record(
        self,
        request: RecommendationEffectOutcomeRequest,
    ) -> RecommendationEffectOutcomeResponse:
        written = await self._repo.record(request)

        logger.info(
            "effect outcome %s session=%s driver=%s track=%s grade=%s "
            "unknown_reason=%s band=%s gain=%s",
            "stored" if written.inserted else "updated",
            request.play_session_id,
            request.driver_id,
            request.track_id,
            request.provisional_grade,
            request.unknown_reason or "-",
            written.baseline_band if written.baseline_band is not None else "-",
            f"{request.oriented_gain:.3f}" if request.oriented_gain is not None else "-",
        )

        return RecommendationEffectOutcomeResponse(
            play_session_id=request.play_session_id,
            result="accepted" if written.inserted else "duplicate",
            event_key=written.event_key,
            baseline_band=written.baseline_band,
            message=(
                "stored; not yet used for ranking (Phase 2 observation period)"
                if request.provisional_grade not in NON_SCORING_GRADES
                else f"stored as {request.provisional_grade}; carries no learning signal"
            ),
        )
