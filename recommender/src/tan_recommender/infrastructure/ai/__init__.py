"""Model-provider adapters used by the recommendation pipeline."""

from tan_recommender.infrastructure.ai.factory import (
    create_audio_embedding_model,
    create_chat_model,
    create_embedding_model,
)
from tan_recommender.infrastructure.ai.protocols import ChatModel, EmbeddingModel

__all__ = [
    "ChatModel",
    "EmbeddingModel",
    "create_audio_embedding_model",
    "create_chat_model",
    "create_embedding_model",
]
