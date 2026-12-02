"""P2 query snapshots retain replayable vectors once per request context."""

from __future__ import annotations

from unittest.mock import AsyncMock

import pytest

from builders import make_decide_request, make_rerank_result, make_retrieved_candidate
from tan_recommender.application.recommendation_v2.models import RetrievalContext
from tan_recommender.application.recommendation_v2.orchestrator import (
    RecommendationOrchestrator,
)
from tan_recommender.infrastructure.repositories.recommendation_query_snapshot_repository import (
    QuerySnapshotRow,
    RecommendationQuerySnapshotRepository,
)


def _orchestrator(*, candidates=None, with_audio: bool = True) -> RecommendationOrchestrator:
    rows = [make_retrieved_candidate()] if candidates is None else candidates
    orch = RecommendationOrchestrator()
    orch._settings = orch._settings.model_copy(
        update={
            "retrieval_snapshot_enabled": True,
            "audio_retrieval_enabled": with_audio,
            "audio_retrieval_ab_enabled": False,
            "chroma_collection": "lyrics-v1",
            "embedding_dimensions": 2,
            "audio_chroma_collection": "audio-v1",
            "audio_embedding_dimensions": 2,
        }
    )
    orch._context_builder.build = AsyncMock(  # type: ignore[method-assign]
        return_value=RetrievalContext(
            raw_context_text="private raw context",
            retrieval_query_text="safe retrieval query",
            query_embedding=[0.1, 0.2],
            audio_query_text="calm instrumental music" if with_audio else None,
            audio_query_embedding=[0.3, 0.4] if with_audio else None,
            audio_retrieval_used=with_audio,
        )
    )
    orch._retriever.retrieve = AsyncMock(return_value=rows)  # type: ignore[method-assign]
    orch._reranker.rerank = AsyncMock(  # type: ignore[method-assign]
        return_value=make_rerank_result(candidates=rows, applied=False)
    )
    orch._track_catalog.upsert_tracks = AsyncMock(return_value=0)  # type: ignore[method-assign]
    orch._retrieval_snapshot.record = AsyncMock(return_value=0)  # type: ignore[method-assign]
    orch._query_snapshot.record = AsyncMock(return_value=True)  # type: ignore[method-assign]
    return orch


@pytest.mark.asyncio
async def test_treatment_query_snapshot_is_replayable() -> None:
    orch = _orchestrator(with_audio=True)

    await orch.decide(make_decide_request(context_id="ctx-query", target_effect="calm_down"))

    orch._query_snapshot.record.assert_awaited_once()
    (row,) = orch._query_snapshot.record.await_args.args
    assert row.context_id == "ctx-query"
    assert row.target_effect == "calm_down"
    assert row.lyrics_query_text == "safe retrieval query"
    assert row.lyrics_query_embedding == [0.1, 0.2]
    assert row.audio_query_embedding == [0.3, 0.4]
    assert row.vector_namespace == orch._settings.chroma_namespace
    assert row.lyrics_collection == "lyrics-v1"
    assert row.audio_collection == "audio-v1"
    assert row.audio_retrieval_used is True
    assert not hasattr(row, "raw_context_text")


@pytest.mark.asyncio
async def test_empty_retrieval_still_saves_query_for_offline_diagnosis() -> None:
    orch = _orchestrator(candidates=[], with_audio=True)

    await orch.decide(make_decide_request())

    orch._query_snapshot.record.assert_awaited_once()
    orch._retrieval_snapshot.record.assert_not_awaited()


@pytest.mark.asyncio
async def test_control_query_has_no_audio_identity_or_vector() -> None:
    orch = _orchestrator(with_audio=False)

    await orch.decide(make_decide_request())

    (row,) = orch._query_snapshot.record.await_args.args
    assert row.audio_query_text is None
    assert row.audio_query_embedding is None
    assert row.audio_collection is None
    assert row.audio_embedding_model is None
    assert row.audio_retrieval_used is False


@pytest.mark.asyncio
async def test_snapshot_switch_disables_query_write() -> None:
    orch = _orchestrator(with_audio=True)
    orch._settings = orch._settings.model_copy(update={"retrieval_snapshot_enabled": False})

    await orch.decide(make_decide_request())

    orch._query_snapshot.record.assert_not_awaited()


def _row() -> QuerySnapshotRow:
    return QuerySnapshotRow(
        context_id="ctx",
        recommendation_id="rec-ctx",
        driver_id="driver",
        target_effect="calm_down",
        audio_arm="treatment",
        audio_retrieval_used=True,
        lyrics_query_text="lyrics query",
        audio_query_text="audio query",
        lyrics_query_embedding=[0.1, 0.2],
        audio_query_embedding=[0.3, 0.4],
        vector_namespace="default",
        lyrics_collection="lyrics-v1",
        lyrics_embedding_provider="openai",
        lyrics_embedding_model="lyrics-model",
        lyrics_embedding_model_version="v1",
        lyrics_prompt_version="lyrics-v1",
        lyrics_embedding_dimensions=2,
        audio_collection="audio-v1",
        audio_embedding_provider="laion-clap",
        audio_embedding_model="audio-model",
        audio_embedding_model_version="v1",
        audio_prompt_version="v1",
        audio_embedding_dimensions=2,
    )


@pytest.mark.asyncio
async def test_repository_swallows_storage_failure(monkeypatch) -> None:
    import tan_recommender.infrastructure.repositories.recommendation_query_snapshot_repository as module

    def boom() -> None:
        raise RuntimeError("database is down")

    monkeypatch.setattr(module, "get_engine", boom)
    assert await RecommendationQuerySnapshotRepository().record(_row()) is False
