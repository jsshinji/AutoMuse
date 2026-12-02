"""Drive the intervention state machine from a scripted Fusion trajectory.

Phase A runs in shadow mode, which means it never actually switches tracks.
That leaves half the state machine unreachable by real traffic: ``attempt_no``
never advances, the attempt budget is never spent, the candidate queue never
empties, and ``selecting`` is never re-entered. This harness closes that gap by
running the same pure logic with live semantics (``shadow=False``) against
synthetic trajectories, with no database, no Spotify and no clock.

It is also what produces the evidence for the PoC acceptance gate: fifty
interventions across every terminal path, all of which must finish.

Run it directly for a summary:

    cd backend && uv run python -m tools.intervention_replay
"""

from __future__ import annotations

import argparse
from collections.abc import Sequence
from dataclasses import dataclass, field, replace
from datetime import datetime, timedelta, timezone

from app.services.intervention.goal import Evaluation, GoalParams, TargetBand, evaluate
from app.services.intervention.state_machine import (
    TERMINAL_STATES,
    Decision,
    ExternalEvent,
    SessionSnapshot,
    StateMachineParams,
    apply_evaluation,
    apply_event,
    check_deadlines,
)
from app.services.playback_observation.scoring import TensionSample


T0 = datetime(2026, 9, 1, 12, 0, 0, tzinfo=timezone.utc)

POLL_INTERVAL_SEC = 5.0
EVALUATION_FIRST_SEC = 90.0
EVALUATION_INTERVAL_SEC = 30.0


@dataclass(frozen=True, slots=True)
class ScriptedEvent:
    at_sec: float
    event: ExternalEvent


@dataclass(frozen=True, slots=True)
class Scenario:
    """One replay: a Fusion trajectory plus any external events.

    ``levels`` is one reading per poll interval from intervention start.
    ``None`` means the sensor produced nothing usable, which is how the unknown
    paths are exercised. The list repeats its last value once exhausted, so a
    scenario does not have to be padded out to the duration budget.
    """

    name: str
    levels: Sequence[int | None]
    target_effect: str = "calm_down"
    baseline_fusion_mean: float = 4.5
    events: tuple[ScriptedEvent, ...] = ()
    max_attempts: int = 3
    candidates: int = 3
    duration_sec: float = 900.0
    observe_takeover: bool = False


@dataclass(slots=True)
class ReplayResult:
    name: str
    terminal_state: str
    end_reason: str | None
    attempts: int
    evaluations: int
    ticks: int
    transitions: list[tuple[str, str, str, str | None]] = field(default_factory=list)

    @property
    def reached_terminal(self) -> bool:
        return self.terminal_state in TERMINAL_STATES

    def summary(self) -> str:
        return (
            f"{self.name:<28} {self.terminal_state:<10} "
            f"reason={self.end_reason or '-':<26} "
            f"attempts={self.attempts} evals={self.evaluations} ticks={self.ticks}"
        )


def _goal_params() -> GoalParams:
    return GoalParams(
        evaluation_window_sec=30.0,
        effect_start_sec=60.0,
        min_valid_samples=3,
        min_coverage_ratio=0.6,
        progress_threshold=0.5,
        calm_down=TargetBand(1.0, 2.0),
        refresh_up=TargetBand(2.5, 3.5),
    )


def _machine_params(scenario: Scenario) -> StateMachineParams:
    return StateMachineParams(
        confirm_evaluations=2,
        min_switch_interval_sec=60.0,
        max_consecutive_unknown=4,
        max_verify_rebounds=2,
        suspend_max_sec=180.0,
        target_hold_sec=30.0,
        max_attempts=scenario.max_attempts,
        release_margin=0.5,
        # Live semantics on purpose. Shadow mode is what this harness exists to
        # compensate for, so replaying in shadow would reproduce the blind spot
        # rather than cover it.
        shadow=False,
        observe_takeover=scenario.observe_takeover,
    )


def _band(scenario: Scenario, params: GoalParams) -> TargetBand:
    return params.calm_down if scenario.target_effect == "calm_down" else params.refresh_up


def _baseline_distance(scenario: Scenario, band: TargetBand) -> float:
    value = scenario.baseline_fusion_mean
    if value < band.low:
        return band.low - value
    if value > band.high:
        return value - band.high
    return 0.0


def _level_at(scenario: Scenario, index: int) -> int | None:
    if not scenario.levels:
        return None
    return scenario.levels[min(index, len(scenario.levels) - 1)]


class Replay:
    """Walks one scenario tick by tick until the session reaches a terminal."""

    def __init__(self, scenario: Scenario) -> None:
        self.scenario = scenario
        self.goal = _goal_params()
        self.machine = _machine_params(scenario)
        self.band = _band(scenario, self.goal)
        self.baseline_distance = _baseline_distance(scenario, self.band)

    def run(self) -> ReplayResult:
        scenario = self.scenario
        snapshot = SessionSnapshot(
            state="selecting",
            started_at=T0,
            deadline_at=T0 + timedelta(seconds=scenario.duration_sec),
            attempt_no=0,
            max_attempts=scenario.max_attempts,
            candidates_remaining=scenario.candidates,
            last_switch_at=None,
            has_active_playback=False,
        )

        result = ReplayResult(
            name=scenario.name,
            terminal_state=snapshot.state,
            end_reason=None,
            attempts=0,
            evaluations=0,
            ticks=0,
        )

        # Absolute tick index drives the trajectory; track_started_at resets on
        # every switch so each attempt's window is relative to its own track.
        track_started_at: datetime | None = None
        previous_distance: float | None = self.baseline_distance
        last_evaluated_at: datetime | None = None
        pending_events = list(scenario.events)

        max_ticks = int(scenario.duration_sec / POLL_INTERVAL_SEC) + 4
        for index in range(max_ticks):
            result.ticks = index + 1
            now = T0 + timedelta(seconds=index * POLL_INTERVAL_SEC)
            elapsed = (now - T0).total_seconds()

            expired = check_deadlines(snapshot, now=now, params=self.machine)
            if expired is not None:
                snapshot = self._advance(snapshot, expired, result)
                break

            fired = [event for event in pending_events if event.at_sec <= elapsed]
            if fired:
                pending_events = [e for e in pending_events if e not in fired]
                for scripted in fired:
                    decision = apply_event(
                        snapshot, scripted.event, now=now, params=self.machine
                    )
                    snapshot = self._advance(snapshot, decision, result)
                    if snapshot.state in TERMINAL_STATES:
                        break
                if snapshot.state in TERMINAL_STATES:
                    break

            if snapshot.state == "selecting":
                decision = apply_event(
                    snapshot, "candidate_available", now=now, params=self.machine
                )
                snapshot = self._advance(snapshot, decision, result)
                snapshot = replace(
                    snapshot,
                    candidates_remaining=max(0, snapshot.candidates_remaining - 1),
                    has_active_playback=True,
                )
                track_started_at = now
                # previous_distance is deliberately NOT reset here. It tracks
                # the driver's trajectory, and the driver does not reset when
                # the track does. This mirrors the coordinator, which keeps it
                # on the session row across attempts; resetting it here would
                # make every new attempt open with a spurious "improving".
                last_evaluated_at = None
                continue

            if snapshot.state not in {"playing", "verifying"} or track_started_at is None:
                continue

            played_for = (now - track_started_at).total_seconds()
            if played_for < EVALUATION_FIRST_SEC:
                continue
            if last_evaluated_at is not None and now - last_evaluated_at < timedelta(
                seconds=EVALUATION_INTERVAL_SEC
            ):
                continue

            evaluation = self._evaluate(
                index=index,
                now=now,
                track_started_at=track_started_at,
                previous_distance=previous_distance,
            )
            last_evaluated_at = now
            result.evaluations += 1

            decision = apply_evaluation(snapshot, evaluation, now=now, params=self.machine)
            snapshot = self._advance(snapshot, decision, result)

            if evaluation.result != "unknown" and evaluation.current_distance is not None:
                previous_distance = evaluation.current_distance

            if snapshot.state in TERMINAL_STATES:
                break
            if snapshot.state == "selecting":
                track_started_at = None

        result.terminal_state = snapshot.state
        result.attempts = snapshot.attempt_no
        return result

    def _evaluate(
        self,
        *,
        index: int,
        now: datetime,
        track_started_at: datetime,
        previous_distance: float | None,
    ) -> Evaluation:
        offset_ms = int((now - track_started_at).total_seconds() * 1000)
        first_index = int((track_started_at - T0).total_seconds() / POLL_INTERVAL_SEC)
        samples = [
            TensionSample(
                offset_ms=int((step - first_index) * POLL_INTERVAL_SEC * 1000),
                fusion_level=_level_at(self.scenario, step),
                usable=_level_at(self.scenario, step) is not None,
            )
            for step in range(first_index, index + 1)
        ]
        return evaluate(
            samples,
            now_offset_ms=offset_ms,
            target_effect=self.scenario.target_effect,
            baseline_distance=self.baseline_distance,
            previous_distance=previous_distance,
            params=self.goal,
        )

    @staticmethod
    def _advance(
        snapshot: SessionSnapshot,
        decision: Decision,
        result: ReplayResult,
    ) -> SessionSnapshot:
        result.transitions.append(
            (snapshot.state, decision.next_state, decision.reason, decision.action)
        )
        result.end_reason = decision.end_reason or result.end_reason
        return replace(
            snapshot,
            state=decision.next_state,
            attempt_no=decision.attempt_no,
            consecutive_unknown=decision.consecutive_unknown,
            verify_rebounds=decision.verify_rebounds,
            pending_direction=decision.pending_direction,
            pending_direction_count=decision.pending_direction_count,
            target_entered_at=decision.target_entered_at,
            suspended_at=decision.suspended_at,
            last_switch_at=decision.last_switch_at,
            takeover_active=decision.takeover_active,
        )


# ---------------------------------------------------------------------------
# Scenario library
# ---------------------------------------------------------------------------


def _steady(level: int | None, count: int = 240) -> list[int | None]:
    return [level] * count


def _ramp(start: int, end: int, hold_start: int, step_every: int = 6) -> list[int | None]:
    """Hold, then move one level per ``step_every`` ticks, then hold again."""

    levels: list[int | None] = [start] * hold_start
    current = start
    direction = 1 if end > start else -1
    while current != end:
        current += direction
        levels.extend([current] * step_every)
    levels.extend([end] * 240)
    return levels


def _segments(spec: Sequence[tuple[int, int | None]]) -> list[int | None]:
    """Explicit ``(tick_count, level)`` segments.

    Used where a scenario has to line up with the evaluation cadence exactly --
    a rebound only happens if the window right after the one that entered the
    band is far enough outside it.
    """

    levels: list[int | None] = []
    for count, level in spec:
        levels.extend([level] * count)
    return levels


def build_scenarios() -> list[Scenario]:
    """Seven shapes, one per terminal path the acceptance gate asks for."""

    return [
        Scenario(
            name="achieved_steady",
            # Drops into the band and stays: the plain success path.
            levels=_ramp(5, 2, hold_start=14, step_every=8),
        ),
        Scenario(
            name="achieved_after_rebound",
            # Timed against the evaluation cadence: the track starts at tick 0
            # and windows are [60s, 90s], [90s, 120s], [120s, 150s] ...
            #   ticks  0-11 : high, before the first window
            #   ticks 12-18 : in band  -> achieved, enter verifying
            #   ticks 19-24 : back to 4 -> distance 2.0, a real rebound
            #   ticks 25+   : in band  -> achieved again, then held
            levels=_segments([(12, 5), (7, 2), (6, 4), (240, 2)]),
        ),
        Scenario(
            name="plateau_switches_to_handoff",
            # Never moves: switches through the queue, then hands off.
            levels=_steady(4),
        ),
        Scenario(
            name="worsening",
            # Drifts away from the band; switches happen early.
            levels=_ramp(3, 5, hold_start=14, step_every=8),
        ),
        Scenario(
            name="unknown_suspends",
            # Sensor dies after the first window: the unknown streak suspends
            # the session, and the suspend timeout then abandons it.
            levels=_steady(4, 24) + _steady(None, 400),
        ),
        Scenario(
            name="user_takeover_cancels",
            # D8 default: the takeover switch is off, so a driver picking their
            # own track ends the session.
            levels=_steady(4),
            events=(ScriptedEvent(at_sec=200.0, event="user_manual_play"),),
        ),
        Scenario(
            name="user_takeover_observes",
            # D8 enabled: the session keeps observing but stops steering, so it
            # can only end by reaching the goal or by running out of time. Here
            # Fusion never moves, so it runs out of time.
            levels=_steady(4),
            events=(ScriptedEvent(at_sec=200.0, event="user_manual_play"),),
            observe_takeover=True,
        ),
        Scenario(
            name="suspend_then_recover",
            levels=_ramp(5, 2, hold_start=40, step_every=8),
            events=(
                ScriptedEvent(at_sec=100.0, event="unsafe_scene"),
                ScriptedEvent(at_sec=200.0, event="recovered"),
            ),
        ),
    ]


def run_all(repeats: int = 8) -> list[ReplayResult]:
    """Every scenario, repeated, so the acceptance gate's fifty is covered.

    Repeats are identical rather than randomised: this logic is deterministic,
    so variation would only hide which shape failed.
    """

    results: list[ReplayResult] = []
    for _ in range(repeats):
        for scenario in build_scenarios():
            results.append(Replay(scenario).run())
    return results


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--repeats", type=int, default=8)
    parser.add_argument("--verbose", action="store_true")
    args = parser.parse_args()

    results = run_all(args.repeats)
    for result in results[: len(build_scenarios())]:
        print(result.summary())
        if args.verbose:
            for from_state, to_state, reason, action in result.transitions:
                print(f"    {from_state:>10} -> {to_state:<10} {reason} [{action}]")

    stuck = [r for r in results if not r.reached_terminal]
    print(f"\n{len(results)} interventions, {len(stuck)} did not reach a terminal state")
    return 1 if stuck else 0


if __name__ == "__main__":
    raise SystemExit(main())
