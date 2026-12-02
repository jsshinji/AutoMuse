# ADR 0006 — 仓库定位：从调研仓库转为音频向量库 builder

- **状态**：accepted
- **日期**：2026-09-30
- **关闭**：仓库定位（取代 readme 初稿「调研 / 验证仓库」的定位）
- **补充**：ADR 0004 的「来源」一节（见下文「对 ADR 0004 的补充」）

## 背景

本仓库最初是一个 PoC / spike 仓库，要回答的问题是「用什么开源方案把音频和歌词一起构建成
可检索的向量库」。截至 2026-09-20，这个问题已经回答完毕：

- 架构（ADR 0001–0004）与模型（ADR 0005）全部定案；
- M0–M5 全部收口，`TAN_recommender` 已合入双 collection 检索代码（`0a88472`），
  并在此基础上做了查询缓存、音频 A/B、检索快照与离线评估（`6114919`、`565836c`）。

此后发生的三件事改变了本仓库的角色：

1. **上游把音频侧的职责明确划给了本仓库。** `TAN_recommender/docs/architecture/service-overview.md`
   写明「音频素材与音频索引构建属于外部 `TAN_audio_VDBBuilder`」；其上线计划
   （`docs/plans/text-audio-hybrid-rag-rollout-plan.md` §0）把「音频素材采集」排除在上游范围之外，
   交给 builder 仓库。
2. **`audio_v1` 需要能被重建，而它目前无法重建。** 2026-09-22 上游记录：Chroma volume 丢失过一次，
   本地 84 个 WAV 切片也不在了；歌词库可从 PostgreSQL 重建，`audio_v1` **只能回到本仓库重新采集**。
   一次性的 spike 产物满足不了这个要求，可重复执行的构建流程才行。
3. **两个采集工具已并入 `tools/`**（`db02d6f`）：`TAN_spotify_previewer`（按歌单逐首播放三段并记
   JSONL 日志）与 `TAN_audio_loopback`（WASAPI 环回录音，静音分段）。原先由人工在仓库外完成的
   「准备 30s 切片」一步，现在有了仓库内的工具链。

## 决策

本仓库的定位改为：**为 `TAN_recommender` 构建并维护音频向量库的 builder。**

它对上游承诺三件交付物，并对它们的可重建性负责：

| 交付物 | 形态 | 契约 |
|---|---|---|
| 音频 collection | Chroma collection（当前 `audio_v1`） | [upstream-contract.md](../upstream-contract.md) §1–§2 |
| CLAP query embedding endpoint | OpenAI 兼容 HTTP 服务 | [upstream-contract.md](../upstream-contract.md) §3 |
| 构建账本 | PostgreSQL schema `audio_vdb`（ADR 0002） | [upstream-contract.md](../upstream-contract.md) §4 |

实现它们的是一条四段管线：**采集 → 盘点 → 构建 → 服务**，见 [pipeline.md](../pipeline.md)。

### 范围变化

| | 调研阶段（至 2026-09-20） | builder 阶段（自 2026-09-30） |
|---|---|---|
| 核心产出 | 选型结论 + 一个能被消费的 collection | **可重复构建**的 collection + 稳定契约 |
| 音频来源 | 假定已就绪，仓库外准备 | 仓库内 `tools/` 采集，产物落 `audio/` |
| 成功判据 | ADR 定案、跑通一次构建、上游能接入 | 见下文「新的 Definition of Done」 |
| 模型 / 架构 | 待选 | **冻结**，变更须新 ADR 且附实测证据 |
| 精度评估 | 不在范围 | 仍不在范围，归属 `TAN_recommender` |

### 新的 Definition of Done

builder 在以下条件全部满足时视为「可交付」：

1. 从空的 `audio/` 出发，按 [runbook.md](../runbook.md) 能**只用本仓库工具**重建出符合契约的 collection；
2. collection 覆盖 **≥ 100 首**，且覆盖 `TAN_recommender` 歌词库中的全部曲目（2026-09-22 为 72 首，
   当时已全部覆盖）；
3. 增量补曲（歌单新增曲目）不需要重录已采集曲目，也不需要重建已入库向量；
4. 上游严格校验（`VECTOR_COLLECTION_STRICT_VALIDATION=true`）下 `available=True`；
5. 契约任一字段的变化都伴随 `prompt_version` 或 collection 名的变化，并在契约文档中记录。

第 1、3 条**当前不满足**，缺口见 [roadmap.md](../roadmap.md)（此后以 roadmap 的状态表为准）。

### 调研资产如何处理

- `docs/surveys/` 与 `docs/decisions/` 保留，前者改为**只读归档**（结论已沉淀到 ADR）；
- `scripts/spike_*.py`、`src/tan_audio_vdb/eval/` 等调研代码暂不删除 ——
  更换模型或 query adapter 时，它们是重新跑 M2a / M2b 的唯一途径。是否搬迁由后续代码整理决定；
- M0 / M4 的脚本（`inventory_audio.py`、`build_index.py`）从「里程碑脚本」转为**管线的正式入口**。

## 对 ADR 0004 的补充

ADR 0004 写的是「本仓库只读取它们，**不实现任何下载 / 抓取 / 拉取逻辑**」。
`tools/` 并入后这句话不再成立：本仓库现在包含通过 Spotify 播放 + 系统环回录音来产出切片的工具。

ADR 0004 的其余决定不变（本地文件、mp3/wav、每首一个向量），并在此明确两个此前没有写下的事实：

- **「30s 切片」的真实构成是三段 10s 的拼接**：previewer 在曲长 `L` 的 `L/6`、`L/2`、`5L/6`
  处各播 ±5s，段间用 `seek` 衔接（实测往返约 0.13s），loopback 以曲间 3s 停顿为界静音分段，每首切出一个文件。
  M0 实测时长 31.0–32.7s 与此吻合。它不是连续的 30 秒。
- **采集方式的合规依据需要单独确认。** 录制流媒体播放输出是否被所用账号的服务条款与所在地法律允许，
  本 ADR 不作判断；在确认之前，采集产物只用于本地构建，不对外分发（与 `audio/` 被 Git 忽略的现状一致）。
  该项列入 [roadmap.md](../roadmap.md) 的待确认事项。

## 影响

### 上游影响

无代码影响。上游对本仓库的依赖面不变：一个 collection + 一个 endpoint。
契约从 readme §3 与交接文档 §3 中抽出，集中到 [upstream-contract.md](../upstream-contract.md)，
此后以该文档为准。

### 回滚

纯文档与定位变更，无运行时影响。

## 被否决的方案

- **把采集工具留在独立仓库，本仓库继续只读 `audio/`**：采集与盘点之间有隐式耦合
  （录音文件的一基序号 ↔ 播放日志的零基 `index`，见 `pipeline/audio_inventory.py`），
  分仓后任一侧改文件名或日志字段都会静默打断映射，而 §3.4 的契约决定了这类错误会表现为
  「检索质量差」而不是报错。放在同一仓库才能用测试把两端钉住。
- **把 builder 并入 `TAN_recommender`**：上游已明确把音频素材与构建划在外部；CLAP、torch、
  采集工具的依赖和 Windows 专属录音不该进入推荐服务的依赖树。
- **维持「调研仓库」定位、只补文档**：解决不了「`audio_v1` 无法重建」这个已经发生过的问题。
