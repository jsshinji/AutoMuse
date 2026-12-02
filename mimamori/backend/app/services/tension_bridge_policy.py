from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timedelta
from typing import Literal
from uuid import UUID

from app.integrations.tension_config import TensionTriggerPolicy
from app.schemas.tension_models import TensionDriverState


ActionableReason = Literal[
    "actionable",
    "not_realtime",
    "status_not_valid",
    "not_live",
    "not_running",
    "fusion_invalid",
    "fusion_missing",
    "snapshot_stale",
]
ObservationReason = ActionableReason | Literal[
    "startup_baseline",
    "new_session_baseline",
    "duplicate",
    "out_of_order",
]


@dataclass(frozen=True)
class ActionableResult:
    actionable: bool
    reason: ActionableReason


@dataclass
class TensionBridgeState:
    has_baseline: bool = False
    last_session_id: UUID | None = None
    last_seen_sequence: int | None = None
    last_emitted_sequence: int | None = None
    last_emitted_at: datetime | None = None
    last_emitted_fusion_level: int | None = None
    last_triggered_sequence: int | None = None
    last_triggered_at: datetime | None = None
    last_triggered_fusion_level: int | None = None
    was_high_stress: bool = False
    consecutive_high_samples: int = 0
    consecutive_recovery_samples: int = 0
    pending_trigger_reason: Literal["entered_high", "escalated"] | None = None
    pending_trigger_level: int | None = None
    last_high_fusion_level: int | None = None


@dataclass(frozen=True)
class TensionObservationResult:
    should_process: bool
    reason: ObservationReason
    session_changed: bool = False


TriggerReason = Literal[
    "not_eligible",
    "trigger_not_configured",
    "startup_high_suppressed",
    "awaiting_high_confirmation",
    "below_entry",
    "hysteresis_hold",
    "entered_high",
    "cooldown",
    "escalated",
    "recovered",
    "high_steady",
]


@dataclass(frozen=True)
class TensionTriggerResult:
    should_emit: bool
    reason: TriggerReason
    fusion_level: int | None


def is_actionable(
    state: TensionDriverState,
    *,
    max_acceptable_age_sec: float,
) -> ActionableResult:
    if max_acceptable_age_sec <= 0:
        raise ValueError("max_acceptable_age_sec must be greater than zero")

    if state.mode != "realtime":
        return ActionableResult(False, "not_realtime")
    if state.measurement_status != "valid":
        return ActionableResult(False, "status_not_valid")
    if not state.is_live:
        return ActionableResult(False, "not_live")
    if not state.running:
        return ActionableResult(False, "not_running")
    if not state.quality.fusion.valid:
        return ActionableResult(False, "fusion_invalid")
    if state.measurement.fusion.level is None:
        return ActionableResult(False, "fusion_missing")

    age_sec = state.freshness.age_sec
    if age_sec is None:
        return ActionableResult(False, "snapshot_stale")

    allowed_age_sec = min(
        float(state.freshness.stale_after_sec),
        float(max_acceptable_age_sec),
    )
    if float(age_sec) > allowed_age_sec:
        return ActionableResult(False, "snapshot_stale")

    return ActionableResult(True, "actionable")


class TensionSnapshotTracker:
    """Tracks snapshot identity without performing trigger or Decision logic."""

    def __init__(self, state: TensionBridgeState | None = None) -> None:
        self.state = state or TensionBridgeState()

    def observe(
        self,
        snapshot: TensionDriverState,
        actionable: ActionableResult,
    ) -> TensionObservationResult:
        bridge_state = self.state

        if not bridge_state.has_baseline:
            bridge_state.has_baseline = True
            bridge_state.last_session_id = snapshot.session_id
            bridge_state.last_seen_sequence = snapshot.sequence
            return TensionObservationResult(False, "startup_baseline")

        if snapshot.session_id != bridge_state.last_session_id:
            bridge_state.last_session_id = snapshot.session_id
            bridge_state.last_seen_sequence = snapshot.sequence
            bridge_state.last_emitted_sequence = None
            bridge_state.last_emitted_at = None
            bridge_state.last_emitted_fusion_level = None
            bridge_state.last_triggered_sequence = None
            bridge_state.last_triggered_at = None
            bridge_state.last_triggered_fusion_level = None
            bridge_state.was_high_stress = False
            bridge_state.consecutive_high_samples = 0
            bridge_state.consecutive_recovery_samples = 0
            bridge_state.pending_trigger_reason = None
            bridge_state.pending_trigger_level = None
            bridge_state.last_high_fusion_level = None
            return TensionObservationResult(
                False,
                "new_session_baseline",
                session_changed=True,
            )

        previous_sequence = bridge_state.last_seen_sequence
        if previous_sequence is not None:
            if snapshot.sequence == previous_sequence:
                return TensionObservationResult(False, "duplicate")
            if snapshot.sequence < previous_sequence:
                return TensionObservationResult(False, "out_of_order")

        bridge_state.last_seen_sequence = snapshot.sequence
        if not actionable.actionable:
            return TensionObservationResult(False, actionable.reason)
        return TensionObservationResult(True, "actionable")


class TensionTriggerEvaluator:
    def __init__(
        self,
        *,
        policy: TensionTriggerPolicy,
        state: TensionBridgeState,
    ) -> None:
        self._policy = policy
        self._state = state

    def evaluate(
        self,
        *,
        snapshot: TensionDriverState,
        actionable: ActionableResult,
        observation: TensionObservationResult,
        now: datetime,
    ) -> TensionTriggerResult:
        level = snapshot.measurement.fusion.level
        enter_level = self._policy.enter_fusion_level
        exit_level = self._policy.exit_fusion_level

        if enter_level is None or exit_level is None:
            self._reset_confirmation()
            return TensionTriggerResult(False, "trigger_not_configured", level)

        baseline = observation.reason in {
            "startup_baseline",
            "new_session_baseline",
        }
        if baseline:
            return self._handle_baseline(
                level=level,
                actionable=actionable,
                enter_level=enter_level,
            )

        if not observation.should_process or not actionable.actionable or level is None:
            if observation.reason not in {"duplicate", "out_of_order"}:
                self._reset_confirmation()
            return TensionTriggerResult(False, "not_eligible", level)

        if level >= enter_level:
            return self._handle_high(
                level=level,
                sequence=snapshot.sequence,
                now=now,
            )

        if level <= exit_level:
            return self._handle_recovery(level)

        self._reset_confirmation()
        return TensionTriggerResult(False, "hysteresis_hold", level)

    def commit_attempt(
        self,
        *,
        snapshot: TensionDriverState,
        trigger: TensionTriggerResult,
        attempted_at: datetime,
        delivered: bool,
    ) -> None:
        if not trigger.should_emit or trigger.fusion_level is None:
            raise ValueError("only an emitted trigger can be committed")

        state = self._state
        state.last_triggered_sequence = snapshot.sequence
        state.last_triggered_at = attempted_at
        state.last_triggered_fusion_level = trigger.fusion_level
        state.pending_trigger_reason = None
        state.pending_trigger_level = None

        if delivered:
            state.last_emitted_sequence = snapshot.sequence
            state.last_emitted_at = attempted_at
            state.last_emitted_fusion_level = trigger.fusion_level

    def _handle_baseline(
        self,
        *,
        level: int | None,
        actionable: ActionableResult,
        enter_level: int,
    ) -> TensionTriggerResult:
        self._reset_confirmation()
        if not actionable.actionable or level is None:
            self._state.was_high_stress = False
            return TensionTriggerResult(False, "not_eligible", level)

        if level < enter_level:
            self._state.was_high_stress = False
            return TensionTriggerResult(False, "below_entry", level)

        if not self._policy.emit_on_startup_high:
            self._state.was_high_stress = True
            self._state.last_high_fusion_level = level
            return TensionTriggerResult(False, "startup_high_suppressed", level)

        self._state.was_high_stress = False
        self._state.consecutive_high_samples = 1
        self._state.last_high_fusion_level = level
        if self._policy.consecutive_samples > 1:
            return TensionTriggerResult(False, "awaiting_high_confirmation", level)
        self._state.was_high_stress = True
        self._set_pending("entered_high", level)
        return TensionTriggerResult(True, "entered_high", level)

    def _handle_high(
        self,
        *,
        level: int,
        sequence: int,
        now: datetime,
    ) -> TensionTriggerResult:
        state = self._state
        state.consecutive_recovery_samples = 0
        previous_high_level = state.last_high_fusion_level
        state.last_high_fusion_level = max(previous_high_level or level, level)

        if state.pending_trigger_reason is not None:
            pending_level = state.pending_trigger_level or level
            if state.pending_trigger_reason == "escalated" and level < pending_level:
                state.pending_trigger_reason = None
                state.pending_trigger_level = None
                return TensionTriggerResult(False, "high_steady", level)

            state.pending_trigger_level = level
            if self._cooldown_elapsed(now):
                return TensionTriggerResult(
                    True,
                    state.pending_trigger_reason,
                    level,
                )
            return TensionTriggerResult(False, "cooldown", level)

        if not state.was_high_stress:
            state.consecutive_high_samples += 1
            if state.consecutive_high_samples < self._policy.consecutive_samples:
                return TensionTriggerResult(False, "awaiting_high_confirmation", level)

            state.consecutive_high_samples = 0
            state.was_high_stress = True
            if not self._cooldown_elapsed(now):
                self._set_pending("entered_high", level)
                return TensionTriggerResult(False, "cooldown", level)
            self._set_pending("entered_high", level)
            return TensionTriggerResult(True, "entered_high", level)

        state.consecutive_high_samples = 0
        if (
            self._policy.emit_on_escalation
            and previous_high_level is not None
            and level > previous_high_level
            and state.last_triggered_sequence != sequence
        ):
            self._set_pending("escalated", level)
            if self._cooldown_elapsed(now):
                return TensionTriggerResult(True, "escalated", level)
            return TensionTriggerResult(False, "cooldown", level)

        return TensionTriggerResult(False, "high_steady", level)

    def _handle_recovery(self, level: int) -> TensionTriggerResult:
        state = self._state
        state.consecutive_high_samples = 0
        state.consecutive_recovery_samples += 1

        if state.consecutive_recovery_samples >= self._policy.consecutive_samples:
            was_high_stress = state.was_high_stress
            state.was_high_stress = False
            state.consecutive_recovery_samples = 0
            state.pending_trigger_reason = None
            state.pending_trigger_level = None
            state.last_high_fusion_level = None
            if was_high_stress:
                return TensionTriggerResult(False, "recovered", level)
        return TensionTriggerResult(False, "below_entry", level)

    def _cooldown_elapsed(self, now: datetime) -> bool:
        last_triggered_at = self._state.last_triggered_at
        if last_triggered_at is None:
            return True
        return now - last_triggered_at >= timedelta(seconds=self._policy.cooldown_sec)

    def _set_pending(
        self,
        reason: Literal["entered_high", "escalated"],
        level: int,
    ) -> None:
        self._state.pending_trigger_reason = reason
        self._state.pending_trigger_level = level

    def _reset_confirmation(self) -> None:
        self._state.consecutive_high_samples = 0
        self._state.consecutive_recovery_samples = 0
