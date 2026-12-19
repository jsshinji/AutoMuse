"""Intervention loop coordinator (Phase A: shadow evaluation only).

Ties the pure logic (``goal``, ``state_machine``) to persistence
(``InterventionRepository``) and to the sample stream the playback observer
already produces.

**This runs on the observation tick, not on a loop of its own.** The samples it
evaluates live in ``PlaybackObservationService``; a second loop would poll
TAN_tension again, hold a second and possibly disagreeing view of the same
window, and race the first for the session state. That is why this class
implements ``TickObserver`` rather than owning an asyncio task.

**Phase A issues no commands.** Every decision is persisted and audited; the
``suggested_action`` column records what Phase B would have done. The one
consequence worth remembering is that shadow running can never advance
``attempt_no``, so the multi-attempt half of the state machine is exercised by
the replay harness instead of by real traffic.
"""

from __future__ import annotations

import asyncio
import logging
from dataclasses import dataclass, replace
from datetime import datetime, timedelta

from app.infra.repositories.intervention_repository import (
    InterventionRepository,
    InterventionSessionRow,
    SessionUpdate,
    TransitionRow,
)
from app.infra.settings import Settings, get_settings
from app.services.intervention.executor import InterventionExecutor
from app.services.intervention.rerecommender import (
    InterventionRerecommender,
    RerecommendOutcome,
)
from app.services.intervention.goal import (
    Evaluation,
    GoalParams,
    TargetBand,
    evaluate,
)
from app.services.intervention.state_machine import (
    Decision,
    ExternalEvent,
    SessionSnapshot,
    StateMachineParams,
    apply_evaluation,
    apply_event,
    check_deadlines,
)
from app.services.playback_observation.scoring import (
    ScoringParams,
    TensionSample,
    oriented_gain,
    target_level,
)
from app.services.playback_observation.session_state import (
    ActiveSession,
    PlayerObservation,
)


logger = logging.getLogger(__name__)

# The only states an evaluation can advance. Mirrors the guard inside
# ``apply_evaluation``; kept here so a blocked session does not pay for a
# database round trip to be told nothing happened.
_EVALUABLE_STATES = frozenset({"playing", "verifying"})

# The verdicts that judge a track. `selecting` is the placeholder used when a
# switch has no confirmed direction behind it, and saying nothing about the
# outgoing track is more honest than calling it a plateau.
_ATTEMPT_VERDICTS = frozenset(
    {"achieved", "improving", "plateau", "worsening", "unknown"}
)


# How each executor outcome is translated back into the state machine. Keeping
# the mapping in one table means a new outcome cannot quietly fall through to
# "carry on as if the command had worked".
_EVENT_FOR_SWITCH: dict[str, ExternalEvent] = {
    "switched": "candidate_available",
    "queue_empty": "candidate_exhausted",
    "no_device": "device_unavailable",
    "failed": "player_unavailable",
}


@dataclass(frozen=True, slots=True)
class InterventionConfig:
    enabled: bool = False
    default_driver_id: str = "driver_001"
    evaluation_first_sec: float = 90.0
    evaluation_interval_sec: float = 30.0
    max_duration_sec: float = 900.0
    max_attempts: int = 3
    goal: GoalParams = GoalParams()
    machine: StateMachineParams = StateMachineParams()
    scoring: ScoringParams = ScoringParams()


def build_config(settings: Settings | None = None) -> InterventionConfig:
    settings = settings or get_settings()
    return InterventionConfig(
        enabled=settings.intervention_loop_enabled,
        default_driver_id=settings.spotify_default_driver_id,
        evaluation_first_sec=settings.intervention_evaluation_first_sec,
        evaluation_interval_sec=settings.intervention_evaluation_interval_sec,
        max_duration_sec=settings.intervention_max_duration_sec,
        max_attempts=settings.intervention_max_attempts,
        goal=GoalParams(
            evaluation_window_sec=settings.intervention_evaluation_window_sec,
            effect_start_sec=settings.observation_effect_start_sec,
            min_valid_samples=settings.intervention_min_valid_samples,
            min_coverage_ratio=settings.intervention_min_coverage_ratio,
            progress_threshold=settings.intervention_progress_threshold,
            calm_down=TargetBand(
                settings.intervention_calm_down_low,
                settings.intervention_calm_down_high,
            ),
            refresh_up=TargetBand(
                settings.intervention_refresh_up_low,
                settings.intervention_refresh_up_high,
            ),
            rule_version=settings.intervention_target_rule_version,
        ),
        machine=StateMachineParams(
            confirm_evaluations=settings.intervention_confirm_evaluations,
            min_switch_interval_sec=settings.intervention_min_switch_interval_sec,
            max_consecutive_unknown=settings.intervention_max_consecutive_unknown,
            max_verify_rebounds=settings.intervention_max_verify_rebounds,
            suspend_max_sec=settings.intervention_suspend_max_sec,
            target_hold_sec=settings.intervention_target_hold_sec,
            max_attempts=settings.intervention_max_attempts,
            # The Phase A / Phase B switch. Everything downstream reads this
            # one flag to decide whether a decision is recorded or sent.
            shadow=not settings.intervention_execute_enabled,
            observe_takeover=settings.intervention_observe_takeover,
            # Phase C only, and only when the loop can actually act: a refill
            # that never plays anything is not a reason to keep a session open.
            can_refill_candidates=(
                settings.intervention_rerecommend_enabled
                and settings.intervention_execute_enabled
            ),
        ),
        scoring=ScoringParams(
            effect_start_sec=settings.observation_effect_start_sec,
            target_level_calm_down=settings.observation_target_level_calm_down,
            target_level_refresh_up=settings.observation_target_level_refresh_up,
        ),
    )


class InterventionCoordinator:
    def __init__(
        self,
        *,
        repository: InterventionRepository | None = None,
        config: InterventionConfig | None = None,
        executor: InterventionExecutor | None = None,
        rerecommender: InterventionRerecommender | None = None,
    ) -> None:
        self._repo = repository or InterventionRepository()
        self._config = config or build_config()
        # Absent in shadow mode, and absent is what makes shadow safe: there is
        # no object here that could send a command even by mistake.
        self._executor = executor
        # Absent means Phase B: the queue fixed when the intervention opened is
        # the only source of candidates.
        self._rerecommender = rerecommender
        # Serialize takeover with a tick that may be about to send a command.
        self._lock = asyncio.Lock()
        # For reporting and within-tick transitions only. Other instances may
        # replace a session between ticks.
        self._active: InterventionSessionRow | None = None
        # Last device the driver was seen listening on, from the /me/player
        # poll the observer already runs. Phase B targets switches at it.
        self._device_id: str | None = None
        self._evaluations = 0
        self._switches = 0
        self._switch_reasons: dict[str, int] = {}
        self._switches_before_effect_window = 0
        self._advance_conflicts = 0
        # Phase C. Counted per outcome so an acceptance can tell "the
        # re-recommendation ran" from "it timed out and the local queue
        # carried the switch", which look identical from the driver's seat.
        self._rerecommend_results: dict[str, int] = {}

    # ------------------------------------------------------------- TickObserver

    async def on_tick(
        self,
        *,
        now: datetime,
        session: ActiveSession | None,
        samples: list[TensionSample],
        player: PlayerObservation,
    ) -> None:
        if not self._config.enabled:
            return

        async with self._lock:
            await self._tick(now=now, session=session, samples=samples, player=player)

    async def _tick(
        self,
        *,
        now: datetime,
        session: ActiveSession | None,
        samples: list[TensionSample],
        player: PlayerObservation,
    ) -> None:
        driver_id = session.driver_id if session else self._config.default_driver_id
        # A cold start can have a persisted intervention but no Spotify
        # session. Check every driver's deadlines, steering only this player.
        active = None
        for row in await self._repo.list_active():
            observed = session if row.driver_id == driver_id else None
            expired = check_deadlines(
                self._snapshot(row, observed), now=now, params=self._config.machine
            )
            if expired is not None:
                await self._commit(row, expired, now=now, evaluation=None, session=observed)
            elif row.driver_id == driver_id:
                active = row
        if self._active is None or self._active.driver_id != driver_id:
            self._device_id = None
        self._active = active
        if active is None:
            return

        self._observe_device(player)

        snapshot = self._snapshot(active, session)

        blocker = self._player_blocker(player)
        if blocker is not None:
            paused = apply_event(snapshot, blocker, now=now, params=self._config.machine)
            if paused.next_state != active.state:
                await self._commit(active, paused, now=now, evaluation=None, session=session)
                return

        if active.state == "selecting":
            await self._advance_selecting(active, snapshot, session, now=now)
            return

        if session is None:
            return

        if active.state not in _EVALUABLE_STATES:
            # Suspended sessions keep ticking so their deadlines are checked,
            # but evaluating one is pointless: the state machine would reject
            # it and the commit would still bump the version and write an
            # audit row every tick for as long as the block lasts.
            return

        if not self._due_for_evaluation(active, session, now=now):
            return

        evaluation = self._evaluate(active, session, samples, now=now)
        self._evaluations += 1
        decision = apply_evaluation(
            snapshot, evaluation, now=now, params=self._config.machine
        )
        await self._commit(active, decision, now=now, evaluation=evaluation, session=session)

        # A live switch decision lands in `selecting`. Acting on it now rather
        # than next tick matters: the driver would otherwise keep hearing the
        # track the loop has just decided against for another poll interval.
        moved = self._active
        if moved is not None and moved.state == "selecting":
            await self._advance_selecting(
                moved, self._snapshot(moved, session), session, now=now
            )

    # ------------------------------------------------------------------ helpers

    async def _advance_selecting(
        self,
        active: InterventionSessionRow,
        snapshot: SessionSnapshot,
        session: ActiveSession | None,
        *,
        now: datetime,
    ) -> None:
        """Leave ``selecting`` -- by observing playback, or by causing it.

        Shadow mode waits for a track to appear and records that an attempt
        began. Live mode is the only place in the loop that sends a command, so
        every outcome of that command is mapped to a state here rather than
        being handled piecemeal at the call sites.
        """

        observe_only = self._config.machine.shadow or self._executor is None
        already_playing = (
            active.attempt_no == 0
            and session is not None
            and session.is_recommended
            and session.context_id == active.trigger_context_id
        )
        if observe_only or already_playing:
            if session is None:
                return
            remaining = None
            if not observe_only:
                # The cockpit has already acted on /decision. Account for the
                # track in the queue without sending a second Spotify command.
                claimed = await self._repo.claim_next_candidate(
                    intervention_id=active.intervention_id,
                    attempt_no=1,
                    observed_track_id=session.track_id,
                )
                if claimed is not None:
                    remaining = claimed.remaining
            started = apply_event(
                snapshot, "playback_observed", now=now, params=self._config.machine
            )
            await self._commit(
                active, started, now=now, evaluation=None, session=session,
                candidates_remaining=remaining,
            )
            return

        switch_reason = active.pending_direction or "selecting"
        attempt_no = active.attempt_no + 1

        # Phase C: ask for candidates that know what already failed, before
        # claiming one. Bounded and best effort -- whatever it returns, the
        # switch below proceeds.
        refreshed = await self._rerecommend(
            active,
            attempt_no=attempt_no,
            switch_reason=switch_reason,
            # The outgoing track, still playing: the executor stops it as part
            # of the switch below.
            current_track_id=session.track_id if session is not None else None,
            now=now,
        )

        outcome = await self._executor.switch(
            intervention_id=active.intervention_id,
            driver_id=active.driver_id,
            # The per-attempt id only when a re-recommendation actually ran
            # under it. Otherwise the track came from the queue the trigger
            # produced, and `rec-{context_id}` has to keep naming the decide
            # that really chose it.
            context_id=refreshed.context_id or active.trigger_context_id,
            target_effect=active.target_effect,
            attempt_no=attempt_no,
            device_id=self._device_id,
            position_ms=session.max_progress_ms if session is not None else None,
            switch_reason=switch_reason,
        )

        event, remaining = _EVENT_FOR_SWITCH[outcome.result], outcome.remaining
        decision = apply_event(snapshot, event, now=now, params=self._config.machine)
        if outcome.ok:
            self._switches += 1
            self._switch_reasons[switch_reason] = (
                self._switch_reasons.get(switch_reason, 0) + 1
            )
            # A switch before the effect window opens leaves the outgoing
            # track with no gradeable samples, so its outcome is `unknown` by
            # construction. Section 7.1 accepts that for `worsening`, which may
            # pre-empt the minimum interval -- but it has to be counted, or the
            # unknown rate looks like a sensor problem.
            if self._played_for(session, now) < self._config.goal.effect_start_sec:
                self._switches_before_effect_window += 1
        await self._commit(
            active,
            decision,
            now=now,
            evaluation=None,
            session=session,
            candidates_remaining=remaining,
        )

    async def _rerecommend(
        self,
        active: InterventionSessionRow,
        *,
        attempt_no: int,
        switch_reason: str,
        current_track_id: str | None,
        now: datetime,
    ) -> RerecommendOutcome:
        """Try to refresh the queue before this attempt claims from it.

        Runs before the claim, not after: candidates appended afterwards would
        be a batch behind, and the attempt would still play whatever the
        trigger happened to pick minutes ago.

        Every outcome is counted and none of them stops the switch. A loop that
        could only act when the recommender answered in time would be less
        reliable than Phase B, which never asked at all.
        """

        if self._rerecommender is None or not self._rerecommender.enabled:
            return RerecommendOutcome(result="disabled")

        previous = await self._repo.list_attempt_results(active.intervention_id)
        # The outgoing track has not been closed yet -- the executor stops it
        # as part of the switch -- so the verdict driving this switch is added
        # here rather than read back from the database.
        if current_track_id is not None and switch_reason in _ATTEMPT_VERDICTS:
            played = {track_id for track_id, _ in previous}
            if current_track_id not in played:
                previous.append((current_track_id, switch_reason))

        outcome = await self._rerecommender.refresh(
            active,
            attempt_no=attempt_no,
            current_fusion_mean=active.current_fusion_mean,
            previous_results=previous,
            now=now,
        )
        self._rerecommend_results[outcome.result] = (
            self._rerecommend_results.get(outcome.result, 0) + 1
        )
        if outcome.ok:
            logger.info(
                "intervention %s attempt %s re-recommended %s new candidates "
                "under context %s",
                active.intervention_id,
                attempt_no,
                outcome.appended,
                outcome.context_id,
            )
        return outcome

    @staticmethod
    def _played_for(session: ActiveSession | None, now: datetime) -> float:
        if session is None:
            return 0.0
        return (now - session.started_at).total_seconds()

    def _observe_device(self, player: PlayerObservation) -> None:
        """Remember the device the driver is listening on.

        Only ever overwritten with a real id: a tick that could not read the
        player says nothing about which device is right, and forgetting the last
        good one there would leave nothing to target the moment playback is
        readable again.
        """

        if player.device_id:
            self._device_id = player.device_id

    def _player_blocker(self, player: PlayerObservation) -> ExternalEvent | None:
        """Whether the player currently makes acting impossible.

        Only meaningful once the loop executes. In shadow mode nothing is being
        commanded, so a missing device blocks nothing and suspending the session
        over it would report a problem that does not exist -- evaluation runs
        happily off Fusion alone.
        """

        if self._config.machine.shadow:
            return None
        if not player.reachable:
            return "player_unavailable"
        if player.device_available is False or not self._device_id:
            return "device_unavailable"
        return None

    def _snapshot(
        self,
        active: InterventionSessionRow,
        session: ActiveSession | None,
    ) -> SessionSnapshot:
        return SessionSnapshot(
            state=active.state,
            started_at=active.started_at_utc,
            deadline_at=active.deadline_at_utc,
            attempt_no=active.attempt_no,
            max_attempts=active.max_attempts,
            consecutive_unknown=active.consecutive_unknown,
            verify_rebounds=active.verify_rebounds,
            pending_direction=active.pending_direction,
            pending_direction_count=active.pending_direction_count,
            target_entered_at=active.target_entered_at_utc,
            suspended_at=active.suspended_at_utc,
            last_switch_at=active.last_switch_at_utc,
            candidates_remaining=active.candidates_remaining,
            # Phase A keeps takeover off, so a session is never in that mode.
            takeover_active=False,
            has_active_playback=session is not None,
        )

    def _due_for_evaluation(
        self,
        active: InterventionSessionRow,
        session: ActiveSession,
        *,
        now: datetime,
    ) -> bool:
        """Evaluation cadence, measured from playback start.

        The first evaluation waits for ``evaluation_first_sec`` so its window
        sits entirely inside the effect window; ``Settings`` refuses to start
        with a configuration where it would not.
        """

        played_for = (now - session.started_at).total_seconds()
        if played_for < self._config.evaluation_first_sec:
            return False

        last = active.last_evaluated_at_utc
        if last is None:
            return True
        return now - last >= timedelta(seconds=self._config.evaluation_interval_sec)

    def _evaluate(
        self,
        active: InterventionSessionRow,
        session: ActiveSession,
        samples: list[TensionSample],
        *,
        now: datetime,
    ) -> Evaluation:
        now_offset_ms = int((now - session.started_at).total_seconds() * 1000)
        return evaluate(
            samples,
            now_offset_ms=now_offset_ms,
            target_effect=active.target_effect,
            baseline_distance=self._baseline_distance(active),
            previous_distance=active.previous_distance,
            params=self._config.goal,
        )

    def _baseline_distance(self, active: InterventionSessionRow) -> float | None:
        """Distance at the intervention baseline, recomputed from the frozen
        band so it cannot drift if the configured band changes mid-session."""

        if active.baseline_fusion_mean is None:
            return None
        if active.target_low is None or active.target_high is None:
            return None
        band = TargetBand(active.target_low, active.target_high)
        value = active.baseline_fusion_mean
        if value < band.low:
            return band.low - value
        if value > band.high:
            return value - band.high
        return 0.0

    def _oriented_gain_snapshot(
        self,
        active: InterventionSessionRow,
        evaluation: Evaluation,
    ) -> float | None:
        """The same window scored the way ``scoring.py`` would.

        Recorded for side-by-side comparison only. It is never delivered and
        never influences a decision -- see the design document section 6.3. The
        point of keeping it is that operations will otherwise have no way to
        see *why* an ``achieved`` session can carry a ``neutral`` gain.
        """

        if evaluation.window_mean is None or active.baseline_fusion_mean is None:
            return None
        target = target_level(active.target_effect, self._config.scoring)
        if target is None:
            return None
        return oriented_gain(
            baseline_mean=active.baseline_fusion_mean,
            effect_mean=evaluation.window_mean,
            target=target,
        )

    async def _commit(
        self,
        active: InterventionSessionRow,
        decision: Decision,
        *,
        now: datetime,
        evaluation: Evaluation | None,
        session: ActiveSession | None,
        candidates_remaining: int | None = None,
    ) -> bool:
        update = SessionUpdate(
            state=decision.next_state,
            attempt_no=decision.attempt_no,
            consecutive_unknown=decision.consecutive_unknown,
            verify_rebounds=decision.verify_rebounds,
            pending_direction=decision.pending_direction,
            pending_direction_count=decision.pending_direction_count,
            target_entered_at_utc=decision.target_entered_at,
            suspended_at_utc=decision.suspended_at,
            last_switch_at_utc=decision.last_switch_at,
            last_evaluated_at_utc=now if evaluation is not None else None,
            current_fusion_mean=evaluation.window_mean if evaluation else None,
            current_distance=evaluation.current_distance if evaluation else None,
            # Only a usable evaluation may move the reference forward. An
            # `unknown` window must not become the baseline the next window is
            # compared against, or a sensor dropout would silently redefine
            # what counts as progress.
            previous_distance=(
                evaluation.current_distance
                if evaluation is not None and evaluation.result != "unknown"
                else None
            ),
            candidates_remaining=(
                active.candidates_remaining
                if candidates_remaining is None
                else candidates_remaining
            ),
            end_reason=decision.end_reason,
            completed_at_utc=now if decision.is_terminal else None,
            last_device_id=self._device_id if active is self._active else None,
        )

        try:
            version = await self._repo.advance(
                intervention_id=active.intervention_id,
                expected_version=active.version,
                update=update,
            )
        except Exception as exc:
            # advance is not best-effort on purpose. Drop the cached row so the
            # next tick re-reads rather than advancing from a stale view.
            logger.warning("intervention advance failed for %s: %s", active.intervention_id, exc)
            self._invalidate(active)
            return False

        if version is None:
            # Another writer won. Re-read rather than retry: the decision was
            # computed from a view that no longer holds.
            self._advance_conflicts += 1
            self._invalidate(active)
            return False

        await self._audit(active, decision, now=now, evaluation=evaluation, session=session)

        if decision.is_terminal:
            logger.info(
                "intervention %s ended state=%s reason=%s",
                active.intervention_id,
                decision.next_state,
                decision.end_reason,
            )
            self._invalidate(active)
            return True

        self._active = self._apply(active, decision, update, version=version)
        return True

    def _invalidate(self, row: InterventionSessionRow) -> None:
        if self._active and self._active.intervention_id == row.intervention_id:
            self._active = None

    async def resolve_for_trigger(
        self,
        driver_id: str,
        *,
        now: datetime,
        manual: bool,
    ) -> InterventionSessionRow | None:
        """Return any session still blocking this trigger after expiry or takeover."""
        async with self._lock:
            active = await self._repo.load_active(driver_id)
            if active is None:
                if self._active and self._active.driver_id == driver_id:
                    self._active = None
                return None
            snapshot = self._snapshot(active, None)
            decision = check_deadlines(snapshot, now=now, params=self._config.machine)
            if decision is None:
                if not manual:
                    return active
                decision = apply_event(
                    snapshot, "manual_request", now=now, params=self._config.machine
                )
            if await self._commit(active, decision, now=now, evaluation=None, session=None):
                return None
            # A concurrent writer may have ended or replaced the session.
            return await self._repo.load_active(driver_id)

    async def _audit(
        self,
        active: InterventionSessionRow,
        decision: Decision,
        *,
        now: datetime,
        evaluation: Evaluation | None,
        session: ActiveSession | None,
    ) -> None:
        # The event type records whether this evaluation could have acted.
        # Phase D needs that distinction to separate observed-only data from
        # data collected while the loop was steering, and reading it back out
        # of the JSON payload would be a worse way to ask the same question.
        if evaluation is None:
            event_type = "transition"
        elif self._config.machine.shadow:
            event_type = "shadow_evaluation"
        else:
            event_type = "evaluation"

        await self._repo.append_transition(
            TransitionRow(
                intervention_id=active.intervention_id,
                event_type=event_type,
                from_state=active.state,
                to_state=decision.next_state,
                occurred_at_utc=now,
                reason=decision.reason,
                # In shadow mode this is the whole product: what Phase B would
                # have done at this moment.
                suggested_action=decision.action,
                evaluation_result=evaluation.result if evaluation else None,
                current_distance=evaluation.current_distance if evaluation else None,
                recent_progress=evaluation.recent_progress if evaluation else None,
                overall_progress=evaluation.overall_progress if evaluation else None,
                oriented_gain_snapshot=(
                    self._oriented_gain_snapshot(active, evaluation) if evaluation else None
                ),
                fusion_window=self._window_payload(evaluation, decision),
                attempt_no=decision.attempt_no,
                play_session_id=session.play_session_id if session else None,
            )
        )

    @staticmethod
    def _window_payload(
        evaluation: Evaluation | None,
        decision: Decision,
    ) -> dict[str, object]:
        payload: dict[str, object] = {
            "suppressed_by_shadow": decision.suppressed_by_shadow,
        }
        if evaluation is None:
            return payload
        payload.update(
            {
                "window_start_ms": evaluation.window_start_ms,
                "window_end_ms": evaluation.window_end_ms,
                "window_mean": evaluation.window_mean,
                "window_n": evaluation.window_n,
                "window_total": evaluation.window_total,
                "coverage_ratio": evaluation.coverage_ratio,
                "in_target_band": evaluation.in_target_band,
                "unknown_reason": evaluation.unknown_reason,
                "rule_version": evaluation.rule_version,
            }
        )
        return payload

    @staticmethod
    def _apply(
        active: InterventionSessionRow,
        decision: Decision,
        update: SessionUpdate,
        *,
        version: int,
    ) -> InterventionSessionRow:
        """Mirror the accepted write onto the cached row.

        Uses the same COALESCE semantics as the SQL, so the cache and the row
        cannot disagree about a tick that carried no measurement.
        """

        return replace(
            active,
            state=decision.next_state,
            version=version,
            attempt_no=decision.attempt_no,
            consecutive_unknown=decision.consecutive_unknown,
            verify_rebounds=decision.verify_rebounds,
            pending_direction=decision.pending_direction,
            pending_direction_count=decision.pending_direction_count,
            target_entered_at_utc=decision.target_entered_at,
            suspended_at_utc=decision.suspended_at,
            last_switch_at_utc=decision.last_switch_at,
            last_evaluated_at_utc=(
                update.last_evaluated_at_utc or active.last_evaluated_at_utc
            ),
            current_fusion_mean=(
                update.current_fusion_mean
                if update.current_fusion_mean is not None
                else active.current_fusion_mean
            ),
            current_distance=(
                update.current_distance
                if update.current_distance is not None
                else active.current_distance
            ),
            previous_distance=(
                update.previous_distance
                if update.previous_distance is not None
                else active.previous_distance
            ),
            candidates_remaining=update.candidates_remaining,
            end_reason=decision.end_reason,
        )

    # ------------------------------------------------------------------- public

    @property
    def enabled(self) -> bool:
        return self._config.enabled

    @property
    def shadow(self) -> bool:
        return self._config.machine.shadow

    def status(self) -> dict[str, object]:
        active = self._active
        return {
            "enabled": self._config.enabled,
            "shadow": self._config.machine.shadow,
            "evaluations": self._evaluations,
            "switches": self._switches,
            "switch_reasons": dict(self._switch_reasons),
            "switches_before_effect_window": self._switches_before_effect_window,
            "advance_conflicts": self._advance_conflicts,
            # Phase C. "appended" against "timeout"/"failed"/"empty" is the
            # only way to tell a re-recommended switch from one the local
            # queue carried; from the driver's seat they look identical.
            "rerecommend_enabled": (
                self._rerecommender is not None and self._rerecommender.enabled
            ),
            "rerecommend_results": dict(self._rerecommend_results),
            "active_intervention": (
                {
                    "intervention_id": str(active.intervention_id),
                    "driver_id": active.driver_id,
                    "state": active.state,
                    "attempt_no": active.attempt_no,
                    "target_effect": active.target_effect,
                    "current_distance": active.current_distance,
                    "consecutive_unknown": active.consecutive_unknown,
                    "verify_rebounds": active.verify_rebounds,
                    "deadline_at_utc": active.deadline_at_utc.isoformat().replace(
                        "+00:00", "Z"
                    ),
                    "last_device_id": self._device_id,
                }
                if active is not None
                else None
            ),
        }


# --------------------------------------------------------------------------
# Process-wide handle, so the read-only endpoints can reach the running loop
# without threading it through FastAPI dependencies. Mirrors the pattern the
# playback observation service already uses.
# --------------------------------------------------------------------------

_coordinator: InterventionCoordinator | None = None


def get_coordinator() -> InterventionCoordinator | None:
    return _coordinator


def set_coordinator(coordinator: InterventionCoordinator | None) -> None:
    global _coordinator
    _coordinator = coordinator
