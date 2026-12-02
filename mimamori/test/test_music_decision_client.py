from __future__ import annotations

import json
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import httpx
import pytest

from app.integrations.music_decision_client import (
    MusicDecisionClient,
    MusicDecisionHttpStatusError,
    MusicDecisionPayloadError,
    MusicDecisionTimeoutError,
    MusicDecisionTransportError,
)
from app.integrations.tension_config import TensionDriverContextConfig
from app.schemas.request_models import MusicDecisionRequest
from app.schemas.tension_models import TensionDriverState
from app.services.tension_decision_mapper import build_tension_decision_request


_PROJECT_ROOT = Path(__file__).resolve().parents[1]
_EXAMPLES = _PROJECT_ROOT / "docs" / "contracts" / "tension" / "v1" / "examples"
_CONTEXT_EXAMPLE = (
    _PROJECT_ROOT / "backend" / "config" / "tension_driver_context.example.json"
)


def _request() -> MusicDecisionRequest:
    state_payload = json.loads(
        (_EXAMPLES / "tension_driver_state_v1.valid.json").read_text(encoding="utf-8")
    )
    state_payload["measurement"]["fusion"]["level"] = 4
    snapshot = TensionDriverState.model_validate(state_payload)

    context_payload = json.loads(_CONTEXT_EXAMPLE.read_text(encoding="utf-8"))
    context_payload["fusion_to_stress"] = {
        "1": 0.0,
        "2": 0.25,
        "3": 0.5,
        "4": 0.75,
        "5": 1.0,
    }
    context = TensionDriverContextConfig.model_validate(context_payload)
    return build_tension_decision_request(
        snapshot=snapshot,
        context=context,
        now_utc=datetime(2026, 7, 25, tzinfo=UTC),
        local_time="12:00",
    )


def _response_payload(context_id: str) -> dict[str, Any]:
    return {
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
            "genre_bias": ["jazz"],
            "avoid": ["high_arousal"],
        },
        "recommendations": [],
        "playback_action": {
            "action": "none",
            "autoplay": False,
            "device_id": None,
            "track_id": None,
        },
        "degraded": False,
        "trace": {"rule_hits": ["stress_high"], "tool_calls": []},
    }


@pytest.mark.asyncio
async def test_decision_client_posts_typed_payload_and_validates_response() -> None:
    decision_request = _request()
    seen: dict[str, Any] = {}

    async def handler(request: httpx.Request) -> httpx.Response:
        seen["method"] = request.method
        seen["path"] = request.url.path
        seen["payload"] = json.loads(request.content)
        return httpx.Response(
            200,
            json=_response_payload(decision_request.context_id),
        )

    async with MusicDecisionClient(
        base_url="http://mimamori.test:18080",
        transport=httpx.MockTransport(handler),
    ) as client:
        response = await client.post_decision(decision_request)

    assert seen["method"] == "POST"
    assert seen["path"] == "/poc/music/decision"
    assert seen["payload"]["context_id"] == decision_request.context_id
    assert seen["payload"]["current_state"]["stress"]["score"] == 0.75
    assert response.context_id == decision_request.context_id
    assert response.decision.target_effect == "calm_down"


@pytest.mark.asyncio
async def test_decision_client_maps_timeout_to_controlled_error() -> None:
    async def handler(request: httpx.Request) -> httpx.Response:
        raise httpx.ReadTimeout("test timeout", request=request)

    async with MusicDecisionClient(
        base_url="http://mimamori.test:18080",
        transport=httpx.MockTransport(handler),
    ) as client:
        with pytest.raises(MusicDecisionTimeoutError):
            await client.post_decision(_request())


@pytest.mark.asyncio
async def test_decision_client_maps_connect_failure_to_controlled_error() -> None:
    async def handler(request: httpx.Request) -> httpx.Response:
        raise httpx.ConnectError("test failure", request=request)

    async with MusicDecisionClient(
        base_url="http://mimamori.test:18080",
        transport=httpx.MockTransport(handler),
    ) as client:
        with pytest.raises(MusicDecisionTransportError):
            await client.post_decision(_request())


@pytest.mark.asyncio
async def test_decision_client_rejects_non_200_status() -> None:
    async def handler(_: httpx.Request) -> httpx.Response:
        return httpx.Response(503, json={"error": "unavailable"})

    async with MusicDecisionClient(
        base_url="http://mimamori.test:18080",
        transport=httpx.MockTransport(handler),
    ) as client:
        with pytest.raises(MusicDecisionHttpStatusError) as exc_info:
            await client.post_decision(_request())

    assert exc_info.value.status_code == 503


@pytest.mark.asyncio
@pytest.mark.parametrize(
    "response",
    [
        httpx.Response(200, text="not-json"),
        httpx.Response(200, json=[]),
        httpx.Response(200, json={"context_id": "incomplete"}),
    ],
)
async def test_decision_client_rejects_invalid_response(
    response: httpx.Response,
) -> None:
    async def handler(_: httpx.Request) -> httpx.Response:
        return response

    async with MusicDecisionClient(
        base_url="http://mimamori.test:18080",
        transport=httpx.MockTransport(handler),
    ) as client:
        with pytest.raises(MusicDecisionPayloadError):
            await client.post_decision(_request())


@pytest.mark.asyncio
async def test_decision_client_rejects_context_id_mismatch() -> None:
    async def handler(_: httpx.Request) -> httpx.Response:
        return httpx.Response(200, json=_response_payload("ctx-other"))

    async with MusicDecisionClient(
        base_url="http://mimamori.test:18080",
        transport=httpx.MockTransport(handler),
    ) as client:
        with pytest.raises(MusicDecisionPayloadError, match="does not match"):
            await client.post_decision(_request())
