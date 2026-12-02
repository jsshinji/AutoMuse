from __future__ import annotations

from dataclasses import dataclass
import logging

from tan_recommender.infrastructure.ai.factory import create_chat_model
from tan_recommender.infrastructure.ai.protocols import ChatModel
from tan_recommender.infrastructure.settings import get_settings
from tan_recommender.schemas.recommender_service_models import RecommendationDecideRequest
from tan_recommender.application.recommendation_v2.rag_query_prompt import (
    RAG_QUERY_BUILDER_SYSTEM_PROMPT,
)


logger = logging.getLogger(__name__)


def _join(values: list[str], limit: int = 6) -> str:
    picked = [value.strip() for value in values if value and value.strip()]
    return ", ".join(picked[:limit])


@dataclass(slots=True)
class RagQueryBuildResult:
    raw_context_text: str
    retrieval_query_text: str


class RagQueryBuilder:
    def __init__(self, chat_model: ChatModel | None = None) -> None:
        settings = get_settings()
        self._enabled = bool(settings.effective_llm_enabled)
        self._api_key = (settings.effective_llm_api_key or "").strip()
        self._base_url = settings.effective_llm_base_url.rstrip("/")
        self._model = settings.effective_llm_model.strip()
        self._requires_api_key = "api.openai.com" in self._base_url.lower()
        self._chat_model = chat_model or create_chat_model(settings)
        self._prompt = RAG_QUERY_BUILDER_SYSTEM_PROMPT
        try:
            self._temperature = float(settings.effective_llm_temperature)
        except (TypeError, ValueError):
            self._temperature = 0.3
        self._max_output_tokens = int(settings.llm_max_output_tokens)

    async def build(self, request: RecommendationDecideRequest) -> RagQueryBuildResult:
        raw_context_text = self._build_structured_context_text(request)
        rewritten = await self._rewrite_to_scene(raw_context_text)
        retrieval_query_text = rewritten.strip() or raw_context_text
        return RagQueryBuildResult(
            raw_context_text=raw_context_text,
            retrieval_query_text=retrieval_query_text[:3000],
        )

    def _build_structured_context_text(self, request: RecommendationDecideRequest) -> str:
        prefs = request.music_preferences
        lines = [
            f"target_effect={request.target_effect}",
            f"event_type={request.event_type}",
            f"unsafe_scene={request.safety_context.unsafe_scene}",
            f"avoid_high_arousal={request.safety_context.avoid_high_arousal}",
            f"autoplay_allowed={request.safety_context.autoplay_allowed}",
            f"emotion={request.state_summary.emotion_label}",
            f"emotion_score={request.state_summary.emotion_score}",
            f"fatigue_score={request.state_summary.fatigue_score}",
            f"stress_score={request.state_summary.stress_score}",
            f"heart_rate_bpm={request.state_summary.heart_rate_bpm}",
            f"road_type={request.driving_summary.road_type}",
            f"traffic_density={request.driving_summary.traffic_density}",
            f"speed_kmh={request.driving_summary.speed_kmh}",
            f"continuous_drive_min={request.driving_summary.continuous_drive_min}",
            f"weather={request.driving_summary.weather}",
            f"cabin_mode={request.driving_summary.cabin_mode}",
            f"local_time={request.driving_summary.local_time}",
            f"preferred_genres={_join(prefs.preferred_genres)}",
            f"disliked_genres={_join(prefs.disliked_genres)}",
            f"familiar_artists={_join(prefs.familiar_artists)}",
        ]
        return "\n".join(lines)

    async def _rewrite_to_scene(self, raw_context_text: str) -> str:
        text = (raw_context_text or "").strip()
        if not text:
            return text
        if not self._enabled or not self._model:
            return text
        if self._requires_api_key and not self._api_key:
            return text

        try:
            content = await self._chat_model.generate(
                system_prompt=self._prompt,
                user_prompt=(
                    "Structured context:\n"
                    f"{text}\n\n"
                    "Return one concrete scene paragraph for lyric-semantic retrieval."
                ),
                temperature=self._temperature,
                max_output_tokens=self._max_output_tokens,
            )
        except Exception as exc:
            logger.warning(
                "RAG query rewrite failed provider=%s model=%s error_type=%s",
                get_settings().llm_provider,
                self._model,
                type(exc).__name__,
            )
            return text
        return content.strip() or text


# Kept for source compatibility with tests and integrations created before
# providers became configurable.
OpenAIRagQueryBuilder = RagQueryBuilder
