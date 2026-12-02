# 交付契约 — builder → `TAN_recommender`

- **性质**：现行权威。本仓库交给上游的一切，以本文为准；与交接快照、调研记录冲突时以本文为准。
- **最后核对**：2026-10-05（本仓库 `d21db60`；上游 `c6df780`，§1 校验字段、§2.2 track id 解析顺序、§7 配置键均与 `25af203` 时一致）
- **变更规则**：见 §6。任何一条的变化都必须同时改本文。

上游在 `/decide` 链路上只从两处接触本仓库：**一个 Chroma collection**、**一个 query embedding endpoint**。
接缝是上游的 `SemanticRetriever`（`application/recommendation_v2/retrieval.py`），它之后的一切
消费的都是 `RetrievedCandidate`，与 store 无关。

---

## 1. Collection 级契约

上游 `chroma_store.py:_validate_collection_metadata` 在 `VECTOR_COLLECTION_STRICT_VALIDATION=true`
时逐项比对下列 key，任一不符即判定该 store 不可用（记录 ERROR，该分支降级，不会阻止服务启动）。

| key | 当前值 | 上游对应配置 |
|---|---|---|
| `hnsw:space` | `cosine` | 固定 |
| `embedding_provider` | `laion-clap` | `AUDIO_EMBEDDING_PROVIDER` |
| `embedding_model` | `laion/larger_clap_general` | `AUDIO_EMBEDDING_MODEL` |
| `embedding_model_version` | `""`（空串，不是缺失） | `AUDIO_EMBEDDING_MODEL_VERSION` |
| `prompt_version` | `v1` | `AUDIO_PROMPT_VERSION` |
| `embedding_dimensions` | `512` | `AUDIO_EMBEDDING_DIMENSIONS` |

写入方：`store/chroma_audio.py:expected_collection_metadata`。

其他 collection 级事实：

| 项 | 值 | 由谁决定 |
|---|---|---|
| Collection 名 | `audio_v1` | `.env` 的 `AUDIO_COLLECTION`；上游 `AUDIO_COLLECTION` 须一致 |
| 所在 Chroma | 与上游歌词 collection **同一个实例** | 上游只有一套 `CHROMA_HOST` / `CHROMA_PORT` |
| 实例的生命周期 | 由本仓库 `docker-compose.chroma-cosine.yml` 启停，volume `tan_audio_vdb_chroma_cosine_data` | 该实例上也有上游歌词库 `music_lyrics_openai_v1_lyrics_v1_cosine`；**删 volume 会同时删掉上游的歌词库**。归属待定，见 roadmap Q2 |
| Chroma 版本 | `chromadb/chroma:1.5.9` | `docker-compose.chroma-cosine.yml` |
| 一个 collection 一个模型 | 是 | ADR 0001；混放无法通过上表校验 |

### 为什么这几条是硬约束

- **cosine + 归一化。** 上游计算 `similarity = clamp(1.0 - distance, 0, 1)`。
  未归一化的向量**不会报错，只会让排序信息被截断**。本仓库在编码器边界做 L2 归一化。
- **维度两侧都校验**（`_validate_vector_dimensions`）。query 与 index 必须同为 512。
- **不要换成 `laion/larger_clap_music`。** 其文本塔已坍缩（两两 cosine 0.9993，检索低于随机）。
  名字更像「音乐专用」，是个已实测否决的陷阱（[landscape §2](surveys/audio-embedding-landscape.md)）。

## 2. 向量级契约

### 2.1 ID

- **vector id**：`sha256("chroma-audio|<collection>|<namespace>|<spotify_track_id>|<model>|<model_version>|<prompt_version>")`
  （`pipeline/index_build.py:audio_vector_id`）。确定性 —— 重建与 `--resume` 不会产生重复行。
- **粒度**：每首曲目**一个**向量（ADR 0004）。音频侧每首最多贡献一个命中。

### 2.2 Metadata

上游 `retrieval.py:_normalize_track_id` 依次尝试
`track_id → spotify_track_id → spotify_track_uri → spotify_uri → uri`，
都取不到时看 document id 是否以 `spotify:track:` 开头；**再取不到，该命中被静默丢弃**。

| 字段 | 必有 | 说明 |
|---|---|---|
| `spotify_track_id` | ✅ | **契约核心。** 盘点阶段缺失即报错，不允许带空 id 入库 |
| `spotify_track_uri` | ✅ | `spotify:track:<id>` |
| `audio_file` | ✅ | `audio/` 下的文件名 |
| `clip_sha256` | ✅ | 切片内容哈希，用于判断切片是否被替换 |
| `duration_seconds` | ✅ | |
| `embedding_provider` / `embedding_model` / `embedding_model_version` / `prompt_version` | ✅ | 与 §1 相同 |
| `vector_namespace` | ✅ | 当前为 `default`，来自 `CHROMA_NAMESPACE`。上游 `chroma_store.py:_where_filter` 以它过滤，两侧必须相同（§7） |
| `collection_name` | ✅ | |
| `title` / `artist` / `album` / `playlist` | 有值才写 | 上游缺失时会走 PostgreSQL / Spotify 补全 |

写入方：`pipeline/index_build.py:audio_metadata`。

### 2.3 Document

形如 `Audio embedding for <title> by <artist>.`，**只是占位说明，不承载检索语义**。
上游不应依赖它（例如从中解析 `genres:` 行）。

## 3. CLAP query embedding endpoint

audio collection 的查询向量必须由**同一模型的文本塔**产生。OpenAI 兼容服务自 2026-11-12 起由上游自己提供
（仓库根目录 `src/tan_recommender/clap_service/`，入口 `scripts/serve_clap_embeddings.py`；
[ADR 0007](decisions/0007-merge-into-recommender.md)），上游复用既有 OpenAI-compatible client，不引入新协议。
本工具仍对一件事负责：`clap_service/encoder.py` 的文本编码必须与
`src/tan_audio_vdb/embedding/audio_encoders.py` 的 `encode_text` 保持同一套分词、特征提取与归一化，
改模型或预处理时两处同步。

| 项 | 契约 |
|---|---|
| 默认地址 | `http://127.0.0.1:8091`（`CLAP_SERVICE_HOST` / `CLAP_SERVICE_PORT`） |
| 健康检查 | `GET /healthz` → `{status, model, dimensions, model_loaded}` |
| 向量接口 | `POST /v1/embeddings`，请求字段 `model` / `input` / `dimensions` / `encoding_format` |
| `model` | 必须**精确等于** `CLAP_SERVICE_MODEL`（未设置时取仓库根目录 `.env` 的 `AUDIO_EMBEDDING_MODEL`），否则 400 |
| `dimensions` | 只接受 `null` 或 `512`，否则 400 |
| `input` | `str` 或 `list[str]`；空串 400；条数 > `CLAP_SERVICE_MAX_BATCH_SIZE`（默认 64）400 |
| 鉴权 | 设了 `CLAP_SERVICE_API_KEY`（未设置时取 `AUDIO_EMBEDDING_API_KEY`）时校验 `Authorization: Bearer <key>`，不符 401 |
| 并发 | 单模型实例 + `asyncio.Lock` 串行推理 |
| 冷启动 | 懒加载，首个请求包含模型加载。上游本机实测约 60 秒，已把 `AUDIO_EMBEDDING_TIMEOUT_SECONDS` 调到 120 |

上游当前对每个 `target_effect` 发送**一条固定英文描述**（`audio_query_adapter.py`，确定性查表，
不调用 LLM），并按进程缓存其向量。因此 endpoint 在稳态下每个 effect 每进程只被调用一次，
串行推理不在请求主链路上。若上游改为按请求动态生成音频 query，需要重新评估这一条（见 roadmap）。

> 为什么 query 必须是短音乐属性描述而不是驾驶舱场景段落：M2b 实测场景段落直接进 CLAP 只有
> 50.6% pairwise accuracy（随机 50%），短描述 76.3%（ADR 0005）。这是 `prompt_version` 存在的理由。

## 4. 本仓库自有的构建账本

- 位置：`DATABASE_URL` 指向的 PostgreSQL，schema `audio_vdb`（`LEDGER_SCHEMA`），表 `audio_embeddings`。
- 唯一约束：`(vector_store, vector_namespace, vector_id)` 与 `(spotify_track_id, model_name, model_version)`。
- **上游不读它。** 它只服务于本仓库的 `--resume` 与审计。
- **本仓库不写 `music.embeddings`。** 那张表是上游 `rebuild_vector_index.py` 的 resume 游标，
  其游标 SQL 不按 `purpose` 过滤，混写音频行会推高歌词重建的高水位（ADR 0002）。

**本仓库导致的上游 schema 净变更：无。**

### 4.1 对上游主库的读取

`scripts/generate_manifest.py` 以只读事务读取 `music` schema（`store/main_catalog.py:CATALOG_SQL`）：
`tracks`（`spotify_track_id`、`name`、`song_id`、`spotify_album_id`）、`albums.name`、
`track_artists` + `artists.name`（按 `artist_order`）、`playlist_items` + `playlists.name`，
以及 `embeddings`（`status='upserted'` 的 `metadata.spotify_track_id`）经 `lyrics_chunks` → `lyrics`
到 `song_id`。这些表由上游 lyric_vdb_builder 建立；上述列改名或语义变化时，本仓库须同步修改该查询。

## 5. 本仓库对上游的保证

1. **从不写入歌词 collection。** 这是上游回滚保证（`AUDIO_RETRIEVAL_ENABLED=false` 或
   `FUSION_WEIGHT_AUDIO=0` 即精确退回纯歌词链路）成立的前提。`LYRICS_COLLECTION` 在本仓库只读。
2. **向量入库前 `spotify_track_id` 100% 存在且唯一。** 由盘点阶段强制（[pipeline.md](pipeline.md) §2）；
   客户本地音频流程还要求该 ID 存在于主库 `music.tracks`（§4.1）。
3. **对已发布 collection 只做追加或同 id 覆盖。** 补曲、重录走 `build_index.py --resume`；
   模型、维度、`prompt_version` 或切片规则的变化一律**新建 collection**（`audio_v2`…），
   不原地改写 `audio_v1`。

## 6. 变更规则

| 变化 | 做法 | 上游需要做什么 |
|---|---|---|
| 补曲（同模型、同切片规则） | `--resume` 追加到现有 collection | 无 |
| 重录某首的切片（同规则） | 换文件后 `--resume`：`clip_sha256` 变化即重编码，按同一 vector id 覆盖 | 无 |
| 下架某首 | 当前脚本不删除向量（见 roadmap） | 无；上游补全不到元数据时自行处理 |
| 改切片规则（取样点、段长） | 新 collection | 改 `AUDIO_COLLECTION` |
| 改模型 / 维度 | 新 ADR + 新 collection + endpoint 同步换模型 | 改全部 `AUDIO_*` |
| 改 query 形态（上游 adapter） | 上游提 `AUDIO_PROMPT_VERSION`；本仓库用同值新建 collection | 改 `AUDIO_PROMPT_VERSION` 与 `AUDIO_COLLECTION` |

`prompt_version` 写在 collection metadata 上，所以 query 侧的变化**也会**要求 builder 侧新建 collection ——
这是严格校验的代价，也是它的意义：query 与 index 不可能悄悄错配。

## 7. 上游配置对照

上游生效的键（仓库根目录 `src/tan_recommender/infrastructure/settings.py`，写在仓库根目录的 `.env`）：

| 上游变量 | 须与本仓库哪项一致 | 说明 |
|---|---|---|
| `CHROMA_HOST` / `CHROMA_PORT` | `CHROMA_HOST` / `CHROMA_PORT` | 歌词与音频同实例 |
| `CHROMA_NAMESPACE` | `CHROMA_NAMESPACE` | 当前 `default`。上游对歌词、音频两个 store 用同一个值过滤 `vector_namespace` |
| `AUDIO_COLLECTION` | `AUDIO_COLLECTION` | |
| `AUDIO_EMBEDDING_PROVIDER` / `_MODEL` / `_MODEL_VERSION` / `_DIMENSIONS` | 同名 `AUDIO_*` | 进入严格校验 |
| `AUDIO_PROMPT_VERSION` | `AUDIO_PROMPT_VERSION` | 进入严格校验 |
| `AUDIO_EMBEDDING_BASE_URL` | `http://<CLAP_SERVICE_HOST>:<CLAP_SERVICE_PORT>/v1` | |
| `AUDIO_EMBEDDING_API_KEY` | —— | 服务端未另设 `CLAP_SERVICE_API_KEY` 时直接使用本项 |
| `AUDIO_RETRIEVAL_ENABLED`、`AUDIO_RETRIEVAL_AB_ENABLED`、`FUSION_WEIGHT_*` | —— | 上游自有，本仓库不关心 |

> **端口是环境相关的。** `8001`（Chroma）/ `8091`（CLAP）是本仓库的默认值。
> 2026-09-22 上游那台 Windows 机器上 TCP `7995–8094` 在系统排除范围内，实际改用 `8101` / `8191`。
> 运行前用 `netsh interface ipv4 show excludedportrange protocol=tcp` 检查，改端口时两份 `.env`（本工具与仓库根目录）同步。
