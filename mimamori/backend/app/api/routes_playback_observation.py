"""Playback observation endpoints (self-improving reranker, Phase 1).

These are control and inspection endpoints. Observation itself runs in the
background supervisor; nothing here starts a session on its own, because a
session must correspond to real playback rather than to a client's claim.
"""

from __future__ import annotations

from datetime import datetime, timedelta, timezone
from uuid import UUID

from fastapi import APIRouter, Depends, Query

from app.infra.repositories.playback_observation_repository import (
    PlaybackObservationRepository,
)
from app.infra.owner_lease import get_owner_lease
from app.infra.settings import get_settings
from app.schemas.playback_observation_models import (
    PlaybackObservationActionResponse,
    PlaybackObservationRecentResponse,
    PlaybackObservationSessionResponse,
    PlaybackObservationStartRequest,
    PlaybackObservationStatusResponse,
    PlaybackObservationStopRequest,
)
from app.services.playback_observation.service import get_observation_service


router = APIRouter()

_DISABLED_MESSAGE = (
    "playback observation is disabled; set PLAYBACK_OBSERVATION_ENABLED=true"
)

# The client reports intent; the service needs an end_reason from the
# non-user/user vocabulary used by the scoring rules.
_CLIENT_END_REASONS = {"user_skip": "user_skip", "stopped": "pause_timeout"}


def get_repository() -> PlaybackObservationRepository:
    return PlaybackObservationRepository()


@router.get(
    "/playback/observation/status",
    response_model=PlaybackObservationStatusResponse,
)
async def get_observation_status(
    repo: PlaybackObservationRepository = Depends(get_repository),
) -> PlaybackObservationStatusResponse:
    settings = get_settings()
    lease = get_owner_lease()
    owner = lease.status() if lease is not None else None

    service = get_observation_service()
    if service is None:
        # Either observation is off, or this instance is standby because
        # another process holds the owner lease. `owner` is what separates the
        # two, and only the second one is expected to change on its own.
        return PlaybackObservationStatusResponse(
            enabled=settings.playback_observation_enabled,
            running=False,
            owner=owner,
        )

    return PlaybackObservationStatusResponse(
        enabled=True,
        owner=owner,
        forward_backlog=await repo.forward_backlog(
            max_attempts=settings.observation_forward_max_attempts
        ),
        **service.status(),
    )


@router.post(
    "/playback/observation/start",
    response_model=PlaybackObservationActionResponse,
)
async def post_observation_start(
    payload: PlaybackObservationStartRequest,
) -> PlaybackObservationActionResponse:
    service = get_observation_service()
    if service is None:
        return PlaybackObservationActionResponse(
            result="disabled", message=_DISABLED_MESSAGE
        )

    service.note_system_playback(payload.track_id)
    return PlaybackObservationActionResponse(
        result="accepted",
        message=(
            "marked as a system-initiated playback; the outgoing track will not "
            "be graded as a user skip"
        ),
    )


@router.post(
    "/playback/observation/stop",
    response_model=PlaybackObservationActionResponse,
)
async def post_observation_stop(
    payload: PlaybackObservationStopRequest,
) -> PlaybackObservationActionResponse:
    service = get_observation_service()
    if service is None:
        return PlaybackObservationActionResponse(
            result="disabled", message=_DISABLED_MESSAGE
        )

    ended = await service.report_stop(
        end_reason=_CLIENT_END_REASONS[payload.end_reason],
        position_ms=payload.position_ms,
    )
    if not ended:
        return PlaybackObservationActionResponse(
            result="ignored", message="no active observation session"
        )
    return PlaybackObservationActionResponse(
        result="accepted", message="observation session closed"
    )


@router.get(
    "/playback/observation/recent",
    response_model=PlaybackObservationRecentResponse,
)
async def get_recent_observations(
    driver_id: str | None = Query(default=None),
    limit: int = Query(default=20, ge=1, le=200),
    window_hours: int = Query(default=24, ge=1, le=24 * 90),
    repo: PlaybackObservationRepository = Depends(get_repository),
) -> PlaybackObservationRecentResponse:
    since = datetime.now(timezone.utc) - timedelta(hours=window_hours)
    return PlaybackObservationRecentResponse(
        driver_id=driver_id,
        outcomes=await repo.list_recent_outcomes(driver_id=driver_id, limit=limit),
        grade_distribution=await repo.grade_distribution(
            driver_id=driver_id, since=since
        ),
    )


@router.get(
    "/playback/observation/{play_session_id}",
    response_model=PlaybackObservationSessionResponse,
)
async def get_observation_session(
    play_session_id: UUID,
    repo: PlaybackObservationRepository = Depends(get_repository),
) -> PlaybackObservationSessionResponse:
    detail = await repo.get_session_detail(play_session_id)
    if detail is None:
        return PlaybackObservationSessionResponse(result="not_found")
    return PlaybackObservationSessionResponse(result="found", session=detail)
