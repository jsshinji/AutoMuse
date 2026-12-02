from __future__ import annotations

import argparse
import asyncio
import logging
import sys
from collections.abc import Awaitable, Callable
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path
from typing import Protocol


_BACKEND_ROOT = Path(__file__).resolve().parents[1]
if str(_BACKEND_ROOT) not in sys.path:
    sys.path.insert(0, str(_BACKEND_ROOT))


from app.integrations.music_decision_client import (  # noqa: E402
    MusicDecisionClient,
    MusicDecisionClientError,
)
from app.integrations.tension_client import (  # noqa: E402
    TensionClient,
    TensionClientError,
)
from app.integrations.tension_config import (  # noqa: E402
    TensionBridgeSettings,
    TensionConfigError,
    TensionDriverContextConfig,
    load_tension_driver_context,
)
from app.schemas.request_models import MusicDecisionRequest  # noqa: E402
from app.schemas.response_models import MusicDecisionResponse  # noqa: E402
from app.schemas.tension_models import TensionDriverState  # noqa: E402
from app.services.tension_bridge_policy import (  # noqa: E402
    ActionableResult,
    TensionBridgeState,
    TensionObservationResult,
    TensionSnapshotTracker,
    TensionTriggerEvaluator,
    TensionTriggerResult,
    is_actionable,
)
from app.services.tension_decision_mapper import (  # noqa: E402
    TensionDecisionMappingError,
    build_tension_decision_request,
    tension_field_source_manifest,
)


logger = logging.getLogger("tension_bridge")
SleepCallable = Callable[[float], Awaitable[None]]
ResultHandler = Callable[["TensionBridgePollResult"], Awaitable[None]]
ClockCallable = Callable[[], datetime]


class TensionStateProvider(Protocol):
    async def get_latest_state(self) -> TensionDriverState: ...


class MusicDecisionProvider(Protocol):
    async def post_decision(
        self,
        request: MusicDecisionRequest,
    ) -> MusicDecisionResponse: ...


class InterventionStateProvider(Protocol):
    async def is_intervention_active(self, driver_id: str) -> bool: ...


class InterventionStateClient:
    """Reads ``GET /intervention/active`` from the music backend.

    Deliberately its own tiny client rather than a method on the decision
    client: this call must be allowed to fail without disturbing the path that
    actually posts decisions.
    """

    def __init__(self, *, base_url: str, timeout_ms: int) -> None:
        self._base_url = base_url.rstrip("/")
        self._timeout = timeout_ms / 1000

    async def is_intervention_active(self, driver_id: str) -> bool:
        import httpx

        url = f"{self._base_url}/poc/music/intervention/active"
        async with httpx.AsyncClient(timeout=self._timeout) as client:
            response = await client.get(url, params={"driver_id": driver_id})
        response.raise_for_status()
        payload = response.json()
        return bool(payload.get("enabled")) and bool(payload.get("active"))


async def _intervention_is_running(
    intervention_client: InterventionStateProvider | None,
    driver_id: str,
) -> bool:
    """Whether the loop is already steering this driver.

    Purely an optimisation. The server suppresses the trigger on its own, so
    skipping here only avoids a wasted round trip -- one that drags a
    recommender retrieval and possibly an LLM call behind it, and writes a
    snapshot nobody will use.

    Never a correctness dependency: any failure returns False and the trigger
    is posted as usual, for the server to decide on. Reading an error as
    "nothing is running" is the safe direction, because the server will still
    hold the trigger back.
    """

    if intervention_client is None:
        return False
    try:
        return await intervention_client.is_intervention_active(driver_id)
    except Exception as exc:
        logger.debug("intervention state check failed, posting anyway: %s", exc)
        return False


@dataclass(frozen=True)
class TensionBridgePollResult:
    snapshot: TensionDriverState
    actionable: ActionableResult
    observation: TensionObservationResult
    trigger: TensionTriggerResult
    mapped_stress_score: float | None
    evaluated_at_utc: datetime


def map_fusion_to_stress(
    fusion_level: int | None,
    context: TensionDriverContextConfig,
) -> float | None:
    if fusion_level is None:
        return None
    return context.fusion_to_stress.get(fusion_level)


class TensionBridgeRunner:
    def __init__(
        self,
        *,
        client: TensionStateProvider,
        context: TensionDriverContextConfig,
        max_acceptable_age_sec: float,
        tracker: TensionSnapshotTracker | None = None,
        clock: ClockCallable | None = None,
    ) -> None:
        self._client = client
        self._context = context
        self._max_acceptable_age_sec = max_acceptable_age_sec
        self._tracker = tracker or TensionSnapshotTracker()
        self._clock = clock or (lambda: datetime.now(UTC))
        self._trigger_evaluator = TensionTriggerEvaluator(
            policy=context.trigger_policy,
            state=self._tracker.state,
    )

    @property
    def state(self) -> TensionBridgeState:
        return self._tracker.state

    async def poll_once(self) -> TensionBridgePollResult:
        snapshot = await self._client.get_latest_state()
        evaluated_at_utc = self._clock()
        actionable = is_actionable(
            snapshot,
            max_acceptable_age_sec=self._max_acceptable_age_sec,
        )
        observation = self._tracker.observe(snapshot, actionable)
        trigger = self._trigger_evaluator.evaluate(
            snapshot=snapshot,
            actionable=actionable,
            observation=observation,
            now=evaluated_at_utc,
        )
        mapped_stress_score = map_fusion_to_stress(
            snapshot.measurement.fusion.level,
            self._context,
        )
        return TensionBridgePollResult(
            snapshot=snapshot,
            actionable=actionable,
            observation=observation,
            trigger=trigger,
            mapped_stress_score=mapped_stress_score,
            evaluated_at_utc=evaluated_at_utc,
        )

    def commit_trigger(
        self,
        result: TensionBridgePollResult,
        *,
        delivered: bool,
    ) -> None:
        self._trigger_evaluator.commit_attempt(
            snapshot=result.snapshot,
            trigger=result.trigger,
            attempted_at=result.evaluated_at_utc,
            delivered=delivered,
        )


def log_poll_result(
    result: TensionBridgePollResult,
    *,
    force_info: bool = False,
) -> None:
    snapshot = result.snapshot
    fusion_level = snapshot.measurement.fusion.level
    mapped_score = result.mapped_stress_score
    message = (
        "snapshot session_id=%s sequence=%s mode=%s status=%s "
        "fusion_level=%s mapped_stress_score=%s actionable=%s "
        "should_process=%s reason=%s trigger=%s would_emit=%s"
    )
    values = (
        snapshot.session_id or "-",
        snapshot.sequence,
        snapshot.mode,
        snapshot.measurement_status,
        fusion_level if fusion_level is not None else "-",
        mapped_score if mapped_score is not None else "-",
        result.actionable.actionable,
        result.observation.should_process,
        result.observation.reason,
        result.trigger.reason,
        result.trigger.should_emit,
    )

    if force_info or result.observation.should_process or result.observation.session_changed:
        logger.info(message, *values)
    else:
        logger.debug(message, *values)


async def run_poll_loop(
    runner: TensionBridgeRunner,
    *,
    poll_interval_sec: float,
    sleep: SleepCallable = asyncio.sleep,
    max_cycles: int | None = None,
    on_result: ResultHandler | None = None,
) -> int:
    if poll_interval_sec <= 0:
        raise ValueError("poll_interval_sec must be greater than zero")
    if max_cycles is not None and max_cycles <= 0:
        raise ValueError("max_cycles must be greater than zero")

    completed_cycles = 0
    while max_cycles is None or completed_cycles < max_cycles:
        try:
            result = await runner.poll_once()
        except TensionClientError as exc:
            logger.warning("poll failed error_type=%s", type(exc).__name__)
        else:
            log_poll_result(result)
            if on_result is not None:
                await on_result(result)

        completed_cycles += 1
        if max_cycles is not None and completed_cycles >= max_cycles:
            break
        await sleep(poll_interval_sec)

    return completed_cycles


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="Validate TAN_tension snapshots and optionally send controlled Decisions.",
    )
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument(
        "--dry-run",
        action="store_true",
        help="Explicitly enable safe read-only processing.",
    )
    mode.add_argument(
        "--send",
        action="store_true",
        help="Send configured stress events to the mimamori Decision API.",
    )
    parser.add_argument(
        "--once",
        action="store_true",
        help="Fetch and evaluate exactly one snapshot, then exit.",
    )
    parser.add_argument(
        "--context-file",
        type=Path,
        help="Override TENSION_DRIVER_CONTEXT_FILE.",
    )
    parser.add_argument(
        "--log-level",
        choices=("DEBUG", "INFO", "WARNING", "ERROR"),
        default="INFO",
    )
    return parser


def configure_bridge_logging(level: str) -> None:
    logging.basicConfig(
        level=getattr(logging, level),
        format="%(asctime)s %(levelname)s %(name)s %(message)s",
    )


async def run_bridge(
    *,
    settings: TensionBridgeSettings,
    context: TensionDriverContextConfig,
    once: bool,
    dry_run: bool,
) -> int:
    async with TensionClient(
        base_url=str(settings.tension_api_base_url),
        timeout_ms=settings.tension_api_timeout_ms,
    ) as client:
        runner = TensionBridgeRunner(
            client=client,
            context=context,
            max_acceptable_age_sec=settings.tension_max_acceptable_age_sec,
        )

        if dry_run:
            return await _run_bridge_mode(
                runner=runner,
                decision_client=None,
                context=context,
                once=once,
                dry_run=True,
                settings=settings,
            )

        async with MusicDecisionClient(
            base_url=str(settings.music_backend_base_url),
            timeout_ms=settings.music_backend_timeout_ms,
        ) as decision_client:
            return await _run_bridge_mode(
                runner=runner,
                decision_client=decision_client,
                context=context,
                once=once,
                dry_run=False,
                settings=settings,
                intervention_client=InterventionStateClient(
                    base_url=str(settings.music_backend_base_url),
                    timeout_ms=settings.music_backend_timeout_ms,
                ),
            )


async def handle_trigger_result(
    *,
    runner: TensionBridgeRunner,
    result: TensionBridgePollResult,
    context: TensionDriverContextConfig,
    dry_run: bool,
    decision_client: MusicDecisionProvider | None,
    intervention_client: InterventionStateProvider | None = None,
) -> MusicDecisionResponse | None:
    if not result.trigger.should_emit:
        return None

    try:
        request = build_tension_decision_request(
            snapshot=result.snapshot,
            context=context,
            now_utc=result.evaluated_at_utc,
        )
    except TensionDecisionMappingError as exc:
        logger.error(
            "trigger mapping failed session_id=%s sequence=%s error=%s",
            result.snapshot.session_id,
            result.snapshot.sequence,
            exc,
        )
        runner.commit_trigger(result, delivered=False)
        return None

    if dry_run:
        logger.info(
            "dry-run would_send context_id=%s session_id=%s sequence=%s "
            "fusion_level=%s stress_score=%s execution_mode=%s",
            request.context_id,
            result.snapshot.session_id,
            result.snapshot.sequence,
            result.trigger.fusion_level,
            request.current_state.stress.score,
            request.execution_mode,
        )
        runner.commit_trigger(result, delivered=False)
        return None

    if decision_client is None:
        raise RuntimeError("send mode requires a Decision client")

    if await _intervention_is_running(intervention_client, request.user_profile.driver_id):
        logger.info(
            "skipped context_id=%s session_id=%s sequence=%s: an intervention is "
            "already running for this driver",
            request.context_id,
            result.snapshot.session_id,
            result.snapshot.sequence,
        )
        # Committed as not delivered, so the bridge's own cooldown and pending
        # trigger state stay consistent with what actually happened.
        runner.commit_trigger(result, delivered=False)
        return None

    try:
        response = await decision_client.post_decision(request)
    except MusicDecisionClientError as exc:
        logger.warning(
            "decision send failed context_id=%s session_id=%s sequence=%s "
            "error_type=%s",
            request.context_id,
            result.snapshot.session_id,
            result.snapshot.sequence,
            type(exc).__name__,
        )
        runner.commit_trigger(result, delivered=False)
        return None

    runner.commit_trigger(result, delivered=True)
    logger.info(
        "decision sent context_id=%s session_id=%s sequence=%s "
        "target_effect=%s degraded=%s recommendation_count=%s",
        response.context_id,
        result.snapshot.session_id,
        result.snapshot.sequence,
        response.decision.target_effect,
        response.degraded,
        len(response.recommendations),
    )
    return response


async def _run_bridge_mode(
    *,
    runner: TensionBridgeRunner,
    decision_client: MusicDecisionProvider | None,
    context: TensionDriverContextConfig,
    once: bool,
    dry_run: bool,
    settings: TensionBridgeSettings,
    intervention_client: InterventionStateProvider | None = None,
) -> int:
    async def on_result(result: TensionBridgePollResult) -> None:
        await handle_trigger_result(
            runner=runner,
            result=result,
            context=context,
            dry_run=dry_run,
            decision_client=decision_client,
            intervention_client=intervention_client,
        )

    if once:
        try:
            result = await runner.poll_once()
        except TensionClientError as exc:
            logger.warning("single poll failed error_type=%s", type(exc).__name__)
            return 1
        log_poll_result(result, force_info=True)
        await on_result(result)
        return 0

    logger.info(
        "starting bridge mode=%s tension_base_url=%s interval_sec=%s",
        "dry-run" if dry_run else "send",
        settings.tension_api_base_url,
        settings.tension_poll_interval_sec,
    )
    await run_poll_loop(
        runner,
        poll_interval_sec=settings.tension_poll_interval_sec,
        on_result=on_result,
    )
    return 0


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    configure_bridge_logging(args.log_level)

    try:
        settings = TensionBridgeSettings()
    except Exception as exc:
        logger.error("invalid bridge environment configuration: %s", exc)
        return 2

    explicitly_safe = bool(args.dry_run or args.once)
    if args.send and not settings.tension_bridge_enabled:
        logger.error("--send requires TENSION_BRIDGE_ENABLED=true")
        return 2
    if not settings.tension_bridge_enabled and not explicitly_safe:
        logger.info(
            "bridge disabled; set TENSION_BRIDGE_ENABLED=true or use --dry-run/--once"
        )
        return 0

    if not args.send and not explicitly_safe and not settings.tension_bridge_dry_run:
        logger.error(
            "non-dry configuration still requires an explicit --send flag"
        )
        return 2
    effective_dry_run = not args.send

    context_path = args.context_file or settings.tension_driver_context_file
    try:
        context = load_tension_driver_context(context_path)
    except TensionConfigError as exc:
        logger.error("%s", exc)
        return 2

    if not context.fusion_to_stress:
        logger.info(
            "fusion mapping is empty; snapshots will be validated without a stress score"
        )

    effective_trigger_policy = context.trigger_policy.model_copy(
        update={"cooldown_sec": settings.tension_decision_cooldown_sec}
    )
    context = context.model_copy(
        update={"trigger_policy": effective_trigger_policy}
    )

    if not effective_dry_run:
        try:
            context.validate_send_ready()
        except TensionConfigError as exc:
            logger.error("%s", exc)
            return 2

    sources = tension_field_source_manifest()
    logger.info(
        "field_sources stress=%s emotion=%s fatigue=%s heart_rate=%s",
        sources["current_state.stress.score"],
        sources["current_state.emotion.score"],
        sources["current_state.fatigue.score"],
        sources["current_state.vitals.heart_rate_bpm"],
    )

    try:
        return asyncio.run(
            run_bridge(
                settings=settings,
                context=context,
                once=args.once,
                dry_run=effective_dry_run,
            )
        )
    except KeyboardInterrupt:
        logger.info("bridge stopped by user")
        return 0


if __name__ == "__main__":
    raise SystemExit(main())
