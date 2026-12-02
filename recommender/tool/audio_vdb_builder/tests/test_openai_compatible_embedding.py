from __future__ import annotations

import asyncio
import json

import httpx
import pytest

from tan_audio_vdb.embedding.openai_compatible import OpenAICompatibleEmbeddingModel


def test_embedding_client_sends_batch_and_restores_index_order() -> None:
    async def handler(request: httpx.Request) -> httpx.Response:
        body = json.loads(request.content)
        assert request.url == "https://example.test/v1/embeddings"
        assert request.headers["Authorization"] == "Bearer test-key"
        assert body == {
            "model": "text-embedding-test",
            "input": ["first", "second"],
            "dimensions": 2,
        }
        return httpx.Response(
            200,
            json={
                "data": [
                    {"index": 1, "embedding": [0, 1]},
                    {"index": 0, "embedding": [1, 0]},
                ]
            },
        )

    client = OpenAICompatibleEmbeddingModel(
        base_url="https://example.test/v1/",
        api_key=" test-key ",
        model="text-embedding-test",
        dimensions=2,
        transport=httpx.MockTransport(handler),
    )
    assert asyncio.run(client.embed_many([" first ", "second"])) == [[1.0, 0.0], [0.0, 1.0]]


def test_embedding_client_rejects_empty_input() -> None:
    client = OpenAICompatibleEmbeddingModel(
        base_url="https://example.test/v1",
        api_key=None,
        model="test",
    )
    with pytest.raises(ValueError, match="empty"):
        asyncio.run(client.embed_many([]))
