from fastapi import APIRouter, Depends, HTTPException, Query

from app.infra.latest_decision import find_decision_response
from app.schemas.request_models import MusicDecisionRequest
from app.schemas.response_models import MusicDecisionResponse
from app.services.decision_service import DecisionService

router = APIRouter()


def get_service() -> DecisionService:
    return DecisionService()


@router.post("/decision", response_model=MusicDecisionResponse)
async def post_decision(
    payload: MusicDecisionRequest,
    service: DecisionService = Depends(get_service),
) -> MusicDecisionResponse:
    return await service.decide(payload)


@router.get("/decision/latest", response_model=MusicDecisionResponse)
async def get_latest_decision(
    context_id: str | None = Query(default=None, min_length=1),
) -> MusicDecisionResponse:
    """The full stored decision, read-only.

    Unlike ``/player/latest-recommendations`` this keeps the reason, the music
    strategy and the trace, so a screen can explain why the tracks were picked.
    """

    latest = await find_decision_response(context_id)
    if latest is None:
        raise HTTPException(status_code=404, detail="No decision response is available yet.")
    return latest
