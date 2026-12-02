"""Interface text of the settings tool in Japanese, Chinese and English.

Every message is one entry with all three languages side by side, so a
change to one is made next to the others. Messages are ``str.format``
templates; ``tests/test_i18n.py`` checks that every entry has every
language and that the three use the same placeholders.

The descriptions of the settings themselves are not here: Chinese is on each
field in ``settings.py`` and the other languages are in ``field_text.py``.

The service layer (``service``, ``rules``, ``checks``) defaults to Chinese,
the language ``settings.py`` is written in; the GUI passes the language of
the page, and opens in Japanese.
"""

from __future__ import annotations

LANGS: tuple[str, ...] = ("ja", "zh", "en")
DEFAULT_LANG = "ja"
SOURCE_LANG = "zh"
LANG_NAMES: dict[str, str] = {"ja": "日本語", "zh": "中文", "en": "English"}


def t(lang: str, key: str, /, **params: object) -> str:
    """The message ``key`` in ``lang``, with ``params`` filled in."""
    entry = MESSAGES[key]
    template = entry.get(lang) or entry[SOURCE_LANG]
    return template.format(**params) if params else template


def join(lang: str, items: object, kind: str = "list") -> str:
    """Join with the language's list separator (``list``) or clause separator (``clauses``)."""
    return t(lang, f"sep.{kind}").join(str(item) for item in items)


MESSAGES: dict[str, dict[str, str]] = {
    # --- separators and small words ----------------------------------------------
    "sep.list": {"ja": "、", "zh": "、", "en": ", "},
    "sep.clauses": {"ja": "；", "zh": "；", "en": "; "},
    "word.empty": {"ja": "空", "zh": "空", "en": "empty"},
    "word.none": {"ja": "なし", "zh": "无", "en": "none"},
    "word.unset": {"ja": "未設定", "zh": "未设置", "en": "not set"},
    "word.empty_string": {"ja": "空文字列", "zh": "空字符串", "en": "empty string"},
    "word.has_default": {"ja": "（既定値あり）", "zh": "（有默认值）", "en": "(has a default)"},

    # --- sources and masking -------------------------------------------------------
    "source.process_env": {"ja": "プロセスの環境変数", "zh": "进程环境变量", "en": "process environment"},
    "source.env_file": {"ja": ".env", "zh": ".env", "en": ".env"},
    "source.env_file_alias": {"ja": ".env（別名）", "zh": ".env（别名）", "en": ".env (alias)"},
    "source.default": {"ja": "既定値", "zh": "默认值", "en": "default"},
    "mask.unset": {"ja": "未設定", "zh": "未设置", "en": "not set"},
    "mask.set": {"ja": "設定済み", "zh": "已设置", "en": "set"},
    "mask.set_tail": {
        "ja": "設定済み（末尾 4 文字 {tail}）",
        "zh": "已设置（末 4 位 {tail}）",
        "en": "set (ends in {tail})",
    },

    # --- diff values ---------------------------------------------------------------
    "raw.unset": {"ja": "（未設定）", "zh": "（未设置）", "en": "(not set)"},
    "raw.empty": {"ja": "（空）", "zh": "（空）", "en": "(empty)"},
    "removed": {"ja": "（削除）", "zh": "（删除）", "en": "(removed)"},
    "removed.unset": {
        "ja": "（削除、未設定に戻る）",
        "zh": "（删除，恢复为未设置）",
        "en": "(removed, back to not set)",
    },
    "removed.default": {
        "ja": "（削除、既定値 {default} に戻る）",
        "zh": "（删除，恢复默认值 {default}）",
        "en": "(removed, back to the default {default})",
    },
    "note.overridden": {
        "ja": "プロセスの環境変数で上書きされているため、.env に書いても反映されません",
        "zh": "已被进程环境变量覆盖，写入 .env 不会生效",
        "en": "Overridden by the process environment; writing .env has no effect",
    },
    "note.migrated": {
        "ja": "別名 {alias} を正式名に変更",
        "zh": "由别名 {alias} 改为规范名",
        "en": "Renamed from the alias {alias}",
    },

    # --- validation issues (service) -------------------------------------------------
    "issue.load_error": {
        "ja": "{path} を読み込めません：{error}",
        "zh": "无法读取 {path}：{error}",
        "en": "Cannot read {path}: {error}",
    },
    "issue.invalid_value": {
        "ja": "{key} の値が不正です（{error}）。推薦サービスの起動時に検証エラーになります。",
        "zh": "{key} 的值无效（{error}），推荐服务启动时会校验失败。",
        "en": "{key} is invalid ({error}); the recommender service will fail validation at start-up.",
    },
    "issue.overridden": {
        "ja": "{key} はプロセスの環境変数にも設定されているため、.env の値は使われません。",
        "zh": "{key} 同时设置在进程环境变量中，.env 中的值不会生效。",
        "en": "{key} is also set in the process environment, so the value in .env is not used.",
    },
    "issue.unknown_key": {"ja": "{key}：{note}", "zh": "{key}：{note}", "en": "{key}: {note}"},
    "issue.alias_and_canonical": {
        "ja": ".env に {canonical} と別名 {aliases} の両方があります。使われるのは {canonical} で、別名の値は無視されます。",
        "zh": ".env 同时设置了 {canonical} 和别名 {aliases}，生效的是 {canonical}，别名的值被忽略。",
        "en": ".env sets both {canonical} and its alias {aliases}; {canonical} wins and the alias is ignored.",
    },
    "issue.alias_only": {
        "ja": "{alias} は {canonical} の別名で、推薦サービスも認識します（tool/lyric_vdb_builder などはこの名前を使うことがあります）。推薦サービス専用なら {canonical} への変更をおすすめします。",
        "zh": "{alias} 是 {canonical} 的别名，推荐服务同样识别（tool/lyric_vdb_builder 等组件可能使用这个名字）；只给推荐服务用时建议改为 {canonical}。",
        "en": "{alias} is an alias of {canonical} that the recommender service also reads (tool/lyric_vdb_builder and others may use this name); if only the recommender service uses it, prefer {canonical}.",
    },
    "issue.file_missing": {
        "ja": "{path} が存在しないため、すべての設定が既定値になります。",
        "zh": "{path} 不存在，所有配置都使用默认值。",
        "en": "{path} does not exist; every setting uses its default.",
    },
    "issue.bom": {
        "ja": "ファイルが UTF-8 BOM で始まっています。推薦サービスは utf-8 で読み込むため、最初のキー{first}に BOM が付いて認識されません。",
        "zh": "文件以 UTF-8 BOM 开头；推荐服务按 utf-8 读取，第一个键{first}会带上 BOM 而无法识别。",
        "en": "The file starts with a UTF-8 BOM; the recommender service reads it as utf-8, so the first key{first} carries the BOM and is not recognised.",
    },
    "issue.duplicate": {
        "ja": "{key} が {lines} 行目で重複定義されています。{last} 行目が有効です。",
        "zh": "{key} 在第 {lines} 行重复定义，第 {last} 行生效。",
        "en": "{key} is defined on lines {lines}; line {last} wins.",
    },
    "issue.unparsable": {
        "ja": "{line} 行目を解析できません。推薦サービスはこの行を無視します。",
        "zh": "第 {line} 行无法解析，推荐服务会忽略该行。",
        "en": "Line {line} cannot be parsed; the recommender service ignores it.",
    },
    "issue.no_equals": {
        "ja": "{line} 行目の {key} に '=' がないため、値は設定されません。",
        "zh": "第 {line} 行 {key} 没有 '='，不会设置任何值。",
        "en": "Line {line}: {key} has no '=', so it sets nothing.",
    },
    "issue.dsn_password": {
        "ja": "{key} のパスワード *** を復元できません。接続文字列を完全に入力してください。",
        "zh": "{key} 中的密码 *** 无法还原，请输入完整连接串。",
        "en": "The password *** in {key} cannot be restored; enter the full connection string.",
    },
    "issue.unwritable": {
        "ja": "{key}：値に ${{ が含まれています。.env の読み込み時に変数として展開されるため、そのままでは保存できません。",
        "zh": "{key}：值中包含 ${{，读取 .env 时会被当作变量展开，无法原样保存。",
        "en": "{key}: the value contains ${{, which is expanded as a variable when .env is read, so it cannot be saved as is.",
    },
    "other.typo": {
        "ja": "推薦サービスはこのキーを読みません。{suggestion} の書き間違いではありませんか？",
        "zh": "推荐服务不读取此键；是否拼写错误，应为 {suggestion}？",
        "en": "The recommender service does not read this key; did you mean {suggestion}?",
    },
    "other.unknown": {
        "ja": "推薦サービスはこのキーを読みません。",
        "zh": "推荐服务不读取此键。",
        "en": "The recommender service does not read this key.",
    },
    "external.OLLAMA_IMAGE": {
        "ja": "docker-compose.llm.yml が使う Ollama イメージ。推薦サービスは読みません",
        "zh": "docker-compose.llm.yml 使用的 Ollama 镜像，推荐服务不读取",
        "en": "Ollama image used by docker-compose.llm.yml; the recommender service does not read it",
    },

    # --- save and restore -------------------------------------------------------------
    "save.conflict": {
        "ja": "{path} は読み込み後に変更されています。再読み込みしてから保存してください。",
        "zh": "{path} 在加载之后被修改过，请重新加载后再保存。",
        "en": "{path} changed after it was loaded; reload before saving.",
    },
    "save.nothing": {
        "ja": "保存する変更がありません。",
        "zh": "没有需要保存的修改。",
        "en": "There is nothing to save.",
    },
    "save.blocked": {
        "ja": "保存を妨げるエラーがあります：{messages}",
        "zh": "存在阻止保存的错误：{messages}",
        "en": "Errors prevent saving: {messages}",
    },
    "save.needs_confirmation": {
        "ja": "高リスクの変更を含むため、確認後に保存してください：{labels}",
        "zh": "包含高风险修改，需要确认后才能保存：{labels}",
        "en": "High-risk changes need confirmation before saving: {labels}",
    },
    "restore.unknown": {
        "ja": "{name} という名前のバックアップはありません。",
        "zh": "没有名为 {name} 的备份。",
        "en": "There is no backup named {name}.",
    },
    "restore.conflict": {
        "ja": "{path} は読み込み後に変更されています。再読み込みしてから復元してください。",
        "zh": "{path} 在加载之后被修改过，请重新加载后再恢复。",
        "en": "{path} changed after it was loaded; reload before restoring.",
    },
    "restore.same": {
        "ja": "このバックアップは現在のファイルと同じため、復元の必要はありません。",
        "zh": "该备份与当前文件相同，无需恢复。",
        "en": "This backup is identical to the current file; there is nothing to restore.",
    },

    # --- cross-field rules (rules.py) ---------------------------------------------------
    "rule.audio_weight_zero": {
        "ja": "音声検索のマスタースイッチはオンですが、FUSION_WEIGHT_AUDIO が 0 のため音声ブランチは動きません。",
        "zh": "音频检索总开关已开启，但 FUSION_WEIGHT_AUDIO 为 0，音频分支不会运行。",
        "en": "Audio retrieval is on, but FUSION_WEIGHT_AUDIO is 0, so the audio branch does not run.",
    },
    "rule.audio_no_collection": {
        "ja": "音声検索がオンですが AUDIO_COLLECTION が空です。SemanticRetriever の初期化時に RuntimeError になります。",
        "zh": "音频检索已开启但 AUDIO_COLLECTION 为空，SemanticRetriever 初始化时会抛出 RuntimeError。",
        "en": "Audio retrieval is on but AUDIO_COLLECTION is empty; SemanticRetriever raises RuntimeError at start-up.",
    },
    "rule.fusion_sum": {
        "ja": "FUSION_WEIGHT_LYRICS + FUSION_WEIGHT_AUDIO = {total} です。1 でなければ SemanticRetriever の初期化時に RuntimeError になります。",
        "zh": "FUSION_WEIGHT_LYRICS + FUSION_WEIGHT_AUDIO = {total}，必须为 1，否则 SemanticRetriever 初始化时会抛出 RuntimeError。",
        "en": "FUSION_WEIGHT_LYRICS + FUSION_WEIGHT_AUDIO = {total}; it must be 1, or SemanticRetriever raises RuntimeError at start-up.",
    },
    "rule.audio_no_url": {
        "ja": "音声検索がオンですが AUDIO_EMBEDDING_BASE_URL が空です。CLAP クライアントの作成に失敗します。",
        "zh": "音频检索已开启但 AUDIO_EMBEDDING_BASE_URL 为空，创建 CLAP 客户端时会失败。",
        "en": "Audio retrieval is on but AUDIO_EMBEDDING_BASE_URL is empty; creating the CLAP client fails.",
    },
    "rule.audio_only": {
        "ja": "FUSION_WEIGHT_LYRICS が 0 です（音声のみ RAG）：順位は音声類似度で決まります。歌詞検索は引き続き実行され、歌詞だけにヒットした曲のスコアは 0、音声ブランチが結果を返さないときは歌詞の順位に切り替わります。",
        "zh": "FUSION_WEIGHT_LYRICS 为 0（纯音频 RAG）：按音频相似度排序；歌词检索仍会执行，只命中歌词的曲目得分为 0，音频分支没有结果时回退为按歌词排序。",
        "en": "FUSION_WEIGHT_LYRICS is 0 (audio-only RAG): ranking follows audio similarity. Lyrics retrieval still runs; tracks found only by lyrics score 0, and if the audio branch returns nothing the ranking falls back to lyrics.",
    },
    "rule.broken_clap": {
        "ja": "AUDIO_EMBEDDING_MODEL={model} はテキストタワーが崩壊しており、検索性能がランダム以下です。laion/larger_clap_general を使ってください。",
        "zh": "AUDIO_EMBEDDING_MODEL={model} 的文本塔已坍缩，检索效果低于随机；请使用 laion/larger_clap_general。",
        "en": "AUDIO_EMBEDDING_MODEL={model} has a collapsed text tower and retrieves below random; use laion/larger_clap_general.",
    },
    "rule.audio_ab_without_master": {
        "ja": "音声検索の A/B はオンですが、マスタースイッチがオフです。すべて control になり、A/B は効きません。",
        "zh": "音频检索 A/B 已开启，但总开关关闭：所有请求都是 control，A/B 不会生效。",
        "en": "Audio retrieval A/B is on but the master switch is off: every request is control and the A/B has no effect.",
    },
    "rule.effect_ab_without_master": {
        "ja": "Effect 再ランキングの A/B はオンですが、マスタースイッチがオフです。すべて control になり、A/B は効きません。",
        "zh": "Effect 重排 A/B 已开启，但总开关关闭：所有请求都是 control，A/B 不会生效。",
        "en": "Effect rerank A/B is on but the master switch is off: every request is control and the A/B has no effect.",
    },
    "rule.rerank_sum": {
        "ja": "個人化再ランキングの意味・曲・アーティストの重みの合計が {total} です。通常は 1 にします。",
        "zh": "个性化重排的语义、曲目、艺人权重之和为 {total}，通常应为 1。",
        "en": "The semantic, track and artist weights of the personalization rerank sum to {total}; they usually sum to 1.",
    },
    "rule.divisor_zero": {
        "ja": "{key} が 0 です。再ランキングまたは effect スコア計算でゼロ除算の例外が発生します。",
        "zh": "{key} 为 0，重排或 effect 打分时会除以 0 而抛出异常。",
        "en": "{key} is 0; reranking or effect scoring divides by zero and raises.",
    },
    "rule.divisor_negative": {
        "ja": "{key} が負の値です。対応するスコアの符号が反転し、通常は意図しない結果になります。",
        "zh": "{key} 为负数，对应的分数会反号，通常不是想要的结果。",
        "en": "{key} is negative; the matching score flips sign, which is rarely intended.",
    },
    "rule.llm_key_fallback": {
        "ja": "LLM_API_KEY が空のため、LLM は OPENAI_API_KEY を使います。",
        "zh": "LLM_API_KEY 为空，LLM 将使用 OPENAI_API_KEY。",
        "en": "LLM_API_KEY is empty, so the LLM uses OPENAI_API_KEY.",
    },
    "rule.llm_no_key": {
        "ja": "LLM は有効で、接続先 {url} はローカルではありませんが、使える API key がありません。",
        "zh": "LLM 已启用，地址 {url} 不是本机，但没有可用的 API key。",
        "en": "The LLM is enabled and {url} is not local, but no API key is available.",
    },
    "rule.embedding_key_fallback": {
        "ja": "EMBEDDING_API_KEY が空のため、歌詞ベクトルは OPENAI_API_KEY を使います。",
        "zh": "EMBEDDING_API_KEY 为空，歌词向量将使用 OPENAI_API_KEY。",
        "en": "EMBEDDING_API_KEY is empty, so lyrics embeddings use OPENAI_API_KEY.",
    },

    # --- experiment summary ----------------------------------------------------------------
    "exp.mode": {"ja": "検索モード", "zh": "检索模式", "en": "Retrieval mode"},
    "exp.mode.lyrics": {"ja": "歌詞のみ RAG", "zh": "纯歌词 RAG", "en": "Lyrics-only RAG"},
    "exp.mode.audio": {
        "ja": "音声のみ RAG（歌詞 {lyrics} / 音声 {audio}）",
        "zh": "纯音频 RAG（歌词 {lyrics} / 音频 {audio}）",
        "en": "Audio-only RAG (lyrics {lyrics} / audio {audio})",
    },
    "exp.mode.hybrid": {
        "ja": "ハイブリッド RAG（歌詞 {lyrics} / 音声 {audio}）",
        "zh": "混合 RAG（歌词 {lyrics} / 音频 {audio}）",
        "en": "Hybrid RAG (lyrics {lyrics} / audio {audio})",
    },
    "exp.mode.ab": {
        "ja": "。A/B 中は treatment のみで、control は歌詞のみ",
        "zh": "；A/B 中仅 treatment 使用，control 为纯歌词",
        "en": "; under A/B only treatment uses it, control is lyrics-only",
    },
    "exp.audio": {"ja": "音声検索", "zh": "音频检索", "en": "Audio retrieval"},
    "exp.effect": {"ja": "Effect 再ランキング", "zh": "Effect 重排", "en": "Effect rerank"},
    "exp.off": {"ja": "オフ（すべて control）", "zh": "关闭（全部 control）", "en": "Off (all control)"},
    "exp.on": {"ja": "オン（すべて treatment）", "zh": "开启（全部 treatment）", "en": "On (all treatment)"},
    "exp.split": {
        "ja": "A/B 振り分け：treatment {treatment} / control {control}",
        "zh": "A/B 分流：treatment {treatment} / control {control}",
        "en": "A/B split: treatment {treatment} / control {control}",
    },
    "exp.audio_broken": {
        "ja": "⛔ 設定エラー：SemanticRetriever を初期化できず、推薦サービスの起動に失敗します（検証結果を参照）",
        "zh": "⛔ 配置错误：SemanticRetriever 无法初始化，推荐服务会启动失败（见校验结果）",
        "en": "⛔ Misconfigured: SemanticRetriever cannot start, so the recommender service fails to start (see the checks)",
    },
    "exp.audio_weight_zero": {
        "ja": "マスタースイッチはオンですが、音声の重みが 0 のため実際には動きません（すべて control）",
        "zh": "总开关开启，但音频权重为 0，实际不运行（全部 control）",
        "en": "Master switch on, but the audio weight is 0, so it does not run (all control)",
    },
    "exp.audio_weights": {
        "ja": "；treatment の融合の重み 歌詞 {lyrics} / 音声 {audio}",
        "zh": "；treatment 融合权重 歌词 {lyrics} / 音频 {audio}",
        "en": "; treatment fusion weights lyrics {lyrics} / audio {audio}",
    },
    "exp.effect_weights": {
        "ja": "；effect の重み {effect}、探索の重み {explore}",
        "zh": "；effect 权重 {effect}，探索权重 {explore}",
        "en": "; effect weight {effect}, exploration weight {explore}",
    },

    # --- connection checks (checks.py) -------------------------------------------------------
    "target.db": {"ja": "データベース", "zh": "数据库", "en": "Database"},
    "target.chroma": {"ja": "Chroma", "zh": "Chroma", "en": "Chroma"},
    "target.llm": {"ja": "LLM", "zh": "LLM", "en": "LLM"},
    "target.embedding": {"ja": "歌詞ベクトル", "zh": "歌词向量", "en": "Lyrics embedding"},
    "target.audio": {"ja": "CLAP 音声ベクトル", "zh": "CLAP 音频向量", "en": "CLAP audio embedding"},
    "target.spotify": {"ja": "Spotify 設定", "zh": "Spotify 配置", "en": "Spotify settings"},
    "target.recommender": {"ja": "推薦サービス", "zh": "推荐服务", "en": "Recommender service"},
    "check.db_no_table": {
        "ja": "接続しましたが、alembic_version_recommender テーブルがありません。マイグレーションが未実行です。",
        "zh": "已连接，但没有 alembic_version_recommender 表：尚未执行迁移。",
        "en": "Connected, but there is no alembic_version_recommender table: migrations have not run.",
    },
    "check.db_behind": {
        "ja": "接続しました。マイグレーションのバージョンは {current}、コードの head は {head} です。alembic upgrade head が必要です。",
        "zh": "已连接；迁移版本 {current}，代码 head 为 {head}，需要 alembic upgrade head。",
        "en": "Connected; the database is at {current} but the code's head is {head}: run alembic upgrade head.",
    },
    "check.db_ok": {
        "ja": "接続しました。マイグレーションのバージョンは {current}（head）です。",
        "zh": "已连接；迁移版本 {current}（head）。",
        "en": "Connected; migrations are at {current} (head).",
    },
    "check.lyrics": {"ja": "歌詞", "zh": "歌词", "en": "Lyrics"},
    "check.audio": {"ja": "音声", "zh": "音频", "en": "Audio"},
    "check.collection_missing": {
        "ja": "{label} `{name}` が存在しないか、開けません：{error}",
        "zh": "{label} `{name}` 不存在或无法打开：{error}",
        "en": "{label} `{name}` does not exist or cannot be opened: {error}",
    },
    "check.collection_mismatch": {
        "ja": "{label} `{name}`（{count} 件）のメタデータが設定と一致しません。{consequence}：{mismatches}",
        "zh": "{label} `{name}`（{count} 条）metadata 与配置不一致，{consequence}：{mismatches}",
        "en": "{label} `{name}` ({count} items): metadata does not match the settings; {consequence}: {mismatches}",
    },
    "check.strict_disables": {
        "ja": "厳密検証がオンのため、この経路の検索は無効になります",
        "zh": "严格校验开启，该路检索会被禁用",
        "en": "strict validation is on, so this retrieval path is disabled",
    },
    "check.lenient_uses": {
        "ja": "厳密検証がオフのため、そのまま使われます",
        "zh": "严格校验关闭，仍会使用",
        "en": "strict validation is off, so it is still used",
    },
    "check.collection_ok": {
        "ja": "{label} `{name}`：{count} 件、メタデータ一致",
        "zh": "{label} `{name}`：{count} 条，metadata 一致",
        "en": "{label} `{name}`: {count} items, metadata matches",
    },
    "check.chroma_no_dir": {
        "ja": "ローカルディレクトリ {path} が存在しません（CHROMA_HOST が空のときに使われます）。",
        "zh": "本地目录 {path} 不存在（CHROMA_HOST 为空时使用）。",
        "en": "The local directory {path} does not exist (used when CHROMA_HOST is empty).",
    },
    "check.chroma_connected": {
        "ja": "{where} に接続しました。{details}",
        "zh": "已连接 {where}。{details}",
        "en": "Connected to {where}. {details}",
    },
    "check.llm_disabled": {"ja": "LLM は無効です。", "zh": "LLM 未启用。", "en": "The LLM is disabled."},
    "check.llm_rejected": {
        "ja": "{base} が API key を拒否しました（HTTP {status}）。",
        "zh": "{base} 拒绝了 API key（HTTP {status}）。",
        "en": "{base} rejected the API key (HTTP {status}).",
    },
    "check.llm_ok": {
        "ja": "{base} は利用可能で、モデル `{model}` が見つかりました。",
        "zh": "{base} 可用，模型 `{model}` 已找到。",
        "en": "{base} is reachable and lists the model `{model}`.",
    },
    "check.llm_missing_model": {
        "ja": "{base} には接続できますが、/models に `{model}` がありません（あるもの：{listed}）。llama.cpp では --alias と一致させてください。",
        "zh": "{base} 可以连接，但 /models 中没有 `{model}`（有：{listed}）。llama.cpp 需与 --alias 一致。",
        "en": "{base} is reachable but /models does not list `{model}` (it lists: {listed}). With llama.cpp it must match --alias.",
    },
    "check.dimension_mismatch": {
        "ja": "`{model}` は {actual} 次元を返しましたが、設定は {expected} 次元です。検索時に次元不一致のエラーになります。",
        "zh": "`{model}` 返回 {actual} 维，配置为 {expected} 维，检索时会报维度不一致。",
        "en": "`{model}` returns {actual} dimensions but {expected} are configured; retrieval fails with a dimension mismatch.",
    },
    "check.embedder_ok": {
        "ja": "`{model}` は利用可能で、{actual} 次元を返しました。",
        "zh": "`{model}` 可用，返回 {actual} 维。",
        "en": "`{model}` works and returns {actual} dimensions.",
    },
    "check.audio_disabled": {"ja": "音声検索は無効です。", "zh": "音频检索未启用。", "en": "Audio retrieval is disabled."},
    "check.spotify_no_id": {
        "ja": "SPOTIFY_CLIENT_ID が未設定", "zh": "SPOTIFY_CLIENT_ID 未设置", "en": "SPOTIFY_CLIENT_ID is not set",
    },
    "check.spotify_no_secret": {
        "ja": "SPOTIFY_CLIENT_SECRET が未設定",
        "zh": "SPOTIFY_CLIENT_SECRET 未设置",
        "en": "SPOTIFY_CLIENT_SECRET is not set",
    },
    "check.spotify_bad_path": {
        "ja": "コールバックのパス {path} が /v1/spotify/callback ではありません",
        "zh": "回调路径 {path} 不是 /v1/spotify/callback",
        "en": "the callback path {path} is not /v1/spotify/callback",
    },
    "check.spotify_bad_host": {
        "ja": "コールバックのアドレス {redirect} が推薦サービス {service} と一致しません",
        "zh": "回调地址 {redirect} 与推荐服务 {service} 不一致",
        "en": "the callback address {redirect} does not match the recommender service at {service}",
    },
    "check.spotify_problems": {
        "ja": "{problems}。（設定のみ確認し、OAuth は行いません）",
        "zh": "{problems}。（只检查配置，不发起 OAuth）",
        "en": "{problems}. (Settings only; no OAuth is attempted)",
    },
    "check.spotify_ok": {
        "ja": "Client ID/Secret は設定済みで、コールバックのアドレスは推薦サービスと一致しています。（設定のみ確認）",
        "zh": "Client ID/Secret 已设置，回调地址与推荐服务一致。（只检查配置）",
        "en": "Client ID and secret are set and the callback matches the recommender service. (Settings only)",
    },
    "check.recommender_ok": {
        "ja": "{url} は稼働中です。.env の変更は再起動後に反映されます。",
        "zh": "{url} 正在运行。修改 .env 后需重启才会生效。",
        "en": "{url} is running. Changes to .env take effect after a restart.",
    },
    "check.recommender_down": {
        "ja": "{url} が /healthz に応答しません（未起動か、アドレスが違います）。",
        "zh": "{url} 未响应 /healthz（未启动，或地址不对）。",
        "en": "{url} does not answer /healthz (not started, or the wrong address).",
    },

    # --- page: header and guide ------------------------------------------------------------
    "page.title": {"ja": "# TAN Recommender 設定管理", "zh": "# TAN Recommender 配置管理", "en": "# TAN Recommender settings"},
    "page.reload": {"ja": "再読み込み", "zh": "重新加载", "en": "Reload"},
    "service.running": {
        "ja": "推薦サービス：🟢 稼働中（`{url}`）",
        "zh": "推荐服务：🟢 运行中（`{url}`）",
        "en": "Recommender service: 🟢 running (`{url}`)",
    },
    "service.down": {
        "ja": "推薦サービス：⚪ 応答なし（`{url}`）",
        "zh": "推荐服务：⚪ 未响应（`{url}`）",
        "en": "Recommender service: ⚪ not responding (`{url}`)",
    },
    "header.missing": {
        "ja": "⚠️ ファイルがありません。保存時に新規作成します",
        "zh": "⚠️ 文件不存在，保存时会新建",
        "en": "⚠️ The file does not exist; saving creates it",
    },
    "header.file": {"ja": "**設定ファイル**：", "zh": "**配置文件**：", "en": "**Settings file**: "},
    "header.counts": {
        "ja": "現在のファイル：⛔ エラー {error} · ⚠️ 警告 {warning} · ℹ️ 情報 {info}",
        "zh": "当前文件：⛔ 错误 {error} · ⚠️ 警告 {warning} · ℹ️ 提示 {info}",
        "en": "Current file: ⛔ {error} errors · ⚠️ {warning} warnings · ℹ️ {info} notes",
    },
    "header.restart": {
        "ja": "保存した値は推薦サービスの再起動後に使われます。他の場所で `.env` を変更したときは「再読み込み」を押してください。",
        "zh": "保存后需重启推荐服务才会使用新值。在其他地方修改过 `.env` 时，请点击“重新加载”。",
        "en": "Saved values take effect when the recommender service restarts. If `.env` was changed elsewhere, click “Reload”.",
    },
    "quickstart.title": {
        "ja": "クイックスタート：プリセットから入力",
        "zh": "快速开始：从预设填充",
        "en": "Quick start: fill in from a preset",
    },
    "quickstart.guide": {
        "ja": (
            "**初めて設定するとき、または環境ごと切り替えるとき（ローカル / OpenAI）**："
            "下でプリセットを選び、採用する項目にチェックを入れて「フォームに入力」を押します。\n\n"
            "**個々の項目を調整するとき**：各項目の下に説明・既定値・現在の出どころがあり、"
            "その下のボタンはよく使う値で、押すとそのまま入力されます。"
            "全パラメータの一覧は「パラメータ説明」タブにあり、検索できます。\n\n"
            "**保存する前に**：「接続チェック」タブで、フォームの値を使ってデータベース・Chroma・LLM などに"
            "接続できるか確認できます。ページ下部に保存待ちの変更が一覧され、保存前に自動でバックアップします。"
            "保存後、推薦サービスを再起動すると反映されます。"
        ),
        "zh": (
            "**第一次配置，或要整体切换环境（本地 / OpenAI）时**：在下面选一个预设，"
            "勾选要采用的项后点“填入表单”。\n\n"
            "**调整单个配置项时**：每项下方有说明、默认值和当前来源；下方的按钮是常用值，点一下即可填入。"
            "完整的参数列表在“参数说明”标签页，可以搜索。\n\n"
            "**保存前**：可以在“连接检查”标签页用表单中的值测试数据库、Chroma、LLM 等是否可用。"
            "页面底部列出所有待保存的修改，保存前自动备份；保存后重启推荐服务生效。"
        ),
        "en": (
            "**Setting up for the first time, or switching the whole environment (local / OpenAI)**: "
            "pick a preset below, tick the items to adopt and click “Fill in the form”.\n\n"
            "**Adjusting one setting**: each setting shows its description, default and current source; "
            "the buttons under it are common values that fill it in with one click. "
            "The “Reference” tab lists every setting and can be searched.\n\n"
            "**Before saving**: the “Connection checks” tab tests the database, Chroma, the LLM and more "
            "with the values in the form. Pending changes are listed at the bottom of the page and the "
            "file is backed up before saving; restart the recommender service to apply them."
        ),
    },
    "preset.label": {"ja": "プリセット", "zh": "预设", "en": "Preset"},
    "preset.info": {
        "ja": "リポジトリの設定例（.env.*.example）。フォームに入力するだけで、直接は保存しません。プリセットで空の秘密情報はスキップされ、あなたのキーは消えません。",
        "zh": "仓库中的示例配置（.env.*.example）。只填入表单，不会直接保存；预设中为空的密钥会被跳过，不会清空你的密钥。",
        "en": "The example configurations in the repository (.env.*.example). They only fill in the form and are never saved directly; secrets left empty in a preset are skipped, so your keys stay.",
    },
    "preset.rag-lyrics": {
        "ja": "検索モード · 歌詞のみ RAG",
        "zh": "检索模式 · 纯歌词 RAG",
        "en": "Retrieval mode · lyrics-only RAG",
    },
    "preset.rag-audio": {
        "ja": "検索モード · 音声のみ RAG",
        "zh": "检索模式 · 纯音频 RAG",
        "en": "Retrieval mode · audio-only RAG",
    },
    "preset.rag-hybrid": {
        "ja": "検索モード · ハイブリッド RAG（歌詞 + 音声）",
        "zh": "检索模式 · 混合 RAG（歌词 + 音频）",
        "en": "Retrieval mode · hybrid RAG (lyrics + audio)",
    },
    "preset.note.rag-lyrics": {
        "ja": (
            "CLAP 音声ブランチをオフにし（AUDIO_RETRIEVAL_ENABLED=false）、歌詞ベクトルだけで検索します。"
            "CLAP サービスと音声コレクションは不要です。音声の A/B もオフにします。"
            "変更するのはこれらの項目だけで、他の設定はそのままです。"
        ),
        "zh": (
            "关闭 CLAP 音频分支（AUDIO_RETRIEVAL_ENABLED=false），只用歌词向量检索，"
            "不需要 CLAP 服务和音频 collection；同时关闭音频 A/B。只改这几项，其他配置不变。"
        ),
        "en": (
            "Turns the CLAP audio branch off (AUDIO_RETRIEVAL_ENABLED=false) and retrieves with "
            "lyrics vectors alone; no CLAP service or audio collection is needed. Audio A/B is "
            "turned off too. Only these keys change; everything else stays."
        ),
    },
    "preset.note.rag-audio": {
        "ja": (
            "音声ブランチをオンにし、融合の重みを 歌詞 0 / 音声 1 にします。順位は CLAP の音声類似度だけで"
            "決まり、音声の A/B はオフ（すべてのリクエストがこのモード）になります。"
            "歌詞検索は引き続き実行されます：歌詞だけにヒットした曲のスコアは 0 になり、"
            "音声ブランチが結果を返さないときは歌詞の順位に自動で切り替わります。"
            "事前に本リポジトリの CLAP サービスを起動し、audio_vdb_builder で音声コレクションを構築しておく必要があります。"
            "AUDIO_COLLECTION と CLAP サービス URL は、現在空の場合だけ既定でチェックされます。"
        ),
        "zh": (
            "开启音频分支，融合权重设为 歌词 0 / 音频 1：排序完全由 CLAP 音频相似度决定，"
            "并关闭音频 A/B（全部请求使用该模式）。歌词检索仍会执行：只命中歌词的曲目得分为 0，"
            "音频分支没有结果时自动回退为按歌词排序。需要先启动本仓库的 CLAP 服务，"
            "并用 audio_vdb_builder 构建音频 collection；AUDIO_COLLECTION 和 CLAP 服务地址只在当前为空时才默认勾选。"
        ),
        "en": (
            "Turns the audio branch on with fusion weights lyrics 0 / audio 1: ranking comes from "
            "CLAP audio similarity alone, and audio A/B is turned off (every request uses this "
            "mode). Lyrics retrieval still runs: tracks found only by lyrics score 0, and if the "
            "audio branch returns nothing the ranking falls back to lyrics. Needs "
            "this repository's CLAP service running and an audio collection built with "
            "audio_vdb_builder; "
            "AUDIO_COLLECTION and the CLAP service URL are ticked by default only when empty."
        ),
    },
    "preset.note.rag-hybrid": {
        "ja": (
            "音声ブランチをオンにし、融合の重みを 歌詞 0.5 / 音声 0.5 にして、音声の A/B をオフ"
            "（すべてのリクエストがハイブリッド検索）にします。CLAP サービスと音声コレクションが必要です。"
            "AUDIO_COLLECTION と CLAP サービス URL は、現在空の場合だけ既定でチェックされます。"
            "どちらかを重視したいときは「音声検索と融合」で重みを調整してください。"
        ),
        "zh": (
            "开启音频分支，融合权重 歌词 0.5 / 音频 0.5，并关闭音频 A/B（全部请求使用混合检索）。"
            "需要 CLAP 服务和音频 collection；AUDIO_COLLECTION 和 CLAP 服务地址只在当前为空时才默认勾选。"
            "想偏重某一路时，可在“音频检索与融合”中调整权重。"
        ),
        "en": (
            "Turns the audio branch on with fusion weights lyrics 0.5 / audio 0.5 and audio A/B "
            "off (every request uses hybrid retrieval). Needs the CLAP service and an audio "
            "collection; AUDIO_COLLECTION and the CLAP service URL are ticked by default only "
            "when empty. To favour one side, adjust the weights under “Audio retrieval and fusion”."
        ),
    },
    "preset.note.file": {
        "ja": "`{file}`：{description}。接続とモデルの設定を含む完全な構成です。",
        "zh": "`{file}`：{description}。完整配置，会涉及连接与模型等多项设置。",
        "en": "`{file}`: {description}. A whole configuration, including connections and models.",
    },
    "preset.apply": {"ja": "フォームに入力", "zh": "填入表单", "en": "Fill in the form"},
    "preset.items": {
        "ja": "フォームの現在値と異なる項目（チェックした項目が入力されます）",
        "zh": "与表单当前值不同的项（勾选的项会被填入）",
        "en": "Items that differ from the form (ticked items are filled in)",
    },
    "preset.applied": {
        "ja": "{count} 項目をフォームに入力しました。ページ下部で確認してから保存してください。",
        "zh": "已把 {count} 项填入表单，请在页面底部确认后保存。",
        "en": "Filled in {count} items; review them at the bottom of the page, then save.",
    },

    # --- page: overview, issues, tabs -----------------------------------------------------------
    "overview.title": {"ja": "### 実験の概要", "zh": "### 实验总览", "en": "### Experiments"},
    "overview.title_pending": {
        "ja": "### 実験の概要（未保存の変更を含む）",
        "zh": "### 实验总览（含未保存的修改）",
        "en": "### Experiments (with unsaved changes)",
    },
    "overview.headers": {"ja": "| 実験 | 状態 |", "zh": "| 实验 | 生效状态 |", "en": "| Experiment | State |"},
    "issues.title": {"ja": "### 検証結果", "zh": "### 校验结果", "en": "### Checks"},
    "issues.title_pending": {
        "ja": "### 検証結果（未保存の変更を含む）",
        "zh": "### 校验结果（含未保存的修改）",
        "en": "### Checks (with unsaved changes)",
    },
    "issues.none": {"ja": "問題は見つかりませんでした。", "zh": "没有发现问题。", "en": "No problems found."},
    "tab.settings": {"ja": "設定項目", "zh": "配置项", "en": "Settings"},
    "tab.reference": {"ja": "パラメータ説明", "zh": "参数说明", "en": "Reference"},
    "tab.checks": {"ja": "接続チェック", "zh": "连接检查", "en": "Connection checks"},
    "tab.backups": {"ja": "バックアップと復元", "zh": "备份与恢复", "en": "Backups"},
    "tab.other": {"ja": "その他のキー", "zh": "其他键", "en": "Other keys"},
    "advanced": {"ja": "詳細設定（{count}）", "zh": "高级选项（{count}）", "en": "Advanced ({count})"},
    "link_weights": {
        "ja": "連動：歌詞の重み + 音声の重み = 1",
        "zh": "联动：歌词权重 + 音频权重 = 1",
        "en": "Linked: lyrics weight + audio weight = 1",
    },

    # --- page: fields -------------------------------------------------------------------------------
    "field.clear": {"ja": "空にする", "zh": "清空", "en": "Clear"},
    "field.default": {"ja": "既定値：{value}", "zh": "默认：{value}", "en": "Default: {value}"},
    "field.source": {"ja": "現在の出どころ：{source}", "zh": "当前来源：{source}", "en": "Source: {source}"},
    "field.line": {"ja": "（{line} 行目）", "zh": "（第 {line} 行）", "en": " (line {line})"},
    "field.effective": {
        "ja": "実際の値：{value}（{env} から）",
        "zh": "实际生效：{value}（来自 {env}）",
        "en": "In effect: {value} (from {env})",
    },
    "field.process_env": {
        "ja": "プロセスの環境変数で決まるため、.env を変更しても反映されません",
        "zh": "由进程环境变量决定，修改 .env 不会生效",
        "en": "Set by the process environment; changing .env has no effect",
    },
    "field.depends": {"ja": "「{label}」をオンにする必要があります", "zh": "需先开启“{label}”", "en": "Needs “{label}” on"},
    "field.invalid": {"ja": "⛔ 不正な値：{error}", "zh": "⛔ 值无效：{error}", "en": "⛔ Invalid: {error}"},
    "field.secret_placeholder": {
        "ja": "{display}。空欄なら変更しません",
        "zh": "{display}；留空表示不修改",
        "en": "{display}; leave empty to keep it",
    },
    "placeholder.fallback": {"ja": "空欄なら {env} を使用", "zh": "留空则使用 {env}", "en": "Empty: uses {env}"},
    "placeholder.unset": {"ja": "空欄なら未設定", "zh": "留空表示不设置", "en": "Empty: not set"},
    "placeholder.default": {"ja": "既定値：{value}", "zh": "默认：{value}", "en": "Default: {value}"},
    "quick.prefix": {"ja": "よく使う値", "zh": "常用值", "en": "Common values"},
    "quick.default": {"ja": "既定値 {value}", "zh": "默认 {value}", "en": "Default {value}"},
    "quick.fallback": {"ja": "空欄 · {env} を使用", "zh": "留空 · 使用 {env}", "en": "Empty · uses {env}"},

    # --- page: reference tab ----------------------------------------------------------------------------
    "reference.intro": {
        "ja": "すべての設定項目の説明・既定値・よく使う値です（中国語の原文は `settings.py`、`.env.example` も同じ内容から生成）。右上の検索欄で名前や環境変数を検索できます。",
        "zh": "所有配置项的说明、默认值和常用值，与 `.env.example` 同源（`settings.py`）。可以用右上角的搜索框按名称或环境变量查找。",
        "en": "Every setting with its description, default and common values (the Chinese originals are in `settings.py`, which `.env.example` is also generated from). Search by name or environment variable with the box at the top right.",
    },
    "reference.headers": {
        "ja": "グループ|名前|環境変数|既定値|よく使う値|説明",
        "zh": "分组|名称|环境变量|默认值|常用值|说明",
        "en": "Group|Name|Environment variable|Default|Common values|Description",
    },
    "reference.advanced": {"ja": "（詳細）", "zh": "（高级）", "en": " (advanced)"},
    "reference.aliases": {"ja": "（別名 {aliases}）", "zh": "（别名 {aliases}）", "en": " (alias {aliases})"},
    "reference.fallback": {"ja": "空のときは {env} を使います。", "zh": "为空时使用 {env}。", "en": "Empty: uses {env}."},
    "reference.depends": {"ja": "「{label}」をオンにする必要があります。", "zh": "需先开启“{label}”。", "en": "Needs “{label}” on."},
    "reference.high_risk": {
        "ja": "高リスク：データベースまたはベクトルコレクションと一致させる必要があります。",
        "zh": "高风险：须与数据库或向量 collection 一致。",
        "en": "High risk: must match the database or vector collection.",
    },
    "reference.example": {"ja": "{value}（{note}）", "zh": "{value}（{note}）", "en": "{value} ({note})"},

    # --- page: checks, backups, other keys -----------------------------------------------------------
    "checks.intro": {
        "ja": "フォームの値（未保存の変更を含む）で各依存先に接続します。読み取りのみで、コレクションの作成やデータベースへの書き込みはしません。LLM は `/models` のみを要求するため、生成の料金は発生しません。",
        "zh": "用表单中的值（含未保存的修改）连接各个依赖。只读取，不创建 collection、不写数据库；LLM 只请求 `/models`，不产生生成费用。",
        "en": "Connects to each dependency with the values in the form, unsaved changes included. Read-only: no collection is created and nothing is written to the database; the LLM is only asked for `/models`, so no generation is billed.",
    },
    "checks.all": {"ja": "すべてチェック", "zh": "全部检查", "en": "Check all"},
    "checks.lead": {
        "ja": "フォームの値（未保存の変更を含む）を使っています。",
        "zh": "使用表单中的值，包括尚未保存的修改。",
        "en": "Uses the values in the form, including unsaved changes.",
    },
    "checks.headers": {"ja": "| 結果 | チェック | 説明 |", "zh": "| 结果 | 检查 | 说明 |", "en": "| Result | Check | Details |"},
    "backups.intro": {
        "ja": "保存のたびに、元のファイルを `.env.bak/` にバックアップします（最新 20 件を保持）。バックアップを選ぶと、復元したときの変化を確認できます。",
        "zh": "每次保存前都会把原文件备份到 `.env.bak/`（保留最近 20 份）。选择一个备份可以查看恢复后会有哪些变化。",
        "en": "Each save first backs up the file to `.env.bak/` (the latest 20 are kept). Pick a backup to see what restoring it would change.",
    },
    "backups.label": {"ja": "バックアップ", "zh": "备份", "en": "Backup"},
    "backups.restore": {"ja": "このバックアップを復元", "zh": "恢复此备份", "en": "Restore this backup"},
    "backups.choice": {
        "ja": "{name}（{modified}、{size} バイト）",
        "zh": "{name}（{modified}，{size} 字节）",
        "en": "{name} ({modified}, {size} bytes)",
    },
    "backups.pick_first": {"ja": "先にバックアップを選んでください。", "zh": "请先选择一个备份。", "en": "Pick a backup first."},
    "backups.restored_toast": {"ja": "{name} から復元しました。", "zh": "已从 {name} 恢复。", "en": "Restored from {name}."},
    "restore.title": {
        "ja": "### `{name}` を復元したときの変化（{count}）",
        "zh": "### 恢复 `{name}` 会带来的变化（{count}）",
        "en": "### What restoring `{name}` changes ({count})",
    },
    "restore.headers": {
        "ja": "| 操作 | キー | 現在の値 | 復元後 |",
        "zh": "| 操作 | 键 | 当前值 | 恢复后 |",
        "en": "| Change | Key | Now | After restoring |",
    },
    "restore.same_values": {
        "ja": "キーと値は現在のファイルと同じです（コメントや書式は異なる場合があります）。",
        "zh": "键值与当前文件相同（注释或格式可能不同）。",
        "en": "Same keys and values as the current file (comments or formatting may differ).",
    },
    "restore.after": {
        "ja": "復元後の検証：⛔ エラー {error} · ⚠️ 警告 {warning} · ℹ️ 情報 {info}",
        "zh": "恢复后的校验：⛔ 错误 {error} · ⚠️ 警告 {warning} · ℹ️ 提示 {info}",
        "en": "After restoring: ⛔ {error} errors · ⚠️ {warning} warnings · ℹ️ {info} notes",
    },
    "restore.note": {
        "ja": "復元の前に現在のファイルをバックアップし、フォームの未保存の変更は破棄します。",
        "zh": "恢复会先备份当前文件，并丢弃表单中未保存的修改。",
        "en": "Restoring first backs up the current file and discards unsaved changes in the form.",
    },
    "other.intro": {
        "ja": "`.env` のうち、推薦サービスの Settings で読まれないキーです。ページ下部の「削除するキー」で削除できます。",
        "zh": "`.env` 中不经过推荐服务 Settings 读取的键。可以在页面底部的“删除的键”中移除。",
        "en": "Keys in `.env` that the recommender service's Settings do not read. Remove them with “Keys to remove” at the bottom of the page.",
    },
    "other.headers": {"ja": "キー|値|行|説明", "zh": "键|值|行|说明", "en": "Key|Value|Line|Note"},
    "other.unknown_label": {"ja": "認識されないキー", "zh": "未识别的键", "en": "Unrecognised keys"},
    "other.external_label": {"ja": "他のコンポーネントが使うキー", "zh": "其他组件使用的键", "en": "Keys used by other components"},

    # --- page: pending changes and saving -----------------------------------------------------------
    "pending.none": {
        "ja": "### 保存待ちの変更\n\n未保存の変更はありません。",
        "zh": "### 待保存的修改\n\n没有未保存的修改。",
        "en": "### Pending changes\n\nNo unsaved changes.",
    },
    "pending.title": {"ja": "### 保存待ちの変更（{count}）", "zh": "### 待保存的修改（{count}）", "en": "### Pending changes ({count})"},
    "pending.headers": {
        "ja": "| 操作 | キー | 変更前 | 変更後 | 備考 |",
        "zh": "| 操作 | 键 | 原值 | 新值 | 说明 |",
        "en": "| Change | Key | Before | After | Note |",
    },
    "kind.add": {"ja": "追加", "zh": "新增", "en": "Add"},
    "kind.change": {"ja": "変更", "zh": "修改", "en": "Change"},
    "kind.remove": {"ja": "削除", "zh": "删除", "en": "Remove"},
    "pending.stale": {
        "ja": "⛔ `.env` が他の場所で変更されました。先に「再読み込み」を押してください（未保存の変更は失われます）。",
        "zh": "⛔ `.env` 已在其他地方被修改。请先点击“重新加载”，未保存的修改会丢失。",
        "en": "⛔ `.env` was changed elsewhere. Click “Reload” first; unsaved changes will be lost.",
    },
    "pending.blocking": {
        "ja": "⛔ **次の問題により保存できません：**",
        "zh": "⛔ **以下问题阻止保存：**",
        "en": "⛔ **These problems prevent saving:**",
    },
    "pending.high_risk": {
        "ja": "⚠️ **高リスクの変更を含みます**：{labels}。これらの値はデータベースまたはベクトルコレクションと一致している必要があります",
        "zh": "⚠️ **包含高风险修改**：{labels}。这些值必须与数据库或向量 collection 一致",
        "en": "⚠️ **Includes high-risk changes**: {labels}. These values must match the database or vector collection",
    },
    "pending.confirmed": {"ja": "（確認済み）。", "zh": "，已确认。", "en": " (confirmed)."},
    "pending.confirm_first": {
        "ja": "。確認のチェックを入れてから保存してください。",
        "zh": "，请勾选确认后再保存。",
        "en": "; tick the confirmation before saving.",
    },
    "remove_keys.label": {"ja": "削除するキー", "zh": "删除的键", "en": "Keys to remove"},
    "remove_keys.info": {
        "ja": ".env からこれらの行を削除します。推薦サービスの対応する設定は既定値に戻ります",
        "zh": "从 .env 中删除这些行；推荐服务的对应配置恢复为默认值",
        "en": "Deletes these lines from .env; the matching settings return to their defaults",
    },
    "migrate": {"ja": "別名を正式名に変更", "zh": "把别名改为规范名", "en": "Rename aliases to canonical names"},
    "confirm": {"ja": "高リスクの変更を確認しました", "zh": "我已确认高风险修改", "en": "I have checked the high-risk changes"},
    "save": {"ja": "保存", "zh": "保存", "en": "Save"},
    "saved.toast": {"ja": "{count} 件の変更を保存しました。", "zh": "已保存 {count} 项修改。", "en": "Saved {count} changes."},
    "saved.action": {"ja": "{count} 件の変更を保存しました", "zh": "已保存 {count} 项修改", "en": "Saved {count} changes"},
    "saved.restored": {"ja": "`{name}` から復元しました", "zh": "已从 `{name}` 恢复", "en": "Restored from `{name}`"},
    "saved.backup": {
        "ja": "。元のファイルは `{name}` にバックアップしました",
        "zh": "，原文件备份为 `{name}`",
        "en": "; the old file is backed up as `{name}`",
    },
    "saved.running": {
        "ja": "推薦サービスは稼働中です。`recommender_start.bat`（`--reload-include .env`）で起動した場合は自動で再起動し、それ以外は手動で再起動してください",
        "zh": "推荐服务正在运行：用 `recommender_start.bat`（`--reload-include .env`）启动的会自动重启，否则请手动重启",
        "en": "The recommender service is running: if it was started with `recommender_start.bat` (`--reload-include .env`) it restarts by itself, otherwise restart it",
    },
    "saved.next_start": {
        "ja": "推薦サービスの次回起動時に反映されます",
        "zh": "推荐服务下次启动时生效",
        "en": "The recommender service picks it up when it next starts",
    },
    "saved.no_keys": {"ja": "キーと値の変更なし", "zh": "无键值变化", "en": "no key changed"},
    "saved.banner": {
        "ja": "✅ **{action}**{backup}。{restart}。対象：{keys}",
        "zh": "✅ **{action}**{backup}。{restart}。涉及：{keys}",
        "en": "✅ **{action}**{backup}. {restart}. Keys: {keys}",
    },
}
