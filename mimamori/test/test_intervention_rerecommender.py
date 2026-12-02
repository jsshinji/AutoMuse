"""Context-aware re-recommendation (Phase C / C1, C5).

Two properties carry most of the weight here. First, nothing this module does
may fail a switch: a timeout, a transport error, an empty response or a session
with no stored driving context all have to end with the caller playing the
local queue. Second, the per-attempt ``context_id`` is only claimed when a
recommendation really happened under it, because ``recommendation_id`` is
derived from it and is followed downstream.
"""

from __future__ import annotations

import asyncio
from datetime import datetime, timedelta, timezone
from typing import Any
from uuid import UUID

import pytest

from app.infra.repositories.intervention_repository import InterventionSessionRow
from app.schemas.recommender_service_models import (
    RecommendationCandidate,
    RecommendationDecideRequest,
    RecommendationDecideResponse,
)
from app.services.intervention.rerecommender import (
    InterventionRerecommender,
    attempt_context_id,
)


INTERVENTION_ID = UUID("88888888-8888-8888-8888-888888888888")
T0 = datetime(2026, 9, 1, 12, 0, tzinfo=timezone.utc)


def decide_request_payload(**overrides: Any) -> dict[str, Any]:
    payload: dict[str, Any] = {
        "request_id": "ctx-trigger",
        "context_id": "ctx-trigger",
        "driver_id": "driver_001",
        "target_effect": "calm_down",
        "event_type": "stress_high",
        "safety_context": {
            "unsafe_scene": False,
            "avoid_high_arousal": True,
            "autoplay_allowed": True,
        },
        "music_preferences": {
            "preferred_genres": ["jazz"],
            "disliked_genres": ["hard_metal"],
            "familiar_artists": ["artist_a"],
        },
        "state_summary": {
            "emotion_label": "anxious",
            "emotion_score": 0.7,
            "fatigue_score": 0.2,
            "stress_score": 0.8,
            "heart_rate_bpm": 95,
        },
        "driving_summary": {
            "road_type": "highway",
            "traffic_density": "moderate",
            "speed_kmh": 90.0,
            "continuous_drive_min": 60,
            "weather": "light_rain",
            "cabin_mode": "normal",
            "local_time": "19:20",
        },
        "candidate_policy": {"limit": 3},
    }
    payload.update(overrides)
    return payload


def session(**overrides: Any) -> InterventionSessionRow:
    base: dict[str, Any] = {
        "intervention_id": INTERVENTION_ID,
        "driver_id": "driver_001",
        "trigger_context_id": "ctx-trigger",
        "state": "selecting",
        "version": 3,
        "started_at_utc": T0,
        "deadline_at_utc": T0 + timedelta(seconds=900),
        "target_effect": "calm_down",
        "target_low": 1.0,
        "target_high": 2.0,
        "target_rule_version": "band-v1",
        "baseline_fusion_mean": 4.5,
        "baseline_n": 6,
        "current_fusion_mean": 4.2,
        "current_distance": 2.2,
        "previous_distance": 2.4,
        "attempt_no": 1,
        "max_attempts": 3,
        "consecutive_unknown": 0,
        "verify_rebounds": 0,
        "pending_direction": "plateau",
        "pending_direction_count": 2,
        "target_entered_at_utc": None,
        "suspended_at_utc": None,
        "last_evaluated_at_utc": T0,
        "last_switch_at_utc": T0,
        "candidates_remaining": 1,
        "tension_session_id": None,
        "end_reason": None,
        "completed_at_utc": None,
        "last_device_id": "web-sdk-1",
        "metadata": {"decide_request": decide_request_payload()},
    }
    base.update(overrides)
    return InterventionSessionRow(**base)


class FakeSettings:
    def __init__(
        self,
        *,
        enabled: bool = True,
        timeout_ms: int = 10_000,
        limit: int = 3,
    ) -> None:
        self.intervention_rerecommend_enabled = enabled
        self.intervention_rerecommend_timeout_ms = timeout_ms
        self.intervention_rerecommend_limit = limit


class FakeRecommender:
    def __init__(
        self,
        *,
        track_ids: list[str] | None = None,
        error: Exception | None = None,
        delay_sec: float = 0.0,
        degraded: bool = False,
    ) -> None:
        self.track_ids = track_ids if track_ids is not None else ["spotify:track:new"]
        self.error = error
        self.delay_sec = delay_sec
        self.degraded = degraded
        self.requests: list[RecommendationDecideRequest] = []

    async def decide(
        self, request: RecommendationDecideRequest
    ) -> RecommendationDecideResponse:
        self.requests.append(request)
        if self.delay_sec:
            await asyncio.sleep(self.delay_sec)
        if self.error is not None:
            raise self.error
        return RecommendationDecideResponse(
            request_id=request.request_id,
            recommendation_id=f"rec-{request.context_id}",
            candidate_source="item_cf",
            degraded=self.degraded,
            confidence=0.8,
            recommendations=[
                RecommendationCandidate(
                    track_id=track_id,
                    title="Title",
                    artist="artist_b",
                    score=0.9,
                    why="because",
                )
                for track_id in self.track_ids
            ],
        )


class FakeRepository:
    def __init__(self, appended: int = 1) -> None:
        self.appended = appended
        self.calls: list[dict[str, Any]] = []

    async def insert_candidates(
        self,
        *,
        intervention_id: UUID,
        track_ids: list[str],
        source: str = "initial",
    ) -> int:
        self.calls.append(
            {
                "intervention_id": intervention_id,
                "track_ids": track_ids,
                "source": source,
            }
        )
        return self.appended


def build(
    *,
    recommender: FakeRecommender | None = None,
    repository: FakeRepository | None = None,
    settings: FakeSettings | None = None,
) -> tuple[InterventionRerecommender, FakeRecommender, FakeRepository]:
    recommender = recommender or FakeRecommender()
    repository = repository or FakeRepository()
    service = InterventionRerecommender(
        recommender=recommender,
        repository=repository,  # type: ignore[arg-type]
        settings=settings or FakeSettings(),  # type: ignore[arg-type]
    )
    return service, recommender, repository


# --- the happy path ----------------------------------------------------------

@pytest.mark.asyncio
async def test_fresh_candidates_are_appended_under_the_attempt_context() -> None:
    service, recommender, repository = build()

    outcome = await service.refresh(
        session(),
        attempt_no=2,
        current_fusion_mean=4.2,
        previous_results=[("spotify:track:played", "plateau")],
    )

    assert outcome.ok
    assert outcome.appended == 1
    assert outcome.context_id == attempt_context_id(INTERVENTION_ID, 2)
    assert repository.calls[0]["source"] == "attempt_2"
    assert repository.calls[0]["track_ids"] == ["spotify:track:new"]

    sent = recommender.requests[0]
    assert sent.context_id == f"{INTERVENTION_ID}:attempt:2"
    assert sent.request_id == sent.context_id


@pytest.mark.asyncio
async def test_the_request_carries_what_the_loop_already_tried() -> None:
    service, recommender, _ = build()

    await service.refresh(
        session(),
        attempt_no=3,
        current_fusion_mean=4.0,
        previous_results=[
            ("spotify:track:a", "plateau"),
            ("spotify:track:b", "worsening"),
        ],
    )

    sent = recommender.requests[0]
    assert sent.candidate_policy.exclude_track_ids == [
        "spotify:track:a",
        "spotify:track:b",
    ]
    context = sent.intervention_context
    assert context is not None
    assert context.intervention_id == str(INTERVENTION_ID)
    assert context.attempt_no == 3
    assert context.baseline_fusion_mean == 4.5
    assert context.current_fusion_mean == 4.0
    assert context.distance_to_target == 2.2
    assert [item.result for item in context.previous_results] == [
        "plateau",
        "worsening",
    ]
    assert [item.attempt_no for item in context.previous_results] == [1, 2]
    # Three attempts, this is the third: none left after it.
    assert context.remaining_attempts == 0


@pytest.mark.asyncio
async def test_the_driving_context_of_the_trigger_is_carried_forward() -> None:
    # The loop sees Fusion samples and nothing else. Road, weather, cabin mode
    # and the driver's preferences exist only on the stored request, and
    # inventing them would be worse than not asking at all.
    service, recommender, _ = build()

    await service.refresh(
        session(), attempt_no=2, current_fusion_mean=None, previous_results=[]
    )

    sent = recommender.requests[0]
    assert sent.driving_summary.road_type == "highway"
    assert sent.driving_summary.weather == "light_rain"
    assert sent.safety_context.avoid_high_arousal is True
    assert sent.music_preferences.preferred_genres == ["jazz"]
    assert sent.target_effect == "calm_down"


@pytest.mark.asyncio
async def test_the_limit_comes_from_the_re_recommendation_setting() -> None:
    service, recommender, _ = build(settings=FakeSettings(limit=5))

    await service.refresh(
        session(), attempt_no=2, current_fusion_mean=None, previous_results=[]
    )

    assert recommender.requests[0].candidate_policy.limit == 5


# --- every way it can decline ------------------------------------------------

@pytest.mark.asyncio
async def test_disabled_never_calls_the_recommender() -> None:
    service, recommender, repository = build(settings=FakeSettings(enabled=False))

    outcome = await service.refresh(
        session(), attempt_no=2, current_fusion_mean=None, previous_results=[]
    )

    assert outcome.result == "disabled"
    assert outcome.context_id is None
    assert recommender.requests == []
    assert repository.calls == []


@pytest.mark.asyncio
async def test_a_timeout_falls_back_to_the_local_queue() -> None:
    # The evaluation behind this switch describes a 30 s window. A slower
    # recommendation would describe a driver who has already moved on.
    service, _, repository = build(
        recommender=FakeRecommender(delay_sec=0.5),
        settings=FakeSettings(timeout_ms=100),
    )

    outcome = await service.refresh(
        session(), attempt_no=2, current_fusion_mean=None, previous_results=[]
    )

    assert outcome.result == "timeout"
    assert outcome.context_id is None
    assert repository.calls == []


@pytest.mark.asyncio
async def test_a_transport_failure_falls_back_to_the_local_queue() -> None:
    service, _, repository = build(
        recommender=FakeRecommender(error=RuntimeError("recommender down"))
    )

    outcome = await service.refresh(
        session(), attempt_no=2, current_fusion_mean=None, previous_results=[]
    )

    assert outcome.result == "failed"
    assert outcome.context_id is None
    assert repository.calls == []


@pytest.mark.asyncio
async def test_an_empty_recommendation_is_not_claimed() -> None:
    service, _, repository = build(
        recommender=FakeRecommender(track_ids=[], degraded=True)
    )

    outcome = await service.refresh(
        session(), attempt_no=2, current_fusion_mean=None, previous_results=[]
    )

    assert outcome.result == "empty"
    assert outcome.context_id is None
    assert repository.calls == []


@pytest.mark.asyncio
async def test_candidates_already_on_the_queue_do_not_claim_the_context() -> None:
    # The unique constraint absorbed everything, which is the intended
    # backstop -- but there is nothing new to play, so `rec-{context_id}` must
    # not start naming this decide.
    service, _, repository = build(repository=FakeRepository(appended=0))

    outcome = await service.refresh(
        session(), attempt_no=2, current_fusion_mean=None, previous_results=[]
    )

    assert outcome.result == "empty"
    assert outcome.context_id is None
    assert len(repository.calls) == 1


@pytest.mark.asyncio
async def test_a_session_without_a_stored_request_is_left_alone() -> None:
    # Sessions opened before Phase C have no decide request to rebuild from.
    service, recommender, repository = build()

    outcome = await service.refresh(
        session(metadata={}),
        attempt_no=2,
        current_fusion_mean=None,
        previous_results=[],
    )

    assert outcome.result == "no_context"
    assert recommender.requests == []
    assert repository.calls == []


@pytest.mark.asyncio
async def test_an_unusable_stored_request_is_left_alone() -> None:
    service, recommender, _ = build()

    outcome = await service.refresh(
        session(metadata={"decide_request": {"request_id": "only-this"}}),
        attempt_no=2,
        current_fusion_mean=None,
        previous_results=[],
    )

    assert outcome.result == "no_context"
    assert recommender.requests == []


@pytest.mark.asyncio
async def test_a_reading_outside_the_contract_costs_the_enhancement_not_the_switch() -> None:
    # current_distance is bounded 0..4 by construction, but a stored value
    # outside it must not raise out of here.
    service, recommender, _ = build()

    outcome = await service.refresh(
        session(current_distance=9.9),
        attempt_no=2,
        current_fusion_mean=None,
        previous_results=[],
    )

    assert outcome.result == "no_context"
    assert recommender.requests == []
