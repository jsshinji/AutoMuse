"""FastAPI app: the SSE event stream, state, source control, operations and the web app."""

from __future__ import annotations

import asyncio
import logging
from collections.abc import AsyncIterator, Awaitable
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Any, Literal

import httpx
from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import FileResponse, JSONResponse, StreamingResponse
from pydantic import BaseModel, Field

from tan_ui.actions import ActionError, PlayerController
from tan_ui.bus import EventBus
from tan_ui.demo import DemoController
from tan_ui.events import Envelope
from tan_ui.live import HealthMonitor
from tan_ui.recorder import Recorder, RecorderError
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


class PlaybackReport(BaseModel):
    """What the cockpit's Spotify SDK sees. Track fields are absent until something loads."""

    device_id: str | None = None
    ready: bool = False
    track_id: str | None = None
    title: str | None = None
    artist: str | None = None
    image_url: str | None = None
    is_playing: bool = False
    position_ms: int = Field(default=0, ge=0)
    duration_ms: int = Field(default=0, ge=0)


class PlayerCommand(BaseModel):
    command: Literal["play", "pause", "next", "previous"]
    track_id: str | None = None


class FeedbackRequest(BaseModel):
    kind: Literal["accept", "skip"]
    position_ms: int | None = Field(default=None, ge=0)
    is_playing: bool | None = None


class TriggerRequest(BaseModel):
    preset: str


class AttractRequest(BaseModel):
    enabled: bool | None = None
    auto_exit: bool | None = None
    # Start the loop now instead of waiting for the idle time.
    start: bool = False


class RecordingRequest(BaseModel):
    action: Literal["start", "stop"]


def format_sse(env: Envelope) -> str:
    return f"data: {env.model_dump_json()}\n\n"


async def _run(action: Awaitable[dict[str, Any]]) -> dict[str, Any]:
    try:
        return await action
    except ActionError as exc:
        raise HTTPException(status_code=exc.status, detail=exc.detail) from exc


def create_app(
    settings: Settings | None = None,
    *,
    clock: Clock | None = None,
    start_health: bool = True,
    mimamori_transport: httpx.AsyncBaseTransport | None = None,
    tension_transport: httpx.AsyncBaseTransport | None = None,
    start_demo: bool = True,
) -> FastAPI:
    settings = settings or get_settings()
    bus = EventBus(fusion_history_sec=settings.fusion_history_sec)
    player = PlayerController(
        bus,
        settings,
        httpx.AsyncClient(
            base_url=settings.mimamori_base_url,
            timeout=settings.mimamori_timeout_ms / 1000.0,
            transport=mimamori_transport,
        ),
    )
    manager = SourceManager(bus, settings, clock=clock, on_decision=player.on_decision)
    health = HealthMonitor(bus, settings, extra=player.player_health)
    recorder = Recorder(bus, settings)
    # The demo loop runs on real time even when a test drives replays with a fake clock.
    demo = DemoController(bus, settings, manager, recorder, tension_transport=tension_transport)
    manager.on_switch = demo.on_source_switch

    @asynccontextmanager
    async def lifespan(_: FastAPI) -> AsyncIterator[None]:
        if start_health:
            await health.start()
        try:
            if settings.initial_mode == "replay" and settings.initial_scenario:
                await manager.use_replay(settings.initial_scenario, loop=True)
            elif settings.initial_mode == "attract":
                await demo.start_attract()
            if manager.current is None:
                await manager.use_live()
        except ScenarioError:
            logger.exception("initial scenario unusable; falling back to live")
            await manager.use_live()
        if start_demo:
            await demo.start()
        else:
            demo.publish()
        try:
            yield
        finally:
            if start_demo:
                await demo.stop()
            else:
                recorder.stop()
            await manager.stop()
            await player.aclose()
            if start_health:
                await health.stop()

    app = FastAPI(title="TAN UI server", lifespan=lifespan)
    app.state.bus = bus
    app.state.manager = manager
    app.state.player = player
    app.state.demo = demo
    app.state.recorder = recorder

    @app.get("/healthz")
    async def healthz() -> dict[str, str]:
        return {"status": "ok"}

    @app.get("/ui/config")
    async def config() -> dict[str, Any]:
        return player.config()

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
            player.cancel_auto_observation()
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

    @app.post("/ui/actions/trigger")
    async def trigger(body: TriggerRequest) -> dict[str, Any]:
        # A preset is the operator taking over from the attract loop (03-screens §5).
        await demo.leave_attract()
        return await _run(player.trigger(body.preset))

    @app.post("/ui/actions/attract")
    async def attract(body: AttractRequest) -> dict[str, Any]:
        try:
            return await demo.configure(
                enabled=body.enabled, auto_exit=body.auto_exit, start=body.start
            )
        except ScenarioError as exc:
            raise HTTPException(status_code=409, detail=str(exc)) from exc

    @app.post("/ui/actions/recording")
    async def recording(body: RecordingRequest) -> dict[str, Any]:
        try:
            if body.action == "start":
                return demo.start_recording()
            return demo.stop_recording()
        except RecorderError as exc:
            raise HTTPException(status_code=exc.status, detail=exc.detail) from exc

    @app.post("/ui/actions/reset")
    async def reset() -> dict[str, Any]:
        return await _run(player.reset())

    @app.get("/ui/player/token")
    async def player_token() -> dict[str, Any]:
        return await _run(player.token())

    @app.post("/ui/player/command")
    async def player_command(body: PlayerCommand) -> dict[str, Any]:
        match body.command:
            case "play":
                return await _run(player.play(body.track_id))
            case "pause":
                return await _run(player.pause())
            case "next":
                return await _run(player.step(1))
            case "previous":
                return await _run(player.step(-1))

    @app.post("/ui/playback-state", status_code=202)
    async def playback_state(body: PlaybackReport) -> dict[str, Any]:
        player.report(body.model_dump())
        return {"accepted": True, "live": bus.state.source.mode == "live"}

    @app.post("/ui/feedback")
    async def feedback(body: FeedbackRequest) -> dict[str, Any]:
        return await _run(
            player.feedback(body.kind, position_ms=body.position_ms, is_playing=body.is_playing)
        )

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
