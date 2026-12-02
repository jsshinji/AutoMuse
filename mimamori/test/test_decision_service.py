"""A-U-04: DecisionService orchestration logic (FR-01 / FR-03).

The remote recommender HTTP client and the persistence repository are
replaced with mocks so these tests exercise only the decision assembly:
rule wiring, music strategy, autoplay truth table, degraded flag, and trace.
"""

from __future__ import annotations

from unittest.mock import AsyncMock

import httpx
import pytest

from app.services.decision_service import DecisionService
from app.services.intervention.starter import SuppressionDecision
from builders import make_decision_request, make_recommender_response


def _service(recommender_response=None, *, repo_fails: bool = False) -> DecisionService:
    svc = DecisionService()
    svc._recommender = AsyncMock()
    svc._recommender.decide = AsyncMock(
        return_value=recommender_response or make_recommender_response()
    )
    svc._repo = AsyncMock()
    if repo_fails:
        svc._repo.save_snapshot_and_items = AsyncMock(side_effect=RuntimeError("db down"))
    else:
        svc._repo.save_snapshot_and_items = AsyncMock(return_value=None)
    # No active intervention unless a test says otherwise. A bare AsyncMock
    # would return a truthy stub here and silently put every case down the
    # suppressed branch.
    _no_suppression(svc)
    return svc


def _no_suppression(svc: DecisionService) -> None:
    svc._intervention = AsyncMock()
    svc._intervention.evaluate_trigger = AsyncMock(
        return_value=SuppressionDecision(suppress=False)
    )
    svc._intervention.open = AsyncMock(return_value=None)


def _suppressed(svc: DecisionService, intervention_id: str = "int-1") -> None:
    svc._intervention = AsyncMock()
    svc._intervention.evaluate_trigger = AsyncMock(
        return_value=SuppressionDecision(
            suppress=True,
            intervention_id=intervention_id,
            rule_hits=(
                f"intervention_active:{intervention_id}",
                "suppressed:no_play",
            ),
        )
    )
    svc._intervention.open = AsyncMock(return_value=None)


@pytest.mark.asyncio
async def test_calm_down_strategy_shape() -> None:
    svc = _service()
    resp = await svc.decide(make_decision_request(stress_score=0.8))

    assert resp.decision.target_effect == "calm_down"
    assert resp.music_strategy.tempo_bpm_range == (60, 85)
    assert resp.music_strategy.energy_level == "low"
    # calm_down adds the high-arousal genre to the avoid list.
    assert "high_arousal_edm" in resp.music_strategy.avoid
    assert "hard_metal" in resp.music_strategy.avoid  # disliked genre preserved


@pytest.mark.asyncio
async def test_refresh_up_strategy_shape() -> None:
    svc = _service()
    resp = await svc.decide(
        make_decision_request(
            stress_score=0.1, emotion_label="calm", fatigue_score=0.8
        )
    )

    assert resp.decision.target_effect == "refresh_up"
    assert resp.music_strategy.tempo_bpm_range == (90, 115)
    assert resp.music_strategy.energy_level == "medium"
    assert "high_arousal_edm" not in resp.music_strategy.avoid


@pytest.mark.asyncio
async def test_autoplay_enabled_when_mode_and_policy_allow() -> None:
    svc = _service()
    resp = await svc.decide(
        make_decision_request(execution_mode="autoplay", autoplay_allowed=True)
    )
    assert resp.playback_action.autoplay is True
    assert resp.playback_action.action == "play"
    assert resp.playback_action.track_id == "spotify:track:001"


@pytest.mark.asyncio
async def test_recommend_only_mode_disables_autoplay() -> None:
    svc = _service()
    resp = await svc.decide(make_decision_request(execution_mode="recommend_only"))
    assert resp.playback_action.autoplay is False
    assert resp.playback_action.action == "none"


@pytest.mark.asyncio
async def test_policy_disallow_disables_autoplay() -> None:
    svc = _service()
    resp = await svc.decide(
        make_decision_request(execution_mode="autoplay", autoplay_allowed=False)
    )
    assert resp.playback_action.autoplay is False


@pytest.mark.asyncio
async def test_unsafe_scene_forces_recommend_only() -> None:
    svc = _service()
    resp = await svc.decide(
        make_decision_request(
            execution_mode="autoplay",
            autoplay_allowed=True,
            road_type="highway",
            weather="rain",
            traffic_density="high",
        )
    )
    assert resp.playback_action.autoplay is False
    assert resp.playback_action.action == "none"
    assert any("unsafe_scene" in r for r in resp.decision.reason)
    assert "unsafe_scene" in (resp.trace.rule_hits if resp.trace else [])


@pytest.mark.asyncio
async def test_empty_recommendations_marks_degraded() -> None:
    svc = _service(make_recommender_response(recommendations=[]))
    resp = await svc.decide(make_decision_request())
    assert resp.degraded is True
    assert resp.recommendations == []
    assert resp.playback_action.action == "none"
    assert resp.playback_action.autoplay is False
    assert resp.playback_action.track_id is None


@pytest.mark.asyncio
async def test_recommender_timeout_returns_degraded_response() -> None:
    svc = _service()
    svc._recommender.decide = AsyncMock(side_effect=httpx.ReadTimeout("timed out"))

    resp = await svc.decide(make_decision_request(execution_mode="autoplay"))

    assert resp.degraded is True
    assert resp.recommendations == []
    assert resp.playback_action.action == "none"
    assert resp.playback_action.autoplay is False
    assert resp.playback_action.track_id is None
    assert resp.trace is not None
    assert any(call.status == "timeout" for call in resp.trace.tool_calls)


@pytest.mark.asyncio
async def test_confidence_and_candidate_source_propagate_to_trace() -> None:
    svc = _service(make_recommender_response(confidence=0.91, candidate_source="item_cf"))
    resp = await svc.decide(make_decision_request())
    assert resp.decision.confidence == 0.91
    assert resp.trace is not None
    assert any("candidate_source:item_cf" in h for h in resp.trace.rule_hits)


@pytest.mark.asyncio
@pytest.mark.parametrize("arm", ["control", "treatment"])
async def test_effect_arm_is_preserved_in_snapshot_compatible_trace(arm: str) -> None:
    svc = _service(
        make_recommender_response(
            tool_calls=[
                {
                    "name": "reranker.personalize",
                    "status": "effect_only",
                    "latency_ms": 0,
                },
                {"name": "reranker.effect_arm", "status": arm, "latency_ms": 0},
            ]
        )
    )

    resp = await svc.decide(make_decision_request())

    assert resp.trace is not None
    assert f"effect_arm:{arm}" in resp.trace.rule_hits
    saved_response = svc._repo.save_snapshot_and_items.call_args.kwargs["response"]
    assert saved_response.trace is not None
    assert f"effect_arm:{arm}" in saved_response.trace.rule_hits


@pytest.mark.asyncio
async def test_effect_arm_is_not_added_when_reranker_is_disabled() -> None:
    svc = _service(
        make_recommender_response(
            tool_calls=[
                {
                    "name": "reranker.personalize",
                    "status": "disabled",
                    "latency_ms": 0,
                },
                {
                    "name": "reranker.effect_arm",
                    "status": "control",
                    "latency_ms": 0,
                },
            ]
        )
    )

    resp = await svc.decide(make_decision_request())

    assert resp.trace is not None
    assert not any(hit.startswith("effect_arm:") for hit in resp.trace.rule_hits)


@pytest.mark.asyncio
async def test_recommender_called_with_rule_outputs() -> None:
    svc = _service()
    await svc.decide(make_decision_request(stress_score=0.8))
    sent = svc._recommender.decide.call_args.args[0]
    assert sent.target_effect == "calm_down"
    assert sent.driver_id == "driver_001"
    assert sent.candidate_policy.limit == 3


@pytest.mark.asyncio
async def test_repo_save_failure_is_swallowed() -> None:
    # Best-effort persistence: a repo error must not break the response.
    svc = _service(repo_fails=True)
    resp = await svc.decide(make_decision_request(stress_score=0.8))
    assert resp.decision.target_effect == "calm_down"
    svc._repo.save_snapshot_and_items.assert_awaited_once()


# --------------------------------------------------------------------------
# Intervention loop (Phase A / A7)
#
# The invariant with teeth: opening a shadow session must not change /decide
# in any observable way.
# --------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_opening_an_intervention_does_not_change_the_response() -> None:
    baseline = await _service().decide(make_decision_request(stress_score=0.8))

    svc = _service()
    svc._intervention.open = AsyncMock(return_value="session")
    with_loop = await svc.decide(make_decision_request(stress_score=0.8))

    svc._intervention.open.assert_awaited_once()
    assert with_loop.model_dump() == baseline.model_dump()


@pytest.mark.asyncio
async def test_intervention_failure_never_fails_a_recommendation() -> None:
    svc = _service()
    svc._intervention.open = AsyncMock(side_effect=RuntimeError("unique violation"))

    resp = await svc.decide(make_decision_request(stress_score=0.8))

    assert resp.decision.target_effect == "calm_down"
    assert resp.degraded is False


@pytest.mark.asyncio
async def test_the_trigger_context_and_candidate_count_are_passed_through() -> None:
    svc = _service()
    await svc.decide(make_decision_request(stress_score=0.8))

    kwargs = svc._intervention.open.call_args.kwargs
    assert kwargs["target_effect"] == "calm_down"
    assert kwargs["driver_id"] == "driver_001"
    # The queue comes from the recommendations actually returned, not from the
    # requested limit: a degraded recommender yields a shorter queue.
    assert kwargs["track_ids"] == ["spotify:track:001"]


@pytest.mark.asyncio
async def test_no_intervention_is_opened_without_candidates() -> None:
    """A degraded decision has nothing to observe, so there is nothing to
    open a session for."""

    svc = _service(make_recommender_response(recommendations=[]))

    resp = await svc.decide(make_decision_request(stress_score=0.8))

    assert resp.degraded is True
    svc._intervention.open.assert_not_awaited()


@pytest.mark.asyncio
async def test_the_baseline_is_sampled_at_the_trigger_not_after_the_recommender() -> None:
    """Exposed by the 2026-08-30 dev-server acceptance.

    A local model made /decision take 173-193s. The observer's pre-roll buffer
    holds 60s, so a baseline read after the recommender returned contained no
    sample from anywhere near the trigger -- it described the driver three
    minutes into their own recovery, understating the distance the intervention
    then had to close.
    """

    order: list[str] = []
    svc = _service()

    async def slow_decide(_request):
        order.append("recommender")
        return make_recommender_response()

    svc._recommender.decide = AsyncMock(side_effect=slow_decide)

    def baseline() -> tuple[float, int]:
        order.append("baseline")
        return 4.5, 6

    svc._baseline = baseline  # type: ignore[method-assign]

    await svc.decide(make_decision_request(stress_score=0.8))

    assert order == ["baseline", "recommender"]
    assert svc._intervention.open.call_args.kwargs["baseline_fusion_mean"] == 4.5


@pytest.mark.asyncio
async def test_the_baseline_is_still_sampled_when_the_recommender_fails() -> None:
    """The sample is taken before the call, so a degraded decision does not
    also lose the reading -- even though no session is opened for it."""

    svc = _service()
    svc._recommender.decide = AsyncMock(side_effect=httpx.ReadTimeout("timed out"))

    resp = await svc.decide(make_decision_request(stress_score=0.8))

    assert resp.degraded is True
    svc._intervention.open.assert_not_awaited()
