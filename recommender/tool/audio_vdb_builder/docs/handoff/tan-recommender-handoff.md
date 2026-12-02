# 交接文档 — 音频向量库接入（面向 `TAN_recommender` 开发团队）

> **这是 2026-09-20 的快照，不再更新。** 上游 rollout plan 以本文路径为依据，因此保留原位。
> 现行信息请看：接口 → [upstream-contract.md](../upstream-contract.md)；操作 → [runbook.md](../runbook.md)；待办 → [roadmap.md](../roadmap.md)。
>
> 此后被推翻或变化的内容：
>
> - **§7.1 的前提不成立。** 上游 2026-09-22 实测：歌词库 101 条向量对应 72 首曲目，且全部在音频库中；音频库另有 12 首独有。不存在「歌词专有曲目被系统性打折」，需要关注的是 12 首音频独有曲目按 `0.5 × audio` 进入排序的分值尺度。
> - **本机数据已丢失。** `tan_audio_vdb_chroma_cosine_data` volume 与 84 个 wav 切片都曾丢失；上游后来在其本机 `8101` 上恢复了两个 collection，但本仓库工作副本的 `audio/` 仍为空。
> - **端口。** 上游那台 Windows 机器因系统排除端口改用 Chroma `8101` / CLAP `8191`，§5 的 `8001` / `8091` 为默认值。
> - **§9 的问题上游已给出初步答复**（其 rollout plan §8）：先完成 P0–P2 并优先补齐语料；CLAP endpoint v1 继续使用本仓库开发脚本。
> - **仓库定位已改为 builder**（ADR 0006），下文「PoC / spike 仓库」的描述已过时。

- **日期**：2026-09-20
- **来源仓库**：`TAN_audio_VDBBuilder`（PoC / spike 仓库）
- **读者**：`TAN_recommender` 开发与运维
- **状态**：M0–M5 全部收口；音频分支代码已在上游落地并默认关闭
- **本文性质**：把本仓库的调查结论、已作决定、以及交付给你们的接口契约集中到一处。
  细节不重复，均给出原文链接。

---

## 0. 一页结论

1. **做法**：不混库。歌词与音频各自一个 Chroma collection，在 `SemanticRetriever`
   里按权重融合（ADR 0001）。存储引擎沿用 Chroma（ADR 0003）。
2. **模型**：`laion/larger_clap_general`，512 维，L2 归一化，cosine（ADR 0005）。
3. **关键实测结论**：**不能把驾驶舱场景长段落直接送进音频文本塔**。直接送入时
   CLAP 只有 50.6% pairwise accuracy（随机 = 50%）；改写成简短音乐属性描述后达到 76.3%。
   因此音频分支必须经过 query adapter。
4. **交付物**：`audio_v1` collection（84 条、512 维、cosine，位于 `127.0.0.1:8001`）
   + 一个 OpenAI 兼容的 CLAP 文本向量 endpoint（本仓库脚本启动）。
5. **未闭合**：语料只有 84 首，未达 DoD 的 100 首；两个仓库的 `.env` 尚未从旧的
   `8000` 容器切到新的 `8001` 容器。**精度评估归属你们，不在本仓库范围内。**

---

## 1. 调查结果（决定的依据）

全部数字来自实测，不是估计。复现入口见各原文。

### 1.1 文本塔健康度（M2a，2026-09-15，Colab / T4 / transformers 5.16.1）

| 编码器 | 健康度 | 场景适配 | 归一化 | 唤醒度可分 |
|---|---|---|---|---|
| `laion/larger_clap_general`（主候选） | PASS | PASS | PASS | **WARN**（+0.0028，阈值 0.01） |
| `OpenMuQ/MuQ-MuLan-large`（参考上界，不可交付） | PASS | PASS | PASS | PASS（+0.0203） |
| `laion/larger_clap_music`（对照，预期 FAIL） | **FAIL** | **FAIL** | PASS | WARN |

> `larger_clap_music` 的文本塔已坍缩：文本两两 cosine 均值 0.9993。
> **不要把 `AUDIO_EMBEDDING_MODEL` 改成它。** 详见
> [audio-embedding-landscape.md](../surveys/audio-embedding-landscape.md) §2。

### 1.2 音频端检索（M2b，2026-09-18，50 首平衡标注：calm 25 / refresh 25）

| 模型 / query 形态 | Pairwise accuracy | Precision@10 |
|---|---:|---:|
| CLAP / **驾驶舱场景段落**（60–140 词） | **50.6%** | 48.8% |
| MuQ-MuLan / 驾驶舱场景段落 | **48.4%** | 45.6% |
| CLAP / **短音乐属性描述** | **76.3%** | 83.8% |
| MuQ-MuLan / 短音乐属性描述 | **80.5%** | 86.3% |
| MIR 直接信号 baseline（BPM / RMS / 频谱质心 / 过零率） | **70.1%** | — |
| 方案 C（MIR 特征文本 → `text-embedding-3-small`） | **49.5%** | 51.9% |

**读法**：失败点是 **query 分布**，不是音频不可分、也不是 CLAP 音频塔失效。
换更大的模型解决不了这件事 —— MuQ 在场景 query 下同样接近随机。

### 1.3 成本（本机 CPU，batch = 1）

| 模型 | 音频编码 | 峰值 RSS | 许可证 |
|---|---:|---:|---|
| CLAP | 0.41 秒/首 | ≈0.74 GiB | Apache-2.0，可交付 |
| MuQ-MuLan | 9.41 秒/首 | ≈2.90 GiB | **CC-BY-NC-4.0，不可交付** |

MuQ 只领先 CLAP 4.2 个百分点，却慢约 23 倍、内存约 4 倍且不可商用 —— 这是选 CLAP 的理由。

### 1.4 语料（M0，2026-09-18）

84 个 wav 切片，100% 解码成功，100% 映射到唯一 `spotify_track_id`，
时长 31.0–32.7 秒，48 kHz / 立体声 / 16-bit。**唯一警告是数量：84 < 100。**

---

## 2. 已作出的决定（ADR）

| ADR | 决定 | 对你们的含义 |
|---|---|---|
| [0001](../decisions/0001-dual-collection-weighted-fusion.md) | 双 collection + 加权和融合（初值 50:50） | `SemanticRetriever` 增加第二个 store 与融合步骤；**融合分必须落在 0..1** |
| [0002](../decisions/0002-audio-vector-bookkeeping.md) | 音频构建账本放在本仓库自有 schema `audio_vdb` | **上游 schema 零变更**；不写 `music.embeddings`（那张表是 `rebuild_vector_index.py` 的 resume 游标，其 SQL 不按 `purpose` 过滤，混写会污染歌词重建） |
| [0003](../decisions/0003-stay-on-chroma.md) | 沿用 Chroma，不迁 Qdrant | 融合留在应用层，权重可配置、可复用既有 A/B 分桶 |
| [0004](../decisions/0004-audio-source-and-granularity.md) | 本地 30s 切片，**每首曲目一个向量** | 音频侧每首最多贡献一个命中；`preview_url` 依赖作废 |
| [0005](../decisions/0005-clap-with-audio-caption-query.md) | CLAP + 音乐属性 query adapter | 音频分支必须有独立 prompt version；歌词分支沿用原 scene query，不受影响 |

**被否决且不必重新评估的**：方案 A（共享空间单 collection）、方案 C（特征文本化，已作为
gate 跑完并被超过 26.8 个百分点）、RRF 融合、复用 `music.embeddings`、只索引有歌词的曲目、
每首多窗口向量。理由都写在对应 ADR 的「被否决的方案」一节。

---

## 3. 交给你们的东西（Inputs）

### 3.1 Audio collection 契约

| 项 | 值 |
|---|---|
| Chroma endpoint | `127.0.0.1:8001`（本仓库 `docker-compose.chroma-cosine.yml` 管理） |
| Collection | `audio_v1` |
| 条数 | 84 |
| 维度 | 512 |
| 距离空间 | `hnsw:space = cosine`，向量已在编码器边界做 L2 归一化 |
| `embedding_provider` | `laion-clap` |
| `embedding_model` | `laion/larger_clap_general` |
| `embedding_model_version` | `""`（空串，不是缺失） |
| `prompt_version` | `v1` |
| `vector_namespace` | `default` |

同一容器上还有本仓库重建的歌词 collection
`music_lyrics_openai_v1_lyrics_v1_cosine`（101 条、1536 维、OpenAI `text-embedding-3-small`、
cosine、严格校验通过）。**两个 collection 同容器，因此音频分支不需要第二套 host / port 配置。**

每条向量的 metadata（`src/tan_audio_vdb/pipeline/index_build.py:97`）：

```text
必有：spotify_track_id, spotify_track_uri, audio_file, clip_sha256,
      duration_seconds, embedding_provider, embedding_model,
      embedding_model_version, prompt_version, vector_namespace, collection_name
可选（有值才写）：title, artist, album, playlist
```

- `spotify_track_id` **100% 存在** —— 满足 `_normalize_track_id` 的契约，不会被静默丢弃。
- vector id 是 `sha256("chroma-audio|collection|namespace|track_id|model|model_version|prompt_version")`，
  **确定性**，重建不会产生重复行。
- document 文本形如 `Audio embedding for <title> by <artist>.`，只是占位说明，不承载检索语义。

### 3.2 CLAP query embedding endpoint 契约

音频分支的 query 向量必须由 CLAP 文本塔产生。本仓库提供一个 OpenAI 兼容服务
（`src/tan_audio_vdb/service/clap_embeddings_api.py`），因此上游可以复用既有的
OpenAI-compatible client，不引入新协议栈。

```bash
uv run --extra text-eval --extra audio --extra service python scripts/serve_clap_embeddings.py
```

| 项 | 契约 |
|---|---|
| 默认地址 | `http://127.0.0.1:8091` |
| 健康检查 | `GET /healthz` → `{status, model, dimensions, model_loaded}` |
| 向量接口 | `POST /v1/embeddings`（OpenAI 兼容：`model` / `input` / `dimensions` / `encoding_format`） |
| `model` | 必须**精确等于** `CLAP_SERVICE_MODEL`，否则 400 |
| `dimensions` | 只接受 `null` 或 `512`，否则 400 |
| `input` | `str` 或 `list[str]`；空串 400；条数 > `CLAP_SERVICE_MAX_BATCH_SIZE`（默认 64）400 |
| 鉴权 | 设置了 `CLAP_SERVICE_API_KEY` 时校验 `Authorization: Bearer <key>`，不符 401 |
| 并发 | 单模型实例 + `asyncio.Lock` **串行化**推理；懒加载，首个请求包含模型加载耗时 |

> 这是一个**开发期脚本，不是容器化服务**，没有多副本、没有自动重启。
> 若音频分支要长期开着，运维归属需要先定（见 §9）。

### 3.3 已验证的 query 文本

M2b 达到 76.3% 的那组 anchor（`src/tan_audio_vdb/eval/audio_retrieval.py:20`，
**在看结果前固定**，无标签泄漏）：

```text
calm_down:
  calm, relaxing, low-energy music with a slow tempo and gentle dynamics
  soft and peaceful music with a mellow mood and minimal percussion
  soothing, quiet music with warm instruments and an unhurried rhythm
  gentle acoustic music for resting, breathing slowly, and releasing tension

refresh_up:
  energetic, upbeat, high-energy music with a fast tempo and strong rhythm
  lively and motivating music with bright instruments and driving percussion
  exciting, vigorous music for waking up, moving, and feeling alert
  fast, punchy music with an intense beat and an enthusiastic mood
```

上游 `audio_query_adapter.py` 现已内置每个 effect **一条**合并版描述，
`prompt_version = "v1"`。**它是确定性查表，不调用 LLM** —— 与 ADR 0005 中「可复用现有
LLM 调用」的设想不同，落地时选择了更简单、可复现的形态。

### 3.4 配置项

本仓库侧的完整注释见 [.env.example](../../.env.example)。上游侧生效的键
（`infrastructure/settings.py:135`）：

| 变量 | 默认值 | 说明 |
|---|---|---|
| `AUDIO_RETRIEVAL_ENABLED` | `false` | **总开关，默认关闭** |
| `AUDIO_COLLECTION` | `None` | 启用时必填，否则启动即报错 |
| `AUDIO_EMBEDDING_PROVIDER` | `laion-clap` | 写入 collection metadata，须与构建侧一致 |
| `AUDIO_EMBEDDING_MODEL` | `laion/larger_clap_general` | 同上 |
| `AUDIO_EMBEDDING_MODEL_VERSION` | `""` | 同上 |
| `AUDIO_EMBEDDING_DIMENSIONS` | `512` | 同上 |
| `AUDIO_PROMPT_VERSION` | `v1` | 同上 |
| `AUDIO_EMBEDDING_BASE_URL` / `AUDIO_EMBEDDING_API_KEY` | `None` | 指向 §3.2 的 CLAP endpoint |
| `AUDIO_EMBEDDING_TIMEOUT_SECONDS` | `30.0` | 首个请求含模型加载，别调太小 |
| `FUSION_WEIGHT_LYRICS` / `FUSION_WEIGHT_AUDIO` | `0.5` / `0.5` | **两者之和必须为 1.0**（±1e-6），否则启动报错 |

---

## 4. 上游已经发生的改动

代码已在 `TAN_recommender` 落地（commit `0a88472 feat: add dual-collection audio retrieval`）。
逐文件审计见 [m5-recommender-change-audit.md](../surveys/m5-recommender-change-audit.md)。

| 文件 | 作用 |
|---|---|
| `application/recommendation_v2/audio_query_adapter.py` | effect → 短音乐属性描述（新增） |
| `application/recommendation_v2/models.py` | `RetrievalContext` 增加 audio query 与 embedding，默认 `None` |
| `application/recommendation_v2/profile.py` | 并发生成歌词与音频 query embedding，各分支独立降级 |
| `application/recommendation_v2/retrieval.py` | 并行查双库、按 Spotify ID 合并、加权融合、单路回退 |
| `infrastructure/vector_store/chroma_store.py` | 允许第二个 store 覆盖 collection / model metadata（默认构造行为不变） |
| `infrastructure/ai/factory.py`、`ai/__init__.py` | 复用 OpenAI-compatible client 调用本地 CLAP endpoint |
| `infrastructure/settings.py` | 新增 `AUDIO_*` 与融合权重 |
| `scripts/smoke_audio_retrieval.py` | audio-only / 真实 query / 离线索引向量三种冒烟 |
| `tests/unit/test_audio_query_adapter.py`、`test_retrieval_context_builder_audio.py`、`test_retrieval.py` | 覆盖适配、双 embedding、单路失败、融合、去重排序 |

**明确没有进入上游**：Docker compose、音频文件、CLAP 权重、向量缓存、数据库 migration、
生产 `.env` 写入、旧 collection 的删除或原地改动。

### 融合语义（2026-09-20 复核自 `retrieval.py:189-233`）

```text
lyrics_by_track = 每首取最高分命中
audio_by_track  = 每首取最高分命中

若两路都存在 >0 的相似度 → 使用配置权重（0.5 / 0.5）
若只有一路有信号         → 该路权重 1.0，另一路 0.0

对 两路 track id 的并集 逐首计算：
    score = w_lyrics * lyrics_score + w_audio * audio_score
    缺席一侧按 0.0 计入
```

`score_detail` 会带上 `lyrics_similarity`、`audio_similarity` 和两个**实际生效**的权重；
`why` 字段区分 `weighted lyrics/audio semantic fusion` 与 `audio semantic match`。

> ⚠️ **注意「并集 + 缺席按 0」这个组合**，它是 §7.1 那条风险的根源。

---

## 5. 运行手册：把音频分支跑起来

```bash
docker compose -f docker-compose.chroma-cosine.yml up -d
```

```bash
uv run --extra text-eval --extra audio --extra service python scripts/serve_clap_embeddings.py
```

```bash
curl http://127.0.0.1:8091/healthz
```

随后配置上游 `.env`：把 `CHROMA_PORT` 指向 `8001`、歌词 collection 指向
`music_lyrics_openai_v1_lyrics_v1_cosine`，设置 §3.4 的 `AUDIO_*`，最后置
`AUDIO_RETRIEVAL_ENABLED=true`。

```bash
python scripts/smoke_audio_retrieval.py --target-effect refresh_up --limit 5
```

上面这条只测音频分支，不调用 LLM 或外部 OpenAI。需要验证**真实双库融合**时，显式传
`--lyrics-query`；该文本会发送给上游配置的歌词 embedder。

**回滚**：`AUDIO_RETRIEVAL_ENABLED=false`（或 `FUSION_WEIGHT_AUDIO=0`）即精确退回纯歌词链路。
本仓库从不写入歌词 collection，这是 ADR 0001 的回滚保证。

---

## 6. 验收状态

### 已通过

| 检查 | 结果 |
|---|---|
| CLAP `/healthz`、`/v1/embeddings` | `ok` / 200，512 维 |
| `refresh_up`、`calm_down` → `audio_v1` | 返回真实 Spotify 曲目，每条带 `spotify_track_id` |
| 新歌词 collection 严格校验 | `available=True`、`init_error=None`，自查询 Top-1 为自身（distance `5.36e-07`） |
| `audio_v1` 严格校验 | cosine / 512 维 / 模型身份 / `prompt_version` 全部匹配 |
| 真实双库融合冒烟 | Top-10 全部走 `weighted lyrics/audio semantic fusion`；Top-1 `Day Drunk`：歌词 `0.999999`、音频 `0.237617`、融合 `0.618808` |
| 上游全量测试 | 301 passed（2026-09-19） |
| 本仓库全量测试 | **59 passed（2026-09-20 复跑确认）** |

### 未闭合

| 项 | 现状 |
|---|---|
| 语料覆盖 | **84 / 100**，差 16 首。补音频后跑 `build_index.py --resume` 增量补齐，**不需要改上游代码** |
| `.env` 切换 | 两个仓库仍指向旧的 `8000` 容器；本仓库 `.env.example` 里也还写着 `CHROMA_PORT=8000` |
| 旧 `music_lyrics_chunks` | 保留未动。它 metadata 为 `None`（实为 L2 距离）、行内用 `namespace` 而非 `vector_namespace`、版本为 `2026-05` / `lyrics_v1`，**在严格校验下会按设计拒绝启动** |
| 精度评估 | 未开始，按范围划分归属你们 |

> **复现提示**：本仓库当前工作副本里 `audio/` 与 `data/cache/` 均为空（音频、manifest、
> 向量缓存、构建报告都被 Git 忽略），Chroma 容器也未运行。要重跑构建需先重新放入
> 30s 切片与播放日志，再依次执行 `inventory_audio.py` → `build_index.py --resume`。

---

## 7. 已知限制与风险（请你们判断）

### 7.1 84 首覆盖 + 并集融合 = 歌词专有曲目被系统性打折

歌词库 101 首、音频库 84 首。两路都有信号时，**只在歌词库中出现的曲目**其
`audio_score` 按 `0.0` 计入，融合分变成 `0.5 × lyrics`；而双库都命中的曲目拿到两项之和。
**这不是 bug，是并集融合的固有语义**，但在语料补齐前，它相当于给没有音频的曲目
施加了一个恒定的 0.5 倍惩罚。

可选处置（未决，留给你们）：先把音频补到与歌词库同集；或灰度期调低
`FUSION_WEIGHT_AUDIO`；或改成「仅对双库共有曲目加权，其余保持单路分」。
**建议优先补语料**，因为它同时关闭 DoD 缺口。

### 7.2 分数尺度失配：名义 50% 权重 ≠ 50% 的排序影响力

M4 冒烟里 CLAP 的相似度集中在 `0.208–0.258` 这个很窄的带里（Top-5 全部落在其中）。
一个只在 0.05 区间内变化的分项，乘以 0.5 之后对最终排序的实际影响远小于「一半」。
**在真实 query 分布上测一次两路分数的分散度，再决定是否需要分数标准化
（例如 Top-K 内 min-max），比凭感觉调权重更可靠。** 50:50 是初值，不是调优结果。

### 7.3 音频分支当前没有 per-request 个性化

`audio_query_adapter` 是每个 effect 一条**固定字符串**，因此同一 effect 的所有请求
发出的音频 query 完全相同 —— 音频分支实质上提供的是一个**静态的唤醒度先验排序**，
个性化仍然来自歌词分支与 `PersonalizationReranker`。这是刻意的 v1 简化
（确定性、可复现、不增加 LLM 调用），但评估增益时必须把它算进去。

### 7.4 模型替换的雷区

`laion/larger_clap_music` 的文本塔已坍缩（两两 cosine 0.9993，检索低于随机）。
它的名字看起来比 `general` 更适合音乐检索 —— **这是个陷阱，已实测否决。**

### 7.5 CLAP endpoint 是单实例串行服务

见 §3.2。并发请求增多时它会成为 `/decide` 链路上的串行点。上游已有
`STAGE_VECTOR_QUERY` stage timing，可用来观察。

---

## 8. 建议的下一步

1. **补齐 16 首音频**，重跑 `--resume`，同时关闭 DoD 缺口与 §7.1。
2. **切换 `.env` 到 `8001`**，两个仓库同时切；旧 `8000` 容器保留一段时间作回退。
3. **灰度**：复用 effect reranker 已有的 `context_id` 确定性分桶，不需要新基建。
4. **先测分散度，再调权重**（§7.2）。
5. **精度评估**由你们定义指标与数据集 —— 本仓库只保证「能构建、能检索、能接入」。

---

## 9. 需要你们回答的问题

1. 是否接受在 **84 / 100 覆盖**下先灰度启用音频分支，还是等语料补齐？
2. **CLAP endpoint 的运维归属**：留在本仓库的开发脚本形态，还是由你们容器化纳管？
3. 旧 `8000` 容器与旧 `music_lyrics_chunks` 的**下线时间窗**？
4. 音频分支的**增益判定标准**是什么（哪个指标、多大差异算赢）？这决定了 §8.4 要测什么。

---

## 10. 文档索引

| 文档 | 内容 |
|---|---|
| [readme.md](../../readme.md) | 项目背景、上游接口硬约束（§3）、里程碑（§7） |
| [ADR 0001](../decisions/0001-dual-collection-weighted-fusion.md) | 双 collection + 加权融合 |
| [ADR 0002](../decisions/0002-audio-vector-bookkeeping.md) | 记账表归属 |
| [ADR 0003](../decisions/0003-stay-on-chroma.md) | 沿用 Chroma |
| [ADR 0004](../decisions/0004-audio-source-and-granularity.md) | 音频来源与向量粒度 |
| [ADR 0005](../decisions/0005-clap-with-audio-caption-query.md) | CLAP + query adapter |
| [audio-embedding-landscape.md](../surveys/audio-embedding-landscape.md) | M1 模型全景与初筛 |
| [spike-m2a-text-tower.md](../surveys/spike-m2a-text-tower.md) | 文本塔四项自检 |
| [spike-m2b-audio-retrieval.md](../surveys/spike-m2b-audio-retrieval.md) | 音频端检索实测、方案 C gate |
| [m0-audio-inventory.md](../surveys/m0-audio-inventory.md) | 语料盘点 |
| [m4-index-build.md](../surveys/m4-index-build.md) | 全量构建与检索冒烟 |
| [m5-upstream-integration.md](../surveys/m5-upstream-integration.md) | 接入实施与验证记录 |
| [m5-recommender-change-audit.md](../surveys/m5-recommender-change-audit.md) | 上游改动逐文件审计 |
| [m5-integration-notes.md](../surveys/m5-integration-notes.md) | 接缝分析与易违反的约束 |
