"""Intervention loop state machine. Pure logic, no IO, no commands.

Phase A of the continuous intervention loop
(design section 7). This
module decides *what should happen*; it never makes it happen. The coordinator
persists the decision and, from Phase B on, executes the action.

Four things worth knowing before changing anything here:

* **``shadow`` is the Phase A / Phase B switch.** In shadow mode a decision to
  switch tracks is recorded but not taken, so the session stays in ``playing``
  and ``attempt_no`` never advances. That difference is confined to one branch
  precisely so Phase B is a flag flip rather than a rewrite. It also means
  shadow running can never exercise the multi-attempt half of this machine --
  that is what the replay harness is for.

* **``evaluating`` is transient and never persisted.** The design document
  lists it as a state, and it is kept in the vocabulary so the two match, but
  a session is only ever *in* it for the duration of one call. Persisting it
  would double every audit row for no information.

* **``unknown`` is not evidence.** It never consumes the attempt budget, never
  counts as a rebound, and never resets a pending direction. Its only power is
  the consecutive-unknown counter, which eventually suspends the session so a
  dead sensor cannot burn the whole duration budget in ``playing``.

* **Leaving the target band uses hysteresis.** A window mean a hair outside the
  band is not a rebound; only ``release_margin`` past it is. Without that a
  driver sitting on the boundary oscillates between ``verifying`` and
  ``playing`` on sensor noise alone.
"""

from __future__ import annotations

from dataclasses import dataclass, replace
from datetime import datetime, timedelta
from typing import Literal

from app.services.intervention.goal import Evaluation


State = Literal[
    "idle",
    "selecting",
    "playing",
    "evaluating",
    "verifying",
    "suspended",
    "completed",
    "cancelled",
    "abandoned",
    "handoff",
    "failed",
]

ACTIVE_STATES: frozenset[str] = frozenset(
    {"idle", "selecting", "playing", "evaluating", "verifying", "suspended"}
)
TERMINAL_STATES: frozenset[str] = frozenset(
    {"completed", "cancelled", "abandoned", "handoff", "failed"}
)

SuggestedAction = Literal[
    "none",
    "start_playback",
    "switch_track",
    "stop_auto",
    "handoff",
]

ExternalEvent = Literal[
    "candidate_available",
    "playback_observed",
    "candidate_exhausted",
    "recommender_unavailable",
    "device_unavailable",
    "player_unavailable",
    "unsafe_scene",
    "autoplay_blocked",
    "recovered",
    "user_cancel",
    "trip_end",
    "manual_request",
    "user_manual_play",
]

# Blockers that pause rather than end a session. Each maps to `suspended`, and
# the reason is kept so the audit can tell a dead sensor from a lost device.
SUSPENDING_EVENTS: frozenset[str] = frozenset(
    {
        "recommender_unavailable",
        "device_unavailable",
        "player_unavailable",
        "unsafe_scene",
        "autoplay_blocked",
    }
)


@dataclass(frozen=True, slots=True)
class StateMachineParams:
    confirm_evaluations: int = 2
    min_switch_interval_sec: float = 60.0
    max_consecutive_unknown: int = 4
    max_verify_rebounds: int = 2
    suspend_max_sec: float = 180.0
    target_hold_sec: float = 30.0
    max_attempts: int = 3
    # How far outside the band counts as a rebound rather than boundary noise.
    release_margin: float = 0.5
    # False switches this machine from Phase A (record only) to Phase B (act).
    shadow: bool = True
    # D8. Phase A keeps this off; a user-picked track then cancels the session.
    observe_takeover: bool = False
    # Phase C. With a re-recommendation on the switch path the queue is no
    # longer fixed, so an empty one at evaluation time is not the end of the
    # session -- the refill has not been tried yet. The decision moves to the
    # switch itself, where `queue_empty` still maps to `candidate_exhausted`.
    # The attempt budget is untouched by this: it still bounds the session.
    can_refill_candidates: bool = False


@dataclass(frozen=True, slots=True)
class SessionSnapshot:
    """Everything the machine needs about a session, as persisted."""

    state: str
    started_at: datetime
    deadline_at: datetime
    attempt_no: int = 0
    max_attempts: int = 3
    consecutive_unknown: int = 0
    verify_rebounds: int = 0
    pending_direction: str | None = None
    pending_direction_count: int = 0
    target_entered_at: datetime | None = None
    suspended_at: datetime | None = None
    last_switch_at: datetime | None = None
    candidates_remaining: int = 0
    takeover_active: bool = False
    has_active_playback: bool = False


@dataclass(frozen=True, slots=True)
class Decision:
    """The new session state, plus the action the coordinator should consider.

    Counters are absolute values rather than deltas: the coordinator writes
    them straight through, so there is no arithmetic left to get wrong at the
    persistence layer.
    """

    next_state: str
    action: SuggestedAction
    reason: str
    attempt_no: int
    consecutive_unknown: int
    verify_rebounds: int
    pending_direction: str | None
    pending_direction_count: int
    target_entered_at: datetime | None
    suspended_at: datetime | None
    last_switch_at: datetime | None
    takeover_active: bool
    end_reason: str | None = None
    # True when the action was suppressed because the machine is in shadow
    # mode. The audit needs to distinguish "did nothing" from "would have
    # switched but this is a dry run".
    suppressed_by_shadow: bool = False

    @property
    def is_terminal(self) -> bool:
        return self.next_state in TERMINAL_STATES


def _carry(snapshot: SessionSnapshot, **overrides: object) -> dict[str, object]:
    """Start from the snapshot's counters so each branch only states what it
    changes. Forgetting to carry a counter is the classic bug in this shape of
    code, so the default is always "unchanged"."""

    base: dict[str, object] = {
        "attempt_no": snapshot.attempt_no,
        "consecutive_unknown": snapshot.consecutive_unknown,
        "verify_rebounds": snapshot.verify_rebounds,
        "pending_direction": snapshot.pending_direction,
        "pending_direction_count": snapshot.pending_direction_count,
        "target_entered_at": snapshot.target_entered_at,
        "suspended_at": snapshot.suspended_at,
        "last_switch_at": snapshot.last_switch_at,
        "takeover_active": snapshot.takeover_active,
    }
    base.update(overrides)
    return base


def _decide(
    snapshot: SessionSnapshot,
    *,
    next_state: str,
    action: SuggestedAction = "none",
    reason: str,
    end_reason: str | None = None,
    suppressed_by_shadow: bool = False,
    **overrides: object,
) -> Decision:
    return Decision(
        next_state=next_state,
        action=action,
        reason=reason,
        end_reason=end_reason,
        suppressed_by_shadow=suppressed_by_shadow,
        **_carry(snapshot, **overrides),  # type: ignore[arg-type]
    )


# ---------------------------------------------------------------------------
# Deadlines
# ---------------------------------------------------------------------------


def check_deadlines(
    snapshot: SessionSnapshot,
    *,
    now: datetime,
    params: StateMachineParams,
) -> Decision | None:
    """Time-based exits, or None when none applies.

    Must be evaluated on every tick, including ticks with no usable samples.
    A session whose sensor died would otherwise sit in ``playing`` forever,
    since the evaluation path that normally advances it never runs.
    """

    if snapshot.state in TERMINAL_STATES:
        return None

    if snapshot.state == "suspended" and snapshot.suspended_at is not None:
        suspended_for = now - snapshot.suspended_at
        if suspended_for >= timedelta(seconds=params.suspend_max_sec):
            return _decide(
                snapshot,
                next_state="abandoned",
                reason="suspend_timeout",
                end_reason="suspend_timeout",
            )

    if now >= snapshot.deadline_at:
        return _decide(
            snapshot,
            next_state="handoff",
            action="handoff",
            reason="max_duration_reached",
            end_reason="max_duration_reached",
        )

    return None


# ---------------------------------------------------------------------------
# External events
# ---------------------------------------------------------------------------


def apply_event(
    snapshot: SessionSnapshot,
    event: ExternalEvent,
    *,
    now: datetime,
    params: StateMachineParams,
) -> Decision:
    """Safety, user and dependency events. These outrank any goal progress."""

    if snapshot.state in TERMINAL_STATES:
        return _decide(snapshot, next_state=snapshot.state, reason="already_terminal")

    if event in {"user_cancel", "trip_end"}:
        return _decide(
            snapshot,
            next_state="cancelled",
            action="stop_auto",
            reason=event,
            end_reason=event,
        )

    if event == "manual_request":
        # The driver explicitly asked for music. That is a fresh start, not a
        # takeover: the caller ends this session and opens a new one.
        return _decide(
            snapshot,
            next_state="cancelled",
            action="stop_auto",
            reason="manual_request",
            end_reason="user_manual_request",
        )

    if event == "user_manual_play":
        if not params.observe_takeover:
            return _decide(
                snapshot,
                next_state="cancelled",
                action="stop_auto",
                reason="user_manual_play",
                end_reason="user_manual_play",
            )
        # D8 takeover: keep observing the driver's own choice, but stop
        # steering. Switching away from a track the driver just picked would
        # directly contradict the intent that got us here.
        return _decide(
            snapshot,
            next_state="playing",
            reason="takeover_started",
            takeover_active=True,
            pending_direction=None,
            pending_direction_count=0,
            target_entered_at=None,
        )

    if event in SUSPENDING_EVENTS:
        if snapshot.state == "suspended":
            return _decide(snapshot, next_state="suspended", reason=f"still_{event}")
        return _decide(
            snapshot,
            next_state="suspended",
            action="stop_auto",
            reason=event,
            suspended_at=now,
        )

    if event == "candidate_exhausted":
        return _decide(
            snapshot,
            next_state="handoff",
            action="handoff",
            reason="candidate_exhausted",
            end_reason="candidate_exhausted",
        )

    if event in {"candidate_available", "playback_observed"}:
        # Two ways into the same transition. `candidate_available` is the loop
        # choosing a track and asking for it to be played; `playback_observed`
        # is Phase A noticing that a recommended track is already playing,
        # where asking for playback would be nonsense. The bookkeeping is
        # identical -- a new attempt has begun either way.
        if snapshot.state != "selecting":
            return _decide(snapshot, next_state=snapshot.state, reason=f"{event}_ignored")
        return _decide(
            snapshot,
            next_state="playing",
            action="start_playback" if event == "candidate_available" else "none",
            reason=event,
            attempt_no=snapshot.attempt_no + 1,
            last_switch_at=now,
            consecutive_unknown=0,
            pending_direction=None,
            pending_direction_count=0,
            target_entered_at=None,
        )

    if event == "recovered":
        if snapshot.state != "suspended":
            return _decide(snapshot, next_state=snapshot.state, reason="recover_ignored")
        resumed = "playing" if snapshot.has_active_playback else "selecting"
        return _decide(
            snapshot,
            next_state=resumed,
            reason="recovered",
            suspended_at=None,
            consecutive_unknown=0,
        )

    return _decide(snapshot, next_state=snapshot.state, reason=f"unhandled_{event}")


# ---------------------------------------------------------------------------
# Evaluation path
# ---------------------------------------------------------------------------


def apply_evaluation(
    snapshot: SessionSnapshot,
    evaluation: Evaluation,
    *,
    now: datetime,
    params: StateMachineParams,
) -> Decision:
    """Advance the session on one real-time judgement.

    Only meaningful from ``playing`` or ``verifying``. Anything else means the
    coordinator evaluated when it should not have, and the snapshot is
    returned unchanged rather than silently taking a transition.
    """

    if snapshot.state not in {"playing", "verifying"}:
        return _decide(
            snapshot,
            next_state=snapshot.state,
            reason=f"evaluation_ignored_in_{snapshot.state}",
        )

    if evaluation.result == "unknown":
        return _on_unknown(snapshot, evaluation, now=now, params=params)

    # Any usable reading clears the unknown streak.
    cleared = replace(snapshot, consecutive_unknown=0)

    if snapshot.state == "verifying":
        return _in_verifying(cleared, evaluation, now=now, params=params)

    if evaluation.result == "achieved":
        return _decide(
            cleared,
            next_state="verifying",
            reason="entered_target_band",
            consecutive_unknown=0,
            target_entered_at=now,
            pending_direction=None,
            pending_direction_count=0,
        )

    return _on_direction(cleared, evaluation, now=now, params=params)


def _on_unknown(
    snapshot: SessionSnapshot,
    evaluation: Evaluation,
    *,
    now: datetime,
    params: StateMachineParams,
) -> Decision:
    streak = snapshot.consecutive_unknown + 1

    if streak >= params.max_consecutive_unknown:
        return _decide(
            snapshot,
            next_state="suspended",
            action="stop_auto",
            reason=f"unknown_streak:{evaluation.unknown_reason or 'unspecified'}",
            consecutive_unknown=streak,
            suspended_at=now,
        )

    # Stay put. Note the pending direction is deliberately *not* reset: an
    # unreadable window is not evidence against a trend, and clearing it would
    # let intermittent sensor dropout postpone a switch indefinitely.
    return _decide(
        snapshot,
        next_state=snapshot.state,
        reason=f"unknown:{evaluation.unknown_reason or 'unspecified'}",
        consecutive_unknown=streak,
    )


def _in_verifying(
    snapshot: SessionSnapshot,
    evaluation: Evaluation,
    *,
    now: datetime,
    params: StateMachineParams,
) -> Decision:
    if evaluation.result == "achieved":
        entered = snapshot.target_entered_at or now
        if now - entered >= timedelta(seconds=params.target_hold_sec):
            return _decide(
                snapshot,
                next_state="completed",
                reason="target_held",
                end_reason="target_achieved",
                consecutive_unknown=0,
                target_entered_at=entered,
            )
        return _decide(
            snapshot,
            next_state="verifying",
            reason="holding_target",
            consecutive_unknown=0,
            target_entered_at=entered,
        )

    distance = evaluation.current_distance or 0.0
    if distance <= params.release_margin:
        # Just outside the band. Hysteresis: not a rebound, keep verifying and
        # do not restart the hold clock.
        return _decide(
            snapshot,
            next_state="verifying",
            reason="within_release_margin",
            consecutive_unknown=0,
        )

    rebounds = snapshot.verify_rebounds + 1
    if rebounds > params.max_verify_rebounds:
        return _switch_or_handoff(
            snapshot,
            now=now,
            params=params,
            reason="verify_rebound_limit",
            switch_reason="verify_rebound",
            verify_rebounds=rebounds,
        )

    return _decide(
        snapshot,
        next_state="playing",
        reason="target_rebound",
        consecutive_unknown=0,
        verify_rebounds=rebounds,
        target_entered_at=None,
    )


def _on_direction(
    snapshot: SessionSnapshot,
    evaluation: Evaluation,
    *,
    now: datetime,
    params: StateMachineParams,
) -> Decision:
    if evaluation.result == "improving":
        return _decide(
            snapshot,
            next_state="playing",
            reason="improving",
            consecutive_unknown=0,
            pending_direction=None,
            pending_direction_count=0,
        )

    direction = evaluation.result  # plateau | worsening
    if snapshot.pending_direction == direction:
        count = snapshot.pending_direction_count + 1
    else:
        count = 1

    if count < params.confirm_evaluations:
        return _decide(
            snapshot,
            next_state="playing",
            reason=f"awaiting_confirmation:{direction}",
            consecutive_unknown=0,
            pending_direction=direction,
            pending_direction_count=count,
        )

    if snapshot.takeover_active:
        # The driver picked this track. Observe it, never switch away from it.
        return _decide(
            snapshot,
            next_state="playing",
            reason=f"takeover_no_switch:{direction}",
            consecutive_unknown=0,
            pending_direction=direction,
            pending_direction_count=count,
        )

    # Worsening may pre-empt the minimum switch interval; a plateau may not.
    if direction == "plateau" and not _switch_interval_elapsed(snapshot, now=now, params=params):
        return _decide(
            snapshot,
            next_state="playing",
            reason="switch_interval_not_elapsed",
            consecutive_unknown=0,
            pending_direction=direction,
            pending_direction_count=count,
        )

    return _switch_or_handoff(
        snapshot,
        now=now,
        params=params,
        reason=f"confirmed:{direction}",
        switch_reason=direction,
        pending_direction=direction,
        pending_direction_count=count,
    )


def _switch_interval_elapsed(
    snapshot: SessionSnapshot,
    *,
    now: datetime,
    params: StateMachineParams,
) -> bool:
    if snapshot.last_switch_at is None:
        return True
    return now - snapshot.last_switch_at >= timedelta(seconds=params.min_switch_interval_sec)


def _switch_or_handoff(
    snapshot: SessionSnapshot,
    *,
    now: datetime,
    params: StateMachineParams,
    reason: str,
    switch_reason: str,
    **overrides: object,
) -> Decision:
    """Move to the next candidate, or give up on music entirely.

    In shadow mode the switch is reported but not taken, so the session stays
    on the current track and the attempt budget is untouched. Its pending
    direction is cleared so the next suggestion needs fresh confirmation.

    Live mode carries ``switch_reason`` through the transient ``selecting``
    state. The coordinator needs that persisted value when it closes the
    outgoing playback session; ``candidate_available`` clears it as soon as
    the next attempt starts.
    """

    budget_spent = snapshot.attempt_no >= snapshot.max_attempts
    # An empty queue only ends the session when nothing can refill it. With
    # Phase C's re-recommendation on the switch path, handing off here would
    # end the intervention before the one thing that could continue it ran.
    no_candidates = snapshot.candidates_remaining <= 0 and not params.can_refill_candidates

    if not params.shadow and (budget_spent or no_candidates):
        end_reason = "attempt_budget_exhausted" if budget_spent else "candidate_exhausted"
        return _decide(
            snapshot,
            next_state="handoff",
            action="handoff",
            reason=f"{reason}:{end_reason}",
            end_reason=end_reason,
            **overrides,
        )

    if params.shadow:
        return _decide(
            snapshot,
            next_state="playing",
            action="switch_track",
            reason=f"shadow_would_switch:{switch_reason}",
            suppressed_by_shadow=True,
            **{
                **overrides,
                "pending_direction": None,
                "pending_direction_count": 0,
                "target_entered_at": None,
            },
        )

    return _decide(
        snapshot,
        next_state="selecting",
        action="switch_track",
        reason=f"{reason}:policy_switch",
        **{
            **overrides,
            "pending_direction": switch_reason,
            "target_entered_at": None,
        },
    )
