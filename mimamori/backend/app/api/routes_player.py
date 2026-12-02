from __future__ import annotations

from pathlib import Path
from urllib.parse import urlencode

import httpx
from fastapi import APIRouter, Depends, HTTPException, Query, Request
from fastapi.responses import FileResponse, HTMLResponse, RedirectResponse

from app.infra.settings import get_settings
from app.infra.latest_decision import latest_decision_store
from app.infra.repositories.recommendation_repository import RecommendationRepository
from app.schemas.player_models import (
    LatestRecommendationsResponse,
    PlayerConfigResponse,
    SpotifyPlayerTokenResponse,
    SpotifyTrackResolveRequest,
    SpotifyTrackResolveResponse,
)
from app.services.spotify_player_service import SpotifyPlayerService

router = APIRouter()
PLAYER_TEST_HTML = Path(__file__).resolve().parents[1] / "static" / "player_test.html"
REQUIRED_WEB_PLAYBACK_SCOPES = {"streaming", "user-read-email", "user-read-private"}


def _missing_web_playback_scopes(scope: str | None) -> set[str]:
    granted = {item.strip() for item in (scope or "").split() if item.strip()}
    return REQUIRED_WEB_PLAYBACK_SCOPES - granted


def _ensure_web_playback_token(token: SpotifyPlayerTokenResponse) -> SpotifyPlayerTokenResponse:
    if not token.available:
        return token
    if token.source == "static_env" and token.scope is None:
        return token
    missing = _missing_web_playback_scopes(token.scope)
    if missing:
        raise HTTPException(
            status_code=409,
            detail={
                "code": "SPOTIFY_SCOPE_MISSING",
                "message": "Spotify token is missing Web Playback SDK scopes. Re-login with playback scopes.",
                "missing_scopes": sorted(missing),
                "granted_scope": token.scope,
            },
        )
    return token


def get_service() -> SpotifyPlayerService:
    return SpotifyPlayerService()


@router.post("/player/resolve", response_model=SpotifyTrackResolveResponse)
async def resolve_spotify_track(
    payload: SpotifyTrackResolveRequest,
    service: SpotifyPlayerService = Depends(get_service),
) -> SpotifyTrackResolveResponse:
    return await service.resolve_track(payload)


@router.get("/player/test")
async def spotify_player_test_page() -> FileResponse:
    return FileResponse(PLAYER_TEST_HTML)


@router.get("/player/config", response_model=PlayerConfigResponse)
async def get_player_config() -> PlayerConfigResponse:
    settings = get_settings()
    return PlayerConfigResponse(auto_observation_enabled=settings.auto_observation_enabled)


@router.get("/player/latest-recommendations", response_model=LatestRecommendationsResponse)
async def get_latest_recommendations(
    context_id: str | None = Query(default=None, min_length=1),
) -> LatestRecommendationsResponse:
    repository = RecommendationRepository()
    latest = None
    if context_id:
        latest = await repository.get_decision_response_by_context(context_id)
        fallback = latest_decision_store.get()
        if latest is None and fallback is not None and fallback.context_id == context_id:
            latest = fallback
    else:
        latest = await repository.get_latest_decision_response()
        if latest is None:
            latest = latest_decision_store.get()

    if latest is None:
        raise HTTPException(
            status_code=404,
            detail="No decision response is available yet. Send a mock event first.",
        )

    return LatestRecommendationsResponse(
        context_id=latest.context_id,
        target_effect=latest.decision.target_effect,
        playback_track_id=latest.playback_action.track_id,
        recommendations=latest.recommendations,
    )


@router.get("/player/token", response_model=SpotifyPlayerTokenResponse)
async def get_spotify_player_token(
    driver_id: str | None = Query(default=None, min_length=1),
    service: SpotifyPlayerService = Depends(get_service),
) -> SpotifyPlayerTokenResponse:
    settings = get_settings()
    effective_driver_id = driver_id or settings.spotify_default_driver_id
    try:
        async with httpx.AsyncClient(timeout=settings.recommender_timeout_ms / 1000) as client:
            response = await client.get(
                f"{settings.recommender_base_url}/v1/spotify/player-token",
                params={"driver_id": effective_driver_id},
            )
            response.raise_for_status()
            remote_token = SpotifyPlayerTokenResponse.model_validate(response.json())
            if remote_token.available:
                return _ensure_web_playback_token(remote_token)
    except httpx.HTTPError:
        pass

    token = service.get_web_playback_token()
    if not token.available:
        raise HTTPException(
            status_code=404,
            detail="Spotify access token is not available. Use /player/login or SPOTIFY_TOKEN.",
        )
    return _ensure_web_playback_token(token)


@router.get("/player/login")
async def spotify_login(
    request: Request,
    driver_id: str | None = Query(default=None, min_length=1),
    return_url: str | None = Query(default=None, min_length=1),
) -> RedirectResponse:
    settings = get_settings()
    effective_driver_id = driver_id or settings.spotify_default_driver_id
    params = urlencode(
        {
            "driver_id": effective_driver_id,
            "return_url": return_url or str(request.url_for("spotify_player_test_page")),
            "scope": settings.spotify_scope,
            "show_dialog": "true",
            "force_reauthorize": "true",
        }
    )
    return RedirectResponse(
        f"{settings.recommender_base_url}/v1/spotify/login?{params}",
        status_code=302,
    )


@router.get("/player/callback")
async def spotify_callback(
    code: str | None = Query(default=None),
    state: str | None = Query(default=None),
    error: str | None = Query(default=None),
) -> HTMLResponse:
    _ = code, state, error

    return HTMLResponse(
        """
        <html>
          <body>
            <h1>Spotify authorization moved</h1>
            <p>Spotify OAuth is handled by the recommender service now.</p>
          </body>
        </html>
        """
    )
