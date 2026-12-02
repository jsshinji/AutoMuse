"""Ask the recommender for fresh candidates mid-intervention (Phase C, C1/C5).

Phase B fixed the candidate queue when the intervention opened and never went
back. That was not a simplification: the 2026-08-30 acceptance measured
``/decision`` at 173-193 seconds against a local model, and a switch that waits
minutes acts on an evaluation describing a 30-second window that expired long
ago. Phase C puts the recommender back on the switch path, which is only
defensible with a hard budget and a fallback.

Two rules hold this together:

* **Never fail the switch.** Every failure -- timeout, transport error, an
  empty response, no stored driving context -- returns a result the caller
  reads as "carry on with the local queue". The driver ends up with Phase B
  behaviour, which is a working loop, rather than staying on a track the loop
  has already decided against.

* **Do not claim a recommendation that did not happen.** ``context_id`` is
  ``{intervention_id}:attempt:{n}`` and ``recommendation_id`` is derived from
  it, so downstream that id names a real ``/decide`` call. When the
  re-recommendation does not land, the caller keeps the trigger's context id,
  because that is the decide the queued track actually came from.
"""

from __future__ import annotations

import asyncio
import logging
from dataclasses import dataclass
from datetime import datetime
from typing import Protocol
from uuid import UUID

from app.infra.repositories.intervention_repository import (
    InterventionRepository,
    InterventionSessionRow,
)
from app.infra.settings import Settings, get_settings
from app.schemas.recommender_service_models import (
    InterventionContext,
    InterventionPreviousAttempt,
    RecommendationDecideRequest,
    RecommendationDecideResponse,
)


logger = logging.getLogger(__name__)


def attempt_context_id(intervention_id: UUID, attempt_no: int) -> str:
    """The context id one attempt of an intervention recommends under.

    Design document section 10.2. Keeping it distinct per attempt is what
    keeps ``recommendation_id = rec-{context_id}`` unique and traceable back to
    the decide that produced the track. The recommender buckets A/B on
    ``intervention_id`` rather than on this, so the attempts of one
    intervention still share an arm.
    """

    return f"{intervention_id}:attempt:{attempt_no}"


class RecommenderClient(Protocol):
    async def decide(
        self, request: RecommendationDecideRequest
    ) -> RecommendationDecideResponse: ...


@dataclass(frozen=True, slots=True)
class RerecommendOutcome:
    """What the re-recommendation produced, and whether to trust its id.

    ``context_id`` is None whenever the call did not land, which the caller
    reads as "keep the trigger's context id".
    """

    result: str  # appended | disabled | no_context | empty | timeout | failed
    context_id: str | None = None
    appended: int = 0
    track_ids: tuple[str, ...] = ()

    @property
    def ok(self) -> bool:
        return self.result == "appended"


class InterventionRerecommender:
    def __init__(
        self,
        *,
        recommender: RecommenderClient,
        repository: InterventionRepository | None = None,
        settings: Settings | None = None,
    ) -> None:
        self._recommender = recommender
        self._repo = repository or InterventionRepository()
        self._settings = settings or get_settings()

    @property
    def enabled(self) -> bool:
        return bool(self._settings.intervention_rerecommend_enabled)

    async def refresh(
        self,
        active: InterventionSessionRow,
        *,
        attempt_no: int,
        current_fusion_mean: float | None,
        previous_results: list[tuple[str, str]],
        now: datetime | None = None,
    ) -> RerecommendOutcome:
        """Append fresh candidates for the attempt about to start.

        ``previous_results`` is the loop's own real-time verdict per already
        played track -- ``plateau``, ``worsening`` and the rest. It orders the
        candidates of this intervention and nothing else: it is a 30-second
        reading, not effect evidence, and the effect ledger is fed separately.
        """

        if not self.enabled:
            return RerecommendOutcome(result="disabled")

        try:
            request = self._build_request(
                active,
                attempt_no=attempt_no,
                current_fusion_mean=current_fusion_mean,
                previous_results=previous_results,
            )
        except Exception as exc:
            # Contract validation included: a reading just outside a declared
            # range must cost the enhancement, never the switch.
            logger.warning(
                "intervention %s attempt %s re-recommendation request could not "
                "be built: %s",
                active.intervention_id,
                attempt_no,
                exc,
            )
            return RerecommendOutcome(result="no_context")
        if request is None:
            return RerecommendOutcome(result="no_context")

        budget_sec = max(0.1, self._settings.intervention_rerecommend_timeout_ms / 1000)
        try:
            response = await asyncio.wait_for(
                self._recommender.decide(request), timeout=budget_sec
            )
        except asyncio.TimeoutError:
            # The evaluation that justified this switch has a 30 s window. A
            # slower recommendation would arrive describing a driver who has
            # moved on, so the local queue wins by being timely.
            logger.warning(
                "intervention %s attempt %s re-recommendation exceeded %s ms; "
                "falling back to the local queue",
                active.intervention_id,
                attempt_no,
                self._settings.intervention_rerecommend_timeout_ms,
            )
            return RerecommendOutcome(result="timeout")
        except Exception as exc:
            logger.warning(
                "intervention %s attempt %s re-recommendation failed: %s",
                active.intervention_id,
                attempt_no,
                exc,
            )
            return RerecommendOutcome(result="failed")

        track_ids = [item.track_id for item in response.recommendations]
        if not track_ids:
            logger.info(
                "intervention %s attempt %s re-recommendation returned nothing "
                "(degraded=%s); keeping the local queue",
                active.intervention_id,
                attempt_no,
                response.degraded,
            )
            return RerecommendOutcome(result="empty")

        appended = await self._repo.insert_candidates(
            intervention_id=active.intervention_id,
            track_ids=track_ids,
            source=f"attempt_{attempt_no}",
        )
        if appended == 0:
            # Everything returned is already on the queue. The unique
            # constraint absorbed it, which is the intended backstop, but there
            # is nothing new to play so the id must not be claimed either.
            logger.info(
                "intervention %s attempt %s re-recommendation added no new "
                "tracks; keeping the local queue",
                active.intervention_id,
                attempt_no,
            )
            return RerecommendOutcome(result="empty", track_ids=tuple(track_ids))

        return RerecommendOutcome(
            result="appended",
            context_id=request.context_id,
            appended=appended,
            track_ids=tuple(track_ids),
        )

    # ------------------------------------------------------------------ helpers

    def _build_request(
        self,
        active: InterventionSessionRow,
        *,
        attempt_no: int,
        current_fusion_mean: float | None,
        previous_results: list[tuple[str, str]],
    ) -> RecommendationDecideRequest | None:
        """Rebuild the trigger's request, refreshed and carrying the context.

        The stored request is the one the trigger sent. Road type, weather,
        preferences and the safety constraints are carried forward unchanged --
        the loop has no fresher reading of any of them. Only what the loop does
        observe is updated.
        """

        stored = active.metadata.get("decide_request")
        if not isinstance(stored, dict):
            # A session opened before Phase C, or one whose trigger did not
            # record its request. There is nothing to rebuild from, and
            # inventing a driving context would be worse than not asking.
            logger.info(
                "intervention %s has no stored decide request; keeping the "
                "local queue",
                active.intervention_id,
            )
            return None

        try:
            request = RecommendationDecideRequest.model_validate(stored)
        except Exception as exc:
            logger.warning(
                "intervention %s stored decide request is unusable: %s",
                active.intervention_id,
                exc,
            )
            return None

        context_id = attempt_context_id(active.intervention_id, attempt_no)
        played = [track_id for track_id, _ in previous_results]
        return request.model_copy(
            update={
                "request_id": context_id,
                "context_id": context_id,
                "candidate_policy": request.candidate_policy.model_copy(
                    update={
                        "limit": max(
                            1, int(self._settings.intervention_rerecommend_limit)
                        ),
                        "exclude_track_ids": played,
                    }
                ),
                "intervention_context": InterventionContext(
                    intervention_id=str(active.intervention_id),
                    attempt_no=attempt_no,
                    baseline_fusion_mean=active.baseline_fusion_mean,
                    current_fusion_mean=current_fusion_mean,
                    distance_to_target=active.current_distance,
                    previous_track_ids=played,
                    previous_results=[
                        InterventionPreviousAttempt(
                            track_id=track_id,
                            attempt_no=index + 1,
                            result=result,
                        )
                        for index, (track_id, result) in enumerate(previous_results)
                    ],
                    remaining_attempts=max(
                        0, active.max_attempts - attempt_no
                    ),
                ),
            }
        )
