from __future__ import annotations

import logging

from tan_recommender.schemas.recommender_service_models import (
    InterventionContext,
    RecommendationCandidate,
    RecommendationDecideRequest,
    RecommendationDecideResponse,
    RecommenderTrace,
)

from tan_recommender.application.recommendation_v2.ab_bucketing import (
    CONTROL,
    TREATMENT,
    assign_arm,
    bucket_key,
)
from tan_recommender.application.recommendation_v2.filters import CandidateFilter
from tan_recommender.application.recommendation_v2.models import RetrievedCandidate, RetrievalContext
from tan_recommender.application.recommendation_v2.profile import RetrievalContextBuilder
from tan_recommender.application.recommendation_v2.reranker import PersonalizationReranker
from tan_recommender.application.recommendation_v2.retrieval import SemanticRetriever
from tan_recommender.application.recommendation_v2.stage_timing import (
    STAGE_CATALOG_PERSIST,
    STAGE_EMBEDDING,
    STAGE_FILTER,
    STAGE_LLM_REWRITE,
    STAGE_METADATA_ENRICHMENT,
    STAGE_RERANK,
    STAGE_SNAPSHOT_PERSIST,
    STAGE_TOTAL,
    STAGE_VECTOR_QUERY,
    StageTimings,
)
from tan_recommender.infrastructure.repositories.recommendation_retrieval_snapshot_repository import (
    RecommendationRetrievalSnapshotRepository,
    RetrievalSnapshotRow,
)
from tan_recommender.infrastructure.repositories.recommendation_query_snapshot_repository import (
    QuerySnapshotRow,
    RecommendationQuerySnapshotRepository,
)
from tan_recommender.infrastructure.repositories.track_catalog_repository import TrackCatalogRepository
from tan_recommender.infrastructure.settings import get_settings


logger = logging.getLogger(__name__)


def _confidence_from_score(count: int, top_score: float | None) -> float:
    if count == 0 or top_score is None:
        return 0.55
    return round(min(0.95, max(0.55, 0.55 + (top_score * 0.4))), 2)


class RecommendationOrchestrator:
    def __init__(self) -> None:
        self._settings = get_settings()
        self._context_builder = RetrievalContextBuilder()
        self._retriever = SemanticRetriever()
        self._reranker = PersonalizationReranker()
        self._filter = CandidateFilter()
        self._track_catalog = TrackCatalogRepository()
        self._retrieval_snapshot = RecommendationRetrievalSnapshotRepository()
        self._query_snapshot = RecommendationQuerySnapshotRepository()

    async def decide(self, request: RecommendationDecideRequest) -> RecommendationDecideResponse:
        timings = StageTimings()
        with timings.measure(STAGE_TOTAL):
            response = await self._decide(request, timings)
        self._log_latency(request, timings)
        self._apply_latencies(response, timings)
        return response

    def _log_latency(
        self,
        request: RecommendationDecideRequest,
        timings: StageTimings,
    ) -> None:
        """One line per decide, so latency is measurable from a server log.

        Phase C gates on the end-to-end re-recommendation latency, and the
        acceptance run happens against a dev server -- not under a debugger.
        Emitted at INFO for every request, including the non-intervention ones,
        because the comparison between the two paths is the point.
        """

        intervention = request.intervention_context
        logger.info(
            "decide latency context_id=%s driver=%s intervention_id=%s attempt_no=%s %s",
            request.context_id,
            request.driver_id,
            intervention.intervention_id if intervention else None,
            intervention.attempt_no if intervention else None,
            timings.as_log_fields(),
        )

    @staticmethod
    def _apply_latencies(
        response: RecommendationDecideResponse,
        timings: StageTimings,
    ) -> None:
        """Fill the trace's per-stage numbers, which used to be literal zeros."""

        by_name = {call.get("name"): call for call in response.trace.tool_calls}

        context_call = by_name.get("context_builder.compose_and_embed")
        if context_call is not None:
            context_call["latency_ms"] = timings.ms(STAGE_LLM_REWRITE, STAGE_EMBEDDING)
            context_call["llm_rewrite_ms"] = timings.ms(STAGE_LLM_REWRITE)
            context_call["embedding_ms"] = timings.ms(STAGE_EMBEDDING)

        retrieval_call = by_name.get("candidate_provider.chroma_rag_retrieval")
        if retrieval_call is not None:
            retrieval_call["latency_ms"] = timings.ms(
                STAGE_VECTOR_QUERY, STAGE_METADATA_ENRICHMENT
            )
            retrieval_call["vector_query_ms"] = timings.ms(STAGE_VECTOR_QUERY)
            retrieval_call["metadata_enrichment_ms"] = timings.ms(
                STAGE_METADATA_ENRICHMENT
            )

        rerank_call = by_name.get("reranker.personalize")
        if rerank_call is not None:
            rerank_call["latency_ms"] = timings.ms(STAGE_RERANK, STAGE_FILTER)

        response.trace.tool_calls.append(
            {
                "name": "decide.total",
                "status": "ok",
                "latency_ms": timings.ms(STAGE_TOTAL),
                "catalog_persist_ms": timings.ms(STAGE_CATALOG_PERSIST),
                "snapshot_persist_ms": timings.ms(STAGE_SNAPSHOT_PERSIST),
            }
        )

    async def _decide(
        self,
        request: RecommendationDecideRequest,
        timings: StageTimings,
    ) -> RecommendationDecideResponse:
        allowed_sources = set(request.candidate_policy.allowed_sources)
        semantic_source = "item_cf" if "item_cf" in allowed_sources else "cf_seed_fallback"
        semantic_allowed = "item_cf" in allowed_sources or "cf_seed_fallback" in allowed_sources
        retrieval_limit = max(30, request.candidate_policy.limit * 10)

        candidates: list[RetrievedCandidate] = []
        candidate_source = "none"
        fallback_reason: str | None = None
        tool_calls: list[dict[str, str | int]] = []
        strategy = "CHROMA_RAG_TOP_N"
        # Captured here so the retrieval snapshot can record which reranker arm
        # ordered this list even when the semantic branch is skipped entirely.
        effect_arm: str | None = None
        context: RetrievalContext | None = None

        intervention = request.intervention_context
        audio_arm = self._audio_arm(request=request, intervention=intervention)
        audio_used = False

        if semantic_allowed:
            context = await self._context_builder.build(
                request,
                timings=timings,
                audio_allowed=audio_arm == TREATMENT,
            )
            retrieved = await self._retriever.retrieve(
                context=context,
                limit=retrieval_limit,
                driver_id=request.driver_id,
                timings=timings,
            )
            audio_used = audio_arm == TREATMENT and context.audio_retrieval_used
            # Excluded before ranking: a track this intervention already played
            # cannot be returned, so it must not consume a per-artist slot nor
            # cost an effect-score lookup.
            retrieved = self._filter.exclude_tracks(
                retrieved, request.candidate_policy.exclude_track_ids
            )
            with timings.measure(STAGE_RERANK):
                rerank_result = await self._reranker.rerank(
                    retrieved,
                    driver_id=request.driver_id,
                    # Bucketing is deterministic on context_id so a retried
                    # decide lands in the same A/B arm -- except during an
                    # intervention, where the whole session shares one arm.
                    context_id=request.context_id,
                    intervention=intervention,
                )
            effect_arm = rerank_result.arm
            with timings.measure(STAGE_FILTER):
                filtered = self._filter.apply(
                    rerank_result.candidates,
                    intervention_diversity=intervention is not None,
                    limit=request.candidate_policy.limit,
                )
            candidates = filtered[: request.candidate_policy.limit]
            if candidates:
                candidate_source = semantic_source
            else:
                fallback_reason = "semantic_empty"
            tool_calls.append(
                {
                    "name": "context_builder.compose_and_embed",
                    "status": "ok",
                    "latency_ms": 0,
                    "llm_provider": self._settings.llm_provider,
                    "llm_model": self._settings.effective_llm_model,
                    "embedding_provider": self._settings.embedding_provider,
                    "embedding_model": self._settings.effective_embedding_model,
                }
            )
            tool_calls.append(
                {
                    "name": "candidate_provider.chroma_rag_retrieval",
                    "status": "ok",
                    "latency_ms": 0,
                    "collection": self._settings.chroma_collection
                    or self._settings.chroma_collection_name
                    or "track_features_v1",
                }
            )
            # Emitted on every decide, like reranker.effect_arm, so the caller
            # can tell which arm a recommendation came from without waiting for
            # the snapshot table to be queried.
            tool_calls.append(
                {
                    "name": "retrieval.audio_arm",
                    "status": audio_arm,
                    "audio_used": int(audio_used),
                    "latency_ms": 0,
                }
            )
            tool_calls.append(
                {
                    "name": "reranker.personalize",
                    "status": rerank_result.reason,
                    "latency_ms": 0,
                }
            )
            # Recorded on every decide so the two arms can be compared later
            # from the stored snapshots, not just while the flag is on.
            tool_calls.append(
                {
                    "name": "reranker.effect_arm",
                    "status": rerank_result.arm,
                    "latency_ms": 0,
                }
            )
            if rerank_result.applied:
                strategy = (
                    "CHROMA_RAG_RERANKED_EFFECT"
                    if rerank_result.effect_applied
                    else "CHROMA_RAG_RERANKED"
                )
            if intervention is not None:
                # Appended only during an intervention, so a non-intervention
                # trace has exactly the tool calls it had before Phase C.
                tool_calls.append(
                    {
                        "name": "intervention.re_recommend",
                        "status": f"attempt_{intervention.attempt_no}",
                        "latency_ms": 0,
                        "intervention_id": intervention.intervention_id,
                        "excluded_track_count": len(
                            request.candidate_policy.exclude_track_ids
                        ),
                        "previous_result_count": len(intervention.previous_results),
                        "remaining_attempts": intervention.remaining_attempts,
                        "ab_bucket_key": "intervention_id",
                    }
                )
        else:
            fallback_reason = "semantic_not_allowed"

        with timings.measure(STAGE_CATALOG_PERSIST):
            await self._persist_catalog(candidates)

        with timings.measure(STAGE_SNAPSHOT_PERSIST):
            await self._persist_query_snapshot(
                request=request,
                context=context,
                audio_arm=audio_arm,
                audio_used=audio_used,
            )
            await self._persist_retrieval_snapshot(
                request=request,
                candidates=candidates,
                candidate_source=candidate_source,
                strategy=strategy,
                effect_arm=effect_arm,
                audio_arm=audio_arm,
                audio_used=audio_used,
            )

        recommendations = self._to_recommendations(candidates)
        return RecommendationDecideResponse(
            request_id=request.request_id,
            recommendation_id=f"rec-{request.context_id}",
            candidate_source=candidate_source,
            degraded=not bool(recommendations),
            confidence=_confidence_from_score(
                count=len(recommendations),
                top_score=recommendations[0].score if recommendations else None,
            ),
            recommendations=recommendations,
            trace=RecommenderTrace(
                model_version="semantic_v4_configurable_models",
                strategy=strategy,
                fallback_reason=fallback_reason,
                tool_calls=tool_calls,
            ),
        )

    async def _persist_catalog(self, candidates: list[RetrievedCandidate]) -> None:
        persistable = [
            item
            for item in candidates
            if item.title != "Unknown Title" and item.artist != "Unknown Artist"
        ]
        if not persistable:
            return
        await self._track_catalog.upsert_tracks(
            [
                {
                    "track_id": item.track_id,
                    "title": item.title,
                    "artist": item.artist,
                    "album": item.album,
                    "external_url": item.external_url,
                    "image_url": item.image_url,
                    "source": "chroma_rag",
                }
                for item in persistable
            ]
        )

    def _audio_arm(
        self,
        *,
        request: RecommendationDecideRequest,
        intervention: InterventionContext | None,
    ) -> str:
        """Which retrieval arm this request belongs to.

        Namespaced separately from the effect-rerank experiment: sharing a
        namespace would put every request in the same arm of both, making the
        two indistinguishable. See ``ab_bucketing``.
        """

        if (
            not self._settings.audio_retrieval_enabled
            or self._settings.fusion_weight_audio <= 0
        ):
            return CONTROL
        if not self._settings.audio_retrieval_ab_enabled:
            return TREATMENT

        return assign_arm(
            key=bucket_key(
                context_id=request.context_id,
                driver_id=request.driver_id,
                intervention=intervention,
            ),
            treatment_ratio=self._settings.audio_retrieval_ab_treatment_ratio,
            namespace="audio_retrieval",
        )

    async def _persist_query_snapshot(
        self,
        *,
        request: RecommendationDecideRequest,
        context: RetrievalContext | None,
        audio_arm: str,
        audio_used: bool,
    ) -> None:
        """Persist the exact query once so P2 can replay both vector stores."""

        if not self._settings.retrieval_snapshot_enabled or context is None:
            return

        audio_attempted = context.audio_query_embedding is not None
        await self._query_snapshot.record(
            QuerySnapshotRow(
                context_id=request.context_id,
                recommendation_id=f"rec-{request.context_id}",
                driver_id=request.driver_id,
                target_effect=request.target_effect,
                audio_arm=audio_arm,
                audio_retrieval_used=audio_used,
                lyrics_query_text=context.retrieval_query_text,
                audio_query_text=context.audio_query_text,
                lyrics_query_embedding=context.query_embedding,
                audio_query_embedding=context.audio_query_embedding,
                vector_namespace=self._settings.chroma_namespace or "",
                lyrics_collection=(
                    self._settings.chroma_collection
                    or self._settings.chroma_collection_name
                    or None
                ),
                lyrics_embedding_provider=self._settings.embedding_provider,
                lyrics_embedding_model=self._settings.effective_embedding_model,
                lyrics_embedding_model_version=self._settings.embedding_model_version,
                lyrics_prompt_version=self._settings.embedding_prompt_version,
                lyrics_embedding_dimensions=self._settings.embedding_dimensions,
                audio_collection=(
                    self._settings.audio_chroma_collection if audio_attempted else None
                ),
                audio_embedding_provider=(
                    self._settings.audio_embedding_provider if audio_attempted else None
                ),
                audio_embedding_model=(
                    self._settings.audio_embedding_model if audio_attempted else None
                ),
                audio_embedding_model_version=(
                    self._settings.audio_embedding_model_version if audio_attempted else None
                ),
                audio_prompt_version=(
                    self._settings.audio_embedding_prompt_version if audio_attempted else None
                ),
                audio_embedding_dimensions=(
                    self._settings.audio_embedding_dimensions if audio_attempted else None
                ),
            )
        )

    async def _persist_retrieval_snapshot(
        self,
        *,
        request: RecommendationDecideRequest,
        candidates: list[RetrievedCandidate],
        candidate_source: str,
        strategy: str,
        effect_arm: str | None,
        audio_arm: str,
        audio_used: bool,
    ) -> None:
        """Record what retrieval produced, so outcomes can be attributed to it.

        Only the candidates actually returned are stored: the driver could not
        have reacted to the rest, and the full recall set would grow the table
        by an order of magnitude for no extra answer.
        """

        if not self._settings.retrieval_snapshot_enabled or not candidates:
            return

        # Assignment stays in audio_arm even when embedding/vector lookup fails.
        # Actual exposure must not be inferred from assignment alone.
        audio_enabled = audio_used
        rows = [
            RetrievalSnapshotRow(
                context_id=request.context_id,
                recommendation_id=f"rec-{request.context_id}",
                driver_id=request.driver_id,
                track_id=item.track_id,
                target_effect=request.target_effect,
                rank=rank,
                candidate_source=candidate_source,
                strategy=strategy,
                audio_enabled=audio_enabled,
                audio_arm=audio_arm,
                effect_arm=effect_arm,
                lyrics_similarity=(
                    item.score_detail.get("lyrics_similarity")
                    if item.score_detail.get("lyrics_hit", 1.0) else None
                ),
                audio_similarity=(
                    item.score_detail.get("audio_similarity")
                    if audio_enabled and item.score_detail.get("audio_hit", 1.0) else None
                ),
                fusion_weight_lyrics=item.score_detail.get("fusion_weight_lyrics"),
                fusion_weight_audio=item.score_detail.get("fusion_weight_audio"),
                fused_score=item.score_detail.get("semantic_similarity"),
                final_score=item.score,
                why=item.why,
                lyrics_collection=(
                    self._settings.chroma_collection
                    or self._settings.chroma_collection_name
                    or None
                ),
                audio_collection=(
                    self._settings.audio_chroma_collection if audio_enabled else None
                ),
                audio_embedding_model=(
                    self._settings.audio_embedding_model if audio_enabled else None
                ),
                audio_prompt_version=(
                    self._settings.audio_embedding_prompt_version if audio_enabled else None
                ),
            )
            for rank, item in enumerate(candidates)
        ]
        await self._retrieval_snapshot.record(rows)

    def _to_recommendations(
        self,
        candidates: list[RetrievedCandidate],
    ) -> list[RecommendationCandidate]:
        return [
            RecommendationCandidate(
                track_id=item.track_id,
                title=item.title,
                artist=item.artist,
                album=item.album,
                image_url=item.image_url,
                external_url=item.external_url,
                score=item.score,
                score_detail=item.score_detail,
                why=item.why,
            )
            for item in candidates
        ]
