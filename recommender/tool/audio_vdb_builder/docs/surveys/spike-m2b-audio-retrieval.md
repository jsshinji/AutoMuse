# M2b 音频端检索实测

- **日期**：2026-09-18
- **状态**：✅ 完成；方案 B、参考上界与方案 C 均已闭环
- **数据**：50 首带明确唤醒度标签的本地录音（`calm_down` / `refresh_up` 各 25 首）
- **候选结论**：CLAP 可交付，但查询必须先改写成简短音乐属性描述

## 实验设计

84 首音频中只使用两个含义明确的 playlist：

- `心を落ち着くリスト` → `calm_down`（25 首）；
- `元気を出す` → `refresh_up`（25 首）。

`エモいリスト`（27 首）与 `Punk`（7 首）不强行映射，避免把含混标签当成真值。

每个模型使用自己的原生采样率：CLAP 48 kHz、MuQ-MuLan 24 kHz。向量在编码器边界
显式 L2 归一化。指标以 matching 音频分数高于 opposing 音频分数的概率
（pairwise accuracy）为主；平衡数据上的随机基线是 50%。

使用两套在看结果前固定的 query：

1. **scene**：M2a 的 16 条真实形态驾驶舱段落，每条 60–140 词；
2. **anchor**：8 条简短音乐属性描述，每个 effect 4 条，仅用于诊断 query 分布。

## 结果

| 模型 / query | Separation | 正 separation | Pairwise accuracy | Precision@10 |
|---|---:|---:|---:|---:|
| CLAP / scene | +0.00175 | 56.2% | **50.6%** | 48.8% |
| MuQ-MuLan / scene | -0.00255 | 43.8% | **48.4%** | 45.6% |
| CLAP / anchor | +0.06674 | 100% | **76.3%** | 83.8% |
| MuQ-MuLan / anchor | +0.10618 | 100% | **80.5%** | 86.3% |
| MIR 直接信号 baseline | +0.33759 | — | **70.1%** | calm/refresh 均 70.0% |
| 方案 C / `text-embedding-3-small` / scene | -0.00009 | 43.8% | **49.5%** | 51.9% |

scene query 下，两模型都接近随机，但偏差方向相反：

- CLAP：`calm_down` separation -0.03042，`refresh_up` +0.03392；
- MuQ-MuLan：`calm_down` +0.02334，`refresh_up` -0.02844。

anchor query 下两组都为正，说明音频、playlist 标签和模型的跨模态空间本身可分。
失败点是当前驾驶舱长段落与音频文本塔训练时的短音乐描述之间存在分布差异，
不能通过单纯更换成更大的 MuQ-MuLan 解决。

## 性能与环境

本机无 NVIDIA GPU，以下均为 CPU、batch size 1：

| 模型 | 音频编码 | 峰值进程 RSS | 运行环境 |
|---|---:|---:|---|
| CLAP | 0.41 秒/首 | 约 0.74 GiB | Torch 2.14.0 / Transformers 5.17.0 |
| MuQ-MuLan | 9.41 秒/首 | 约 2.90 GiB | Torch 2.14.0 / Transformers 4.57.6 / muq 0.1.0 |

MuQ-MuLan 约慢 23 倍、峰值内存约为 CLAP 的 4 倍。`muq 0.1.0` 在 Transformers 5.17
会因 Wav2Vec2Conformer 配置缺少 `_attn_implementation` 而失败，因此 `reference` extra
已固定为 `transformers<5`。

## 方案 C baseline

`scripts/spike_mir_baseline.py` 对同一批 50 首提取：

- BPM；
- RMS dBFS；
- 频谱质心；
- 过零率。

不使用 playlist 标签拟合权重，只按已知物理方向标准化后平均，直接信号排序达到 70.1%。
脚本同时生成无标签泄漏的结构化文本，例如 tempo / energy / brightness / rhythmic texture，
供现有文本 embedding 使用。

完整“特征文本 → 现有文本 embedding”评测使用 `text-embedding-3-small`（1536 维），
将 16 条 scene query 与 50 条无标签泄漏的 MIR 文档放进同一向量空间。结果为 49.5%，
接近随机；其中 `calm_down` 平均 separation 为 +0.00200，`refresh_up` 为 -0.00219。
这说明简单的特征文本化无法把长场景中的目标效果稳定映射到声学标签文档。

## 结论

1. **不能把现有驾驶舱段落直接送进音频文本塔。** 两个模型都已实测失败。
2. **应增加 query adapter**：把场景压缩成短音乐属性描述（tempo、energy、mood、texture、
   instrumentation），再送入 CLAP 文本塔。
3. **CLAP 仍是交付首选。** MuQ 只领先 4.2 个百分点，却有不可商用许可证、23 倍 CPU
   耗时和约 4 倍内存成本。
4. **方案 B 有可测增益，且已跨过方案 C gate。** CLAP anchor 比完整方案 C 高 26.8 个
   百分点，也比 MIR 直接信号 baseline 高 6.2 个百分点；ADR 0005 可以接受。

## 可复现入口

```text
python scripts/spike_audio_retrieval.py --encoder clap --query-set scene
python scripts/spike_audio_retrieval.py --encoder clap --query-set anchor
python scripts/spike_audio_retrieval.py --encoder muq_mulan --query-set scene
python scripts/spike_audio_retrieval.py --encoder muq_mulan --query-set anchor
python scripts/spike_mir_baseline.py
python scripts/spike_scheme_c_embedding.py
```

模型向量和文本向量缓存到 `audio/cache/m2b/`，重复评测不会重新编码音频或重复调用 endpoint。
