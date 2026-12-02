"""Strict Chroma adapter for the model-specific audio collection."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

import numpy as np


@dataclass(frozen=True, slots=True)
class AudioVectorRecord:
    vector_id: str
    embedding: list[float]
    document: str
    metadata: dict[str, Any]


def expected_collection_metadata(
    *,
    provider: str,
    model_name: str,
    model_version: str,
    prompt_version: str,
    dimensions: int,
) -> dict[str, str | int]:
    return {
        "hnsw:space": "cosine",
        "embedding_provider": provider,
        "embedding_model": model_name,
        "embedding_model_version": model_version,
        "prompt_version": prompt_version,
        "embedding_dimensions": dimensions,
    }


class ChromaAudioStore:
    def __init__(
        self,
        *,
        host: str,
        port: int,
        collection_name: str,
        metadata: dict[str, str | int],
        client: Any | None = None,
    ) -> None:
        if client is None:
            import chromadb

            client = chromadb.HttpClient(host=host, port=port)
        self.collection_name = collection_name
        self._expected_metadata = metadata
        self._collection = client.get_or_create_collection(
            name=collection_name,
            metadata=metadata,
        )
        actual = self._collection.metadata if isinstance(self._collection.metadata, dict) else {}
        mismatches = [
            f"{key}={actual.get(key)!r} (expected {value!r})"
            for key, value in metadata.items()
            if actual.get(key) != value
        ]
        if mismatches:
            raise RuntimeError("collection metadata mismatch: " + ", ".join(mismatches))

    def count(self) -> int:
        return int(self._collection.count())

    def existing_ids(self, vector_ids: list[str]) -> set[str]:
        if not vector_ids:
            return set()
        result = self._collection.get(ids=vector_ids, include=[])
        raw_ids = result.get("ids", [])
        return {str(value) for value in raw_ids} if isinstance(raw_ids, list) else set()

    def upsert(self, records: list[AudioVectorRecord], *, dimensions: int) -> None:
        if not records:
            return
        for record in records:
            vector = np.asarray(record.embedding, dtype=np.float32)
            if vector.shape != (dimensions,):
                raise ValueError(
                    f"invalid embedding shape for {record.vector_id}: {vector.shape}"
                )
            if not np.isfinite(vector).all() or float(np.linalg.norm(vector)) == 0.0:
                raise ValueError(f"invalid embedding values for {record.vector_id}")
        self._collection.upsert(
            ids=[record.vector_id for record in records],
            embeddings=[record.embedding for record in records],
            documents=[record.document for record in records],
            metadatas=[record.metadata for record in records],
        )

    def query(self, embedding: list[float], *, n_results: int) -> list[dict[str, Any]]:
        result = self._collection.query(
            query_embeddings=[embedding],
            n_results=max(1, n_results),
            include=["distances", "metadatas", "documents"],
        )
        ids = result.get("ids", [[]])[0]
        distances = result.get("distances", [[]])[0]
        metadatas = result.get("metadatas", [[]])[0]
        documents = result.get("documents", [[]])[0]
        rows: list[dict[str, Any]] = []
        for index, vector_id in enumerate(ids):
            distance = float(distances[index])
            rows.append(
                {
                    "vector_id": str(vector_id),
                    "similarity": max(0.0, min(1.0, 1.0 - distance)),
                    "distance": distance,
                    "metadata": metadatas[index],
                    "document": documents[index],
                }
            )
        return rows
