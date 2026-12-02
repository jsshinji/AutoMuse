"""Descriptive UI metadata for ``RecommenderCoreSettings``.

The metadata travels on each field through ``json_schema_extra`` so the
settings model stays the single source of truth for what a key means. It has
no effect on how the service reads its configuration; it only describes the
fields for tools such as ``tool/settings_ui`` and the generated env examples.
"""

from dataclasses import dataclass
from typing import Any, Literal, get_args


UI_META_KEY = "ui"

Widget = Literal[
    "toggle",
    "number",
    "slider",
    "select",
    "text",
    "url",
    "dsn",
    "secret",
    "textarea",
]
Risk = Literal["low", "medium", "high"]

WIDGETS: frozenset[str] = frozenset(get_args(Widget))
RISKS: frozenset[str] = frozenset(get_args(Risk))


@dataclass(frozen=True, slots=True)
class SettingsGroup:
    key: str
    label: str
    description: str = ""


# Display order is the order of this tuple.
GROUPS: tuple[SettingsGroup, ...] = (
    SettingsGroup("connection", "基础连接", "PostgreSQL 与 Chroma 连接"),
    SettingsGroup("llm", "LLM（查询改写）", "改写检索查询用的聊天模型"),
    SettingsGroup("embedding", "歌词向量", "歌词语义检索用的文本 embedding"),
    SettingsGroup("audio", "音频检索与融合", "CLAP 音频向量分支、融合权重与 A/B"),
    SettingsGroup("recommender", "推荐与个性化重排", "候选多样性与基于反馈的重排"),
    SettingsGroup(
        "effect_scoring",
        "Effect 打分",
        "播放效果观测值的聚合方式；仅在 Effect 重排开启且请求进入 treatment 时计算",
    ),
    SettingsGroup("effect_rerank", "Effect 重排与实验", "把 effect 分数用于排序，以及对应的 A/B"),
    SettingsGroup("intervention", "干预上下文", "仅在请求带 intervention_context 时生效"),
    SettingsGroup("observability", "可观测性", "检索归因数据的记录"),
    SettingsGroup("spotify", "Spotify", "Spotify Web API 与 OAuth"),
    SettingsGroup("external", "外部数据源", "歌词等第三方数据源"),
    SettingsGroup("openai_legacy", "OpenAI（旧配置）", "旧的 OPENAI_* 配置，仅作为 LLM_* / EMBEDDING_* 的回退"),
)

GROUP_KEYS: frozenset[str] = frozenset(group.key for group in GROUPS)


def ui(
    *,
    group: str,
    label: str,
    widget: Widget,
    help: str = "",
    options: tuple[str, ...] | None = None,
    examples: tuple[tuple[Any, str], ...] | None = None,
    min: float | None = None,
    max: float | None = None,
    step: float | None = None,
    secret: bool = False,
    risk: Risk = "low",
    advanced: bool = False,
    depends_on: str | None = None,
    fallback: str | None = None,
) -> dict[str, Any]:
    """Build the ``json_schema_extra`` payload for one settings field.

    ``examples`` are common values with a short note on when to use each,
    offered as one-click choices next to the control; they must validate.
    ``min``/``max`` are display bounds for the control. Hard bounds belong on
    the field itself (``ge``/``le``), where the service enforces them.
    ``depends_on`` and ``fallback`` name other fields of the model, not env
    variables.
    """
    if group not in GROUP_KEYS:
        raise ValueError(f"unknown settings group: {group}")
    if widget not in WIDGETS:
        raise ValueError(f"unknown settings widget: {widget}")
    if risk not in RISKS:
        raise ValueError(f"unknown settings risk: {risk}")
    meta: dict[str, Any] = {
        "group": group,
        "label": label,
        "widget": widget,
        "help": help,
        "options": list(options) if options is not None else None,
        "examples": [[value, note] for value, note in examples] if examples else None,
        "min": min,
        "max": max,
        "step": step,
        "secret": secret,
        "risk": risk,
        "advanced": advanced,
        "depends_on": depends_on,
        "fallback": fallback,
    }
    return {UI_META_KEY: {key: value for key, value in meta.items() if value is not None}}


# Keys that live in the same .env but are not read through the settings model.
# Listing them keeps the settings tool from reporting them as unknown.
EXTERNAL_ENV_KEYS: dict[str, str] = {
    "OLLAMA_IMAGE": "docker-compose.llm.yml 使用的 Ollama 镜像，推荐服务不读取",
    "CLAP_SERVICE_HOST": "clap_start.bat 的 CLAP 服务监听地址，留空为 127.0.0.1",
    "CLAP_SERVICE_PORT": (
        "clap_start.bat 的 CLAP 服务端口，留空为 8091；须与 AUDIO_EMBEDDING_BASE_URL 一致"
    ),
    "CLAP_SERVICE_DEVICE": "CLAP 服务推理设备（cpu / cuda），留空时有 GPU 则用 cuda",
    "CLAP_SERVICE_MAX_BATCH_SIZE": "CLAP 服务单次请求的最大文本数，留空为 64",
    "CLAP_SERVICE_MODEL": "CLAP 服务加载的模型，留空时使用 AUDIO_EMBEDDING_MODEL",
    "CLAP_SERVICE_DIMENSIONS": "CLAP 服务校验的向量维度，留空时使用 AUDIO_EMBEDDING_DIMENSIONS",
    "CLAP_SERVICE_API_KEY": "CLAP 服务要求的 API Key，留空时使用 AUDIO_EMBEDDING_API_KEY",
}
