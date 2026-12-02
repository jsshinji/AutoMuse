# M1 — audio embedding 方案全景与初筛

- **日期**：2026-09-14
- **阶段**：M1（不需要音频文件，可在音频就位前完成）
- **产出**：进入 M2 的候选名单 + 落选记录

初筛标准见 [README](README.md)。本文只做**桌面调研**，所有性能数字均来自论文或第三方基准，
**未经本地实测** —— 实测是 M2 的工作。

---

## 1. 结论速览

| 模型 | 许可证 | 最近推送 | 权重可得 | 结论 |
|---|---|---|---|---|
| **LAION-CLAP**（`larger_clap_general`） | code CC0 / HF 权重 Apache-2.0 | 2025-05 | ✅ | **进入 M2（主候选）** |
| **MS-CLAP**（microsoft/CLAP） | MIT | 2024-09 | ✅ | **进入 M2（备选）** |
| **MuQ-MuLan** | code MIT / **权重 CC-BY-NC-4.0** | — | ✅ | ⚠️ **不可交付，但纳入 M2 作参考对比** |
| M2D-CLAP（NTT） | **NOASSERTION**（LICENSE.pdf） | 2026-02 | ✅ | ❌ 许可证不明，疑似评估用途 |
| HeartCLAP | Apache-2.0 | 2026-04 | ❌ **未发布** | ⏸ 观察，权重发布后重评 |
| SLAP | 论文 CC-BY-4.0 | — | ❌ 未见发布 | ⏸ 观察 |
| WAVE | Apache-2.0 | 2026-07 | ✅ | ⏸ 观察（音视频向，非音乐专用） |
| Omni-Embed-Audio / ALM2Vec | 论文阶段 | 2026 | ❌ | ⏸ 观察 |

**M2 实测名单**：

| 角色 | 模型 | 说明 |
|---|---|---|
| 主候选 | `laion/larger_clap_general` | 可交付 |
| 备选 | `msclap` | 可交付 |
| **参考上界** | **`OpenMuQ/MuQ-MuLan-large`** | **不可交付**，仅用于量化"我们放弃了多少" |
| baseline | 方案 C（标签文本化） | 必测，B 必须跨过的门槛 |

MuQ-MuLan 的作用是**标尺**，不是候选 —— 详见 §4。

---

## 2. 主候选：LAION-CLAP

### 为什么它排第一

不是因为它最强，而是因为**它是唯一同时满足"许可证可商用 + 权重可下载 + 集成成本近乎为零"的成熟选项**。

- **已在 `transformers` 主线中**：`ClapModel` / `ClapProcessor` 是官方实现，
  不需要 clone 仓库、不需要 `laion-clap` 这个 PyPI 包（它自 2025-05 未推送）。
  这一点很重要：M2 的 spike 可以直接 `pip install transformers` 开跑。
- **维度 512**（`projection_dim: int = 512`，`configuration_clap.py`）—— 维度小，
  索引体积与查询延迟都低。
- **采样率 48 kHz**（`ClapFeatureExtractor` 默认 `sampling_rate = 48000`）。
- **文本端与音频端对称**：`get_text_features()` / `get_audio_features()`，
  正是方案 B 所需的形态（用文本查音频库）。

### ⚠️ 关键风险：`larger_clap_music` 权重疑似损坏

**不要因为名字里有 "music" 就选 `laion/larger_clap_music`。**

MTEB 仓库 issue #5069 报告该 checkpoint 的**文本塔坍缩**：无论输入什么文本，
输出几乎是同一个向量。

| 指标 | `larger_clap_music` | 正常 checkpoint |
|---|---|---|
| 文本两两 cosine 相似度均值 | **0.9993** | 0.2–0.3（issue 语料）|
| pooler 输出标准差 | 0.005 | ~0.4 |
| hit_rate@5 | 0.0133–0.0167 | 0.21–0.29 |

> **M2a 实测补充（2026-09-15）**：本仓库语料上，坏 checkpoint 为 **0.9999**，
> 健康的 `larger_clap_general` 为 **0.7212** —— 两者相差 0.28，区分依然干净。
> 但健康值远高于上表的 0.2–0.3，因为我们的场景文本高度同质。
> **判据是"是否接近 1.0"，不是"是否落在 0.2–0.3"。**

`hit_rate@5` **低于随机基线（0.0192–0.0233）**。
该 issue 目前**仍为 open**，判定为 checkpoint 自身问题（训练产物或权重损坏），
而非调用方式问题 —— 因为同一份复现代码在 `clap-htsat-unfused` 与
`larger_clap_general` 上工作正常。

**这个失败模式对本项目格外危险**：文本塔坍缩不会报错，
只会让检索结果看起来"质量差"。若不知情，极可能误判为"音频模态无用"而否掉整个方向。

**因此 M2 必须用 `laion/larger_clap_general`**（其描述明确为
"trained on general audio, **music** and speech"），
并且**把"文本两两相似度均值"作为 spike 的必测项** —— 见 §6。

### 已知弱点

- 最近推送 **2025-05**，距今约 16 个月，**未达 README 的"12 个月内"活跃度门槛**。
  破例接纳的理由：模型已进入 `transformers` 主线，
  实际维护责任已转移到 HuggingFace，上游仓库停更不等于不可用。
  **这是一次有意识的破例，不是疏漏。**
- 文本端训练语料是**音频字幕**，不是驾驶舱场景段落 —— 这正是 ADR 0001 中方案 A 的核心风险，
  在方案 B 下同样存在（我们仍然用场景文本去查音频库）。**M2 必须实测这一点。**

---

## 3. 备选：MS-CLAP（microsoft/CLAP）

- **MIT 许可证**，最干净的一个。
- PyPI 包 `msclap`，API 简洁：`get_text_embeddings()` / `get_audio_embeddings()`。
- 有 2022 / 2023 两个版本。
- **最近推送 2024-09**（约 24 个月），活跃度比 LAION-CLAP 更差。
- **文档未明确针对音乐**：README 强调"acoustic concepts"，
  示例数据集是 ESC50（环境音），音乐是否在训练分布内不明确。

定位为**备选**：当 LAION-CLAP 在 M2 暴露问题时的第二选择，而不是并列主候选。

---

## 4. 参考上界：MuQ-MuLan（不可交付，但纳入实测）

腾讯 AI Lab 出品，**音乐专用**的文本-音乐对齐模型，约 700M 参数。
**它不能进入产品**（权重 CC-BY-NC-4.0，禁止商业使用，已在 HF 模型卡确认：
"The model weights ... are released under the CC-BY-NC-4.0 license."）。

但它仍然被纳入 M2 实测，作为**参考上界（reference upper bound）**。

### 为什么值得多花这份成本

因为"主候选够不够好"这个问题，**没有标尺就无法回答**。

若 M2 只测 LAION-CLAP，得到的结论形如"检索结果看起来还行 / 不太行" —— 这既无法支撑
ADR 0005 的选型，也无法回答上游最终关心的问题：
**音频模态到底值不值得这些复杂度。** 加入 MuQ-MuLan 后，M2 能产出三个带数字的判断：

| 对比 | 回答的问题 |
|---|---|
| CLAP vs 方案 C | 音频模态是否有增益（**下界**，决定项目是否继续） |
| CLAP vs MuQ-MuLan | 许可证妥协的代价有多大（**上界**，决定是否值得争取授权） |
| MuQ-MuLan vs 方案 C | 音频模态的**理论天花板** |

**第二行尤其重要。** 若差距很小，说明选 CLAP 没有损失多少，可以安心交付；
若差距很大，那就不是一个技术问题而是一个**商务问题** ——
值得去和腾讯谈商业授权，或者持续跟踪 HeartCLAP 的权重发布。
**这个判断只能靠实测得出，拍脑袋给不出结论。**

### 公开基准上的差距（MagnaTagATune 零样本音乐标注）

| 模型 | ROC-AUC | PR-AUC | 训练数据 |
|---|---|---|---|
| LAION-CLAP | 73.9 | 25.0 | 4K 小时 |
| MS-CLAP 2023 | 75.9 | 28.9 | — |
| MuLan（Google） | 78.2 | — | 370K 小时 |
| **MuQ-MuLan** | **79.3** | **29.3** | 130K 小时 |

来源：MuQ 论文 Table 5（arXiv:2501.01108）。

**但请注意：这不是本项目的任务。** 音乐标注 ≠ 用驾驶舱场景段落检索音频。
公开基准只说明"大致存在约 5.4 个百分点的差距"，
**真正的差距必须用我们自己的场景文本测出来** —— 这正是把它放进 M2 的理由。

### 技术上对本项目的额外吸引力

- **维度同为 512** —— 与 LAION-CLAP 一致（论文："the embedding dimension d=512"），
  因此它是**可直接替换的对照组**：collection 结构、索引体积、上游契约全都不用改，
  换个模型重建一次即可对比。这让这次实测的成本比预想低很多。
- **原生中文** —— 官方示例直接给出中文 query（"一首适合海边风景的小提琴曲，节奏欢快"），
  对中日英混合曲库是好消息。而 LAION-CLAP 的文本端是 RoBERTa（英文），
  **中日文歌曲的检索表现是它的未知风险**，正好用 MuQ-MuLan 来量化这个风险。

### ⚠️ 实测时必须注意

1. **采样率不同：MuQ-MuLan 要求 24 kHz，CLAP 要求 48 kHz。**
   仓库明确写了 "strictly require 24 kHz"。
   因此 M2b 需要**两条解码路径**，且**绝不能把同一批重采样结果喂给两个模型** ——
   否则对比结果无效。这是本次对比最容易出错的地方。
2. **许可证边界要守住。** CC-BY-NC 的定义是
   "primarily intended for commercial advantage or monetary compensation"。
   内部选型评测是否属于"商业优势"存在**灰区**，并非明确豁免。
   因此本项目的自我约束是：
   - ✅ 用于 M2 对比实测、产出评测数字、写进 ADR
   - ❌ **不写入任何会被上游 `TAN_recommender` 消费的 collection**
   - ❌ **不进入 M4 全量构建**
   - ❌ 不分发其权重或其产出的向量

   即：**它只出现在评测报告里，不出现在交付物里。**
   若法务对灰区有顾虑，放弃这一项对比即可，不影响主线。

> 若该项目将来改换许可证，或本项目确定为纯研究用途，应立即重评为主候选 ——
> 它在技术上是最强的那个。

---

## 5. 落选记录

> 写明理由，避免下一个人重复评估。

### M2D-CLAP（NTT）—— 许可证不明 ❌

- 活跃度**通过**（最近推送 2026-02），是候选中最活跃的之一。
- 但仓库许可证为 GitHub `NOASSERTION`，实际条款在一个 **`LICENSE.pdf`** 里。
  NTT CS Lab 的惯例是"评估用途许可"（royalty-free license to **evaluate** the Software，
  用于测试/分析/评估论文中的方法），而非开源许可。
- 维度 **3840**，是 CLAP 的 7.5 倍 —— 索引体积与查询成本显著更高。

**在法务确认许可证之前，不投入实测。** 如需重评，第一步是取得 `LICENSE.pdf` 全文并确认商用条款。

### HeartCLAP —— 许可证理想，但权重未发布 ⏸

Apache-2.0（代码与权重均是，2026-02 明确更新过许可证），
2026-04 仍在推送，论文报告其 WikiMT-X 文本→音乐检索 **R@1 = 4.37**，
显著优于 LAION-CLAP 的 **0.71**。纸面上这是最理想的候选。

**但 HeartCLAP 的权重至今未发布。**
HF 组织页 `HeartMuLa` 下共 6 个模型（HeartMuLaGen、HeartCodec、HeartTranscriptor、
HeartMuLa-oss-3B 系列），**没有 HeartCLAP**；
HuggingFace 官方成员在仓库 issue #4 请求发布 HeartCLAP，
该 issue **仍为 open 且无维护者回复**。

**没有权重的 Apache-2.0 等于没有许可证。** 列为观察项 —— 一旦发布应立即评估，
它有可能取代 LAION-CLAP 成为主候选。

### SLAP ⏸

BYOL 范式、无负样本的音乐理解预训练，论文声称文本-音乐检索优于 CLAP，
且**明确针对"模态鸿沟"**（modality gap，即文本与音频嵌入分处空间不同区域）——
这恰好是本项目最担心的问题。但**未见公开权重或代码发布**，仅论文（CC-BY-4.0）。观察。

### WAVE / Omni-Embed-Audio / ALM2Vec ⏸

- **WAVE**：Apache-2.0，2026-07 推送，ICLR 2026 Oral，但定位是**音视频**统一嵌入，
  不是音乐专用；仅 47 stars，生态尚未形成。
- **Omni-Embed-Audio / ALM2Vec**：基于多模态 LLM 的检索编码器，2026 年论文阶段，
  未见可用权重。且 LLM-based 方案的单条编码成本远高于 CLAP 类，
  与本项目"本地可跑"的门槛冲突。

---

## 6. 交给 M2 的具体任务

M1 的价值在于把 M2 的范围收窄到**两个候选 + 一个参考上界 + 一个 baseline**，并指出必须测什么。

> **进度（2026-09-18）**：第 1–3 项已在 M2a 完成，见
> [spike-m2a-text-tower.md](spike-m2a-text-tower.md)。第 4–7 项已在
> [spike-m2b-audio-retrieval.md](spike-m2b-audio-retrieval.md) 实测；方案 C 的最终文本
> embedding 对比也已闭环，CLAP anchor 76.3% 高于方案 C 的 49.5%。

### 必测项（按优先级）

1. ✅ **文本塔健康度自检 —— 最高优先级。**（M2a 已完成）
   取 20–30 条差异明显的驾驶舱场景文本，编码后计算**两两 cosine 相似度均值**。

   > ⚠️ **本条初稿写的"正常 0.2–0.3"不适用于本项目语料。**
   > 那个区间来自 issue #5069 的跨领域文本，而我们的场景语料高度同质。
   > M2a 实测：健康模型为 **CLAP 0.72 / MuQ-MuLan 0.85**，坍缩的为 **0.9999**。
   > 判据应当是"是否接近 0.9999"，而不是"是否落在 0.2–0.3"。

   这一步成本极低，却能挡住整个项目最隐蔽的失败模式。**在跑任何检索之前先做。**
   M2a 已确认它确实抓住了坏 checkpoint。

2. ✅ **场景文本分布适配性。**（M2a 已完成：PASS）
   CLAP 文本端训练语料是音频字幕。用 `rag_query_builder.py` 真实输出的场景段落
   （而不是人工编的"calm piano music"）去编码，看检索结果是否仍然合理。
   **这是方案 B 能否成立的关键假设，必须用真实文本测。**

3. ✅ **归一化。**（M2a 已完成）`get_text_features()` / `get_audio_features()`
   的输出**不保证已归一化**，需显式 `torch.nn.functional.normalize()`。
   按 readme §3.2，未归一化向量在上游**不会报错，只会丢失排序信息**。

   > M2a 发现：**这一项的结果取决于 transformers 版本。**
   > v5 在 `get_text_features` 内部就做了 `F.normalize`，v4 不做。
   > 所以 Colab（v5）上三个模型都报"已归一化"——这是版本行为，不是模型属性。
   > **入库前仍须显式归一化**，因为构建环境的版本无法保证。

4. ⚠️ **唤醒度 sanity 检索（M2b）—— 已被 M2a 提升为重点验证项。**
   给定 `calm_down` 场景文本，低唤醒度音频排名是否高于高唤醒度音频。
   这是上游 `target_effect` 真正依赖的那条轴。

   > M2a 在**文本侧**测得：CLAP separation `+0.0028`（未达阈值 0.01）、
   > MuQ-MuLan `+0.0203`（达标），相差 **7.2 倍**。
   > 两者方向都对，但 CLAP 的余量很薄。
   >
   > 这**不否决方案 B** —— 唤醒度本就是声学属性而非文本属性，
   > 文本侧分不开而音频侧分得开正是引入音频模态的理由。
   > 但它把本项从常规检查**提升为重点验证项**：必须认真设计，不能随手跑一次。

5. **与参考上界 MuQ-MuLan 的对比（M2b）。**
   在**同一批切片、同一批场景文本**上，跑主候选与 MuQ-MuLan，对比 §4 表格中的三个问题。
   注意两者采样率不同（48k vs 24k），**必须各自独立重采样**。

6. **中日文曲目的命中表现（M2b）。**

   > **修正**：本条初稿写作"中日文场景文本与中日文曲目都是风险"，范围过宽。
   > 上游 `rag_query_prompt.py` 明确要求 LLM
   > "Produce one concise English paragraph" —— **query 按设计就是英文**。
   > 因此"中日文 query 打不准"不是真实风险，该顾虑应收窄到曲目侧。

   真实问题是：**中日文歌曲能否被英文 query 命中。**
   用 MuQ-MuLan 作对照量化 —— 若差距集中在非英文曲目上，
   结论就不是"CLAP 不行"而是"CLAP 在非英文曲目上不行"，两者应对方式完全不同。

   这需要真实音频，属 M2b。相应地，MuQ-MuLan"原生支持中文"这一优势
   对我们的 **query 路径没有直接收益**，其参考价值集中在音频侧。

7. **性能。** 每条 30s 切片的编码耗时、显存峰值、重采样开销。
   MuQ-MuLan 约 700M 参数，显存占用预期高于 CLAP，需实测确认本地可跑。

### M2 的起始配置

主候选（唯一进入交付路径的配置）：

```text
模型      laion/larger_clap_general      # 不要用 larger_clap_music
维度      512
采样率    48000 Hz                        # 需从 mp3/wav 重采样
调用      transformers.ClapModel / ClapProcessor
归一化    需显式 L2 normalize
```

参考上界（**仅用于评测，不写入任何交付 collection**）：

```text
模型      OpenMuQ/MuQ-MuLan-large        # 权重 CC-BY-NC，不可交付
维度      512                             # 与主候选一致，可直接对照
采样率    24000 Hz                        # 与主候选不同，必须独立重采样
调用      muq.MuQMuLan.from_pretrained()  # pip install muq
归一化    需确认（calc_similarity 是否内部归一化未见文档说明）
```

对应 `.env.example`：

```text
AUDIO_EMBEDDING_PROVIDER=laion-clap
AUDIO_EMBEDDING_MODEL=laion/larger_clap_general
AUDIO_EMBEDDING_DIMENSIONS=512
AUDIO_TARGET_SAMPLE_RATE=48000
```

### 不需要音频也能先做的部分（M2a）

第 1、3 两项**现在就能做** —— 文本塔自检和归一化确认都只涉及文本端与 API 形态，
不需要任何音频文件。

**加入 MuQ-MuLan 后，M2a 的可做范围反而变大了**：
两个模型的文本端都可以现在就跑，包括用中日英三语场景文本对比它们的文本嵌入行为
（第 6 项的文本侧部分）。音频未就位期间，这些都是能推进的。

---

## 7. 需要留意的一件事

本次调研中，**纸面上最好的两个模型（MuQ-MuLan、HeartCLAP）都不能进入交付**，
一个卡在许可证（但可作参考上界实测），一个卡在权重未发布（连实测都做不了）；
而实际可交付的 LAION-CLAP 活跃度已不达标，且其"音乐专用"权重是坏的。

这说明：**这个领域的论文进展远快于可用工件的进展。**
建议在 M4 全量构建之前，重新跑一遍本文的检查（尤其是 HeartCLAP 权重是否已发布），
因为几个月内格局可能变化。ADR 0005 应当记录选型当时的这一时效性判断。

---

## 来源

- [LAION-AI/CLAP](https://github.com/LAION-AI/CLAP)
- [laion/larger_clap_general](https://huggingface.co/laion/larger_clap_general)
- [transformers CLAP 文档](https://huggingface.co/docs/transformers/model_doc/clap)
- [MTEB issue #5069 — larger_clap_music 文本嵌入坍缩](https://github.com/embeddings-benchmark/mteb/issues/5069)
- [microsoft/CLAP](https://github.com/microsoft/CLAP)
- [tencent-ailab/MuQ](https://github.com/tencent-ailab/MuQ) / [OpenMuQ/MuQ-MuLan-large](https://huggingface.co/OpenMuQ/MuQ-MuLan-large) / [MuQ 论文 arXiv:2501.01108](https://arxiv.org/abs/2501.01108)
- [CC BY-NC 4.0 条款](https://creativecommons.org/licenses/by-nc/4.0/)
- [nttcslab/m2d](https://github.com/nttcslab/m2d)
- [HeartMuLa/heartlib](https://github.com/HeartMuLa/heartlib) / [issue #4](https://github.com/HeartMuLa/heartlib/issues/4) / [HF 组织页](https://huggingface.co/HeartMuLa)
- [HeartMuLa 论文 arXiv:2601.10547](https://arxiv.org/abs/2601.10547)
- [SLAP arXiv:2506.17815](https://arxiv.org/abs/2506.17815)
- [MAEB: Massive Audio Embedding Benchmark arXiv:2602.16008](https://arxiv.org/abs/2602.16008)
- [TCL606/WAVE](https://github.com/TCL606/WAVE)
