from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Any

from tan_recommender.application.track_features.providers import LrclibMetadataClient
from tan_recommender.application.track_features.repository import TrackFeatureRepository
from tan_recommender.infrastructure.ai.factory import create_embedding_model
from tan_recommender.infrastructure.ai.protocols import EmbeddingModel
from tan_recommender.infrastructure.vector_store.chroma_store import ChromaTrackVectorStore, VectorTrackRecord


_TERM_RE = re.compile(r"[a-z0-9]+")


def _dedupe(values: list[str], limit: int) -> list[str]:
    result: list[str] = []
    for value in values:
        normalized = value.strip().lower()
        if not normalized or normalized in result:
            continue
        result.append(normalized)
        if len(result) >= limit:
            break
    return result


def _extract_terms(playlist_names: list[str], limit: int = 10) -> list[str]:
    terms: list[str] = []
    for name in playlist_names:
        lowered = name.strip().lower()
        if not lowered:
            continue
        terms.extend(_TERM_RE.findall(lowered))
    return _dedupe(terms, limit)


@dataclass(slots=True)
class TrackFeatureBuildStats:
    processed: int = 0
    succeeded: int = 0
    failed: int = 0


class TrackFeatureBuilderService:
    def __init__(self, *, embedder: EmbeddingModel | None = None) -> None:
        self._repo = TrackFeatureRepository()
        self._lrclib = LrclibMetadataClient()
        self._embedder = embedder or create_embedding_model()
        self._vector_store = ChromaTrackVectorStore()

    async def seed_known_metadata(self, *, limit: int, driver_id: str | None = None) -> int:
        return await self._repo.seed_known_metadata(limit=limit, driver_id=driver_id)

    async def count_missing(self) -> int:
        return await self._repo.count_missing()

    async def index_ready(self, *, limit: int, driver_id: str | None = None) -> int:
        rows = await self._repo.list_ready_rows(limit=limit, driver_id=driver_id)
        indexed = 0
        for row in rows:
            track_id = str(row.get("track_id") or "").strip()
            if not track_id:
                continue
            vector = self._to_float_vector(row.get("embedding_vector_json"))
            if not vector:
                continue
            title = str(row.get("title") or "").strip()
            artist = str(row.get("artist") or "").strip()
            album = str(row.get("album") or "").strip()
            source = str(row.get("source") or "").strip()
            document = "\n".join(
                [
                    f"title: {title}",
                    f"artist: {artist}",
                    f"album: {album}",
                    f"source: {source}",
                ]
            )
            metadata = {
                "track_id": track_id,
                "title": title,
                "artist": artist,
                "album": album,
                "source": source,
                "embedding_model": str(row.get("embedding_model") or ""),
            }
            await self._vector_store.upsert_track(
                VectorTrackRecord(
                    track_id=track_id,
                    embedding=vector,
                    document=document,
                    metadata=metadata,
                )
            )
            indexed += 1
        return indexed

    async def build_missing(self, limit: int) -> TrackFeatureBuildStats:
        rows = await self._repo.list_missing(limit=limit)
        stats = TrackFeatureBuildStats(processed=len(rows), succeeded=0, failed=0)
        for row in rows:
            track_id = str(row.get("track_id") or "")
            if not track_id:
                stats.failed += 1
                continue

            await self._repo.mark_building(track_id)
            try:
                payload = await self._build_feature_payload(row)
                await self._vector_store.upsert_track(
                    VectorTrackRecord(
                        track_id=track_id,
                        embedding=payload["embedding_vector"],
                        document=payload["embedding_text"],
                        metadata=payload["vector_metadata"],
                    )
                )
                await self._repo.save_feature_success(
                    track_id=track_id,
                    genres=payload["genres"],
                    tags=payload["tags"],
                    lyrics_text=payload["lyrics_text"],
                    lyrics_language=payload["lyrics_language"],
                    metadata=payload["metadata"],
                    embedding_vector=payload["embedding_vector"],
                    embedding_model=self._embedder.model_id,
                )
                stats.succeeded += 1
            except Exception as exc:
                await self._repo.save_feature_failure(track_id=track_id, error_message=str(exc))
                stats.failed += 1
        return stats

    def _to_float_vector(self, value: Any) -> list[float] | None:
        if not isinstance(value, list) or not value:
            return None
        converted: list[float] = []
        for item in value:
            try:
                converted.append(float(item))
            except (TypeError, ValueError):
                return None
        return converted

    async def _build_feature_payload(self, row: dict[str, Any]) -> dict[str, Any]:
        track_id = str(row.get("track_id") or "")
        title = str(row.get("title") or "").strip()
        artist = str(row.get("artist") or "").strip()
        album = str(row.get("album") or "").strip()
        source = str(row.get("source") or "").strip()

        lyrics_text, lyrics_language = await self._lrclib.fetch_lyrics(title, artist)
        playlist_names = await self._repo.load_playlist_context_terms(track_id, limit=6)
        playlist_context_terms = _extract_terms(playlist_names, limit=12)

        genres: list[str] = []
        tags: list[str] = []
        metadata = {
            "playlist_names": playlist_names,
            "playlist_context_terms": playlist_context_terms,
            "lyrics_available": bool(lyrics_text),
            "source": source,
        }
        vector_metadata = {
            "track_id": track_id,
            "title": title,
            "artist": artist,
            "album": album,
            "source": source,
            "embedding_model": self._embedder.model_id,
        }

        embedding_text = self._build_embedding_input(
            title=title,
            artist=artist,
            album=album,
            genres=genres,
            tags=tags,
            playlist_context_terms=playlist_context_terms,
            lyrics_text=lyrics_text,
        )
        embedding_vector = await self._embedder.embed(embedding_text)

        return {
            "genres": genres,
            "tags": tags,
            "lyrics_text": lyrics_text,
            "lyrics_language": lyrics_language,
            "metadata": metadata,
            "embedding_vector": embedding_vector,
            "embedding_text": embedding_text,
            "vector_metadata": vector_metadata,
        }

    def _build_embedding_input(
        self,
        *,
        title: str,
        artist: str,
        album: str,
        genres: list[str],
        tags: list[str],
        playlist_context_terms: list[str],
        lyrics_text: str | None,
    ) -> str:
        lyrics_snippet = (lyrics_text or "").strip()[:1800]
        parts = [
            f"title: {title}",
            f"artist: {artist}",
            f"album: {album}",
            f"genres: {', '.join(genres)}",
            f"tags: {', '.join(tags)}",
            f"playlist_context_terms: {', '.join(playlist_context_terms)}",
            f"lyrics: {lyrics_snippet}",
        ]
        return "\n".join(parts)
