from functools import lru_cache
from pathlib import Path

from pydantic import AliasChoices, Field
from pydantic_settings import BaseSettings, SettingsConfigDict

from tan_recommender.infrastructure.settings_meta import ui


_PROJECT_ROOT = Path(__file__).resolve().parents[3]
_ENV_FILE = _PROJECT_ROOT / ".env"

# Every provider name here is served through the OpenAI-compatible client.
OPENAI_COMPATIBLE_PROVIDERS: tuple[str, ...] = ("openai_compatible", "openai", "ollama")

# Fields are grouped in the display order of ``settings_meta.GROUPS``; each one
# carries its UI description in ``json_schema_extra``.


class RecommenderCoreSettings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=_ENV_FILE,
        env_file_encoding="utf-8",
        extra="ignore",
    )

    # --- Connection ---------------------------------------------------------
    database_url: str = Field(
        default="postgresql+asyncpg://postgres:postgres@localhost:5432/eos_music",
        validation_alias=AliasChoices("DATABASE_URL", "PG_DSN"),
        json_schema_extra=ui(
            group="connection",
            label="数据库连接串",
            widget="dsn",
            help="SQLAlchemy asyncpg 连接串。推荐服务在 Docker 内运行时，主机名改为 postgres。",
            examples=(
                (
                    "postgresql+asyncpg://music_app:music_app_pw@127.0.0.1:5431/music_reco",
                    "本机运行，连接 Docker 发布在 5431 端口的 PostgreSQL",
                ),
            ),
            secret=True,
            risk="high",
        ),
    )
    chroma_host: str | None = Field(
        default=None,
        validation_alias=AliasChoices("CHROMA_HOST"),
        json_schema_extra=ui(
            group="connection",
            label="Chroma 主机",
            widget="text",
            help="设置后通过 HTTP 连接 Chroma；留空则使用 CHROMA_PERSIST_PATH 下的本地持久化目录。",
            examples=(
                ("127.0.0.1", "本机 Docker 发布的 Chroma，两个构建工具的默认"),
                ("chroma", "推荐服务也在 Docker 网络内"),
            ),
            risk="medium",
        ),
    )
    chroma_port: int | None = Field(
        default=None,
        validation_alias=AliasChoices("CHROMA_PORT"),
        json_schema_extra=ui(
            group="connection",
            label="Chroma 端口",
            widget="number",
            help=(
                "仅在设置了 CHROMA_HOST 时使用，留空时为 8000。本地与 OpenAI 的歌词向量分别在 "
                "lyric_vdb_builder 的两个 Chroma 实例中，端口须与所选 embedding 模型对应。歌词与音频 "
                "collection 必须在同一个 Chroma 实例：audio_v1 只由 audio_vdb_builder 写入 "
                "8001 实例，使用音频检索时请连接 8001。"
            ),
            examples=(
                (8100, "lyric_vdb_builder 的 VectorDB_chroma_local（docker-compose.chroma.local.yml），本地 qwen3 歌词 collection"),
                (8000, "lyric_vdb_builder 的 VectorDB_chroma（docker-compose.chroma.yml），OpenAI 歌词 collection，不含 audio_v1"),
                (8001, "audio_vdb_builder 的 cosine Chroma，audio_v1 与 OpenAI 歌词 collection"),
                (8101, "Windows 保留了 8000 附近的端口时，上游机器上 8001 实例的实际端口"),
            ),
            min=1,
            max=65535,
            step=1,
            risk="medium",
        ),
    )
    chroma_collection: str | None = Field(
        default=None,
        validation_alias=AliasChoices("CHROMA_COLLECTION"),
        json_schema_extra=ui(
            group="connection",
            label="歌词向量 collection",
            widget="text",
            help=(
                "歌词语义检索使用的 collection。严格校验开启时，其 metadata "
                "必须与歌词向量分组中的模型、版本和维度一致。不要使用旧的 music_lyrics_chunks："
                "它是 L2 距离且没有 metadata，严格校验下会被拒绝。"
            ),
            examples=(
                (
                    "music_lyrics_qwen3_embedding_4b_local_v1_lyrics_v1",
                    "lyric_vdb_builder 默认：qwen3-embedding:4b，2560 维，位于 8100 实例",
                ),
                (
                    "music_lyrics_openai_v1_lyrics_v1_cosine",
                    "OpenAI text-embedding-3-small，1536 维，位于 8001 实例（与 audio_v1 同一实例）"
                    "或 lyric_vdb_builder 的 8000 实例（仅歌词）",
                ),
            ),
            risk="high",
            fallback="chroma_collection_name",
        ),
    )
    chroma_collection_name: str | None = Field(
        default=None,
        validation_alias=AliasChoices("CHROMA_COLLECTION_NAME"),
        json_schema_extra=ui(
            group="connection",
            label="歌词向量 collection（旧字段）",
            widget="text",
            help="仅在 CHROMA_COLLECTION 为空时使用，两者都为空时为 track_features_v1。",
            advanced=True,
        ),
    )
    chroma_namespace: str | None = Field(
        default=None,
        validation_alias=AliasChoices("CHROMA_NAMESPACE"),
        json_schema_extra=ui(
            group="connection",
            label="向量命名空间",
            widget="text",
            help=(
                "非空时只检索 metadata 中 vector_namespace 等于该值的向量，写入时也打上该标记；"
                "留空则不过滤。严格校验关闭且带 namespace 查不到结果时，会去掉过滤再查一次。"
                "歌词与音频 collection 共用。须与构建时的 CHROMA_NAMESPACE 一致（namespace "
                "也参与向量 id）：lyric_vdb_builder 与 audio_vdb_builder 已构建的数据都使用 default。"
            ),
            examples=(
                ("default", "lyric_vdb_builder 与 audio_vdb_builder 已构建数据使用的值"),
            ),
        ),
    )
    chroma_persist_path: str = Field(
        default="./.chroma",
        validation_alias=AliasChoices("CHROMA_PERSIST_PATH"),
        json_schema_extra=ui(
            group="connection",
            label="本地持久化目录",
            widget="text",
            help=(
                "CHROMA_HOST 为空时使用的本地 Chroma 目录。lyric_vdb_builder 与 audio_vdb_builder "
                "都只写 HTTP Chroma，这里不会有它们构建的 collection。"
            ),
            advanced=True,
        ),
    )
    vector_collection_strict_validation: bool = Field(
        default=False,
        validation_alias=AliasChoices("VECTOR_COLLECTION_STRICT_VALIDATION"),
        json_schema_extra=ui(
            group="connection",
            label="严格校验 collection metadata",
            widget="toggle",
            help=(
                "开启后，collection 的模型、版本和维度与配置不一致时该路检索被禁用并记录 ERROR，"
                "避免用错误的向量空间检索。示例配置均为开启。"
            ),
            risk="medium",
        ),
    )

    # --- LLM ------------------------------------------------------------------
    # Generic model settings. The legacy OPENAI_* names remain as fallback so
    # an existing deployment keeps working while local providers are rolled
    # out. New deployments should use LLM_* and EMBEDDING_* explicitly.
    llm_enabled: bool | None = Field(
        default=None,
        validation_alias=AliasChoices("LLM_ENABLED"),
        json_schema_extra=ui(
            group="llm",
            label="启用 LLM 查询改写",
            widget="toggle",
            help=(
                "开启后先用 LLM 把驾驶与情绪上下文改写成一段场景描述，再用它检索歌词；"
                "关闭时直接用结构化的上下文文本检索。未设置时沿用 OPENAI_RAG_QUERY_ENABLED。"
            ),
            fallback="openai_rag_query_enabled",
        ),
    )
    llm_provider: str = Field(
        default="openai_compatible",
        validation_alias=AliasChoices("LLM_PROVIDER"),
        json_schema_extra=ui(
            group="llm",
            label="LLM 提供方",
            widget="select",
            help=(
                "三个取值都通过 OpenAI 兼容接口调用：llama.cpp 用 openai_compatible，"
                "Ollama 用 ollama，OpenAI 官方用 openai。"
            ),
            options=OPENAI_COMPATIBLE_PROVIDERS,
            depends_on="llm_enabled",
        ),
    )
    llm_base_url: str | None = Field(
        default=None,
        validation_alias=AliasChoices("LLM_BASE_URL"),
        json_schema_extra=ui(
            group="llm",
            label="LLM 服务地址",
            widget="url",
            help="OpenAI 兼容接口地址，如 llama.cpp 的 http://127.0.0.1:8080/v1。",
            examples=(
                ("http://127.0.0.1:8080/v1", "本机 llama.cpp"),
                ("http://127.0.0.1:11434/v1", "本机 Ollama"),
                ("https://api.openai.com/v1", "OpenAI"),
                ("http://host.docker.internal:8080/v1", "推荐服务在 Docker 内，llama.cpp 在宿主机"),
            ),
            depends_on="llm_enabled",
            fallback="openai_base_url",
        ),
    )
    llm_api_key: str | None = Field(
        default=None,
        validation_alias=AliasChoices("LLM_API_KEY"),
        json_schema_extra=ui(
            group="llm",
            label="LLM API Key",
            widget="secret",
            help=(
                "本地 llama.cpp 不需要 key，可填一个非密钥占位值（如 not-needed）。"
                "留空时仅在 LLM_BASE_URL 为空或与 OPENAI_BASE_URL 相同时回退使用 OPENAI_API_KEY。"
            ),
            examples=(
                ("not-needed", "本地 llama.cpp 的占位值"),
                ("ollama", "Ollama 的占位值"),
            ),
            secret=True,
            depends_on="llm_enabled",
            fallback="openai_api_key",
        ),
    )
    llm_model: str | None = Field(
        default=None,
        validation_alias=AliasChoices("LLM_MODEL"),
        json_schema_extra=ui(
            group="llm",
            label="LLM 模型",
            widget="text",
            help="使用 llama.cpp 时必须与 llama-server 的 --alias 一致。",
            examples=(
                ("qwen3-4b-instruct-2507", "llama.cpp，须与 --alias 一致"),
                ("qwen3:4b-instruct", "Ollama"),
                ("gpt-4.1", "OpenAI"),
            ),
            depends_on="llm_enabled",
            fallback="openai_rag_query_model",
        ),
    )
    llm_temperature: float | None = Field(
        default=None,
        validation_alias=AliasChoices("LLM_TEMPERATURE"),
        json_schema_extra=ui(
            group="llm",
            label="LLM temperature",
            widget="slider",
            help=(
                "改写的随机程度：0 接近确定，越大越多样，查询改写建议 0.1–0.3。"
                "未设置时沿用 OPENAI_RAG_QUERY_TEMPERATURE。"
            ),
            examples=(
                (0.2, "示例配置"),
            ),
            min=0.0,
            max=2.0,
            step=0.05,
            depends_on="llm_enabled",
            fallback="openai_rag_query_temperature",
        ),
    )
    llm_timeout_seconds: float = Field(
        default=20.0,
        gt=0,
        validation_alias=AliasChoices("LLM_TIMEOUT_SECONDS"),
        json_schema_extra=ui(
            group="llm",
            label="LLM 超时（秒）",
            widget="number",
            help="单次改写请求的超时。首次请求的模型预热超过该值时调大。",
            examples=(
                (30, "示例配置"),
            ),
            step=1,
            depends_on="llm_enabled",
        ),
    )
    llm_max_output_tokens: int = Field(
        default=200,
        ge=1,
        le=4096,
        validation_alias=AliasChoices("LLM_MAX_OUTPUT_TOKENS"),
        json_schema_extra=ui(
            group="llm",
            label="LLM 最大输出 token",
            widget="number",
            help="改写结果的长度上限，过小会截断场景描述；200 足够写一段描述。",
            step=1,
            advanced=True,
            depends_on="llm_enabled",
        ),
    )

    # --- Lyrics embedding -----------------------------------------------------
    embedding_provider: str = Field(
        default="openai_compatible",
        validation_alias=AliasChoices("EMBEDDING_PROVIDER"),
        json_schema_extra=ui(
            group="embedding",
            label="Embedding 提供方",
            widget="select",
            help=(
                "三个取值都通过 OpenAI 兼容接口调用：Ollama 用 openai_compatible 或 ollama，"
                "OpenAI 官方用 openai。该值会写入 collection metadata，"
                "严格校验时须与构建时完全一致：lyric_vdb_builder 写入其 .env 的 "
                "EMBEDDING_PROVIDER（.env.local.example 为 ollama，.env.example 为 "
                "openai_compatible），OpenAI collection 为 openai。"
            ),
            examples=(
                ("openai_compatible", "lyric_vdb_builder 以 .env.example 构建的 collection"),
                ("ollama", "lyric_vdb_builder 以 .env.local.example 构建的 collection"),
                ("openai", "OpenAI 歌词 collection"),
            ),
            options=OPENAI_COMPATIBLE_PROVIDERS,
            risk="medium",
        ),
    )
    embedding_base_url: str | None = Field(
        default=None,
        validation_alias=AliasChoices("EMBEDDING_BASE_URL"),
        json_schema_extra=ui(
            group="embedding",
            label="Embedding 服务地址",
            widget="url",
            help="如 Ollama 的 http://127.0.0.1:11434/v1。",
            examples=(
                ("http://127.0.0.1:11434/v1", "本机 Ollama"),
                ("https://api.openai.com/v1", "OpenAI"),
                ("http://host.docker.internal:11434/v1", "推荐服务在 Docker 内，Ollama 在宿主机"),
            ),
            fallback="openai_base_url",
        ),
    )
    embedding_api_key: str | None = Field(
        default=None,
        validation_alias=AliasChoices("EMBEDDING_API_KEY"),
        json_schema_extra=ui(
            group="embedding",
            label="Embedding API Key",
            widget="secret",
            help=(
                "Ollama 可填非密钥占位值 ollama。留空时仅在 EMBEDDING_BASE_URL 为空或与 "
                "OPENAI_BASE_URL 相同时回退使用 OPENAI_API_KEY。"
            ),
            examples=(
                ("ollama", "Ollama 的占位值"),
            ),
            secret=True,
            fallback="openai_api_key",
        ),
    )
    embedding_model: str | None = Field(
        default=None,
        validation_alias=AliasChoices("EMBEDDING_MODEL"),
        json_schema_extra=ui(
            group="embedding",
            label="Embedding 模型",
            widget="text",
            help="必须与歌词 collection 构建时使用的模型一致。",
            examples=(
                ("qwen3-embedding:4b", "Ollama，2560 维"),
                ("text-embedding-3-small", "OpenAI，1536 维"),
            ),
            risk="high",
            fallback="openai_embedding_model",
        ),
    )
    embedding_model_version: str = Field(
        default="default",
        validation_alias=AliasChoices(
            "EMBEDDING_MODEL_VERSION",
            "OPENAI_EMBED_MODEL_VERSION",
        ),
        json_schema_extra=ui(
            group="embedding",
            label="Embedding 模型版本",
            widget="text",
            help=(
                "写入 collection metadata 的版本标签，严格校验时参与比对。默认值 default "
                "与现有 collection 都不一致：lyric_vdb_builder 默认写入 local-v1，OpenAI collection 为 "
                "openai-v1。"
            ),
            examples=(
                ("local-v1", "lyric_vdb_builder 默认，qwen3 本地 collection"),
                ("openai-v1", "OpenAI 歌词 collection"),
            ),
            risk="high",
        ),
    )
    embedding_dimensions: int | None = Field(
        default=None,
        ge=1,
        validation_alias=AliasChoices(
            "EMBEDDING_DIMENSIONS",
            "OPENAI_EMBED_DIMENSIONS",
        ),
        json_schema_extra=ui(
            group="embedding",
            label="Embedding 维度",
            widget="number",
            help="必须与歌词 collection 的维度一致，例如 qwen3-embedding:4b 为 2560。",
            examples=(
                (2560, "qwen3-embedding:4b"),
                (1536, "text-embedding-3-small"),
            ),
            step=1,
            risk="high",
        ),
    )
    embedding_timeout_seconds: float = Field(
        default=30.0,
        gt=0,
        validation_alias=AliasChoices("EMBEDDING_TIMEOUT_SECONDS"),
        json_schema_extra=ui(
            group="embedding",
            label="Embedding 超时（秒）",
            widget="number",
            help="单次 /embeddings 请求的超时，检索时和重建索引时都使用。本地模型首次加载较慢，可调大。",
            examples=(
                (120, "本地 Ollama，.env.local.example"),
            ),
            step=1,
            advanced=True,
        ),
    )
    embedding_batch_size: int = Field(
        default=32,
        ge=1,
        le=1024,
        validation_alias=AliasChoices("EMBEDDING_BATCH_SIZE", "EMBED_BATCH_SIZE"),
        json_schema_extra=ui(
            group="embedding",
            label="Embedding 批大小",
            widget="number",
            help=(
                "仅用于离线重建歌词索引（scripts/rebuild_vector_index.py，"
                "可用 --batch-size 覆盖），表示每批读取并向量化的歌词条数；"
                "检索时不使用。本地显存小时调小。"
            ),
            examples=(
                (4, "本地 Ollama，.env.local.example"),
            ),
            step=1,
            advanced=True,
        ),
    )
    embedding_prompt_version: str = Field(
        default="lyrics-v1",
        validation_alias=AliasChoices(
            "EMBEDDING_PROMPT_VERSION",
            "OPENAI_EMBED_PROMPT_VERSION",
        ),
        json_schema_extra=ui(
            group="embedding",
            label="Embedding prompt 版本",
            widget="text",
            help="写入 collection metadata 的 prompt 版本，严格校验时参与比对。",
            examples=(
                ("lyrics-v1", "lyric_vdb_builder 与现有歌词 collection 使用的值"),
            ),
            risk="high",
        ),
    )

    # --- Audio retrieval and fusion -------------------------------------------
    audio_retrieval_enabled: bool = Field(
        default=False,
        validation_alias=AliasChoices("AUDIO_RETRIEVAL_ENABLED"),
        json_schema_extra=ui(
            group="audio",
            label="音频检索（总开关）",
            widget="toggle",
            help=(
                "启用 CLAP 音频向量分支，需先运行 clap_start.bat 启动本地 CLAP 服务。"
                "FUSION_WEIGHT_AUDIO 为 0 时即使开启也不会运行。"
            ),
            risk="medium",
        ),
    )
    audio_embedding_provider: str = Field(
        default="laion-clap",
        validation_alias=AliasChoices("AUDIO_EMBEDDING_PROVIDER"),
        json_schema_extra=ui(
            group="audio",
            label="音频 embedding 提供方",
            widget="text",
            help=(
                "写入并比对音频 collection metadata 的标签，不影响调用方式（CLAP 服务总是按 "
                "OpenAI 兼容接口调用）；严格校验时须与 collection 一致。"
            ),
            examples=(
                ("laion-clap", "audio_vdb_builder 写入的值"),
            ),
            advanced=True,
            depends_on="audio_retrieval_enabled",
        ),
    )
    audio_embedding_base_url: str | None = Field(
        default=None,
        validation_alias=AliasChoices("AUDIO_EMBEDDING_BASE_URL"),
        json_schema_extra=ui(
            group="audio",
            label="CLAP 服务地址",
            widget="url",
            help=(
                "音频检索开启时必填，如 http://127.0.0.1:8091/v1。即 "
                "http://<CLAP_SERVICE_HOST>:<CLAP_SERVICE_PORT>/v1。"
            ),
            examples=(
                ("http://127.0.0.1:8091/v1", "clap_start.bat 的默认端口"),
                ("http://127.0.0.1:8191/v1", "Windows 保留了端口时，上游机器的实际值"),
            ),
            depends_on="audio_retrieval_enabled",
        ),
    )
    audio_embedding_api_key: str | None = Field(
        default=None,
        validation_alias=AliasChoices("AUDIO_EMBEDDING_API_KEY"),
        json_schema_extra=ui(
            group="audio",
            label="CLAP API Key",
            widget="secret",
            help="本地 CLAP 服务通常不需要。设置时须与 CLAP 服务的 CLAP_SERVICE_API_KEY 相同。",
            secret=True,
            depends_on="audio_retrieval_enabled",
        ),
    )
    audio_embedding_model: str = Field(
        default="laion/larger_clap_general",
        validation_alias=AliasChoices("AUDIO_EMBEDDING_MODEL"),
        json_schema_extra=ui(
            group="audio",
            label="CLAP 模型",
            widget="text",
            help=(
                "不要改为 laion/larger_clap_music：其文本塔已坍缩（两两余弦 0.9993），"
                "检索效果低于随机，已在 builder 仓库 M2a spike 中实测。"
            ),
            examples=(
                ("laion/larger_clap_general", "audio_vdb_builder 唯一交付的模型"),
            ),
            risk="high",
            depends_on="audio_retrieval_enabled",
        ),
    )
    audio_embedding_model_version: str = Field(
        default="",
        validation_alias=AliasChoices("AUDIO_EMBEDDING_MODEL_VERSION"),
        json_schema_extra=ui(
            group="audio",
            label="CLAP 模型版本",
            widget="text",
            help=(
                "与音频 collection metadata 比对的版本标签。audio_vdb_builder 写入空字符串，"
                "保持为空即可。"
            ),
            examples=(
                ("", "audio_vdb_builder 写入的值：空字符串"),
            ),
            risk="high",
            advanced=True,
            depends_on="audio_retrieval_enabled",
        ),
    )
    audio_embedding_dimensions: int = Field(
        default=512,
        ge=1,
        validation_alias=AliasChoices("AUDIO_EMBEDDING_DIMENSIONS"),
        json_schema_extra=ui(
            group="audio",
            label="CLAP 向量维度",
            widget="number",
            help=(
                "请求时作为 dimensions 发送，返回的向量长度不符会报错；须与音频 collection "
                "一致。larger_clap_general 为 512。"
            ),
            examples=(
                (512, "audio_vdb_builder 写入的值"),
            ),
            step=1,
            risk="high",
            depends_on="audio_retrieval_enabled",
        ),
    )
    audio_embedding_timeout_seconds: float = Field(
        default=30.0,
        gt=0,
        validation_alias=AliasChoices("AUDIO_EMBEDDING_TIMEOUT_SECONDS"),
        json_schema_extra=ui(
            group="audio",
            label="CLAP 超时（秒）",
            widget="number",
            help="CLAP 冷启动可能需要约 60 秒，首次请求超时时调大。",
            examples=(
                (120, "上游采用的值：首次请求加载 CLAP 模型约 60 秒"),
            ),
            step=1,
            advanced=True,
            depends_on="audio_retrieval_enabled",
        ),
    )
    audio_embedding_prompt_version: str = Field(
        default="v1",
        validation_alias=AliasChoices("AUDIO_PROMPT_VERSION"),
        json_schema_extra=ui(
            group="audio",
            label="音频查询 prompt 版本",
            widget="text",
            help=(
                "写入 collection metadata 与检索快照的版本标签，严格校验时参与比对；"
                "不改变实际的查询文本。须与 audio_vdb_builder 构建时的 AUDIO_PROMPT_VERSION "
                "一致。"
            ),
            examples=(
                ("v1", "audio_vdb_builder 当前的 prompt 版本"),
            ),
            advanced=True,
            depends_on="audio_retrieval_enabled",
        ),
    )
    audio_chroma_collection: str | None = Field(
        default=None,
        validation_alias=AliasChoices("AUDIO_COLLECTION", "AUDIO_CHROMA_COLLECTION"),
        json_schema_extra=ui(
            group="audio",
            label="音频向量 collection",
            widget="text",
            help=(
                "audio_vdb_builder 构建的音频 collection，与歌词 collection 位于同一个 "
                "Chroma。当前的 audio_v1 只在 8001 实例中；lyric_vdb_builder 的 8000 实例（VectorDB_chroma）"
                "中的同名 collection 是旧数据，不要连接。模型、切片或 prompt 版本变化时，构建工具会使用新名称（如 "
                "audio_v2）。"
            ),
            examples=(
                ("audio_v1", "audio_vdb_builder 当前构建，位于 8001 实例"),
            ),
            risk="high",
            depends_on="audio_retrieval_enabled",
        ),
    )
    fusion_weight_lyrics: float = Field(
        default=0.5,
        ge=0.0,
        le=1.0,
        validation_alias=AliasChoices("FUSION_WEIGHT_LYRICS"),
        json_schema_extra=ui(
            group="audio",
            label="融合权重 · 歌词",
            widget="slider",
            help=(
                "与音频权重之和必须为 1，评估工具也按 歌词 = 1 − 音频 的约定使用两者。"
                "为 0 时即纯音频 RAG：按音频相似度排序，歌词检索仍执行，仅作音频无结果时的回退。"
            ),
            examples=(
                (0.7, "偏重歌词"),
                (0.5, "各半"),
                (0.0, "纯音频 RAG"),
            ),
            step=0.05,
            depends_on="audio_retrieval_enabled",
        ),
    )
    fusion_weight_audio: float = Field(
        default=0.5,
        ge=0.0,
        le=1.0,
        validation_alias=AliasChoices("FUSION_WEIGHT_AUDIO"),
        json_schema_extra=ui(
            group="audio",
            label="融合权重 · 音频",
            widget="slider",
            help="为 0 时音频分支不会运行（相当于纯歌词 RAG）；为 1 时为纯音频 RAG。",
            examples=(
                (0.3, "偏重歌词"),
                (0.5, "各半"),
                (1.0, "纯音频 RAG"),
            ),
            step=0.05,
            depends_on="audio_retrieval_enabled",
        ),
    )
    # Split traffic so the audio branch can be measured against a lyrics-only
    # control within the same period, rather than against last month.
    # ``AUDIO_RETRIEVAL_ENABLED`` stays the master switch: off means every
    # request is control. With the master on and this off, every request is
    # treatment -- the same shape as the effect-rerank experiment.
    audio_retrieval_ab_enabled: bool = Field(
        default=False,
        validation_alias=AliasChoices("AUDIO_RETRIEVAL_AB_ENABLED"),
        json_schema_extra=ui(
            group="audio",
            label="音频检索 A/B 分流",
            widget="toggle",
            help=(
                "总开关关闭时全部为 control；总开关开启且本项关闭时全部为 treatment；"
                "两者都开启时按比例分流。分桶按 context_id 确定，与 effect 重排实验相互独立。"
            ),
            risk="medium",
            depends_on="audio_retrieval_enabled",
        ),
    )
    audio_retrieval_ab_treatment_ratio: float = Field(
        default=0.5,
        ge=0.0,
        le=1.0,
        validation_alias=AliasChoices("AUDIO_RETRIEVAL_AB_TREATMENT_RATIO"),
        json_schema_extra=ui(
            group="audio",
            label="音频检索 treatment 比例",
            widget="slider",
            help=(
                "A/B 开启时进入 treatment（使用音频分支）的流量比例："
                "0 全部 control，1 全部 treatment。按 intervention_id、"
                "context_id 或 driver_id 的哈希分桶，同一请求重试时分组不变。"
            ),
            examples=(
                (0.1, "小流量试运行"),
                (0.5, "对半分流"),
            ),
            step=0.05,
            depends_on="audio_retrieval_ab_enabled",
        ),
    )

    # --- Recommendation and personalization rerank ----------------------------
    recommender_max_per_artist: int = Field(
        default=2,
        validation_alias=AliasChoices("RECOMMENDER_MAX_PER_ARTIST"),
        json_schema_extra=ui(
            group="recommender",
            label="每位艺人最多曲目数",
            widget="number",
            help="重排后按排名顺序保留，每位艺人最多保留几首（按第一位艺人判断）。调大会让结果集中在少数艺人。",
            min=1,
            step=1,
        ),
    )
    recommender_reranker_enabled: bool = Field(
        default=True,
        validation_alias=AliasChoices("RECOMMENDER_RERANKER_ENABLED"),
        json_schema_extra=ui(
            group="recommender",
            label="个性化重排",
            widget="toggle",
            help="根据司机的反馈（喜欢、跳过、手动切歌）调整语义检索的排序，并排除持续被否定的艺人。",
        ),
    )
    recommender_reranker_min_feedback_events: int = Field(
        default=20,
        validation_alias=AliasChoices("RECOMMENDER_RERANKER_MIN_FEEDBACK_EVENTS"),
        json_schema_extra=ui(
            group="recommender",
            label="启用重排的最少反馈数",
            widget="number",
            help="司机的 /feedback 反馈少于该数量时，跳过个性化重排与艺人排除，只按语义分数排序。0 表示总是启用。",
            min=0,
            step=1,
            depends_on="recommender_reranker_enabled",
        ),
    )
    recommender_reranker_weight_semantic: float = Field(
        default=0.7,
        validation_alias=AliasChoices("RECOMMENDER_RERANKER_WEIGHT_SEMANTIC"),
        json_schema_extra=ui(
            group="recommender",
            label="重排权重 · 语义",
            widget="slider",
            help=(
                "排序分 = 语义 × 本项 + 曲目信号 × 曲目权重 + 艺人信号 × 艺人权重（再加 effect 与探索项）。"
                "语义分为检索相似度（约 0–1），两个信号经 tanh 落在 −1–1。"
                "只看相对大小，通常让三项之和为 1 便于理解。"
            ),
            min=0.0,
            max=1.0,
            step=0.05,
            depends_on="recommender_reranker_enabled",
        ),
    )
    recommender_reranker_weight_track: float = Field(
        default=0.2,
        validation_alias=AliasChoices("RECOMMENDER_RERANKER_WEIGHT_TRACK"),
        json_schema_extra=ui(
            group="recommender",
            label="重排权重 · 曲目",
            widget="slider",
            help="司机对这首曲目的累计反馈分（见“曲目信号缩放”）在排序分中的权重；0 表示忽略曲目级反馈。",
            min=0.0,
            max=1.0,
            step=0.05,
            depends_on="recommender_reranker_enabled",
        ),
    )
    recommender_reranker_weight_artist: float = Field(
        default=0.1,
        validation_alias=AliasChoices("RECOMMENDER_RERANKER_WEIGHT_ARTIST"),
        json_schema_extra=ui(
            group="recommender",
            label="重排权重 · 艺人",
            widget="slider",
            help="司机对该艺人所有曲目的累计反馈分（见“艺人信号缩放”）在排序分中的权重；0 表示忽略艺人级反馈。",
            min=0.0,
            max=1.0,
            step=0.05,
            depends_on="recommender_reranker_enabled",
        ),
    )
    recommender_reranker_track_signal_scale: float = Field(
        default=8.0,
        validation_alias=AliasChoices("RECOMMENDER_RERANKER_TRACK_SIGNAL_SCALE"),
        json_schema_extra=ui(
            group="recommender",
            label="曲目信号缩放",
            widget="number",
            help=(
                "曲目信号 = tanh(曲目累计分 ÷ 本值)。累计分由事件权重相加："
                "accept +4、manual_change −3、skip −1，"
                "Spotify 同步的收藏 +5 等也计入。值越大，需要越多反馈才饱和。"
                "必须大于 0。"
            ),
            advanced=True,
            depends_on="recommender_reranker_enabled",
        ),
    )
    recommender_reranker_artist_signal_scale: float = Field(
        default=12.0,
        validation_alias=AliasChoices("RECOMMENDER_RERANKER_ARTIST_SIGNAL_SCALE"),
        json_schema_extra=ui(
            group="recommender",
            label="艺人信号缩放",
            widget="number",
            help="艺人信号 = tanh(该艺人所有曲目累计分之和 ÷ 本值)。值越大，需要越多反馈才饱和。必须大于 0。",
            advanced=True,
            depends_on="recommender_reranker_enabled",
        ),
    )
    recommender_artist_exclude_threshold: float = Field(
        default=-6.0,
        validation_alias=AliasChoices("RECOMMENDER_ARTIST_EXCLUDE_THRESHOLD"),
        json_schema_extra=ui(
            group="recommender",
            label="艺人排除阈值",
            widget="number",
            help=(
                "艺人累计反馈分 ≤ 该值且负反馈次数达到下限时，不再推荐该艺人。"
                "默认 −6 约等于两次 manual_change 或六次 skip；"
                "越小越难被排除。"
            ),
            step=0.5,
        ),
    )
    recommender_artist_exclude_min_events: int = Field(
        default=2,
        validation_alias=AliasChoices("RECOMMENDER_ARTIST_EXCLUDE_MIN_EVENTS"),
        json_schema_extra=ui(
            group="recommender",
            label="艺人排除最少负反馈数",
            widget="number",
            help="配合排除阈值：负反馈（权重 < 0 的事件）至少达到该次数才排除艺人。0 表示只看累计分。",
            min=0,
            step=1,
        ),
    )

    # --- Effect scoring (self-improving reranker, Phase 3) -----------------
    # Aggregation of observed playback outcomes. Phase 3 computes these scores
    # and exposes them for inspection; the reranker starts consuming them in
    # Phase 4, hence no weight settings here yet.
    recommender_effect_window_days: int = Field(
        default=30,
        validation_alias=AliasChoices("RECOMMENDER_EFFECT_WINDOW_DAYS"),
        json_schema_extra=ui(
            group="effect_scoring",
            label="观测窗口（天）",
            widget="number",
            help="衰减之上的硬上限：早于该天数的观测权重为 0，不参与聚合。",
            min=1,
            step=1,
        ),
    )
    # Decay is the main mechanism; the window is a hard ceiling on top of it.
    # A hard window alone is frequently empty at low usage.
    recommender_effect_half_life_days: float = Field(
        default=10.0,
        validation_alias=AliasChoices("RECOMMENDER_EFFECT_HALF_LIFE_DAYS"),
        json_schema_extra=ui(
            group="effect_scoring",
            label="衰减半衰期（天）",
            widget="number",
            help=(
                "观测权重 = exp(−天数 × ln2 ÷ 半衰期)，半衰期越短越偏重近期结果。"
                "时间衰减是主要机制，使用量低时单靠硬窗口经常为空。必须大于 0。"
            ),
            step=1,
        ),
    )
    # Shrinks a layer mean toward zero, so a single -2 is not fatal and a
    # frequently played track is not driven to an extreme by sheer count.
    recommender_effect_shrinkage_k: float = Field(
        default=3.0,
        validation_alias=AliasChoices("RECOMMENDER_EFFECT_SHRINKAGE_K"),
        json_schema_extra=ui(
            group="effect_scoring",
            label="收缩系数 k",
            widget="number",
            help=(
                "层均值 = 加权总分 ÷ (证据量 + k)，把均值向 0 收缩："
                "单次 −2 不致命，高频曲目也不会仅因次数被推到极端。越大越保守，"
                "0 不收缩。"
            ),
            advanced=True,
        ),
    )
    recommender_effect_grade_threshold: float = Field(
        default=0.5,
        validation_alias=AliasChoices("RECOMMENDER_EFFECT_GRADE_THRESHOLD"),
        json_schema_extra=ui(
            group="effect_scoring",
            label="评级阈值",
            widget="number",
            help=(
                "朝目标方向的变化量（Fusion 等级，去除基线后）≥ 阈值记为 good（+1），"
                "≤ −阈值记为 bad（−1），其间为 neutral（0）。"
                "调大则更多结果判为 neutral。"
            ),
            step=0.1,
            advanced=True,
        ),
    )
    # Below this many observations in a baseline band, residualisation is
    # skipped and the raw gain is used (cold-start behaviour).
    recommender_effect_residualize_min_n: float = Field(
        default=20.0,
        validation_alias=AliasChoices("RECOMMENDER_EFFECT_RESIDUALIZE_MIN_N"),
        json_schema_extra=ui(
            group="effect_scoring",
            label="残差化最少样本数",
            widget="number",
            help="基线区间内观测少于该值时跳过残差化，直接使用原始增益（冷启动）。",
            advanced=True,
        ),
    )
    recommender_effect_layer_prior_track: float = Field(
        default=1.0,
        validation_alias=AliasChoices("RECOMMENDER_EFFECT_LAYER_PRIOR_TRACK"),
        json_schema_extra=ui(
            group="effect_scoring",
            label="层先验 · 曲目",
            widget="number",
            help=(
                "effect 分数是曲目、艺人、流派三层的加权平均，每层贡献 = 可信度 × 先验。"
                "只看三个先验的比例，不要求和为 1；0 表示忽略该层。"
            ),
            step=0.1,
            advanced=True,
        ),
    )
    recommender_effect_layer_prior_artist: float = Field(
        default=0.6,
        validation_alias=AliasChoices("RECOMMENDER_EFFECT_LAYER_PRIOR_ARTIST"),
        json_schema_extra=ui(
            group="effect_scoring",
            label="层先验 · 艺人",
            widget="number",
            help="艺人层的先验权重，见“层先验 · 曲目”。",
            step=0.1,
            advanced=True,
        ),
    )
    recommender_effect_layer_prior_genre: float = Field(
        default=0.3,
        validation_alias=AliasChoices("RECOMMENDER_EFFECT_LAYER_PRIOR_GENRE"),
        json_schema_extra=ui(
            group="effect_scoring",
            label="层先验 · 流派",
            widget="number",
            help="流派层的先验权重，见“层先验 · 曲目”。",
            step=0.1,
            advanced=True,
        ),
    )
    # Credibility half-point: a layer reaches 50% weight at this much evidence.
    recommender_effect_layer_credibility_k: float = Field(
        default=4.0,
        validation_alias=AliasChoices("RECOMMENDER_EFFECT_LAYER_CREDIBILITY_K"),
        json_schema_extra=ui(
            group="effect_scoring",
            label="层可信度半点",
            widget="number",
            help="可信度 = 证据量 ÷ (证据量 + k)：某层证据量达到 k 时获得 50% 权重。越大，稀疏的层越不被信任。",
            advanced=True,
        ),
    )
    # How much personal evidence is needed before it outweighs the global prior.
    recommender_effect_personal_k: float = Field(
        default=5.0,
        validation_alias=AliasChoices("RECOMMENDER_EFFECT_PERSONAL_K"),
        json_schema_extra=ui(
            group="effect_scoring",
            label="个人证据半点",
            widget="number",
            help="个人占比 = 个人证据 ÷ (个人证据 + k)，其余使用全体司机的均值。越大越依赖全局数据。",
            advanced=True,
        ),
    )
    # UCB exploration constant. Without it, a negatively scored track can never
    # come back and unheard tracks never surface.
    recommender_explore_c: float = Field(
        default=1.0,
        validation_alias=AliasChoices("RECOMMENDER_EXPLORE_C"),
        json_schema_extra=ui(
            group="effect_scoring",
            label="UCB 探索常数",
            widget="number",
            help=(
                "探索加分 = c × √(ln(1 + 总证据) ÷ (1 + 该曲目证据))，"
                "证据越少加分越多。没有它，得分为负的曲目永远无法回归，未听过的曲目也无法浮现。"
                "0 关闭探索加分。"
            ),
            step=0.1,
        ),
    )

    # --- Effect reranking (self-improving reranker, Phase 4) --------------
    # The first stage that actually changes recommendations. Default off, and
    # the weights below are the design document's starting values rather than
    # tuned ones -- they cannot be tuned until observed outcomes exist.
    recommender_effect_rerank_enabled: bool = Field(
        default=False,
        validation_alias=AliasChoices("RECOMMENDER_EFFECT_RERANK_ENABLED"),
        json_schema_extra=ui(
            group="effect_rerank",
            label="Effect 重排（总开关）",
            widget="toggle",
            help="第一个真正改变推荐结果的阶段。下面的权重是设计初始值，尚未经观测数据调优。",
            risk="medium",
        ),
    )
    recommender_effect_weight: float = Field(
        default=0.35,
        validation_alias=AliasChoices("RECOMMENDER_EFFECT_WEIGHT"),
        json_schema_extra=ui(
            group="effect_rerank",
            label="Effect 权重",
            widget="slider",
            help=(
                "排序分中 effect 项 = 本值 × tanh(effect 均值 ÷ 缩放)，"
                "effect 均值约在 −2 到 +1 之间。0 等于不使用 effect 分数。"
            ),
            min=0.0,
            max=1.0,
            step=0.05,
            depends_on="recommender_effect_rerank_enabled",
        ),
    )
    recommender_effect_scale: float = Field(
        default=1.0,
        validation_alias=AliasChoices("RECOMMENDER_EFFECT_SCALE"),
        json_schema_extra=ui(
            group="effect_rerank",
            label="Effect 分数缩放",
            widget="number",
            help="effect 均值在进入排序前除以该值；越大，effect 项越接近线性且越小。必须大于 0。",
            step=0.1,
            advanced=True,
            depends_on="recommender_effect_rerank_enabled",
        ),
    )
    recommender_explore_weight: float = Field(
        default=0.15,
        validation_alias=AliasChoices("RECOMMENDER_EXPLORE_WEIGHT"),
        json_schema_extra=ui(
            group="effect_rerank",
            label="探索权重",
            widget="slider",
            help="探索加分（见“Effect 打分”中的 UCB 探索常数）在排序分中的权重；0 关闭探索。",
            min=0.0,
            max=1.0,
            step=0.05,
            depends_on="recommender_effect_rerank_enabled",
        ),
    )
    # Split traffic so the effect term can be measured against a control.
    # Bucketing is deterministic on context_id, not random: a retried /decide
    # must land in the same arm, and the assignment has to be reproducible.
    recommender_effect_ab_enabled: bool = Field(
        default=False,
        validation_alias=AliasChoices("RECOMMENDER_EFFECT_AB_ENABLED"),
        json_schema_extra=ui(
            group="effect_rerank",
            label="Effect 重排 A/B 分流",
            widget="toggle",
            help="分桶按 context_id 确定，重试的 /decide 会落在同一组。",
            risk="medium",
            depends_on="recommender_effect_rerank_enabled",
        ),
    )
    recommender_effect_ab_treatment_ratio: float = Field(
        default=0.5,
        ge=0.0,
        le=1.0,
        validation_alias=AliasChoices("RECOMMENDER_EFFECT_AB_TREATMENT_RATIO"),
        json_schema_extra=ui(
            group="effect_rerank",
            label="Effect 重排 treatment 比例",
            widget="slider",
            help=(
                "A/B 开启时进入 treatment（使用 effect 重排）的流量比例："
                "0 全部 control，1 全部 treatment。"
            ),
            examples=(
                (0.1, "小流量试运行"),
                (0.5, "对半分流"),
            ),
            step=0.05,
            depends_on="recommender_effect_ab_enabled",
        ),
    )

    # --- Intervention context (continuous intervention loop, Phase C) -----
    # Every knob here is inert unless the request carries an
    # ``intervention_context``. The non-intervention path must not move.
    recommender_intervention_repeat_penalty_weight: float = Field(
        default=0.35,
        validation_alias=AliasChoices("RECOMMENDER_INTERVENTION_REPEAT_PENALTY_WEIGHT"),
        json_schema_extra=ui(
            group="intervention",
            label="重复尝试惩罚权重",
            widget="slider",
            help=(
                "惩罚与本次干预中已无效（plateau 或 worsening）的尝试同艺人或同流派的候选："
                "同艺人扣满本值，同流派按重叠比例 × 流派惩罚比例扣分。0 关闭。"
            ),
            min=0.0,
            max=1.0,
            step=0.05,
        ),
    )
    # A candidate sharing genres with an attempt that went nowhere is a weaker
    # signal than one by the same artist, so it is penalised at a fraction.
    recommender_intervention_genre_penalty_ratio: float = Field(
        default=0.5,
        validation_alias=AliasChoices("RECOMMENDER_INTERVENTION_GENRE_PENALTY_RATIO"),
        json_schema_extra=ui(
            group="intervention",
            label="流派惩罚比例",
            widget="slider",
            help="与无效尝试同流派的信号弱于同艺人，按该比例惩罚。",
            min=0.0,
            max=1.0,
            step=0.05,
        ),
    )
    # Distance to the goal band, in Fusion levels, past which the ordering
    # stops gambling. Section 8: "clearly worsening -> a lower-risk candidate".
    recommender_intervention_conservative_distance: float = Field(
        default=1.5,
        validation_alias=AliasChoices("RECOMMENDER_INTERVENTION_CONSERVATIVE_DISTANCE"),
        json_schema_extra=ui(
            group="intervention",
            label="保守模式距离",
            widget="number",
            help="与目标区间的距离（Fusion 等级）超过该值时，排序转为低风险候选。",
            step=0.1,
        ),
    )
    # What survives of the exploration bonus past that distance. The bonus is
    # the only deliberate variance in the blend, so damping it is the whole of
    # "lower risk" that the current signals can express.
    recommender_intervention_conservative_explore_factor: float = Field(
        default=0.0,
        validation_alias=AliasChoices(
            "RECOMMENDER_INTERVENTION_CONSERVATIVE_EXPLORE_FACTOR"
        ),
        json_schema_extra=ui(
            group="intervention",
            label="保守模式探索保留比例",
            widget="slider",
            help="超过保守距离后探索加分保留的比例，0 表示完全关闭探索。",
            min=0.0,
            max=1.0,
            step=0.05,
        ),
    )
    # Diversity inside one intervention (C6). Three attempts that are all the
    # same artist are not a change of track in any sense the driver notices.
    recommender_intervention_max_per_artist: int = Field(
        default=1,
        validation_alias=AliasChoices("RECOMMENDER_INTERVENTION_MAX_PER_ARTIST"),
        json_schema_extra=ui(
            group="intervention",
            label="单次干预每位艺人最多曲目数",
            widget="number",
            help="单次干预内每位艺人最多几首，且不超过“每位艺人最多曲目数”。结果不足时回退到普通上限。",
            min=1,
            step=1,
        ),
    )
    recommender_intervention_max_per_genre: int = Field(
        default=2,
        validation_alias=AliasChoices("RECOMMENDER_INTERVENTION_MAX_PER_GENRE"),
        json_schema_extra=ui(
            group="intervention",
            label="单次干预每个流派最多曲目数",
            widget="number",
            help="单次干预内每个流派最多几首；曲目的所有流派都已达上限才剔除，无流派信息的曲目不受限。结果不足时取消流派上限。",
            min=1,
            step=1,
        ),
    )

    # --- Observability --------------------------------------------------------
    # Retrieval provenance. On by default: without these rows an effect outcome
    # cannot be attributed to the retrieval configuration behind it, which is
    # the prerequisite for judging the audio branch at all. The switch exists
    # so it can be turned off if it ever costs latency, not as an opt-in.
    retrieval_snapshot_enabled: bool = Field(
        default=True,
        validation_alias=AliasChoices("RETRIEVAL_SNAPSHOT_ENABLED"),
        json_schema_extra=ui(
            group="observability",
            label="记录检索快照",
            widget="toggle",
            help=(
                "每个返回候选写一行检索归因数据。关闭后 effect 结果无法归因到检索配置，"
                "音频分支也就无法评估；仅在确认有延迟代价时关闭。"
            ),
            risk="medium",
        ),
    )

    # --- Spotify ------------------------------------------------------------------
    spotify_base_url: str = Field(
        default="https://api.spotify.com/v1",
        validation_alias=AliasChoices("SPOTIFY_BASE_URL"),
        json_schema_extra=ui(
            group="spotify",
            label="Spotify API 地址",
            widget="url",
            help="Spotify Web API 地址，一般不需要修改。",
            advanced=True,
        ),
    )
    spotify_accounts_base_url: str = Field(
        default="https://accounts.spotify.com",
        validation_alias=AliasChoices("SPOTIFY_ACCOUNTS_BASE_URL"),
        json_schema_extra=ui(
            group="spotify",
            label="Spotify 账户服务地址",
            widget="url",
            help="Spotify OAuth 授权与 token 地址，一般不需要修改。",
            advanced=True,
        ),
    )
    spotify_token: str | None = Field(
        default=None,
        validation_alias=AliasChoices("SPOTIFY_TOKEN"),
        json_schema_extra=ui(
            group="spotify",
            label="静态 access token",
            widget="secret",
            help=(
                "兜底 token：司机没有可用的 OAuth token 时才使用。"
                "Spotify access token 约 1 小时过期，"
                "只适合临时测试；没有任何 token 时曲目搜索返回模拟数据。"
            ),
            secret=True,
        ),
    )
    spotify_client_id: str | None = Field(
        default=None,
        validation_alias=AliasChoices("SPOTIFY_CLIENT_ID"),
        json_schema_extra=ui(
            group="spotify",
            label="Client ID",
            widget="text",
            help="Spotify Developer Dashboard 中应用的 Client ID，OAuth 登录必填。",
        ),
    )
    spotify_client_secret: str | None = Field(
        default=None,
        validation_alias=AliasChoices("SPOTIFY_CLIENT_SECRET"),
        json_schema_extra=ui(
            group="spotify",
            label="Client Secret",
            widget="secret",
            help="与 Client ID 配对的密钥，OAuth 换取和刷新 token 时使用，必填。",
            secret=True,
        ),
    )
    spotify_redirect_uri: str = Field(
        default="http://127.0.0.1:18090/v1/spotify/callback",
        validation_alias=AliasChoices("SPOTIFY_REDIRECT_URI"),
        json_schema_extra=ui(
            group="spotify",
            label="OAuth 回调地址",
            widget="url",
            help="必须与 Spotify 应用后台登记的地址及推荐服务端口一致。",
            risk="medium",
        ),
    )
    spotify_scope: str = Field(
        default=(
        "streaming user-read-playback-state user-modify-playback-state "
        "user-read-recently-played user-library-read playlist-read-private "
        "playlist-read-collaborative user-top-read"
        ),
        validation_alias=AliasChoices("SPOTIFY_SCOPE", "SPOTIFY_SCOPES"),
        json_schema_extra=ui(
            group="spotify",
            label="OAuth scope",
            widget="textarea",
            help="以空格分隔，原样作为授权请求的 scope。新增的权限需要司机重新授权才会生效。",
            advanced=True,
        ),
    )
    spotify_market: str = Field(
        default="JP",
        validation_alias=AliasChoices("SPOTIFY_MARKET"),
        json_schema_extra=ui(
            group="spotify",
            label="市场",
            widget="text",
            help="查询曲目详情时的 market 参数，ISO 3166-1 国家代码；留空按 JP。",
            examples=(
                ("JP", "日本"),
                ("US", "美国"),
            ),
        ),
    )

    # --- External data sources ----------------------------------------------------
    lrclib_base_url: str = Field(
        default="https://lrclib.net/api",
        validation_alias=AliasChoices("LRCLIB_BASE_URL"),
        json_schema_extra=ui(
            group="external",
            label="LRCLIB 地址",
            widget="url",
            help="歌词及其语言的来源，无需 key。",
            advanced=True,
        ),
    )

    # --- Legacy OpenAI settings ------------------------------------------------
    # Kept as fallbacks for LLM_* / EMBEDDING_*; see the effective_* properties.
    openai_api_key: str | None = Field(
        default=None,
        validation_alias=AliasChoices("OPENAI_API_KEY"),
        json_schema_extra=ui(
            group="openai_legacy",
            label="OpenAI API Key",
            widget="secret",
            help=(
                "LLM_API_KEY / EMBEDDING_API_KEY 为空，且对应的 BASE_URL 为空或与 "
                "OPENAI_BASE_URL 相同时使用；不会发送到其他地址。"
            ),
            secret=True,
        ),
    )
    openai_base_url: str = Field(
        default="https://api.openai.com/v1",
        validation_alias=AliasChoices("OPENAI_BASE_URL"),
        json_schema_extra=ui(
            group="openai_legacy",
            label="OpenAI 地址",
            widget="url",
            help="LLM_BASE_URL / EMBEDDING_BASE_URL 为空时使用。",
        ),
    )
    openai_embedding_model: str = Field(
        default="text-embedding-3-small",
        validation_alias=AliasChoices("OPENAI_EMBEDDING_MODEL", "OPENAI_EMBED_MODEL"),
        json_schema_extra=ui(
            group="openai_legacy",
            label="OpenAI embedding 模型",
            widget="text",
            help="EMBEDDING_MODEL 为空时使用。",
            examples=(
                ("text-embedding-3-small", "1536 维"),
                ("text-embedding-3-large", "3072 维"),
            ),
            risk="high",
        ),
    )
    openai_rag_query_enabled: bool = Field(
        default=True,
        validation_alias=AliasChoices("OPENAI_RAG_QUERY_ENABLED"),
        json_schema_extra=ui(
            group="openai_legacy",
            label="启用查询改写（旧）",
            widget="toggle",
            help="LLM_ENABLED 未设置时使用。",
        ),
    )
    openai_rag_query_model: str = Field(
        default="gpt-4.1",
        validation_alias=AliasChoices("OPENAI_RAG_QUERY_MODEL"),
        json_schema_extra=ui(
            group="openai_legacy",
            label="查询改写模型（旧）",
            widget="text",
            help="LLM_MODEL 为空时使用。",
        ),
    )
    openai_rag_query_temperature: float = Field(
        default=0.3,
        validation_alias=AliasChoices("OPENAI_RAG_QUERY_TEMPERATURE"),
        json_schema_extra=ui(
            group="openai_legacy",
            label="查询改写 temperature（旧）",
            widget="slider",
            help="LLM_TEMPERATURE 未设置时使用。",
            min=0.0,
            max=2.0,
            step=0.05,
        ),
    )

    @property
    def effective_llm_enabled(self) -> bool:
        return self.openai_rag_query_enabled if self.llm_enabled is None else self.llm_enabled

    @property
    def effective_llm_base_url(self) -> str:
        return self.llm_base_url or self.openai_base_url

    def _openai_key_applies(self, base_url: str | None) -> bool:
        # OPENAI_API_KEY only goes to the endpoint it was issued for: when the
        # LLM_/EMBEDDING_ base URL is unset (so OPENAI_BASE_URL is used) or is
        # that same URL. A local or third-party server never receives it.
        if not base_url:
            return True
        return base_url.rstrip("/") == self.openai_base_url.rstrip("/")

    @property
    def effective_llm_api_key(self) -> str | None:
        if self.llm_api_key:
            return self.llm_api_key
        return self.openai_api_key if self._openai_key_applies(self.llm_base_url) else None

    @property
    def effective_llm_model(self) -> str:
        return self.llm_model or self.openai_rag_query_model

    @property
    def effective_llm_temperature(self) -> float:
        if self.llm_temperature is None:
            return self.openai_rag_query_temperature
        return self.llm_temperature

    @property
    def effective_embedding_base_url(self) -> str:
        return self.embedding_base_url or self.openai_base_url

    @property
    def effective_embedding_api_key(self) -> str | None:
        if self.embedding_api_key:
            return self.embedding_api_key
        return (
            self.openai_api_key if self._openai_key_applies(self.embedding_base_url) else None
        )

    @property
    def effective_embedding_model(self) -> str:
        return self.embedding_model or self.openai_embedding_model


@lru_cache
def get_settings() -> RecommenderCoreSettings:
    return RecommenderCoreSettings()


def get_project_root() -> Path:
    return _PROJECT_ROOT
