from __future__ import annotations

from types import SimpleNamespace
from typing import Any

import chromadb
import pytest

import tan_recommender.infrastructure.vector_store.chroma_store as chroma_store_module
from tan_recommender.infrastructure.vector_store.chroma_store import ChromaTrackVectorStore


def _settings(*, strict: bool = True) -> SimpleNamespace:
    return SimpleNamespace(
        chroma_persist_path="./.chroma",
        chroma_collection="music_lyrics_local",
        chroma_collection_name=None,
        chroma_host="127.0.0.1",
        chroma_port=8000,
        chroma_namespace="default",
        embedding_provider="openai_compatible",
        embedding_model="local-embed",
        effective_embedding_model="local-embed",
        embedding_model_version="v1",
        embedding_prompt_version="lyrics-v1",
        embedding_dimensions=2,
        vector_collection_strict_validation=strict,
    )


class _FakeCollection:
    def __init__(self, metadata: dict[str, str | int] | None = None) -> None:
        self.metadata = metadata
        self.query_calls: list[dict[str, Any]] = []

    def query(self, **kwargs: Any) -> dict[str, list[list[Any]]]:
        self.query_calls.append(kwargs)
        return {
            "ids": [[]],
            "distances": [[]],
            "metadatas": [[]],
            "documents": [[]],
        }


class _FakeClient:
    def __init__(self, collection: _FakeCollection | None = None) -> None:
        self.collection = collection

    def get_or_create_collection(
        self,
        *,
        name: str,
        metadata: dict[str, str | int],
    ) -> _FakeCollection:
        del name
        if self.collection is None:
            self.collection = _FakeCollection(metadata)
        return self.collection


@pytest.mark.asyncio
async def test_namespace_empty_result_does_not_fallback_to_unfiltered(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    client = _FakeClient()
    monkeypatch.setattr(chroma_store_module, "get_settings", lambda: _settings())
    monkeypatch.setattr(chromadb, "HttpClient", lambda **_: client)

    store = ChromaTrackVectorStore()
    assert store.available is True
    assert await store.query_similar(embedding=[0.1, 0.2], n_results=5) == []
    assert client.collection is not None
    assert len(client.collection.query_calls) == 1
    assert client.collection.query_calls[0]["where"] == {"vector_namespace": "default"}


@pytest.mark.asyncio
async def test_legacy_mode_keeps_unfiltered_fallback(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    client = _FakeClient()
    monkeypatch.setattr(
        chroma_store_module,
        "get_settings",
        lambda: _settings(strict=False),
    )
    monkeypatch.setattr(chromadb, "HttpClient", lambda **_: client)

    store = ChromaTrackVectorStore()
    assert await store.query_similar(embedding=[0.1, 0.2], n_results=5) == []
    assert client.collection is not None
    assert len(client.collection.query_calls) == 2
    assert client.collection.query_calls[0]["where"] == {"vector_namespace": "default"}
    assert "where" not in client.collection.query_calls[1]


@pytest.mark.asyncio
async def test_query_dimension_mismatch_is_rejected(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    client = _FakeClient()
    monkeypatch.setattr(chroma_store_module, "get_settings", lambda: _settings())
    monkeypatch.setattr(chromadb, "HttpClient", lambda **_: client)

    store = ChromaTrackVectorStore()
    with pytest.raises(ValueError, match="dimension mismatch"):
        await store.query_similar(embedding=[0.1], n_results=5)


def test_strict_collection_metadata_mismatch_disables_store(
    monkeypatch: pytest.MonkeyPatch,
    caplog: pytest.LogCaptureFixture,
) -> None:
    existing = _FakeCollection(
        {
            "hnsw:space": "cosine",
            "embedding_provider": "openai_compatible",
            "embedding_model": "other-model",
            "embedding_model_version": "v1",
            "embedding_dimensions": 2,
            "prompt_version": "lyrics-v1",
        }
    )
    client = _FakeClient(existing)
    monkeypatch.setattr(chroma_store_module, "get_settings", lambda: _settings())
    monkeypatch.setattr(chromadb, "HttpClient", lambda **_: client)

    store = ChromaTrackVectorStore()
    assert store.available is False
    assert "metadata mismatch" in str(store.init_error)
    assert any(r.levelname == "ERROR" and "metadata mismatch" in r.message for r in caplog.records)


def test_read_only_store_never_creates_missing_collection(monkeypatch, caplog) -> None:
    class ReadClient:
        def get_collection(self, *, name):
            raise RuntimeError("missing collection")

        def get_or_create_collection(self, **kwargs):
            pytest.fail("evaluation must not create collections")

    monkeypatch.setattr(chroma_store_module, "get_settings", lambda: _settings())
    monkeypatch.setattr(chromadb, "HttpClient", lambda **_: ReadClient())
    store = ChromaTrackVectorStore(read_only=True)
    assert not store.available
    assert "missing collection" in caplog.text
