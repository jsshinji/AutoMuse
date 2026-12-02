# ADR 0005 — CLAP 配合音乐属性查询适配层

- **状态**：accepted
- **日期**：2026-09-18
- **关闭**：M2.5 模型选型

## 背景

M2b 在 50 首平衡标注音频上发现：将现有 60–140 词驾驶舱场景段落直接送入模型时，
CLAP 与 MuQ-MuLan 的 pairwise accuracy 分别只有 50.6% 与 48.4%，均接近随机。

换成在看结果前固定的简短音乐属性描述后，CLAP 达到 76.3%，MuQ-MuLan 达到 80.5%。
因此核心问题是 query 分布，而不是音频不可分或 CLAP 音频塔失效。

MuQ-MuLan 比 CLAP 高 4.2 个百分点，但 CPU 音频编码慢约 23 倍、峰值进程内存约 4 倍，
且权重为 CC-BY-NC-4.0，不可进入交付路径。

## 决策

拟选择 `laion/larger_clap_general` 作为交付模型，同时把方案 B 的 query 路径改为：

```text
驾驶舱场景 + target_effect
  → 音乐属性 query adapter
  → 简短英文音乐描述
  → CLAP text tower
  → audio collection
```

适配后的描述只保留 tempo、energy、mood、texture、instrumentation 等声学检索属性，
不把完整驾驶舱叙事直接交给 CLAP。

方案 C gate 已完成：`text-embedding-3-small` 对 16 条 scene query 与 50 条 MIR 特征文本
的 pairwise accuracy 为 49.5%，CLAP 配合短音乐属性 query 为 76.3%，领先 26.8 个百分点。
CLAP 同时比 MIR 直接信号 baseline 的 70.1% 高 6.2 个百分点，因此接受本 ADR。

## 影响

### 上游影响

`TAN_recommender` 除双 collection 与融合外，还需新增音频 query adapter。
它可以复用现有 LLM 调用，但必须使用独立 prompt/version，并把输出限制为短音乐描述。
歌词 collection 继续使用原 scene query，不受影响。

### 回滚

把音频融合权重置 0 即回到纯歌词链路。query adapter 只服务音频分支，移除时不会改变
歌词 collection 或现有 query embedding。

## 被否决的方案

- **直接使用现有 scene query**：两模型均接近随机，已有实测否决。
- **MuQ-MuLan 作为交付模型**：仅领先 4.2 个百分点，但许可证不可商用且资源成本显著更高。
- **跳过方案 C gate 直接接受 ADR**：违反 ADR 0001 中“方案 B 必须超过 C baseline”的约束。
