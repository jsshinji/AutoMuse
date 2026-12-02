"""Best-effort storage for one retrieval query per recommendation context.

Candidate provenance belongs in ``music_recommendation_retrieval_snapshot``.
The vectors live here once per context so offline retrieval comparisons can
replay the exact query without multiplying two large arrays by every returned
candidate.
"""

from __future__ import annotations

import logging
from dataclasses import dataclass

from sqlalchemy import text

from tan_recommender.infrastructure.db import get_engine


logger = logging.getLogger(__name__)


@dataclass(frozen=True, slots=True)
class QuerySnapshotRow:
    context_id: str
    recommendation_id: str | None
    driver_id: str
    target_effect: str | None
    audio_arm: str | None
    audio_retrieval_used: bool
    lyrics_query_text: str
    audio_query_text: str | None
    lyrics_query_embedding: list[float] | None
    audio_query_embedding: list[float] | None
    vector_namespace: str
    lyrics_collection: str | None
    lyrics_embedding_provider: str
    lyrics_embedding_model: str
    lyrics_embedding_model_version: str
    lyrics_prompt_version: str
    lyrics_embedding_dimensions: int | None
    audio_collection: str | None
    audio_embedding_provider: str | None
    audio_embedding_model: str | None
    audio_embedding_model_version: str | None
    audio_prompt_version: str | None
    audio_embedding_dimensions: int | None


_INSERT_SQL = text(
    """
    INSERT INTO music_recommendation_query_snapshot (
        context_id,
        recommendation_id,
        driver_id,
        target_effect,
        audio_arm,
        audio_retrieval_used,
        lyrics_query_text,
        audio_query_text,
        lyrics_query_embedding,
        audio_query_embedding,
        vector_namespace,
        lyrics_collection,
        lyrics_embedding_provider,
        lyrics_embedding_model,
        lyrics_embedding_model_version,
        lyrics_prompt_version,
        lyrics_embedding_dimensions,
        audio_collection,
        audio_embedding_provider,
        audio_embedding_model,
        audio_embedding_model_version,
        audio_prompt_version,
        audio_embedding_dimensions
    )
    VALUES (
        :context_id,
        :recommendation_id,
        :driver_id,
        :target_effect,
        :audio_arm,
        :audio_retrieval_used,
        :lyrics_query_text,
        :audio_query_text,
        :lyrics_query_embedding,
        :audio_query_embedding,
        :vector_namespace,
        :lyrics_collection,
        :lyrics_embedding_provider,
        :lyrics_embedding_model,
        :lyrics_embedding_model_version,
        :lyrics_prompt_version,
        :lyrics_embedding_dimensions,
        :audio_collection,
        :audio_embedding_provider,
        :audio_embedding_model,
        :audio_embedding_model_version,
        :audio_prompt_version,
        :audio_embedding_dimensions
    )
    ON CONFLICT (context_id) DO UPDATE SET
        recommendation_id = EXCLUDED.recommendation_id,
        driver_id = EXCLUDED.driver_id,
        target_effect = EXCLUDED.target_effect,
        audio_arm = EXCLUDED.audio_arm,
        audio_retrieval_used = EXCLUDED.audio_retrieval_used,
        lyrics_query_text = EXCLUDED.lyrics_query_text,
        audio_query_text = EXCLUDED.audio_query_text,
        lyrics_query_embedding = EXCLUDED.lyrics_query_embedding,
        audio_query_embedding = EXCLUDED.audio_query_embedding,
        vector_namespace = EXCLUDED.vector_namespace,
        lyrics_collection = EXCLUDED.lyrics_collection,
        lyrics_embedding_provider = EXCLUDED.lyrics_embedding_provider,
        lyrics_embedding_model = EXCLUDED.lyrics_embedding_model,
        lyrics_embedding_model_version = EXCLUDED.lyrics_embedding_model_version,
        lyrics_prompt_version = EXCLUDED.lyrics_prompt_version,
        lyrics_embedding_dimensions = EXCLUDED.lyrics_embedding_dimensions,
        audio_collection = EXCLUDED.audio_collection,
        audio_embedding_provider = EXCLUDED.audio_embedding_provider,
        audio_embedding_model = EXCLUDED.audio_embedding_model,
        audio_embedding_model_version = EXCLUDED.audio_embedding_model_version,
        audio_prompt_version = EXCLUDED.audio_prompt_version,
        audio_embedding_dimensions = EXCLUDED.audio_embedding_dimensions,
        created_at = NOW()
    """
)


class RecommendationQuerySnapshotRepository:
    async def record(self, row: QuerySnapshotRow) -> bool:
        """Store the latest query for a context without affecting delivery."""

        try:
            async with get_engine().begin() as conn:
                await conn.execute(
                    _INSERT_SQL,
                    {name: getattr(row, name) for name in row.__dataclass_fields__},
                )
        except Exception as exc:  # pragma: no cover - best effort storage
            logger.warning(
                "failed to record query snapshot context_id=%s: %s",
                row.context_id,
                exc,
            )
            return False
        return True
