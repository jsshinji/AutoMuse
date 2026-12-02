# 配置与命令行参考

> 内部维护参考。客户操作及新 manifest 生成工具的完整参考见 [使用说明](tutorial.md)。
>
> 2026-11-12 起本工具位于 `TAN_recommender/tool/audio_vdb_builder/`（[ADR 0007](decisions/0007-merge-into-recommender.md)）。文中「本仓库」指本工具目录，「上游」指同一仓库根目录下的推荐服务。CLAP 查询服务已归上游，其配置见 §2.4。

本仓库每个配置项、每个命令行参数**实际由谁读取、默认值是多少**。以代码为准，最后核对 2026-10-05（`d21db60`）。

- 每一项该怎么用 → [runbook.md](runbook.md)；为什么是这些值 → [upstream-contract.md](upstream-contract.md)。
- 采集工具各自有配置：previewer 见 [`tools/TAN_spotify_previewer/.env.example`](../tools/TAN_spotify_previewer/.env.example)，
  loopback 只有命令行参数，见其 [README](../tools/TAN_audio_loopback/README.md)。

---

## 1. `.env` 怎么被读取

各入口读配置的方式**不一样**：

| 入口 | 读 `.env` 吗 | 说明 |
|---|---|---|
| `scripts/inventory_audio.py` | 不读 | 只看命令行参数（§3.1） |
| `scripts/build_index.py` | **读** | 先读 `--env-file`（默认 `.env`），再用进程环境变量覆盖同名项 |
| 上游 `scripts/serve_clap_embeddings.py`（仓库根目录） | 读**仓库根目录**的 `.env` | 不读本工具的 `.env`；进程环境变量优先 |

## 2. 环境变量

「读取方」一栏：**build** = `build_index.py`，**serve** = 上游的 CLAP 服务（读仓库根目录的 `.env`），**spike** = 调研脚本，**无** = 本仓库代码不读。
「代码默认」是变量缺失或为空时代码使用的值；「`.env.example`」是模板里填的值。两者不同的地方标了 ⚠️。

### 2.1 Chroma 与 collection

| 变量 | 读取方 | 代码默认 | `.env.example` | 说明 |
|---|---|---|---|---|
| `CHROMA_HOST` | build | —（必填） | `127.0.0.1` | |
| `CHROMA_PORT` | build | ⚠️ `8000` | `8001` | 代码默认仍是旧实例的端口；`.env` 里务必写上。与上游一致（契约 §7） |
| `CHROMA_NAMESPACE` | build | ⚠️ 空 | `default` | 写进每条向量的 `vector_namespace`，并参与 vector id 计算（契约 §2.1）。**必须与上游 `CHROMA_NAMESPACE` 相同**：上游按它过滤命中，严格模式下不一致就查不到任何音频；改了也等于换一套 vector id。线上 `audio_v1` 为 `default`（2026-10-05 前模板里这项是空的） |
| `AUDIO_COLLECTION` | build | —（必填） | `audio_v1` | 上游 `AUDIO_COLLECTION` 须相同 |
| `LYRICS_COLLECTION` | **无** | | 空 | 仅作记录：本仓库从不读写歌词 collection（契约 §5） |

### 2.2 账本与音频

| 变量 | 读取方 | 代码默认 | `.env.example` | 说明 |
|---|---|---|---|---|
| `DATABASE_URL` | build, manifest | —（必填） | 空 | 前缀必须是 `postgresql+asyncpg://`。指向上游主库：manifest 生成只读 `music` schema 取曲目目录，构建在 `LEDGER_SCHEMA` 写账本 |
| `LEDGER_SCHEMA` | build | `audio_vdb` | `audio_vdb` | 首次构建自动 `CREATE SCHEMA` |
| `AUDIO_ROOT` | build | `audio` | `./audio` | ⚠️ 只决定构建时去哪里找 manifest 和音频文件。盘点的 `--audio-root`、构建的 `--cache-root` / `--report` 都不读它，默认写死在 `audio/` 下 |
| `AUDIO_TARGET_SAMPLE_RATE` | build | `48000` | `48000` | 编码前重采样的目标采样率 |

### 2.3 音频 embedding（写进 collection metadata，进入上游严格校验）

| 变量 | 读取方 | 代码默认 | `.env.example` | 说明 |
|---|---|---|---|---|
| `AUDIO_EMBEDDING_PROVIDER` | build | —（必填） | `laion-clap` | 必须含 `clap`，否则构建拒绝执行 |
| `AUDIO_EMBEDDING_MODEL` | build；serve（根目录 `.env` 的同名项） | —（必填） | `laion/larger_clap_general` | **不要**换成 `laion/larger_clap_music`（ADR 0005） |
| `AUDIO_EMBEDDING_MODEL_VERSION` | build | 空 | 空 | 空串是合法值，不是缺失 |
| `AUDIO_EMBEDDING_DIMENSIONS` | build；serve（根目录 `.env` 的同名项） | build 必须 > 0；serve `512` | `512` | |
| `AUDIO_PROMPT_VERSION` | build | —（必填） | `v1` | 随上游 query adapter 变化（契约 §6） |

### 2.4 CLAP 查询服务（上游，仓库根目录 `.env`）

服务代码在 `src/tan_recommender/clap_service/`，本工具不读以下任何一项，本工具的 `.env.example` 也不再列出。

| 变量 | 读取方 | 代码默认 | 说明 |
|---|---|---|---|
| `CLAP_SERVICE_HOST` | serve | `127.0.0.1` | |
| `CLAP_SERVICE_PORT` | serve | `8091` | 上游 `AUDIO_EMBEDDING_BASE_URL` 指向它 |
| `CLAP_SERVICE_MODEL` | serve | `AUDIO_EMBEDDING_MODEL`，再无则 `laion/larger_clap_general` | 请求里的 `model` 必须与它**精确相等**。通常不设，让服务与客户端共用 `AUDIO_EMBEDDING_MODEL` |
| `CLAP_SERVICE_DIMENSIONS` | serve | `AUDIO_EMBEDDING_DIMENSIONS`，再无则 `512` | |
| `CLAP_SERVICE_API_KEY` | serve | `AUDIO_EMBEDDING_API_KEY`，再无则空（不鉴权） | |
| `CLAP_SERVICE_MAX_BATCH_SIZE` | serve | `64` | |
| `CLAP_SERVICE_DEVICE` | serve | 有 CUDA 用 `cuda`，否则 `cpu` | 例如 `cpu`、`cuda:0` |

### 2.5 上游镜像与调研用

| 变量 | 读取方 | 说明 |
|---|---|---|
| `FUSION_WEIGHT_LYRICS` / `FUSION_WEIGHT_AUDIO` | **无** | 上游 `TAN_recommender` 的配置，写在这里只是对照。**改这里不影响融合** |
| `EMBEDDING_BASE_URL` / `EMBEDDING_MODEL` / `EMBEDDING_DIMENSIONS` | spike | 仅 `scripts/spike_scheme_c_embedding.py`（方案 C baseline）使用 |

## 3. 命令行参数

### 3.0 `scripts/generate_manifest.py`（客户本地音频输入）

从 `--env-file` 只取 `DATABASE_URL`（进程环境优先），以只读事务读取上游主库 `music` schema 的曲目目录
（`store/main_catalog.py:CATALOG_SQL`）。`--audio-root` 默认 `audio`，只扫描顶层 WAV / MP3。
文件名（去扩展名）是主库曲目 ID 时自动对应；其余文件由 `--init-mapping` 追加到
`<audio-root>/tracks.csv`（只有 `audio_file`、`spotify_track_id` 两列），同时写出供查 ID 的
`<audio-root>/catalog.csv`。不带该开关执行时生成 manifest：曲名 / 歌手 / 专辑 / 歌单一律取自主库，
ID 不在主库即报错；所选 ID 不在该歌曲歌词向量所用 ID（`music.embeddings.metadata.spotify_track_id`，
`status='upserted'`）之中时给 WARN，因为上游按曲目 URI 合并歌词与音频命中。

| 参数 | 默认 | 说明 |
|---|---|---|
| `--env-file` | `.env` | 只读其中的 `DATABASE_URL` |
| `--audio-root` | `audio` | 输入目录 |
| `--mapping` | `<audio-root>/tracks.csv` | UTF-8 CSV，只允许 `audio_file` / `spotify_track_id`；全部按 ID 命名时可不存在 |
| `--catalog` | `<audio-root>/catalog.csv` | `--init-mapping` 写出的主库曲目目录（含 `lyrics_vectors` 标记） |
| `--manifest` | `<audio-root>/manifest.jsonl` | 成功才写入；任何检查错误都保留旧文件 |
| `--report` | `<audio-root>/manifest-report.json` | 检查报告；读 CSV 等前置错误直接报错 |
| `--init-mapping` | 关 | 写曲目目录；保留原 CSV 信息，追加未按 ID 命名的新音频；不自动删除旧行 |
| `--expected-seconds` / `--duration-tolerance` | `30` / `5` | 默认接受 25–35 秒 |

与 `inventory_audio.py` 不同，此入口不依赖采集工具、录音文件名和播放日志，不生成部分 manifest。
ID 以主库为准，不访问 Spotify，也不识别音频内容。

### 3.1 `scripts/inventory_audio.py`

| 参数 | 默认 | 说明 |
|---|---|---|
| `--audio-root` | `audio` | 录音所在目录，只扫顶层 |
| `--play-log` | `<audio-root>/logs/play-*.jsonl` 全部 | 只盘点指定日志，可重复 |
| `--pair LOG=SESSION` | — | 人工指定日志与录音会话的配对，优先于时间规则，可重复（[pipeline ②](pipeline.md#映射规则隐式耦合务必知道)） |
| `--manifest` | `<audio-root>/manifest.jsonl` | |
| `--report` | `<audio-root>/inventory-report.json` | |
| `--expected-seconds` / `--duration-tolerance` | `30` / `5` | 时长校验，超出即该文件不入库 |
| `--expected-sample-rate` | `48000` | 不符只警告 |
| `--minimum-tracks` | `100` | 不足只警告（DoD 门槛） |

### 3.2 `scripts/build_index.py`

| 参数 | 默认 | 说明 |
|---|---|---|
| `--env-file` | `.env` | |
| `--manifest` | `<AUDIO_ROOT>/manifest.jsonl` | |
| `--resume` | 关 | collection 已有向量时**必须**带；按账本与 Chroma 跳过未变的曲目 |
| `--dry-run` | 关 | 只做计划与校验，不加载模型、不写库 |
| `--cache-root` | `audio/cache/m4` | 向量缓存。`--seed` 与模型身份一起决定缓存子目录 |
| `--report` | `audio/m4-build-report.json` | |
| `--batch-size` | `8` | 每多少条 upsert 一次 Chroma（编码本身逐条进行） |
| `--max-tracks` | `0`（不限） | 只处理 manifest 前 N 首，调试用 |
| `--device` | 自动 | 例如 `cpu`、`cuda:0` |
| `--seed` | `20260918` | 改了会让缓存全部失效 |

### 3.3 上游 `scripts/serve_clap_embeddings.py`（仓库根目录）

无命令行参数，全部走 §2.4 的环境变量。

## 4. `audio/` 下的产物

全部被 Git 忽略，**没有备份**（roadmap R2）。

| 路径 | 谁写 | 能否再生 |
|---|---|---|
| `rec_YYYYMMDD_HHMMSS_NN.wav` | loopback | **不能**，只能重录 |
| `logs/play-YYYYMMDD-HHMMSS.jsonl`（+ `.log`） | previewer | **不能**；丢了对应录音就无法映射到 `spotify_track_id` |
| `manifest.jsonl`、`inventory-report.json` | 盘点 | 能，有录音和日志即可重跑 |
| `cache/m4/clap-<key>/*.npy` | 构建 | 能，重新编码 |
| `m4-build-report.json` | 构建 | 能 |

另有一份同样不可再生的状态在 `tools/TAN_spotify_previewer/data/tracks.json`（previewer 曲库，见 [pipeline ①](pipeline.md#previewer-的本地曲库)）。
