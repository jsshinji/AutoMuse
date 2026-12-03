# ADR 0005 — 推荐来源用现有的 why 显示，暂不扩展接口（A-2）

- **状态**：accepted（2026-12-03 确认）
- **日期**：2026-12-03

## 背景

接口 A-2（[02 架构 §5](../02-architecture.md#5-需要新增或扩展的接口)）设想让讲解屏显示每首推荐曲的检索来源（歌词 / 音频）和重排前后的名次。调查结果（2026-12-03）：

- **recommender 已经按曲返回来源信息**：`/v1/recommendations/decide` 的每个候选有 `score_detail`（`lyrics_hit`、`audio_hit`、两个分支的相似度、融合权重、重排后的 `rerank_score` 等）和 `why`。
- **mimamori 丢弃了这些信息**：`DecisionService` 只把 `track_id`、`title`、`artist`、`album`、`image_url`、`external_url`、`why` 放进 `Recommendation`。`score_detail` 只存入 mimamori 的数据库（`music_recommendation_item`），不在 `GET /decision/latest` 的响应里。
- **重排前的名次在任何地方都没有计算或保存**。recommender 的检索快照表 `music_recommendation_retrieval_snapshot` 只有最终名次和重排前后的分数，而且只写不读。要显示名次变化，需要改 recommender 的编排、模型、两份契约副本，以及 mimamori 的模型、映射、JSON schema 和测试。
- 重排经常不生效：没有足够反馈的驾驶员（展会观众基本都是）会以 `insufficient_feedback` 跳过重排，顺序与检索相同。名次变化在展会上大多显示为“没有变化”。
- **`why` 是一个封闭的集合**：检索阶段的 3 句之一（`lyrics semantic match`、`audio semantic match`、`weighted lyrics/audio semantic fusion`，`retrieval.py`），加上重排时最多一个后缀（`; you like this artist` 等 4 种，`reranker.py` 的 `_explain`）。它已经包含“从歌词 / 音频 / 两者找到”和“为什么排在前面（个人化）”两层信息。
- 这些英文原样显示在车载屏和讲解屏上，违反了画面规格“面向观众的说明用短句日文”（[03 画面 §3](../03-screens.md#3-讲解屏-explainer)）。M1–M4 的回放场景和模拟上游用的是日文 `why`，所以一直没有发现。
- 另外发现 mimamori 的契约文件已经与模型不一致：`music_decision_response.schema.json` 的推荐项是 `additionalProperties: false`，但没有 `album`、`image_url`、`external_url`，带封面的真实响应不能通过这个 schema。

## 决策

1. **不扩展接口**。名次变化（A-2 的后半）不做；第一阶段的讲解屏不显示名次。
2. **来源用现有的 `why` 显示**。前端把封闭集合中的英文翻成观众用的日文（`web/src/copy.ts` 的 `whyLabel`，M5 已实现），例如 `audio semantic match; you like this artist` → “音の雰囲気が、目指す状態に合う曲。よく聴くアーティストの曲です”。集合外的英文视为内部信息，不显示；含日文的文本（场景文件等）原样显示。
3. 以后需要结构化的来源字段（例如做来源的图标或统计）时，最小做法是：mimamori 的 `Recommendation` 增加可选字段，从 recommender 已返回的 `score_detail` 的 `lyrics_hit` / `audio_hit` 导出，recommender 不需要改动。前提是先修正上面的 schema 不一致。

## 影响

### 对其他模块的影响

本决策本身对 `mimamori/`、`recommender/` 无改动。

但 UI 依赖 recommender 的 `why` 原文：recommender 修改 `retrieval.py` 或 `reranker.py` 中的这些句子时，`copy.ts` 的对照表要同步更新，否则新句子在画面上会被隐藏（不会显示错误的内容，只是少了一行说明）。这个依赖记在 `copy.ts` 的注释中。

契约 schema 的不一致属于 mimamori，需要另行修正，不在本模块的范围内。

### 回滚

删除 `whyLabel` 的调用即可回到显示原文。

## 被否决的方案

- **完整实现 A-2（来源 + 重排前后名次）**：两个服务、两份契约副本和 UI 都要改，还要先补上重排前名次的计算；而展会观众大多没有反馈记录，重排不生效，画面上看不到变化。成本与展示效果不相称。
- **mimamori 透传整个 `score_detail`**：其中的键（相似度、权重、affinity、penalty）是工程数值，画面规格要求不显示内部数值；且键随 recommender 的实验变化，会让 mimamori 的契约随之漂移。
- **继续显示英文原文**：违反画面规格，展会观众看不懂。
- **在 recommender 里直接生成日文 `why`**：`why` 也用于 recommender 的检索快照和离线分析，改成面向观众的文案会混淆工程记录与展示文案；多语言时问题更大（见 [ADR 0006](0006-japanese-only.md)）。
