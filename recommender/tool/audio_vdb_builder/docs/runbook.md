# 操作手册

从空的 `audio/` 到上游可用的 `audio_v1`。每段的原理见 [pipeline.md](pipeline.md)。

除第 4 步和上游冒烟外，命令都在本工具目录 `TAN_recommender/tool/audio_vdb_builder/` 下执行；「上游」指仓库根目录的推荐服务。

首次构建与增量补曲走同一套步骤：采集可以分多次进行，每次盘点都会重新扫描全部会话。

---

## 0. 前置条件

| 需要 | 用于 | 检查 |
|---|---|---|
| Windows | loopback 录音（WASAPI） | —— |
| Spotify **Premium** 账号 | previewer 播放（免费账号 `play` / `seek` 一律 403） | —— |
| Spotify Developer 应用，Redirect URI 登记为 `http://127.0.0.1:8090/v1/spotify/callback` | previewer OAuth | —— |
| Node ≥ 20 | previewer | `node -v` |
| uv | loopback 与本仓库 Python | `uv --version` |
| ffmpeg（可选） | 仅 mp3 输出 / `--normalize` 需要；**建库用 wav，可不装** | `tools\TAN_audio_loopback\run.bat --check` |
| Docker | Chroma | `docker version` |
| PostgreSQL | 构建账本（`DATABASE_URL`） | —— |

配置文件：

- 本仓库：`cp .env.example .env`，填 `DATABASE_URL`（前缀必须是 `postgresql+asyncpg://`）；核对 `CHROMA_PORT`、`CHROMA_NAMESPACE` 与上游一致（契约 §7）。
  每一项由谁读取、默认值是多少见 [configuration.md](configuration.md)。
- previewer：`tools/TAN_spotify_previewer/.env`（模板见同目录 `.env.example`）。

端口检查（Windows 上 `8000–8094` 附近可能落在系统排除范围内）：

```powershell
netsh interface ipv4 show excludedportrange protocol=tcp
```

## 1. 采集

**顺序很重要：先开录音，再点「开始播放」。** 盘点靠两者的开始时间配对，录音晚开会被判为第一首被截断。

1. 把系统音量调到 70–80%（环回抓的是调过音量后的信号），关掉其他会出声的应用和通知音。

2. 启动录音（wav、静音分段）：

   ```powershell
   tools\TAN_audio_loopback\run.bat --format wav --split --silence-len 2 --start
   ```

   `--silence-len` 必须**小于** previewer 的曲间停顿（`INTER_TRACK_PAUSE_MS`，默认 3000ms），
   否则相邻两首会被录进同一个文件。`2` 是按这条规则给的建议值，下次采集时请实测确认。

3. 启动 previewer：

   ```powershell
   cd tools\TAN_spotify_previewer; npm start
   ```

   浏览器打开 `http://127.0.0.1:8090` → 登录（已授权过则跳过）→ **同步曲目** → 开始播放。
   - **增量补曲**（默认）：保持「只采集未采集的」勾选，队列只含还没采过的曲目。
   - **首次构建 / 整库重建**：取消「只采集未采集的」，播放全部仍在歌单里的曲目。
   - 中途停下再「从断点继续」是可以的，前提是**录音也还开着**（或为续播重新开一次录音）。

4. 播放结束后按 `Ctrl+Alt+R` 停止录音（或 `Ctrl+Alt+Q` 退出）。

5. 不要手工改名、删减或补齐录音文件。序号错位会把向量挂到错误的 `spotify_track_id` 上，
   上游看起来只会是「检索质量差」；是否对得上交给下一步的盘点判断。

## 2. 盘点

```bash
uv run python scripts/inventory_audio.py
```

默认读取 `audio/logs/` 下的全部日志、`audio/` 下的全部录音，逐个会话配对（规则见
[pipeline.md](pipeline.md#映射规则隐式耦合务必知道)）。输出里每个录音会话一行，标明 `ok` 或 `REJECTED`。

期望 `Audio inventory: PASS` 或 `WARN`。常见的 `WARN`：曲目数 < 100、某首被新会话重录（以新的为准）。
**出现 error 时，manifest 里只有未出错的部分。** 在构建前处理掉，否则缺的曲目就不会入库：

| 报错 | 原因 | 处置 |
|---|---|---|
| `no audio file #NN in session …` | 该会话少录了一首：报错跳过、被 `--min-segment` 丢弃、被跳过按钮打断 | 整个会话被拒绝 → 移走后重录 |
| `no track_start event for rec_..._NN` | 该会话多切了一段：曲内长静音，或录进了别的声音 | 同上；必要时调大 `--silence-len` 或清场 |
| `recording … started after play-….jsonl` | 录音晚于播放启动，第一首多半被截断 | 重录；确认音频完好时可用 `--pair` 强制配对 |
| `recording session … has no play log` | 录音里没有对应的播放（或它就是上一条的晚开录音） | 与播放无关的录音直接移走 |
| `duration outside 30±5s` | 曲目短于 30s（previewer 退化为单段）或被截断 | 只丢这一个文件；短曲目需要单独决定是否收录（roadmap R4） |

`--pair` 的写法：`--pair play-20260930-101500.jsonl=rec_20260930_101512`（录音会话名 = 文件名 `_NN` 之前的部分），可重复。

**被拒绝的会话怎么重录**：

1. 把该会话的录音（`rec_<stamp>_*.wav`）与它配对的日志一起移到 `audio/rejected/`（盘点只扫顶层）。
2. 这些曲目在 previewer 里**已经被登记为「已采集」**（登记发生在播放时，previewer 不知道盘点结果），
   所以「只采集未采集的」不会再把它们排进队列（roadmap R7）。二选一：
   - 取消「只采集未采集的」，播放全部曲目 —— 已入库的曲目会被重录一遍，盘点以新会话为准，无害但费时；
   - 停掉 previewer，在 `tools/TAN_spotify_previewer/data/tracks.json` 里删掉这些曲目的
     `collected_at` / `collected_session`，再启动。改之前先备份该文件（它不可重建）。
3. 重新采集、重新盘点。

## 3. 构建

启动 Chroma（首次或容器不在时）：

```bash
docker compose -f docker-compose.chroma-cosine.yml up -d
```

先演练，确认计划的曲目数与 vector id 数一致：

```bash
uv run --extra text-eval --extra audio python scripts/build_index.py --dry-run
```

正式构建（collection 已有向量时必须带 `--resume`）：

```bash
uv run --extra text-eval --extra audio python scripts/build_index.py --resume
```

报告在 `audio/m4-build-report.json`。切片未变的曲目会命中 `audio/cache/m4/` 的缓存，不会重编码。

## 4. 启动 CLAP 查询服务

服务属于上游，在**仓库根目录**用根目录的环境启动（或双击根目录的 `clap_start.bat`）：

```bash
cd ../..
uv run --extra clap python scripts/serve_clap_embeddings.py
```

服务读仓库根目录的 `.env`，不读本工具的 `.env`：模型与维度取那里的 `AUDIO_EMBEDDING_MODEL` / `AUDIO_EMBEDDING_DIMENSIONS`，
须与本工具构建时的同名项相同；`CLAP_SERVICE_*`（端口、设备、API key）也写在那里。

```bash
curl http://127.0.0.1:8091/healthz
```

首个 embedding 请求会触发模型加载（本机实测约 60 秒）。

## 5. 验收

| 检查 | 怎么做 | 期望 |
|---|---|---|
| 盘点 | `audio/inventory-report.json` | `status` 为 `pass` / `warn`，`errors` 为空 |
| 构建 | `audio/m4-build-report.json` | 脚本正常退出（任何校验失败都会直接抛错）；`ending_count` ≥ manifest 行数，`smoke_queries` 有返回 |
| 服务 | `/healthz` | `status=ok`、`dimensions=512` |
| 上游严格校验 | 上游 `scripts/smoke_audio_retrieval.py --target-effect refresh_up --limit 5` | 返回真实曲目，每条带 `spotify_track_id` |
| 覆盖 | 对照上游歌词库的曲目集合 | 歌词库曲目全部在音频库中（DoD 第 2 条） |

上游冒烟只测音频分支，不调用 LLM 或 OpenAI；在仓库根目录执行。

## 6. 回滚与重建

- **上游回滚**：上游置 `AUDIO_RETRIEVAL_ENABLED=false`（或 `FUSION_WEIGHT_AUDIO=0`）即退回纯歌词。
  本仓库不需要做任何事。
- **新建 collection**（换模型、换切片规则、换 `prompt_version`）：改 `.env` 的 `AUDIO_COLLECTION`
  为新名字（如 `audio_v2`）后从第 3 步开始；旧 collection 保留到上游切换完成。
- **Chroma volume 丢失**：只要 `audio/` 下的切片与 manifest 还在，第 3 步即可恢复，
  缓存命中时 84 首约 2 秒。切片也丢了就只能从第 1 步重来 ——
  **`audio/` 不在 Git 里，也没有其他备份**（roadmap R2）。
  注意该 volume 上还有上游的歌词库，恢复它需要上游重跑 `rebuild_vector_index.py`（有 OpenAI 调用费用）。
