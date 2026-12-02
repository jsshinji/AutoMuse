"""Opens an intervention session when a trigger produces a recommendation.

Kept out of ``DecisionService`` so that service gains exactly one call rather
than a block of intervention logic, and so the two failure rules stay obvious:

* **With the loop disabled, ``/decide`` is unchanged.** The response is built
  and returned exactly as before; this runs alongside it. With the loop
  enabled, an automatic trigger for a driver who already has an active session
  gets its ``playback_action`` suppressed (decision D3) -- see
  ``evaluate_trigger``.

* **Nothing here may fail a recommendation.** Every path returns ``None``
  rather than raising, matching how the neighbouring snapshot save already
  degrades.
"""

from __future__ import annotations

import logging
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from uuid import UUID

from app.infra.repositories.intervention_repository import (
    InterventionRepository,
    InterventionSessionRow,
    TransitionRow,
)
from app.infra.settings import Settings, get_settings
from app.schemas.recommender_service_models import RecommendationDecideRequest
from app.services.intervention.goal import TargetBand, band_for, distance_to_target
from app.services.intervention.coordinator import (
    InterventionCoordinator,
    build_config,
    get_coordinator,
)


logger = logging.getLogger(__name__)


# Triggers the loop raised for itself. A driver asking for music is not one of
# these, and is handled as an explicit takeover instead.
AUTOMATIC_EVENTS = frozenset(
    {"stress_high", "fatigue_high", "continuous_drive_long", "unsafe_scene"}
)


@dataclass(frozen=True, slots=True)
class SuppressionDecision:
    """Whether this trigger should be allowed to drive playback.

    Phase B's answer to decision D3. The rule lives here, on the server, rather
    than in the tension bridge, because the bridge is one caller among several
    -- the mock UI, the head unit and any manual test all reach the same
    endpoint, and a rule that only the bridge honours stops none of them.
    """

    suppress: bool
    intervention_id: str | None = None
    rule_hits: tuple[str, ...] = ()


class InterventionStarter:
    def __init__(
        self,
        *,
        repository: InterventionRepository | None = None,
        settings: Settings | None = None,
    ) -> None:
        self._settings = settings or get_settings()
        self._repo = repository or InterventionRepository()
        self._config = build_config(self._settings)

    async def evaluate_trigger(
        self,
        *,
        driver_id: str,
        event_type: str,
        fusion_level: int | None = None,
        now: datetime | None = None,
    ) -> SuppressionDecision:
        """Decide what an incoming trigger may do while a session is running.

        An automatic trigger during an active intervention is recorded and
        suppressed: the loop is already steering this driver, and letting a
        second decision start playback would fight it. A ``manual_request`` is
        the driver asking, so it is allowed through and cancels the session
        that was running -- see the state machine.

        Failure returns "do not suppress". Being unable to read the session is
        not a reason to stop recommending music.
        """

        if not self._config.enabled:
            return SuppressionDecision(suppress=False)
        if event_type == "manual_request":
            await self._cancel_for_manual_request(driver_id, now=now)
            return SuppressionDecision(suppress=False)
        if event_type not in AUTOMATIC_EVENTS:
            return SuppressionDecision(suppress=False)

        try:
            active = await self._repo.load_active(driver_id)
        except Exception as exc:  # pragma: no cover - must never fail /decide
            logger.warning("could not check for an active intervention: %s", exc)
            return SuppressionDecision(suppress=False)

        if active is None:
            return SuppressionDecision(suppress=False)

        await self._record_escalation(
            active, event_type=event_type, fusion_level=fusion_level, now=now
        )
        return SuppressionDecision(
            suppress=True,
            intervention_id=str(active.intervention_id),
            rule_hits=(
                f"intervention_active:{active.intervention_id}",
                "suppressed:no_play",
            ),
        )

    async def _cancel_for_manual_request(
        self,
        driver_id: str,
        *,
        now: datetime | None,
    ) -> None:
        """Cancel an active loop session while allowing the request through.

        The owner process exposes its coordinator, so use it when available to
        invalidate the same in-memory row the live loop would otherwise act
        on.  A standby/API-only process still applies the identical state
        transition through a short-lived coordinator backed by this starter's
        repository.
        """

        coordinator = get_coordinator()
        if coordinator is None:
            coordinator = InterventionCoordinator(
                repository=self._repo,
                config=self._config,
            )
        try:
            await coordinator.cancel_for_manual_request(
                driver_id,
                now=now or datetime.now(timezone.utc),
            )
        except Exception as exc:  # pragma: no cover - must never fail /decide
            logger.warning("could not cancel intervention for manual request: %s", exc)

    async def _record_escalation(
        self,
        active: InterventionSessionRow,
        *,
        event_type: str,
        fusion_level: int | None,
        now: datetime | None,
    ) -> None:
        """Audit the suppressed trigger without changing the state machine.

        Phase B records these and stops there. Using an escalation to switch
        early is an obvious idea and an unvalidated control rule -- and it
        overlaps the direction-confirmation logic. Whether it should influence
        anything is a Phase D question, answerable from exactly this data.
        """

        occurred = now or datetime.now(timezone.utc)
        await self._repo.append_transition(
            TransitionRow(
                intervention_id=active.intervention_id,
                event_type="escalation_observed",
                from_state=active.state,
                to_state=active.state,
                occurred_at_utc=occurred,
                reason=f"suppressed_trigger:{event_type}",
                attempt_no=active.attempt_no,
                fusion_window={
                    "trigger_event_type": event_type,
                    "trigger_fusion_level": fusion_level,
                },
            )
        )

    async def open(
        self,
        *,
        context_id: str,
        driver_id: str,
        target_effect: str | None,
        track_ids: list[str],
        baseline_fusion_mean: float | None,
        baseline_n: int,
        tension_session_id: UUID | None = None,
        decide_request: RecommendationDecideRequest | None = None,
        now: datetime | None = None,
    ) -> InterventionSessionRow | None:
        """Open a session for this trigger, or return None.

        None covers every "not now" case: the loop is off, the effect has no
        configured band, or the driver already has an active session. None of
        them is an error the caller needs to act on.
        """

        if not self._config.enabled:
            return None

        if not track_ids:
            # Nothing to observe and nothing to fall back on, so there is no
            # intervention to open.
            return None

        band = band_for(target_effect, self._config.goal)
        if band is None:
            # An intervention with no goal band could never be evaluated, so
            # opening one would only produce a session that can never finish
            # except by timing out.
            logger.info(
                "intervention not opened for context=%s: no band for target_effect=%s",
                context_id,
                target_effect,
            )
            return None

        started = now or datetime.now(timezone.utc)
        session = await self._repo.create_if_absent(
            driver_id=driver_id,
            trigger_context_id=context_id,
            target_effect=target_effect,
            target_low=band.low,
            target_high=band.high,
            target_rule_version=self._config.goal.rule_version,
            baseline_fusion_mean=baseline_fusion_mean,
            baseline_n=baseline_n,
            current_distance=_baseline_distance(baseline_fusion_mean, band),
            started_at_utc=started,
            deadline_at_utc=started + timedelta(seconds=self._config.max_duration_sec),
            max_attempts=self._config.max_attempts,
            # The first candidate is the one about to play, so the queue behind
            # it is what remains.
            candidates_remaining=max(0, len(track_ids) - 1),
            tension_session_id=tension_session_id,
            metadata=self._metadata(decide_request),
        )

        if session is None:
            return None

        # Written after the session, and idempotent, so a redelivered trigger
        # that returned the existing session does not duplicate the queue.
        await self._repo.insert_candidates(
            intervention_id=session.intervention_id,
            track_ids=track_ids,
            source="initial",
        )
        return session

    def _metadata(
        self,
        decide_request: RecommendationDecideRequest | None,
    ) -> dict[str, object]:
        """What the trigger knew, stored alongside the session.

        Phase C re-recommends mid-intervention and needs the driving context
        the trigger was built from -- road, weather, preferences, the safety
        constraints. None of it is derivable from the Fusion samples the loop
        itself sees, and the request is not persisted anywhere else: the
        recommendation repository stores the response only.

        Stored as the serialised request rather than as loose fields so that a
        re-recommendation is built from the same shape the recommender already
        validates. The state summary is refreshed from the live reading before
        it is sent; everything else is carried forward.
        """

        metadata: dict[str, object] = {
            "phase": "A",
            "shadow": True,
            "rule_version": self._config.goal.rule_version,
        }
        if decide_request is not None:
            metadata["decide_request"] = decide_request.model_dump(mode="json")
        return metadata


def _baseline_distance(
    baseline_fusion_mean: float | None,
    band: TargetBand,
) -> float | None:
    if baseline_fusion_mean is None:
        return None
    return distance_to_target(baseline_fusion_mean, band)
