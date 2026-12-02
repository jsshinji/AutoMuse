"""Compose effect scores from stored outcomes.

The scores are exposed for inspection, and the reranker consumes them on the
``/decide`` path when ``RECOMMENDER_EFFECT_RERANK_ENABLED`` is on.
"""

from __future__ import annotations

import logging
from dataclasses import dataclass
from datetime import datetime, timezone
from typing import Any

from tan_recommender.application.recommendation_v2.effect_scoring import (
    EffectEvent,
    EffectScore,
    EffectScoringParams,
    EffectStatistics,
    build_statistics,
    grade_distribution,
    grade_shift,
    score_candidates,
)
from tan_recommender.infrastructure.repositories.effect_score_repository import (
    EffectScoreRepository,
)
from tan_recommender.infrastructure.settings import get_settings


logger = logging.getLogger(__name__)


def build_params(settings: Any | None = None) -> EffectScoringParams:
    settings = settings or get_settings()
    return EffectScoringParams(
        window_days=settings.recommender_effect_window_days,
        half_life_days=settings.recommender_effect_half_life_days,
        shrinkage_k=settings.recommender_effect_shrinkage_k,
        grade_threshold=settings.recommender_effect_grade_threshold,
        residualize_min_n=settings.recommender_effect_residualize_min_n,
        layer_prior_track=settings.recommender_effect_layer_prior_track,
        layer_prior_artist=settings.recommender_effect_layer_prior_artist,
        layer_prior_genre=settings.recommender_effect_layer_prior_genre,
        layer_credibility_k=settings.recommender_effect_layer_credibility_k,
        personal_k=settings.recommender_effect_personal_k,
        explore_c=settings.recommender_explore_c,
    )


@dataclass(frozen=True, slots=True)
class EffectScoreBundle:
    """Scores plus the evidence they came from, so a result can be checked."""

    scores: dict[str, EffectScore]
    statistics: EffectStatistics
    events: list[EffectEvent]

    def trace(self) -> dict[str, Any]:
        stats = self.statistics
        return {
            "events_in_window": len(self.events),
            "events_scored": len(stats.scored_events),
            "events_skipped": stats.skipped_events,
            "total_weight": round(stats.total_weight, 6),
            "grade_distribution": grade_distribution(stats),
            "grade_shift_from_residualisation": grade_shift(self.events, stats),
            "baseline_bands": [
                {
                    "target_effect": key[0],
                    "baseline_band": key[1],
                    "n": stat.n,
                    "mean_gain": round(stat.mean_gain, 6),
                    "residualising": stat.n >= stats.params.residualize_min_n,
                }
                for key, stat in sorted(
                    stats.band_stats.items(),
                    key=lambda item: (str(item[0][0]), item[0][1]),
                )
            ],
        }


class EffectScoreService:
    def __init__(
        self,
        repository: EffectScoreRepository | None = None,
        params: EffectScoringParams | None = None,
    ) -> None:
        self._repo = repository or EffectScoreRepository()
        self._params = params

    @property
    def params(self) -> EffectScoringParams:
        return self._params or build_params()

    async def score(
        self,
        *,
        track_ids: list[str],
        driver_id: str | None,
        now: datetime | None = None,
        params: EffectScoringParams | None = None,
    ) -> EffectScoreBundle:
        effective_params = params or self.params
        reference = now or datetime.now(timezone.utc)

        events = await self._repo.fetch_events(
            window_days=effective_params.window_days,
            now=reference,
        )
        # Attributes are needed for every track that carries evidence, not just
        # the candidates, otherwise the artist and genre layers would be empty.
        needed = {event.track_id for event in events} | set(track_ids)
        attributes = await self._repo.fetch_track_attributes(needed)

        statistics = build_statistics(
            events, attributes, effective_params, now=reference
        )
        scores = score_candidates(
            track_ids, statistics, attributes, driver_id=driver_id
        )

        logger.debug(
            "effect scores computed candidates=%s events=%s scored=%s weight=%.3f",
            len(track_ids),
            len(events),
            len(statistics.scored_events),
            statistics.total_weight,
        )
        return EffectScoreBundle(
            scores=scores, statistics=statistics, events=events
        )

    async def replay(
        self,
        *,
        params: EffectScoringParams,
        now: datetime | None = None,
        all_history: bool = True,
    ) -> EffectScoreBundle:
        """Re-derive grades over stored history under alternative parameters.

        No candidates are scored: the point is the grade distribution and how much
        residualisation moved it.
        """

        reference = now or datetime.now(timezone.utc)
        events = (
            await self._repo.fetch_all_events()
            if all_history
            else await self._repo.fetch_events(
                window_days=params.window_days, now=reference
            )
        )
        attributes = await self._repo.fetch_track_attributes(
            {event.track_id for event in events}
        )
        statistics = build_statistics(events, attributes, params, now=reference)
        return EffectScoreBundle(scores={}, statistics=statistics, events=events)
