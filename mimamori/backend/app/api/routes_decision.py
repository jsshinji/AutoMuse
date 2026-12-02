from fastapi import APIRouter, Depends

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

