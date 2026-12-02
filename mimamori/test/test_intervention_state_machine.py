"""State machine unit tests (intervention loop, Phase A / A3).

Organised to mirror section 7 of the design document, plus the shadow-vs-live
difference that Phase B will flip.
"""

from __future__ import annotations

from dataclasses import replace
from datetime import UTC, datetime, timedelta

import pytest

from app.services.intervention.goal import Evaluation
from app.services.intervention.state_machine import (
    ACTIVE_STATES,
    TERMINAL_STATES,
    Decision,
    SessionSnapshot,
    StateMachineParams,
    apply_evaluation,
    apply_event,
    check_deadlines,
)


T0 = datetime(2026, 9, 1, 12, 0, 0, tzinfo=UTC)
DEADLINE = T0 + timedelta(seconds=900)


def params(**overrides: object) -> StateMachineParams:
    base: dict[str, object] = {
        "confirm_evaluations": 2,
        "min_switch_interval_sec": 60.0,
        "max_consecutive_unknown": 4,
        "max_verify_rebounds": 2,
        "suspend_max_sec": 180.0,
        "target_hold_sec": 30.0,
        "max_attempts": 3,
        "release_margin": 0.5,
        "shadow": True,
    }
    base.update(overrides)
    return StateMachineParams(**base)  # type: ignore[arg-type]


def session(**overrides: object) -> SessionSnapshot:
    base: dict[str, object] = {
        "state": "playing",
        "started_at": T0,
        "deadline_at": DEADLINE,
        "attempt_no": 1,
        "max_attempts": 3,
        "candidates_remaining": 2,
    }
    base.update(overrides)
    return SessionSnapshot(**base)  # type: ignore[arg-type]


def evaluation(result: str, **overrides: object) -> Evaluation:
    base: dict[str, object] = {
        "result": result,
        "window_mean": 4.0,
        "window_n": 6,
        "window_total": 6,
        "coverage_ratio": 1.0,
        "current_distance": 2.0,
        "recent_progress": 0.0,
        "overall_progress": 0.0,
        "in_target_band": result == "achieved",
        "unknown_reason": None,
        "window_start_ms": 60_000,
        "window_end_ms": 90_000,
    }
    base.update(overrides)
    return Evaluation(**base)  # type: ignore[arg-type]


def confirm(
    snapshot: SessionSnapshot,
    result: str,
    *,
    now: datetime,
    p: StateMachineParams,
    times: int = 2,
) -> Decision:
    """Feed the same direction until it is confirmed, returning the last
    decision."""

    decision: Decision | None = None
    for _ in range(times):
        decision = apply_evaluation(snapshot, evaluation(result), now=now, params=p)
        snapshot = _advance(snapshot, decision)
    assert decision is not None
    return decision


def _advance(snapshot: SessionSnapshot, decision: Decision) -> SessionSnapshot:
    """Apply a decision the way the coordinator would."""

    return SessionSnapshot(
        state=decision.next_state,
        started_at=snapshot.started_at,
        deadline_at=snapshot.deadline_at,
        attempt_no=decision.attempt_no,
        max_attempts=snapshot.max_attempts,
        consecutive_unknown=decision.consecutive_unknown,
        verify_rebounds=decision.verify_rebounds,
        pending_direction=decision.pending_direction,
        pending_direction_count=decision.pending_direction_count,
        target_entered_at=decision.target_entered_at,
        suspended_at=decision.suspended_at,
        last_switch_at=decision.last_switch_at,
        candidates_remaining=snapshot.candidates_remaining,
        takeover_active=decision.takeover_active,
        has_active_playback=snapshot.has_active_playback,
    )


# --------------------------------------------------------------------------
# Vocabulary
# --------------------------------------------------------------------------


def test_active_and_terminal_states_are_disjoint_and_complete() -> None:
    assert ACTIVE_STATES & TERMINAL_STATES == frozenset()
    assert "evaluating" in ACTIVE_STATES
    assert {"completed", "cancelled", "abandoned", "handoff", "failed"} == TERMINAL_STATES


# --------------------------------------------------------------------------
# Deadlines
# --------------------------------------------------------------------------


class TestDeadlines:
    def test_no_deadline_reached(self) -> None:
        assert check_deadlines(session(), now=T0 + timedelta(seconds=100), params=params()) is None

    def test_max_duration_goes_to_handoff(self) -> None:
        decision = check_deadlines(session(), now=DEADLINE, params=params())
        assert decision is not None
        assert decision.next_state == "handoff"
        assert decision.end_reason == "max_duration_reached"
        assert decision.is_terminal is True

    def test_suspend_timeout_goes_to_abandoned(self) -> None:
        snapshot = session(state="suspended", suspended_at=T0)
        decision = check_deadlines(snapshot, now=T0 + timedelta(seconds=180), params=params())
        assert decision is not None
        assert decision.next_state == "abandoned"
        assert decision.end_reason == "suspend_timeout"

    def test_suspend_below_the_timeout_stays(self) -> None:
        snapshot = session(state="suspended", suspended_at=T0)
        assert check_deadlines(snapshot, now=T0 + timedelta(seconds=179), params=params()) is None

    def test_terminal_sessions_are_left_alone(self) -> None:
        snapshot = session(state="completed")
        assert check_deadlines(snapshot, now=DEADLINE + timedelta(hours=1), params=params()) is None

    def test_suspend_timeout_wins_over_max_duration(self) -> None:
        """Both apply; the more specific reason is the useful one to record."""

        snapshot = session(state="suspended", suspended_at=T0)
        decision = check_deadlines(snapshot, now=DEADLINE, params=params())
        assert decision is not None
        assert decision.next_state == "abandoned"


# --------------------------------------------------------------------------
# External events
# --------------------------------------------------------------------------


class TestExternalEvents:
    @pytest.mark.parametrize("event", ["user_cancel", "trip_end"])
    def test_user_events_cancel(self, event: str) -> None:
        decision = apply_event(session(), event, now=T0, params=params())  # type: ignore[arg-type]
        assert decision.next_state == "cancelled"
        assert decision.action == "stop_auto"

    def test_manual_request_cancels_so_a_fresh_session_can_open(self) -> None:
        decision = apply_event(session(), "manual_request", now=T0, params=params())
        assert decision.next_state == "cancelled"
        assert decision.end_reason == "user_manual_request"

    @pytest.mark.parametrize(
        "event",
        [
            "unsafe_scene",
            "autoplay_blocked",
            "device_unavailable",
            "player_unavailable",
            "recommender_unavailable",
        ],
    )
    def test_blockers_suspend_and_stamp_the_time(self, event: str) -> None:
        decision = apply_event(session(), event, now=T0, params=params())  # type: ignore[arg-type]
        assert decision.next_state == "suspended"
        assert decision.suspended_at == T0
        assert decision.reason == event

    def test_a_repeated_blocker_does_not_restart_the_suspend_clock(self) -> None:
        """Otherwise a persistent blocker would never reach the timeout."""

        snapshot = session(state="suspended", suspended_at=T0)
        later = T0 + timedelta(seconds=60)
        decision = apply_event(snapshot, "unsafe_scene", now=later, params=params())
        assert decision.suspended_at == T0

    def test_recovery_resumes_playback_when_a_track_is_running(self) -> None:
        snapshot = session(state="suspended", suspended_at=T0, has_active_playback=True)
        decision = apply_event(snapshot, "recovered", now=T0, params=params())
        assert decision.next_state == "playing"
        assert decision.suspended_at is None

    def test_recovery_selects_a_track_when_none_is_running(self) -> None:
        snapshot = session(state="suspended", suspended_at=T0, has_active_playback=False)
        decision = apply_event(snapshot, "recovered", now=T0, params=params())
        assert decision.next_state == "selecting"

    def test_recovery_outside_suspended_is_ignored(self) -> None:
        decision = apply_event(session(state="playing"), "recovered", now=T0, params=params())
        assert decision.next_state == "playing"
        assert decision.reason == "recover_ignored"

    def test_candidate_available_starts_an_attempt(self) -> None:
        snapshot = session(state="selecting", attempt_no=1)
        decision = apply_event(snapshot, "candidate_available", now=T0, params=params())
        assert decision.next_state == "playing"
        assert decision.action == "start_playback"
        assert decision.attempt_no == 2
        assert decision.last_switch_at == T0

    def test_candidate_exhausted_hands_off(self) -> None:
        decision = apply_event(session(), "candidate_exhausted", now=T0, params=params())
        assert decision.next_state == "handoff"
        assert decision.end_reason == "candidate_exhausted"

    def test_events_on_a_terminal_session_change_nothing(self) -> None:
        decision = apply_event(session(state="completed"), "user_cancel", now=T0, params=params())
        assert decision.next_state == "completed"
        assert decision.reason == "already_terminal"


class TestTakeover:
    def test_manual_play_cancels_when_takeover_is_off(self) -> None:
        decision = apply_event(session(), "user_manual_play", now=T0, params=params())
        assert decision.next_state == "cancelled"
        assert decision.end_reason == "user_manual_play"
        assert decision.takeover_active is False

    def test_manual_play_takes_over_when_enabled(self) -> None:
        decision = apply_event(
            session(), "user_manual_play", now=T0, params=params(observe_takeover=True)
        )
        assert decision.next_state == "playing"
        assert decision.takeover_active is True

    def test_takeover_never_switches_away_from_the_driver_choice(self) -> None:
        p = params(observe_takeover=True, shadow=False)
        snapshot = session(takeover_active=True, last_switch_at=None)
        decision = confirm(snapshot, "plateau", now=T0 + timedelta(seconds=200), p=p)
        assert decision.next_state == "playing"
        assert decision.action == "none"
        assert decision.reason.startswith("takeover_no_switch")

    def test_takeover_still_completes_on_achievement(self) -> None:
        p = params(observe_takeover=True, shadow=False)
        snapshot = session(takeover_active=True)
        decision = apply_evaluation(snapshot, evaluation("achieved"), now=T0, params=p)
        assert decision.next_state == "verifying"


# --------------------------------------------------------------------------
# unknown
# --------------------------------------------------------------------------


class TestUnknown:
    def test_unknown_holds_the_state_and_counts(self) -> None:
        decision = apply_evaluation(
            session(), evaluation("unknown", unknown_reason="low_coverage"), now=T0, params=params()
        )
        assert decision.next_state == "playing"
        assert decision.consecutive_unknown == 1
        assert decision.reason == "unknown:low_coverage"

    def test_unknown_never_consumes_the_attempt_budget(self) -> None:
        decision = apply_evaluation(
            session(attempt_no=1), evaluation("unknown"), now=T0, params=params()
        )
        assert decision.attempt_no == 1

    def test_unknown_does_not_clear_a_pending_direction(self) -> None:
        """Intermittent dropout must not be able to postpone a switch forever."""

        snapshot = session(pending_direction="plateau", pending_direction_count=1)
        decision = apply_evaluation(snapshot, evaluation("unknown"), now=T0, params=params())
        assert decision.pending_direction == "plateau"
        assert decision.pending_direction_count == 1

    def test_the_streak_suspends_the_session(self) -> None:
        snapshot = session(consecutive_unknown=3)
        decision = apply_evaluation(snapshot, evaluation("unknown"), now=T0, params=params())
        assert decision.next_state == "suspended"
        assert decision.suspended_at == T0
        assert decision.consecutive_unknown == 4

    def test_a_usable_reading_clears_the_streak(self) -> None:
        snapshot = session(consecutive_unknown=3)
        decision = apply_evaluation(
            snapshot, evaluation("improving", recent_progress=1.0), now=T0, params=params()
        )
        assert decision.consecutive_unknown == 0
        assert decision.next_state == "playing"

    def test_unknown_in_verifying_does_not_complete_the_session(self) -> None:
        snapshot = session(state="verifying", target_entered_at=T0)
        decision = apply_evaluation(
            snapshot, evaluation("unknown"), now=T0 + timedelta(seconds=60), params=params()
        )
        assert decision.next_state == "verifying"
        assert decision.verify_rebounds == 0


# --------------------------------------------------------------------------
# Directions
# --------------------------------------------------------------------------


class TestDirections:
    def test_improving_keeps_the_track_and_clears_pending(self) -> None:
        snapshot = session(pending_direction="plateau", pending_direction_count=1)
        decision = apply_evaluation(
            snapshot, evaluation("improving", recent_progress=1.0), now=T0, params=params()
        )
        assert decision.next_state == "playing"
        assert decision.action == "none"
        assert decision.pending_direction is None

    def test_one_plateau_is_not_enough(self) -> None:
        decision = apply_evaluation(session(), evaluation("plateau"), now=T0, params=params())
        assert decision.action == "none"
        assert decision.reason == "awaiting_confirmation:plateau"
        assert decision.pending_direction_count == 1

    def test_a_changed_direction_restarts_the_count(self) -> None:
        snapshot = session(pending_direction="plateau", pending_direction_count=1)
        decision = apply_evaluation(snapshot, evaluation("worsening"), now=T0, params=params())
        assert decision.pending_direction == "worsening"
        assert decision.pending_direction_count == 1

    def test_two_plateaus_suggest_a_switch(self) -> None:
        late = T0 + timedelta(seconds=200)
        decision = confirm(session(last_switch_at=T0), "plateau", now=late, p=params())
        assert decision.action == "switch_track"

    def test_plateau_respects_the_minimum_switch_interval(self) -> None:
        soon = T0 + timedelta(seconds=30)
        decision = confirm(session(last_switch_at=T0), "plateau", now=soon, p=params())
        assert decision.action == "none"
        assert decision.reason == "switch_interval_not_elapsed"

    def test_the_confirmation_count_survives_the_interval_block(self) -> None:
        """Otherwise the countdown restarts every time the interval blocks it
        and a plateau could never lead to a switch."""

        soon = T0 + timedelta(seconds=30)
        decision = confirm(session(last_switch_at=T0), "plateau", now=soon, p=params())
        assert decision.pending_direction_count >= 2

    def test_worsening_pre_empts_the_minimum_switch_interval(self) -> None:
        soon = T0 + timedelta(seconds=30)
        decision = confirm(session(last_switch_at=T0), "worsening", now=soon, p=params())
        assert decision.action == "switch_track"


# --------------------------------------------------------------------------
# Target band, hold and rebound
# --------------------------------------------------------------------------


class TestVerifying:
    def test_entering_the_band_starts_verification(self) -> None:
        decision = apply_evaluation(
            session(), evaluation("achieved", current_distance=0.0), now=T0, params=params()
        )
        assert decision.next_state == "verifying"
        assert decision.target_entered_at == T0

    def test_holding_short_of_the_hold_time_stays_in_verifying(self) -> None:
        snapshot = session(state="verifying", target_entered_at=T0)
        decision = apply_evaluation(
            snapshot,
            evaluation("achieved", current_distance=0.0),
            now=T0 + timedelta(seconds=29),
            params=params(),
        )
        assert decision.next_state == "verifying"

    def test_holding_past_the_hold_time_completes(self) -> None:
        snapshot = session(state="verifying", target_entered_at=T0)
        decision = apply_evaluation(
            snapshot,
            evaluation("achieved", current_distance=0.0),
            now=T0 + timedelta(seconds=30),
            params=params(),
        )
        assert decision.next_state == "completed"
        assert decision.end_reason == "target_achieved"

    def test_a_single_point_cannot_complete_a_session(self) -> None:
        """Entering the band and completing are never the same evaluation."""

        decision = apply_evaluation(
            session(), evaluation("achieved", current_distance=0.0), now=T0, params=params()
        )
        assert decision.next_state != "completed"

    def test_a_near_miss_is_absorbed_by_hysteresis(self) -> None:
        snapshot = session(state="verifying", target_entered_at=T0)
        decision = apply_evaluation(
            snapshot,
            evaluation("plateau", current_distance=0.4),
            now=T0 + timedelta(seconds=10),
            params=params(),
        )
        assert decision.next_state == "verifying"
        assert decision.verify_rebounds == 0
        assert decision.target_entered_at == T0

    def test_a_real_rebound_returns_to_playing(self) -> None:
        snapshot = session(state="verifying", target_entered_at=T0)
        decision = apply_evaluation(
            snapshot,
            evaluation("worsening", current_distance=1.5),
            now=T0 + timedelta(seconds=10),
            params=params(),
        )
        assert decision.next_state == "playing"
        assert decision.verify_rebounds == 1
        assert decision.target_entered_at is None

    def test_too_many_rebounds_give_up_on_the_track(self) -> None:
        snapshot = session(state="verifying", target_entered_at=T0, verify_rebounds=2)
        decision = apply_evaluation(
            snapshot,
            evaluation("worsening", current_distance=1.5),
            now=T0 + timedelta(seconds=10),
            params=params(shadow=False),
        )
        assert decision.next_state == "selecting"
        assert decision.action == "switch_track"


# --------------------------------------------------------------------------
# Shadow vs live
# --------------------------------------------------------------------------


class TestShadowMode:
    def test_shadow_records_a_switch_without_taking_it(self) -> None:
        late = T0 + timedelta(seconds=200)
        decision = confirm(session(attempt_no=1, last_switch_at=T0), "plateau", now=late, p=params())

        assert decision.action == "switch_track"
        assert decision.suppressed_by_shadow is True
        assert decision.next_state == "playing"
        assert decision.attempt_no == 1

    def test_live_takes_the_switch(self) -> None:
        late = T0 + timedelta(seconds=200)
        decision = confirm(
            session(attempt_no=1, last_switch_at=T0), "plateau", now=late, p=params(shadow=False)
        )

        assert decision.action == "switch_track"
        assert decision.suppressed_by_shadow is False
        assert decision.next_state == "selecting"
        assert decision.pending_direction == "plateau"

    def test_live_keeps_the_reason_until_the_next_candidate_starts(self) -> None:
        late = T0 + timedelta(seconds=200)
        selecting = confirm(
            session(attempt_no=1, last_switch_at=T0),
            "worsening",
            now=late,
            p=params(shadow=False),
        )

        started = apply_event(
            replace(
                session(),
                state=selecting.next_state,
                pending_direction=selecting.pending_direction,
                pending_direction_count=selecting.pending_direction_count,
            ),
            "candidate_available",
            now=late,
            params=params(shadow=False),
        )

        assert selecting.pending_direction == "worsening"
        assert started.pending_direction is None
        assert started.pending_direction_count == 0

    def test_shadow_clears_the_pending_direction_like_a_real_switch_would(self) -> None:
        late = T0 + timedelta(seconds=200)
        decision = confirm(session(last_switch_at=T0), "plateau", now=late, p=params())
        assert decision.pending_direction is None
        assert decision.pending_direction_count == 0

    def test_shadow_never_reaches_handoff_through_the_attempt_budget(self) -> None:
        """The Phase A blind spot, asserted so it is a known property rather
        than a surprise: shadow running cannot exercise budget exhaustion."""

        late = T0 + timedelta(seconds=200)
        decision = confirm(
            session(attempt_no=3, max_attempts=3, candidates_remaining=0, last_switch_at=T0),
            "plateau",
            now=late,
            p=params(),
        )
        assert decision.next_state == "playing"
        assert decision.is_terminal is False

    def test_live_reaches_handoff_when_the_budget_is_spent(self) -> None:
        late = T0 + timedelta(seconds=200)
        decision = confirm(
            session(attempt_no=3, max_attempts=3, last_switch_at=T0),
            "plateau",
            now=late,
            p=params(shadow=False),
        )
        assert decision.next_state == "handoff"
        assert decision.end_reason == "attempt_budget_exhausted"

    def test_live_reaches_handoff_when_candidates_run_out(self) -> None:
        late = T0 + timedelta(seconds=200)
        decision = confirm(
            session(attempt_no=1, candidates_remaining=0, last_switch_at=T0),
            "plateau",
            now=late,
            p=params(shadow=False),
        )
        assert decision.next_state == "handoff"
        assert decision.end_reason == "candidate_exhausted"


# --------------------------------------------------------------------------
# Guards
# --------------------------------------------------------------------------


class TestGuards:
    @pytest.mark.parametrize("state", ["idle", "selecting", "suspended", "completed", "handoff"])
    def test_evaluations_outside_playing_or_verifying_are_ignored(self, state: str) -> None:
        decision = apply_evaluation(
            session(state=state), evaluation("plateau"), now=T0, params=params()
        )
        assert decision.next_state == state
        assert decision.action == "none"
        assert decision.reason.startswith("evaluation_ignored_in_")

    def test_counters_are_carried_when_a_branch_does_not_touch_them(self) -> None:
        snapshot = session(verify_rebounds=1, consecutive_unknown=0, attempt_no=2)
        decision = apply_evaluation(
            snapshot, evaluation("improving", recent_progress=1.0), now=T0, params=params()
        )
        assert decision.verify_rebounds == 1
        assert decision.attempt_no == 2


class TestRefillableQueue:
    """Phase C: an empty queue is only terminal when nothing can refill it."""

    def test_an_empty_queue_still_ends_a_session_that_cannot_refill(self) -> None:
        p = params(shadow=False, can_refill_candidates=False)
        decision = confirm(
            session(attempt_no=1, candidates_remaining=0, last_switch_at=None),
            "plateau",
            now=T0 + timedelta(seconds=200),
            p=p,
        )
        assert decision.next_state == "handoff"
        assert decision.end_reason == "candidate_exhausted"

    def test_an_empty_queue_reaches_selecting_when_it_can_be_refilled(self) -> None:
        # Handing off here would end the intervention before the one thing
        # that could continue it -- the re-recommendation -- had run. The
        # decision moves to the switch, where queue_empty still ends it.
        p = params(shadow=False, can_refill_candidates=True)
        decision = confirm(
            session(attempt_no=1, candidates_remaining=0, last_switch_at=None),
            "plateau",
            now=T0 + timedelta(seconds=200),
            p=p,
        )
        assert decision.next_state == "selecting"
        assert decision.end_reason is None

    def test_the_attempt_budget_still_ends_a_refillable_session(self) -> None:
        # Refilling the queue must not turn three attempts into unlimited ones.
        p = params(shadow=False, can_refill_candidates=True)
        decision = confirm(
            session(
                attempt_no=3,
                max_attempts=3,
                candidates_remaining=5,
                last_switch_at=None,
            ),
            "plateau",
            now=T0 + timedelta(seconds=200),
            p=p,
        )
        assert decision.next_state == "handoff"
        assert decision.end_reason == "attempt_budget_exhausted"
