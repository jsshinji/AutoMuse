"""Trigger suppression during an active intervention (Phase B / B6, D3).

Two layers, and the split is the point. The server decides, because the tension
bridge is one caller among several and a rule only it honours stops none of the
others. The bridge pre-check exists only to avoid a wasted round trip, so every
test here that breaks it asserts the trigger still gets posted.
"""

from __future__ import annotations

from dataclasses import replace
from datetime import UTC, datetime, timedelta
from typing import Any
from unittest.mock import AsyncMock
from uuid import UUID

import pytest

from app.infra.repositories.intervention_repository import (
    InterventionSessionRow,
    SessionUpdate,
)
from app.infra.settings import Settings
from app.services.decision_service import DecisionService
from app.services.intervention.starter import (
    AUTOMATIC_EVENTS,
    InterventionStarter,
    SuppressionDecision,
)
from builders import make_decision_request, make_recommender_response


T0 = datetime(2026, 9, 3, 12, 0, tzinfo=UTC)
SESSION_ID = UUID("aaaaaaaa-aaaa-aaaa-aaaa-aaaaaaaaaaaa")


def active_row(**overrides: Any) -> InterventionSessionRow:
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


class FakeRepo:
    def __init__(
        self,
        active: InterventionSessionRow | None = None,
        *,
        error: Exception | None = None,
    ) -> None:
        self.active = active
        self.error = error
        self.transitions: list[Any] = []
        self.advances: list[SessionUpdate] = []

    async def load_active(self, driver_id: str) -> InterventionSessionRow | None:
        if self.error is not None:
            raise self.error
        return self.active

    async def append_transition(self, transition: Any) -> bool:
        self.transitions.append(transition)
        return True

    async def advance(
        self,
        *,
        intervention_id: UUID,
        expected_version: int,
        update: SessionUpdate,
    ) -> int | None:
        if self.error is not None:
            raise self.error
        if (
            self.active is None
            or self.active.intervention_id != intervention_id
            or self.active.version != expected_version
        ):
            return None
        self.advances.append(update)
        new_version = expected_version + 1
        self.active = replace(
            self.active,
            state=update.state,
            version=new_version,
            end_reason=update.end_reason,
            completed_at_utc=update.completed_at_utc,
        )
        return new_version


def starter(repo: FakeRepo, *, enabled: bool = True) -> InterventionStarter:
    return InterventionStarter(
        repository=repo,  # type: ignore[arg-type]
        settings=Settings(_env_file=None, intervention_loop_enabled=enabled),  # type: ignore[call-arg]
    )


# --------------------------------------------------------------------------
# The authoritative layer
# --------------------------------------------------------------------------


class TestServerRule:
    @pytest.mark.asyncio
    async def test_trigger_reaps_expired_selecting_session_without_a_tick(self) -> None:
        repo = FakeRepo(active_row(state="selecting", attempt_no=0))
        decision = await starter(repo).evaluate_trigger(
            driver_id="driver_001", event_type="stress_high", now=T0 + timedelta(seconds=900)
        )
        assert not decision.suppress
        assert repo.advances[0].state == "handoff"
        assert repo.transitions[0].reason == "max_duration_reached"

    @pytest.mark.asyncio
    async def test_an_automatic_trigger_is_suppressed_while_a_session_runs(self) -> None:
        repo = FakeRepo(active_row())

        decision = await starter(repo).evaluate_trigger(
            driver_id="driver_001", event_type="stress_high", now=T0
        )

        assert decision.suppress is True
        assert decision.intervention_id == str(SESSION_ID)
        assert f"intervention_active:{SESSION_ID}" in decision.rule_hits
        assert "suppressed:no_play" in decision.rule_hits

    @pytest.mark.asyncio
    async def test_nothing_is_suppressed_without_an_active_session(self) -> None:
        decision = await starter(FakeRepo(None)).evaluate_trigger(
            driver_id="driver_001", event_type="stress_high", now=T0
        )

        assert decision.suppress is False
        assert decision.rule_hits == ()

    @pytest.mark.asyncio
    async def test_a_manual_request_cancels_the_old_session_without_suppression(
        self,
    ) -> None:
        """The driver's fresh choice replaces, rather than fights, the loop."""

        repo = FakeRepo(active_row())

        decision = await starter(repo).evaluate_trigger(
            driver_id="driver_001", event_type="manual_request", now=T0
        )

        assert decision.suppress is False
        assert len(repo.advances) == 1
        assert repo.advances[0].state == "cancelled"
        assert repo.advances[0].end_reason == "user_manual_request"
        assert repo.advances[0].completed_at_utc == T0
        assert repo.active is not None
        assert repo.active.state == "cancelled"
        assert len(repo.transitions) == 1
        transition = repo.transitions[0]
        assert transition.event_type == "transition"
        assert transition.from_state == "playing"
        assert transition.to_state == "cancelled"
        assert transition.reason == "manual_request"

    @pytest.mark.asyncio
    async def test_a_manual_request_without_an_active_session_is_untouched(self) -> None:
        repo = FakeRepo(None)

        decision = await starter(repo).evaluate_trigger(
            driver_id="driver_001", event_type="manual_request", now=T0
        )

        assert decision.suppress is False
        assert repo.advances == []
        assert repo.transitions == []

    @pytest.mark.asyncio
    @pytest.mark.parametrize("event", sorted(AUTOMATIC_EVENTS))
    async def test_every_automatic_event_is_covered(self, event: str) -> None:
        decision = await starter(FakeRepo(active_row())).evaluate_trigger(
            driver_id="driver_001", event_type=event, now=T0
        )
        assert decision.suppress is True

    @pytest.mark.asyncio
    async def test_the_loop_being_off_suppresses_nothing(self) -> None:
        decision = await starter(FakeRepo(active_row()), enabled=False).evaluate_trigger(
            driver_id="driver_001", event_type="stress_high", now=T0
        )

        assert decision.suppress is False

    @pytest.mark.asyncio
    async def test_a_read_failure_does_not_suppress(self) -> None:
        """Being unable to check is not a reason to stop recommending music."""

        repo = FakeRepo(error=RuntimeError("db down"))

        decision = await starter(repo).evaluate_trigger(
            driver_id="driver_001", event_type="stress_high", now=T0
        )

        assert decision.suppress is False


class TestEscalationAudit:
    @pytest.mark.asyncio
    async def test_the_suppressed_trigger_is_recorded(self) -> None:
        repo = FakeRepo(active_row(state="verifying", attempt_no=2))

        await starter(repo).evaluate_trigger(
            driver_id="driver_001", event_type="stress_high", fusion_level=5, now=T0
        )

        transition = repo.transitions[0]
        assert transition.event_type == "escalation_observed"
        # It changes nothing; recording it is the whole point.
        assert transition.from_state == transition.to_state == "verifying"
        assert transition.reason == "suppressed_trigger:stress_high"
        assert transition.attempt_no == 2
        assert transition.fusion_window["trigger_fusion_level"] == 5

    @pytest.mark.asyncio
    async def test_the_audit_does_not_advance_the_state_machine(self) -> None:
        """Using an escalation to switch early is an obvious idea and an
        unvalidated control rule. Phase D can answer it from this data."""

        repo = FakeRepo(active_row())

        await starter(repo).evaluate_trigger(
            driver_id="driver_001", event_type="stress_high", now=T0
        )

        assert len(repo.transitions) == 1
        assert repo.transitions[0].suggested_action is None


# --------------------------------------------------------------------------
# The response the suppressed trigger produces
# --------------------------------------------------------------------------


def _service(*, suppressed: bool) -> DecisionService:
    svc = DecisionService()
    svc._recommender = AsyncMock()
    svc._recommender.decide = AsyncMock(return_value=make_recommender_response())
    svc._repo = AsyncMock()
    svc._repo.save_snapshot_and_items = AsyncMock(return_value=None)
    svc._intervention = AsyncMock()
    svc._intervention.evaluate_trigger = AsyncMock(
        return_value=SuppressionDecision(
            suppress=suppressed,
            intervention_id=str(SESSION_ID) if suppressed else None,
            rule_hits=(
                (f"intervention_active:{SESSION_ID}", "suppressed:no_play")
                if suppressed
                else ()
            ),
        )
    )
    svc._intervention.open = AsyncMock(return_value=None)
    return svc


class TestSuppressedResponse:
    @pytest.mark.asyncio
    @pytest.mark.parametrize("event", ["stress_high", "fatigue_high", "continuous_drive_long"])
    async def test_operator_replaces_selecting_session_and_preserves_event(self, event: str) -> None:
        now = datetime.now(UTC)
        repo = FakeRepo(active_row(
            state="selecting", attempt_no=0, started_at_utc=now,
            deadline_at_utc=now + timedelta(minutes=15),
        ))
        svc = _service(suppressed=False)
        svc._intervention = starter(repo)
        svc._intervention.open = AsyncMock()
        request = make_decision_request(event_type=event)
        request.trigger_source = "operator"
        response = await svc.decide(request)
        assert response.playback_action.action == "play"
        assert repo.advances[0].end_reason == "user_manual_request"
        assert repo.transitions[0].from_state == "selecting"
        assert svc._recommender.decide.await_args.args[0].event_type == event
        assert svc._repo.save_snapshot_and_items.await_args.kwargs["event_type"] == event
        svc._intervention.open.assert_awaited_once()

    @pytest.mark.asyncio
    @pytest.mark.parametrize("case", ["unsafe_scene", "recommend_only", "disallowed", "empty"])
    async def test_operator_without_playback_does_not_take_over(self, case: str) -> None:
        svc = _service(suppressed=False)
        request = make_decision_request(
            event_type="unsafe_scene" if case == "unsafe_scene" else "stress_high",
            execution_mode="recommend_only" if case == "recommend_only" else "autoplay",
            autoplay_allowed=case != "disallowed",
        )
        request.trigger_source = "operator"
        if case == "empty":
            svc._recommender.decide.side_effect = RuntimeError("offline")
        response = await svc.decide(request)
        assert response.playback_action.action == "none"
        svc._intervention.evaluate_trigger.assert_awaited_once_with(
            driver_id="driver_001", event_type=request.event_type
        )
        svc._intervention.open.assert_not_awaited()

    @pytest.mark.asyncio
    async def test_playback_is_not_suggested(self) -> None:
        svc = _service(suppressed=True)

        resp = await svc.decide(
            make_decision_request(execution_mode="autoplay", autoplay_allowed=True)
        )

        assert resp.playback_action.action == "none"
        assert resp.playback_action.autoplay is False

    @pytest.mark.asyncio
    async def test_candidates_are_still_returned(self) -> None:
        """For display and debugging. Only starting playback is held back."""

        resp = await _service(suppressed=True).decide(make_decision_request())

        assert resp.recommendations != []

    @pytest.mark.asyncio
    async def test_degraded_stays_false(self) -> None:
        """This is a policy suppression, not a failure. Marking it degraded
        would pollute the alerting that watches that flag."""

        resp = await _service(suppressed=True).decide(make_decision_request())

        assert resp.degraded is False

    @pytest.mark.asyncio
    async def test_the_reason_is_visible_to_the_caller(self) -> None:
        resp = await _service(suppressed=True).decide(make_decision_request())

        assert resp.trace is not None
        assert f"intervention_active:{SESSION_ID}" in resp.trace.rule_hits
        assert "suppressed:no_play" in resp.trace.rule_hits

    @pytest.mark.asyncio
    async def test_no_second_session_is_opened(self) -> None:
        svc = _service(suppressed=True)

        await svc.decide(make_decision_request())

        svc._intervention.open.assert_not_awaited()

    @pytest.mark.asyncio
    async def test_an_unsuppressed_trigger_is_untouched(self) -> None:
        svc = _service(suppressed=False)

        resp = await svc.decide(
            make_decision_request(execution_mode="autoplay", autoplay_allowed=True)
        )

        assert resp.playback_action.action == "play"
        assert not any(h.startswith("suppressed:") for h in (resp.trace.rule_hits or []))
        svc._intervention.open.assert_awaited_once()

    @pytest.mark.asyncio
    async def test_manual_request_is_allowed_and_opens_a_fresh_session(self) -> None:
        svc = _service(suppressed=False)

        resp = await svc.decide(
            make_decision_request(
                event_type="manual_request",
                execution_mode="autoplay",
                autoplay_allowed=True,
            )
        )

        assert resp.playback_action.action == "play"
        svc._intervention.evaluate_trigger.assert_awaited_once_with(
            driver_id="driver_001",
            event_type="manual_request",
        )
        svc._intervention.open.assert_awaited_once()

    @pytest.mark.asyncio
    async def test_a_failing_check_never_fails_the_recommendation(self) -> None:
        svc = _service(suppressed=False)
        svc._intervention.evaluate_trigger = AsyncMock(side_effect=RuntimeError("boom"))

        resp = await svc.decide(
            make_decision_request(execution_mode="autoplay", autoplay_allowed=True)
        )

        assert resp.playback_action.action == "play"
        assert resp.degraded is False


# --------------------------------------------------------------------------
# The bridge pre-check, which is only an optimisation
# --------------------------------------------------------------------------


class TestBridgePreCheck:
    @pytest.mark.asyncio
    async def test_an_active_session_skips_the_post(self) -> None:
        from tools.tension_bridge import _intervention_is_running

        class Client:
            async def is_intervention_active(self, driver_id: str) -> bool:
                return True

        assert await _intervention_is_running(Client(), "driver_001") is True

    @pytest.mark.asyncio
    async def test_a_failing_check_posts_anyway(self) -> None:
        """The server suppresses on its own, so reading an error as "nothing is
        running" is the safe direction."""

        from tools.tension_bridge import _intervention_is_running

        class Client:
            async def is_intervention_active(self, driver_id: str) -> bool:
                raise RuntimeError("backend unreachable")

        assert await _intervention_is_running(Client(), "driver_001") is False

    @pytest.mark.asyncio
    async def test_no_client_posts_anyway(self) -> None:
        from tools.tension_bridge import _intervention_is_running

        assert await _intervention_is_running(None, "driver_001") is False

    @pytest.mark.asyncio
    async def test_a_disabled_loop_is_not_read_as_active(self) -> None:
        """`enabled: false` and `active: false` are different answers, and only
        the second one can change on its own."""

        import httpx

        from tools.tension_bridge import InterventionStateClient

        client = InterventionStateClient(base_url="http://backend", timeout_ms=1000)

        class FakeResponse:
            status_code = 200

            def raise_for_status(self) -> None:
                return None

            def json(self) -> dict[str, Any]:
                return {"enabled": False, "active": False}

        class FakeClient:
            def __init__(self, *args: Any, **kwargs: Any) -> None:
                pass

            async def __aenter__(self) -> "FakeClient":
                return self

            async def __aexit__(self, *args: Any) -> None:
                return None

            async def get(self, *args: Any, **kwargs: Any) -> FakeResponse:
                return FakeResponse()

        original = httpx.AsyncClient
        httpx.AsyncClient = FakeClient  # type: ignore[misc]
        try:
            assert await client.is_intervention_active("driver_001") is False
        finally:
            httpx.AsyncClient = original  # type: ignore[misc]
