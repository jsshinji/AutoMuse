from __future__ import annotations

from typing import Any

import httpx


class OpenAICompatibleChatModel:
    """Chat-completions client for OpenAI, Ollama, and compatible servers."""

    def __init__(
        self,
        *,
        base_url: str,
        api_key: str | None,
        model: str,
        timeout_seconds: float,
        transport: httpx.AsyncBaseTransport | None = None,
    ) -> None:
        self._base_url = base_url.rstrip("/")
        self._api_key = (api_key or "").strip()
        self._model = model.strip()
        self._timeout_seconds = float(timeout_seconds)
        self._transport = transport

        if not self._base_url:
            raise ValueError("chat model base_url is empty")
        if not self._model:
            raise ValueError("chat model name is empty")

    @property
    def model_id(self) -> str:
        return self._model

    async def generate(
        self,
        *,
        system_prompt: str,
        user_prompt: str,
        temperature: float,
        max_output_tokens: int,
    ) -> str:
        prompt = user_prompt.strip()
        if not prompt:
            raise ValueError("chat user prompt is empty")

        headers = {"Content-Type": "application/json"}
        if self._api_key:
            headers["Authorization"] = f"Bearer {self._api_key}"

        payload = {
            "model": self._model,
            "temperature": float(temperature),
            "max_tokens": max(1, int(max_output_tokens)),
            "messages": [
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": prompt},
            ],
        }
        async with httpx.AsyncClient(
            timeout=self._timeout_seconds,
            transport=self._transport,
        ) as client:
            response = await client.post(
                f"{self._base_url}/chat/completions",
                headers=headers,
                json=payload,
            )
            response.raise_for_status()
            data: dict[str, Any] = response.json()

        choices = data.get("choices")
        if not isinstance(choices, list) or not choices:
            raise RuntimeError("chat-completions response has no choices")
        first = choices[0] if isinstance(choices[0], dict) else {}
        message = first.get("message")
        if not isinstance(message, dict):
            raise RuntimeError("chat-completions response is missing message")
        content = message.get("content")
        if not isinstance(content, str) or not content.strip():
            raise RuntimeError("chat-completions response content is empty")
        return content.strip()
