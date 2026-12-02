"""Japanese and English text for the settings groups and fields.

Chinese is the source language: it is the ``ui(...)`` metadata on each field
in ``settings.py``, which ``.env.example`` is also generated from. This module
only overlays the other languages for the settings GUI; ``tests`` check that it
covers every group and field, with one note per example value.
"""

from __future__ import annotations

# group key -> language -> (label, description)
GROUPS: dict[str, dict[str, tuple[str, str]]] = {
    "connection": {
        "ja": ("基本接続", "PostgreSQL と Chroma への接続"),
        "en": ("Connections", "PostgreSQL and Chroma"),
    },
    "llm": {
        "ja": ("LLM（クエリ書き換え）", "検索クエリの書き換えに使うチャットモデル"),
        "en": ("LLM (query rewriting)", "Chat model that rewrites retrieval queries"),
    },
    "embedding": {
        "ja": ("歌詞ベクトル", "歌詞の意味検索に使うテキスト embedding"),
        "en": ("Lyrics vectors", "Text embedding for semantic lyrics retrieval"),
    },
    "audio": {
        "ja": ("音声検索と融合", "CLAP 音声ベクトル分岐、融合の重みと A/B"),
        "en": ("Audio retrieval and fusion", "CLAP audio vector branch, fusion weights and A/B"),
    },
    "recommender": {
        "ja": ("推薦と個人化再ランキング", "候補の多様性とフィードバックに基づく再ランキング"),
        "en": (
            "Recommendation and personalized reranking",
            "Candidate diversity and feedback-based reranking",
        ),
    },
    "effect_scoring": {
        "ja": (
            "Effect スコアリング",
            (
                "再生効果の観測値の集計方法。Effect 再ランキングが有効で、"
                "リクエストが treatment に入った場合のみ計算します"
            ),
        ),
        "en": (
            "Effect scoring",
            (
                "How playback effect observations are aggregated; computed only when effect "
                "reranking is on and the request is in treatment"
            ),
        ),
    },
    "effect_rerank": {
        "ja": ("Effect 再ランキングと実験", "effect スコアをランキングに使う設定と、その A/B"),
        "en": ("Effect reranking and experiments", "Using effect scores for ranking, and its A/B"),
    },
    "intervention": {
        "ja": ("介入コンテキスト", "リクエストに intervention_context がある場合のみ有効です"),
        "en": (
            "Intervention context",
            "Applies only when the request carries intervention_context",
        ),
    },
    "observability": {
        "ja": ("可観測性", "検索の帰属データの記録"),
        "en": ("Observability", "Recording of retrieval attribution data"),
    },
    "spotify": {
        "ja": ("Spotify", "Spotify Web API と OAuth"),
        "en": ("Spotify", "Spotify Web API and OAuth"),
    },
    "external": {
        "ja": ("外部データソース", "歌詞などのサードパーティデータソース"),
        "en": ("External data sources", "Third-party data sources such as lyrics"),
    },
    "openai_legacy": {
        "ja": (
            "OpenAI（旧設定）",
            "旧 OPENAI_* 設定。LLM_* / EMBEDDING_* のフォールバックとしてのみ使います",
        ),
        "en": (
            "OpenAI (legacy)",
            "Legacy OPENAI_* settings, used only as a fallback for LLM_* / EMBEDDING_*",
        ),
    },
}

# field name -> language -> (label, help, notes for the examples in order)
FIELDS: dict[str, dict[str, tuple[str, str, tuple[str, ...]]]] = {
    "database_url": {
        "ja": (
            "データベース接続文字列",
            (
                "SQLAlchemy asyncpg の接続文字列。推薦サービスを Docker 内で実行する場合は、"
                "ホスト名を postgres に変更します。"
            ),
            ("ローカル実行で、Docker が 5431 番ポートで公開する PostgreSQL に接続",),
        ),
        "en": (
            "Database URL",
            (
                "SQLAlchemy asyncpg connection string. When the recommender service runs inside "
                "Docker, change the host name to postgres."
            ),
            ("Running locally, connecting to the PostgreSQL that Docker publishes on port 5431",),
        ),
    },
    "chroma_host": {
        "ja": (
            "Chroma ホスト",
            (
                "設定すると HTTP で Chroma に接続します。空欄の場合は CHROMA_PERSIST_PATH "
                "のローカル永続化ディレクトリを使います。"
            ),
            (
                "ローカルの Docker が公開する Chroma、両ビルドツールの既定",
                "推薦サービスも Docker ネットワーク内",
            ),
        ),
        "en": (
            "Chroma host",
            (
                "When set, connects to Chroma over HTTP; when empty, uses the local persistent "
                "directory at CHROMA_PERSIST_PATH."
            ),
            (
                "Chroma published by local Docker, both builders' default",
                "Recommender service also on the Docker network",
            ),
        ),
    },
    "chroma_port": {
        "ja": (
            "Chroma ポート",
            (
                "CHROMA_HOST を設定した場合のみ使います。空欄の場合は 8000 です。"
                "ローカルと OpenAI の歌詞ベクトルは lyric_vdb_builder の別々の Chroma インスタンスにあるため、"
                "選んだ embedding モデルに対応するポートを指定してください。"
                "歌詞と音声のコレクションは同じ Chroma インスタンスにある必要があります。"
                "audio_v1 は audio_vdb_builder が 8001 のインスタンスにだけ書き込むため、"
                "音声検索を使うときは 8001 に接続してください。"
            ),
            (
                "lyric_vdb_builder の VectorDB_chroma_local（docker-compose.chroma.local.yml）、"
                "ローカル qwen3 の歌詞コレクション",
                "lyric_vdb_builder の VectorDB_chroma（docker-compose.chroma.yml）、OpenAI の歌詞コレクション、"
                "audio_v1 は含まない",
                "audio_vdb_builder の cosine Chroma、audio_v1 と OpenAI の歌詞コレクション",
                "Windows が 8000 付近のポートを予約している場合、上流マシンでの 8001 インスタンスの実際のポート",
            ),
        ),
        "en": (
            "Chroma port",
            (
                "Used only when CHROMA_HOST is set; defaults to 8000 when empty. The local and "
                "OpenAI lyrics vectors live on separate lyric_vdb_builder Chroma instances, so use the port "
                "that matches the chosen embedding model. The lyrics and audio collections must "
                "live on the same Chroma instance: audio_v1 is written only to "
                "audio_vdb_builder's 8001 instance, so connect to 8001 when using audio "
                "retrieval."
            ),
            (
                "lyric_vdb_builder's VectorDB_chroma_local (docker-compose.chroma.local.yml), local qwen3 "
                "lyrics collection",
                "lyric_vdb_builder's VectorDB_chroma (docker-compose.chroma.yml), OpenAI lyrics collection, "
                "no audio_v1",
                "audio_vdb_builder's cosine Chroma, audio_v1 and the OpenAI lyrics collection",
                "When Windows reserves the ports around 8000, the 8001 instance's actual port on "
                "the upstream machine",
            ),
        ),
    },
    "chroma_collection": {
        "ja": (
            "歌詞ベクトルのコレクション",
            (
                "歌詞の意味検索に使うコレクション。厳密検証が有効な場合、"
                "そのメタデータのモデル、バージョン、"
                "次元が「歌詞ベクトル」グループの設定と一致している必要があります。旧い "
                "music_lyrics_chunks は使わないでください。L2 距離でメタデータがなく、"
                "厳密検証では拒否されます。"
            ),
            (
                "lyric_vdb_builder の既定：qwen3-embedding:4b、2560 次元、8100 のインスタンス",
                "OpenAI text-embedding-3-small、1536 次元、8001 のインスタンス（audio_v1 と同じ）"
                "または lyric_vdb_builder の 8000 のインスタンス（歌詞のみ）",
            ),
        ),
        "en": (
            "Lyrics vector collection",
            (
                "Collection used for semantic lyrics retrieval. With strict validation on, its "
                "metadata must match the model, version and dimensions in the “Lyrics vectors” "
                "group.Do not use the old music_lyrics_chunks: it uses L2 distance and has no "
                "metadata, so strict validation rejects it."
            ),
            (
                "lyric_vdb_builder's default: qwen3-embedding:4b, 2560 dimensions, on the 8100 instance",
                "OpenAI text-embedding-3-small, 1536 dimensions, on the 8001 instance (same as "
                "audio_v1) or lyric_vdb_builder's 8000 instance (lyrics only)",
            ),
        ),
    },
    "chroma_collection_name": {
        "ja": (
            "歌詞ベクトルのコレクション（旧フィールド）",
            "CHROMA_COLLECTION が空の場合のみ使います。両方とも空の場合は track_features_v1 です。",
            (),
        ),
        "en": (
            "Lyrics vector collection (legacy field)",
            (
                "Used only when CHROMA_COLLECTION is empty; when both are empty, track_features_v1 "
                "is used."
            ),
            (),
        ),
    },
    "chroma_namespace": {
        "ja": (
            "ベクトル namespace",
            (
                "空でない場合、メタデータの vector_namespace "
                "がこの値と等しいベクトルだけを検索し、書き込み時にも同じ印を付けます。"
                "空欄の場合はフィルタしません。厳密検証が無効で、namespace "
                "付きの検索で結果がない場合は、フィルタを外して再検索します。"
                "歌詞と音声のコレクションで共用します。構築時の CHROMA_NAMESPACE "
                "と一致させてください（namespace はベクトル ID にも含まれます）。lyric_vdb_builder と "
                "audio_vdb_builder が構築した既存データはどちらも default です。"
            ),
            ("lyric_vdb_builder と audio_vdb_builder が構築したデータの値",),
        ),
        "en": (
            "Vector namespace",
            (
                "When set, only vectors whose metadata vector_namespace equals this value are "
                "retrieved, and writes are tagged with it; when empty, nothing is filtered. If "
                "strict validation is off and a namespaced query finds nothing, it is retried "
                "without the filter. Shared by the lyrics and audio collections.Must match the "
                "CHROMA_NAMESPACE used to build (the namespace is also part of the vector id): "
                "the data built by lyric_vdb_builder and audio_vdb_builder both use default."
            ),
            ("Used by the data lyric_vdb_builder and audio_vdb_builder built",),
        ),
    },
    "chroma_persist_path": {
        "ja": (
            "ローカル永続化ディレクトリ",
            (
                "CHROMA_HOST が空の場合に使うローカルの Chroma ディレクトリ。lyric_vdb_builder と "
                "audio_vdb_builder は HTTP の Chroma にだけ書き込むため、"
                "ここにはそれらが構築したコレクションはありません。"
            ),
            (),
        ),
        "en": (
            "Local persistent directory",
            (
                "Local Chroma directory used when CHROMA_HOST is empty.lyric_vdb_builder and "
                "audio_vdb_builder only write to an HTTP Chroma, so none of their "
                "collections are here."
            ),
            (),
        ),
    },
    "vector_collection_strict_validation": {
        "ja": (
            "コレクションのメタデータを厳密検証",
            (
                "有効にすると、コレクションのモデル、バージョン、次元が設定と一致しない場合、"
                "その経路の検索を無効にして ERROR を記録し、誤ったベクトル空間での検索を防ぎます。"
                "サンプル設定ではすべて有効です。"
            ),
            (),
        ),
        "en": (
            "Strictly validate collection metadata",
            (
                "When on, a collection whose model, version or dimensions don't match the config "
                "has its retrieval path disabled and an ERROR logged, so the wrong vector space is "
                "never searched. All example configs turn this on."
            ),
            (),
        ),
    },
    "llm_enabled": {
        "ja": (
            "LLM クエリ書き換えを有効化",
            (
                "有効にすると、まず LLM で運転と感情のコンテキストを一段落のシーン描写に書き換え、"
                "それを使って歌詞を検索します。"
                "無効の場合は構造化されたコンテキストのテキストで直接検索します。"
                "未設定の場合は OPENAI_RAG_QUERY_ENABLED を引き継ぎます。"
            ),
            (),
        ),
        "en": (
            "Enable LLM query rewriting",
            (
                "When on, the LLM first rewrites the driving and emotion context into a "
                "one-paragraph scene description, which is then used to search lyrics; when off, "
                "the structured context text is searched directly. If unset, "
                "OPENAI_RAG_QUERY_ENABLED is used."
            ),
            (),
        ),
    },
    "llm_provider": {
        "ja": (
            "LLM プロバイダー",
            (
                "3 つの値はいずれも OpenAI 互換 API で呼び出します。"
                "llama.cpp は openai_compatible、Ollama は ollama、"
                "OpenAI 公式は openai を使います。"
            ),
            (),
        ),
        "en": (
            "LLM provider",
            (
                "All three values call an OpenAI-compatible API: use openai_compatible for "
                "llama.cpp, ollama for Ollama, and openai for OpenAI itself."
            ),
            (),
        ),
    },
    "llm_base_url": {
        "ja": (
            "LLM サービス URL",
            "OpenAI 互換 API の URL。例：llama.cpp の http://127.0.0.1:8080/v1。",
            (
                "ローカルの llama.cpp",
                "ローカルの Ollama",
                "OpenAI",
                "推薦サービスは Docker 内、llama.cpp はホストマシン上",
            ),
        ),
        "en": (
            "LLM service URL",
            "OpenAI-compatible API URL, e.g. http://127.0.0.1:8080/v1 for llama.cpp.",
            (
                "Local llama.cpp",
                "Local Ollama",
                "OpenAI",
                "Recommender service in Docker, llama.cpp on the host",
            ),
        ),
    },
    "llm_api_key": {
        "ja": (
            "LLM API Key",
            (
                "ローカルの llama.cpp に key は不要で、秘密ではないプレースホルダー値（例："
                "not-needed）を入力できます。空欄の場合、LLM_BASE_URL が空か OPENAI_BASE_URL と"
                "同じときに限り OPENAI_API_KEY にフォールバックします。"
            ),
            ("ローカルの llama.cpp 用のプレースホルダー", "Ollama 用のプレースホルダー"),
        ),
        "en": (
            "LLM API key",
            (
                "Local llama.cpp needs no key; a non-secret placeholder (e.g. not-needed) works. "
                "When empty, OPENAI_API_KEY is used only if LLM_BASE_URL is empty or equals "
                "OPENAI_BASE_URL."
            ),
            ("Placeholder for local llama.cpp", "Placeholder for Ollama"),
        ),
    },
    "llm_model": {
        "ja": (
            "LLM モデル",
            "llama.cpp を使う場合は llama-server の --alias と一致させる必要があります。",
            ("llama.cpp、--alias と一致させること", "Ollama", "OpenAI"),
        ),
        "en": (
            "LLM model",
            "With llama.cpp, must match llama-server's --alias.",
            ("llama.cpp, must match --alias", "Ollama", "OpenAI"),
        ),
    },
    "llm_temperature": {
        "ja": (
            "LLM temperature",
            (
                "書き換えのランダム性です。0 でほぼ決定的になり、大きいほど多様になります。"
                "クエリ書き換えには 0.1–0.3 を推奨します。"
                "未設定の場合は OPENAI_RAG_QUERY_TEMPERATURE を引き継ぎます。"
            ),
            ("サンプル設定",),
        ),
        "en": (
            "LLM temperature",
            (
                "How random the rewrite is: 0 is nearly deterministic, higher is more varied; "
                "0.1–0.3 is recommended for query rewriting. If unset, "
                "OPENAI_RAG_QUERY_TEMPERATURE is used."
            ),
            ("Example config",),
        ),
    },
    "llm_timeout_seconds": {
        "ja": (
            "LLM タイムアウト（秒）",
            (
                "1 回の書き換えリクエストのタイムアウト。"
                "初回リクエストでのモデルのウォームアップがこの値を超える場合は大きくします。"
            ),
            ("サンプル設定",),
        ),
        "en": (
            "LLM timeout (s)",
            (
                "Timeout for a single rewrite request. Raise it if model warm-up on the first "
                "request takes longer than this."
            ),
            ("Example config",),
        ),
    },
    "llm_max_output_tokens": {
        "ja": (
            "LLM 最大出力トークン数",
            (
                "書き換え結果の長さの上限。小さすぎるとシーン描写が途中で切れます。"
                "200 あれば一段落の描写に十分です。"
            ),
            (),
        ),
        "en": (
            "LLM max output tokens",
            (
                "Length limit for the rewrite; too small truncates the scene description. 200 is "
                "enough for one paragraph."
            ),
            (),
        ),
    },
    "embedding_provider": {
        "ja": (
            "Embedding プロバイダー",
            (
                "3 つの値はいずれも OpenAI 互換 API で呼び出します。Ollama は "
                "openai_compatible または ollama、OpenAI 公式は openai を使います。"
                "この値はコレクションのメタデータに書き込まれ、"
                "厳密検証では構築時の値と完全に一致している必要があります。lyric_vdb_builder は自身の "
                ".env の EMBEDDING_PROVIDER を書き込み（.env.local.example では ollama、"
                ".env.example では openai_compatible）、OpenAI のコレクションは openai です。"
            ),
            (
                "lyric_vdb_builder の .env.example で構築したコレクション",
                "lyric_vdb_builder の .env.local.example で構築したコレクション",
                "OpenAI の歌詞コレクション",
            ),
        ),
        "en": (
            "Embedding provider",
            (
                "All three values call an OpenAI-compatible API: use openai_compatible or "
                "ollama for Ollama, and openai for OpenAI itself.The value is written to the "
                "collection metadata, and strict validation requires it to equal the value "
                "used to build: lyric_vdb_builder writes its own .env's EMBEDDING_PROVIDER (ollama in "
                ".env.local.example, openai_compatible in .env.example), and the OpenAI "
                "collection has openai."
            ),
            (
                "Collection built with lyric_vdb_builder's .env.example",
                "Collection built with lyric_vdb_builder's .env.local.example",
                "OpenAI lyrics collection",
            ),
        ),
    },
    "embedding_base_url": {
        "ja": (
            "Embedding サービス URL",
            "例：Ollama の http://127.0.0.1:11434/v1。",
            ("ローカルの Ollama", "OpenAI", "推薦サービスは Docker 内、Ollama はホストマシン上"),
        ),
        "en": (
            "Embedding service URL",
            "For example, http://127.0.0.1:11434/v1 for Ollama.",
            ("Local Ollama", "OpenAI", "Recommender service in Docker, Ollama on the host"),
        ),
    },
    "embedding_api_key": {
        "ja": (
            "Embedding API Key",
            (
                "Ollama では秘密ではないプレースホルダー値 ollama を入力できます。"
                "空欄の場合、EMBEDDING_BASE_URL が空か OPENAI_BASE_URL と同じときに限り "
                "OPENAI_API_KEY にフォールバックします。"
            ),
            ("Ollama 用のプレースホルダー",),
        ),
        "en": (
            "Embedding API key",
            (
                "For Ollama, the non-secret placeholder ollama works. When empty, OPENAI_API_KEY "
                "is used only if EMBEDDING_BASE_URL is empty or equals OPENAI_BASE_URL."
            ),
            ("Placeholder for Ollama",),
        ),
    },
    "embedding_model": {
        "ja": (
            "Embedding モデル",
            "歌詞コレクションの構築に使ったモデルと一致させる必要があります。",
            ("Ollama、2560 次元", "OpenAI、1536 次元"),
        ),
        "en": (
            "Embedding model",
            "Must match the model the lyrics collection was built with.",
            ("Ollama, 2560 dimensions", "OpenAI, 1536 dimensions"),
        ),
    },
    "embedding_model_version": {
        "ja": (
            "Embedding モデルのバージョン",
            (
                "コレクションのメタデータに書き込むバージョンラベル。厳密検証時に照合されます。"
                "既定値 default は既存のどのコレクションとも一致しません。lyric_vdb_builder の既定は "
                "local-v1、OpenAI のコレクションは openai-v1 です。"
            ),
            ("lyric_vdb_builder の既定、qwen3 のローカルコレクション", "OpenAI の歌詞コレクション"),
        ),
        "en": (
            "Embedding model version",
            (
                "Version label written to the collection metadata; compared under strict "
                "validation.The default value default matches no existing collection: lyric_vdb_builder "
                "writes local-v1 by default, and the OpenAI collection has openai-v1."
            ),
            ("lyric_vdb_builder's default, local qwen3 collection", "OpenAI lyrics collection"),
        ),
    },
    "embedding_dimensions": {
        "ja": (
            "Embedding 次元",
            "歌詞コレクションの次元と一致させる必要があります。例：qwen3-embedding:4b は 2560。",
            ("qwen3-embedding:4b", "text-embedding-3-small"),
        ),
        "en": (
            "Embedding dimensions",
            "Must match the lyrics collection's dimensions, e.g. 2560 for qwen3-embedding:4b.",
            ("qwen3-embedding:4b", "text-embedding-3-small"),
        ),
    },
    "embedding_timeout_seconds": {
        "ja": (
            "Embedding タイムアウト（秒）",
            (
                "1 回の /embeddings リクエストのタイムアウト。"
                "検索時とインデックス再構築時の両方で使います。"
                "ローカルモデルは初回の読み込みが遅いため、大きくしてもかまいません。"
            ),
            ("ローカルの Ollama、.env.local.example",),
        ),
        "en": (
            "Embedding timeout (s)",
            (
                "Timeout for a single /embeddings request, used both at retrieval and when "
                "rebuilding the index. Local models load slowly the first time, so you can raise "
                "it."
            ),
            ("Local Ollama, .env.local.example",),
        ),
    },
    "embedding_batch_size": {
        "ja": (
            "Embedding バッチサイズ",
            (
                "歌詞インデックスのオフライン再構築（scripts/rebuild_vector_index.py、"
                "--batch-size で上書き可）でのみ使い、"
                "1 バッチで読み込んでベクトル化する歌詞の件数を表します。検索時には使いません。"
                "ローカルの VRAM が少ない場合は小さくします。"
            ),
            ("ローカルの Ollama、.env.local.example",),
        ),
        "en": (
            "Embedding batch size",
            (
                "Used only for offline lyrics index rebuilds (scripts/rebuild_vector_index.py, "
                "overridable with --batch-size): the number of lyrics read and embedded per batch. "
                "Not used at retrieval. Lower it when local GPU memory is small."
            ),
            ("Local Ollama, .env.local.example",),
        ),
    },
    "embedding_prompt_version": {
        "ja": (
            "Embedding prompt のバージョン",
            "コレクションのメタデータに書き込む prompt のバージョン。厳密検証時に照合されます。",
            ("lyric_vdb_builder と既存の歌詞コレクションの値",),
        ),
        "en": (
            "Embedding prompt version",
            "Prompt version written to the collection metadata; compared under strict validation.",
            ("Used by lyric_vdb_builder and the existing lyrics collections",),
        ),
    },
    "audio_retrieval_enabled": {
        "ja": (
            "音声検索（マスタースイッチ）",
            (
                "CLAP 音声ベクトル分岐を有効にします。"
                "事前に本リポジトリのローカル CLAP "
                "サービスを起動しておく必要があります。FUSION_WEIGHT_AUDIO が 0 の場合は、"
                "有効にしても実行されません。"
            ),
            (),
        ),
        "en": (
            "Audio retrieval (master switch)",
            (
                "Enables the CLAP audio vector branch; start this repository's local CLAP "
                "service first. Even when on, it does not run if FUSION_WEIGHT_AUDIO is 0."
            ),
            (),
        ),
    },
    "audio_embedding_provider": {
        "ja": (
            "音声 embedding プロバイダー",
            (
                "音声コレクションのメタデータに書き込み、照合に使うラベルで、"
                "呼び出し方法には影響しません（CLAP サービスは常に OpenAI 互換 API "
                "で呼び出します）。厳密検証時はコレクションと一致させる必要があります。"
            ),
            ("audio_vdb_builder が書き込む値",),
        ),
        "en": (
            "Audio embedding provider",
            (
                "Label written to and compared against the audio collection metadata; it "
                "doesn't change how the service is called (the CLAP service is always called "
                "through an OpenAI-compatible API). Must match the collection under strict "
                "validation."
            ),
            ("Value audio_vdb_builder writes",),
        ),
    },
    "audio_embedding_base_url": {
        "ja": (
            "CLAP サービス URL",
            (
                "音声検索が有効な場合は必須です。例：http://127.0.0.1:8091/v1。形式は "
                "http://<CLAP_SERVICE_HOST>:<CLAP_SERVICE_PORT>/v1 です。"
            ),
            (
                "本リポジトリの CLAP サービスの既定ポート",
                "Windows がポートを予約している場合、上流マシンの実際の値",
            ),
        ),
        "en": (
            "CLAP service URL",
            (
                "Required when audio retrieval is on, e.g. http://127.0.0.1:8091/v1.That is "
                "http://<CLAP_SERVICE_HOST>:<CLAP_SERVICE_PORT>/v1."
            ),
            (
                "This repository's CLAP service default port",
                "When Windows reserves the port, the upstream machine's actual value",
            ),
        ),
    },
    "audio_embedding_api_key": {
        "ja": (
            "CLAP API Key",
            (
                "ローカルの CLAP サービスでは通常不要です。設定する場合は CLAP サービスの "
                "CLAP_SERVICE_API_KEY と同じにします。"
            ),
            (),
        ),
        "en": (
            "CLAP API key",
            (
                "Usually not needed for the local CLAP service.When set, it must equal the "
                "CLAP service's CLAP_SERVICE_API_KEY."
            ),
            (),
        ),
    },
    "audio_embedding_model": {
        "ja": (
            "CLAP モデル",
            (
                "laion/larger_clap_music に変更しないでください。"
                "テキストタワーが崩壊しており（ペアごとのコサイン類似度 0.9993）、"
                "検索性能がランダム以下であることを builder リポジトリの M2a spike "
                "で実測済みです。"
            ),
            ("audio_vdb_builder が提供する唯一のモデル",),
        ),
        "en": (
            "CLAP model",
            (
                "Don't switch to laion/larger_clap_music: its text tower has collapsed "
                "(pairwise cosine 0.9993) and it retrieves worse than random, as measured in "
                "the builder repo's M2a spike."
            ),
            ("The only model audio_vdb_builder ships",),
        ),
    },
    "audio_embedding_model_version": {
        "ja": (
            "CLAP モデルのバージョン",
            (
                "音声コレクションのメタデータと照合するバージョンラベル。audio_vdb_builder "
                "は空文字列を書き込むため、空のままにします。"
            ),
            ("audio_vdb_builder が書き込む値：空文字列",),
        ),
        "en": (
            "CLAP model version",
            (
                "Version label compared against the audio collection "
                "metadata.audio_vdb_builder writes an empty string, so leave it empty."
            ),
            ("Value audio_vdb_builder writes: empty string",),
        ),
    },
    "audio_embedding_dimensions": {
        "ja": (
            "CLAP ベクトル次元",
            (
                "リクエスト時に dimensions として送信し、"
                "返されたベクトルの長さが一致しない場合はエラーになります。"
                "音声コレクションと一致させる必要があります。larger_clap_general は 512 です。"
            ),
            ("audio_vdb_builder が書き込む値",),
        ),
        "en": (
            "CLAP vector dimensions",
            (
                "Sent as dimensions with each request; a returned vector of a different length "
                "is an error. Must match the audio collection. larger_clap_general is 512."
            ),
            ("Value audio_vdb_builder writes",),
        ),
    },
    "audio_embedding_timeout_seconds": {
        "ja": (
            "CLAP タイムアウト（秒）",
            (
                "CLAP のコールドスタートには約 60 秒かかることがあります。"
                "初回リクエストがタイムアウトする場合は大きくします。"
            ),
            ("上流で採用している値：初回リクエストで CLAP モデルの読み込みに約 60 秒",),
        ),
        "en": (
            "CLAP timeout (s)",
            (
                "A CLAP cold start can take about 60 seconds; raise this if the first request "
                "times out."
            ),
            ("The upstream value: the first request loads the CLAP model in about 60 s",),
        ),
    },
    "audio_embedding_prompt_version": {
        "ja": (
            "音声クエリ prompt のバージョン",
            (
                "コレクションのメタデータと検索スナップショットに書き込むバージョンラベルで、"
                "厳密検証時に照合されます。実際のクエリテキストは変わりません。"
                "audio_vdb_builder の構築時の AUDIO_PROMPT_VERSION と一致させてください。"
            ),
            ("audio_vdb_builder の現行の prompt バージョン",),
        ),
        "en": (
            "Audio query prompt version",
            (
                "Version label written to the collection metadata and retrieval snapshots and "
                "compared under strict validation; it doesn't change the actual query "
                "text.Must match the AUDIO_PROMPT_VERSION audio_vdb_builder built with."
            ),
            ("audio_vdb_builder's current prompt version",),
        ),
    },
    "audio_chroma_collection": {
        "ja": (
            "音声ベクトルのコレクション",
            (
                "audio_vdb_builder が構築する音声コレクションで、歌詞コレクションと同じ "
                "Chroma にあります。現行の audio_v1 は 8001 のインスタンスにだけあり、lyric_vdb_builder の "
                "8000 のインスタンス（VectorDB_chroma）にある同名のコレクションは旧データなので"
                "接続しないでください。"
                "モデル・切り出し方・prompt のバージョンが変わると、"
                "ビルドツールは新しい名前（audio_v2 など）を使います。"
            ),
            ("audio_vdb_builder の現行の構築、8001 のインスタンス",),
        ),
        "en": (
            "Audio vector collection",
            (
                "The audio collection built by audio_vdb_builder, in the same Chroma as the "
                "lyrics collection. The current audio_v1 lives only on the 8001 instance; a "
                "collection with the same name on lyric_vdb_builder's 8000 instance (VectorDB_chroma) is "
                "legacy data, so do not connect to it. When the model, slicing or prompt version changes, the "
                "builder uses a new name (such as audio_v2)."
            ),
            ("Current build by audio_vdb_builder, on the 8001 instance",),
        ),
    },
    "fusion_weight_lyrics": {
        "ja": (
            "融合の重み · 歌詞",
            (
                "音声の重みとの合計は 1 でなければならず、評価ツールも「歌詞 = 1 − 音声」という前提で"
                "両者を使います。0 にすると音声のみ RAG：順位は音声類似度で決まり、歌詞検索は実行されますが、"
                "音声が結果を返さないときのフォールバックとしてのみ使われます。"
            ),
            ("歌詞重視", "半々", "音声のみ RAG"),
        ),
        "en": (
            "Fusion weight · lyrics",
            (
                "Must sum to 1 with the audio weight; evaluation tools also use the two as "
                "lyrics = 1 − audio. At 0 this is audio-only RAG: ranking follows audio "
                "similarity, and lyrics retrieval still runs but only as the fallback when audio "
                "returns nothing."
            ),
            ("Favor lyrics", "Even split", "Audio-only RAG"),
        ),
    },
    "fusion_weight_audio": {
        "ja": (
            "融合の重み · 音声",
            "0 の場合、音声分岐は実行されません（歌詞のみ RAG と同じ）。1 の場合は音声のみ RAG です。",
            ("歌詞重視", "半々", "音声のみ RAG"),
        ),
        "en": (
            "Fusion weight · audio",
            "At 0 the audio branch does not run (same as lyrics-only RAG); at 1 this is audio-only RAG.",
            ("Favor lyrics", "Even split", "Audio-only RAG"),
        ),
    },
    "audio_retrieval_ab_enabled": {
        "ja": (
            "音声検索の A/B 振り分け",
            (
                "マスタースイッチが無効なら全件 control、"
                "マスタースイッチが有効で本項目が無効なら全件 treatment、"
                "両方が有効なら比率で振り分けます。バケットは context_id で決まり、"
                "effect 再ランキングの実験とは独立しています。"
            ),
            (),
        ),
        "en": (
            "Audio retrieval A/B split",
            (
                "With the master switch off, everything is control; with it on and this off, "
                "everything is treatment; with both on, traffic is split by ratio. Buckets are "
                "determined by context_id, independent of the effect reranking experiment."
            ),
            (),
        ),
    },
    "audio_retrieval_ab_treatment_ratio": {
        "ja": (
            "音声検索の treatment 比率",
            (
                "A/B が有効なときに treatment（音声分岐を使用）に入るトラフィックの比率です。"
                "0 で全件 control、1 で全件 treatment になります。intervention_id、"
                "context_id または driver_id のハッシュでバケット分けするため、"
                "同じリクエストを再試行してもグループは変わりません。"
            ),
            ("少量のトラフィックで試験運用", "半々に振り分け"),
        ),
        "en": (
            "Audio retrieval treatment ratio",
            (
                "Share of traffic sent to treatment (using the audio branch) when A/B is on: 0 is "
                "all control, 1 is all treatment. Buckets come from a hash of intervention_id, "
                "context_id or driver_id, so a retried request stays in the same group."
            ),
            ("Small trial rollout", "Half-and-half split"),
        ),
    },
    "recommender_max_per_artist": {
        "ja": (
            "アーティストごとの最大曲数",
            (
                "再ランキング後に順位順で残す曲数を、"
                "アーティストごとに最大何曲までとするかを指定します（先頭のアーティストで判定）。"
                "大きくすると結果が少数のアーティストに集中します。"
            ),
            (),
        ),
        "en": (
            "Max tracks per artist",
            (
                "After reranking, tracks are kept in rank order, up to this many per artist "
                "(judged by the first-listed artist). Raising it concentrates results on fewer "
                "artists."
            ),
            (),
        ),
    },
    "recommender_reranker_enabled": {
        "ja": (
            "個人化再ランキング",
            (
                "ドライバーのフィードバック（いいね、スキップ、手動での曲変更）"
                "に基づいて意味検索の順位を調整し、"
                "継続的に否定されているアーティストを除外します。"
            ),
            (),
        ),
        "en": (
            "Personalized reranking",
            (
                "Adjusts the semantic retrieval ranking based on the driver's feedback (likes, "
                "skips, manual track changes) and excludes artists who are consistently rejected."
            ),
            (),
        ),
    },
    "recommender_reranker_min_feedback_events": {
        "ja": (
            "再ランキングに必要な最少フィードバック数",
            (
                "ドライバーの /feedback がこの数未満の場合、"
                "個人化再ランキングとアーティスト除外をスキップし、意味スコアだけで並べます。"
                "0 の場合は常に有効です。"
            ),
            (),
        ),
        "en": (
            "Min feedback for reranking",
            (
                "When a driver has fewer /feedback events than this, personalized reranking and "
                "artist exclusion are skipped and tracks are ranked by semantic score alone. 0 "
                "means always on."
            ),
            (),
        ),
    },
    "recommender_reranker_weight_semantic": {
        "ja": (
            "再ランキングの重み · 意味",
            (
                "順位スコア = 意味 × 本項目 + 曲シグナル × 曲の重み + アーティストシグナル × "
                "アーティストの重み（さらに effect と探索項を加算）。"
                "意味スコアは検索の類似度（約 0–1）で、"
                "2 つのシグナルは tanh により −1–1 に収まります。"
                "相対的な大きさだけが意味を持つため、"
                "通常は 3 項目の合計を 1 にすると分かりやすくなります。"
            ),
            (),
        ),
        "en": (
            "Reranking weight · semantic",
            (
                "Rank score = semantic × this + track signal × track weight + artist signal × "
                "artist weight (plus the effect and exploration terms). The semantic score is "
                "retrieval similarity (about 0–1); both signals fall in −1–1 via tanh. Only "
                "relative size matters; making the three sum to 1 usually keeps it easy to read."
            ),
            (),
        ),
    },
    "recommender_reranker_weight_track": {
        "ja": (
            "再ランキングの重み · 曲",
            (
                "ドライバーのこの曲に対する累積フィードバックスコア（「曲シグナルのスケール」"
                "を参照）の、順位スコアにおける重み。0 で曲単位のフィードバックを無視します。"
            ),
            (),
        ),
        "en": (
            "Reranking weight · track",
            (
                "Weight in the rank score of the driver's cumulative feedback score for the track "
                "(see “Track signal scale”); 0 ignores track-level feedback."
            ),
            (),
        ),
    },
    "recommender_reranker_weight_artist": {
        "ja": (
            "再ランキングの重み · アーティスト",
            (
                "ドライバーのそのアーティストの全曲に対する累積フィードバックスコア"
                "（「アーティストシグナルのスケール」を参照）の、順位スコアにおける重み。"
                "0 でアーティスト単位のフィードバックを無視します。"
            ),
            (),
        ),
        "en": (
            "Reranking weight · artist",
            (
                "Weight in the rank score of the driver's cumulative feedback score over all of "
                "the artist's tracks (see “Artist signal scale”); 0 ignores artist-level feedback."
            ),
            (),
        ),
    },
    "recommender_reranker_track_signal_scale": {
        "ja": (
            "曲シグナルのスケール",
            (
                "曲シグナル = tanh(曲の累積スコア ÷ 本値)。累積スコアはイベントの重みの合計です："
                "accept +4、manual_change −3、skip −1 のほか、"
                "Spotify から同期したお気に入り +5 なども含みます。値が大きいほど、"
                "飽和までに多くのフィードバックが必要です。0 より大きくする必要があります。"
            ),
            (),
        ),
        "en": (
            "Track signal scale",
            (
                "Track signal = tanh(track cumulative score ÷ this). The cumulative score sums "
                "event weights: accept +4, manual_change −3, skip −1, plus others such as +5 for a "
                "Spotify-synced saved track. Larger values need more feedback to saturate. Must be "
                "greater than 0."
            ),
            (),
        ),
    },
    "recommender_reranker_artist_signal_scale": {
        "ja": (
            "アーティストシグナルのスケール",
            (
                "アーティストシグナル = tanh(そのアーティストの全曲の累積スコアの合計 ÷ 本値)。"
                "値が大きいほど、飽和までに多くのフィードバックが必要です。"
                "0 より大きくする必要があります。"
            ),
            (),
        ),
        "en": (
            "Artist signal scale",
            (
                "Artist signal = tanh(sum of cumulative scores over the artist's tracks ÷ this). "
                "Larger values need more feedback to saturate. Must be greater than 0."
            ),
            (),
        ),
    },
    "recommender_artist_exclude_threshold": {
        "ja": (
            "アーティスト除外のしきい値",
            (
                "アーティストの累積フィードバックスコアが ≤ この値で、"
                "かつ否定的フィードバックの回数が下限に達すると、"
                "そのアーティストを推薦しなくなります。"
                "デフォルトの −6 は manual_change 2 回または skip 6 回にほぼ相当します。"
                "小さいほど除外されにくくなります。"
            ),
            (),
        ),
        "en": (
            "Artist exclusion threshold",
            (
                "An artist is no longer recommended once their cumulative feedback score is ≤ this "
                "value and their negative feedback count reaches the minimum. The default −6 is "
                "roughly two manual_change or six skip events; lower values make exclusion harder."
            ),
            (),
        ),
    },
    "recommender_artist_exclude_min_events": {
        "ja": (
            "アーティスト除外の最少否定フィードバック数",
            (
                "除外しきい値と組み合わせて使います。否定的フィードバック（重み < 0 のイベント）"
                "がこの回数以上になった場合のみアーティストを除外します。"
                "0 の場合は累積スコアだけで判断します。"
            ),
            (),
        ),
        "en": (
            "Min negative feedback for artist exclusion",
            (
                "Works with the exclusion threshold: an artist is excluded only after at least "
                "this many negative feedback events (events with weight < 0). 0 looks at the "
                "cumulative score alone."
            ),
            (),
        ),
    },
    "recommender_effect_window_days": {
        "ja": (
            "観測ウィンドウ（日）",
            (
                "減衰に加えて適用するハード上限です。この日数より古い観測は重みが 0 となり、"
                "集計に含まれません。"
            ),
            (),
        ),
        "en": (
            "Observation window (days)",
            (
                "Hard cap on top of decay: observations older than this many days get weight 0 and "
                "are left out of aggregation."
            ),
            (),
        ),
    },
    "recommender_effect_half_life_days": {
        "ja": (
            "減衰の半減期（日）",
            (
                "観測の重み = exp(−日数 × ln2 ÷ 半減期)。半減期が短いほど最近の結果を重視します。"
                "時間減衰が主要な仕組みで、"
                "利用が少ないときはハードウィンドウだけでは空になることがよくあります。"
                "0 より大きくする必要があります。"
            ),
            (),
        ),
        "en": (
            "Decay half-life (days)",
            (
                "Observation weight = exp(−days × ln2 ÷ half-life); a shorter half-life favors "
                "recent results. Time decay is the main mechanism; with low usage, the hard window "
                "alone is often empty. Must be greater than 0."
            ),
            (),
        ),
    },
    "recommender_effect_shrinkage_k": {
        "ja": (
            "縮小係数 k",
            (
                "層の平均 = 重み付き合計スコア ÷ (証拠量 + k) として、"
                "平均を 0 に向けて縮小します。1 回の −2 で致命的にならず、"
                "頻出する曲も回数だけで極端に押し上げられません。大きいほど保守的になり、"
                "0 で縮小しません。"
            ),
            (),
        ),
        "en": (
            "Shrinkage k",
            (
                "Layer mean = weighted total score ÷ (evidence + k), which shrinks the mean toward "
                "0: a single −2 isn't fatal, and frequent tracks aren't pushed to extremes by "
                "count alone. Larger is more conservative; 0 means no shrinkage."
            ),
            (),
        ),
    },
    "recommender_effect_grade_threshold": {
        "ja": (
            "評価しきい値",
            (
                "目標方向への変化量（Fusion レベル、ベースライン除去後）"
                "が ≥ しきい値なら good（+1）、≤ −しきい値なら bad（−1）、その間は neutral（0）"
                "とします。大きくすると neutral と判定される結果が増えます。"
            ),
            (),
        ),
        "en": (
            "Grade threshold",
            (
                "A change toward the target (in Fusion levels, after removing the baseline) ≥ the "
                "threshold is graded good (+1), ≤ −threshold bad (−1), and anything between "
                "neutral (0). Raising it makes more results neutral."
            ),
            (),
        ),
    },
    "recommender_effect_residualize_min_n": {
        "ja": (
            "残差化の最少サンプル数",
            (
                "ベースライン区間内の観測がこの値未満の場合は残差化をスキップし、"
                "元のゲインをそのまま使います（コールドスタート）。"
            ),
            (),
        ),
        "en": (
            "Min samples for residualization",
            (
                "With fewer observations than this in the baseline interval, residualization is "
                "skipped and the raw gain is used (cold start)."
            ),
            (),
        ),
    },
    "recommender_effect_layer_prior_track": {
        "ja": (
            "層の事前重み · 曲",
            (
                "effect スコアは曲、アーティスト、ジャンルの 3 層の加重平均で、"
                "各層の寄与 = 信頼度 × 事前重み です。3 つの事前重みの比率だけが意味を持ち、"
                "合計を 1 にする必要はありません。0 でその層を無視します。"
            ),
            (),
        ),
        "en": (
            "Layer prior · track",
            (
                "The effect score is a weighted average over the track, artist and genre layers, "
                "each contributing credibility × prior. Only the ratio of the three priors "
                "matters; they need not sum to 1. 0 ignores the layer."
            ),
            (),
        ),
    },
    "recommender_effect_layer_prior_artist": {
        "ja": (
            "層の事前重み · アーティスト",
            "アーティスト層の事前重み。「層の事前重み · 曲」を参照してください。",
            (),
        ),
        "en": (
            "Layer prior · artist",
            "Prior weight of the artist layer; see “Layer prior · track”.",
            (),
        ),
    },
    "recommender_effect_layer_prior_genre": {
        "ja": (
            "層の事前重み · ジャンル",
            "ジャンル層の事前重み。「層の事前重み · 曲」を参照してください。",
            (),
        ),
        "en": (
            "Layer prior · genre",
            "Prior weight of the genre layer; see “Layer prior · track”.",
            (),
        ),
    },
    "recommender_effect_layer_credibility_k": {
        "ja": (
            "層の信頼度の半値点",
            (
                "信頼度 = 証拠量 ÷ (証拠量 + k)。ある層の証拠量が k に達すると 50% "
                "の重みを得ます。大きいほど、疎な層は信頼されにくくなります。"
            ),
            (),
        ),
        "en": (
            "Layer credibility half-point",
            (
                "Credibility = evidence ÷ (evidence + k): a layer gets 50% weight once its "
                "evidence reaches k. Larger values trust sparse layers less."
            ),
            (),
        ),
    },
    "recommender_effect_personal_k": {
        "ja": (
            "個人の証拠の半値点",
            (
                "個人の割合 = 個人の証拠 ÷ (個人の証拠 + k)。残りは全ドライバーの平均を使います。"
                "大きいほど全体のデータに依存します。"
            ),
            (),
        ),
        "en": (
            "Personal evidence half-point",
            (
                "Personal share = personal evidence ÷ (personal evidence + k); the rest uses the "
                "mean across all drivers. Larger values rely more on global data."
            ),
            (),
        ),
    },
    "recommender_explore_c": {
        "ja": (
            "UCB 探索定数",
            (
                "探索ボーナス = c × √(ln(1 + 総証拠量) ÷ (1 + その曲の証拠量))。"
                "証拠が少ないほどボーナスが大きくなります。これがないと、"
                "スコアが負の曲は二度と戻れず、未再生の曲も浮上できません。"
                "0 で探索ボーナスを無効にします。"
            ),
            (),
        ),
        "en": (
            "UCB exploration constant",
            (
                "Exploration bonus = c × √(ln(1 + total evidence) ÷ (1 + the track's evidence)); "
                "less evidence means a larger bonus. Without it, tracks with a negative score can "
                "never recover and unheard tracks can never surface. 0 turns the bonus off."
            ),
            (),
        ),
    },
    "recommender_effect_rerank_enabled": {
        "ja": (
            "Effect 再ランキング（マスタースイッチ）",
            (
                "推薦結果を実際に変える最初の段階です。以下の重みは設計上の初期値で、"
                "観測データによる調整はまだ行っていません。"
            ),
            (),
        ),
        "en": (
            "Effect reranking (master switch)",
            (
                "The first stage that actually changes recommendations. The weights below are "
                "initial design values, not yet tuned on observed data."
            ),
            (),
        ),
    },
    "recommender_effect_weight": {
        "ja": (
            "Effect の重み",
            (
                "順位スコアの effect 項 = 本値 × tanh(effect 平均 ÷ スケール)。"
                "effect 平均はおよそ −2 から +1 の範囲です。"
                "0 は effect スコアを使わないのと同じです。"
            ),
            (),
        ),
        "en": (
            "Effect weight",
            (
                "The effect term in the rank score = this × tanh(effect mean ÷ scale); the effect "
                "mean is roughly between −2 and +1. 0 is the same as not using effect scores."
            ),
            (),
        ),
    },
    "recommender_effect_scale": {
        "ja": (
            "Effect スコアのスケール",
            (
                "effect 平均は順位付けの前にこの値で割られます。大きいほど effect 項は線形に近く、"
                "小さくなります。0 より大きくする必要があります。"
            ),
            (),
        ),
        "en": (
            "Effect score scale",
            (
                "The effect mean is divided by this before ranking; larger values make the effect "
                "term more linear and smaller. Must be greater than 0."
            ),
            (),
        ),
    },
    "recommender_explore_weight": {
        "ja": (
            "探索の重み",
            (
                "探索ボーナス（「Effect スコアリング」の UCB 探索定数を参照）の、"
                "順位スコアにおける重み。0 で探索を無効にします。"
            ),
            (),
        ),
        "en": (
            "Exploration weight",
            (
                "Weight in the rank score of the exploration bonus (see the UCB exploration "
                "constant under “Effect scoring”); 0 turns exploration off."
            ),
            (),
        ),
    },
    "recommender_effect_ab_enabled": {
        "ja": (
            "Effect 再ランキングの A/B 振り分け",
            "バケットは context_id で決まり、再試行された /decide は同じグループに入ります。",
            (),
        ),
        "en": (
            "Effect reranking A/B split",
            "Buckets are determined by context_id, so a retried /decide lands in the same group.",
            (),
        ),
    },
    "recommender_effect_ab_treatment_ratio": {
        "ja": (
            "Effect 再ランキングの treatment 比率",
            (
                "A/B が有効なときに treatment（effect 再ランキングを使用）"
                "に入るトラフィックの比率です。0 で全件 control、1 で全件 treatment になります。"
            ),
            ("少量のトラフィックで試験運用", "半々に振り分け"),
        ),
        "en": (
            "Effect reranking treatment ratio",
            (
                "Share of traffic sent to treatment (using effect reranking) when A/B is on: 0 is "
                "all control, 1 is all treatment."
            ),
            ("Small trial rollout", "Half-and-half split"),
        ),
    },
    "recommender_intervention_repeat_penalty_weight": {
        "ja": (
            "繰り返し試行のペナルティの重み",
            (
                "今回の介入で既に効果がなかった（plateau または worsening）"
                "試行と同じアーティストまたは同じジャンルの候補を減点します。"
                "同じアーティストは本値をそのまま減点し、"
                "同じジャンルは重なりの割合 × ジャンルペナルティ比率で減点します。0 で無効です。"
            ),
            (),
        ),
        "en": (
            "Repeat attempt penalty weight",
            (
                "Penalizes candidates that share an artist or genre with an attempt that already "
                "failed (plateau or worsening) in this intervention: the same artist loses the "
                "full value, the same genre loses overlap ratio × genre penalty ratio. 0 turns it "
                "off."
            ),
            (),
        ),
    },
    "recommender_intervention_genre_penalty_ratio": {
        "ja": (
            "ジャンルペナルティ比率",
            (
                "効果のなかった試行とジャンルが同じことは、"
                "アーティストが同じことより弱いシグナルなので、この比率で減点します。"
            ),
            (),
        ),
        "en": (
            "Genre penalty ratio",
            (
                "Sharing a genre with a failed attempt is a weaker signal than sharing an artist, "
                "so it is penalized at this ratio."
            ),
            (),
        ),
    },
    "recommender_intervention_conservative_distance": {
        "ja": (
            "保守モードの距離",
            (
                "目標区間までの距離（Fusion レベル）がこの値を超えると、"
                "低リスクの候補を優先する順位付けに切り替えます。"
            ),
            (),
        ),
        "en": (
            "Conservative mode distance",
            (
                "When the distance to the target range (in Fusion levels) exceeds this, ranking "
                "switches to low-risk candidates."
            ),
            (),
        ),
    },
    "recommender_intervention_conservative_explore_factor": {
        "ja": (
            "保守モードの探索保持率",
            "保守モードの距離を超えた後に探索ボーナスを残す割合。0 で探索を完全に無効にします。",
            (),
        ),
        "en": (
            "Conservative mode exploration retention",
            (
                "Share of the exploration bonus kept beyond the conservative distance; 0 turns "
                "exploration off entirely."
            ),
            (),
        ),
    },
    "recommender_intervention_max_per_artist": {
        "ja": (
            "1 回の介入でのアーティストごとの最大曲数",
            (
                "1 回の介入内でアーティストごとに含める最大曲数で、「アーティストごとの最大曲数」"
                "を超えることはありません。結果が足りない場合は通常の上限に戻ります。"
            ),
            (),
        ),
        "en": (
            "Max tracks per artist per intervention",
            (
                "At most this many tracks per artist within one intervention, and never more than "
                "“Max tracks per artist”. Falls back to the normal limit when results run short."
            ),
            (),
        ),
    },
    "recommender_intervention_max_per_genre": {
        "ja": (
            "1 回の介入でのジャンルごとの最大曲数",
            (
                "1 回の介入内でジャンルごとに含める最大曲数です。"
                "曲のすべてのジャンルが上限に達した場合のみ除外し、"
                "ジャンル情報のない曲は制限されません。"
                "結果が足りない場合はジャンルの上限を解除します。"
            ),
            (),
        ),
        "en": (
            "Max tracks per genre per intervention",
            (
                "At most this many tracks per genre within one intervention; a track is dropped "
                "only when all its genres have hit the limit, and tracks without genre data are "
                "not limited. The genre limit is lifted when results run short."
            ),
            (),
        ),
    },
    "retrieval_snapshot_enabled": {
        "ja": (
            "検索スナップショットを記録",
            (
                "返す候補ごとに検索の帰属データを 1 行書き込みます。"
                "無効にすると effect の結果を検索設定に帰属できず、"
                "音声分岐も評価できなくなります。"
                "遅延のコストを確認した場合のみ無効にしてください。"
            ),
            (),
        ),
        "en": (
            "Record retrieval snapshots",
            (
                "Writes one row of retrieval attribution data per returned candidate. With it off, "
                "effect results can't be attributed to retrieval settings, so the audio branch "
                "can't be evaluated either; turn it off only after confirming a latency cost."
            ),
            (),
        ),
    },
    "spotify_base_url": {
        "ja": (
            "Spotify API URL",
            "Spotify Web API の URL。通常は変更不要です。",
            (),
        ),
        "en": (
            "Spotify API URL",
            "Spotify Web API URL; normally no need to change it.",
            (),
        ),
    },
    "spotify_accounts_base_url": {
        "ja": (
            "Spotify アカウントサービス URL",
            "Spotify OAuth の認可とトークンの URL。通常は変更不要です。",
            (),
        ),
        "en": (
            "Spotify accounts service URL",
            "Spotify OAuth authorization and token URL; normally no need to change it.",
            (),
        ),
    },
    "spotify_token": {
        "ja": (
            "静的 access token",
            (
                "フォールバック用のトークンで、ドライバーに使用可能な OAuth "
                "トークンがない場合のみ使います。Spotify の access token は約 1 "
                "時間で期限切れになるため、一時的なテストにのみ適しています。"
                "トークンが一つもない場合、曲検索はモックデータを返します。"
            ),
            (),
        ),
        "en": (
            "Static access token",
            (
                "Fallback token, used only when the driver has no usable OAuth token. Spotify "
                "access tokens expire after about 1 hour, so this suits only temporary testing; "
                "with no token at all, track search returns mock data."
            ),
            (),
        ),
    },
    "spotify_client_id": {
        "ja": (
            "Client ID",
            "Spotify Developer Dashboard にあるアプリの Client ID。OAuth ログインに必須です。",
            (),
        ),
        "en": (
            "Client ID",
            "The app's Client ID from the Spotify Developer Dashboard; required for OAuth login.",
            (),
        ),
    },
    "spotify_client_secret": {
        "ja": (
            "Client Secret",
            (
                "Client ID と対になるシークレット。OAuth でトークンを取得・更新する際に使います。"
                "必須です。"
            ),
            (),
        ),
        "en": (
            "Client Secret",
            "Secret paired with the Client ID, used to obtain and refresh OAuth tokens. Required.",
            (),
        ),
    },
    "spotify_redirect_uri": {
        "ja": (
            "OAuth コールバック URL",
            (
                "Spotify アプリの管理画面に登録した URL、"
                "および推薦サービスのポートと一致させる必要があります。"
            ),
            (),
        ),
        "en": (
            "OAuth redirect URI",
            (
                "Must match the URI registered in the Spotify app settings and the recommender "
                "service's port."
            ),
            (),
        ),
    },
    "spotify_scope": {
        "ja": (
            "OAuth scope",
            (
                "スペース区切りで、そのまま認可リクエストの scope として使います。"
                "新しく追加した権限は、ドライバーが再認可するまで有効になりません。"
            ),
            (),
        ),
        "en": (
            "OAuth scope",
            (
                "Space-separated, passed as is as the scope of the authorization request. Newly "
                "added permissions take effect only after the driver re-authorizes."
            ),
            (),
        ),
    },
    "spotify_market": {
        "ja": (
            "マーケット",
            (
                "曲の詳細を取得する際の market パラメーター（ISO 3166-1 の国コード）。"
                "空欄の場合は JP です。"
            ),
            ("日本", "米国"),
        ),
        "en": (
            "Market",
            (
                "The market parameter for track detail lookups, an ISO 3166-1 country code; JP "
                "when empty."
            ),
            ("Japan", "United States"),
        ),
    },
    "lrclib_base_url": {
        "ja": (
            "LRCLIB URL",
            "歌詞とその言語の取得元。key は不要です。",
            (),
        ),
        "en": (
            "LRCLIB URL",
            "Source of lyrics and their language; no key needed.",
            (),
        ),
    },
    "openai_api_key": {
        "ja": (
            "OpenAI API Key",
            (
                "LLM_API_KEY / EMBEDDING_API_KEY が空で、対応する BASE_URL が空か "
                "OPENAI_BASE_URL と同じ場合に使います。ほかの接続先には送りません。"
            ),
            (),
        ),
        "en": (
            "OpenAI API key",
            (
                "Used when LLM_API_KEY / EMBEDDING_API_KEY is empty and the matching base URL is "
                "empty or equals OPENAI_BASE_URL; never sent to any other endpoint."
            ),
            (),
        ),
    },
    "openai_base_url": {
        "ja": (
            "OpenAI URL",
            "LLM_BASE_URL / EMBEDDING_BASE_URL が空の場合に使います。",
            (),
        ),
        "en": (
            "OpenAI URL",
            "Used when LLM_BASE_URL / EMBEDDING_BASE_URL is empty.",
            (),
        ),
    },
    "openai_embedding_model": {
        "ja": (
            "OpenAI embedding モデル",
            "EMBEDDING_MODEL が空の場合に使います。",
            ("1536 次元", "3072 次元"),
        ),
        "en": (
            "OpenAI embedding model",
            "Used when EMBEDDING_MODEL is empty.",
            ("1536 dimensions", "3072 dimensions"),
        ),
    },
    "openai_rag_query_enabled": {
        "ja": (
            "クエリ書き換えを有効化（旧）",
            "LLM_ENABLED が未設定の場合に使います。",
            (),
        ),
        "en": (
            "Enable query rewriting (legacy)",
            "Used when LLM_ENABLED is unset.",
            (),
        ),
    },
    "openai_rag_query_model": {
        "ja": (
            "クエリ書き換えモデル（旧）",
            "LLM_MODEL が空の場合に使います。",
            (),
        ),
        "en": (
            "Query rewriting model (legacy)",
            "Used when LLM_MODEL is empty.",
            (),
        ),
    },
    "openai_rag_query_temperature": {
        "ja": (
            "クエリ書き換え temperature（旧）",
            "LLM_TEMPERATURE が未設定の場合に使います。",
            (),
        ),
        "en": (
            "Query rewriting temperature (legacy)",
            "Used when LLM_TEMPERATURE is unset.",
            (),
        ),
    },
}
