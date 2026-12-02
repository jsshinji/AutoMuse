from __future__ import annotations

import asyncio
import logging

from tan_recommender.application.recommendation_v2.models import RetrievedCandidate, RetrievalContext
from tan_recommender.application.recommendation_v2.stage_timing import (
    STAGE_METADATA_ENRICHMENT,
    STAGE_VECTOR_QUERY,
    StageTimings,
)
from tan_recommender.infrastructure.adapters.spotify_client import SpotifyClient
from tan_recommender.infrastructure.repositories.main_music_catalog_repository import (
    MainMusicCatalogRepository,
)
from tan_recommender.infrastructure.settings import get_settings
from tan_recommender.infrastructure.vector_store.chroma_store import (
    ChromaTrackVectorStore,
    audio_collection_config,
    VectorMatch,
)


logger = logging.getLogger(__name__)


def _clamp(score: float, low: float = 0.0, high: float = 1.0) -> float:
    return max(low, min(high, score))


def _pick(metadata: dict[str, object], *keys: str) -> str | None:
    for key in keys:
        raw = metadata.get(key)
        if raw is None:
            continue
        text = str(raw).strip()
        if text:
            return text
    return None


def _line_value(document: str | None, prefix: str) -> str | None:
    if not document:
        return None
    lowered_prefix = prefix.lower()
    for line in document.splitlines():
        stripped = line.strip()
        if stripped.lower().startswith(lowered_prefix):
            value = stripped[len(prefix) :].strip()
            if value:
                return value
    return None


def _genres(metadata: dict[str, object], document: str | None) -> tuple[str, ...]:
    """Style tags for one hit, from metadata if present, else the document.

    The vector index built by ``track_features.builder`` writes genres into the
    embedded text -- a ``genres: a, b, c`` line -- but not into the Chroma
    metadata, so the document is the only source for an index that already
    exists. Reading metadata first means a future index that does carry them
    needs no change here.
    """

    raw = metadata.get("genres") or metadata.get("genre")
    values: list[str] = []
    if isinstance(raw, (list, tuple)):
        values = [str(item) for item in raw]
    elif isinstance(raw, str):
        values = raw.split(",")
    else:
        line = _line_value(document, "genres:")
        if line:
            values = line.split(",")

    seen: dict[str, None] = {}
    for value in values:
        normalized = value.strip().lower()
        if normalized:
            seen.setdefault(normalized, None)
    return tuple(seen)


def _spotify_track_uri(track_id: str) -> str:
    normalized = track_id.strip()
    if not normalized:
        return normalized
    if normalized.startswith("spotify:track:"):
        return normalized
    return f"spotify:track:{normalized}"


def _normalize_track_id(hit: VectorMatch) -> str | None:
    metadata = hit.metadata if isinstance(hit.metadata, dict) else {}
    raw = _pick(
        metadata,
        "track_id",
        "spotify_track_id",
        "spotify_track_uri",
        "spotify_uri",
        "uri",
    )
    if raw:
        if raw.startswith("spotify:track:"):
            return raw
        if raw.startswith("spotify:"):
            return raw
        return _spotify_track_uri(raw)
    if hit.track_id.startswith("spotify:track:"):
        return hit.track_id
    return None


class SemanticRetriever:
    def __init__(self) -> None:
        settings = get_settings()
        self._vector_store = ChromaTrackVectorStore()
        self._audio_enabled = bool(
            settings.audio_retrieval_enabled and settings.fusion_weight_audio > 0
        )
        self._audio_vector_store: ChromaTrackVectorStore | None = None
        self._lyrics_weight = float(settings.fusion_weight_lyrics)
        self._audio_weight = float(settings.fusion_weight_audio)
        if self._audio_enabled:
            if not settings.audio_chroma_collection:
                raise RuntimeError(
                    "AUDIO_COLLECTION is required when AUDIO_RETRIEVAL_ENABLED=true"
                )
            if abs(self._lyrics_weight + self._audio_weight - 1.0) > 1e-6:
                raise RuntimeError(
                    "FUSION_WEIGHT_LYRICS and FUSION_WEIGHT_AUDIO must sum to 1"
                )
            self._audio_vector_store = ChromaTrackVectorStore(
                config=audio_collection_config(settings)
            )
        self._main_catalog = MainMusicCatalogRepository()
        self._spotify = SpotifyClient()
        self._query_multiplier = 6
        self._metadata_enrichment_limit = 6

    async def retrieve(
        self,
        *,
        context: RetrievalContext,
        limit: int,
        driver_id: str | None = None,
        timings: StageTimings | None = None,
    ) -> list[RetrievedCandidate]:
        timings = timings if timings is not None else StageTimings()
        context.audio_retrieval_used = False
        can_query_lyrics = bool(context.query_embedding)
        can_query_audio = bool(
            self._audio_enabled
            and self._audio_weight > 0
            and self._audio_vector_store is not None
            and context.audio_query_embedding
        )
        if not can_query_lyrics and not can_query_audio:
            return []

        lyrics_hits: list[VectorMatch] = []
        audio_hits: list[VectorMatch] = []
        query_limit = max(40, limit * self._query_multiplier)
        with timings.measure(STAGE_VECTOR_QUERY):
            lyrics_hits, audio_hits = await asyncio.gather(
                self._query_hits(
                    store=self._vector_store,
                    embedding=context.query_embedding or [],
                    n_results=query_limit,
                    branch="lyrics",
                )
                if can_query_lyrics
                else asyncio.sleep(0, result=[]),
                self._query_hits(
                    store=self._audio_vector_store,
                    embedding=context.audio_query_embedding or [],
                    n_results=query_limit,
                    branch="audio",
                )
                if can_query_audio and self._audio_vector_store is not None
                else asyncio.sleep(0, result=[]),
            )

        context.audio_retrieval_used = bool(self._best_hits_by_track(audio_hits))
        scored = self.rank_hits(
            lyrics_hits=lyrics_hits,
            audio_hits=audio_hits,
            lyrics_weight=self._lyrics_weight,
            audio_weight=self._audio_weight,
        )
        if context.audio_retrieval_used and not any(
            hit.similarity > 0 for hit in self._best_hits_by_track(lyrics_hits).values()
        ):
            logger.warning("semantic retrieval degraded to audio-only ranking")
        with timings.measure(STAGE_METADATA_ENRICHMENT):
            return await self._enrich_missing_metadata(scored[:limit], driver_id=driver_id)

    @classmethod
    def rank_hits(
        cls,
        *,
        lyrics_hits: list[VectorMatch],
        audio_hits: list[VectorMatch],
        lyrics_weight: float,
        audio_weight: float,
    ) -> list[RetrievedCandidate]:
        """Shared deterministic fusion for live retrieval and offline evaluation."""
        lyrics_by_track = cls._best_hits_by_track(lyrics_hits)
        audio_by_track = cls._best_hits_by_track(audio_hits) if audio_weight > 0 else {}
        if not lyrics_by_track and not audio_by_track:
            return []

        lyrics_has_signal = any(hit.similarity > 0 for hit in lyrics_by_track.values())
        audio_has_signal = any(hit.similarity > 0 for hit in audio_by_track.values())
        if lyrics_has_signal and audio_has_signal:
            pass
        elif lyrics_has_signal:
            lyrics_weight = 1.0
            audio_weight = 0.0
        else:
            lyrics_weight = 0.0
            audio_weight = 1.0

        by_track_id: dict[str, RetrievedCandidate] = {}
        for track_id in lyrics_by_track.keys() | audio_by_track.keys():
            lyrics_hit = lyrics_by_track.get(track_id)
            audio_hit = audio_by_track.get(track_id)
            lyrics_score = _clamp(lyrics_hit.similarity) if lyrics_hit else 0.0
            audio_score = _clamp(audio_hit.similarity) if audio_hit else 0.0
            fused_score = _clamp(
                lyrics_weight * lyrics_score + audio_weight * audio_score
            )
            hit = cls._merge_hits(
                lyrics_hit=lyrics_hit,
                audio_hit=audio_hit,
                fused_score=fused_score,
            )
            candidate = cls._to_candidate(hit=hit, track_id=track_id)
            candidate.score = fused_score
            candidate.score_detail.update(
                {
                    "semantic_similarity": round(fused_score, 6),
                    "lyrics_similarity": round(lyrics_score, 6),
                    "audio_similarity": round(audio_score, 6),
                    "lyrics_hit": float(lyrics_hit is not None),
                    "audio_hit": float(audio_hit is not None),
                    "fusion_weight_lyrics": lyrics_weight,
                    "fusion_weight_audio": audio_weight,
                }
            )
            if lyrics_hit and audio_hit:
                candidate.why = "weighted lyrics/audio semantic fusion"
            elif audio_hit:
                candidate.why = "audio semantic match"
            else:
                candidate.why = "lyrics semantic match"
            by_track_id[track_id] = candidate

        return sorted(by_track_id.values(), key=lambda item: (-item.score, item.track_id))

    @staticmethod
    async def _query_hits(
        *,
        store: ChromaTrackVectorStore,
        embedding: list[float],
        n_results: int,
        branch: str,
    ) -> list[VectorMatch]:
        try:
            return await store.query_similar(
                embedding=embedding,
                n_results=n_results,
            )
        except Exception as exc:
            logger.warning("%s semantic retrieval vector query failed: %s", branch, exc)
            return []

    @staticmethod
    def _best_hits_by_track(hits: list[VectorMatch]) -> dict[str, VectorMatch]:
        by_track_id: dict[str, VectorMatch] = {}
        for hit in hits:
            track_id = _normalize_track_id(hit)
            if not track_id:
                continue
            existing = by_track_id.get(track_id)
            if existing is None or hit.similarity > existing.similarity:
                by_track_id[track_id] = hit
        return by_track_id

    @staticmethod
    def _merge_hits(
        *,
        lyrics_hit: VectorMatch | None,
        audio_hit: VectorMatch | None,
        fused_score: float,
    ) -> VectorMatch:
        primary = lyrics_hit or audio_hit
        if primary is None:
            raise ValueError("at least one vector hit is required")
        audio_metadata = audio_hit.metadata if audio_hit else {}
        lyrics_metadata = lyrics_hit.metadata if lyrics_hit else {}
        return VectorMatch(
            track_id=primary.track_id,
            similarity=fused_score,
            distance=1.0 - fused_score,
            metadata={**audio_metadata, **lyrics_metadata},
            document=(lyrics_hit.document if lyrics_hit else None)
            or (audio_hit.document if audio_hit else None),
        )

    @staticmethod
    def _to_candidate(*, hit: VectorMatch, track_id: str) -> RetrievedCandidate:
        metadata = hit.metadata if isinstance(hit.metadata, dict) else {}
        title = (
            _pick(metadata, "title", "song_title", "track_title", "name")
            or _line_value(hit.document, "title:")
            or "Unknown Title"
        )
        artist = (
            _pick(metadata, "artist", "primary_artist_text", "artist_name")
            or _line_value(hit.document, "artist:")
            or "Unknown Artist"
        )
        album = _pick(metadata, "album", "album_name") or _line_value(hit.document, "album:")
        image_url = _pick(metadata, "image_url", "cover_url")
        external_url = _pick(metadata, "external_url", "spotify_url", "track_url")
        distance = float(hit.distance) if hit.distance is not None else None
        score = _clamp(hit.similarity)

        why = (
            f"chroma semantic match, cosine distance={round(distance, 6)}"
            if distance is not None
            else "chroma semantic match"
        )
        return RetrievedCandidate(
            track_id=track_id,
            title=title,
            artist=artist,
            album=album,
            image_url=image_url,
            external_url=external_url,
            score=score,
            score_detail={
                "semantic_similarity": round(score, 6),
                "vector_distance": round(distance, 6) if distance is not None else -1.0,
            },
            why=why,
            genres=_genres(metadata, hit.document),
        )

    async def _enrich_missing_metadata(
        self,
        candidates: list[RetrievedCandidate],
        *,
        driver_id: str | None,
    ) -> list[RetrievedCandidate]:
        enrichment_targets = candidates[: self._metadata_enrichment_limit]
        missing_track_ids = [
            item.track_id
            for item in enrichment_targets
            if item.title == "Unknown Title" or item.artist == "Unknown Artist"
        ]
        if not missing_track_ids:
            return candidates

        main_db_tracks = await self._main_catalog.get_tracks_by_ids(missing_track_ids)
        missing_after_db = [
            track_id for track_id in missing_track_ids if track_id not in main_db_tracks
        ]
        if missing_after_db:
            logger.info(
                "semantic retrieval metadata enrichment main_db_partial driver=%s requested=%s resolved=%s unresolved=%s",
                driver_id,
                len(missing_track_ids),
                len(main_db_tracks),
                len(missing_after_db),
            )
        else:
            logger.info(
                "semantic retrieval metadata enrichment main_db_resolved driver=%s requested=%s",
                driver_id,
                len(missing_track_ids),
            )

        spotify_tracks = await self._spotify.get_tracks_by_ids(
            missing_after_db,
            driver_id=driver_id,
        )
        metadata_tracks = {**main_db_tracks, **spotify_tracks}
        if not metadata_tracks:
            logger.info(
                "semantic retrieval metadata enrichment unresolved driver=%s missing_count=%s",
                driver_id,
                len(missing_track_ids),
            )
            return candidates

        enriched_count = 0
        for item in enrichment_targets:
            track = metadata_tracks.get(item.track_id)
            if not track:
                continue
            enriched = False
            if item.title == "Unknown Title":
                item.title = str(track.get("title") or item.title)
                enriched = True
            if item.artist == "Unknown Artist":
                item.artist = str(track.get("artist") or item.artist)
                enriched = True
            if not item.album:
                album = track.get("album")
                item.album = str(album) if album else item.album
                enriched = enriched or bool(album)
            if not item.image_url:
                image_url = track.get("image_url")
                item.image_url = str(image_url) if image_url else item.image_url
                enriched = enriched or bool(image_url)
            if not item.external_url:
                external_url = track.get("external_url")
                item.external_url = str(external_url) if external_url else item.external_url
                enriched = enriched or bool(external_url)
            if enriched:
                enriched_count += 1
        logger.info(
            "semantic retrieval metadata enrichment completed driver=%s missing_count=%s enriched_count=%s target_count=%s",
            driver_id,
            len(missing_track_ids),
            enriched_count,
            len(enrichment_targets),
        )
        return candidates
