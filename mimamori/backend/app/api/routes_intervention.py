"""Read-only intervention loop endpoints (Phase A).

Two callers, both read-only:

* the tension bridge, which checks whether a driver is mid-intervention before
  posting a trigger. That check is an optimisation and never a correctness
  dependency -- the bridge posts anyway when this endpoint is unavailable, and
  the server-side rule is what actually holds the line (design document 4.1).
* dashboards and acceptance runs, which read the transition trail. In shadow
  mode that trail is the entire product of the phase.

Nothing here mutates a session. The loop is advanced only by the observation
tick.
"""

from __future__ import annotations

from datetime import datetime, timedelta, timezone
from uuid import UUID

from fastapi import APIRouter, Depends, Query

from app.infra.repositories.intervention_repository import (
    InterventionRepository,
    InterventionSessionRow,
)
from app.infra.settings import get_settings
from app.schemas.intervention_models import (
    InterventionActiveResponse,
    InterventionMetricsResponse,
    InterventionSummary,
    InterventionTransitionsResponse,
)
from app.services.intervention.coordinator import get_coordinator


router = APIRouter()


def get_repository() -> InterventionRepository:
    return InterventionRepository()


def _iso(value: object) -> str | None:
    if value is None:
        return None
    return str(value).replace("+00:00", "Z")


def _summary(row: InterventionSessionRow) -> InterventionSummary:
    return InterventionSummary(
        intervention_id=str(row.intervention_id),
        driver_id=row.driver_id,
        state=row.state,
        target_effect=row.target_effect,
        target_low=row.target_low,
        target_high=row.target_high,
        target_rule_version=row.target_rule_version,
        attempt_no=row.attempt_no,
        max_attempts=row.max_attempts,
        candidates_remaining=row.candidates_remaining,
        baseline_fusion_mean=row.baseline_fusion_mean,
        current_fusion_mean=row.current_fusion_mean,
        current_distance=row.current_distance,
        consecutive_unknown=row.consecutive_unknown,
        verify_rebounds=row.verify_rebounds,
        started_at_utc=row.started_at_utc.isoformat().replace("+00:00", "Z"),
        deadline_at_utc=row.deadline_at_utc.isoformat().replace("+00:00", "Z"),
        last_evaluated_at_utc=(
            row.last_evaluated_at_utc.isoformat().replace("+00:00", "Z")
            if row.last_evaluated_at_utc is not None
            else None
        ),
        end_reason=row.end_reason,
    )


def _loop_enabled() -> bool:
    """True when the loop is configured on.

    Read from settings rather than from the coordinator handle, so the endpoint
    answers correctly even before the supervisor has started -- otherwise a
    caller polling during boot would be told the loop is off.
    """

    coordinator = get_coordinator()
    if coordinator is not None:
        return coordinator.enabled
    return get_settings().intervention_loop_enabled


@router.get("/intervention/active", response_model=InterventionActiveResponse)
async def get_active_intervention(
    driver_id: str | None = Query(default=None),
    repo: InterventionRepository = Depends(get_repository),
) -> InterventionActiveResponse:
    enabled = _loop_enabled()
    if not enabled:
        return InterventionActiveResponse(enabled=False, active=False, driver_id=driver_id)

    resolved = driver_id or get_settings().spotify_default_driver_id
    row = await repo.load_active(resolved)
    coordinator = get_coordinator()

    return InterventionActiveResponse(
        enabled=True,
        active=row is not None,
        driver_id=resolved,
        intervention=_summary(row) if row is not None else None,
        shadow=coordinator.shadow if coordinator is not None else True,
    )


@router.get("/intervention/metrics", response_model=InterventionMetricsResponse)
async def get_intervention_metrics(
    window_hours: int = Query(default=24, ge=1, le=24 * 90),
    repo: InterventionRepository = Depends(get_repository),
) -> InterventionMetricsResponse:
    """Counts for Phase D, and for reading a run afterwards.

    The evaluation interval reported under ``history`` is the measured one.
    The observation loop sleeps its poll interval *after* finishing a tick, so
    its period is that interval plus however long the tick took -- the
    2026-08-30 acceptance measured 34.4-34.6s against a configured 30s.
    Calibrating against the configured value would be calibrating against a
    number the system never actually produces.
    """

    if not _loop_enabled():
        return InterventionMetricsResponse(enabled=False, window_hours=window_hours)

    coordinator = get_coordinator()
    since = datetime.now(timezone.utc) - timedelta(hours=window_hours)

    return InterventionMetricsResponse(
        enabled=True,
        shadow=coordinator.shadow if coordinator is not None else True,
        window_hours=window_hours,
        # Empty on a standby instance, which holds no lease and therefore runs
        # no loop. `history` still answers, because it comes from the database.
        runtime=coordinator.status() if coordinator is not None else {},
        history=await repo.metrics_summary(since=since),
    )


@router.get(
    "/intervention/{intervention_id}/transitions",
    response_model=InterventionTransitionsResponse,
)
async def get_intervention_transitions(
    intervention_id: UUID,
    limit: int = Query(default=200, ge=1, le=1000),
    repo: InterventionRepository = Depends(get_repository),
) -> InterventionTransitionsResponse:
    if not _loop_enabled():
        return InterventionTransitionsResponse(result="disabled")

    session = await repo.load(intervention_id)
    if session is None:
        return InterventionTransitionsResponse(result="not_found")

    rows = await repo.list_transitions(intervention_id, limit=limit)
    return InterventionTransitionsResponse(
        result="found",
        intervention_id=str(intervention_id),
        transitions=[
            {**row, "occurred_at_utc": _iso(row.get("occurred_at_utc"))} for row in rows
        ],
    )
