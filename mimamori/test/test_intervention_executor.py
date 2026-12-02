"""Playback executor tests (Phase B / B4).

The executor is the only part of the loop that acts, so what is asserted here
is mostly ordering and what happens when a command fails.
"""

from __future__ import annotations

from typing import Any
from uuid import UUID

import pytest

from app.infra.repositories.intervention_repository import ClaimedCandidate
from app.services.intervention.executor import InterventionExecutor


INTERVENTION_ID = UUID("77777777-7777-7777-7777-777777777777")


class FakeResponse:
    def __init__(self, result: str = "ok", message: str | None = None) -> None:
        self.result = result
        self.message = message


class FakePlayback:
    def __init__(
        self,
        response: Any = None,
        error: Exception | None = None,
        timeline: list[tuple[str, Any]] | None = None,
    ) -> None:
        self.response = response or FakeResponse()
        self.error = error
        self.requests: list[Any] = []
        self.bindings: list[Any] = []
        self.timeline = timeline

    async def execute(self, payload: Any, *, binding: Any = None) -> Any:
        self.requests.append(payload)
        self.bindings.append(binding)
        if self.timeline is not None:
            self.timeline.append(("play", payload))
        if self.error is not None:
            raise self.error
        return self.response


class FakeObservation:
    def __init__(
        self,
        *,
        stop_error: Exception | None = None,
        timeline: list[tuple[str, Any]] | None = None,
    ) -> None:
        self.stop_error = stop_error
        self.events: list[tuple[str, Any]] = []
        self.timeline = timeline

    async def report_stop(
        self,
        *,
        end_reason: str,
        position_ms: int | None = None,
        policy_switch_reason: str | None = None,
    ) -> bool:
        event = (end_reason, position_ms, policy_switch_reason)
        self.events.append(("stop", event))
        if self.timeline is not None:
            self.timeline.append(("stop", event))
        if self.stop_error is not None:
            raise self.stop_error
        return True

    def note_system_playback(self, track_id: str | None, *, binding: Any = None) -> None:
        self.events.append(("note", (track_id, binding)))


class FakeRepo:
    def __init__(self, claimed: ClaimedCandidate | None) -> None:
        self.claimed = claimed
        self.claims: list[dict[str, Any]] = []
        self.releases: list[dict[str, Any]] = []
        self.release_result = True

    async def claim_next_candidate(
        self, *, intervention_id: UUID, attempt_no: int
    ) -> ClaimedCandidate | None:
        self.claims.append({"intervention_id": intervention_id, "attempt_no": attempt_no})
        return self.claimed

    async def release_candidate(self, *, intervention_id: UUID, track_id: str) -> bool:
        self.releases.append({"intervention_id": intervention_id, "track_id": track_id})
        return self.release_result


def executor(
    *,
    repo: FakeRepo,
    playback: FakePlayback | None = None,
    observation: FakeObservation | None = None,
) -> InterventionExecutor:
    return InterventionExecutor(
        playback=playback or FakePlayback(),  # type: ignore[arg-type]
        observation=observation,  # type: ignore[arg-type]
        repository=repo,  # type: ignore[arg-type]
    )


async def switch(instance: InterventionExecutor, **overrides: Any) -> Any:
    kwargs: dict[str, Any] = {
        "intervention_id": INTERVENTION_ID,
        "driver_id": "driver_001",
        "context_id": "ctx-1",
        "target_effect": "calm_down",
        "attempt_no": 2,
        "device_id": "device-1",
        "position_ms": 95_000,
        "switch_reason": "plateau",
    }
    kwargs.update(overrides)
    return await instance.switch(**kwargs)


def claimed(track_id: str = "t2", rank: int = 1, remaining: int = 1) -> ClaimedCandidate:
    return ClaimedCandidate(track_id=track_id, rank=rank, remaining=remaining)


class TestOrdering:
    @pytest.mark.asyncio
    async def test_the_outgoing_session_is_closed_before_the_new_one_starts(self) -> None:
        """If the play command went first the tracker would infer `replaced`,
        which scoring short-circuits to `unknown` -- discarding the very signal
        section 9.2 exists to keep."""

        timeline: list[tuple[str, Any]] = []
        observation = FakeObservation(timeline=timeline)
        result = await switch(
            executor(
                repo=FakeRepo(claimed()),
                playback=FakePlayback(timeline=timeline),
                observation=observation,
            )
        )

        assert result.ok is True
        kinds = [kind for kind, _ in timeline]
        assert kinds == ["stop", "play"]

    @pytest.mark.asyncio
    async def test_the_stop_reports_policy_switch_and_the_position(self) -> None:
        observation = FakeObservation()
        await switch(
            executor(repo=FakeRepo(claimed()), observation=observation),
            position_ms=123_000,
        )

        assert observation.events[0] == (
            "stop",
            ("policy_switch", 123_000, "plateau"),
        )

    @pytest.mark.asyncio
    async def test_the_binding_travels_with_the_command(self) -> None:
        """So the resulting session is attributed to this attempt rather than
        matched back later by track id."""

        observation = FakeObservation()
        playback = FakePlayback()
        await switch(
            executor(
                repo=FakeRepo(claimed("t2")),
                playback=playback,
                observation=observation,
            ),
            attempt_no=3,
        )

        binding = playback.bindings[0]
        assert playback.requests[0].track_id == "t2"
        assert binding.intervention_id == INTERVENTION_ID
        assert binding.attempt_no == 3
        assert binding.context_id == "ctx-1"
        assert binding.driver_id == "driver_001"
        assert binding.target_effect == "calm_down"


class TestCommand:
    @pytest.mark.asyncio
    async def test_the_claimed_track_is_played_on_the_known_device(self) -> None:
        playback = FakePlayback()
        await switch(
            executor(repo=FakeRepo(claimed("t2")), playback=playback),
            device_id="web-sdk-1",
        )

        request = playback.requests[0]
        assert request.action == "play"
        assert request.track_id == "t2"
        assert request.device_id == "web-sdk-1"
        assert request.driver_id == "driver_001"

    @pytest.mark.asyncio
    async def test_the_idempotency_key_is_per_attempt(self) -> None:
        """Two ticks that both decide to switch must produce one command."""

        playback = FakePlayback()
        await switch(executor(repo=FakeRepo(claimed()), playback=playback), attempt_no=2)

        assert playback.requests[0].idempotency_key == f"{INTERVENTION_ID}:2:play"

    @pytest.mark.asyncio
    async def test_the_remaining_count_comes_back_for_the_caller(self) -> None:
        result = await switch(executor(repo=FakeRepo(claimed(remaining=0))))

        assert result.remaining == 0
        assert result.track_id == "t2"


class TestFailures:
    @pytest.mark.asyncio
    async def test_no_device_stops_nothing(self) -> None:
        """Leaving the driver in silence because there was nowhere to send the
        next track would be worse than not switching."""

        repo = FakeRepo(claimed())
        observation = FakeObservation()
        result = await switch(
            executor(repo=repo, observation=observation), device_id=None
        )

        assert result.result == "no_device"
        assert repo.claims == []
        assert observation.events == []

    @pytest.mark.asyncio
    async def test_an_empty_queue_stops_nothing(self) -> None:
        observation = FakeObservation()
        result = await switch(executor(repo=FakeRepo(None), observation=observation))

        assert result.result == "queue_empty"
        assert observation.events == []

    @pytest.mark.asyncio
    async def test_a_failed_command_hands_the_candidate_back(self) -> None:
        """A transient device error must not burn one of only three attempts on
        a track that never played a note."""

        repo = FakeRepo(claimed("t2"))
        result = await switch(
            executor(repo=repo, playback=FakePlayback(FakeResponse(result="failed")))
        )

        assert result.result == "failed"
        assert repo.releases == [
            {"intervention_id": INTERVENTION_ID, "track_id": "t2"}
        ]

    @pytest.mark.asyncio
    async def test_a_raising_command_also_hands_the_candidate_back(self) -> None:
        repo = FakeRepo(claimed("t2"))
        result = await switch(
            executor(repo=repo, playback=FakePlayback(error=RuntimeError("boom")))
        )

        assert result.result == "failed"
        assert repo.releases != []

    @pytest.mark.asyncio
    async def test_an_idempotency_conflict_is_treated_as_a_failure(self) -> None:
        """PlaybackService reports a duplicate as result='failed'. Treating it
        as success would report a switch that did not happen."""

        repo = FakeRepo(claimed())
        result = await switch(
            executor(
                repo=repo,
                playback=FakePlayback(
                    FakeResponse(result="failed", message="idempotency conflict")
                ),
            )
        )

        assert result.ok is False
        assert repo.releases != []

    @pytest.mark.asyncio
    async def test_a_failing_stop_does_not_abort_the_switch(self) -> None:
        """Losing one learning signal beats leaving a track playing that the
        driver is not responding to."""

        playback = FakePlayback()
        result = await switch(
            executor(
                repo=FakeRepo(claimed()),
                playback=playback,
                observation=FakeObservation(stop_error=RuntimeError("no session")),
            )
        )

        assert result.ok is True
        assert playback.requests != []

    @pytest.mark.asyncio
    async def test_a_release_failure_is_reported_not_raised(self) -> None:
        repo = FakeRepo(claimed())
        repo.release_result = False

        result = await switch(
            executor(repo=repo, playback=FakePlayback(FakeResponse(result="failed")))
        )

        assert result.result == "failed"


class TestHandoff:
    @pytest.mark.asyncio
    async def test_handoff_sends_no_command(self) -> None:
        """Decision D7: Phase B records it and does nothing else."""

        playback = FakePlayback()
        observation = FakeObservation()
        instance = executor(
            repo=FakeRepo(claimed()), playback=playback, observation=observation
        )

        await instance.handoff(intervention_id=INTERVENTION_ID, reason="budget")

        assert playback.requests == []
        assert observation.events == []


class TestWithoutObservation:
    @pytest.mark.asyncio
    async def test_the_switch_still_works_without_an_observer(self) -> None:
        """Only reachable when observation is off, in which case there is no
        session to close and nothing to bind."""

        playback = FakePlayback()
        result = await switch(
            executor(repo=FakeRepo(claimed()), playback=playback, observation=None)
        )

        assert result.ok is True
        assert playback.requests != []
