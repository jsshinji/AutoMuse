from __future__ import annotations

from datetime import datetime, timezone
from typing import Any

from sqlalchemy import text

from tan_recommender.infrastructure.db import get_engine
from tan_recommender.infrastructure.repositories.spotify_token_repository import SpotifyTokenRepository
from tan_recommender.infrastructure.settings import get_settings

from tan_recommender.app.schemas.dashboard_models import (
    DashboardDbSummary,
    DashboardDriverSummary,
    DashboardRuntimeSummary,
    DashboardSummaryResponse,
    DashboardVectorStoreSummary,
)
from tan_recommender.infrastructure.vector_store.chroma_store import ChromaTrackVectorStore


def _to_int(value: Any) -> int:
    try:
        return int(value or 0)
    except (TypeError, ValueError):
        return 0


class DashboardSummaryService:
    def __init__(self) -> None:
        self._settings = get_settings()
        self._token_repo = SpotifyTokenRepository()
        self._vector_store = ChromaTrackVectorStore()

    async def get_summary(self, driver_id: str | None = None) -> DashboardSummaryResponse:
        db_summary = await self._load_db_summary()
        driver_summary = await self._load_driver_summary(driver_id)
        vector_summary = await self._load_vector_summary()
        runtime_summary = self._load_runtime_summary()

        return DashboardSummaryResponse(
            generated_at_utc=datetime.now(timezone.utc),
            db=db_summary,
            driver=driver_summary,
            vector_store=vector_summary,
            runtime=runtime_summary,
        )

    async def _load_db_summary(self) -> DashboardDbSummary:
        sql = text(
            """
            SELECT
                (SELECT COUNT(*)::BIGINT FROM music_track_catalog) AS catalog_tracks,
                (SELECT COUNT(*)::BIGINT FROM music_track_feature) AS track_features_total,
                (
                    SELECT COUNT(*)::BIGINT
                    FROM music_track_feature
                    WHERE feature_status = 'ready'
                ) AS track_features_ready,
                (
                    SELECT COUNT(*)::BIGINT
                    FROM music_track_feature
                    WHERE feature_status = 'pending'
                ) AS track_features_pending,
                (
                    SELECT COUNT(*)::BIGINT
                    FROM music_track_feature
                    WHERE feature_status = 'building'
                ) AS track_features_building,
                (
                    SELECT COUNT(*)::BIGINT
                    FROM music_track_feature
                    WHERE feature_status = 'failed'
                ) AS track_features_failed,
                (SELECT COUNT(*)::BIGINT FROM music_user_track_event) AS user_events_total,
                (SELECT COUNT(*)::BIGINT FROM music_user_track_score) AS user_scores_total,
                (SELECT MAX(event_at) FROM music_user_track_event) AS latest_event_at,
                (SELECT MAX(built_at) FROM music_track_feature) AS latest_feature_built_at
            """
        )
        try:
            async with get_engine().connect() as conn:
                result = await conn.execute(sql)
                row = result.first()
        except Exception:
            return DashboardDbSummary()

        if row is None:
            return DashboardDbSummary()

        catalog_tracks = _to_int(getattr(row, "catalog_tracks", 0))
        track_features_ready = _to_int(getattr(row, "track_features_ready", 0))
        feature_ready_ratio = (
            min(1.0, round(track_features_ready / catalog_tracks, 4))
            if catalog_tracks > 0
            else 0.0
        )

        return DashboardDbSummary(
            catalog_tracks=catalog_tracks,
            track_features_total=_to_int(getattr(row, "track_features_total", 0)),
            track_features_ready=track_features_ready,
            track_features_pending=_to_int(getattr(row, "track_features_pending", 0)),
            track_features_building=_to_int(getattr(row, "track_features_building", 0)),
            track_features_failed=_to_int(getattr(row, "track_features_failed", 0)),
            feature_ready_ratio=feature_ready_ratio,
            user_events_total=_to_int(getattr(row, "user_events_total", 0)),
            user_scores_total=_to_int(getattr(row, "user_scores_total", 0)),
            latest_event_at=getattr(row, "latest_event_at", None),
            latest_feature_built_at=getattr(row, "latest_feature_built_at", None),
        )

    async def _load_driver_summary(self, driver_id: str | None) -> DashboardDriverSummary:
        normalized_driver_id = (driver_id or "").strip() or None
        if not normalized_driver_id:
            return DashboardDriverSummary()

        token_snapshot = await self._token_repo.get_snapshot(normalized_driver_id)

        sql = text(
            """
            SELECT
                (
                    SELECT COUNT(*)::BIGINT
                    FROM music_user_track_event
                    WHERE driver_id = :driver_id
                ) AS events_total,
                (
                    SELECT COUNT(*)::BIGINT
                    FROM music_user_track_event
                    WHERE driver_id = :driver_id
                      AND event_at >= NOW() - INTERVAL '7 day'
                ) AS events_7d,
                (
                    SELECT COUNT(*)::BIGINT
                    FROM music_user_track_score
                    WHERE driver_id = :driver_id
                      AND score > 0
                ) AS positive_scores,
                (
                    SELECT COUNT(*)::BIGINT
                    FROM music_user_track_score
                    WHERE driver_id = :driver_id
                      AND score < 0
                ) AS negative_scores,
                (
                    SELECT MAX(event_at)
                    FROM music_user_track_event
                    WHERE driver_id = :driver_id
                ) AS latest_event_at
            """
        )

        try:
            async with get_engine().connect() as conn:
                result = await conn.execute(sql, {"driver_id": normalized_driver_id})
                row = result.first()
        except Exception:
            row = None

        if row is None:
            events_total = 0
            events_7d = 0
            positive_scores = 0
            negative_scores = 0
            latest_event_at = None
        else:
            events_total = _to_int(getattr(row, "events_total", 0))
            events_7d = _to_int(getattr(row, "events_7d", 0))
            positive_scores = _to_int(getattr(row, "positive_scores", 0))
            negative_scores = _to_int(getattr(row, "negative_scores", 0))
            latest_event_at = getattr(row, "latest_event_at", None)

        return DashboardDriverSummary(
            driver_id=normalized_driver_id,
            spotify_authorized=bool(token_snapshot),
            spotify_token_expired=(token_snapshot.is_expired if token_snapshot else None),
            spotify_token_expires_in_sec=(token_snapshot.expires_in if token_snapshot else None),
            spotify_scope=(token_snapshot.scope if token_snapshot else None),
            events_total=events_total,
            events_7d=events_7d,
            positive_scores=positive_scores,
            negative_scores=negative_scores,
            latest_event_at=latest_event_at,
        )

    async def _load_vector_summary(self) -> DashboardVectorStoreSummary:
        indexed_tracks = await self._vector_store.count_tracks()
        return DashboardVectorStoreSummary(
            available=self._vector_store.available,
            init_error=self._vector_store.init_error,
            persist_path=self._vector_store.persist_path,
            collection_name=self._vector_store.collection_name,
            indexed_tracks=indexed_tracks,
        )

    def _load_runtime_summary(self) -> DashboardRuntimeSummary:
        return DashboardRuntimeSummary(
            openai_embedding_model=self._settings.effective_embedding_model,
            openai_scene_rewrite_enabled=bool(self._settings.effective_llm_enabled),
            openai_scene_model=self._settings.effective_llm_model,
            recommender_max_per_artist=int(self._settings.recommender_max_per_artist),
        )

