# 调研与验证记录（归档）

**只读。** 这里是本仓库作为调研仓库期间（2026-09-14 – 09-20）的 M0–M5 记录。
结论已经沉淀到 `docs/decisions/` 的 ADR 0001–0005，仓库定位已改为 builder（ADR 0006）。

- 要了解**现在交付什么** → [upstream-contract.md](../upstream-contract.md)
- 要**构建** → [runbook.md](../runbook.md)
- 想推翻某个结论（例如换模型）→ 先读这里对应的实测记录，再按下文的初筛标准与 spike 要求重跑，
  结论写成新 ADR。下文的标准和 baseline 要求**在那种情况下仍然有效**。

文中的「当前」「下一步」均指当时，不代表现状。

文中「readme §N」指调研阶段的 readme（最后版本见 `git show 2f8d96c:readme.md`）。其中 §3「上游接口约束」现由 [upstream-contract.md](../upstream-contract.md) 承担，§5「音频来源」见 ADR 0004 / 0006，§6「决策记录」见 `docs/decisions/`。

## 索引

| 文档 | 阶段 | 状态 |
|---|---|---|
| [audio-embedding-landscape.md](audio-embedding-landscape.md) | M1 调研与初筛 | ✅ 2026-09-14 |
| [spike-m2a-text-tower.md](spike-m2a-text-tower.md) | M2a 文本端实测 | ✅ 2026-09-15 |
| [m0-audio-inventory.md](m0-audio-inventory.md) | M0 音频盘点 | ✅ 2026-09-18（84/100） |
| [spike-m2b-audio-retrieval.md](spike-m2b-audio-retrieval.md) | M2b 音频端实测 | ✅ 2026-09-18 |
| [m4-index-build.md](m4-index-build.md) | M4 Audio collection 构建 | ✅ 链路完成；⚠️ 84/100 |
| [m5-upstream-integration.md](m5-upstream-integration.md) | M5 上游双库接入 | ✅ 2026-09-19（双库实链通过） |
| [m5-recommender-change-audit.md](m5-recommender-change-audit.md) | M5 上游改动审计 | ✅ 2026-09-19 |
| [m5-integration-notes.md](m5-integration-notes.md) | M5 接缝分析笔记（原 `docs/plans/upstream-integration.md`） | ✅ 2026-09-19 |

**结论**（ADR 0005）：选择 `laion/larger_clap_general` 配合音乐属性 query adapter。
CLAP anchor 检索为 76.3%，超过 MIR 直接信号 baseline 的 70.1% 和完整方案 C 的 49.5%。

## 初筛标准（M1）

候选必须**全部**满足以下条件，才进入 M2：

| 标准 | 门槛 | 理由 |
|---|---|---|
| 活跃度 | 近 12 个月内有提交 | 已停维的项目带来的成本大于收益 |
| 许可证 | 宽松许可（Apache-2.0 / MIT / BSD） | 成果最终要进产品 |
| 本地可跑 | 无需托管 API，能在开发机上跑 | 与 TAN_recommender 已有的本地 Ollama 方式一致 |
| 文本端输入 | 接受自由文本，而非仅固定标签集 | 上游喂进来的是 LLM 写的场景段落 |
| 输出 | 固定维度稠密向量，可做 cosine 比较 | [upstream-contract.md](../upstream-contract.md) §1 |
| 切片长度 | 能处理约 30s 输入且无需强制再分块 | 语料是预切好的 30s 切片（ADR 0004） |
| 输入格式 | 能解码或直接接受 mp3 与 wav | ADR 0004 |

**被否决的候选也要记录。** 一个写明了落选理由的候选，
可以让下一个人不必重新评估它。

### 例外：参考上界（reference upper bound）

**许可证不可商用、但技术上明显更强的模型，可以作为"参考上界"纳入实测。**

理由：候选好不好是个相对判断，没有标尺就只能给出"看起来还行"这类无法支撑决策的结论。
一个不可交付的强模型能把结论变成数字 —— 我们放弃了多少、值不值得去争取授权。

纳入时必须满足：

- 在报告中**明确标注"不可交付"**，不得与候选混列；
- **绝不写入任何会被上游消费的 collection**，不进入全量构建，不分发其权重或产出的向量；
- 仅出现在评测报告与 ADR 中。

当前唯一适用者是 MuQ-MuLan（CC-BY-NC-4.0），见
[audio-embedding-landscape.md §4](audio-embedding-landscape.md)。

## Spike 记录（M2）

每个候选一个文件，命名为 `spike-<名称>.md`，**至少**报告：

- embedding 维度，以及**向量是否已 L2 归一化** ——
  上游计算 `clamp(1.0 - cosine_distance)` 且下界为 0，
  因此未归一化的向量**不会报错，只会丢失排序信息**
- 每个 30s 切片的墙钟耗时，以及显存 / 内存峰值
- **文本编码器究竟能否接受驾驶舱场景段落** ——
  这是方案 A 的核心风险，**必须实测，不要假设**
- 一次 sanity 检索：给定 `calm_down` 场景文本，
  低唤醒度音频的排名是否高于高唤醒度音频？
  上游的目标词表恰好就是 `calm_down` / `refresh_up`，所以这才是关键的那条轴

## 必须做的 baseline

方案 C（音频标签文本化，走现有文本 embedder）**必须与各候选一同实测，不可跳过**。
它是方案 B 必须跨过的门槛 —— 若双 collection 设计打不过"标签当文本"，
那么它多出来的那些活动部件就不成立，
此时应当**重新审视 ADR 0001，而不是在它之上继续建设**。
