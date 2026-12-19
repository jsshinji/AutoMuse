"""Coordinator tests (intervention loop, Phase A / A5).

Fake repository, injected clock, synthetic samples. What is asserted here is
the orchestration -- cadence, deadline handling, optimistic-lock behaviour and
what lands in the audit trail -- not the goal or state machine logic, which
have their own suites.
"""

from __future__ import annotations

from dataclasses import replace
from datetime import UTC, datetime, timedelta
from typing import Any
from uuid import UUID, uuid4

import pytest

from app.infra.repositories.intervention_repository import (
    InterventionSessionRow,
    SessionUpdate,
    TransitionRow,
)
from app.services.intervention.coordinator import (
    InterventionConfig,
    InterventionCoordinator,
    build_config,
)
from app.services.intervention.goal import GoalParams, TargetBand
from app.services.intervention.state_machine import StateMachineParams
from app.services.playback_observation.scoring import ScoringParams, TensionSample
from app.services.playback_observation.session_state import (
    ActiveSession,
    PlayerObservation,
)


T0 = datetime(2026, 9, 1, 12, 0, tzinfo=UTC)
SESSION_ID = UUID("22222222-2222-2222-2222-222222222222")


class FakeRepo:
    def __init__(self, row: InterventionSessionRow | None) -> None:
        self.row = row
        self.transitions: list[TransitionRow] = []
        self.updates: list[SessionUpdate] = []
        self.load_calls = 0
        self.advance_result: int | None = 2
        self.advance_error: Exception | None = None
        # Phase C: what earlier attempts of this intervention played and how
        # the loop judged them.
        self.attempt_results: list[tuple[str, str]] = []
        self.attempt_result_calls: list[Any] = []

    async def list_active(self) -> list[InterventionSessionRow]:
        self.load_calls += 1
        return [self.row] if self.row else []

    async def advance(
        self,
        *,
        intervention_id: UUID,
        expected_version: int,
        update: SessionUpdate,
    ) -> int | None:
        if self.advance_error is not None:
            raise self.advance_error
        self.updates.append(update)
        if self.row and self.advance_result is not None:
            self.row = replace(
                self.row, version=self.advance_result, state=update.state,
                last_evaluated_at_utc=update.last_evaluated_at_utc or self.row.last_evaluated_at_utc,
                candidates_remaining=update.candidates_remaining, attempt_no=update.attempt_no,
                suspended_at_utc=update.suspended_at_utc,
            )
        return self.advance_result

    async def list_attempt_results(self, intervention_id: Any) -> list[tuple[str, str]]:
        self.attempt_result_calls.append(intervention_id)
        return list(self.attempt_results)

    async def append_transition(self, transition: TransitionRow) -> bool:
        self.transitions.append(transition)
        return True


def row(**overrides: Any) -> InterventionSessionRow:
    base: dict[str, Any] = {
        "intervention_id": SESSION_ID,
        "driver_id": "driver_001",
        "trigger_context_id": "ctx-1",
        "state": "playing",
        "version": 1,
        "started_at_utc": T0,
        "deadline_at_utc": T0 + timedelta(seconds=900),
        "target_effect": "calm_down",
        "target_low": 1.0,
        "target_high": 2.0,
        "target_rule_version": "band-v1",
        "baseline_fusion_mean": 4.5,
        "baseline_n": 6,
        "current_fusion_mean": None,
        "current_distance": 2.5,
        "previous_distance": 2.5,
        "attempt_no": 1,
        "max_attempts": 3,
        "consecutive_unknown": 0,
        "verify_rebounds": 0,
        "pending_direction": None,
        "pending_direction_count": 0,
        "target_entered_at_utc": None,
        "suspended_at_utc": None,
        "last_evaluated_at_utc": None,
        "last_switch_at_utc": T0,
        "candidates_remaining": 2,
        "tension_session_id": None,
        "end_reason": None,
        "completed_at_utc": None,
    }
    base.update(overrides)
    return InterventionSessionRow(**base)


def config(**overrides: Any) -> InterventionConfig:
    base: dict[str, Any] = {
        "enabled": True,
        "evaluation_first_sec": 90.0,
        "evaluation_interval_sec": 30.0,
        "max_duration_sec": 900.0,
        "max_attempts": 3,
        "goal": GoalParams(
            evaluation_window_sec=30.0,
            effect_start_sec=60.0,
            min_valid_samples=3,
            min_coverage_ratio=0.6,
            progress_threshold=0.5,
            calm_down=TargetBand(1.0, 2.0),
            refresh_up=TargetBand(2.5, 3.5),
        ),
        "machine": StateMachineParams(shadow=True),
        "scoring": ScoringParams(),
    }
    base.update(overrides)
    return InterventionConfig(**base)


def playback(started_at: datetime = T0) -> ActiveSession:
    return ActiveSession(
        play_session_id=uuid4(),
        track_id="spotify:track:aaa",
        context_id="ctx-1",
        driver_id="driver_001",
        is_recommended=True,
        started_at=started_at,
        start_reason="autoplay",
        target_effect="calm_down",
    )


def player(
    *,
    reachable: bool = True,
    device_available: bool | None = True,
    device_id: str | None = "device-1",
) -> PlayerObservation:
    """A healthy player reading, which is what most cases assume."""

    return PlayerObservation(
        reachable=reachable,
        is_playing=True,
        track_id="spotify:track:aaa",
        device_available=device_available,
        device_id=device_id,
    )


def samples(levels: list[int | None], *, start_ms: int = 60_000) -> list[TensionSample]:
    return [
        TensionSample(
            offset_ms=start_ms + index * 5_000,
            fusion_level=level,
            usable=level is not None,
        )
        for index, level in enumerate(levels)
    ]


# --------------------------------------------------------------------------
# Gating
# --------------------------------------------------------------------------


class TestGating:
    @pytest.mark.asyncio
    @pytest.mark.parametrize("driver_id", ["driver_001", "other_driver"])
    @pytest.mark.parametrize(
        "state,elapsed,reason",
        [("selecting", 900, "max_duration_reached"), ("suspended", 180, "suspend_timeout")],
    )
    async def test_cold_start_reaps_expired_rows_without_playback(
        self, driver_id: str, state: str, elapsed: int, reason: str
    ) -> None:
        repo = FakeRepo(row(
            driver_id=driver_id, state=state, attempt_no=0,
            suspended_at_utc=T0 if state == "suspended" else None,
        ))
        loop = InterventionCoordinator(repository=repo, config=config())  # type: ignore[arg-type]
        now = T0 + timedelta(seconds=elapsed)
        await loop.on_tick(now=now, session=None, samples=[], player=player(reachable=False))
        assert repo.updates[0].end_reason == reason
        assert repo.updates[0].completed_at_utc == now
        assert repo.transitions[0].reason == reason
        assert loop.status()["active_intervention"] is None

    @pytest.mark.asyncio
    async def test_disabled_does_nothing_at_all(self) -> None:
        repo = FakeRepo(row())
        coordinator = InterventionCoordinator(
            repository=repo,  # type: ignore[arg-type]
            config=config(enabled=False),
        )

        await coordinator.on_tick(now=T0, session=playback(), samples=samples([4, 4, 4, 4]), player=player())

        assert repo.load_calls == 0
        assert repo.updates == []
        assert repo.transitions == []

    @pytest.mark.asyncio
    async def test_no_active_session_does_nothing(self) -> None:
        repo = FakeRepo(None)
        coordinator = InterventionCoordinator(repository=repo, config=config())  # type: ignore[arg-type]

        await coordinator.on_tick(now=T0, session=playback(), samples=samples([4, 4, 4, 4]), player=player())

        assert repo.updates == []

    @pytest.mark.asyncio
    async def test_cold_start_without_playback_loads_default_driver(self) -> None:
        repo = FakeRepo(row())
        coordinator = InterventionCoordinator(repository=repo, config=config())  # type: ignore[arg-type]

        await coordinator.on_tick(now=T0, session=None, samples=[], player=player())

        assert repo.load_calls == 1
        assert coordinator.status()["active_intervention"]["intervention_id"] == str(SESSION_ID)

    @pytest.mark.asyncio
    async def test_a_session_replaced_on_another_instance_is_reloaded(self) -> None:
        repo = FakeRepo(row())
        coordinator = InterventionCoordinator(repository=repo, config=config())  # type: ignore[arg-type]

        await coordinator.on_tick(now=T0, session=playback(), samples=[], player=player())
        repo.row = row(intervention_id=uuid4(), state="selecting", attempt_no=0)
        await coordinator.on_tick(now=T0, session=None, samples=[], player=player())
        assert coordinator.status()["active_intervention"]["intervention_id"] == str(
            repo.row.intervention_id
        )


# --------------------------------------------------------------------------
# Cadence
# --------------------------------------------------------------------------


class TestCadence:
    @pytest.mark.asyncio
    async def test_nothing_happens_before_the_first_evaluation_time(self) -> None:
        repo = FakeRepo(row())
        coordinator = InterventionCoordinator(repository=repo, config=config())  # type: ignore[arg-type]

        await coordinator.on_tick(
            now=T0 + timedelta(seconds=85),
            session=playback(),
            samples=samples([4, 4, 4, 4]),
            player=player(),
        )

        assert repo.updates == []

    @pytest.mark.asyncio
    async def test_the_first_evaluation_runs_at_the_configured_time(self) -> None:
        repo = FakeRepo(row())
        coordinator = InterventionCoordinator(repository=repo, config=config())  # type: ignore[arg-type]

        await coordinator.on_tick(
            now=T0 + timedelta(seconds=90),
            session=playback(),
            samples=samples([4, 4, 4, 4]),
            player=player(),
        )

        assert len(repo.updates) == 1
        assert coordinator.status()["evaluations"] == 1

    @pytest.mark.asyncio
    async def test_the_interval_is_respected_between_evaluations(self) -> None:
        repo = FakeRepo(row(last_evaluated_at_utc=T0 + timedelta(seconds=90)))
        coordinator = InterventionCoordinator(repository=repo, config=config())  # type: ignore[arg-type]

        await coordinator.on_tick(
            now=T0 + timedelta(seconds=110),
            session=playback(),
            samples=samples([4, 4, 4, 4]),
            player=player(),
        )
        assert repo.updates == []

        await coordinator.on_tick(
            now=T0 + timedelta(seconds=120),
            session=playback(),
            samples=samples([4, 4, 4, 4]),
            player=player(),
        )
        assert len(repo.updates) == 1

    @pytest.mark.asyncio
    async def test_the_window_offset_is_measured_from_playback_start(self) -> None:
        """Not from the intervention start: a later attempt's window has to be
        relative to its own track."""

        started = T0 + timedelta(seconds=300)
        repo = FakeRepo(row())
        coordinator = InterventionCoordinator(repository=repo, config=config())  # type: ignore[arg-type]

        await coordinator.on_tick(
            now=started + timedelta(seconds=90),
            session=playback(started_at=started),
            samples=samples([2, 2, 2, 2]),
            player=player(),
        )

        window = repo.transitions[0].fusion_window or {}
        assert window["window_start_ms"] == 60_000
        assert window["window_end_ms"] == 90_000


# --------------------------------------------------------------------------
# Deadlines
# --------------------------------------------------------------------------


class TestDeadlines:
    @pytest.mark.asyncio
    async def test_the_deadline_is_enforced_even_without_usable_samples(self) -> None:
        """The path that stops a dead sensor from parking a session forever."""

        repo = FakeRepo(row())
        coordinator = InterventionCoordinator(repository=repo, config=config())  # type: ignore[arg-type]

        await coordinator.on_tick(
            now=T0 + timedelta(seconds=900), session=playback(), samples=[],
            player=player(),
        )

        assert repo.updates[0].state == "handoff"
        assert repo.updates[0].end_reason == "max_duration_reached"

    @pytest.mark.asyncio
    async def test_the_deadline_is_enforced_without_playback(self) -> None:
        repo = FakeRepo(row())
        coordinator = InterventionCoordinator(repository=repo, config=config())  # type: ignore[arg-type]

        # Prime the cache with a tick that has playback, then lose the player.
        await coordinator.on_tick(now=T0, session=playback(), samples=[], player=player())
        await coordinator.on_tick(now=T0 + timedelta(seconds=900), session=None, samples=[], player=player())

        assert repo.updates[-1].state == "handoff"

    @pytest.mark.asyncio
    async def test_a_terminal_session_is_dropped_from_the_cache(self) -> None:
        repo = FakeRepo(row())
        coordinator = InterventionCoordinator(repository=repo, config=config())  # type: ignore[arg-type]

        await coordinator.on_tick(
            now=T0 + timedelta(seconds=900), session=playback(), samples=[],
            player=player(),
        )

        assert coordinator.status()["active_intervention"] is None


# --------------------------------------------------------------------------
# State progression
# --------------------------------------------------------------------------


class TestProgression:
    @pytest.mark.asyncio
    async def test_a_selecting_session_starts_an_attempt_when_playback_appears(self) -> None:
        repo = FakeRepo(row(state="selecting", attempt_no=0))
        coordinator = InterventionCoordinator(repository=repo, config=config())  # type: ignore[arg-type]

        await coordinator.on_tick(now=T0, session=playback(), samples=[], player=player())

        assert repo.updates[0].state == "playing"
        assert repo.updates[0].attempt_no == 1
        assert repo.transitions[0].reason == "playback_observed"
        # Phase A observes playback that already started; it never asks for it.
        assert repo.transitions[0].suggested_action == "none"

    @pytest.mark.asyncio
    async def test_entering_the_band_moves_to_verifying(self) -> None:
        repo = FakeRepo(row())
        coordinator = InterventionCoordinator(repository=repo, config=config())  # type: ignore[arg-type]

        await coordinator.on_tick(
            now=T0 + timedelta(seconds=90),
            session=playback(),
            samples=samples([2, 2, 2, 2]),
            player=player(),
        )

        assert repo.updates[0].state == "verifying"
        assert repo.transitions[0].evaluation_result == "achieved"

    @pytest.mark.asyncio
    async def test_an_unknown_window_does_not_move_the_progress_reference(self) -> None:
        """Otherwise a sensor dropout silently redefines what counts as
        progress for the next window."""

        repo = FakeRepo(row(previous_distance=2.5))
        coordinator = InterventionCoordinator(repository=repo, config=config())  # type: ignore[arg-type]

        await coordinator.on_tick(
            now=T0 + timedelta(seconds=90),
            session=playback(),
            samples=samples([4, None, None, None]),
            player=player(),
        )

        assert repo.updates[0].previous_distance is None
        assert repo.transitions[0].evaluation_result == "unknown"

    @pytest.mark.asyncio
    async def test_a_usable_window_moves_the_progress_reference(self) -> None:
        repo = FakeRepo(row(previous_distance=2.5))
        coordinator = InterventionCoordinator(repository=repo, config=config())  # type: ignore[arg-type]

        await coordinator.on_tick(
            now=T0 + timedelta(seconds=90),
            session=playback(),
            samples=samples([3, 3, 3, 3]),
            player=player(),
        )

        assert repo.updates[0].previous_distance == pytest.approx(1.0)

    @pytest.mark.asyncio
    async def test_the_baseline_distance_comes_from_the_frozen_band(self) -> None:
        """Recomputed from the session's own target_low/high, so a config
        change mid-session cannot move the goalposts."""

        repo = FakeRepo(row(baseline_fusion_mean=4.5, target_low=1.0, target_high=2.0))
        coordinator = InterventionCoordinator(repository=repo, config=config())  # type: ignore[arg-type]

        await coordinator.on_tick(
            now=T0 + timedelta(seconds=90),
            session=playback(),
            samples=samples([3, 3, 3, 3]),
            player=player(),
        )

        # baseline distance 2.5, current 1.0 -> overall progress 1.5
        assert repo.transitions[0].overall_progress == pytest.approx(1.5)


# --------------------------------------------------------------------------
# Shadow behaviour and the audit trail
# --------------------------------------------------------------------------


class TestShadowAudit:
    @pytest.mark.asyncio
    async def test_a_suggested_switch_is_recorded_but_not_taken(self) -> None:
        repo = FakeRepo(
            row(
                pending_direction="plateau",
                pending_direction_count=1,
                previous_distance=2.0,
                last_switch_at_utc=T0,
            )
        )
        coordinator = InterventionCoordinator(repository=repo, config=config())  # type: ignore[arg-type]

        await coordinator.on_tick(
            now=T0 + timedelta(seconds=90),
            session=playback(),
            samples=samples([4, 4, 4, 4]),
            player=player(),
        )

        transition = repo.transitions[0]
        assert transition.suggested_action == "switch_track"
        assert transition.evaluation_result == "plateau"
        assert (transition.fusion_window or {})["suppressed_by_shadow"] is True
        # The session stayed on the track and did not consume an attempt.
        assert repo.updates[0].state == "playing"
        assert repo.updates[0].attempt_no == 1

    @pytest.mark.asyncio
    async def test_the_audit_row_carries_the_window(self) -> None:
        repo = FakeRepo(row())
        coordinator = InterventionCoordinator(repository=repo, config=config())  # type: ignore[arg-type]

        await coordinator.on_tick(
            now=T0 + timedelta(seconds=90),
            session=playback(),
            samples=samples([4, 4, 4, 4]),
            player=player(),
        )

        window = repo.transitions[0].fusion_window or {}
        assert window["window_mean"] == pytest.approx(4.0)
        assert window["window_n"] == 4
        assert window["coverage_ratio"] == pytest.approx(1.0)
        assert window["rule_version"] == "band-v1"
        assert repo.transitions[0].event_type == "shadow_evaluation"

    @pytest.mark.asyncio
    async def test_the_oriented_gain_snapshot_is_recorded_for_comparison(self) -> None:
        """Recorded so operations can see why an `achieved` session can carry a
        `neutral` gain. It never influences anything."""

        repo = FakeRepo(row(baseline_fusion_mean=4.5))
        coordinator = InterventionCoordinator(repository=repo, config=config())  # type: ignore[arg-type]

        await coordinator.on_tick(
            now=T0 + timedelta(seconds=90),
            session=playback(),
            samples=samples([2, 2, 2, 2]),
            player=player(),
        )

        # scoring.py's single point for calm_down is 2.0:
        # |4.5 - 2.0| - |2.0 - 2.0| = 2.5
        assert repo.transitions[0].oriented_gain_snapshot == pytest.approx(2.5)

    @pytest.mark.asyncio
    async def test_achieved_can_coincide_with_a_small_gain(self) -> None:
        """D1's headline consequence, asserted end to end."""

        repo = FakeRepo(row(baseline_fusion_mean=2.2, current_distance=0.2, previous_distance=0.2))
        coordinator = InterventionCoordinator(repository=repo, config=config())  # type: ignore[arg-type]

        await coordinator.on_tick(
            now=T0 + timedelta(seconds=90),
            session=playback(),
            samples=samples([2, 2, 2, 2]),
            player=player(),
        )

        transition = repo.transitions[0]
        assert transition.evaluation_result == "achieved"
        assert transition.oriented_gain_snapshot == pytest.approx(0.2)

    @pytest.mark.asyncio
    async def test_deadline_rows_are_plain_transitions(self) -> None:
        repo = FakeRepo(row())
        coordinator = InterventionCoordinator(repository=repo, config=config())  # type: ignore[arg-type]

        await coordinator.on_tick(
            now=T0 + timedelta(seconds=900), session=playback(), samples=[],
            player=player(),
        )

        assert repo.transitions[0].event_type == "transition"
        assert repo.transitions[0].evaluation_result is None


# --------------------------------------------------------------------------
# Optimistic locking
# --------------------------------------------------------------------------


class TestConcurrency:
    @pytest.mark.asyncio
    async def test_a_version_conflict_drops_the_cache_and_writes_no_audit(self) -> None:
        """The decision was computed from a view that no longer holds, so it
        must not be recorded as if it had been applied."""

        repo = FakeRepo(row())
        repo.advance_result = None
        coordinator = InterventionCoordinator(repository=repo, config=config())  # type: ignore[arg-type]

        await coordinator.on_tick(
            now=T0 + timedelta(seconds=90),
            session=playback(),
            samples=samples([4, 4, 4, 4]),
            player=player(),
        )

        assert repo.transitions == []
        assert coordinator.status()["advance_conflicts"] == 1
        assert coordinator.status()["active_intervention"] is None

    @pytest.mark.asyncio
    async def test_the_session_is_re_read_after_a_conflict(self) -> None:
        repo = FakeRepo(row())
        repo.advance_result = None
        coordinator = InterventionCoordinator(repository=repo, config=config())  # type: ignore[arg-type]

        await coordinator.on_tick(
            now=T0 + timedelta(seconds=90), session=playback(), samples=samples([4, 4, 4, 4]),
            player=player(),
        )
        repo.advance_result = 2
        repo.row = replace(repo.row, version=5)  # type: ignore[arg-type]
        await coordinator.on_tick(
            now=T0 + timedelta(seconds=200), session=playback(), samples=samples([4, 4, 4, 4]),
            player=player(),
        )

        assert repo.load_calls == 2

    @pytest.mark.asyncio
    async def test_an_advance_error_drops_the_cache_rather_than_continuing(self) -> None:
        repo = FakeRepo(row())
        repo.advance_error = RuntimeError("connection lost")
        coordinator = InterventionCoordinator(repository=repo, config=config())  # type: ignore[arg-type]

        await coordinator.on_tick(
            now=T0 + timedelta(seconds=90),
            session=playback(),
            samples=samples([4, 4, 4, 4]),
            player=player(),
        )

        assert coordinator.status()["active_intervention"] is None
        assert repo.transitions == []

    @pytest.mark.asyncio
    async def test_the_cached_version_advances_after_a_successful_write(self) -> None:
        repo = FakeRepo(row())
        coordinator = InterventionCoordinator(repository=repo, config=config())  # type: ignore[arg-type]

        await coordinator.on_tick(
            now=T0 + timedelta(seconds=90),
            session=playback(),
            samples=samples([4, 4, 4, 4]),
            player=player(),
        )

        assert coordinator.status()["active_intervention"] is not None
        assert repo.load_calls == 1


# --------------------------------------------------------------------------
# Configuration wiring
# --------------------------------------------------------------------------


def test_build_config_keeps_phase_a_in_shadow_mode() -> None:
    from app.infra.settings import Settings

    built = build_config(Settings(_env_file=None))  # type: ignore[call-arg]

    assert built.machine.shadow is True
    assert built.enabled is False
    assert built.machine.observe_takeover is False


def test_build_config_shares_the_effect_start_with_the_observer() -> None:
    """The window clamp is only correct if both use the same effect start."""

    from app.infra.settings import Settings

    settings = Settings(_env_file=None)  # type: ignore[call-arg]
    built = build_config(settings)

    assert built.goal.effect_start_sec == settings.observation_effect_start_sec
    assert built.scoring.effect_start_sec == settings.observation_effect_start_sec


def test_build_config_uses_the_bands_not_the_scoring_points() -> None:
    from app.infra.settings import Settings

    settings = Settings(_env_file=None)  # type: ignore[call-arg]
    built = build_config(settings)

    assert built.goal.refresh_up == TargetBand(2.5, 3.5)
    assert built.scoring.target_level_refresh_up == 3.0


# --------------------------------------------------------------------------
# Device tracking (Phase B / B3)
# --------------------------------------------------------------------------


class TestDevice:
    @pytest.mark.asyncio
    async def test_the_active_device_is_recorded(self) -> None:
        repo = FakeRepo(row())
        coordinator = InterventionCoordinator(repository=repo, config=config())  # type: ignore[arg-type]

        await coordinator.on_tick(
            now=T0 + timedelta(seconds=90),
            session=playback(),
            samples=samples([4, 4, 4, 4]),
            player=player(device_id="web-sdk-1"),
        )

        assert repo.updates[0].last_device_id == "web-sdk-1"
        assert coordinator.status()["active_intervention"]["last_device_id"] == "web-sdk-1"

    @pytest.mark.asyncio
    async def test_an_unreadable_tick_does_not_forget_the_last_good_device(self) -> None:
        """A tick that could not read the player says nothing about which
        device is right; dropping it would leave nothing to target the moment
        playback becomes readable again."""

        repo = FakeRepo(row())
        coordinator = InterventionCoordinator(repository=repo, config=config())  # type: ignore[arg-type]

        await coordinator.on_tick(
            now=T0, session=playback(), samples=[], player=player(device_id="web-sdk-1")
        )
        await coordinator.on_tick(
            now=T0 + timedelta(seconds=90),
            session=playback(),
            samples=samples([4, 4, 4, 4]),
            player=player(reachable=False, device_id=None),
        )

        assert coordinator.status()["active_intervention"]["last_device_id"] == "web-sdk-1"

    @pytest.mark.asyncio
    async def test_shadow_mode_never_suspends_over_a_missing_device(self) -> None:
        """Nothing is being commanded, so evaluation runs happily off Fusion
        alone. Suspending here would report a problem that does not exist."""

        repo = FakeRepo(row())
        coordinator = InterventionCoordinator(repository=repo, config=config())  # type: ignore[arg-type]

        await coordinator.on_tick(
            now=T0 + timedelta(seconds=90),
            session=playback(),
            samples=samples([4, 4, 4, 4]),
            player=player(device_available=False, device_id=None),
        )

        assert repo.updates[0].state == "playing"
        assert repo.transitions[0].event_type == "shadow_evaluation"

    @pytest.mark.asyncio
    async def test_live_mode_suspends_when_no_device_is_available(self) -> None:
        repo = FakeRepo(row())
        coordinator = InterventionCoordinator(
            repository=repo,  # type: ignore[arg-type]
            config=config(machine=StateMachineParams(shadow=False)),
        )

        await coordinator.on_tick(
            now=T0 + timedelta(seconds=90),
            session=playback(),
            samples=samples([4, 4, 4, 4]),
            player=player(device_available=False, device_id=None),
        )

        assert repo.updates[0].state == "suspended"
        assert repo.transitions[0].reason == "device_unavailable"

    @pytest.mark.asyncio
    async def test_live_mode_distinguishes_an_unreachable_player(self) -> None:
        """The three blocked cases must be told apart in the audit, or nobody
        can tell a paused phone from a dead token afterwards."""

        repo = FakeRepo(row())
        coordinator = InterventionCoordinator(
            repository=repo,  # type: ignore[arg-type]
            config=config(machine=StateMachineParams(shadow=False)),
        )

        await coordinator.on_tick(
            now=T0 + timedelta(seconds=90),
            session=playback(),
            samples=samples([4, 4, 4, 4]),
            player=player(reachable=False, device_available=None, device_id=None),
        )

        assert repo.updates[0].state == "suspended"
        assert repo.transitions[0].reason == "player_unavailable"

    @pytest.mark.asyncio
    async def test_a_blocked_player_does_not_retry_every_tick(self) -> None:
        """Once suspended the session stays suspended; re-emitting the event
        would rewrite suspended_at and the suspend timeout would never fire."""

        repo = FakeRepo(row())
        coordinator = InterventionCoordinator(
            repository=repo,  # type: ignore[arg-type]
            config=config(machine=StateMachineParams(shadow=False)),
        )
        blocked = player(device_available=False, device_id=None)

        await coordinator.on_tick(
            now=T0 + timedelta(seconds=90),
            session=playback(),
            samples=samples([4, 4, 4, 4]),
            player=blocked,
        )
        repo.row = replace(repo.row, state="suspended", suspended_at_utc=T0, version=2)  # type: ignore[arg-type]
        coordinator._active = repo.row
        await coordinator.on_tick(
            now=T0 + timedelta(seconds=120),
            session=playback(),
            samples=samples([4, 4, 4, 4]),
            player=blocked,
        )

        assert len(repo.updates) == 1

    @pytest.mark.asyncio
    async def test_live_mode_proceeds_normally_with_a_device(self) -> None:
        repo = FakeRepo(row())
        coordinator = InterventionCoordinator(
            repository=repo,  # type: ignore[arg-type]
            config=config(machine=StateMachineParams(shadow=False)),
        )

        await coordinator.on_tick(
            now=T0 + timedelta(seconds=90),
            session=playback(),
            samples=samples([2, 2, 2, 2]),
            player=player(),
        )

        assert repo.updates[0].state == "verifying"
