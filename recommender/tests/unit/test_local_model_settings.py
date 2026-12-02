from __future__ import annotations

import pytest

from tan_recommender.infrastructure.settings import RecommenderCoreSettings


def test_new_local_model_settings_take_precedence() -> None:
    settings = RecommenderCoreSettings(
        _env_file=None,
        OPENAI_API_KEY="legacy-key",
        OPENAI_BASE_URL="https://api.openai.com/v1",
        OPENAI_RAG_QUERY_MODEL="legacy-chat",
        OPENAI_EMBEDDING_MODEL="legacy-embed",
        LLM_BASE_URL="http://ollama:11434/v1",
        LLM_API_KEY="ollama",
        LLM_MODEL="local-chat",
        EMBEDDING_BASE_URL="http://ollama:11434/v1",
        EMBEDDING_API_KEY="ollama",
        EMBEDDING_MODEL="local-embed",
        EMBEDDING_DIMENSIONS=1024,
    )

    assert settings.llm_base_url == "http://ollama:11434/v1"
    assert settings.llm_api_key == "ollama"
    assert settings.llm_model == "local-chat"
    assert settings.embedding_base_url == "http://ollama:11434/v1"
    assert settings.embedding_api_key == "ollama"
    assert settings.embedding_model == "local-embed"
    assert settings.embedding_dimensions == 1024


def test_legacy_openai_settings_remain_fallbacks(monkeypatch: pytest.MonkeyPatch) -> None:
    for name in (
        "LLM_API_KEY",
        "LLM_MODEL",
        "EMBEDDING_API_KEY",
        "EMBEDDING_MODEL",
    ):
        monkeypatch.delenv(name, raising=False)
    settings = RecommenderCoreSettings(
        _env_file=None,
        OPENAI_API_KEY="legacy-key",
        OPENAI_RAG_QUERY_MODEL="legacy-chat",
        OPENAI_EMBEDDING_MODEL="legacy-embed",
    )

    assert settings.effective_llm_api_key == "legacy-key"
    assert settings.effective_llm_model == "legacy-chat"
    assert settings.effective_embedding_api_key == "legacy-key"
    assert settings.effective_embedding_model == "legacy-embed"


def _clear_key_env(monkeypatch: pytest.MonkeyPatch) -> None:
    for name in (
        "LLM_API_KEY",
        "LLM_BASE_URL",
        "EMBEDDING_API_KEY",
        "EMBEDDING_BASE_URL",
        "OPENAI_BASE_URL",
    ):
        monkeypatch.delenv(name, raising=False)


def test_openai_key_is_not_sent_to_other_endpoints(monkeypatch: pytest.MonkeyPatch) -> None:
    _clear_key_env(monkeypatch)
    settings = RecommenderCoreSettings(
        _env_file=None,
        OPENAI_API_KEY="legacy-key",
        LLM_BASE_URL="https://llm.example.com/v1",
        EMBEDDING_BASE_URL="http://127.0.0.1:11434/v1",
    )

    assert settings.effective_llm_api_key is None
    assert settings.effective_embedding_api_key is None


def test_openai_key_applies_when_base_url_matches_openai(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    _clear_key_env(monkeypatch)
    settings = RecommenderCoreSettings(
        _env_file=None,
        OPENAI_API_KEY="legacy-key",
        LLM_BASE_URL="https://api.openai.com/v1/",
        EMBEDDING_BASE_URL="https://api.openai.com/v1",
    )

    assert settings.effective_llm_api_key == "legacy-key"
    assert settings.effective_embedding_api_key == "legacy-key"


def test_explicit_keys_win_for_any_endpoint(monkeypatch: pytest.MonkeyPatch) -> None:
    _clear_key_env(monkeypatch)
    settings = RecommenderCoreSettings(
        _env_file=None,
        OPENAI_API_KEY="legacy-key",
        LLM_BASE_URL="https://llm.example.com/v1",
        LLM_API_KEY="llm-key",
        EMBEDDING_BASE_URL="https://embed.example.com/v1",
        EMBEDDING_API_KEY="embed-key",
    )

    assert settings.effective_llm_api_key == "llm-key"
    assert settings.effective_embedding_api_key == "embed-key"
