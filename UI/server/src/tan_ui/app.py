"""FastAPI app: the SSE event stream, state, source control and the built web app."""

from __future__ import annotations

import asyncio
import logging
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Any, Literal

from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import FileResponse, JSONResponse, StreamingResponse
from pydantic import BaseModel, Field

from tan_ui.bus import EventBus
from tan_ui.events import Envelope
from tan_ui.live import HealthMonitor
from tan_ui.replay import Clock
from tan_ui.scenario import ScenarioError, list_scenarios
from tan_ui.settings import Settings, get_settings
from tan_ui.sources import SourceManager

logger = logging.getLogger(__name__)

KEEPALIVE_SEC = 15.0


class SourceRequest(BaseModel):
    mode: Literal["live", "replay"]
    scenario: str | None = None
    speed: float | None = Field(default=None, gt=0, le=64)
    loop: bool = False


class ReplayCommand(BaseModel):
    command: Literal["pause", "resume", "restart", "speed"]
    speed: float | None = Field(default=None, gt=0, le=64)


def format_sse(env: Envelope) -> str:
    return f"data: {env.model_dump_json()}\n\n"


def create_app(
    settings: Settings | None = None,
    *,
    clock: Clock | None = None,
    start_health: bool = True,
) -> FastAPI:
    settings = settings or get_settings()
    bus = EventBus(fusion_history_sec=settings.fusion_history_sec)
    manager = SourceManager(bus, settings, clock=clock)
    health = HealthMonitor(bus, settings)

    @asynccontextmanager
    async def lifespan(_: FastAPI) -> AsyncIterator[None]:
        if start_health:
            await health.start()
        try:
            if settings.initial_mode == "replay" and settings.initial_scenario:
                await manager.use_replay(settings.initial_scenario, loop=True)
            else:
                await manager.use_live()
        except ScenarioError:
            logger.exception("initial scenario unusable; falling back to live")
            await manager.use_live()
        try:
            yield
        finally:
            await manager.stop()
            if start_health:
                await health.stop()

    app = FastAPI(title="TAN UI server", lifespan=lifespan)
    app.state.bus = bus
    app.state.manager = manager

    @app.get("/healthz")
    async def healthz() -> dict[str, str]:
        return {"status": "ok"}

    @app.get("/ui/state")
    async def get_state() -> dict[str, Any]:
        return bus.state.to_dict()

    @app.get("/ui/events")
    async def events(request: Request) -> StreamingResponse:
        async def stream() -> AsyncIterator[str]:
            queue = bus.subscribe()
            try:
                yield format_sse(bus.sync_envelope())
                while True:
                    if await request.is_disconnected():
                        return
                    try:
                        env = await asyncio.wait_for(queue.get(), timeout=KEEPALIVE_SEC)
                    except TimeoutError:
                        yield ": keepalive\n\n"
                        continue
                    yield format_sse(env)
            finally:
                bus.unsubscribe(queue)

        return StreamingResponse(
            stream(),
            media_type="text/event-stream",
            headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"},
        )

    @app.get("/ui/scenarios")
    async def scenarios() -> list[dict[str, Any]]:
        return [s.model_dump() for s in list_scenarios(settings.scenarios_dir)]

    @app.post("/ui/actions/source")
    async def set_source(body: SourceRequest) -> dict[str, Any]:
        if body.mode == "live":
            await manager.use_live()
        else:
            if not body.scenario:
                raise HTTPException(status_code=422, detail="scenario is required for replay")
            try:
                await manager.use_replay(body.scenario, speed=body.speed, loop=body.loop)
            except ScenarioError as exc:
                raise HTTPException(status_code=404, detail=str(exc)) from exc
        return {"source": bus.state.source.model_dump()}

    @app.post("/ui/actions/replay")
    async def control_replay(body: ReplayCommand) -> dict[str, Any]:
        replay = manager.replay
        if replay is None:
            raise HTTPException(status_code=409, detail="not in replay mode")
        match body.command:
            case "pause":
                replay.pause()
            case "resume":
                replay.resume()
            case "restart":
                await manager.restart_replay()
            case "speed":
                if body.speed is None:
                    raise HTTPException(status_code=422, detail="speed is required")
                replay.set_speed(body.speed)
        return {"source": bus.state.source.model_dump()}

    _mount_web(app, settings.web_dist_dir)
    return app


def _mount_web(app: FastAPI, dist: Path) -> None:
    """Serve the built single-page app; unknown paths fall back to index.html."""
    index = dist / "index.html"

    @app.get("/{path:path}", include_in_schema=False)
    async def web(path: str) -> Any:
        if path.startswith("ui/"):
            raise HTTPException(status_code=404)
        if not index.is_file():
            return JSONResponse(
                {"detail": "web app not built; run `npm run build` in UI/web, or use the dev server"},
                status_code=404,
            )
        candidate = (dist / path).resolve()
        if path and candidate.is_file() and candidate.is_relative_to(dist.resolve()):
            return FileResponse(candidate)
        return FileResponse(index)
