"""Live mode (Phase B / B5).

The switch that turns recorded decisions into real playback commands. What is
asserted here is that it is genuinely a switch: shadow must behave exactly as
it did in Phase A on a build that is capable of executing.
"""

from __future__ import annotations

from datetime import timedelta
from typing import Any
from unittest.mock import AsyncMock

import pytest
from pydantic import ValidationError

from app.infra.repositories.intervention_repository import ClaimedCandidate
from app.infra.settings import Settings
from app.services.intervention.coordinator import (
    InterventionConfig,
    InterventionCoordinator,
    build_config,
)
from app.services.intervention.executor import SwitchOutcome
from app.services.intervention.rerecommender import RerecommendOutcome
from app.services.intervention.state_machine import StateMachineParams
from test_intervention_coordinator import (
    T0,
    FakeRepo,
    config,
    player,
    playback,
    row,
    samples,
)


class FakeExecutor:
    def __init__(self, outcome: SwitchOutcome | None = None) -> None:
        self.outcome = outcome or SwitchOutcome(
            result="switched", track_id="t2", remaining=1
        )
        self.calls: list[dict[str, Any]] = []
        self.handoffs: list[dict[str, Any]] = []

    async def switch(self, **kwargs: Any) -> SwitchOutcome:
        self.calls.append(kwargs)
        return self.outcome

    async def handoff(self, **kwargs: Any) -> None:
        self.handoffs.append(kwargs)


class FakeRerecommender:
    def __init__(self, outcome: RerecommendOutcome | None = None) -> None:
        self.outcome = outcome or RerecommendOutcome(
            result="appended", context_id="int:attempt:2", appended=3
        )
        self.calls: list[dict[str, Any]] = []
        self.order: list[str] = []

    @property
    def enabled(self) -> bool:
        return True

    async def refresh(self, active: Any, **kwargs: Any) -> RerecommendOutcome:
        self.order.append("refresh")
        self.calls.append({"active": active, **kwargs})
        return self.outcome


def live_config(**overrides: Any) -> InterventionConfig:
    base: dict[str, Any] = {"machine": StateMachineParams(shadow=False)}
    base.update(overrides)
    return config(**base)


def coordinator(
    repo: FakeRepo,
    *,
    executor: FakeExecutor | None,
    live: bool = True,
) -> InterventionCoordinator:
    return InterventionCoordinator(
        repository=repo,  # type: ignore[arg-type]
        config=live_config() if live else config(),
        executor=executor,  # type: ignore[arg-type]
    )


class TestShadowDoesNotRegress:
    @pytest.mark.asyncio
    async def test_shadow_never_touches_the_executor(self) -> None:
        """Phase A behaviour must be identical on a build that can execute."""

        executor = FakeExecutor()
        repo = FakeRepo(row(state="selecting", attempt_no=0))

        await coordinator(repo, executor=executor, live=False).on_tick(
            now=T0, session=playback(), samples=[], player=player()
        )

        assert executor.calls == []
        assert repo.updates[0].state == "playing"

    @pytest.mark.asyncio
    async def test_shadow_still_only_suggests_a_switch(self) -> None:
        executor = FakeExecutor()
        repo = FakeRepo(
            row(
                pending_direction="plateau",
                pending_direction_count=1,
                previous_distance=2.0,
                last_switch_at_utc=T0,
            )
        )

        await coordinator(repo, executor=executor, live=False).on_tick(
            now=T0 + timedelta(seconds=90),
            session=playback(),
            samples=samples([4, 4, 4, 4]),
            player=player(),
        )

        assert executor.calls == []
        assert repo.transitions[0].suggested_action == "switch_track"
        assert repo.updates[0].state == "playing"


class TestLiveSwitch:
    @pytest.mark.asyncio
    async def test_cold_start_can_select_without_a_playback_session(self) -> None:
        executor = FakeExecutor()
        repo = FakeRepo(row(state="selecting", attempt_no=0))
        await coordinator(repo, executor=executor).on_tick(
            now=T0, session=None, samples=[], player=player()
        )
        assert executor.calls[0]["attempt_no"] == 1
        assert repo.updates[0].state == "playing"

    @pytest.mark.asyncio
    async def test_cold_start_does_not_steer_another_driver(self) -> None:
        executor = FakeExecutor()
        repo = FakeRepo(row(state="selecting", driver_id="other_driver", attempt_no=0))
        await coordinator(repo, executor=executor).on_tick(
            now=T0, session=None, samples=[], player=player()
        )
        assert executor.calls == []
        assert repo.updates == []

    @pytest.mark.asyncio
    async def test_cockpit_playback_counts_as_first_attempt_without_restarting(self) -> None:
        executor = FakeExecutor()
        repo = FakeRepo(row(state="selecting", attempt_no=0))
        session = playback()
        repo.claim_next_candidate = AsyncMock(
            return_value=ClaimedCandidate(track_id=session.track_id, rank=0, remaining=2)
        )
        await coordinator(repo, executor=executor).on_tick(
            now=T0, session=session, samples=[], player=player()
        )
        repo.claim_next_candidate.assert_awaited_once_with(
            intervention_id=repo.row.intervention_id, attempt_no=1, observed_track_id=session.track_id
        )
        assert executor.calls == []
        assert repo.updates[0].attempt_no == 1
        assert repo.updates[0].candidates_remaining == 2
        assert repo.transitions[0].reason == "playback_observed"

    @pytest.mark.asyncio
    async def test_selecting_drives_a_real_switch(self) -> None:
        executor = FakeExecutor()
        repo = FakeRepo(row(state="selecting", attempt_no=1))

        await coordinator(repo, executor=executor).on_tick(
            now=T0, session=playback(), samples=[], player=player(device_id="dev-9")
        )

        call = executor.calls[0]
        assert call["attempt_no"] == 2
        assert call["device_id"] == "dev-9"
        # Phase B never re-recommends, so every candidate belongs to the
        # snapshot the trigger produced.
        assert call["context_id"] == "ctx-1"
        assert repo.updates[0].state == "playing"
        assert repo.updates[0].attempt_no == 2

    @pytest.mark.asyncio
    async def test_a_confirmed_plateau_switches_within_the_same_tick(self) -> None:
        """Waiting a poll interval would leave the driver hearing the track the
        loop has just decided against."""

        executor = FakeExecutor()
        repo = FakeRepo(
            row(
                pending_direction="plateau",
                pending_direction_count=1,
                previous_distance=2.0,
                last_switch_at_utc=T0,
            )
        )
        loop = coordinator(repo, executor=executor)

        await loop.on_tick(
            now=T0 + timedelta(seconds=90),
            session=playback(),
            samples=samples([4, 4, 4, 4]),
            player=player(),
        )

        assert [u.state for u in repo.updates] == ["selecting", "playing"]
        assert executor.calls != []
        assert executor.calls[0]["switch_reason"] == "plateau"
        assert loop.status()["switches"] == 1

    @pytest.mark.asyncio
    async def test_the_remaining_count_comes_from_the_claim(self) -> None:
        """Set from what the queue actually holds rather than decremented, so
        the cached count cannot drift away from the table. A later evaluation
        must also carry that accepted value instead of writing the old cache
        value back."""

        executor = FakeExecutor(SwitchOutcome(result="switched", track_id="t2", remaining=0))
        repo = FakeRepo(row(state="selecting", candidates_remaining=2))
        loop = coordinator(repo, executor=executor)
        active_playback = playback()

        await loop.on_tick(
            now=T0, session=active_playback, samples=[], player=player()
        )

        assert repo.updates[0].candidates_remaining == 0

        await loop.on_tick(
            now=T0 + timedelta(seconds=90),
            session=active_playback,
            samples=samples([4, 4, 4, 4]),
            player=player(),
        )

        assert repo.updates[-1].candidates_remaining == 0

    @pytest.mark.asyncio
    async def test_the_switch_reason_travels_to_the_executor(self) -> None:
        executor = FakeExecutor()
        repo = FakeRepo(row(state="selecting", pending_direction="worsening"))

        await coordinator(repo, executor=executor).on_tick(
            now=T0, session=playback(), samples=[], player=player()
        )

        assert executor.calls[0]["switch_reason"] == "worsening"


class TestLiveFailures:
    @pytest.mark.asyncio
    async def test_an_empty_queue_hands_off(self) -> None:
        executor = FakeExecutor(SwitchOutcome(result="queue_empty"))
        repo = FakeRepo(row(state="selecting"))

        await coordinator(repo, executor=executor).on_tick(
            now=T0, session=playback(), samples=[], player=player()
        )

        assert repo.updates[0].state == "handoff"
        assert repo.updates[0].end_reason == "candidate_exhausted"

    @pytest.mark.asyncio
    async def test_a_failed_command_suspends_rather_than_retrying(self) -> None:
        executor = FakeExecutor(SwitchOutcome(result="failed", message="spotify 502"))
        repo = FakeRepo(row(state="selecting"))

        await coordinator(repo, executor=executor).on_tick(
            now=T0, session=playback(), samples=[], player=player()
        )

        assert repo.updates[0].state == "suspended"

    @pytest.mark.asyncio
    async def test_a_missing_device_suspends(self) -> None:
        executor = FakeExecutor(SwitchOutcome(result="no_device"))
        repo = FakeRepo(row(state="selecting"))

        await coordinator(repo, executor=executor).on_tick(
            now=T0, session=playback(), samples=[], player=player(device_id="dev-1")
        )

        assert repo.updates[0].state == "suspended"

    @pytest.mark.asyncio
    async def test_every_outcome_maps_to_a_state(self) -> None:
        """A new outcome must not fall through to "carry on as if the command
        had worked"."""

        from app.services.intervention.coordinator import _EVENT_FOR_SWITCH

        assert set(_EVENT_FOR_SWITCH) == {
            "switched",
            "queue_empty",
            "no_device",
            "failed",
        }


class TestAssembly:
    @pytest.mark.asyncio
    async def test_live_without_an_executor_falls_back_to_observing(self) -> None:
        """Defensive: a misassembled runtime must not silently look live."""

        repo = FakeRepo(row(state="selecting", attempt_no=0))

        await coordinator(repo, executor=None).on_tick(
            now=T0, session=playback(), samples=[], player=player()
        )

        assert repo.updates[0].state == "playing"

    def test_the_execute_switch_selects_live_mode(self) -> None:
        shadow = build_config(
            Settings(_env_file=None, intervention_loop_enabled=True)  # type: ignore[call-arg]
        )
        live = build_config(
            Settings(  # type: ignore[call-arg]
                _env_file=None,
                intervention_loop_enabled=True,
                intervention_execute_enabled=True,
            )
        )

        assert shadow.machine.shadow is True
        assert live.machine.shadow is False

    def test_executing_without_the_loop_is_refused(self) -> None:
        """There would be no loop to execute the decisions of."""

        with pytest.raises(ValidationError, match="requires intervention_loop_enabled"):
            Settings(_env_file=None, intervention_execute_enabled=True)  # type: ignore[call-arg]

    def test_the_runtime_only_builds_an_executor_when_executing(self) -> None:
        """Shadow safety by construction: with no executor present there is
        nothing that could send a command by mistake."""

        import inspect

        from app.services import loop_runtime

        source = inspect.getsource(loop_runtime.LoopRuntime.start)
        assert "intervention_execute_enabled" in source
        assert "InterventionExecutor(" in source


class TestRerecommendation:
    """Phase C / C1: the recommender is back on the switch path.

    What matters is that it is bounded and optional. Every case here ends with
    the executor being called, because a loop that could only act when the
    recommender answered in time would be less reliable than Phase B, which
    never asked at all.
    """

    @staticmethod
    def _coordinator(
        repo: FakeRepo,
        executor: FakeExecutor,
        rerecommender: FakeRerecommender,
    ) -> InterventionCoordinator:
        return InterventionCoordinator(
            repository=repo,  # type: ignore[arg-type]
            config=live_config(),
            executor=executor,  # type: ignore[arg-type]
            rerecommender=rerecommender,  # type: ignore[arg-type]
        )

    @staticmethod
    def _switching_repo() -> FakeRepo:
        return FakeRepo(
            row(
                state="selecting",
                attempt_no=1,
                pending_direction="plateau",
                pending_direction_count=2,
            )
        )

    @pytest.mark.asyncio
    async def test_the_queue_is_refreshed_before_a_candidate_is_claimed(self) -> None:
        # After the claim it would be a batch late: the attempt would still
        # play whatever the trigger picked minutes ago.
        repo = self._switching_repo()
        executor = FakeExecutor()
        rerecommender = FakeRerecommender()

        await self._coordinator(repo, executor, rerecommender).on_tick(
            now=T0, session=playback(), samples=[], player=player()
        )

        assert rerecommender.order == ["refresh"]
        assert executor.calls
        assert rerecommender.calls[0]["attempt_no"] == 2

    @pytest.mark.asyncio
    async def test_a_landed_recommendation_supplies_the_attempt_context_id(self) -> None:
        repo = self._switching_repo()
        executor = FakeExecutor()

        await self._coordinator(repo, executor, FakeRerecommender()).on_tick(
            now=T0, session=playback(), samples=[], player=player()
        )

        assert executor.calls[0]["context_id"] == "int:attempt:2"

    @pytest.mark.asyncio
    async def test_a_timeout_keeps_the_trigger_context_id(self) -> None:
        # `recommendation_id` is derived from this, and the track about to play
        # came from the queue the trigger produced. Claiming an id for a decide
        # that never happened would make the audit lie.
        repo = self._switching_repo()
        executor = FakeExecutor()
        rerecommender = FakeRerecommender(outcome=RerecommendOutcome(result="timeout"))

        await self._coordinator(repo, executor, rerecommender).on_tick(
            now=T0, session=playback(), samples=[], player=player()
        )

        assert executor.calls[0]["context_id"] == "ctx-1"

    @pytest.mark.asyncio
    async def test_the_switch_still_happens_when_the_recommender_is_unreachable(
        self,
    ) -> None:
        repo = self._switching_repo()
        executor = FakeExecutor()
        rerecommender = FakeRerecommender(outcome=RerecommendOutcome(result="failed"))

        await self._coordinator(repo, executor, rerecommender).on_tick(
            now=T0, session=playback(), samples=[], player=player()
        )

        assert executor.calls[0]["attempt_no"] == 2
        assert repo.updates[-1].state == "playing"

    @pytest.mark.asyncio
    async def test_the_verdict_driving_this_switch_is_sent_with_the_history(
        self,
    ) -> None:
        # The outgoing track has not been closed yet -- the executor stops it
        # as part of the switch -- so it cannot be read back from the database.
        repo = self._switching_repo()
        repo.attempt_results = [("spotify:track:old", "worsening")]
        executor = FakeExecutor()
        rerecommender = FakeRerecommender()

        await self._coordinator(repo, executor, rerecommender).on_tick(
            now=T0, session=playback(), samples=[], player=player()
        )

        assert rerecommender.calls[0]["previous_results"] == [
            ("spotify:track:old", "worsening"),
            ("spotify:track:aaa", "plateau"),
        ]

    @pytest.mark.asyncio
    async def test_a_switch_with_no_confirmed_direction_judges_nothing(self) -> None:
        # `selecting` is the placeholder used when nothing confirmed the
        # switch. Recording it as a verdict would demote an artist on the
        # strength of a reading that was never made.
        repo = FakeRepo(row(state="selecting", attempt_no=1, pending_direction=None))
        executor = FakeExecutor()
        rerecommender = FakeRerecommender()

        await self._coordinator(repo, executor, rerecommender).on_tick(
            now=T0, session=playback(), samples=[], player=player()
        )

        assert rerecommender.calls[0]["previous_results"] == []

    @pytest.mark.asyncio
    async def test_outcomes_are_counted_so_the_two_paths_can_be_told_apart(
        self,
    ) -> None:
        repo = self._switching_repo()
        executor = FakeExecutor()
        rerecommender = FakeRerecommender(outcome=RerecommendOutcome(result="timeout"))
        coordinator = self._coordinator(repo, executor, rerecommender)

        await coordinator.on_tick(
            now=T0, session=playback(), samples=[], player=player()
        )

        status = coordinator.status()
        assert status["rerecommend_enabled"] is True
        assert status["rerecommend_results"] == {"timeout": 1}

    @pytest.mark.asyncio
    async def test_without_a_rerecommender_the_loop_is_exactly_phase_b(self) -> None:
        repo = self._switching_repo()
        executor = FakeExecutor()

        coordinator = InterventionCoordinator(
            repository=repo,  # type: ignore[arg-type]
            config=live_config(),
            executor=executor,  # type: ignore[arg-type]
        )
        await coordinator.on_tick(
            now=T0, session=playback(), samples=[], player=player()
        )

        assert executor.calls[0]["context_id"] == "ctx-1"
        assert repo.attempt_result_calls == []
        assert coordinator.status()["rerecommend_enabled"] is False
