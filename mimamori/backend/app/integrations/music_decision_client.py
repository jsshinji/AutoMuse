from __future__ import annotations

from typing import Any

import httpx
from pydantic import ValidationError

from app.schemas.request_models import MusicDecisionRequest
from app.schemas.response_models import MusicDecisionResponse


class MusicDecisionClientError(RuntimeError):
    """Base exception for controlled mimamori Decision API failures."""


class MusicDecisionTransportError(MusicDecisionClientError):
    """The mimamori backend could not be reached."""


class MusicDecisionTimeoutError(MusicDecisionTransportError):
    """The Decision request exceeded the configured timeout."""


class MusicDecisionHttpStatusError(MusicDecisionClientError):
    def __init__(self, status_code: int) -> None:
        super().__init__(f"mimamori Decision API returned HTTP {status_code}")
        self.status_code = status_code


class MusicDecisionPayloadError(MusicDecisionClientError):
    """The Decision API returned an invalid response body."""


class MusicDecisionClient:
    def __init__(
        self,
        *,
        base_url: str,
        timeout_ms: int = 5000,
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

    async def __aenter__(self) -> MusicDecisionClient:
        return self

    async def __aexit__(self, *_: object) -> None:
        await self.aclose()

    async def aclose(self) -> None:
        if self._owns_client:
            await self._client.aclose()

    async def post_decision(
        self,
        request: MusicDecisionRequest,
    ) -> MusicDecisionResponse:
        payload = request.model_dump(mode="json")
        response_payload = await self._post_json("/poc/music/decision", payload)
        try:
            response = MusicDecisionResponse.model_validate(response_payload)
        except ValidationError as exc:
            raise MusicDecisionPayloadError("invalid mimamori Decision response") from exc

        if response.context_id != request.context_id:
            raise MusicDecisionPayloadError("Decision response context_id does not match request")
        return response

    async def _post_json(self, path: str, payload: dict[str, Any]) -> dict[str, Any]:
        try:
            response = await self._client.post(path, json=payload)
        except httpx.TimeoutException as exc:
            raise MusicDecisionTimeoutError("mimamori Decision request timed out") from exc
        except httpx.RequestError as exc:
            raise MusicDecisionTransportError("mimamori Decision request failed") from exc

        if response.status_code != 200:
            raise MusicDecisionHttpStatusError(response.status_code)

        try:
            response_payload = response.json()
        except ValueError as exc:
            raise MusicDecisionPayloadError("mimamori Decision API returned invalid JSON") from exc

        if not isinstance(response_payload, dict):
            raise MusicDecisionPayloadError("mimamori Decision response must be a JSON object")
        return response_payload
