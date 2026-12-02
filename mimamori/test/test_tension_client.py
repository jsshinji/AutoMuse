from __future__ import annotations

import json
from pathlib import Path

import httpx
import pytest

from app.integrations.tension_client import (
    TensionClient,
    TensionHttpStatusError,
    TensionPayloadError,
    TensionTimeoutError,
    TensionTransportError,
)


_EXAMPLES = (
    Path(__file__).resolve().parents[1]
    / "docs"
    / "contracts"
    / "tension"
    / "v1"
    / "examples"
)


def _valid_payload() -> dict:
    return json.loads(
        (_EXAMPLES / "tension_driver_state_v1.valid.json").read_text(encoding="utf-8")
    )


@pytest.mark.asyncio
async def test_get_latest_state_parses_valid_contract() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        assert request.url.path == "/api/v1/driver-state/latest"
        assert request.headers["accept"] == "application/json"
        return httpx.Response(200, json=_valid_payload())

    async with TensionClient(
        base_url="http://tension.test:18081",
        transport=httpx.MockTransport(handler),
    ) as client:
        state = await client.get_latest_state()

    assert state.measurement.fusion.level == 3
    assert state.sequence == 42


@pytest.mark.asyncio
async def test_get_health_parses_health_contract() -> None:
    def handler(_: httpx.Request) -> httpx.Response:
        return httpx.Response(
            200,
            json={
                "status": "ok",
                "service": "TAN_tension",
                "schema_version": "1.0",
                "server_time_utc": "2026-07-25T09:30:17Z",
            },
        )

    async with TensionClient(
        base_url="http://tension.test:18081",
        transport=httpx.MockTransport(handler),
    ) as client:
        health = await client.get_health()

    assert health.status == "ok"
    assert health.service == "TAN_tension"


@pytest.mark.asyncio
async def test_timeout_is_wrapped_as_controlled_error() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        raise httpx.ReadTimeout("test timeout", request=request)

    async with TensionClient(
        base_url="http://tension.test:18081",
        transport=httpx.MockTransport(handler),
    ) as client:
        with pytest.raises(TensionTimeoutError):
            await client.get_latest_state()


@pytest.mark.asyncio
async def test_connection_failure_is_wrapped_as_controlled_error() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        raise httpx.ConnectError("test connection failure", request=request)

    async with TensionClient(
        base_url="http://tension.test:18081",
        transport=httpx.MockTransport(handler),
    ) as client:
        with pytest.raises(TensionTransportError):
            await client.get_latest_state()


@pytest.mark.asyncio
async def test_non_200_response_exposes_only_status_code() -> None:
    def handler(_: httpx.Request) -> httpx.Response:
        return httpx.Response(500, json={"secret": "must not be copied into the exception"})

    async with TensionClient(
        base_url="http://tension.test:18081",
        transport=httpx.MockTransport(handler),
    ) as client:
        with pytest.raises(TensionHttpStatusError) as exc_info:
            await client.get_latest_state()

    assert exc_info.value.status_code == 500
    assert "secret" not in str(exc_info.value)


@pytest.mark.asyncio
async def test_invalid_json_is_wrapped_as_payload_error() -> None:
    def handler(_: httpx.Request) -> httpx.Response:
        return httpx.Response(200, content=b"not-json")

    async with TensionClient(
        base_url="http://tension.test:18081",
        transport=httpx.MockTransport(handler),
    ) as client:
        with pytest.raises(TensionPayloadError):
            await client.get_latest_state()


@pytest.mark.asyncio
async def test_schema_violation_is_wrapped_as_payload_error() -> None:
    payload = _valid_payload()
    payload["schema_version"] = "2.0"

    def handler(_: httpx.Request) -> httpx.Response:
        return httpx.Response(200, json=payload)

    async with TensionClient(
        base_url="http://tension.test:18081",
        transport=httpx.MockTransport(handler),
    ) as client:
        with pytest.raises(TensionPayloadError):
            await client.get_latest_state()
