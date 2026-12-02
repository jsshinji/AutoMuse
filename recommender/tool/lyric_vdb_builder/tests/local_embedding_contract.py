"""Unit contracts for the standalone tool's embedding provider integration."""

from __future__ import annotations

import os
from types import SimpleNamespace
import unittest
from unittest.mock import patch

from backend.scripts.sync_chroma_embeddings import (
    Settings,
    build_vector_id,
    embed_texts,
    expected_collection_metadata,
    load_settings,
    validate_collection_metadata,
)


def _settings(**overrides: object) -> Settings:
    values: dict[str, object] = {
        "pg_dsn": "postgresql://example",
        "chroma_host": "127.0.0.1",
        "chroma_port": 8000,
        "chroma_collection": "lyrics_qwen_local_v1",
        "chroma_namespace": "default",
        "vector_store": "chroma",
        "embedding_provider": "openai_compatible",
        "embedding_base_url": "http://127.0.0.1:11434/v1",
        "embedding_api_key": "ollama",
        "embedding_model": "qwen3-embedding:4b",
        "embedding_model_version": "local-v1",
        "embedding_prompt_version": "lyrics-v1",
        "embedding_dimensions": 2560,
        "embedding_timeout_seconds": 120.0,
        "vector_collection_strict_validation": True,
        "purpose": "lyrics_semantic",
        "batch_size": 4,
        "max_batches": 1,
    }
    values.update(overrides)
    return Settings(**values)  # type: ignore[arg-type]


class _FakeEmbeddings:
    def __init__(self) -> None:
        self.params: dict[str, object] = {}

    def create(self, **params: object) -> SimpleNamespace:
        self.params = params
        return SimpleNamespace(
            data=[
                SimpleNamespace(index=1, embedding=[3.0, 4.0]),
                SimpleNamespace(index=0, embedding=[1.0, 2.0]),
            ]
        )


class _FakeEmbeddingClient:
    def __init__(self) -> None:
        self.embeddings = _FakeEmbeddings()


class LocalEmbeddingSettingsTests(unittest.TestCase):
    def test_ollama_settings_do_not_require_an_openai_key(self) -> None:
        env = {
            "DOTENV_FILE": "missing-test.env",
            "PG_DSN": "postgresql://example",
            "EMBEDDING_PROVIDER": "openai_compatible",
            "EMBEDDING_BASE_URL": "http://127.0.0.1:11434/v1",
            "EMBEDDING_API_KEY": "ollama",
            "EMBEDDING_MODEL": "qwen3-embedding:4b",
            "EMBEDDING_MODEL_VERSION": "local-v1",
            "EMBEDDING_PROMPT_VERSION": "lyrics-v1",
            "EMBEDDING_DIMENSIONS": "2560",
            "EMBEDDING_BATCH_SIZE": "4",
        }
        with patch.dict(os.environ, env, clear=True):
            settings = load_settings(SimpleNamespace(batch_size=None, max_batches=None))

        self.assertEqual(settings.embedding_model, "qwen3-embedding:4b")
        self.assertEqual(settings.embedding_dimensions, 2560)
        self.assertEqual(settings.batch_size, 4)
        self.assertEqual(settings.embedding_api_key, "ollama")

    def test_legacy_openai_configuration_remains_supported(self) -> None:
        env = {
            "DOTENV_FILE": "missing-test.env",
            "PG_DSN": "postgresql://example",
            "OPENAI_API_KEY": "test-key",
            "OPENAI_EMBED_MODEL": "text-embedding-3-small",
            "OPENAI_EMBED_MODEL_VERSION": "2026-05",
            "OPENAI_EMBED_DIMENSIONS": "1536",
        }
        with patch.dict(os.environ, env, clear=True):
            settings = load_settings(SimpleNamespace(batch_size=8, max_batches=2))

        self.assertEqual(settings.embedding_provider, "openai")
        self.assertEqual(settings.embedding_base_url, "https://api.openai.com/v1")
        self.assertEqual(settings.embedding_model, "text-embedding-3-small")
        self.assertEqual(settings.embedding_dimensions, 1536)


class EmbeddingContractTests(unittest.TestCase):
    def test_embed_texts_passes_dimensions_and_restores_index_order(self) -> None:
        client = _FakeEmbeddingClient()
        settings = _settings(embedding_dimensions=2)

        vectors = embed_texts(client, settings, ["first", "second"])  # type: ignore[arg-type]

        self.assertEqual(vectors, [[1.0, 2.0], [3.0, 4.0]])
        self.assertEqual(client.embeddings.params["dimensions"], 2)
        self.assertEqual(client.embeddings.params["model"], "qwen3-embedding:4b")

    def test_vector_id_changes_with_collection(self) -> None:
        common = (1, "chroma")
        first = build_vector_id(*common, "collection-a", "default", "model", "v1", "p1")
        second = build_vector_id(*common, "collection-b", "default", "model", "v1", "p1")
        self.assertNotEqual(first, second)

    def test_strict_collection_metadata_rejects_a_different_model(self) -> None:
        settings = _settings()
        metadata = expected_collection_metadata(settings, 2560)
        metadata["embedding_model"] = "different-model"
        collection = SimpleNamespace(metadata=metadata)

        with self.assertRaisesRegex(RuntimeError, "metadata mismatch"):
            validate_collection_metadata(collection, settings, 2560)


if __name__ == "__main__":
    unittest.main()
