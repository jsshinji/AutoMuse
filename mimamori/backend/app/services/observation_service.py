from __future__ import annotations

from datetime import datetime, timezone
import logging

from app.schemas.request_models import MusicObservationIngestRequest
from app.schemas.response_models import MusicObservationIngestResponse
from app.services.feedback_engine import FeedbackEngine


logger = logging.getLogger(__name__)


class ObservationService:
    def __init__(self) -> None:
        self._feedback = FeedbackEngine()

    async def ingest(self, payload: MusicObservationIngestRequest) -> MusicObservationIngestResponse:
        try:
            await self._feedback.ingest_feedback(payload)
        except Exception as exc:  # pragma: no cover - best effort feedback
            logger.warning("feedback ingestion skipped for context=%s: %s", payload.context_id, exc)

        stored_at = payload.ingested_at_utc or datetime.now(timezone.utc)
        return MusicObservationIngestResponse(
            context_id=payload.context_id,
            observe_at_sec=payload.observe_at_sec,
            result="accepted",
            stored_at_utc=stored_at,
            message="observation stored",
        )
