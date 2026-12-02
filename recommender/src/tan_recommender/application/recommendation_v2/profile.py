from __future__ import annotations

import asyncio
import logging

from tan_recommender.application.recommendation_v2.audio_query_adapter import AudioQueryAdapter
from tan_recommender.application.recommendation_v2.models import RetrievalContext
from tan_recommender.application.recommendation_v2.rag_query_builder import RagQueryBuilder
from tan_recommender.application.recommendation_v2.stage_timing import (
    STAGE_EMBEDDING,
    STAGE_LLM_REWRITE,
    StageTimings,
)
from tan_recommender.infrastructure.ai.factory import (
    create_audio_embedding_model,
    create_embedding_model,
)
from tan_recommender.infrastructure.ai.protocols import EmbeddingModel
from tan_recommender.infrastructure.settings import get_settings
from tan_recommender.schemas.recommender_service_models import RecommendationDecideRequest


logger = logging.getLogger(__name__)


class RetrievalContextBuilder:
    def __init__(
        self,
        *,
        embedder: EmbeddingModel | None = None,
        audio_embedder: EmbeddingModel | None = None,
        rag_query_builder: RagQueryBuilder | None = None,
        audio_query_adapter: AudioQueryAdapter | None = None,
    ) -> None:
        settings = get_settings()
        self._embedder = embedder or create_embedding_model()
        self._rag_query_builder = rag_query_builder or RagQueryBuilder()
        self._audio_enabled = bool(
            settings.audio_retrieval_enabled and settings.fusion_weight_audio > 0
        )
        self._audio_embedder = audio_embedder
        if self._audio_enabled and self._audio_embedder is None:
            self._audio_embedder = create_audio_embedding_model(settings)
        self._audio_query_adapter = audio_query_adapter or AudioQueryAdapter()
        # The v1 adapter is a two-entry lookup table, so every /decide was
        # asking the local CLAP endpoint to re-embed one of two fixed strings.
        # That endpoint is a single-instance service that serialises inference,
        # which made it a queueing point on the request path for no gain.
        # Caching its answers leaves CLAP as a warm-up dependency instead.
        #
        # Keyed on the query text alone: the embedder and its model identity
        # are fixed for the lifetime of this builder, and the builder itself is
        # a process-wide singleton (``main.py`` module scope), so the text is
        # the only part of the cache key that varies.
        self._audio_query_embeddings: dict[str, list[float]] = {}
        self._audio_query_embedding_lock = asyncio.Lock()

    async def build(
        self,
        request: RecommendationDecideRequest,
        *,
        timings: StageTimings | None = None,
        audio_allowed: bool = True,
    ) -> RetrievalContext:
        """Build the query context. ``audio_allowed=False`` forces lyrics-only.

        That is how a control-arm request opts out: with no audio embedding,
        ``SemanticRetriever`` takes the single-branch path it already takes
        when the branch is off or its embedder failed. No separate code path,
        so the control arm is the pre-audio behaviour rather than an imitation
        of it.
        """

        timings = timings if timings is not None else StageTimings()
        with timings.measure(STAGE_LLM_REWRITE):
            query_bundle = await self._rag_query_builder.build(request)
        raw_context = query_bundle.raw_context_text
        retrieval_query = query_bundle.retrieval_query_text
        audio_query = (
            self._audio_query_adapter.adapt(request)
            if self._audio_enabled and audio_allowed
            else None
        )
        with timings.measure(STAGE_EMBEDDING):
            query_embedding, audio_query_embedding = await asyncio.gather(
                self._embed_query_text(retrieval_query),
                self._embed_audio_query_text(audio_query),
            )
        return RetrievalContext(
            raw_context_text=raw_context,
            retrieval_query_text=retrieval_query,
            query_embedding=query_embedding,
            audio_query_text=audio_query,
            audio_query_embedding=audio_query_embedding,
        )

    async def _embed_query_text(self, query_text: str) -> list[float] | None:
        try:
            return await self._embedder.embed(query_text)
        except Exception as exc:
            logger.warning(
                "retrieval query embedding failed model=%s error_type=%s",
                self._embedder.model_id,
                type(exc).__name__,
            )
            return None

    async def warm_audio_query_cache(self) -> int:
        """Pre-embed the adapter's fixed queries. Returns how many are cached.

        Optional: the lazy path fills the same cache after one request per
        effect. Call this to spend that cost at start-up instead. A CLAP
        endpoint that is down here is not fatal -- the branch degrades to
        lyrics-only exactly as it does per request.
        """

        for query_text in sorted(self._audio_query_adapter.known_queries):
            await self._embed_audio_query_text(query_text)
        return len(self._audio_query_embeddings)

    async def _embed_audio_query_text(self, query_text: str | None) -> list[float] | None:
        if not query_text or self._audio_embedder is None:
            return None
        embedder = self._audio_embedder
        if query_text not in self._audio_query_adapter.known_queries:
            # A query built per request: embed it and move on. Caching it would
            # grow without bound, and taking the warm-up lock would serialise
            # requests that have nothing to share.
            return await self._embed_audio_query(embedder, query_text)

        cached = self._audio_query_embeddings.get(query_text)
        if cached is not None:
            return cached
        # Serialised so that concurrent first requests make one call rather
        # than N -- CLAP serialises them anyway, so without this they would
        # queue behind each other on the request path. Once the cache is warm
        # this lock is never taken.
        async with self._audio_query_embedding_lock:
            cached = self._audio_query_embeddings.get(query_text)
            if cached is not None:
                return cached
            embedding = await self._embed_audio_query(embedder, query_text)
            if embedding:
                self._audio_query_embeddings[query_text] = embedding
            return embedding

    @staticmethod
    async def _embed_audio_query(
        embedder: EmbeddingModel,
        query_text: str,
    ) -> list[float] | None:
        try:
            return await embedder.embed(query_text)
        except Exception as exc:
            logger.warning(
                "audio query embedding failed model=%s error_type=%s",
                embedder.model_id,
                type(exc).__name__,
            )
            return None
