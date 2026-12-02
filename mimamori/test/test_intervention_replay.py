"""Replay harness acceptance run (intervention loop, Phase A / A9).

This is the evidence for the PoC gate in section 16.5 of the design document,
and it is the only place Phase A exercises the multi-attempt half of the state
machine: shadow mode never switches tracks, so ``attempt_no`` never advances in
a real run.
"""

from __future__ import annotations

import pytest

from app.services.intervention.state_machine import TERMINAL_STATES
from tools.intervention_replay import Replay, ReplayResult, build_scenarios, run_all


@pytest.fixture(scope="module")
def results() -> list[ReplayResult]:
    # 7 repeats over 8 scenarios = 56, clearing the gate's fifty.
    return run_all(repeats=7)


def by_name(results: list[ReplayResult]) -> dict[str, ReplayResult]:
    return {result.name: result for result in results}


# --------------------------------------------------------------------------
# The acceptance gate
# --------------------------------------------------------------------------


def test_at_least_fifty_interventions_are_replayed(results: list[ReplayResult]) -> None:
    assert len(results) >= 50


def test_every_intervention_reaches_a_terminal_state(results: list[ReplayResult]) -> None:
    stuck = [r.name for r in results if not r.reached_terminal]
    assert stuck == []


def test_no_intervention_runs_past_its_duration_budget(results: list[ReplayResult]) -> None:
    # 900s at a 5s poll is 180 ticks; the loop allows a few more to land the
    # deadline transition itself.
    assert max(r.ticks for r in results) <= 184


def test_every_terminal_state_is_covered(results: list[ReplayResult]) -> None:
    """A gate that only ever produced `completed` would prove very little."""

    reached = {r.terminal_state for r in results}
    assert reached <= TERMINAL_STATES
    assert {"completed", "cancelled", "abandoned", "handoff"} <= reached


def test_the_replay_is_deterministic() -> None:
    """Repeats are identical by design, so a failure names one shape rather
    than being lost in noise."""

    first = [(r.name, r.terminal_state, r.attempts) for r in run_all(repeats=1)]
    second = [(r.name, r.terminal_state, r.attempts) for r in run_all(repeats=1)]
    assert first == second


# --------------------------------------------------------------------------
# The paths shadow mode cannot reach
# --------------------------------------------------------------------------


def test_plateau_switches_through_the_queue_and_hands_off(
    results: list[ReplayResult],
) -> None:
    """The headline blind spot: three attempts, two policy switches, then
    handoff. A real shadow run can produce none of this."""

    result = by_name(results)["plateau_switches_to_handoff"]

    assert result.terminal_state == "handoff"
    assert result.end_reason == "attempt_budget_exhausted"
    assert result.attempts == 3
    switches = [t for t in result.transitions if t[3] == "switch_track"]
    assert len(switches) == 2


def test_worsening_also_exhausts_the_budget(results: list[ReplayResult]) -> None:
    result = by_name(results)["worsening"]
    assert result.terminal_state == "handoff"
    assert result.attempts == 3


def test_selecting_is_re_entered_between_attempts(results: list[ReplayResult]) -> None:
    result = by_name(results)["plateau_switches_to_handoff"]
    entries = [t for t in result.transitions if t[1] == "selecting"]
    assert len(entries) == 2


# --------------------------------------------------------------------------
# The ordinary paths
# --------------------------------------------------------------------------


def test_a_steady_arrival_completes_on_the_first_track(results: list[ReplayResult]) -> None:
    result = by_name(results)["achieved_steady"]
    assert result.terminal_state == "completed"
    assert result.end_reason == "target_achieved"
    assert result.attempts == 1


def test_a_rebound_returns_to_playing_and_still_completes(
    results: list[ReplayResult],
) -> None:
    result = by_name(results)["achieved_after_rebound"]
    reasons = [t[2] for t in result.transitions]

    assert "target_rebound" in reasons
    assert result.terminal_state == "completed"
    # A rebound is not a failure of the track, so no attempt was spent.
    assert result.attempts == 1


def test_a_dead_sensor_suspends_and_then_abandons(results: list[ReplayResult]) -> None:
    result = by_name(results)["unknown_suspends"]
    reasons = [t[2] for t in result.transitions]

    assert any(reason.startswith("unknown_streak") for reason in reasons)
    assert result.terminal_state == "abandoned"
    assert result.end_reason == "suspend_timeout"


def test_a_blocked_session_recovers_and_can_still_succeed(
    results: list[ReplayResult],
) -> None:
    result = by_name(results)["suspend_then_recover"]
    reasons = [t[2] for t in result.transitions]

    assert "unsafe_scene" in reasons
    assert "recovered" in reasons
    assert result.terminal_state == "completed"


# --------------------------------------------------------------------------
# D8 takeover
# --------------------------------------------------------------------------


def test_takeover_disabled_cancels_the_session(results: list[ReplayResult]) -> None:
    result = by_name(results)["user_takeover_cancels"]
    assert result.terminal_state == "cancelled"
    assert result.end_reason == "user_manual_play"


def test_takeover_enabled_keeps_observing_but_stops_switching(
    results: list[ReplayResult],
) -> None:
    """D8's core guarantee: once the driver picks a track, the loop watches but
    never switches away from it."""

    result = by_name(results)["user_takeover_observes"]
    after_takeover = _transitions_after(result, "takeover_started")

    assert after_takeover, "the takeover never happened"
    assert all(action != "switch_track" for _, _, _, action in after_takeover)
    assert any(reason.startswith("takeover_no_switch") for _, _, reason, _ in after_takeover)
    # It kept evaluating rather than idling.
    assert result.evaluations > 10
    # With no improvement and no steering left, time is the only way out.
    assert result.terminal_state == "handoff"
    assert result.end_reason == "max_duration_reached"


def _transitions_after(
    result: ReplayResult,
    marker: str,
) -> list[tuple[str, str, str, str | None]]:
    reasons = [t[2] for t in result.transitions]
    if marker not in reasons:
        return []
    return result.transitions[reasons.index(marker) + 1 :]


# --------------------------------------------------------------------------
# Scenario library health
# --------------------------------------------------------------------------


def test_every_scenario_has_a_distinct_name() -> None:
    names = [scenario.name for scenario in build_scenarios()]
    assert len(names) == len(set(names))


@pytest.mark.parametrize("scenario", build_scenarios(), ids=lambda s: s.name)
def test_each_scenario_terminates_on_its_own(scenario) -> None:
    assert Replay(scenario).run().reached_terminal
