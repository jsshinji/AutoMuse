from fastapi import APIRouter, Depends

from app.schemas.request_models import MusicObservationIngestRequest
from app.schemas.response_models import MusicObservationIngestResponse
from app.services.observation_service import ObservationService

router = APIRouter()


def get_service() -> ObservationService:
    return ObservationService()


@router.post("/observation/ingest", response_model=MusicObservationIngestResponse)
async def post_observation_ingest(
    payload: MusicObservationIngestRequest,
    service: ObservationService = Depends(get_service),
) -> MusicObservationIngestResponse:
    return await service.ingest(payload)

