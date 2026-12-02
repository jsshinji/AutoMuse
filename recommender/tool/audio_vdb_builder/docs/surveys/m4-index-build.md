# M4 — Audio collection 构建记录

- **日期**：2026-09-19
- **状态**：✅ 构建链路完成；⚠️ 当前 84 首，仓库 DoD 仍要求至少 100 首
- **Collection**：`audio_v1`
- **Namespace**：`default`

## 构建结果

| 项目 | 结果 |
|---|---:|
| Manifest 曲目 | 84 |
| Chroma 向量 | 84 |
| 回读验证 | 84 / 84 |
| 模型 | `laion/larger_clap_general` |
| 维度 | 512 |
| 采样率 | 48 kHz |
| 距离空间 | cosine |
| 首次全量续建 | 83 首新编码，1 首 canary 跳过，36.73 秒 |
| 幂等复跑 | 84 首全部跳过，0.56 秒 |

构建脚本为每个音频文件计算 SHA-256，并由 collection、namespace、Spotify track id、
模型与 prompt version 共同派生确定性 vector ID。只有 ledger 中的 `clip_sha256` 和
`vector_id` 都匹配，且 Chroma 中确实存在该 vector ID 时，`--resume` 才会跳过曲目。

Collection metadata 已按上游严格校验契约写入：

```text
hnsw:space                = cosine
embedding_provider        = laion-clap
embedding_model           = laion/larger_clap_general
embedding_model_version   = ""
prompt_version            = v1
embedding_dimensions      = 512
```

每条向量 metadata 均含 `spotify_track_id`、`vector_namespace`、模型身份、音频文件名与
`clip_sha256`。PostgreSQL 的 `audio_vdb.audio_embeddings` ledger 已创建并记录 84 条
`upserted` 状态；没有写入上游 `music.embeddings`。

## 检索烟测

构建完成后，脚本分别用一条短音乐属性 query 检索 `calm_down` 与 `refresh_up`，每组返回
Top-5，并验证每条命中都带 `spotify_track_id`。前三名如下：

| Query | Top-3（cosine similarity） |
|---|---|
| `calm_down` | だんご大家族 0.2283；First Love 0.2211；Tears in Heaven 0.2085 |
| `refresh_up` | Ignorance 0.2576；Butter-Fly 0.2559；ペガサス幻想 0.2323 |

这项烟测只证明 collection 能按 CLAP 文本向量检索、返回结构满足上游消费契约；完整融合
精度评估仍属于 M5 后的 `TAN_recommender` 工作。

## 可复现入口

```text
uv run --extra text-eval --extra audio python scripts/build_index.py --dry-run
uv run --extra text-eval --extra audio python scripts/build_index.py --resume
```

本地详细报告位于 `audio/m4-build-report.json`，向量缓存位于 `audio/cache/m4/`，均被 Git
忽略。增加音频并重新生成 manifest 后再次执行 `--resume`，只会编码新增或内容发生变化的
切片。

## 尚未满足的 DoD

当前可用且唯一映射的本地音频为 84 首，因此尚差 16 首才能满足 readme 中“至少 100 首”
的覆盖率要求。这不影响构建、恢复和检索链路的正确性，但 M4 的项目级状态保留覆盖率警告。
