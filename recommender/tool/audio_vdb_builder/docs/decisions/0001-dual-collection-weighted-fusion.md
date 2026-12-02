# ADR 0001 — 方案 B：双 collection + 加权和融合

- **状态**：accepted
- **日期**：2026-09-14
- **关闭**：O2、O5

## 背景

歌词文本承载的是**叙事内容**，不是**声学感受**。而上游的 `target_effect` 词表就是
`Literal["calm_down", "refresh_up"]` —— 一条**唤醒度（arousal）二分轴**，
这恰好是音频 embedding 擅长、歌词 embedding 不擅长的维度。

`chroma_store.py:_validate_collection_metadata` 会比对
`embedding_provider / embedding_model / embedding_model_version / prompt_version /
embedding_dimensions / hnsw:space`，在 `VECTOR_COLLECTION_STRICT_VALIDATION=true` 时
任一不符即抛错。因此**一个 collection 只能容纳一个模型产出的向量**，
歌词与音频向量混放在同一个 collection 是无法表达的。

## 决策

在现有歌词 collection 之外，**另建一个独立的音频 Chroma collection**。
两路分别检索，按 **50:50 加权和**融合，再把融合结果交给现有的去重 / 补全链路。

```text
场景文本 ──text-embed───► collection: lyrics_*  ──► Top-K₁ ┐
                                                           ├─ 0.5/0.5 ─► Top-K
场景文本 ──audio-model──► collection: audio_*   ──► Top-K₂ ┘
             文本编码器
```

权重初值为 50:50，后续**依据证据调优**，而不是现在凭感觉定。

## 影响

### 上游影响

只涉及一个类：`SemanticRetriever`
（`src/tan_recommender/application/recommendation_v2/retrieval.py`）。
它需要增加第二个 store、第二次 query embedding，以及在现有 `by_track_id` 循环之前的融合步骤。
下游完全不变 —— reranker、orchestrator、response model 消费的是 `RetrievedCandidate`，不是 store。

有两个既有行为让这件事比看上去更便宜：

- `by_track_id` 循环**已经**会保留每首曲目的最高分命中，因此两个 collection 返回同一首歌是已处理的情况；
- effect reranker 的 A/B 分流**已经**按 `context_id` 做确定性分桶，所以灰度发布不需要新基建。

### 对融合分数的硬约束

`RetrievedCandidate.score` 会作为 `semantic` 项，以 `w_sem` 权重参与
`PersonalizationReranker` 的混合，与若干 `tanh` 有界项相加。
**融合后的分数必须落在 0..1。**
两路输入本身已是 0..1（来自 `clamp(1.0 - cosine_distance)`），凸组合天然保持这一点 ——
这也是此处选**加权和**而非 RRF 的第二个理由：RRF 的原始输出并不在这个尺度上。

### 回滚

音频项权重置 0，即精确退化为当前行为。本仓库从不写入歌词 collection。

## 被否决的方案

- **方案 A（CLAP 共享空间，单 collection）** —— 上游零代码改动，但 CLAP 的文本端训练语料是
  音频字幕（"upbeat electronic with heavy bass"），不是驾驶舱场景段落。
  这个分布差距正是全部风险所在，且**尚未实测**。保留为 M2 spike；
  若实测表现好，可提新 ADR 取代本条。
- **方案 C（音频特征文本化）** —— 保留为 M2 的 **baseline**，而非主线：
  它把音频经过两次有损压缩（音频 → 离散标签 → 文本），上限更低。
  但它的价值在于**充当 B 必须跨过的门槛** —— 若 B 打不过 C，说明这些额外复杂度不值得。
- **RRF 代替加权和** —— 基于排名的融合会丢弃下游 reranker 混合所依赖的分数量级，
  且其输出无论如何都需要重新归一化到 0..1。仅当两个 collection 的分数尺度被证明严重失配时才重新考虑。
