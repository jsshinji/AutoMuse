from __future__ import annotations

import httpx
import pytest

from tan_recommender.infrastructure.ai.openai_compatible_chat import (
    OpenAICompatibleChatModel,
)
from tan_recommender.infrastructure.ai.openai_compatible_embedding import (
    OpenAICompatibleEmbeddingModel,
)


@pytest.mark.asyncio
async def test_chat_model_calls_openai_compatible_endpoint_without_fake_auth() -> None:
    captured: dict[str, object] = {}

    async def handler(request: httpx.Request) -> httpx.Response:
        captured["path"] = request.url.path
        captured["authorization"] = request.headers.get("Authorization")
        captured["body"] = request.read().decode("utf-8")
        return httpx.Response(
            200,
            json={"choices": [{"message": {"content": "quiet evening drive"}}]},
        )

    model = OpenAICompatibleChatModel(
        base_url="http://ollama:11434/v1/",
        api_key=None,
        model="local-chat",
        timeout_seconds=2,
        transport=httpx.MockTransport(handler),
    )
    result = await model.generate(
        system_prompt="system",
        user_prompt="user",
        temperature=0.2,
        max_output_tokens=100,
    )

    assert result == "quiet evening drive"
    assert captured["path"] == "/v1/chat/completions"
    assert captured["authorization"] is None
    assert '"model":"local-chat"' in str(captured["body"])


@pytest.mark.asyncio
async def test_chat_model_sends_auth_when_configured() -> None:
    async def handler(request: httpx.Request) -> httpx.Response:
        assert request.headers["Authorization"] == "Bearer ollama"
        return httpx.Response(
            200,
            json={"choices": [{"message": {"content": "ok"}}]},
        )

    model = OpenAICompatibleChatModel(
        base_url="http://ollama:11434/v1",
        api_key="ollama",
        model="local-chat",
        timeout_seconds=2,
        transport=httpx.MockTransport(handler),
    )
    assert (
        await model.generate(
            system_prompt="system",
            user_prompt="user",
            temperature=0.2,
            max_output_tokens=20,
        )
        == "ok"
    )


@pytest.mark.asyncio
async def test_embedding_model_batches_and_restores_index_order() -> None:
    async def handler(request: httpx.Request) -> httpx.Response:
        assert request.url.path == "/v1/embeddings"
        return httpx.Response(
            200,
            json={
                "data": [
                    {"index": 1, "embedding": [3.0, 4.0]},
                    {"index": 0, "embedding": [1.0, 2.0]},
                ]
            },
        )

    model = OpenAICompatibleEmbeddingModel(
        base_url="http://ollama:11434/v1",
        api_key=None,
        model="local-embed",
        timeout_seconds=2,
        dimensions=2,
        transport=httpx.MockTransport(handler),
    )
    assert await model.embed_many(["one", "two"]) == [[1.0, 2.0], [3.0, 4.0]]


@pytest.mark.asyncio
async def test_embedding_model_rejects_dimension_mismatch() -> None:
    async def handler(_: httpx.Request) -> httpx.Response:
        return httpx.Response(
            200,
            json={"data": [{"index": 0, "embedding": [1.0, 2.0]}]},
        )

    model = OpenAICompatibleEmbeddingModel(
        base_url="http://ollama:11434/v1",
        api_key=None,
        model="local-embed",
        timeout_seconds=2,
        dimensions=3,
        transport=httpx.MockTransport(handler),
    )
    with pytest.raises(RuntimeError, match="dimension mismatch"):
        await model.embed("text")
