from __future__ import annotations

import json
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any

import httpx
import pytest

from app.integrations.music_decision_client import (
    MusicDecisionClient,
    MusicDecisionTransportError,
)
from app.integrations.tension_client import TensionClient
from app.integrations.tension_client import TensionTransportError
from app.integrations.tension_config import (
    TensionDriverContextConfig,
    load_tension_driver_context,
)
from app.schemas.request_models import MusicDecisionRequest
from app.schemas.response_models import MusicDecisionResponse
from app.schemas.tension_models import TensionDriverState
from tools.tension_bridge import (
    TensionBridgeRunner,
    build_parser,
    handle_trigger_result,
    main,
    map_fusion_to_stress,
    run_poll_loop,
)


_PROJECT_ROOT = Path(__file__).resolve().parents[1]
_EXAMPLES = _PROJECT_ROOT / "docs" / "contracts" / "tension" / "v1" / "examples"
_CONTEXT_EXAMPLE = (
    _PROJECT_ROOT / "backend" / "config" / "tension_driver_context.example.json"
)


def _state(sequence: int = 42, *, fusion_level: int | None = None) -> TensionDriverState:
    payload = json.loads(
        (_EXAMPLES / "tension_driver_state_v1.valid.json").read_text(encoding="utf-8")
    )
    payload["sequence"] = sequence
    if fusion_level is not None:
        payload["measurement"]["fusion"]["level"] = fusion_level
    return TensionDriverState.model_validate(payload)


def _mapped_context() -> TensionDriverContextConfig:
    payload = json.loads(_CONTEXT_EXAMPLE.read_text(encoding="utf-8"))
    payload["fusion_to_stress"] = {
        "1": 0.0,
        "2": 0.25,
        "3": 0.5,
        "4": 0.75,
        "5": 1.0,
    }
    return TensionDriverContextConfig.model_validate(payload)


def _send_ready_context(
    *,
    consecutive_samples: int = 1,
    cooldown_sec: int = 60,
) -> TensionDriverContextConfig:
    payload = json.loads(_CONTEXT_EXAMPLE.read_text(encoding="utf-8"))
    payload["fusion_to_stress"] = {
        "1": 0.0,
        "2": 0.25,
        "3": 0.5,
        "4": 0.75,
        "5": 1.0,
    }
    payload["trigger_policy"].update(
        {
            "enter_fusion_level": 4,
            "exit_fusion_level": 2,
            "consecutive_samples": consecutive_samples,
            "cooldown_sec": cooldown_sec,
        }
    )
    return TensionDriverContextConfig.model_validate(payload)


def _decision_response(context_id: str) -> MusicDecisionResponse:
    return MusicDecisionResponse.model_validate(
        {
            "context_id": context_id,
            "decision": {
                "target_effect": "calm_down",
                "reason": ["stress_high"],
                "confidence": 0.9,
            },
            "music_strategy": {
                "tempo_bpm_range": [60, 90],
                "energy_level": "low",
                "valence": "positive",
            },
            "recommendations": [],
            "playback_action": {"action": "none", "autoplay": False},
            "degraded": False,
        }
    )


class StubStateClient:
    def __init__(self, outcomes: list[Any]) -> None:
        self.outcomes = list(outcomes)
        self.calls = 0

    async def get_latest_state(self) -> TensionDriverState:
        outcome = self.outcomes[self.calls]
        self.calls += 1
        if isinstance(outcome, Exception):
            raise outcome
        return outcome


class StubDecisionClient:
    def __init__(self, error: Exception | None = None) -> None:
        self.error = error
        self.requests: list[MusicDecisionRequest] = []

    async def post_decision(
        self,
        request: MusicDecisionRequest,
    ) -> MusicDecisionResponse:
        self.requests.append(request)
        if self.error is not None:
            raise self.error
        return _decision_response(request.context_id)


def test_empty_mapping_returns_no_stress_score() -> None:
    context = load_tension_driver_context(_CONTEXT_EXAMPLE)

    assert map_fusion_to_stress(3, context) is None
    assert map_fusion_to_stress(None, context) is None


def test_configured_mapping_returns_stress_score() -> None:
    assert map_fusion_to_stress(4, _mapped_context()) == 0.75


@pytest.mark.asyncio
async def test_runner_baselines_first_poll_and_processes_new_sequence() -> None:
    client = StubStateClient([_state(42), _state(43)])
    runner = TensionBridgeRunner(
        client=client,
        context=_mapped_context(),
        max_acceptable_age_sec=15,
    )

    first = await runner.poll_once()
    second = await runner.poll_once()

    assert first.observation.reason == "startup_baseline"
    assert first.observation.should_process is False
    assert first.mapped_stress_score == 0.5
    assert second.observation.reason == "actionable"
    assert second.observation.should_process is True


@pytest.mark.asyncio
async def test_poll_loop_recovers_on_next_cycle_after_client_error() -> None:
    client = StubStateClient(
        [
            TensionTransportError("test failure"),
            _state(),
        ]
    )
    runner = TensionBridgeRunner(
        client=client,
        context=_mapped_context(),
        max_acceptable_age_sec=15,
    )
    sleep_calls: list[float] = []

    async def fake_sleep(delay: float) -> None:
        sleep_calls.append(delay)

    cycles = await run_poll_loop(
        runner,
        poll_interval_sec=5,
        sleep=fake_sleep,
        max_cycles=2,
    )

    assert cycles == 2
    assert client.calls == 2
    assert sleep_calls == [5]


def test_cli_parser_supports_once_dry_run_and_context_override() -> None:
    args = build_parser().parse_args(
        [
            "--once",
            "--dry-run",
            "--context-file",
            "config/test.json",
            "--log-level",
            "DEBUG",
        ]
    )

    assert args.once is True
    assert args.dry_run is True
    assert args.context_file == Path("config/test.json")
    assert args.log_level == "DEBUG"


def test_cli_parser_supports_explicit_send_and_rejects_conflicting_mode() -> None:
    args = build_parser().parse_args(["--send"])

    assert args.send is True
    assert args.dry_run is False

    with pytest.raises(SystemExit):
        build_parser().parse_args(["--send", "--dry-run"])


def test_send_mode_is_fail_closed_when_bridge_is_disabled(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("TENSION_BRIDGE_ENABLED", "false")

    assert main(["--send"]) == 2


@pytest.mark.asyncio
async def test_dry_run_builds_request_but_does_not_mark_it_delivered() -> None:
    now = datetime(2026, 7, 25, tzinfo=UTC)
    times = iter([now, now + timedelta(seconds=5)])
    context = _send_ready_context()
    runner = TensionBridgeRunner(
        client=StubStateClient(
            [_state(42, fusion_level=2), _state(43, fusion_level=4)]
        ),
        context=context,
        max_acceptable_age_sec=15,
        clock=lambda: next(times),
    )

    baseline = await runner.poll_once()
    trigger = await runner.poll_once()
    response = await handle_trigger_result(
        runner=runner,
        result=trigger,
        context=context,
        dry_run=True,
        decision_client=None,
    )

    assert baseline.trigger.should_emit is False
    assert trigger.trigger.reason == "entered_high"
    assert response is None
    assert runner.state.last_triggered_sequence == 43
    assert runner.state.last_emitted_sequence is None


@pytest.mark.asyncio
async def test_send_flow_posts_once_and_tracks_delivery() -> None:
    now = datetime(2026, 7, 25, tzinfo=UTC)
    times = iter([now, now + timedelta(seconds=5)])
    context = _send_ready_context()
    decision_client = StubDecisionClient()
    runner = TensionBridgeRunner(
        client=StubStateClient(
            [_state(42, fusion_level=2), _state(43, fusion_level=4)]
        ),
        context=context,
        max_acceptable_age_sec=15,
        clock=lambda: next(times),
    )

    await runner.poll_once()
    trigger = await runner.poll_once()
    response = await handle_trigger_result(
        runner=runner,
        result=trigger,
        context=context,
        dry_run=False,
        decision_client=decision_client,
    )

    assert response is not None
    assert len(decision_client.requests) == 1
    assert decision_client.requests[0].context_id.endswith("-43")
    assert decision_client.requests[0].current_state.stress.score == 0.75
    assert runner.state.last_triggered_sequence == 43
    assert runner.state.last_emitted_sequence == 43


@pytest.mark.asyncio
async def test_failed_send_is_consumed_without_ambiguous_automatic_retry() -> None:
    now = datetime(2026, 7, 25, tzinfo=UTC)
    times = iter([now, now + timedelta(seconds=5), now + timedelta(seconds=10)])
    context = _send_ready_context()
    decision_client = StubDecisionClient(
        MusicDecisionTransportError("test backend unavailable")
    )
    runner = TensionBridgeRunner(
        client=StubStateClient(
            [
                _state(42, fusion_level=2),
                _state(43, fusion_level=4),
                _state(44, fusion_level=4),
            ]
        ),
        context=context,
        max_acceptable_age_sec=15,
        clock=lambda: next(times),
    )

    await runner.poll_once()
    trigger = await runner.poll_once()
    await handle_trigger_result(
        runner=runner,
        result=trigger,
        context=context,
        dry_run=False,
        decision_client=decision_client,
    )
    steady = await runner.poll_once()

    assert len(decision_client.requests) == 1
    assert runner.state.last_triggered_sequence == 43
    assert runner.state.last_emitted_sequence is None
    assert steady.trigger.should_emit is False
    assert steady.trigger.reason == "high_steady"


@pytest.mark.asyncio
async def test_mock_transport_end_to_end_traces_sequence_to_context_id() -> None:
    context = _send_ready_context()
    state_payloads = [
        _state(42, fusion_level=2).model_dump(mode="json"),
        _state(43, fusion_level=4).model_dump(mode="json"),
    ]
    posted_context_ids: list[str] = []

    async def tension_handler(_: httpx.Request) -> httpx.Response:
        return httpx.Response(200, json=state_payloads.pop(0))

    async def decision_handler(request: httpx.Request) -> httpx.Response:
        payload = json.loads(request.content)
        posted_context_ids.append(payload["context_id"])
        return httpx.Response(200, json=_decision_response(payload["context_id"]).model_dump())

    times = iter(
        [
            datetime(2026, 7, 25, tzinfo=UTC),
            datetime(2026, 7, 25, tzinfo=UTC) + timedelta(seconds=5),
        ]
    )
    async with (
        TensionClient(
            base_url="http://tension.test:18081",
            transport=httpx.MockTransport(tension_handler),
        ) as tension_client,
        MusicDecisionClient(
            base_url="http://mimamori.test:18080",
            transport=httpx.MockTransport(decision_handler),
        ) as decision_client,
    ):
        runner = TensionBridgeRunner(
            client=tension_client,
            context=context,
            max_acceptable_age_sec=15,
            clock=lambda: next(times),
        )
        await runner.poll_once()
        trigger = await runner.poll_once()
        response = await handle_trigger_result(
            runner=runner,
            result=trigger,
            context=context,
            dry_run=False,
            decision_client=decision_client,
        )

    assert response is not None
    assert posted_context_ids == [
        f"ctx-tension-{trigger.snapshot.session_id.hex}-43"
    ]
