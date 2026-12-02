# 上游接入笔记（`TAN_recommender`）

M5 的工作笔记。最终决策落在 ADR 中；本文件汇集该决策必须遵守的**已核实事实**。

> **归档**：原 `docs/plans/upstream-integration.md`，2026-09-30 移入调研记录。
> 其中「容易违反的约束」已并入现行的 [交付契约](../upstream-contract.md)，以契约为准。

> **实施状态（2026-09-19）**：代码实施已完成。`TAN_recommender` 现在并发生成歌词与
> CLAP query embedding，并行查询两个 collection，以 Spotify track ID 做并集，再按
> `FUSION_WEIGHT_LYRICS` / `FUSION_WEIGHT_AUDIO` 加权。任一路无结果或失败时，存活分支
> 自动使用 100% 权重。当前部署仍需重建不符合严格 metadata 契约的旧歌词 collection。实测记录见
> [M5 上游接入记录](m5-upstream-integration.md)。

文中所有行号引用均基于 2026-09-14 读取的 `../TAN_recommender`。

## 接缝在哪里

`SemanticRetriever.retrieve`（`src/tan_recommender/application/recommendation_v2/retrieval.py`）
是 `/decide` 链路上**唯一**调用向量库的地方：

```python
vector_hits = await self._vector_store.query_similar(
    embedding=context.query_embedding,
    n_results=max(40, limit * self._query_multiplier),   # multiplier = 6
)
```

随后它按 track id 去重、保留每首曲目的最高分命中、截断到 `limit`、补全元数据。
下游的一切 —— reranker、orchestrator、response model —— 消费的是 `RetrievedCandidate`，而不是 store。

**所以接入面精确地就是一个类。** 本仓库产出的任何东西都必须能从那里被访问到。

## 各方案的上游代价

### 方案 C（音频特征文本化）—— 上游零改动

只改 `scripts/rebuild_vector_index.py` 中由 `FETCH_CHUNKS_SQL` 拼出的 `documents` 列表。
store、retriever、collection metadata 全部保持原样。
这正是 C 被选作 baseline 的原因：**如果它赢了，就没有需要接入的东西**。

### 方案 A（CLAP 共享空间）—— 仅改配置

要求音频与文本向量共用一个 collection，也就要求两者共用一个模型。此时上游改动为：

- `.env`：`CHROMA_COLLECTION`、`EMBEDDING_*` 指向 CLAP 端点
- 代码零改动

阻塞点不是接入，而是 **CLAP 的文本编码器能否处理 `rag_query_builder.py` 输出的场景段落**。
先实测，再围绕它做设计。

### 方案 B（双 collection）—— 已选定（ADR 0001），一处真实代码改动

`SemanticRetriever` 需要增加第二个 store 与一个融合步骤。以下是形态示意，不是规定：

- 构造第二个绑定到音频 collection 的 `ChromaTrackVectorStore`
- 对 query 做两次 embedding（文本模型、音频模型的文本编码器）
- 两路都查，按加权和融合（初始 0.5 / 0.5），随后原封不动地进入现有去重 / 补全链路

以下几点已由既有代码决定：

- **去重是免费的。** 现有的 `by_track_id` 循环会保留每首曲目的最高分命中，
  因此"两个 collection 返回同一首歌"已经是被处理好的情况。
- **融合输出必须落在 0..1。** `RetrievedCandidate.score` 会作为 `semantic` 项，
  以 `w_sem` 权重与若干 `tanh` 有界项一起进入 `PersonalizationReranker` 的混合。
  超出该区间会**静默改变整个混合的尺度**。
  两路 0..1 输入 + 权重和为 1.0 即可保证这一点；
  **在启动时加一条校验，比事后调试那个混合便宜得多**。
- **A/B 分流可以用来灰度。** 上游已为 effect reranker 按 `context_id` 做确定性分桶，
  同一套机制可以承载音频融合，因此发布不需要新基建。
- **`ChromaTrackVectorStore` 从全局读配置。** 它的 `__init__` 调用 `get_settings()`
  且**不接受任何参数**，因此在同一进程内让两个 store 共存之前，
  需要先小改构造函数（把 collection 名 / 模型 metadata 参数化）。
  **这是接入工作中唯一不显而易见的一块。**

**每首曲目一个向量**（ADR 0004）意味着音频侧每首最多贡献一个命中，
因此去重循环只在两个 collection 重叠处才真正起作用。

## 容易违反的约束

1. **一个 collection 一个模型**（`_validate_collection_metadata`）。
   在 `VECTOR_COLLECTION_STRICT_VALIDATION=true` 下，不要规划混合 collection。
2. **每条 metadata 都必须带 `spotify_track_id`。** `_normalize_track_id` 会丢弃
   无法解析的命中，而且是**静默丢弃** ——
   忘了这一条的构建看起来像"检索质量差"，而不像 bug。
3. **cosine 空间 + 归一化向量。** `similarity = clamp(1.0 - distance)` 且下界为 0；
   未归一化的向量**不会报错，只会丢失排序信息**。
4. **维度在两侧都会校验。** query 与 index 必须一致，由 `_validate_vector_dimensions` 强制。

## 记账行 —— 已解决，上游零改动

由 ADR 0002 定案：本仓库维护自己的、以 `spotify_track_id` 为键的账本表，
不碰 `music.embeddings`。

**理由对任何想重新考虑这件事的人都很重要。**
`music.embeddings` 仅被 `scripts/rebuild_vector_index.py` 引用 ——
`src/` 下零引用，`/decide` 链路不读它。
它是那个脚本的 `--resume` 游标，不是 embedding 注册表。
而且它的游标查询（`rebuild_vector_index.py:75-87`）按六个字段过滤，
但**不含** `purpose`：

```sql
SELECT COALESCE(MAX(chunk_id), 0) FROM music.embeddings
WHERE vector_store = 'chroma' AND vector_namespace = :ns
  AND model_name = :m AND model_version = :mv AND prompt_version = :pv
  AND status = 'upserted' AND metadata->>'collection_name' = :cn
```

因此，以 `purpose='audio_semantic'` 写进该表的音频行**可能推高歌词重建的高水位**。
复用这张表不仅没有必要，而且**有实际危害**。

**本项目导致的上游 schema 净变更：无。**
