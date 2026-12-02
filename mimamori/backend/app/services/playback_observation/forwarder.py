"""Deliver observed playback outcomes to TAN_recommender (Phase 2).

Delivery is decoupled from measurement on purpose. A recommender that is down,
slow or mid-restart must not cost us a measurement, so every outcome is written
locally first and delivery is a separate retry loop over
``forwarded_at IS NULL``. The remote endpoint is idempotent on
``play_session_id``, which is what makes retrying after an ambiguous timeout safe.
"""

from __future__ import annotations

import logging
from dataclasses import dataclass
from datetime import datetime
from uuid import UUID
from typing import Any, Protocol

from pydantic import ValidationError

from app.infra.repositories.playback_observation_repository import (
    PlaybackObservationRepository,
)
from app.schemas.recommender_service_models import (
    RecommendationEffectOutcomeRequest,
    RecommendationEffectOutcomeResponse,
)


logger = logging.getLogger(__name__)

# Fields that are not part of the contract but are worth carrying for later
# analysis, notably prev_track_id for the carry-over effect.
_METADATA_FIELDS = (
    "start_reason",
    "prev_track_id",
    "played_ms",
    "track_duration_ms",
    "is_recommended",
    # The intervention link. `attempt_no` is what decision D2's filter reads on
    # the recommender side to keep attempts after the first out of the ranking;
    # dropping it here would make that filter silently match everything.
    "intervention_id",
    "attempt_no",
    "policy_switch_reason",
)


class EffectOutcomeSender(Protocol):
    async def ingest_effect_outcome(
        self,
        request: RecommendationEffectOutcomeRequest,
    ) -> RecommendationEffectOutcomeResponse: ...


@dataclass(frozen=True, slots=True)
class ForwardSweepResult:
    attempted: int = 0
    delivered: int = 0
    failed: int = 0
    rejected: int = 0


def _jsonable(value: Any) -> Any:
    """UUIDs reach the wire as strings.

    ``metadata`` is serialised to JSONB on the recommender side, and a raw UUID
    would fail validation there rather than here, which is a long way from the
    cause.
    """

    return str(value) if isinstance(value, UUID) else value


def build_request(row: dict[str, Any]) -> RecommendationEffectOutcomeRequest:
    """Map a pending outcome row onto the wire contract.

    Raises ``ValidationError`` when the stored measurement cannot satisfy the
    contract, which the caller treats as a permanent rather than transient
    failure.
    """

    occurred_at = row.get("ended_at_utc") or row.get("scored_at")
    metadata = {
        key: _jsonable(row.get(key))
        for key in _METADATA_FIELDS
        if row.get(key) is not None
    }
    started_at = row.get("started_at_utc")
    if isinstance(started_at, datetime):
        metadata["started_at_utc"] = started_at.isoformat().replace("+00:00", "Z")

    return RecommendationEffectOutcomeRequest(
        play_session_id=str(row["play_session_id"]),
        context_id=str(row["context_id"]),
        driver_id=str(row["driver_id"]),
        track_id=str(row["track_id"]),
        target_effect=row.get("target_effect"),
        baseline_mean=row.get("baseline_mean"),
        baseline_n=int(row.get("baseline_n") or 0),
        effect_mean=row.get("effect_mean"),
        effect_n=int(row.get("effect_n") or 0),
        coverage_ratio=row.get("coverage_ratio"),
        oriented_gain=row.get("oriented_gain"),
        provisional_grade=row["provisional_grade"],
        unknown_reason=row.get("unknown_reason"),
        end_reason=row.get("end_reason"),
        completion_ratio=row.get("completion_ratio"),
        skip_at_ms=row.get("skip_at_ms"),
        rule_version=str(row["rule_version"]),
        occurred_at_utc=occurred_at,
        metadata=metadata,
    )


class EffectOutcomeForwarder:
    def __init__(
        self,
        *,
        sender: EffectOutcomeSender,
        repository: PlaybackObservationRepository | None = None,
        batch_size: int = 20,
        max_attempts: int = 5,
    ) -> None:
        self._sender = sender
        self._repo = repository or PlaybackObservationRepository()
        self._batch_size = batch_size
        self._max_attempts = max_attempts

    async def forward_row(self, row: dict[str, Any]) -> str:
        """Deliver one row. Returns ``delivered``, ``failed`` or ``rejected``."""

        play_session_id = row["play_session_id"]
        if not isinstance(play_session_id, UUID):
            play_session_id = UUID(str(play_session_id))

        try:
            request = build_request(row)
        except (ValidationError, KeyError, TypeError, ValueError) as exc:
            # The stored measurement cannot satisfy the contract. Retrying will
            # never help, so burn the attempt budget and keep the error visible.
            logger.error(
                "effect outcome %s cannot be encoded, giving up: %s",
                play_session_id,
                exc,
            )
            await self._repo.record_forward_failure(
                play_session_id=play_session_id,
                error=f"encode: {type(exc).__name__}: {exc}",
            )
            return "rejected"

        try:
            response = await self._sender.ingest_effect_outcome(request)
        except Exception as exc:
            await self._repo.record_forward_failure(
                play_session_id=play_session_id,
                error=f"{type(exc).__name__}: {exc}",
            )
            return "failed"

        if response.result == "rejected":
            logger.error(
                "recommender rejected effect outcome %s: %s",
                play_session_id,
                response.message or "no reason given",
            )
            await self._repo.record_forward_failure(
                play_session_id=play_session_id,
                error=f"rejected: {response.message or 'no reason given'}",
            )
            return "rejected"

        # "duplicate" means the recommender already has it, which is a
        # successful outcome for us.
        await self._repo.mark_forwarded(play_session_id=play_session_id)
        logger.info(
            "effect outcome forwarded session=%s result=%s band=%s",
            play_session_id,
            response.result,
            response.baseline_band if response.baseline_band is not None else "-",
        )
        return "delivered"

    async def sweep(self) -> ForwardSweepResult:
        rows = await self._repo.list_pending_forward(
            limit=self._batch_size,
            max_attempts=self._max_attempts,
        )
        if not rows:
            return ForwardSweepResult()

        delivered = failed = rejected = 0
        for row in rows:
            outcome = await self.forward_row(row)
            if outcome == "delivered":
                delivered += 1
            elif outcome == "rejected":
                rejected += 1
            else:
                failed += 1
                # The recommender is unreachable or erroring; stop hammering it
                # and let the next sweep pick the backlog up.
                break

        return ForwardSweepResult(
            attempted=delivered + failed + rejected,
            delivered=delivered,
            failed=failed,
            rejected=rejected,
        )
