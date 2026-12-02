"""Minimal OpenAI-compatible embedding client used by reproducible spikes."""

from __future__ import annotations

from typing import Any

import httpx


class OpenAICompatibleEmbeddingModel:
    """Call an OpenAI-compatible ``/embeddings`` endpoint."""

    def __init__(
        self,
        *,
        base_url: str,
        api_key: str | None,
        model: str,
        timeout_seconds: float = 30.0,
        dimensions: int | None = None,
        transport: httpx.AsyncBaseTransport | None = None,
    ) -> None:
        self._base_url = base_url.rstrip("/")
        self._api_key = (api_key or "").strip()
        self._model = model.strip()
        self._timeout_seconds = float(timeout_seconds)
        self._dimensions = int(dimensions) if dimensions else None
        self._transport = transport
        if not self._base_url:
            raise ValueError("embedding base URL is empty")
        if not self._model:
            raise ValueError("embedding model is empty")

    @property
    def model_id(self) -> str:
        return self._model

    @property
    def dimensions(self) -> int | None:
        return self._dimensions

    async def embed_many(self, texts: list[str]) -> list[list[float]]:
        inputs = [(text or "").strip() for text in texts]
        if not inputs:
            raise ValueError("embedding input batch is empty")
        if any(not text for text in inputs):
            raise ValueError("embedding input contains empty text")

        headers = {"Content-Type": "application/json"}
        if self._api_key:
            headers["Authorization"] = f"Bearer {self._api_key}"
        payload: dict[str, Any] = {"model": self._model, "input": inputs}
        if self._dimensions is not None:
            payload["dimensions"] = self._dimensions

        async with httpx.AsyncClient(
            timeout=self._timeout_seconds,
            transport=self._transport,
        ) as client:
            response = await client.post(
                f"{self._base_url}/embeddings",
                headers=headers,
                json=payload,
            )
            response.raise_for_status()
            body: dict[str, Any] = response.json()

        raw_rows = body.get("data")
        if not isinstance(raw_rows, list) or len(raw_rows) != len(inputs):
            actual = len(raw_rows) if isinstance(raw_rows, list) else 0
            raise RuntimeError(f"embedding count mismatch: {actual} vs {len(inputs)}")

        indexed: list[tuple[int, list[float]]] = []
        for fallback_index, raw_row in enumerate(raw_rows):
            if not isinstance(raw_row, dict):
                raise RuntimeError("embeddings response contains an invalid row")
            raw_vector = raw_row.get("embedding")
            if not isinstance(raw_vector, list) or not raw_vector:
                raise RuntimeError("embeddings response row has no vector")
            try:
                vector = [float(value) for value in raw_vector]
                row_index = int(raw_row.get("index", fallback_index))
            except (TypeError, ValueError) as exc:
                raise RuntimeError("embeddings response contains invalid numeric data") from exc
            if self._dimensions is not None and len(vector) != self._dimensions:
                raise RuntimeError(
                    f"embedding dimension mismatch: {len(vector)} vs {self._dimensions}"
                )
            indexed.append((row_index, vector))

        indexed.sort(key=lambda item: item[0])
        if [index for index, _ in indexed] != list(range(len(inputs))):
            raise RuntimeError("embeddings response contains invalid indices")
        return [vector for _, vector in indexed]
