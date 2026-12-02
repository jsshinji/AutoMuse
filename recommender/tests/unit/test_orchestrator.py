"""B-U-01: RecommendationOrchestrator (decision assembly & confidence)."""

from __future__ import annotations

from unittest.mock import AsyncMock

import pytest

from tan_recommender.application.recommendation_v2.models import RetrievalContext
from tan_recommender.application.recommendation_v2.stage_timing import (
    STAGE_EMBEDDING,
    STAGE_LLM_REWRITE,
    STAGE_METADATA_ENRICHMENT,
    STAGE_VECTOR_QUERY,
)
from tan_recommender.application.recommendation_v2.orchestrator import (
    RecommendationOrchestrator,
    _confidence_from_score,
)
from tan_recommender.schemas.recommender_service_models import InterventionContext
from builders import make_decide_request, make_rerank_result, make_retrieved_candidate


# --- _confidence_from_score -------------------------------------------------

def test_confidence_zero_count_is_floor() -> None:
    assert _confidence_from_score(count=0, top_score=0.9) == 0.55


def test_confidence_none_score_is_floor() -> None:
    assert _confidence_from_score(count=3, top_score=None) == 0.55


def test_confidence_scales_with_top_score() -> None:
    # 0.55 + 0.5*0.4 = 0.75
    assert _confidence_from_score(count=1, top_score=0.5) == 0.75


def test_confidence_capped_at_0_95() -> None:
    assert _confidence_from_score(count=1, top_score=2.0) == 0.95


# --- orchestration ----------------------------------------------------------

def _orchestrator(retrieved=None, rerank_result=None) -> RecommendationOrchestrator:
    orch = RecommendationOrchestrator()
    candidates = retrieved if retrieved is not None else [make_retrieved_candidate()]
    orch._context_builder.build = AsyncMock(  # type: ignore[method-assign]
        return_value=RetrievalContext(
            raw_context_text="ctx", retrieval_query_text="q", query_embedding=[0.1, 0.2]
        )
    )
    orch._retriever.retrieve = AsyncMock(return_value=candidates)  # type: ignore[method-assign]
    orch._reranker.rerank = AsyncMock(  # type: ignore[method-assign]
        return_value=rerank_result
        if rerank_result is not None
        else make_rerank_result(candidates=candidates, applied=False, reason="disabled")
    )
    orch._track_catalog.upsert_tracks = AsyncMock(return_value=0)  # type: ignore[method-assign]
    orch._retrieval_snapshot.record = AsyncMock(return_value=0)  # type: ignore[method-assign]
    orch._query_snapshot.record = AsyncMock(return_value=True)  # type: ignore[method-assign]
    return orch


@pytest.mark.asyncio
async def test_item_cf_source_selected_when_allowed() -> None:
    orch = _orchestrator()
    resp = await orch.decide(make_decide_request())
    assert resp.candidate_source == "item_cf"
    assert resp.degraded is False
    assert len(resp.recommendations) == 1
    assert resp.trace.strategy == "CHROMA_RAG_TOP_N"


@pytest.mark.asyncio
async def test_cf_seed_fallback_source_when_no_item_cf() -> None:
    orch = _orchestrator()
    resp = await orch.decide(make_decide_request(allowed_sources=["cf_seed_fallback"]))
    assert resp.candidate_source == "cf_seed_fallback"


@pytest.mark.asyncio
async def test_semantic_not_allowed_skips_retrieval() -> None:
    orch = _orchestrator()
    resp = await orch.decide(make_decide_request(allowed_sources=["spotify_search_fallback"]))
    assert resp.candidate_source == "none"
    assert resp.degraded is True
    assert resp.trace.fallback_reason == "semantic_not_allowed"
    orch._retriever.retrieve.assert_not_called()


@pytest.mark.asyncio
async def test_empty_retrieval_marks_degraded_and_semantic_empty() -> None:
    orch = _orchestrator(retrieved=[])
    resp = await orch.decide(make_decide_request())
    assert resp.candidate_source == "none"
    assert resp.degraded is True
    assert resp.trace.fallback_reason == "semantic_empty"


@pytest.mark.asyncio
async def test_retrieval_limit_is_max_30_or_limit_times_10() -> None:
    orch = _orchestrator()
    await orch.decide(make_decide_request(limit=3))
    assert orch._retriever.retrieve.call_args.kwargs["limit"] == 30

    orch2 = _orchestrator()
    await orch2.decide(make_decide_request(limit=5))
    assert orch2._retriever.retrieve.call_args.kwargs["limit"] == 50


@pytest.mark.asyncio
async def test_candidates_truncated_to_policy_limit() -> None:
    many = [
        make_retrieved_candidate(track_id=f"spotify:track:{i}", artist=f"artist_{i}", score=0.9 - i * 0.1)
        for i in range(5)
    ]
    orch = _orchestrator(retrieved=many)
    resp = await orch.decide(make_decide_request(limit=2))
    assert len(resp.recommendations) == 2


@pytest.mark.asyncio
async def test_recommendation_fields_mapped() -> None:
    orch = _orchestrator()
    resp = await orch.decide(make_decide_request())
    rec = resp.recommendations[0]
    assert rec.track_id == "spotify:track:001"
    assert rec.title == "Evening Drive"
    assert rec.artist == "artist_a"
    assert rec.why


# --- reranker wiring ---------------------------------------------------------

@pytest.mark.asyncio
async def test_strategy_is_reranked_when_reranker_applied() -> None:
    candidates = [make_retrieved_candidate()]
    orch = _orchestrator(
        retrieved=candidates,
        rerank_result=make_rerank_result(candidates=candidates, applied=True, reason="personalized"),
    )
    resp = await orch.decide(make_decide_request())
    assert resp.trace.strategy == "CHROMA_RAG_RERANKED"


@pytest.mark.asyncio
async def test_strategy_stays_top_n_when_reranker_not_applied() -> None:
    orch = _orchestrator()
    resp = await orch.decide(make_decide_request())
    assert resp.trace.strategy == "CHROMA_RAG_TOP_N"


@pytest.mark.asyncio
async def test_reranker_receives_retrieved_candidates_and_driver_id() -> None:
    candidates = [make_retrieved_candidate()]
    orch = _orchestrator(retrieved=candidates)
    request = make_decide_request(driver_id="driver_042")
    await orch.decide(request)
    # context_id is forwarded so A/B bucketing is deterministic per decide.
    orch._reranker.rerank.assert_awaited_once_with(
        candidates,
        driver_id="driver_042",
        context_id=request.context_id,
        intervention=None,
    )


# --- catalog backfill ---------------------------------------------------------

@pytest.mark.asyncio
async def test_catalog_upsert_called_with_final_truncated_candidates() -> None:
    many = [
        make_retrieved_candidate(track_id=f"spotify:track:{i}", artist=f"artist_{i}", score=0.9 - i * 0.1)
        for i in range(5)
    ]
    orch = _orchestrator(retrieved=many)
    await orch.decide(make_decide_request(limit=2))
    orch._track_catalog.upsert_tracks.assert_awaited_once()
    upserted = orch._track_catalog.upsert_tracks.call_args.args[0]
    assert len(upserted) == 2
    assert {row["track_id"] for row in upserted} == {"spotify:track:0", "spotify:track:1"}


@pytest.mark.asyncio
async def test_catalog_upsert_skips_unknown_placeholders() -> None:
    unknown = make_retrieved_candidate(track_id="spotify:track:unknown", title="Unknown Title", artist="Unknown Artist")
    orch = _orchestrator(retrieved=[unknown])
    await orch.decide(make_decide_request(limit=1))
    orch._track_catalog.upsert_tracks.assert_not_called()


# --- C1: per-stage latency ----------------------------------------------------

@pytest.mark.asyncio
async def test_trace_reports_every_stage_latency() -> None:
    orch = _orchestrator()
    resp = await orch.decide(make_decide_request())
    calls = {call["name"]: call for call in resp.trace.tool_calls}

    assert "decide.total" in calls
    assert "catalog_persist_ms" in calls["decide.total"]
    assert {"llm_rewrite_ms", "embedding_ms"} <= calls[
        "context_builder.compose_and_embed"
    ].keys()
    assert {"vector_query_ms", "metadata_enrichment_ms"} <= calls[
        "candidate_provider.chroma_rag_retrieval"
    ].keys()
    assert all(isinstance(call["latency_ms"], int) for call in resp.trace.tool_calls)


@pytest.mark.asyncio
async def test_stage_latency_recorded_by_collaborators_reaches_the_trace() -> None:
    # The collector is threaded down into the context builder and the
    # retriever; whatever they record has to survive back into the response,
    # because that response is the acceptance evidence for the 10 s budget.
    orch = _orchestrator()

    async def _build(request, *, timings, audio_allowed=True):
        timings.record(STAGE_LLM_REWRITE, 1500.0)
        timings.record(STAGE_EMBEDDING, 40.0)
        return RetrievalContext(
            raw_context_text="ctx", retrieval_query_text="q", query_embedding=[0.1]
        )

    async def _retrieve(*, context, limit, driver_id, timings):
        timings.record(STAGE_VECTOR_QUERY, 120.0)
        timings.record(STAGE_METADATA_ENRICHMENT, 300.0)
        return [make_retrieved_candidate()]

    orch._context_builder.build = _build  # type: ignore[method-assign]
    orch._retriever.retrieve = _retrieve  # type: ignore[method-assign]

    resp = await orch.decide(make_decide_request())
    calls = {call["name"]: call for call in resp.trace.tool_calls}

    context_call = calls["context_builder.compose_and_embed"]
    assert context_call["llm_rewrite_ms"] == 1500
    assert context_call["embedding_ms"] == 40
    assert context_call["latency_ms"] == 1540

    retrieval_call = calls["candidate_provider.chroma_rag_retrieval"]
    assert retrieval_call["vector_query_ms"] == 120
    assert retrieval_call["metadata_enrichment_ms"] == 300
    assert retrieval_call["latency_ms"] == 420


@pytest.mark.asyncio
async def test_decide_emits_one_latency_log_line(caplog) -> None:
    orch = _orchestrator()
    with caplog.at_level(
        "INFO", logger="tan_recommender.application.recommendation_v2.orchestrator"
    ):
        await orch.decide(make_decide_request(context_id="ctx-latency-1"))
    lines = [rec.getMessage() for rec in caplog.records if "decide latency" in rec.getMessage()]
    assert len(lines) == 1
    assert "ctx-latency-1" in lines[0]
    assert "total_ms=" in lines[0]


# --- C3/C6: intervention wiring ----------------------------------------------

def _intervention_request(**kwargs):
    request = make_decide_request(**kwargs)
    return request.model_copy(
        update={
            "context_id": "int-1:attempt:2",
            "candidate_policy": request.candidate_policy.model_copy(
                update={"exclude_track_ids": ["spotify:track:played"]}
            ),
            "intervention_context": InterventionContext(
                intervention_id="int-1",
                attempt_no=2,
                remaining_attempts=1,
                previous_track_ids=["spotify:track:played"],
                previous_results=[
                    {"track_id": "spotify:track:played", "result": "plateau"}
                ],
            ),
        }
    )


@pytest.mark.asyncio
async def test_played_tracks_are_excluded_before_ranking() -> None:
    # Before, not after: an unreturnable track must not consume a per-artist
    # slot nor cost an effect-score lookup.
    retrieved = [
        make_retrieved_candidate(track_id="spotify:track:played", artist="artist_a"),
        make_retrieved_candidate(track_id="spotify:track:fresh", artist="artist_b"),
    ]
    orch = _orchestrator(retrieved=retrieved)

    async def _echo(candidates, **_kwargs):
        return make_rerank_result(candidates=candidates, applied=False, reason="disabled")

    orch._reranker.rerank = AsyncMock(side_effect=_echo)  # type: ignore[method-assign]
    resp = await orch.decide(_intervention_request())

    ranked = orch._reranker.rerank.call_args.args[0]
    assert [item.track_id for item in ranked] == ["spotify:track:fresh"]
    assert [rec.track_id for rec in resp.recommendations] == ["spotify:track:fresh"]


@pytest.mark.asyncio
async def test_the_intervention_context_reaches_the_reranker() -> None:
    orch = _orchestrator()
    request = _intervention_request()
    await orch.decide(request)
    assert (
        orch._reranker.rerank.call_args.kwargs["intervention"]
        is request.intervention_context
    )


@pytest.mark.asyncio
async def test_diversity_is_tightened_only_during_an_intervention() -> None:
    candidates = [
        make_retrieved_candidate(track_id=f"spotify:track:{i}", artist="artist_a")
        for i in range(3)
    ]
    orch = _orchestrator(retrieved=candidates)
    resp = await orch.decide(_intervention_request(limit=3))
    # One track per artist inside an intervention, then relaxed back to the
    # ordinary cap because the strict pass could not fill the limit.
    assert len(resp.recommendations) == 2

    plain = _orchestrator(retrieved=candidates)
    plain_resp = await plain.decide(make_decide_request(limit=3))
    assert len(plain_resp.recommendations) == 2


@pytest.mark.asyncio
async def test_the_trace_records_the_re_recommendation() -> None:
    orch = _orchestrator()
    resp = await orch.decide(_intervention_request())
    call = next(
        c for c in resp.trace.tool_calls if c["name"] == "intervention.re_recommend"
    )
    assert call["status"] == "attempt_2"
    assert call["intervention_id"] == "int-1"
    assert call["excluded_track_count"] == 1
    assert call["ab_bucket_key"] == "intervention_id"


@pytest.mark.asyncio
async def test_a_plain_decide_carries_no_intervention_tool_call() -> None:
    # The non-intervention trace must look exactly as it did before Phase C.
    orch = _orchestrator()
    resp = await orch.decide(make_decide_request())
    names = {call["name"] for call in resp.trace.tool_calls}
    assert "intervention.re_recommend" not in names


@pytest.mark.asyncio
async def test_a_plain_decide_never_excludes_or_tightens() -> None:
    retrieved = [make_retrieved_candidate(track_id="spotify:track:played")]
    orch = _orchestrator(retrieved=retrieved)
    await orch.decide(make_decide_request())
    ranked = orch._reranker.rerank.call_args.args[0]
    assert ranked == retrieved
    assert orch._reranker.rerank.call_args.kwargs["intervention"] is None
