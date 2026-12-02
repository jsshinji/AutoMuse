"""P1: retrieval provenance -- the join that makes the audio branch measurable.

The point of these rows is attribution, so the tests are about whether a row
carries enough to answer "which retrieval configuration produced this
recommendation", not about SQL mechanics.
"""

from __future__ import annotations

from unittest.mock import AsyncMock

import pytest

from tan_recommender.application.recommendation_v2.models import RetrievalContext
from tan_recommender.application.recommendation_v2.orchestrator import (
    RecommendationOrchestrator,
)
from tan_recommender.infrastructure.repositories.recommendation_retrieval_snapshot_repository import (
    RecommendationRetrievalSnapshotRepository,
    RetrievalSnapshotRow,
)
from builders import make_decide_request, make_rerank_result, make_retrieved_candidate


def _fused_candidate(
    *,
    track_id: str,
    lyrics: float,
    audio: float,
    fused: float,
    artist: str = "artist_a",
) -> "object":
    candidate = make_retrieved_candidate(track_id=track_id, score=fused, artist=artist)
    candidate.score_detail = {
        "semantic_similarity": fused,
        "lyrics_similarity": lyrics,
        "audio_similarity": audio,
        "fusion_weight_lyrics": 0.5,
        "fusion_weight_audio": 0.5,
    }
    candidate.why = "weighted lyrics/audio semantic fusion"
    return candidate


def _orchestrator(candidates, *, audio_enabled: bool, arm: str = "control"):
    orch = RecommendationOrchestrator()
    orch._settings = orch._settings.model_copy(
        update={
            "audio_retrieval_enabled": audio_enabled,
            "retrieval_snapshot_enabled": True,
            "chroma_collection": "lyrics_v1_cosine",
            "audio_chroma_collection": "audio_v1",
            "audio_embedding_model": "laion/larger_clap_general",
            "audio_embedding_prompt_version": "v1",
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
    orch._reranker.rerank.return_value.arm = arm
    orch._track_catalog.upsert_tracks = AsyncMock(return_value=0)  # type: ignore[method-assign]
    orch._retrieval_snapshot.record = AsyncMock(return_value=0)  # type: ignore[method-assign]
    orch._query_snapshot.record = AsyncMock(return_value=True)  # type: ignore[method-assign]
    return orch


def _recorded_rows(orch) -> list[RetrievalSnapshotRow]:
    orch._retrieval_snapshot.record.assert_awaited_once()
    return orch._retrieval_snapshot.record.await_args.args[0]


@pytest.mark.asyncio
async def test_fusion_breakdown_survives_the_request() -> None:
    candidate = _fused_candidate(track_id="t1", lyrics=0.9, audio=0.24, fused=0.57)
    orch = _orchestrator([candidate], audio_enabled=True, arm="treatment")

    await orch.decide(make_decide_request(target_effect="calm_down", limit=1))

    (row,) = _recorded_rows(orch)
    assert row.track_id == "t1"
    assert row.rank == 0
    assert row.target_effect == "calm_down"
    assert row.audio_enabled is True
    assert row.effect_arm == "treatment"
    assert row.lyrics_similarity == 0.9
    assert row.audio_similarity == 0.24
    assert row.fusion_weight_lyrics == 0.5
    assert row.fusion_weight_audio == 0.5
    assert row.fused_score == 0.57
    assert row.final_score == 0.57
    assert row.why == "weighted lyrics/audio semantic fusion"
    assert row.lyrics_collection == "lyrics_v1_cosine"
    assert row.audio_collection == "audio_v1"
    assert row.audio_embedding_model == "laion/larger_clap_general"
    assert row.audio_prompt_version == "v1"


@pytest.mark.asyncio
async def test_audio_off_records_null_not_zero() -> None:
    """A branch that never ran must not look like one that scored zero.

    Retrieval writes audio_similarity=0.0 on every row when the branch is off,
    so reading score_detail straight through would make the two cases
    indistinguishable in the very query this table exists to serve.
    """

    candidate = _fused_candidate(track_id="t1", lyrics=0.9, audio=0.0, fused=0.9)
    orch = _orchestrator([candidate], audio_enabled=False)

    await orch.decide(make_decide_request(limit=1))

    (row,) = _recorded_rows(orch)
    assert row.audio_enabled is False
    assert row.audio_similarity is None
    assert row.audio_collection is None
    assert row.audio_embedding_model is None
    assert row.lyrics_similarity == 0.9


@pytest.mark.asyncio
async def test_rank_follows_the_returned_order() -> None:
    # Distinct artists: the per-artist cap would otherwise drop the third
    # before it ever reached the snapshot.
    candidates = [
        _fused_candidate(
            track_id=f"t{i}",
            lyrics=0.9,
            audio=0.2,
            fused=0.9 - i * 0.1,
            artist=f"artist_{i}",
        )
        for i in range(3)
    ]
    orch = _orchestrator(candidates, audio_enabled=True)

    await orch.decide(make_decide_request(limit=3))

    rows = _recorded_rows(orch)
    assert [row.rank for row in rows] == [0, 1, 2]
    assert [row.track_id for row in rows] == ["t0", "t1", "t2"]


@pytest.mark.asyncio
async def test_disabled_flag_skips_the_write() -> None:
    candidate = _fused_candidate(track_id="t1", lyrics=0.9, audio=0.2, fused=0.55)
    orch = _orchestrator([candidate], audio_enabled=True)
    orch._settings = orch._settings.model_copy(update={"retrieval_snapshot_enabled": False})

    await orch.decide(make_decide_request(limit=1))

    orch._retrieval_snapshot.record.assert_not_awaited()


@pytest.mark.asyncio
async def test_no_candidates_writes_nothing() -> None:
    orch = _orchestrator([], audio_enabled=True)

    await orch.decide(make_decide_request(limit=1))

    orch._retrieval_snapshot.record.assert_not_awaited()


@pytest.mark.asyncio
async def test_snapshot_latency_is_reported_in_the_trace() -> None:
    candidate = _fused_candidate(track_id="t1", lyrics=0.9, audio=0.2, fused=0.55)
    orch = _orchestrator([candidate], audio_enabled=True)

    response = await orch.decide(make_decide_request(limit=1))

    total = next(
        call for call in response.trace.tool_calls if call["name"] == "decide.total"
    )
    assert "snapshot_persist_ms" in total


# --- repository -------------------------------------------------------------


@pytest.mark.asyncio
async def test_treatment_failure_is_not_recorded_as_audio_exposure() -> None:
    candidate = _fused_candidate(track_id="t1", lyrics=0.9, audio=0.0, fused=0.9)
    orch = _orchestrator([candidate], audio_enabled=True)
    orch._context_builder.build.return_value.audio_retrieval_used = False
    response = await orch.decide(make_decide_request(limit=1))
    (row,) = _recorded_rows(orch)
    assert row.audio_arm == "treatment"
    assert row.audio_enabled is False
    assert row.audio_similarity is None
    trace = next(c for c in response.trace.tool_calls if c["name"] == "retrieval.audio_arm")
    assert trace["audio_used"] == 0


@pytest.mark.asyncio
async def test_missing_audio_hit_is_null_but_real_zero_remains_zero() -> None:
    missing = _fused_candidate(track_id="t1", lyrics=0.9, audio=0.0, fused=0.45)
    zero = _fused_candidate(track_id="t2", lyrics=0.8, audio=0.0, fused=0.4, artist="b")
    missing.score_detail["audio_hit"] = 0.0
    zero.score_detail["audio_hit"] = 1.0
    orch = _orchestrator([missing, zero], audio_enabled=True)
    await orch.decide(make_decide_request(limit=2))
    rows = _recorded_rows(orch)
    assert rows[0].audio_similarity is None
    assert rows[1].audio_similarity == 0.0


def _row(**overrides) -> RetrievalSnapshotRow:
    base = dict(
        context_id="ctx-1",
        recommendation_id="rec-ctx-1",
        driver_id="driver-1",
        track_id="t1",
        target_effect="calm_down",
        rank=0,
        candidate_source="item_cf",
        strategy="CHROMA_RAG_TOP_N",
        audio_enabled=True,
        audio_arm=None,
        effect_arm="control",
        lyrics_similarity=0.9,
        audio_similarity=0.24,
        fusion_weight_lyrics=0.5,
        fusion_weight_audio=0.5,
        fused_score=0.57,
        final_score=0.57,
        why="weighted lyrics/audio semantic fusion",
        lyrics_collection="lyrics_v1_cosine",
        audio_collection="audio_v1",
        audio_embedding_model="laion/larger_clap_general",
        audio_prompt_version="v1",
    )
    base.update(overrides)
    return RetrievalSnapshotRow(**base)


@pytest.mark.asyncio
async def test_repository_no_rows_is_a_no_op() -> None:
    repo = RecommendationRetrievalSnapshotRepository()
    assert await repo.record([]) == 0


@pytest.mark.asyncio
async def test_repository_swallows_storage_failure(monkeypatch) -> None:
    """Observability must never fail a usable recommendation."""

    import tan_recommender.infrastructure.repositories.recommendation_retrieval_snapshot_repository as module

    def boom() -> None:
        raise RuntimeError("database is down")

    monkeypatch.setattr(module, "get_engine", boom)

    repo = RecommendationRetrievalSnapshotRepository()
    assert await repo.record([_row()]) == 0
