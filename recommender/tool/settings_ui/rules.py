"""Cross-field checks and the experiment summary.

Each rule mirrors something the service actually does with the values, and
says so, so a warning here is never a matter of taste. Levels:

- ``error``: the service fails, or a request path raises, with these values;
- ``warning``: the service runs, but a switch does not do what it looks like;
- ``info``: worth knowing, nothing wrong.
"""

from __future__ import annotations

import math
from dataclasses import dataclass
from typing import Literal
from urllib.parse import urlparse

from tan_recommender.infrastructure.settings import RecommenderCoreSettings

from i18n import SOURCE_LANG, t


Level = Literal["error", "warning", "info"]
LEVEL_ORDER: dict[str, int] = {"error": 0, "warning": 1, "info": 2}

# Measured in the builder repo's M2a spike: the text tower is collapsed.
_BROKEN_AUDIO_MODELS = frozenset({"laion/larger_clap_music"})
_LOOPBACK_HOSTS = frozenset({"localhost", "127.0.0.1", "::1"})
_DIVISORS = (
    ("recommender_reranker_track_signal_scale", "RECOMMENDER_RERANKER_TRACK_SIGNAL_SCALE"),
    ("recommender_reranker_artist_signal_scale", "RECOMMENDER_RERANKER_ARTIST_SIGNAL_SCALE"),
    ("recommender_effect_scale", "RECOMMENDER_EFFECT_SCALE"),
    ("recommender_effect_half_life_days", "RECOMMENDER_EFFECT_HALF_LIFE_DAYS"),
)


@dataclass(frozen=True, slots=True)
class Issue:
    level: Level
    message: str
    fields: tuple[str, ...] = ()


def _audio_active(s: RecommenderCoreSettings) -> bool:
    # Same condition as SemanticRetriever and the profile builder.
    return bool(s.audio_retrieval_enabled and s.fusion_weight_audio > 0)


def _audio_init_fails(s: RecommenderCoreSettings) -> bool:
    # The two checks SemanticRetriever.__init__ raises on.
    return _audio_active(s) and (
        not (s.audio_chroma_collection or "").strip()
        or abs(s.fusion_weight_lyrics + s.fusion_weight_audio - 1.0) > 1e-6
    )


def _is_loopback(url: str) -> bool:
    host = (urlparse(url).hostname or "").lower()
    return host in _LOOPBACK_HOSTS or host.endswith(".localhost")


def evaluate(s: RecommenderCoreSettings, lang: str = SOURCE_LANG) -> list[Issue]:
    issues: list[Issue] = []

    def _(key: str, /, **params: object) -> str:
        return t(lang, key, **params)

    # --- Audio retrieval ------------------------------------------------------
    if s.audio_retrieval_enabled and s.fusion_weight_audio <= 0:
        issues.append(Issue(
            "warning",
            _("rule.audio_weight_zero"),
            ("audio_retrieval_enabled", "fusion_weight_audio"),
        ))
    if _audio_active(s) and s.fusion_weight_lyrics <= 0:
        issues.append(Issue(
            "info", _("rule.audio_only"), ("fusion_weight_lyrics", "fusion_weight_audio")
        ))
    if _audio_active(s):
        if not (s.audio_chroma_collection or "").strip():
            issues.append(Issue(
                "error",
                _("rule.audio_no_collection"),
                ("audio_chroma_collection",),
            ))
        if abs(s.fusion_weight_lyrics + s.fusion_weight_audio - 1.0) > 1e-6:
            issues.append(Issue(
                "error",
                _("rule.fusion_sum", total=f"{s.fusion_weight_lyrics + s.fusion_weight_audio:g}"),
                ("fusion_weight_lyrics", "fusion_weight_audio"),
            ))
        if not (s.audio_embedding_base_url or "").strip():
            issues.append(Issue(
                "error",
                _("rule.audio_no_url"),
                ("audio_embedding_base_url",),
            ))
    if s.audio_embedding_model.strip() in _BROKEN_AUDIO_MODELS:
        issues.append(Issue(
            "error",
            _("rule.broken_clap", model=s.audio_embedding_model),
            ("audio_embedding_model",),
        ))
    if s.audio_retrieval_ab_enabled and not s.audio_retrieval_enabled:
        issues.append(Issue(
            "warning",
            _("rule.audio_ab_without_master"),
            ("audio_retrieval_ab_enabled", "audio_retrieval_enabled"),
        ))

    # --- Effect rerank ----------------------------------------------------------
    if s.recommender_effect_ab_enabled and not s.recommender_effect_rerank_enabled:
        issues.append(Issue(
            "warning",
            _("rule.effect_ab_without_master"),
            ("recommender_effect_ab_enabled", "recommender_effect_rerank_enabled"),
        ))

    # --- Personalization rerank -------------------------------------------------
    rerank_sum = (
        s.recommender_reranker_weight_semantic
        + s.recommender_reranker_weight_track
        + s.recommender_reranker_weight_artist
    )
    if s.recommender_reranker_enabled and not math.isclose(rerank_sum, 1.0, abs_tol=1e-6):
        issues.append(Issue(
            "warning",
            _("rule.rerank_sum", total=f"{rerank_sum:g}"),
            (
                "recommender_reranker_weight_semantic",
                "recommender_reranker_weight_track",
                "recommender_reranker_weight_artist",
            ),
        ))

    # --- Divisors -----------------------------------------------------------------
    # The reranker and effect scoring divide by these; nothing validates them.
    for name, env_name in _DIVISORS:
        value = getattr(s, name)
        if value == 0:
            issues.append(Issue("error", _("rule.divisor_zero", key=env_name), (name,)))
        elif value < 0:
            issues.append(Issue("warning", _("rule.divisor_negative", key=env_name), (name,)))

    # --- LLM ----------------------------------------------------------------------
    if s.effective_llm_enabled:
        if not s.llm_api_key and s.openai_api_key and s.effective_llm_api_key:
            issues.append(Issue(
                "info",
                _("rule.llm_key_fallback"),
                ("llm_api_key", "openai_api_key"),
            ))
        if not s.effective_llm_api_key and not _is_loopback(s.effective_llm_base_url):
            issues.append(Issue(
                "warning",
                _("rule.llm_no_key", url=s.effective_llm_base_url),
                ("llm_api_key", "llm_base_url"),
            ))
    if not s.embedding_api_key and s.openai_api_key and s.effective_embedding_api_key:
        issues.append(Issue(
            "info",
            _("rule.embedding_key_fallback"),
            ("embedding_api_key", "openai_api_key"),
        ))

    return issues


def _arm_summary(*, master: bool, ab: bool, ratio: float, lang: str) -> str:
    if not master:
        return t(lang, "exp.off")
    if not ab:
        return t(lang, "exp.on")
    return t(lang, "exp.split", treatment=f"{ratio:.0%}", control=f"{1 - ratio:.0%}")


def experiment_summary(
    s: RecommenderCoreSettings, lang: str = SOURCE_LANG
) -> list[tuple[str, str]]:
    audio = _arm_summary(
        master=_audio_active(s),
        ab=s.audio_retrieval_ab_enabled,
        ratio=s.audio_retrieval_ab_treatment_ratio,
        lang=lang,
    )
    if _audio_init_fails(s):
        audio = t(lang, "exp.audio_broken")
    elif s.audio_retrieval_enabled and not _audio_active(s):
        audio = t(lang, "exp.audio_weight_zero")
    elif _audio_active(s):
        audio += t(
            lang, "exp.audio_weights",
            lyrics=f"{s.fusion_weight_lyrics:g}", audio=f"{s.fusion_weight_audio:g}",
        )
    effect = _arm_summary(
        master=s.recommender_effect_rerank_enabled,
        ab=s.recommender_effect_ab_enabled,
        ratio=s.recommender_effect_ab_treatment_ratio,
        lang=lang,
    )
    if s.recommender_effect_rerank_enabled:
        effect += t(
            lang, "exp.effect_weights",
            effect=f"{s.recommender_effect_weight:g}", explore=f"{s.recommender_explore_weight:g}",
        )
    return [
        (t(lang, "exp.mode"), retrieval_mode(s, lang)),
        (t(lang, "exp.audio"), audio),
        (t(lang, "exp.effect"), effect),
    ]


def retrieval_mode(s: RecommenderCoreSettings, lang: str = SOURCE_LANG) -> str:
    """Lyrics-only, audio-only or hybrid RAG, as the service would run it."""
    if _audio_init_fails(s):
        return t(lang, "exp.audio_broken")
    if not _audio_active(s):
        return t(lang, "exp.mode.lyrics")
    weights = {"lyrics": f"{s.fusion_weight_lyrics:g}", "audio": f"{s.fusion_weight_audio:g}"}
    mode = "exp.mode.audio" if s.fusion_weight_lyrics <= 0 else "exp.mode.hybrid"
    text = t(lang, mode, **weights)
    return text + t(lang, "exp.mode.ab") if s.audio_retrieval_ab_enabled else text
