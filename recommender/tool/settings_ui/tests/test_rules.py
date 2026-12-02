from __future__ import annotations

from typing import Any

import pytest

from rules import evaluate, experiment_summary, retrieval_mode
from service import _IsolatedSettings


# A baseline where no rule fires, so each test isolates one rule.
_QUIET: dict[str, Any] = {
    "AUDIO_RETRIEVAL_ENABLED": "false",
    "AUDIO_RETRIEVAL_AB_ENABLED": "false",
    "RECOMMENDER_EFFECT_RERANK_ENABLED": "false",
    "RECOMMENDER_EFFECT_AB_ENABLED": "false",
    "LLM_ENABLED": "false",
    "EMBEDDING_API_KEY": "ollama",
}
_AUDIO_ON: dict[str, Any] = {
    "AUDIO_RETRIEVAL_ENABLED": "true",
    "AUDIO_COLLECTION": "audio_v1",
    "AUDIO_EMBEDDING_BASE_URL": "http://127.0.0.1:8091/v1",
    "FUSION_WEIGHT_LYRICS": "0.5",
    "FUSION_WEIGHT_AUDIO": "0.5",
}


def _issues(**overrides: Any) -> list:
    return evaluate(_IsolatedSettings(**{**_QUIET, **overrides}))


def _find(issues: list, text: str) -> list:
    return [issue for issue in issues if text in issue.message]


def test_quiet_baseline_has_no_issues() -> None:
    assert _issues() == []


def test_audio_on_with_complete_config_has_no_issues() -> None:
    assert _issues(**_AUDIO_ON) == []


def test_audio_ab_without_master_is_a_warning() -> None:
    found = _find(_issues(AUDIO_RETRIEVAL_AB_ENABLED="true"), "音频检索 A/B")

    assert [issue.level for issue in found] == ["warning"]


def test_audio_master_with_zero_weight_does_not_run() -> None:
    issues = _issues(**{**_AUDIO_ON, "FUSION_WEIGHT_LYRICS": "1", "FUSION_WEIGHT_AUDIO": "0"})

    assert [i.level for i in _find(issues, "音频分支不会运行")] == ["warning"]
    # Not active, so the active-only errors must not fire.
    assert not [i for i in issues if i.level == "error"]


@pytest.mark.parametrize(
    ("override", "text"),
    [
        ({"AUDIO_COLLECTION": ""}, "AUDIO_COLLECTION 为空"),
        ({"FUSION_WEIGHT_LYRICS": "0.7"}, "必须为 1"),
        ({"AUDIO_EMBEDDING_BASE_URL": ""}, "AUDIO_EMBEDDING_BASE_URL 为空"),
    ],
)
def test_active_audio_errors_mirror_service_failures(override: dict, text: str) -> None:
    found = _find(_issues(**{**_AUDIO_ON, **override}), text)

    assert [issue.level for issue in found] == ["error"]


def test_broken_clap_model_is_an_error_even_when_audio_is_off() -> None:
    found = _find(_issues(AUDIO_EMBEDDING_MODEL="laion/larger_clap_music"), "文本塔已坍缩")

    assert [issue.level for issue in found] == ["error"]


def test_effect_ab_without_master_is_a_warning() -> None:
    found = _find(_issues(RECOMMENDER_EFFECT_AB_ENABLED="true"), "Effect 重排 A/B")

    assert [issue.level for issue in found] == ["warning"]


def test_reranker_weights_not_summing_to_one_warn_only_when_enabled() -> None:
    overrides = {"RECOMMENDER_RERANKER_WEIGHT_SEMANTIC": "0.9"}

    assert _find(_issues(**overrides), "权重之和")
    assert not _find(_issues(RECOMMENDER_RERANKER_ENABLED="false", **overrides), "权重之和")


def test_default_reranker_weights_sum_to_one_despite_float_error() -> None:
    assert not _find(_issues(), "权重之和")


def test_llm_key_fallback_is_info() -> None:
    found = _find(_issues(LLM_ENABLED="true", OPENAI_API_KEY="sk-x"), "LLM 将使用 OPENAI_API_KEY")

    assert [issue.level for issue in found] == ["info"]


def test_openai_key_not_reported_as_fallback_for_other_endpoints() -> None:
    issues = _issues(
        LLM_ENABLED="true",
        OPENAI_API_KEY="sk-x",
        LLM_BASE_URL="https://llm.example.com/v1",
        EMBEDDING_BASE_URL="http://127.0.0.1:11434/v1",
    )

    assert not _find(issues, "LLM 将使用 OPENAI_API_KEY")
    assert not _find(issues, "歌词向量将使用")
    assert [i.level for i in _find(issues, "没有可用的 API key")] == ["warning"]


def test_remote_llm_without_any_key_is_a_warning() -> None:
    issues = _issues(LLM_ENABLED="true", LLM_BASE_URL="https://llm.example.com/v1")

    assert [i.level for i in _find(issues, "没有可用的 API key")] == ["warning"]


@pytest.mark.parametrize(
    "url", ["http://127.0.0.1:8080/v1", "http://localhost:8080/v1", "http://llm.localhost/v1"]
)
def test_local_llm_without_key_is_fine(url: str) -> None:
    assert not _find(_issues(LLM_ENABLED="true", LLM_BASE_URL=url), "API key")


def test_llm_rules_follow_the_legacy_enable_switch() -> None:
    settings = _IsolatedSettings(
        **{k: v for k, v in _QUIET.items() if k != "LLM_ENABLED"},
        OPENAI_RAG_QUERY_ENABLED="true",
        OPENAI_API_KEY="sk-x",
    )

    assert _find(evaluate(settings), "LLM 将使用 OPENAI_API_KEY")


def test_embedding_key_fallback_is_info() -> None:
    found = _find(_issues(EMBEDDING_API_KEY="", OPENAI_API_KEY="sk-x"), "歌词向量将使用")

    assert [issue.level for issue in found] == ["info"]


@pytest.mark.parametrize(
    ("overrides", "audio", "effect"),
    [
        ({}, "关闭（全部 control）", "关闭（全部 control）"),
        (_AUDIO_ON, "开启（全部 treatment）", "关闭（全部 control）"),
        (
            {**_AUDIO_ON, "AUDIO_RETRIEVAL_AB_ENABLED": "true", "AUDIO_RETRIEVAL_AB_TREATMENT_RATIO": "0.3"},
            "A/B 分流：treatment 30% / control 70%",
            "关闭（全部 control）",
        ),
        (
            {"RECOMMENDER_EFFECT_RERANK_ENABLED": "true"},
            "关闭（全部 control）",
            "开启（全部 treatment）",
        ),
    ],
)
def test_experiment_summary(overrides: dict, audio: str, effect: str) -> None:
    summary = dict(experiment_summary(_IsolatedSettings(**{**_QUIET, **overrides})))

    assert summary["音频检索"].startswith(audio)
    assert summary["Effect 重排"].startswith(effect)


@pytest.mark.parametrize("override", [{"AUDIO_COLLECTION": ""}, {"FUSION_WEIGHT_LYRICS": "0.7"}])
def test_summary_flags_audio_config_that_fails_init(override: dict) -> None:
    settings = _IsolatedSettings(**{**_QUIET, **_AUDIO_ON, **override})

    assert dict(experiment_summary(settings))["音频检索"].startswith("⛔")


def test_summary_explains_audio_on_with_zero_weight() -> None:
    settings = _IsolatedSettings(**{**_QUIET, **_AUDIO_ON, "FUSION_WEIGHT_AUDIO": "0"})

    assert "实际不运行" in dict(experiment_summary(settings))["音频检索"]


@pytest.mark.parametrize(
    "env_name",
    [
        "RECOMMENDER_RERANKER_TRACK_SIGNAL_SCALE",
        "RECOMMENDER_RERANKER_ARTIST_SIGNAL_SCALE",
        "RECOMMENDER_EFFECT_SCALE",
        "RECOMMENDER_EFFECT_HALF_LIFE_DAYS",
    ],
)
def test_zero_divisor_is_an_error_and_negative_a_warning(env_name: str) -> None:
    (zero,) = _find(_issues(**{env_name: "0"}), env_name)
    (negative,) = _find(_issues(**{env_name: "-1"}), env_name)

    assert (zero.level, negative.level) == ("error", "warning")


@pytest.mark.parametrize(
    ("overrides", "mode"),
    [
        ({}, "纯歌词 RAG"),
        ({**_AUDIO_ON, "FUSION_WEIGHT_AUDIO": "0", "FUSION_WEIGHT_LYRICS": "1"}, "纯歌词 RAG"),
        ({**_AUDIO_ON, "FUSION_WEIGHT_LYRICS": "0", "FUSION_WEIGHT_AUDIO": "1"}, "纯音频 RAG（歌词 0 / 音频 1）"),
        (_AUDIO_ON, "混合 RAG（歌词 0.5 / 音频 0.5）"),
        ({**_AUDIO_ON, "AUDIO_RETRIEVAL_AB_ENABLED": "true"}, "混合 RAG（歌词 0.5 / 音频 0.5）；A/B 中仅 treatment 使用，control 为纯歌词"),
        ({**_AUDIO_ON, "AUDIO_COLLECTION": ""}, "⛔"),
    ],
)
def test_retrieval_mode(overrides: dict, mode: str) -> None:
    settings = _IsolatedSettings(**{**_QUIET, **overrides})

    assert retrieval_mode(settings).startswith(mode)
    assert dict(experiment_summary(settings))["检索模式"] == retrieval_mode(settings)


def test_audio_only_is_explained() -> None:
    audio_only = {**_AUDIO_ON, "FUSION_WEIGHT_LYRICS": "0", "FUSION_WEIGHT_AUDIO": "1"}

    (note,) = _find(_issues(**audio_only), "纯音频 RAG")
    assert note.level == "info"
    assert not _find(_issues(**_AUDIO_ON), "纯音频 RAG")
