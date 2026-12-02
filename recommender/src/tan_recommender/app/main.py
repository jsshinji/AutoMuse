from __future__ import annotations

from pathlib import Path

from fastapi import FastAPI
from fastapi import HTTPException, Query
from fastapi.responses import FileResponse, HTMLResponse, RedirectResponse
from httpx import HTTPError
from sqlalchemy.exc import SQLAlchemyError

from tan_recommender.schemas.recommender_service_models import (
    RecommendationDecideRequest,
    RecommendationDecideResponse,
    RecommendationEffectOutcomeRequest,
    RecommendationEffectOutcomeResponse,
    RecommendationFeedbackRequest,
    RecommendationFeedbackResponse,
)
from tan_recommender.schemas.spotify_auth_models import (
    SpotifyPlayerTokenResponse,
    SpotifyTokenStatusResponse,
)
from tan_recommender.schemas.sync_models import SpotifySyncRequest, SpotifySyncResponse

from tan_recommender.app.schemas.db_viewer_models import (
    DbViewerChromaRecordsResponse,
    DbViewerTableRowsResponse,
    DbViewerTablesResponse,
)
from tan_recommender.app.schemas.dashboard_models import DashboardSummaryResponse
from tan_recommender.app.schemas.effect_outcome_models import EffectOutcomeDebugResponse
from tan_recommender.app.schemas.effect_score_models import (
    EffectScoreDebugResponse,
    EffectScoreEntry,
)
from tan_recommender.app.schemas.spotify_sync_debug_models import SpotifySyncDebugResponse
from tan_recommender.app.schemas.track_feature_models import TrackFeatureBuildRequest, TrackFeatureBuildResponse
from tan_recommender.compatibility.api_compat.recommendation_service import RecommendationServiceCompat
from tan_recommender.application.dashboard.db_viewer_service import DbViewerService
from tan_recommender.application.dashboard.summary_service import DashboardSummaryService
from tan_recommender.application.spotify_oauth import (
    InvalidReturnUrlError,
    SpotifyOAuthConfigError,
    SpotifyOAuthService,
    oauth_state_store,
)
from tan_recommender.application.recommendation_v2.effect_score_service import (
    EffectScoreService,
)
from tan_recommender.infrastructure.repositories.track_effect_event_repository import (
    TrackEffectEventRepository,
)


app = FastAPI(title="EOS Music Recommender Service")
recommendation_service = RecommendationServiceCompat()
track_effect_event_repository = TrackEffectEventRepository()
effect_score_service = EffectScoreService()
dashboard_summary_service = DashboardSummaryService()
db_viewer_service = DbViewerService()
dashboard_html = Path(__file__).resolve().parent / "static" / "dashboard.html"
db_viewer_html = Path(__file__).resolve().parent / "static" / "db_viewer.html"


def _ingest_disabled_detail(endpoint: str) -> dict[str, str]:
    return {
        "code": "INGEST_MOVED_TO_EXTERNAL_PIPELINE",
        "endpoint": endpoint,
        "message": (
            "This endpoint is disabled. Ingestion/build has moved to an external pipeline. "
            "The recommender now runs in read-only retrieval mode."
        ),
        "action": (
            "Use the external pipeline to sync Spotify data, build embeddings, and upsert Chroma."
        ),
    }


@app.get("/healthz")
async def healthz() -> dict[str, str]:
    return {"status": "ok"}


@app.get("/dashboard", include_in_schema=False)
async def get_dashboard_page() -> FileResponse:
    return FileResponse(dashboard_html)


@app.get("/db-viewer", include_in_schema=False)
async def get_db_viewer_page() -> FileResponse:
    return FileResponse(db_viewer_html)


@app.get("/v1/debug/dashboard/summary", response_model=DashboardSummaryResponse)
async def get_dashboard_summary(
    driver_id: str | None = Query(default=None),
) -> DashboardSummaryResponse:
    return await dashboard_summary_service.get_summary(driver_id=driver_id)


@app.get("/v1/debug/db/tables", response_model=DbViewerTablesResponse)
async def get_debug_db_tables() -> DbViewerTablesResponse:
    return await db_viewer_service.list_tables()


@app.get("/v1/debug/db/table/{table_name}", response_model=DbViewerTableRowsResponse)
async def get_debug_db_table_rows(
    table_name: str,
    limit: int = Query(default=100, ge=1, le=500),
    offset: int = Query(default=0, ge=0),
) -> DbViewerTableRowsResponse:
    return await db_viewer_service.list_table_rows(
        table_name=table_name,
        limit=limit,
        offset=offset,
    )


@app.get("/v1/debug/chroma/rows", response_model=DbViewerChromaRecordsResponse)
async def get_debug_chroma_rows(
    limit: int = Query(default=50, ge=1, le=200),
    offset: int = Query(default=0, ge=0),
    include_embeddings: bool = Query(default=False),
) -> DbViewerChromaRecordsResponse:
    return await db_viewer_service.list_chroma_rows(
        limit=limit,
        offset=offset,
        include_embeddings=include_embeddings,
    )


@app.get("/v1/spotify/login")
async def spotify_login(
    driver_id: str = Query(default="driver_001", min_length=1),
    return_url: str | None = Query(default=None),
) -> RedirectResponse:
    try:
        url = SpotifyOAuthService().build_authorization_url(
            driver_id=driver_id,
            return_url=return_url,
        )
    except InvalidReturnUrlError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except SpotifyOAuthConfigError as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc
    return RedirectResponse(url, status_code=302)


@app.get("/v1/spotify/callback", response_model=None)
async def spotify_callback(
    code: str | None = Query(default=None),
    state: str | None = Query(default=None),
    error: str | None = Query(default=None),
):
    if error:
        raise HTTPException(status_code=400, detail=f"Spotify authorization failed: {error}")
    if not code:
        raise HTTPException(status_code=400, detail="missing authorization code")

    oauth_state = oauth_state_store.consume(state)
    if oauth_state is None:
        raise HTTPException(status_code=400, detail="invalid OAuth state")

    try:
        snapshot = await SpotifyOAuthService().exchange_code(
            code=code,
            oauth_state=oauth_state,
        )
    except SpotifyOAuthConfigError as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc
    except HTTPError as exc:
        raise HTTPException(status_code=503, detail=f"Spotify token exchange failed: {exc}") from exc
    except SQLAlchemyError as exc:
        raise HTTPException(
            status_code=503,
            detail=(
                "Spotify token store is not initialized. "
                "Initialize the recommender database schema against the configured DATABASE_URL."
            ),
        ) from exc

    if oauth_state.return_url:
        return RedirectResponse(oauth_state.return_url, status_code=302)

    return HTMLResponse(
        """
        <html>
          <body>
            <h1>Spotify authorization complete</h1>
            <p>You can close this tab and return to the cockpit player test page.</p>
          </body>
        </html>
        """,
        headers={"X-Spotify-Token-Expires-In": str(snapshot.expires_in or "")},
    )


@app.get("/v1/spotify/player-token", response_model=SpotifyPlayerTokenResponse)
async def get_spotify_player_token(
    driver_id: str = Query(default="driver_001", min_length=1),
) -> SpotifyPlayerTokenResponse:
    return await SpotifyOAuthService().get_player_token(driver_id)


@app.get("/v1/spotify/status", response_model=SpotifyTokenStatusResponse)
async def get_spotify_status(
    driver_id: str = Query(default="driver_001", min_length=1),
) -> SpotifyTokenStatusResponse:
    token = await SpotifyOAuthService().get_player_token(driver_id)
    return SpotifyTokenStatusResponse(
        driver_id=driver_id,
        authorized=token.available,
        scope=token.scope,
        expires_in=token.expires_in,
    )


@app.post("/v1/recommendations/decide", response_model=RecommendationDecideResponse)
async def post_recommendation_decide(
    payload: RecommendationDecideRequest,
) -> RecommendationDecideResponse:
    return await recommendation_service.decide(payload)


@app.post("/v1/recommendations/feedback", response_model=RecommendationFeedbackResponse)
async def post_recommendation_feedback(
    payload: RecommendationFeedbackRequest,
) -> RecommendationFeedbackResponse:
    return await recommendation_service.ingest_feedback(payload)


@app.post(
    "/v1/recommendations/effect-outcome",
    response_model=RecommendationEffectOutcomeResponse,
)
async def post_recommendation_effect_outcome(
    payload: RecommendationEffectOutcomeRequest,
) -> RecommendationEffectOutcomeResponse:
    """Receive one observed playback outcome from TAN_mimamori.

    Idempotent on ``play_session_id``. A storage failure must surface as 503 and
    not as a success, because the sender relies on the status code to decide
    whether to retry -- silently dropping a measurement is worse than an error.
    """

    try:
        return await recommendation_service.ingest_effect_outcome(payload)
    except SQLAlchemyError as exc:
        raise HTTPException(
            status_code=503,
            detail={
                "code": "EFFECT_OUTCOME_STORAGE_UNAVAILABLE",
                "message": (
                    "Could not store the effect outcome. Retry later; the "
                    "request is idempotent on play_session_id."
                ),
            },
        ) from exc


@app.get("/v1/debug/effect-outcomes", response_model=EffectOutcomeDebugResponse)
async def get_debug_effect_outcomes(
    driver_id: str | None = Query(default=None),
    limit: int = Query(default=50, ge=1, le=500),
) -> EffectOutcomeDebugResponse:
    return EffectOutcomeDebugResponse(
        driver_id=driver_id,
        total_events=await track_effect_event_repository.count_events(driver_id),
        events=await track_effect_event_repository.list_recent(
            driver_id=driver_id, limit=limit
        ),
        grade_distribution=await track_effect_event_repository.grade_distribution(
            driver_id=driver_id, since=None
        ),
        baseline_band_stats=await track_effect_event_repository.baseline_band_stats(),
    )


@app.get("/v1/debug/effect-scores", response_model=EffectScoreDebugResponse)
async def get_debug_effect_scores(
    track_ids: list[str] = Query(default_factory=list),
    driver_id: str | None = Query(default=None),
) -> EffectScoreDebugResponse:
    """Effect scores for the given tracks, with the evidence behind them.

    Inspection only: this endpoint does not affect ranking. The trace exists so
    a score can be followed back to the raw observations by hand.
    """

    bundle = await effect_score_service.score(
        track_ids=track_ids,
        driver_id=driver_id,
    )
    params = effect_score_service.params
    return EffectScoreDebugResponse(
        driver_id=driver_id,
        params={
            "window_days": params.window_days,
            "half_life_days": params.half_life_days,
            "shrinkage_k": params.shrinkage_k,
            "grade_threshold": params.grade_threshold,
            "residualize_min_n": params.residualize_min_n,
            "layer_prior_track": params.layer_prior_track,
            "layer_prior_artist": params.layer_prior_artist,
            "layer_prior_genre": params.layer_prior_genre,
            "layer_credibility_k": params.layer_credibility_k,
            "personal_k": params.personal_k,
            "explore_c": params.explore_c,
        },
        scores=[
            EffectScoreEntry(
                track_id=score.track_id,
                effect_mean=score.effect_mean,
                explore_bonus=score.explore_bonus,
                n_track_effective=score.n_track_effective,
                layers=score.as_trace()["layers"],
            )
            for score in bundle.scores.values()
        ],
        trace=bundle.trace(),
    )


@app.post("/v1/users/{driver_id}/spotify/sync", response_model=SpotifySyncResponse)
async def post_spotify_sync(
    driver_id: str,
    payload: SpotifySyncRequest,
) -> SpotifySyncResponse:
    _ = (driver_id, payload)
    raise HTTPException(
        status_code=410,
        detail=_ingest_disabled_detail("/v1/users/{driver_id}/spotify/sync"),
    )


@app.post("/v1/debug/users/{driver_id}/spotify/sync", response_model=SpotifySyncDebugResponse)
async def post_spotify_sync_debug(
    driver_id: str,
    payload: SpotifySyncRequest,
) -> SpotifySyncDebugResponse:
    _ = (driver_id, payload)
    raise HTTPException(
        status_code=410,
        detail=_ingest_disabled_detail("/v1/debug/users/{driver_id}/spotify/sync"),
    )


@app.post("/v1/track-features/build", response_model=TrackFeatureBuildResponse)
async def post_track_feature_build(
    payload: TrackFeatureBuildRequest,
) -> TrackFeatureBuildResponse:
    _ = payload
    raise HTTPException(
        status_code=410,
        detail=_ingest_disabled_detail("/v1/track-features/build"),
    )
