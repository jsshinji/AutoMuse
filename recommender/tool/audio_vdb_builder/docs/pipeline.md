# 构建管线

本工具把 Spotify 歌单变成一个上游可消费的音频 collection，分四段（①–③ 在本工具内；④ 自 2026-11-12 起归上游，即同一仓库根目录下的推荐服务）：

```text
 ① 采集 (tools/)                         ② 盘点                     ③ 构建                       ④ 服务
┌──────────────────────────┐
│ TAN_spotify_previewer    │ play-*.jsonl
│  歌单 → 每首 3×10s 播放   ├──────────────┐
└──────────────────────────┘              ▼
            │ 系统音频输出          inventory_audio.py ──► manifest.jsonl ──► build_index.py ──► Chroma: audio_v1
            ▼                               ▲                                   │                ▲
┌──────────────────────────┐   rec_*_NN.wav │                                   └─► PG: audio_vdb│
│ TAN_audio_loopback       ├────────────────┘                                                    │
│  WASAPI 环回，静音分段     │                                     serve_clap_embeddings.py ─────┘ 查询向量
└──────────────────────────┘                                     (CLAP 文本塔，:8091)          （上游调用）
```

所有中间产物都落在 `audio/`（`AUDIO_ROOT`），整目录被 Git 忽略。
各段的命令见 [runbook.md](runbook.md)；配置项与命令行参数见 [configuration.md](configuration.md)；
交付物的字段级定义见 [upstream-contract.md](upstream-contract.md)。

---

## ① 采集

两个工具**各自独立运行、各自带依赖**，本仓库的 Python 包不导入它们。

| 工具 | 运行时 | 输入 | 输出 |
|---|---|---|---|
| [`tools/TAN_spotify_previewer`](../tools/TAN_spotify_previewer/readme.md) | Node ≥ 20，零依赖；浏览器 + Web Playback SDK；**Spotify Premium** | 账号下全部歌单 | `audio/logs/play-YYYYMMDD-HHMMSS.jsonl`（+ 人读 `.log`）；本地曲库 `tools/TAN_spotify_previewer/data/tracks.json` |
| [`tools/TAN_audio_loopback`](../tools/TAN_audio_loopback/README.md) | Python 3.13 + uv；**仅 Windows**（WASAPI）；ffmpeg 可选 | 默认输出设备的声音 | `audio/rec_YYYYMMDD_HHMMSS_NN.wav` |

### 切片的真实构成

previewer 对时长 `L` 的曲目，在 `L/6`、`L/2`、`5L/6` 各播 ±5s，段间 `seek` 衔接，曲间停 3s。
loopback 以 `--split` 静音分段，把每首切成一个文件。所以一个「30s 切片」是
**三段 10s 的拼接**（中间有约 0.13s 的 seek 间隙），不是连续的 30 秒。M0 实测 31.0–32.7s。

边界规则（`src/segments.mjs`）：`L < 30s` 退化为单段；`L ≤ 12s` 整首播放。
这类曲目的切片会明显短于 30s，**过不了盘点的时长校验**（默认 30±5s）。

### previewer 的本地曲库

`tools/TAN_spotify_previewer/data/tracks.json` 是**累积曲库**，不是可随手重建的缓存：
从歌单移除的曲目仍保留在这里（只打 `removed_at`），已采集曲目的元数据与片段被冻结，
以保证与已录音频一一对应。它也是「哪些曲目还没采」的唯一来源 ——「只采集未采集的」模式
按它过滤播放队列。细节见工具 readme §5「曲库同步」。

## ② 盘点 — `scripts/inventory_audio.py`

把 `audio/` 下的全部录音与 `audio/logs/` 下的全部播放日志变成**显式的** `audio/manifest.jsonl`。
后续所有步骤只读 manifest，不再依赖目录顺序或文件名。每次盘点都从头扫描全部会话，
所以增量补曲只需把新会话的文件放进来再跑一次。

### 映射规则（隐式耦合，务必知道）

两个工具之间没有任何 id 互通，唯一的联系是**时间**与**顺序**：

```text
录音会话 = 文件名 _NN 之前的部分，例如 rec_20260930_101455（loopback 每次开录生成一个）
播放会话 = 一份 play-YYYYMMDD-HHMMSS.jsonl（previewer 每次点「开始播放」生成一份）

配对：每份日志配给「开始时间不晚于它的最近一次录音会话」
      一次录音跨多份日志（录音机没停）时，这些日志按时间顺序串联
映射：录音会话的 _NN  ⇔  配对日志中第 NN 条 track_start（按出现顺序，一基）
```

两边的时间都来自文件名里的**本机本地时间**，因此只在同一台机器上采集时可比。
按顺序而不是按 `index` 值映射，所以「从断点继续」「只采集未采集的」都成立。

配对的例外：

| 情况 | 处理 |
|---|---|
| 录音在日志开始后 2 分钟内才启动 | 判定为「录音晚开」，第一首多半被截断 → 报错，**不会**退而接到更早的录音上 |
| 日志之前没有任何录音 | 报错 |
| 录音会话没有配到任何日志 | 报错（例如录进了无关的声音） |
| 时间不可比（旧文件名无时间戳），且恰好一录一日志 | 直接配对（最初的单会话流程） |
| 需要人工指定 | `--pair play-<stamp>.jsonl=rec_<stamp>`，优先于时间规则 |
| 日志里没有 `track_start`（如 `auto-started` 会话） | 忽略并警告 |

映射只在**一首曲目 ⇔ 一个文件**时正确。任何一首没被录下（报错跳过、被 `--min-segment` 丢弃），
或被录成两段（曲内长静音），其后所有序号都会错位。所以：

- **会话级错误 → 整个会话不进 manifest。** 文件数与曲目数不符、序号不连续、会话内缺 id 或 id 重复，
  都意味着映射不可信。其他会话不受影响。
- **文件级错误 → 只丢该文件。** 解码失败、时长超出容差时映射本身仍然可信，只是这一条不入库。
- **跨会话重复 → 以最新会话为准**并警告。重录某首只需要再采一次、再盘点一次。
- `--format both` 留下同号的 wav 与 mp3 时，取 wav 并警告。

**任何错误都意味着有东西没进 manifest，不要手工改名绕过。** 被拒绝的会话，把它的录音与日志一起
移出 `audio/` 与 `audio/logs/`（例如移到 `audio/rejected/`，盘点只扫顶层），然后重录。

### 质量校验

| 检查 | 默认阈值 | 不通过的后果 |
|---|---|---|
| 可解码 | 必须 | 报错，该文件不入库 |
| 时长 | 30 ± 5 s | 报错，该文件不入库 —— 截断文件仍能解码，却会产出静默错误的向量 |
| `spotify_track_id` 存在、会话内唯一 | 必须 | 报错，整个会话不入库 —— 上游会静默丢弃无 id 的命中 |
| 采样率 | 48 kHz | 警告（构建时会重采样） |
| 声道一致 | —— | 警告 |
| 曲目数 | ≥ 100 | 警告（DoD 门槛） |

产物：`audio/manifest.jsonl`（每行带 `recording_session` 与 `source_log`，可追溯到来源）、
`audio/inventory-report.json`（`summary.sessions` 列出每个会话的配对与是否被接受）。

## ③ 构建 — `scripts/build_index.py`

读 manifest，逐首解码 → 重采样到 48 kHz 单声道 → CLAP 音频塔编码 → 校验（有限值、L2 范数 1±0.001、维度）
→ upsert 到 Chroma，同时把成功写入的行记进 PostgreSQL 账本 `audio_vdb.audio_embeddings`。

| 行为 | 说明 |
|---|---|
| collection metadata | 首次创建时写入契约 §1 的全部 key |
| 已有向量的 collection | 不带 `--resume` 直接拒绝，防止误覆盖 |
| `--resume` | 账本记录的 `clip_sha256` 与 vector id 都没变、且向量已在 Chroma 中 → 跳过；否则重编码并按同一 id 覆盖 |
| 向量缓存 | `audio/cache/m4/clap-<model_key>/<track_id>-<sha前16位>.npy`，切片不变就不会重算 |
| 报告 | `audio/m4-build-report.json` |
| 必需配置 | `CHROMA_HOST`、`AUDIO_COLLECTION`、`DATABASE_URL`、`AUDIO_EMBEDDING_*`、`AUDIO_PROMPT_VERSION`；全部配置项见 [configuration.md](configuration.md) |

`--dry-run` 只做计划与校验，不加载模型、不写库。

## ④ 服务 — 上游 `scripts/serve_clap_embeddings.py`（仓库根目录）

代码在 `src/tan_recommender/clap_service/`，用仓库根目录的环境（`--extra clap`）和 `.env` 运行。
OpenAI 兼容的 `/v1/embeddings`，用**同一个 CLAP checkpoint 的文本塔**给上游生成查询向量。
它不读 `audio/`、不连 Chroma，只依赖模型权重。契约见 [upstream-contract.md](upstream-contract.md) §3。

---

## 不变量一览

| 不变量 | 在哪一段被保证 |
|---|---|
| 每条向量都有唯一的 `spotify_track_id` | ② |
| 切片时长在容差内、可解码 | ② |
| 向量 L2 归一化、512 维、有限值 | ③ |
| collection metadata 与上游严格校验一致 | ③ |
| 重建 / 续建不产生重复行 | ③（确定性 vector id） |
| 索引侧与查询侧是同一个 checkpoint | ③ 读本工具 `.env` 的 `AUDIO_EMBEDDING_MODEL`，④ 读仓库根目录 `.env` 的 `AUDIO_EMBEDDING_MODEL`（未另设 `CLAP_SERVICE_MODEL` 时）—— **两份 `.env` 靠人工保持一致**；`transformers` 版本由两份 `pyproject.toml` 各自约束，改一处时同步另一处 |
| 从不写入歌词 collection | 全部 —— 代码里没有任何写 `LYRICS_COLLECTION` 的路径 |
