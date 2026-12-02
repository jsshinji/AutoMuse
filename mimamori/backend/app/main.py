from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
import logging

from fastapi import FastAPI

from app.api.errors import register_error_handlers
from app.api.routes_decision import router as decision_router
from app.api.routes_intervention import router as intervention_router
from app.api.routes_observation import router as observation_router
from app.api.routes_playback import router as playback_router
from app.api.routes_playback_observation import (
    router as playback_observation_router,
)
from app.api.routes_player import router as player_router
from app.infra.logging import configure_logging
from app.infra.owner_lease import LeaseConfig, OwnerLease, set_owner_lease
from app.infra.settings import get_settings
from app.services.loop_runtime import LoopRuntime


settings = get_settings()
configure_logging()

logger = logging.getLogger(__name__)


@asynccontextmanager
async def lifespan(_: FastAPI) -> AsyncIterator[None]:
    """Own the background loops' lifetime, through the owner lease.

    Disabled by default. When off, nothing is started and the endpoints report
    ``enabled: false``, so the service behaves exactly as it did before.

    When on, the loops are not started here directly. The lease decides: this
    instance starts them if it wins ownership, stays standby if it does not,
    and promotes itself later if the lease frees up. That indirection is what
    stops a second instance from running ``close_stale_running_sessions``
    against the real owner's in-flight session.
    """

    runtime: LoopRuntime | None = None
    lease: OwnerLease | None = None

    if settings.playback_observation_enabled:
        runtime = LoopRuntime(settings)
        lease = OwnerLease(
            config=LeaseConfig(
                ttl_sec=settings.loop_owner_lease_ttl_sec,
                heartbeat_sec=settings.loop_owner_lease_heartbeat_sec,
            )
        )
        set_owner_lease(lease)
        try:
            await lease.start(on_acquired=runtime.start, on_lost=runtime.stop)
        except Exception:  # pragma: no cover - ownership must never block boot
            logger.exception("failed to start the loop owner lease")
            set_owner_lease(None)
            lease = None
    elif settings.intervention_loop_enabled:
        logger.warning(
            "INTERVENTION_LOOP_ENABLED is set but PLAYBACK_OBSERVATION_ENABLED is not; "
            "the loop has no sample source and will not run"
        )

    try:
        yield
    finally:
        # Stop heartbeating before stopping the loops, so the lease is released
        # and a standby instance can take over promptly.
        if lease is not None:
            try:
                await lease.stop()
            except Exception:  # pragma: no cover - shutdown is best effort
                logger.exception("failed to release the loop owner lease")
            set_owner_lease(None)
        if runtime is not None:
            await runtime.stop()


app = FastAPI(title=settings.app_name, lifespan=lifespan)
register_error_handlers(app)
app.include_router(decision_router, prefix=settings.api_prefix, tags=["decision"])
app.include_router(playback_router, prefix=settings.api_prefix, tags=["playback"])
app.include_router(observation_router, prefix=settings.api_prefix, tags=["observation"])
app.include_router(
    playback_observation_router,
    prefix=settings.api_prefix,
    tags=["playback-observation"],
)
app.include_router(player_router, prefix=settings.api_prefix, tags=["spotify-player"])
app.include_router(intervention_router, prefix=settings.api_prefix, tags=["intervention"])


@app.get("/healthz")
async def healthz() -> dict[str, str]:
    return {"status": "ok"}
