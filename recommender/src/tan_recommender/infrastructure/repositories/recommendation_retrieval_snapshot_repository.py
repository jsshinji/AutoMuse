"""Storage for retrieval provenance (text x audio hybrid RAG, P1).

Best-effort, unlike ``track_effect_event_repository``: this is observability,
not a delivery endpoint. A snapshot that fails to store must never turn a
usable recommendation into a failed request, so every exception is swallowed
and logged.

The write is awaited rather than detached. Detaching would hide its cost, and
the one question worth asking about it -- "is this eating the /decide latency
budget?" -- is only answerable if it appears in the stage timings. It is a
single multi-row INSERT for at most ``candidate_policy.limit`` rows.
"""

from __future__ import annotations

import logging
from dataclasses import dataclass

from sqlalchemy import text

from tan_recommender.infrastructure.db import get_engine


logger = logging.getLogger(__name__)


@dataclass(frozen=True, slots=True)
class RetrievalSnapshotRow:
    """One returned candidate, with the retrieval configuration behind it.

    The similarity fields are ``None`` when the branch contributed nothing --
    a fallback candidate, or a branch that was off or failed -- and ``0.0``
    when it ran and scored zero. Collapsing the two would make "the audio
    branch found nothing" indistinguishable from "the audio branch was off".
    """

    context_id: str
    recommendation_id: str | None
    driver_id: str
    track_id: str
    target_effect: str | None
    rank: int
    candidate_source: str | None
    strategy: str | None
    audio_enabled: bool
    audio_arm: str | None
    effect_arm: str | None
    lyrics_similarity: float | None
    audio_similarity: float | None
    fusion_weight_lyrics: float | None
    fusion_weight_audio: float | None
    fused_score: float | None
    final_score: float | None
    why: str | None
    lyrics_collection: str | None
    audio_collection: str | None
    audio_embedding_model: str | None
    audio_prompt_version: str | None


_INSERT_SQL = text(
    """
    INSERT INTO music_recommendation_retrieval_snapshot (
        context_id,
        recommendation_id,
        driver_id,
        track_id,
        target_effect,
        rank,
        candidate_source,
        strategy,
        audio_enabled,
        audio_arm,
        effect_arm,
        lyrics_similarity,
        audio_similarity,
        fusion_weight_lyrics,
        fusion_weight_audio,
        fused_score,
        final_score,
        why,
        lyrics_collection,
        audio_collection,
        audio_embedding_model,
        audio_prompt_version
    )
    VALUES (
        :context_id,
        :recommendation_id,
        :driver_id,
        :track_id,
        :target_effect,
        :rank,
        :candidate_source,
        :strategy,
        :audio_enabled,
        :audio_arm,
        :effect_arm,
        :lyrics_similarity,
        :audio_similarity,
        :fusion_weight_lyrics,
        :fusion_weight_audio,
        :fused_score,
        :final_score,
        :why,
        :lyrics_collection,
        :audio_collection,
        :audio_embedding_model,
        :audio_prompt_version
    )
    ON CONFLICT (context_id, track_id) DO UPDATE SET
        recommendation_id = EXCLUDED.recommendation_id,
        rank = EXCLUDED.rank,
        candidate_source = EXCLUDED.candidate_source,
        strategy = EXCLUDED.strategy,
        audio_enabled = EXCLUDED.audio_enabled,
        audio_arm = EXCLUDED.audio_arm,
        effect_arm = EXCLUDED.effect_arm,
        lyrics_similarity = EXCLUDED.lyrics_similarity,
        audio_similarity = EXCLUDED.audio_similarity,
        fusion_weight_lyrics = EXCLUDED.fusion_weight_lyrics,
        fusion_weight_audio = EXCLUDED.fusion_weight_audio,
        fused_score = EXCLUDED.fused_score,
        final_score = EXCLUDED.final_score,
        why = EXCLUDED.why,
        lyrics_collection = EXCLUDED.lyrics_collection,
        audio_collection = EXCLUDED.audio_collection,
        audio_embedding_model = EXCLUDED.audio_embedding_model,
        audio_prompt_version = EXCLUDED.audio_prompt_version,
        created_at = NOW()
    """
)


class RecommendationRetrievalSnapshotRepository:
    async def record(self, rows: list[RetrievalSnapshotRow]) -> int:
        """Store one decide's returned candidates. Returns rows attempted.

        A retried decide reuses its ``context_id``, so the upsert keeps the
        latest ordering for that context instead of accumulating duplicates.
        The intervention loop sends a fresh ``context_id`` per attempt, so
        those stay as separate rows -- which is what attribution needs.
        """

        if not rows:
            return 0
        params = [
            {
                "context_id": row.context_id,
                "recommendation_id": row.recommendation_id,
                "driver_id": row.driver_id,
                "track_id": row.track_id,
                "target_effect": row.target_effect,
                "rank": row.rank,
                "candidate_source": row.candidate_source,
                "strategy": row.strategy,
                "audio_enabled": row.audio_enabled,
                "audio_arm": row.audio_arm,
                "effect_arm": row.effect_arm,
                "lyrics_similarity": row.lyrics_similarity,
                "audio_similarity": row.audio_similarity,
                "fusion_weight_lyrics": row.fusion_weight_lyrics,
                "fusion_weight_audio": row.fusion_weight_audio,
                "fused_score": row.fused_score,
                "final_score": row.final_score,
                "why": row.why,
                "lyrics_collection": row.lyrics_collection,
                "audio_collection": row.audio_collection,
                "audio_embedding_model": row.audio_embedding_model,
                "audio_prompt_version": row.audio_prompt_version,
            }
            for row in rows
        ]
        try:
            async with get_engine().begin() as conn:
                await conn.execute(_INSERT_SQL, params)
        except Exception as exc:  # pragma: no cover - best effort storage
            logger.warning(
                "failed to record retrieval snapshot context_id=%s rows=%d: %s",
                rows[0].context_id,
                len(rows),
                exc,
            )
            return 0
        return len(rows)
