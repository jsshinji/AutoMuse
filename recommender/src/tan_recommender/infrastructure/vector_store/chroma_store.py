from __future__ import annotations

from dataclasses import dataclass
import logging
from pathlib import Path
from typing import Any

from tan_recommender.infrastructure.settings import (
    RecommenderCoreSettings,
    get_project_root,
    get_settings,
)


logger = logging.getLogger(__name__)


def _clamp(value: float, low: float = 0.0, high: float = 1.0) -> float:
    return max(low, min(high, value))


def _resolve_persist_path(raw_path: str) -> str:
    path = Path(raw_path).expanduser()
    if path.is_absolute():
        return str(path)
    return str((get_project_root() / path).resolve())


@dataclass(slots=True)
class VectorTrackRecord:
    track_id: str
    embedding: list[float]
    document: str
    metadata: dict[str, Any]


@dataclass(slots=True)
class VectorMatch:
    track_id: str
    similarity: float
    distance: float | None
    metadata: dict[str, Any]
    document: str | None


@dataclass(frozen=True, slots=True)
class VectorCollectionConfig:
    collection_name: str
    namespace: str
    embedding_provider: str
    embedding_model: str
    embedding_model_version: str
    prompt_version: str
    embedding_dimensions: int | None


def lyrics_collection_config(settings: RecommenderCoreSettings) -> VectorCollectionConfig:
    return VectorCollectionConfig(
        collection_name=(
            settings.chroma_collection
            or settings.chroma_collection_name
            or "track_features_v1"
        ).strip(),
        namespace=(settings.chroma_namespace or "").strip(),
        embedding_provider=settings.embedding_provider.strip(),
        embedding_model=settings.effective_embedding_model.strip(),
        embedding_model_version=settings.embedding_model_version.strip(),
        prompt_version=settings.embedding_prompt_version.strip(),
        embedding_dimensions=settings.embedding_dimensions,
    )


def audio_collection_config(settings: RecommenderCoreSettings) -> VectorCollectionConfig:
    return VectorCollectionConfig(
        collection_name=settings.audio_chroma_collection or "",
        namespace=settings.chroma_namespace or "",
        embedding_provider=settings.audio_embedding_provider,
        embedding_model=settings.audio_embedding_model,
        embedding_model_version=settings.audio_embedding_model_version,
        prompt_version=settings.audio_embedding_prompt_version,
        embedding_dimensions=settings.audio_embedding_dimensions,
    )


def expected_collection_metadata(config: VectorCollectionConfig) -> dict[str, str | int]:
    """The metadata a collection built for ``config`` carries, as the store writes it."""
    metadata: dict[str, str | int] = {
        "hnsw:space": "cosine",
        "embedding_provider": config.embedding_provider.strip(),
        "embedding_model": config.embedding_model.strip(),
        "embedding_model_version": config.embedding_model_version.strip(),
        "prompt_version": config.prompt_version.strip(),
    }
    if config.embedding_dimensions is not None:
        metadata["embedding_dimensions"] = config.embedding_dimensions
    return metadata


def collection_metadata_mismatches(
    metadata: dict[str, Any] | None, config: VectorCollectionConfig
) -> list[str]:
    """What strict validation rejects; empty when the collection matches ``config``."""
    actual = metadata if isinstance(metadata, dict) else {}
    return [
        f"{key}={actual.get(key)!r} (expected {expected!r})"
        for key, expected in expected_collection_metadata(config).items()
        if actual.get(key) != expected
    ]


class ChromaTrackVectorStore:
    def __init__(
        self, *, config: VectorCollectionConfig | None = None, read_only: bool = False
    ) -> None:
        settings = get_settings()
        self._persist_path = _resolve_persist_path(settings.chroma_persist_path.strip())
        resolved = config or lyrics_collection_config(settings)
        self._config = resolved
        self._collection_name = resolved.collection_name.strip()
        self._host = (settings.chroma_host or "").strip()
        self._port = str(settings.chroma_port or "").strip()
        self._namespace = resolved.namespace.strip()
        self._embedding_provider = resolved.embedding_provider.strip()
        self._embedding_model = resolved.embedding_model.strip()
        self._embedding_model_version = resolved.embedding_model_version.strip()
        self._embedding_prompt_version = resolved.prompt_version.strip()
        self._embedding_dimensions = resolved.embedding_dimensions
        self._strict_validation = bool(settings.vector_collection_strict_validation)
        self._read_only = read_only
        self._enabled = True
        self._client = None
        self._collection = None
        self._init_error: str | None = None

        try:
            import chromadb  # type: ignore

            if self._host:
                port = int(self._port) if self._port else 8000
                self._client = chromadb.HttpClient(host=self._host, port=port)
            else:
                self._client = chromadb.PersistentClient(path=self._persist_path)
            collection_metadata = expected_collection_metadata(resolved)
            if read_only:
                self._collection = self._client.get_collection(name=self._collection_name)
            else:
                self._collection = self._client.get_or_create_collection(
                    name=self._collection_name,
                    metadata=collection_metadata,
                )
            self._validate_collection_metadata()
        except Exception as exc:
            self._enabled = False
            self._init_error = str(exc)
            logger.error(
                "semantic retrieval unavailable collection=%s error_type=%s: %s",
                self._collection_name, type(exc).__name__, exc,
            )

    @property
    def available(self) -> bool:
        return bool(self._enabled and self._collection is not None)

    @property
    def init_error(self) -> str | None:
        return self._init_error

    @property
    def persist_path(self) -> str:
        if self._host:
            return f"http://{self._host}:{self._port or '8000'}"
        return self._persist_path

    @property
    def collection_name(self) -> str:
        return self._collection_name

    @property
    def namespace(self) -> str:
        return self._namespace

    def _where_filter(self) -> dict[str, str] | None:
        if not self._namespace:
            return None
        return {"vector_namespace": self._namespace}

    def _legacy_fallback_to_unfiltered(self, items_count: int) -> bool:
        return bool(
            self._namespace
            and items_count == 0
            and not self._strict_validation
        )

    def _validate_collection_metadata(self) -> None:
        if not self._strict_validation or self._collection is None:
            return
        mismatches = collection_metadata_mismatches(
            getattr(self._collection, "metadata", None), self._config
        )
        if mismatches:
            details = ", ".join(mismatches)
            raise RuntimeError(
                f"Chroma collection {self._collection_name!r} metadata mismatch: {details}"
            )

    def _validate_vector_dimensions(self, embedding: list[float]) -> None:
        if self._embedding_dimensions is None:
            return
        if len(embedding) != self._embedding_dimensions:
            raise ValueError(
                "query/index embedding dimension mismatch: "
                f"{len(embedding)} vs {self._embedding_dimensions}"
            )

    async def upsert_track(self, record: VectorTrackRecord) -> None:
        if self._read_only:
            raise RuntimeError("read-only vector store cannot upsert tracks")
        if not self.available:
            raise RuntimeError(f"Chroma unavailable: {self._init_error or 'not initialized'}")
        self._validate_vector_dimensions(record.embedding)
        assert self._collection is not None
        metadata = dict(record.metadata)
        if self._namespace and "vector_namespace" not in metadata:
            metadata["vector_namespace"] = self._namespace
        self._collection.upsert(
            ids=[record.track_id],
            embeddings=[record.embedding],
            metadatas=[metadata],
            documents=[record.document],
        )

    async def count_tracks(self) -> int | None:
        if not self.available:
            return None
        assert self._collection is not None
        try:
            return int(self._collection.count())
        except Exception:
            return None

    async def list_tracks(
        self,
        *,
        limit: int,
        offset: int = 0,
        include_embeddings: bool = False,
    ) -> dict[str, Any]:
        if not self.available:
            return {"total": None, "items": []}
        assert self._collection is not None

        safe_limit = max(1, min(500, int(limit)))
        safe_offset = max(0, int(offset))
        include_fields = ["metadatas", "documents"]
        if include_embeddings:
            include_fields.append("embeddings")

        try:
            total = int(self._collection.count())
        except Exception:
            total = None

        try:
            result = self._collection.get(
                limit=safe_limit,
                offset=safe_offset,
                include=include_fields,
                where=self._where_filter(),
            )
        except Exception:
            return {"total": total, "items": []}

        ids = result.get("ids", [])
        if self._legacy_fallback_to_unfiltered(
            len(ids) if isinstance(ids, list) else 0
        ):
            try:
                result = self._collection.get(
                    limit=safe_limit,
                    offset=safe_offset,
                    include=include_fields,
                )
            except Exception:
                return {"total": total, "items": []}

        ids = result.get("ids", [])
        metadatas = result.get("metadatas", [])
        documents = result.get("documents", [])
        embeddings = result.get("embeddings", []) if include_embeddings else []

        items: list[dict[str, Any]] = []
        row_count = len(ids) if isinstance(ids, list) else 0
        for idx in range(row_count):
            raw_id = ids[idx]
            metadata = metadatas[idx] if idx < len(metadatas) else {}
            document = documents[idx] if idx < len(documents) else None
            embedding = embeddings[idx] if include_embeddings and idx < len(embeddings) else None

            if not isinstance(metadata, dict):
                metadata = {}
            if not isinstance(document, str):
                document = None

            preview: list[float] | None = None
            embedding_dim: int | None = None
            if isinstance(embedding, list):
                embedding_dim = len(embedding)
                try:
                    preview = [float(value) for value in embedding[:8]]
                except (TypeError, ValueError):
                    preview = None

            items.append(
                {
                    "track_id": str(raw_id or "").strip(),
                    "metadata": metadata,
                    "document": document,
                    "embedding_dim": embedding_dim,
                    "embedding_preview": preview,
                }
            )

        return {"total": total, "items": items}

    async def query_similar(
        self,
        *,
        embedding: list[float],
        n_results: int,
    ) -> list[VectorMatch]:
        if not self.available:
            return []
        if not embedding:
            return []
        self._validate_vector_dimensions(embedding)
        assert self._collection is not None

        result = self._collection.query(
            query_embeddings=[embedding],
            n_results=max(1, n_results),
            include=["distances", "metadatas", "documents"],
            where=self._where_filter(),
        )

        ids = result.get("ids", [[]])
        first_row = ids[0] if isinstance(ids, list) and ids else []
        if self._legacy_fallback_to_unfiltered(
            len(first_row) if isinstance(first_row, list) else 0
        ):
            result = self._collection.query(
                query_embeddings=[embedding],
                n_results=max(1, n_results),
                include=["distances", "metadatas", "documents"],
            )

        ids = result.get("ids", [[]])
        distances = result.get("distances", [[]])
        metadatas = result.get("metadatas", [[]])
        documents = result.get("documents", [[]])

        row_ids = ids[0] if isinstance(ids, list) and ids else []
        row_distances = distances[0] if isinstance(distances, list) and distances else []
        row_metadatas = metadatas[0] if isinstance(metadatas, list) and metadatas else []
        row_documents = documents[0] if isinstance(documents, list) and documents else []

        matches: list[VectorMatch] = []
        for idx, raw_id in enumerate(row_ids):
            track_id = str(raw_id or "").strip()
            if not track_id:
                continue
            distance = row_distances[idx] if idx < len(row_distances) else None
            try:
                distance_float = float(distance) if distance is not None else None
            except (TypeError, ValueError):
                distance_float = None
            similarity = _clamp(1.0 - distance_float) if distance_float is not None else 0.0
            metadata = row_metadatas[idx] if idx < len(row_metadatas) else {}
            if not isinstance(metadata, dict):
                metadata = {}
            document = row_documents[idx] if idx < len(row_documents) else None
            matches.append(
                VectorMatch(
                    track_id=track_id,
                    similarity=similarity,
                    distance=distance_float,
                    metadata=metadata,
                    document=document if isinstance(document, str) else None,
                )
            )
        return matches

