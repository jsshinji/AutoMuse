"""P4: audio retrieval A/B assignment.

The property that matters is not "roughly half" -- it is that an assignment is
reproducible for one request and independent between experiments. A drifting
assignment invalidates the experiment it belongs to; a shared one invalidates
both.
"""

from __future__ import annotations

import hashlib
from unittest.mock import AsyncMock

import pytest

from tan_recommender.application.recommendation_v2.ab_bucketing import (
    CONTROL,
    TREATMENT,
    assign_arm,
    bucket_key,
)
from tan_recommender.application.recommendation_v2.models import RetrievalContext
from tan_recommender.application.recommendation_v2.orchestrator import (
    RecommendationOrchestrator,
)
from tan_recommender.schemas.recommender_service_models import InterventionContext
from builders import make_decide_request, make_rerank_result, make_retrieved_candidate


# --- the primitive ----------------------------------------------------------


def test_assignment_is_stable_for_one_key() -> None:
    arms = {assign_arm(key="ctx-1", treatment_ratio=0.5) for _ in range(20)}
    assert len(arms) == 1


def test_no_key_falls_back_to_control() -> None:
    assert assign_arm(key=None, treatment_ratio=1.0) == CONTROL
    assert assign_arm(key="", treatment_ratio=1.0) == CONTROL


def test_ratio_extremes_are_absolute() -> None:
    keys = [f"ctx-{i}" for i in range(50)]
    assert all(assign_arm(key=k, treatment_ratio=1.0) == TREATMENT for k in keys)
    assert all(assign_arm(key=k, treatment_ratio=0.0) == CONTROL for k in keys)


def test_ratio_is_clamped_not_rejected() -> None:
    assert assign_arm(key="ctx-1", treatment_ratio=5.0) == TREATMENT
    assert assign_arm(key="ctx-1", treatment_ratio=-5.0) == CONTROL


def test_empty_namespace_reproduces_the_original_digest() -> None:
    """The reranker's existing assignments must not have moved.

    Its arms were assigned by this exact computation before the logic was
    extracted; anyone already in treatment has to stay there.
    """

    key = "ctx-42"
    digest = hashlib.sha256(key.encode("utf-8")).digest()
    bucket = int.from_bytes(digest[:4], "big") / 0xFFFFFFFF
    expected = TREATMENT if bucket < 0.5 else CONTROL
    assert assign_arm(key=key, treatment_ratio=0.5) == expected


def test_namespaces_decorrelate_the_two_experiments() -> None:
    """Two layers sharing a namespace would be perfectly correlated.

    Same key, same hash, same arm -- every audio-treatment request would also
    be an effect-treatment request, and neither effect could be told from the
    other. Namespacing is what stops that.
    """

    keys = [f"ctx-{i}" for i in range(200)]
    effect = [assign_arm(key=k, treatment_ratio=0.5) for k in keys]
    audio = [
        assign_arm(key=k, treatment_ratio=0.5, namespace="audio_retrieval") for k in keys
    ]

    agreements = sum(a == b for a, b in zip(effect, audio))
    # Independent assignment agrees about half the time; identical assignment
    # agrees always. The bound only has to separate those two cases.
    assert 0.3 < agreements / len(keys) < 0.7


def test_roughly_respects_the_ratio() -> None:
    keys = [f"ctx-{i}" for i in range(1000)]
    treated = sum(
        assign_arm(key=k, treatment_ratio=0.25, namespace="audio_retrieval") == TREATMENT
        for k in keys
    )
    assert 0.20 < treated / len(keys) < 0.30


# --- key selection ----------------------------------------------------------


def test_intervention_id_wins_over_context_id() -> None:
    intervention = InterventionContext(
        intervention_id="iv-1",
        attempt_no=2,
        remaining_attempts=1,
        previous_results=[],
    )
    key = bucket_key(
        context_id="iv-1:attempt:2", driver_id="driver-1", intervention=intervention
    )
    assert key == "iv-1"


def test_every_attempt_of_one_intervention_shares_an_arm() -> None:
    arms = set()
    for attempt in range(1, 4):
        intervention = InterventionContext(
            intervention_id="iv-1",
            attempt_no=attempt,
            remaining_attempts=3 - attempt,
            previous_results=[],
        )
        arms.add(
            assign_arm(
                key=bucket_key(
                    context_id=f"iv-1:attempt:{attempt}",
                    driver_id="driver-1",
                    intervention=intervention,
                ),
                treatment_ratio=0.5,
                namespace="audio_retrieval",
            )
        )
    assert len(arms) == 1


def test_driver_id_is_the_last_resort() -> None:
    assert bucket_key(context_id=None, driver_id="driver-1") == "driver-1"
    assert bucket_key(context_id=None, driver_id=None) is None


# --- orchestrator wiring ----------------------------------------------------


def _orchestrator(*, audio_enabled: bool, ab_enabled: bool, ratio: float = 0.5):
    candidates = [make_retrieved_candidate()]
    orch = RecommendationOrchestrator()
    orch._settings = orch._settings.model_copy(
        update={
            "audio_retrieval_enabled": audio_enabled,
            "audio_retrieval_ab_enabled": ab_enabled,
            "audio_retrieval_ab_treatment_ratio": ratio,
            "retrieval_snapshot_enabled": True,
        }
    )
    orch._context_builder.build = AsyncMock(  # type: ignore[method-assign]
        return_value=RetrievalContext(
            raw_context_text="ctx", retrieval_query_text="q", query_embedding=[0.1],
            audio_retrieval_used=audio_enabled,
        )
    )
    orch._retriever.retrieve = AsyncMock(return_value=candidates)  # type: ignore[method-assign]
    orch._reranker.rerank = AsyncMock(  # type: ignore[method-assign]
        return_value=make_rerank_result(candidates=candidates, applied=False, reason="disabled")
    )
    orch._track_catalog.upsert_tracks = AsyncMock(return_value=0)  # type: ignore[method-assign]
    orch._retrieval_snapshot.record = AsyncMock(return_value=0)  # type: ignore[method-assign]
    orch._query_snapshot.record = AsyncMock(return_value=True)  # type: ignore[method-assign]
    return orch


def _arm_of(response) -> str:
    call = next(
        item for item in response.trace.tool_calls if item["name"] == "retrieval.audio_arm"
    )
    return call["status"]


@pytest.mark.asyncio
async def test_master_switch_off_forces_control() -> None:
    orch = _orchestrator(audio_enabled=False, ab_enabled=True, ratio=1.0)

    response = await orch.decide(make_decide_request())

    assert _arm_of(response) == CONTROL
    assert orch._context_builder.build.await_args.kwargs["audio_allowed"] is False


@pytest.mark.asyncio
async def test_zero_audio_weight_forces_control_and_skips_embedding() -> None:
    orch = _orchestrator(audio_enabled=True, ab_enabled=True, ratio=1.0)
    orch._settings = orch._settings.model_copy(update={"fusion_weight_audio": 0.0})
    response = await orch.decide(make_decide_request())
    assert _arm_of(response) == CONTROL
    assert orch._context_builder.build.await_args.kwargs["audio_allowed"] is False


@pytest.mark.asyncio
async def test_master_on_without_ab_treats_everyone() -> None:
    orch = _orchestrator(audio_enabled=True, ab_enabled=False)

    response = await orch.decide(make_decide_request())

    assert _arm_of(response) == TREATMENT
    assert orch._context_builder.build.await_args.kwargs["audio_allowed"] is True


@pytest.mark.asyncio
async def test_control_arm_requests_no_audio_embedding() -> None:
    orch = _orchestrator(audio_enabled=True, ab_enabled=True, ratio=0.0)

    response = await orch.decide(make_decide_request())

    assert _arm_of(response) == CONTROL
    # The control arm goes down the pre-audio path rather than an imitation of
    # it: no audio query is built at all.
    assert orch._context_builder.build.await_args.kwargs["audio_allowed"] is False


@pytest.mark.asyncio
async def test_snapshot_records_the_arm_per_request_not_per_deploy() -> None:
    orch = _orchestrator(audio_enabled=True, ab_enabled=True, ratio=0.0)

    await orch.decide(make_decide_request(limit=1))

    (row,) = orch._retrieval_snapshot.record.await_args.args[0]
    assert row.audio_arm == CONTROL
    # audio_enabled means "the branch ran for this request", so a control row
    # reads False even though AUDIO_RETRIEVAL_ENABLED is on.
    assert row.audio_enabled is False
    assert row.audio_collection is None


@pytest.mark.asyncio
async def test_treatment_row_carries_the_audio_configuration() -> None:
    orch = _orchestrator(audio_enabled=True, ab_enabled=True, ratio=1.0)

    await orch.decide(make_decide_request(limit=1))

    (row,) = orch._retrieval_snapshot.record.await_args.args[0]
    assert row.audio_arm == TREATMENT
    assert row.audio_enabled is True
    assert row.audio_embedding_model == orch._settings.audio_embedding_model
