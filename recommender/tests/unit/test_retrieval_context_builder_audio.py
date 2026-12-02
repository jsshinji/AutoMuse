import asyncio
from types import SimpleNamespace
from unittest.mock import AsyncMock

import pytest

from tan_recommender.application.recommendation_v2 import profile
from tan_recommender.application.recommendation_v2.audio_query_adapter import (
    AUDIO_EFFECT_QUERIES,
)
from tan_recommender.application.recommendation_v2.rag_query_builder import (
    RagQueryBuildResult,
)
from builders import make_decide_request


class StubEmbedder:
    def __init__(self, result: list[float] | Exception, model_id: str) -> None:
        self._result = result
        self.model_id = model_id

    async def embed(self, text: str) -> list[float]:
        if isinstance(self._result, Exception):
            raise self._result
        return self._result


@pytest.mark.asyncio
async def test_build_creates_both_lyrics_and_audio_embeddings(monkeypatch) -> None:
    monkeypatch.setattr(
        profile,
        "get_settings",
        lambda: SimpleNamespace(audio_retrieval_enabled=True, fusion_weight_audio=0.5),
    )
    rag_builder = AsyncMock()
    rag_builder.build = AsyncMock(
        return_value=RagQueryBuildResult(
            raw_context_text="raw context",
            retrieval_query_text="lyric scene",
        )
    )
    builder = profile.RetrievalContextBuilder(
        embedder=StubEmbedder([0.1], "lyrics"),
        audio_embedder=StubEmbedder([0.2], "clap"),
        rag_query_builder=rag_builder,
    )

    context = await builder.build(make_decide_request(target_effect="refresh_up"))

    assert context.query_embedding == [0.1]
    assert context.audio_query_embedding == [0.2]
    assert context.audio_query_text == AUDIO_EFFECT_QUERIES["refresh_up"]


@pytest.mark.asyncio
async def test_build_keeps_lyrics_embedding_when_audio_embedding_fails(monkeypatch) -> None:
    monkeypatch.setattr(
        profile,
        "get_settings",
        lambda: SimpleNamespace(audio_retrieval_enabled=True, fusion_weight_audio=0.5),
    )
    rag_builder = AsyncMock()
    rag_builder.build = AsyncMock(
        return_value=RagQueryBuildResult(
            raw_context_text="raw context",
            retrieval_query_text="lyric scene",
        )
    )
    builder = profile.RetrievalContextBuilder(
        embedder=StubEmbedder([0.1], "lyrics"),
        audio_embedder=StubEmbedder(RuntimeError("offline"), "clap"),
        rag_query_builder=rag_builder,
    )

    context = await builder.build(make_decide_request())

    assert context.query_embedding == [0.1]
    assert context.audio_query_embedding is None


class CountingEmbedder:
    def __init__(self, result: list[float], model_id: str = "clap") -> None:
        self._result = result
        self.model_id = model_id
        self.calls: list[str] = []

    async def embed(self, text: str) -> list[float]:
        self.calls.append(text)
        return self._result


def _audio_builder(
    audio_embedder, *, monkeypatch, audio_weight=0.5
) -> "profile.RetrievalContextBuilder":
    monkeypatch.setattr(
        profile,
        "get_settings",
        lambda: SimpleNamespace(audio_retrieval_enabled=True, fusion_weight_audio=audio_weight),
    )
    rag_builder = AsyncMock()
    rag_builder.build = AsyncMock(
        return_value=RagQueryBuildResult(
            raw_context_text="raw context",
            retrieval_query_text="lyric scene",
        )
    )
    return profile.RetrievalContextBuilder(
        embedder=StubEmbedder([0.1], "lyrics"),
        audio_embedder=audio_embedder,
        rag_query_builder=rag_builder,
    )


@pytest.mark.asyncio
async def test_zero_audio_weight_skips_audio_embedding(monkeypatch) -> None:
    audio_embedder = CountingEmbedder([0.2])
    builder = _audio_builder(audio_embedder, monkeypatch=monkeypatch, audio_weight=0.0)
    context = await builder.build(make_decide_request(target_effect="refresh_up"))
    assert context.query_embedding == [0.1]
    assert context.audio_query_embedding is None
    assert audio_embedder.calls == []


@pytest.mark.asyncio
async def test_repeated_decides_embed_the_audio_query_once(monkeypatch) -> None:
    audio_embedder = CountingEmbedder([0.2])
    builder = _audio_builder(audio_embedder, monkeypatch=monkeypatch)

    for _ in range(3):
        context = await builder.build(make_decide_request(target_effect="refresh_up"))
        assert context.audio_query_embedding == [0.2]

    assert audio_embedder.calls == [AUDIO_EFFECT_QUERIES["refresh_up"]]


@pytest.mark.asyncio
async def test_each_effect_is_embedded_separately(monkeypatch) -> None:
    audio_embedder = CountingEmbedder([0.2])
    builder = _audio_builder(audio_embedder, monkeypatch=monkeypatch)

    await builder.build(make_decide_request(target_effect="refresh_up"))
    await builder.build(make_decide_request(target_effect="calm_down"))
    await builder.build(make_decide_request(target_effect="refresh_up"))

    assert audio_embedder.calls == [
        AUDIO_EFFECT_QUERIES["refresh_up"],
        AUDIO_EFFECT_QUERIES["calm_down"],
    ]


@pytest.mark.asyncio
async def test_concurrent_first_decides_make_one_embedding_call(monkeypatch) -> None:
    audio_embedder = CountingEmbedder([0.2])
    builder = _audio_builder(audio_embedder, monkeypatch=monkeypatch)

    await asyncio.gather(
        *(builder.build(make_decide_request(target_effect="calm_down")) for _ in range(5))
    )

    assert audio_embedder.calls == [AUDIO_EFFECT_QUERIES["calm_down"]]


@pytest.mark.asyncio
async def test_failed_embedding_is_not_cached(monkeypatch) -> None:
    class FlakyEmbedder:
        model_id = "clap"

        def __init__(self) -> None:
            self.calls = 0

        async def embed(self, text: str) -> list[float]:
            self.calls += 1
            if self.calls == 1:
                raise RuntimeError("clap offline")
            return [0.2]

    audio_embedder = FlakyEmbedder()
    builder = _audio_builder(audio_embedder, monkeypatch=monkeypatch)

    first = await builder.build(make_decide_request(target_effect="calm_down"))
    second = await builder.build(make_decide_request(target_effect="calm_down"))

    assert first.audio_query_embedding is None
    assert second.audio_query_embedding == [0.2]


@pytest.mark.asyncio
async def test_warm_audio_query_cache_covers_every_effect(monkeypatch) -> None:
    audio_embedder = CountingEmbedder([0.2])
    builder = _audio_builder(audio_embedder, monkeypatch=monkeypatch)

    cached = await builder.warm_audio_query_cache()

    assert cached == len(AUDIO_EFFECT_QUERIES)
    assert sorted(audio_embedder.calls) == sorted(AUDIO_EFFECT_QUERIES.values())

    await builder.build(make_decide_request(target_effect="refresh_up"))
    assert sorted(audio_embedder.calls) == sorted(AUDIO_EFFECT_QUERIES.values())
