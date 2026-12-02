from __future__ import annotations

from tan_recommender.infrastructure.ai.openai_compatible_chat import (
    OpenAICompatibleChatModel,
)
from tan_recommender.infrastructure.ai.openai_compatible_embedding import (
    OpenAICompatibleEmbeddingModel,
)
from tan_recommender.infrastructure.ai.protocols import ChatModel, EmbeddingModel
from tan_recommender.infrastructure.settings import (
    OPENAI_COMPATIBLE_PROVIDERS,
    RecommenderCoreSettings,
    get_settings,
)


_OPENAI_COMPATIBLE_PROVIDERS = frozenset(OPENAI_COMPATIBLE_PROVIDERS)


def _provider_name(raw: str, *, kind: str) -> str:
    provider = raw.strip().lower().replace("-", "_")
    if provider not in _OPENAI_COMPATIBLE_PROVIDERS:
        raise ValueError(f"unsupported {kind} provider: {raw}")
    return provider


def create_chat_model(settings: RecommenderCoreSettings | None = None) -> ChatModel:
    resolved = settings or get_settings()
    _provider_name(resolved.llm_provider, kind="LLM")
    return OpenAICompatibleChatModel(
        base_url=resolved.effective_llm_base_url,
        api_key=resolved.effective_llm_api_key,
        model=resolved.effective_llm_model,
        timeout_seconds=resolved.llm_timeout_seconds,
    )


def create_embedding_model(
    settings: RecommenderCoreSettings | None = None,
) -> EmbeddingModel:
    resolved = settings or get_settings()
    _provider_name(resolved.embedding_provider, kind="embedding")
    return OpenAICompatibleEmbeddingModel(
        base_url=resolved.effective_embedding_base_url,
        api_key=resolved.effective_embedding_api_key,
        model=resolved.effective_embedding_model,
        timeout_seconds=resolved.embedding_timeout_seconds,
        dimensions=resolved.embedding_dimensions,
    )


def create_audio_embedding_model(
    settings: RecommenderCoreSettings | None = None,
) -> EmbeddingModel:
    """Client for the local CLAP service's OpenAI-compatible endpoint."""

    resolved = settings or get_settings()
    base_url = (resolved.audio_embedding_base_url or "").strip()
    if not base_url:
        raise ValueError("AUDIO_EMBEDDING_BASE_URL is required when audio retrieval is enabled")
    return OpenAICompatibleEmbeddingModel(
        base_url=base_url,
        api_key=resolved.audio_embedding_api_key,
        model=resolved.audio_embedding_model,
        timeout_seconds=resolved.audio_embedding_timeout_seconds,
        dimensions=resolved.audio_embedding_dimensions,
    )
