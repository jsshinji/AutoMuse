from __future__ import annotations

from typing import Any

import httpx


class OpenAICompatibleEmbeddingModel:
    """Embeddings client for OpenAI, Ollama, and compatible servers."""

    def __init__(
        self,
        *,
        base_url: str,
        api_key: str | None,
        model: str,
        timeout_seconds: float,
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
            raise ValueError("embedding model base_url is empty")
        if not self._model:
            raise ValueError("embedding model name is empty")

    @property
    def model_id(self) -> str:
        return self._model

    @property
    def dimensions(self) -> int | None:
        return self._dimensions

    async def embed(self, text: str) -> list[float]:
        rows = await self.embed_many([text])
        return rows[0]

    async def embed_many(self, texts: list[str]) -> list[list[float]]:
        payload_texts = [(text or "").strip() for text in texts]
        if not payload_texts:
            raise ValueError("embedding input batch is empty")
        if any(not text for text in payload_texts):
            raise ValueError("embedding input contains empty text")

        headers = {"Content-Type": "application/json"}
        if self._api_key:
            headers["Authorization"] = f"Bearer {self._api_key}"

        payload: dict[str, Any] = {
            "model": self._model,
            "input": [text[:8000] for text in payload_texts],
        }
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
            data: dict[str, Any] = response.json()

        raw_rows = data.get("data")
        if not isinstance(raw_rows, list) or not raw_rows:
            raise RuntimeError("embeddings response is empty")
        if len(raw_rows) != len(payload_texts):
            raise RuntimeError(
                f"embedding count mismatch: {len(raw_rows)} vs {len(payload_texts)}"
            )

        indexed_rows: list[tuple[int, list[float]]] = []
        for fallback_index, raw_row in enumerate(raw_rows):
            if not isinstance(raw_row, dict):
                raise RuntimeError("embeddings response contains an invalid row")
            raw_embedding = raw_row.get("embedding")
            if not isinstance(raw_embedding, list) or not raw_embedding:
                raise RuntimeError("embeddings response row has no vector")
            try:
                vector = [float(value) for value in raw_embedding]
            except (TypeError, ValueError) as exc:
                raise RuntimeError("embeddings response contains a non-numeric vector") from exc
            if self._dimensions is not None and len(vector) != self._dimensions:
                raise RuntimeError(
                    f"embedding dimension mismatch: {len(vector)} vs {self._dimensions}"
                )
            raw_index = raw_row.get("index", fallback_index)
            try:
                row_index = int(raw_index)
            except (TypeError, ValueError):
                row_index = fallback_index
            indexed_rows.append((row_index, vector))

        indexed_rows.sort(key=lambda item: item[0])
        return [vector for _, vector in indexed_rows]
