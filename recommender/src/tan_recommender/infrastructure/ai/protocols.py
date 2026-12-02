from __future__ import annotations

from typing import Protocol


class ChatModel(Protocol):
    """Small interface for one-shot chat generation."""

    @property
    def model_id(self) -> str: ...

    async def generate(
        self,
        *,
        system_prompt: str,
        user_prompt: str,
        temperature: float,
        max_output_tokens: int,
    ) -> str: ...


class EmbeddingModel(Protocol):
    """Embedding interface shared by online queries and offline indexing."""

    @property
    def model_id(self) -> str: ...

    async def embed(self, text: str) -> list[float]: ...

    async def embed_many(self, texts: list[str]) -> list[list[float]]: ...
