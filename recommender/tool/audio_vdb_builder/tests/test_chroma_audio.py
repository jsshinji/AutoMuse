from __future__ import annotations

from typing import Any

import pytest

from tan_audio_vdb.store.chroma_audio import (
    AudioVectorRecord,
    ChromaAudioStore,
    expected_collection_metadata,
)


class FakeCollection:
    def __init__(self, metadata: dict[str, str | int]) -> None:
        self.metadata = metadata
        self.rows: dict[str, dict[str, Any]] = {}

    def count(self) -> int:
        return len(self.rows)

    def get(self, *, ids: list[str], include: list[str]) -> dict[str, Any]:
        return {"ids": [value for value in ids if value in self.rows]}

    def upsert(self, **kwargs: Any) -> None:
        for index, vector_id in enumerate(kwargs["ids"]):
            self.rows[vector_id] = {
                "embedding": kwargs["embeddings"][index],
                "metadata": kwargs["metadatas"][index],
            }


class FakeClient:
    def __init__(self, collection: FakeCollection) -> None:
        self.collection = collection

    def get_or_create_collection(
        self, *, name: str, metadata: dict[str, str | int]
    ) -> FakeCollection:
        return self.collection


def _metadata() -> dict[str, str | int]:
    return expected_collection_metadata(
        provider="clap",
        model_name="model",
        model_version="",
        prompt_version="v1",
        dimensions=2,
    )


def test_store_validates_metadata_and_upserts() -> None:
    collection = FakeCollection(_metadata())
    store = ChromaAudioStore(
        host="unused",
        port=0,
        collection_name="audio",
        metadata=_metadata(),
        client=FakeClient(collection),
    )
    store.upsert(
        [AudioVectorRecord("id", [1.0, 0.0], "doc", {"spotify_track_id": "track"})],
        dimensions=2,
    )
    assert store.count() == 1
    assert store.existing_ids(["id", "missing"]) == {"id"}


def test_store_rejects_metadata_or_dimension_mismatch() -> None:
    wrong = {**_metadata(), "embedding_model": "other"}
    with pytest.raises(RuntimeError, match="metadata mismatch"):
        ChromaAudioStore(
            host="unused",
            port=0,
            collection_name="audio",
            metadata=_metadata(),
            client=FakeClient(FakeCollection(wrong)),
        )

    collection = FakeCollection(_metadata())
    store = ChromaAudioStore(
        host="unused",
        port=0,
        collection_name="audio",
        metadata=_metadata(),
        client=FakeClient(collection),
    )
    with pytest.raises(ValueError, match="shape"):
        store.upsert(
            [AudioVectorRecord("id", [1.0], "doc", {"spotify_track_id": "track"})],
            dimensions=2,
        )
