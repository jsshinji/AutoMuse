# M5 — 上游双 collection 接入记录

- **日期**：2026-09-19
- **状态**：✅ 完成；歌词与音频 collection 已统一到新容器并通过真实融合烟测
- **上游仓库**：`C:\Users\hokas\Desktop\workspace\TAN_recommender`
- **音频 collection**：`audio_v1` / namespace `default`

## 实施结果

`TAN_recommender` 的 `/decide` 检索链路现已支持：

1. 使用原文本 embedding 查询歌词 collection；
2. 把 `calm_down` / `refresh_up` 映射为 M2b 已验证的短音乐属性描述；
3. 通过本仓库提供的 OpenAI-compatible CLAP 服务生成 512 维文本向量；
4. 并行查询歌词与 `audio_v1`，以规范化 Spotify track ID 合并；
5. 默认按 `0.5 × lyrics + 0.5 × audio` 计算最终语义分；
6. 单路失败或无结果时让存活分支使用 100% 权重，保留原有降级能力。

音频功能默认关闭，既有歌词-only 部署不受影响。启用时会校验音频 collection、模型
metadata、向量维度，以及两个融合权重之和必须为 `1.0`。

## 新增运行入口

本仓库启动 CLAP endpoint：

```powershell
uv run --extra text-eval --extra audio --extra service python scripts\serve_clap_embeddings.py
```

上游默认仅测试音频分支（不调用 LLM 或外部 OpenAI API）：

```powershell
python scripts\smoke_audio_retrieval.py --target-effect refresh_up --limit 5
python scripts\smoke_audio_retrieval.py --target-effect calm_down --limit 3
```

显式提供 `--lyrics-query` 时会同时使用上游配置的歌词 embedder，从而测试真实双库融合；
传入的测试文本会发送给该 embedder 的服务端。

## 验证

| 检查 | 结果 |
|---|---|
| CLAP `/healthz` | `status=ok` |
| OpenAI-compatible `/v1/embeddings` | 200；模型 `laion/larger_clap_general` |
| 返回维度 | 512 |
| `refresh_up` → `audio_v1` | 返回 5 条真实 Spotify 曲目 |
| `calm_down` → `audio_v1` | 返回 3 条真实 Spotify 曲目 |
| 双 embedding | OpenAI 1536 维 + 本地 CLAP 512 维均成功 |
| 上游全量测试 | 301 passed |
| 上游改动文件 Ruff | All checks passed |
| 本仓库全量测试 | 59 passed |

烟测结果中的 `score_detail` 已含 `lyrics_similarity`、`audio_similarity` 与两个实际生效
权重；audio-only 烟测中显示 `0.0 / 1.0`，证明单路权重回退按设计生效。真实双 embedding
请求也已成功，但旧歌词 collection 被严格校验拒绝，因此没有把该次结果误记为双库验收通过。

## 旧歌词 collection 问题与修复结果

当前 `.env` 指向的 `music_lyrics_chunks` 有 101 条向量，但它是旧格式：

- collection metadata 为 `None`，因此没有 `hnsw:space=cosine` 和模型身份；
- Chroma 实际使用默认 L2 距离，不能直接套用当前的 cosine similarity 解释；
- 行 metadata 使用 `namespace`，而当前契约使用 `vector_namespace`；
- 行内版本为 `model_version=2026-05`、`prompt_version=lyrics_v1`，当前配置为
  `openai-v1` / `lyrics-v1`。

因此 `VECTOR_COLLECTION_STRICT_VALIDATION=true` 时旧歌词 store 会按设计拒绝启动。没有
原地修改它，而是在本仓库管理的新 Chroma 容器中完成了安全重建：

| 项目 | 结果 |
|---|---|
| Chroma endpoint | `127.0.0.1:8001` |
| Compose | `docker-compose.chroma-cosine.yml` |
| Collection | `music_lyrics_openai_v1_lyrics_v1_cosine` |
| Collection count | 101 |
| 构建状态 | 101 upserted / 0 failed / 4 batches |
| Embedding | OpenAI `text-embedding-3-small`, 1536 维 |
| Collection metadata | `hnsw:space=cosine`, provider/model/version/prompt/dimensions 全部匹配 |
| 行 metadata | 101/101 为 `vector_namespace=default`，Spotify ID 无缺失 |
| 严格 store 校验 | `available=True`, `init_error=None` |
| 自查询验证 | Top-1 为自身，distance `5.364418e-07` |

旧 `127.0.0.1:8000` 容器与旧 collection 均保留，两个仓库的 `.env` 尚未切换。

## Audio collection 统一到新容器

`audio_v1` 已使用原有本地缓存重建到 `127.0.0.1:8001`：

| 项目 | 结果 |
|---|---|
| Collection count | 84 |
| 构建 | 84 cache hits / 0 重新编码 / 2.12 秒 |
| Metadata | `hnsw:space=cosine`、CLAP 模型身份、512 维、prompt `v1` 全部匹配 |
| 原 `8000/audio_v1` | 保留，仍为 84 条 |
| 构建报告 | `audio/m4-build-report-chroma-8001.json`（本地、git 忽略） |

新容器现在同时承载：

- `music_lyrics_openai_v1_lyrics_v1_cosine`：101 条、1536 维 OpenAI 歌词向量；
- `audio_v1`：84 条、512 维 CLAP 音频向量。

严格模式下的离线真实融合烟测已通过。查询种子使用新歌词 collection 中的已索引向量，
音频 query 使用本地 CLAP；Top-1 `Day Drunk` 的歌词相似度为 `0.999999`、音频相似度为
`0.237617`，按 0.5 / 0.5 融合为 `0.618808`。Top-10 全部进入
`weighted lyrics/audio semantic fusion` 路径。

## 保留事项

M5 功能链路已经完成，但 M4 的语料覆盖警告仍在：当前 `audio_v1` 为 84 首，距离项目
DoD 的 100 首还差 16 首。新增音频后运行 M4 的 `--resume` 即可增量补齐，无需改 M5 代码。
