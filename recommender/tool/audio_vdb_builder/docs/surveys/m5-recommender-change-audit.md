# M5 — `TAN_recommender` 改动审计

- **日期**：2026-09-19
- **结论**：改动均属于双 collection 检索所需的最小接入面或对应测试/文档；未把 Docker、
  音频构建、模型权重或 collection 生命周期管理放入 recommender。
- **用户文件**：`TAN_recommender/.env` 在本项目接入前已由用户修改，本轮始终未写入，
  不计入本项目改动。

## 必要运行时代码

| 文件 | 作用 | 审计结论 |
|---|---|---|
| `application/recommendation_v2/audio_query_adapter.py` | 把两个 target effect 映射为 M2b 已验证的 CLAP 音乐属性 query | 必要、确定性、无外部状态 |
| `application/recommendation_v2/models.py` | 在 `RetrievalContext` 增加 audio query 与 embedding | 必要；默认 `None` 保持兼容 |
| `application/recommendation_v2/profile.py` | 并发生成歌词与音频 query embedding；各分支独立降级 | 必要；歌词原路径保留 |
| `application/recommendation_v2/retrieval.py` | 并行查双库、按 Spotify ID 合并、0.5/0.5 融合、单路回退 | M5 核心；分数始终限制在 0..1 |
| `infrastructure/vector_store/chroma_store.py` | 允许第二个 store 覆盖 collection/model metadata | 必要；默认构造保持原行为 |
| `infrastructure/ai/factory.py` / `ai/__init__.py` | 复用 OpenAI-compatible client 调用本地 CLAP endpoint | 必要；未引入新协议栈 |
| `infrastructure/settings.py` | 增加 `AUDIO_*` 和融合权重配置 | 必要；`AUDIO_RETRIEVAL_ENABLED=false` 为默认值 |

## 运维辅助与文档

| 文件 | 作用 | 审计结论 |
|---|---|---|
| `.env.local.example` | 展示可选音频分支配置 | 示例文件，不改变运行状态 |
| `.env.openai.example` | 指向已验收的 `8001` 新容器与严格歌词 collection | 示例文件，不含密钥 |
| `README.md` | 说明 M5 双库运行方式与当前已验收 collection | 文档 |
| `scripts/smoke_audio_retrieval.py` | audio-only、真实 query、离线索引向量三种 smoke | 运维工具；不参与服务启动 |

离线索引向量选项用于在外部 embedding 暂时超时时，仍能确定性验证两个 Chroma store 和
融合计算；它只读 collection，不会改数据。

## 测试改动

- `tests/unit/test_audio_query_adapter.py`
- `tests/unit/test_retrieval_context_builder_audio.py`
- `tests/unit/test_retrieval.py`

覆盖 query 适配、双 embedding、任一路失败、双路融合、去重排序，以及“某分支只有 0
相似度时不应稀释有效分支”等边界条件。

## 明确未进入 recommender 的内容

- 无 Docker Compose 文件；容器由本仓库的 `docker-compose.chroma-cosine.yml` 管理。
- 无音频文件、CLAP 权重、向量缓存或构建报告。
- 无数据库 migration 或 schema 变更；只使用既有 `music.embeddings` 账本流程。
- 无生产 `.env` 写入。
- 无旧 collection 删除或原地 metadata 修改。
- 无 Spotify、LLM、reranker、API schema 或路由行为的无关改动。

## 最终验证

| 检查 | 结果 |
|---|---|
| Recommender Ruff（全部相关改动） | All checks passed |
| Recommender 全量测试 | 301 passed |
| Builder 全量测试 | 59 passed |
| 新 Chroma 歌词 collection | 101 条，cosine，1536 维，严格校验通过 |
| 新 Chroma `audio_v1` | 84 条，cosine，512 维，严格校验通过 |
| 真实双库融合 | Top-10 全部走 weighted lyrics/audio fusion |

当前两个 collection 均位于 `127.0.0.1:8001`，因此无需再为音频分支增加第二套 Chroma
host/port 配置，避免了额外的上游耦合。
