from fastapi import APIRouter, Depends

from app.schemas.request_models import MusicPlaybackExecuteRequest
from app.schemas.response_models import MusicPlaybackExecuteResponse
from app.services.playback_service import PlaybackService

router = APIRouter()


def get_service() -> PlaybackService:
    return PlaybackService()


@router.post("/playback/execute", response_model=MusicPlaybackExecuteResponse)
async def post_playback_execute(
    payload: MusicPlaybackExecuteRequest,
    service: PlaybackService = Depends(get_service),
) -> MusicPlaybackExecuteResponse:
    return await service.execute(payload)

