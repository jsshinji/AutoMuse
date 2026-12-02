"""Turns an intervention decision into a real playback command (Phase B, B4).

This is the only component in the loop that acts. Everything upstream of it --
the goal evaluator, the state machine, the coordinator -- decides; this sends.

Three orderings matter here, and each is wrong in a way that is hard to see
afterwards:

* **Stop before play.** The outgoing session is closed explicitly with
  ``policy_switch`` first. If the play command went first, the tracker would
  notice the track change on its own and infer ``replaced``, which
  ``scoring.py`` short-circuits to ``unknown`` -- throwing away exactly the
  physiological signal section 9.2 exists to keep.

* **Claim before play, release on failure.** The track id is needed to send the
  command, so the candidate has to be claimed first. If the command then fails,
  the claim is handed back: a transient device error must not burn one of only
  three attempts on a track that never played a note.

* **Bind at command time.** The binding travels with the command, so the
  resulting session is attributed to this attempt rather than matched back
  later by track id. That reverse lookup takes "the most recent snapshot
  containing this track", which stops being right the moment one intervention
  plays several tracks.
"""

from __future__ import annotations

import logging
from dataclasses import dataclass
from typing import Any, Protocol
from uuid import UUID

from app.infra.repositories.intervention_repository import (
    ClaimedCandidate,
    InterventionRepository,
)
from app.schemas.request_models import MusicPlaybackExecuteRequest
from app.services.playback_observation.service import SystemPlaybackBinding


logger = logging.getLogger(__name__)


class PlaybackCommandService(Protocol):
    async def execute(
        self,
        payload: MusicPlaybackExecuteRequest,
        *,
        binding: SystemPlaybackBinding | None = None,
    ) -> Any: ...


class ObservationControl(Protocol):
    async def report_stop(
        self,
        *,
        end_reason: str,
        position_ms: int | None = None,
        policy_switch_reason: str | None = None,
    ) -> bool: ...

    def note_system_playback(
        self, track_id: str | None, *, binding: SystemPlaybackBinding | None = None
    ) -> None: ...


@dataclass(frozen=True, slots=True)
class SwitchOutcome:
    """What actually happened, so the caller can decide the next state."""

    result: str  # switched | queue_empty | no_device | failed
    track_id: str | None = None
    remaining: int | None = None
    message: str | None = None

    @property
    def ok(self) -> bool:
        return self.result == "switched"


class InterventionExecutor:
    def __init__(
        self,
        *,
        playback: PlaybackCommandService,
        observation: ObservationControl | None = None,
        repository: InterventionRepository | None = None,
    ) -> None:
        self._playback = playback
        self._observation = observation
        self._repo = repository or InterventionRepository()

    async def switch(
        self,
        *,
        intervention_id: UUID,
        driver_id: str,
        context_id: str,
        target_effect: str | None,
        attempt_no: int,
        device_id: str | None,
        position_ms: int | None,
        switch_reason: str,
    ) -> SwitchOutcome:
        """Stop the current track and start the next candidate."""

        if not device_id:
            # Checked before anything is stopped: leaving the driver in silence
            # because there was nowhere to send the next track would be worse
            # than not switching at all.
            return SwitchOutcome(result="no_device")

        claimed = await self._repo.claim_next_candidate(
            intervention_id=intervention_id, attempt_no=attempt_no
        )
        if claimed is None:
            return SwitchOutcome(result="queue_empty")

        await self._stop_current(
            position_ms=position_ms,
            policy_switch_reason=switch_reason,
        )

        response = await self._play(
            intervention_id=intervention_id,
            driver_id=driver_id,
            context_id=context_id,
            target_effect=target_effect,
            attempt_no=attempt_no,
            device_id=device_id,
            claimed=claimed,
        )
        if response is None:
            await self._release(intervention_id, claimed)
            return SwitchOutcome(result="failed", message="playback command failed")

        return SwitchOutcome(
            result="switched",
            track_id=claimed.track_id,
            remaining=claimed.remaining,
        )

    async def handoff(self, *, intervention_id: UUID, reason: str | None) -> None:
        """Decision D7: Phase B records the handoff and does nothing else.

        The state is visible through ``GET /intervention/active`` for an
        upstream that wants to act on it. Sending a voice prompt or a cabin
        adjustment from here would be inventing a consumer that does not exist
        yet.
        """

        logger.info(
            "intervention %s handed off (reason=%s); no external action is taken "
            "in Phase B",
            intervention_id,
            reason,
        )

    # ------------------------------------------------------------------ helpers

    async def _stop_current(
        self,
        *,
        position_ms: int | None,
        policy_switch_reason: str,
    ) -> None:
        """Close the outgoing session as a policy switch.

        Called in-process rather than through the HTTP endpoint, whose
        ``ClientEndReason`` vocabulary deliberately excludes ``policy_switch``:
        a client may not claim the system made a decision it did not make.
        """

        if self._observation is None:
            return
        try:
            await self._observation.report_stop(
                end_reason="policy_switch",
                position_ms=position_ms,
                policy_switch_reason=policy_switch_reason,
            )
        except Exception as exc:  # pragma: no cover - the switch must proceed
            # The outgoing session will end as `replaced` on the next tick and
            # grade `unknown`. That loses one learning signal; failing the
            # switch would leave a track the driver is not responding to.
            logger.warning("could not close the outgoing session cleanly: %s", exc)

    async def _play(
        self,
        *,
        intervention_id: UUID,
        driver_id: str,
        context_id: str,
        target_effect: str | None,
        attempt_no: int,
        device_id: str,
        claimed: ClaimedCandidate,
    ) -> Any | None:
        binding = (
            SystemPlaybackBinding(
                track_id=claimed.track_id,
                context_id=context_id,
                driver_id=driver_id,
                target_effect=target_effect,
                intervention_id=intervention_id,
                attempt_no=attempt_no,
            )
            if self._observation is not None
            else None
        )

        request = MusicPlaybackExecuteRequest(
            context_id=context_id,
            driver_id=driver_id,
            device_id=device_id,
            action="play",
            track_id=claimed.track_id,
            autoplay=True,
            # Two ticks that both decide to switch must produce one command.
            idempotency_key=f"{intervention_id}:{attempt_no}:play",
        )

        try:
            response = await self._playback.execute(request, binding=binding)
        except Exception as exc:
            logger.warning(
                "intervention %s attempt %s could not play %s: %s",
                intervention_id,
                attempt_no,
                claimed.track_id,
                exc,
            )
            return None

        if getattr(response, "result", None) != "ok":
            logger.warning(
                "intervention %s attempt %s rejected: result=%s message=%s",
                intervention_id,
                attempt_no,
                getattr(response, "result", None),
                getattr(response, "message", None),
            )
            return None
        return response

    async def _release(
        self,
        intervention_id: UUID,
        claimed: ClaimedCandidate,
    ) -> None:
        """Hand the candidate back after a failed command.

        The failure was the player, not the track. Keeping the claim would
        spend one of three attempts on something that never played.
        """

        released = await self._repo.release_candidate(
            intervention_id=intervention_id, track_id=claimed.track_id
        )
        if not released:
            logger.warning(
                "could not release candidate %s for intervention %s; it will not "
                "be retried",
                claimed.track_id,
                intervention_id,
            )
