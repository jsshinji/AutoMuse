# M2a — 文本端自检

- **阶段**：M2a（**不需要音频文件**，可在音频到位前跑）
- **脚本**：`scripts/check_text_tower.py`（本地）/ `notebooks/m2a_text_tower_colab.ipynb`（Colab）
- **状态**：✅ **已完成**（2026-09-15，Colab / T4 / transformers 5.16.1）
- **结论**：主候选可用；唤醒度可分性偏弱（WARN），须在 M2b 重点验证

---

## 怎么跑

### 方式 A：Google Colab（推荐，无需本地环境）

```bash
python scripts/build_colab_notebook.py   # -> notebooks/m2a_text_tower_colab.ipynb
```

上传到 [Colab](https://colab.research.google.com/)（`文件 → 上传笔记本`），
切到 T4 GPU（`代码执行程序 → 更改运行时类型`），`全部运行`，
把最后一格的输出贴回本文「结果记录」。

**为什么 Colab 合适**：

- `torch` 与 `transformers` 已预装，无需配环境；
- 免费档 T4 / 16 GB VRAM，对 776 MB 的 CLAP 绰绰有余；
- M2a 只有 16 条文本的前向传播，**CPU 档也能跑完**，GPU 只是更快。

**notebook 是自动生成的，不要手工改。**
它把 `src/` 下的模块原样嵌入，所以 Colab 上跑的就是仓库里的那份逻辑。
改了 `src/` 就重新生成一次。`tests/test_colab_notebook.py` 会守住这个一致性 ——
包括阈值、语料、四项检查是否都真的嵌进去了。

notebook **刻意不做 `git clone`**：本仓库是私有的，clone 需要 token，
而把 token 贴进 notebook 是个糟糕的习惯。自包含则完全不涉及凭据。

> ⚠️ 上传前请确认：这份 notebook 含本仓库的完整检查逻辑与语料。
> Colab 默认私有，但不要把它分享给不该看到这些内容的人。

### 方式 B：本地

```bash
pip install -e ".[text-eval]"
python scripts/check_text_tower.py --encoder clap --verbose
```

加上参考上界一起对比（需额外 `pip install -e ".[reference]"`）。
注意 `muq` 自 2024-12 未更新且未声明依赖，在较新 Python 上可能装不上 ——
装不上不影响主候选的结论：

```bash
python scripts/check_text_tower.py --encoder clap muq_mulan --verbose --json m2a.json
```

退出码：`0` 全通过 / `1` 有 warn / `2` 有 fail。

### 先验证自检本身有效

在信任任何"通过"结论之前，先确认这套检查**确实抓得住坏模型**：

```bash
python scripts/check_text_tower.py --encoder clap-music-broken
```

这个 key 指向 `laion/larger_clap_music` —— 已知文本塔坍缩的 checkpoint
（调研报告 §2）。**它必须 FAIL。** 若它通过了，说明阈值有问题，
后续所有"通过"的结论都不可信。

---

## 四项检查

| # | 检查项 | 判据 | 失败意味着 |
|---|---|---|---|
| 1 | `text_tower_health` | 两两 cosine 均值 < 0.95 | checkpoint 坏了，换一个，不要继续 |
| 2 | `scene_text_fit` | cosine 跨度 ≥ 0.15 | 编码器读不懂驾驶舱场景段落，方案 B 前提不成立 |
| 3 | `normalization` | 永不 fail，只报告 | 决定入库前是否必须显式 L2 normalize |
| 4 | `effect_separability` | 组内相似度 > 组间 | M2b 的唤醒度检索预计会失败 |

### 为什么第 1 项排在最前

坍缩的文本塔**不会抛错**，只会让检索结果看起来"质量差"。
若不知情，极可能把它误判成"音频模态无用"而否掉整个方向。
这一步成本极低（16 条文本的前向传播），却能挡住整个项目最隐蔽的失败模式。

### 第 3 项为什么不 fail

未归一化不是缺陷，只是需要我们在入库前补做。
它的价值是把"要不要显式 normalize"从猜测变成事实 ——
上游 `clamp(1.0 - cosine_distance)` 对未归一化向量**不报错、只丢失排序**
（readme §3.2），是个静默失效点。

编码器的 `encode()` 已经保证返回归一化向量；`encode_raw()` 才是原样输出，
自检用后者来判断模型本身的行为。

> ⚠️ **这一项的结果取决于 transformers 版本，不要据此下普遍结论。**
> v5 的 `ClapModel.get_text_features` 内部会做 `F.normalize`
> （`modeling_clap.py`：`text_outputs.pooler_output = F.normalize(...)`），
> v4 不会。所以 v5 上会报 `already_normalized=True`，v4 上报 `False`。
> **两种情况下我们都必须在入库前显式归一化** —— 因为构建环境的版本无法保证。

### transformers v4 / v5 兼容

2026 年的 Colab 已是 **transformers v5**，其 `get_text_features` 的返回值
从张量改成了 `BaseModelOutputWithPooling`，投影后的向量在 `.pooler_output` 里。
直接对返回值调 `.detach()` 会抛：

```text
AttributeError: 'BaseModelOutputWithPooling' object has no attribute 'detach'
```

`ClapTextEncoder._to_tensor` 用**属性探测**（而非判版本号）同时支持两者：
有 `pooler_output` 取之（v5），是 tuple 取第 0 项（`return_dict=False`），
否则原样返回（v4）。`tests/test_text_tower_checks.py::TestTransformersVersionCompat`
覆盖这三条路径。

### 第 4 项的意义

它不需要音频，却能**提前预警 M2b 的唤醒度检索会不会失败**。
若两组场景文本在文本空间里就分不开，音频端大概率也分不开。

但注意：这一项**判 warn 不代表方案不成立**。
文本侧分不开而音频侧分得开，恰恰就是引入音频模态的理由 ——
所以 warn 时应当继续做 M2b，而不是停下。

---

## 测试语料

16 条场景文本，`calm_down` / `refresh_up` 各 8 条，定义在
`src/tan_audio_vdb/eval/scene_texts.py`。

它们**刻意模仿上游 `rag_query_prompt.py` 要求的输出形态**：
英文单段、60–140 词、无 markdown、不出现字段名。
`tests/test_text_tower_checks.py` 对这两条约束做了断言 ——
若语料漂移出这个形态，测试会失败。

> 这一点不是形式主义。用人工编的 "calm piano music" 去测，
> 测到的是 CLAP 的舒适区，不是我们真实检索时的输入分布。
> 而方案 B 的核心风险恰恰就是"CLAP 文本端读不读得懂场景段落"。

---

## ⚠️ 一处对 M1 报告的修正

M1 调研报告 §6 第 6 项写的是"中日文**检索表现**"，并把
"LAION-CLAP 文本端是英文 RoBERTa"列为风险。这个表述需要收窄。

读上游 `rag_query_prompt.py` 后确认：系统提示词明确要求
**"Produce one concise English paragraph"**。也就是说，
**到达音频索引的 query 文本按设计就是英文的**，不是中日文。

因此：

- ❌ 原表述暗示的"中日文 query 打不准"**不是真实风险** —— query 不会是中日文；
- ✅ 真实风险在**曲目侧**：中日文歌曲的音频与其文本描述能否被英文 query 命中。
  这属于 **M2b**（需要音频），不属于 M2a。

M2a 因此**只测英文场景文本**，这与上游实际行为一致。
MuQ-MuLan 的中文能力在本项目中的价值也相应下降 —— 它仍是有用的参考上界，
但"原生支持中文"这一条对我们的 query 路径没有直接收益。

> 若将来上游放宽提示词、允许非英文 query，这个结论需要重新评估。

---

## 结果记录

**已执行**：2026-09-15，Google Colab，Tesla T4，transformers 5.16.1。

| 编码器 | 1 健康度 | 2 场景适配 | 3 归一化 | 4 唤醒度可分 | 耗时 |
|---|---|---|---|---|---|
| `laion/larger_clap_general` | PASS | PASS | PASS | **WARN** | 0.1s |
| `OpenMuQ/MuQ-MuLan-large`（参考上界） | **WARN** | PASS | PASS | **PASS** | 7.8s |
| `laion/larger_clap_music`（对照，应 FAIL） | **FAIL** | **FAIL** | PASS | WARN | 0.9s |

关键数字：

| 指标 | CLAP general | MuQ-MuLan | CLAP music（坏） |
|---|---|---|---|
| 两两 cosine 均值 | 0.7212 | 0.8487 | **0.9999** |
| 唤醒度 separation | **+0.0028** | **+0.0203** | +0.0000 |
| 已归一化 | True | True | True |

---

## 结论

### ✅ 自检本身有效 —— 这是可以信任后续结论的前提

对照组 `larger_clap_music` 被正确判 FAIL，两两 cosine **0.999931**，
与 MTEB issue #5069 报告的 0.9993 高度吻合。
与主候选的 0.7212 相差 **0.279**，区分得很干净。

**这条先成立，下面的结论才有意义。**

### ✅ 主候选可用，但健康度余量不如预期

`larger_clap_general` 四项中三项 PASS。但两两 cosine **0.7212**
明显高于调研报告引用的"正常 0.2–0.3"区间 ——
虽然远离坍缩阈值 0.95，也已越过 `suspicious_mean_cos = 0.80` 之下不远处。

这不一定是模型的问题，更可能是**输入同质性**：16 条样本全部是驾驶舱场景段落，
共享大量词汇（driver / road / traffic / want something...），
本来就比 issue #5069 里那种跨领域文本更相似。
MuQ-MuLan 在同一批文本上是 0.8487，**比 CLAP 还高**，
这佐证了高相似度主要来自语料而非模型。

> 后续若要把 0.2–0.3 当基准，需要先用跨领域文本重新标定 ——
> 当前阈值是按 issue #5069 的语料设的，与我们的语料不同源。

### ⚠️ 唤醒度可分性偏弱 —— 本次最值得注意的结果

| | separation | 判定 |
|---|---|---|
| CLAP general | +0.0028 | WARN（阈值 0.01） |
| MuQ-MuLan | +0.0203 | PASS |

两者都是**正**的（方向没错），但 **MuQ-MuLan 是 CLAP 的 7.2 倍**，
且只有 MuQ 越过了阈值。

这正是 M1 决定引入参考上界的价值所在：
若只测 CLAP，看到 +0.0028 只能说"有点弱但不知道算不算正常"；
有了 MuQ 的 +0.0203 作标尺，才知道**这条轴上确实存在可观的提升空间**，
而不是"这批文本本来就分不开"。

**但这不构成否决方案 B 的理由**，原因在下一节。

---

## 这些结果**不能**推出什么

M2a 只测了文本端。上游的实际检索是 **文本 query → 音频向量**，
文本-文本相似度只是间接指标。具体而言：

1. **唤醒度 WARN 不等于方案 B 不成立。**
   文本侧分不开而音频侧分得开，恰恰是引入音频模态的理由 ——
   `calm_down` / `refresh_up` 本就是**声学**属性，不是文本属性。
   M2a 从设计上就说明了 warn 时应继续 M2b。

2. **不能据此在 CLAP 与 MuQ-MuLan 之间选型。**
   MuQ 在唤醒度上领先 7.2 倍是文本侧的现象，跨模态检索的差距要 M2b 才知道。
   而且 MuQ **不可交付**（CC-BY-NC），它的角色始终是标尺而非候选。

3. **归一化结论受版本影响。** 三个模型都报 `already_normalized=True`，
   这是 transformers **v5 内部做了 `F.normalize`** 的结果，不是模型固有属性。
   v4 上同样的模型会报 False。**入库前仍须显式归一化。**

---

## 对 M2b 的输入

1. **唤醒度是重点验证项，不是走过场。** 文本侧 +0.0028 已经预警了风险，
   M2b 的唤醒度 sanity 检索必须认真设计，而不是随手跑一次。
2. **MuQ-MuLan 的参考价值得到确认，M2b 应继续带上它。**
   它在唤醒度上的 7.2 倍领先，正是"许可证妥协的代价"这个问题需要量化的东西。
3. **耗时不构成约束。** T4 上 16 条文本：CLAP 0.1s、MuQ 7.8s（含首次加载）。
   即便 MuQ 慢两个数量级，在 PoC 量级下也无所谓。
4. **考虑扩充语料。** 当前 16 条同质性偏高。
   若 M2b 的唤醒度结果仍然模糊，应先排查是不是语料区分度不足，
   而不是直接归因于模型。
