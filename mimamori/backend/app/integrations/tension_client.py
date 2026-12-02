from __future__ import annotations

from typing import Any

import httpx
from pydantic import ValidationError

from app.schemas.tension_models import TensionDriverState, TensionHealthResponse


class TensionClientError(RuntimeError):
    """Base exception for controlled TAN_tension client failures."""


class TensionTransportError(TensionClientError):
    """The TAN_tension service could not be reached."""


class TensionTimeoutError(TensionTransportError):
    """The TAN_tension request exceeded the configured timeout."""


class TensionHttpStatusError(TensionClientError):
    def __init__(self, status_code: int) -> None:
        super().__init__(f"TAN_tension returned HTTP {status_code}")
        self.status_code = status_code


class TensionPayloadError(TensionClientError):
    """The service returned JSON that does not conform to the frozen contract."""


class TensionClient:
    def __init__(
        self,
        *,
        base_url: str,
        timeout_ms: int = 2000,
        client: httpx.AsyncClient | None = None,
        transport: httpx.AsyncBaseTransport | None = None,
    ) -> None:
        if timeout_ms <= 0:
            raise ValueError("timeout_ms must be greater than zero")

        self._owns_client = client is None
        self._client = client or httpx.AsyncClient(
            base_url=base_url.rstrip("/"),
            timeout=timeout_ms / 1000,
            transport=transport,
            headers={"Accept": "application/json"},
        )

    async def __aenter__(self) -> TensionClient:
        return self

    async def __aexit__(self, *_: object) -> None:
        await self.aclose()

    async def aclose(self) -> None:
        if self._owns_client:
            await self._client.aclose()

    async def get_health(self) -> TensionHealthResponse:
        payload = await self._get_json("/healthz")
        try:
            return TensionHealthResponse.model_validate(payload)
        except ValidationError as exc:
            raise TensionPayloadError("invalid TAN_tension health response") from exc

    async def get_latest_state(self) -> TensionDriverState:
        payload = await self._get_json("/api/v1/driver-state/latest")
        try:
            return TensionDriverState.model_validate(payload)
        except ValidationError as exc:
            raise TensionPayloadError("invalid TAN_tension driver-state response") from exc

    async def _get_json(self, path: str) -> dict[str, Any]:
        try:
            response = await self._client.get(path)
        except httpx.TimeoutException as exc:
            raise TensionTimeoutError("TAN_tension request timed out") from exc
        except httpx.RequestError as exc:
            raise TensionTransportError("TAN_tension request failed") from exc

        if response.status_code != 200:
            raise TensionHttpStatusError(response.status_code)

        try:
            payload = response.json()
        except ValueError as exc:
            raise TensionPayloadError("TAN_tension returned invalid JSON") from exc

        if not isinstance(payload, dict):
            raise TensionPayloadError("TAN_tension response must be a JSON object")
        return payload
