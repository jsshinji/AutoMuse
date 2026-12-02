# TAN Spotify Previewer

按顺序试听 Spotify 歌单中每一首歌的三个片段，并全程记录播放日志。

> 本工具是 TAN_audio_VDBBuilder 管线的**① 采集**一段：它负责播放并产出 `audio/logs/play-*.jsonl`，声音由 [`../TAN_audio_loopback`](../TAN_audio_loopback/README.md) 同时录下。盘点按开始时间把日志配给录音会话，再按 `track_start` 的出现顺序对应录音文件序号 —— 这是映射 `spotify_track_id` 的唯一依据 —— 改日志字段或播放顺序前先读[管线文档](../../docs/pipeline.md#映射规则隐式耦合务必知道)。用于建库时的操作步骤见 [runbook](../../docs/runbook.md#1-采集)。

---

## 0. 使用

前置：Node ≥ 20（零第三方依赖，不需要 `npm install`）、**Spotify Premium** 账号、一个 Spotify Developer 应用（注册步骤见[教程 §3](../../docs/tutorial.md#3-注册-spotify-应用并启动播放工具)）。

```bash
cp .env.example .env    # 填 SPOTIFY_CLIENT_ID / SPOTIFY_CLIENT_SECRET，其余保持默认
```

```bash
npm start
```

浏览器打开 `http://127.0.0.1:8090` → 点「登录 Spotify」→ 点「抓取曲目」→ 点「开始播放」。

之后想采集新加进歌单的歌：点「同步曲目」→ 保持「只采集未采集的」勾选 → 点「开始播放」。

建库时**先开录音再点开始播放**，播放期间不要点「跳过」或「停止」（原因见 [runbook §1](../../docs/runbook.md#1-采集)）。

## 1. 前置条件与已知风险

**账号必须是 Spotify Premium。** Web Playback SDK 与 Web API 的 `play`/`seek` 对免费账号一律返回 403。免费账号没有可行替代方案 —— 30 秒 `preview_url` 已于 2024-11 起对新应用停止下发，不能作为退路。

| 风险 | 对策 |
| --- | --- |
| 曲目多，API 有速率限制（429） | 串行分页 + 遵守 `Retry-After` 头退避重试；抓取结果与本地曲库 `data/tracks.json` 合并，二次运行直接复用（见 §5「曲库同步」） |
| **歌单曲目端点返回 403** | 部分账号已切到新的 API 形状：`GET /playlists/{id}/tracks` 一律 403，必须改用 `GET /playlists/{id}/items`，且每项曲目在 `item` 键下而非 `track`。`collect.mjs` 两种形状都支持，先试 `/items`，首个歌单探明后记住结果 |
| 曲目在 JP 区不可播 / 已下架 / 本地文件 | 请求时带 `market=JP`，过滤 `track == null`、`is_local == true`、`type != 'track'`、`is_playable == false`；跳过并写日志 |
| 浏览器自动播放策略 | 首次播放必须由用户点击「开始」按钮触发（`player.activateElement()`），页面不能自动开跑 |
| `seek` 与定时器漂移 | 用 `performance.now()` 记录 deadline，250ms 轮询校正，而非裸 `setTimeout` |
| 段尾误触自动进入下一曲 | 段结束位置统一 clamp 到 `L - 250ms` 以内 |
| 页面刷新丢失进度 | 队列游标（下标 + `track_id`）持久化到后端 `data/progress.json`，支持断点续播；曲库增删后按 `track_id` 找回 |
| Token 泄露 | `client_secret` 与 refresh token 只存在后端；前端只能通过 `GET /v1/spotify/token` 拿到短期 access token |

## 2. 设计决策

| 项目 | 决策 |
| --- | --- |
| 曲目来源 | `GET /me/playlists` 的**全部歌单**（自建 + 收藏，`ONLY_OWN_PLAYLISTS` 可限定只取自建），逐个抓取其曲目，跨歌单去重后串成一个连续队列 |
| 片段取法 | 每首 **3 段**，中心点为 `L/6`、`L/2`、`5L/6`（三等分的每段中点），各取 ±5s，即每段 10s |
| 播放方式 | **Web Playback SDK**：浏览器页面自身注册为一个 Spotify 播放设备，`seek`/`pause` 本地可控、精度高 |
| 运行时 | Node.js ≥ 20（自带 `fetch`/`http`，**零第三方依赖**）+ 浏览器前端 |
| 市场 | `SPOTIFY_MARKET=JP`（决定曲目可播性与 track relinking） |

## 3. 配置

全部配置在 `.env`，模板与注释见 [`.env.example`](.env.example)。

| 变量 | 默认 | 说明 |
| --- | --- | --- |
| `SPOTIFY_CLIENT_ID` / `SPOTIFY_CLIENT_SECRET` | —（必填） | Developer Dashboard 获取 |
| `SPOTIFY_REDIRECT_URI` | `http://127.0.0.1:8090/v1/spotify/callback` | 必须与 Dashboard 登记的完全一致。Spotify 已禁止 `localhost` 字面量，只接受 `127.0.0.1`；该地址同时满足 Web Playback SDK 的安全上下文要求 |
| `PORT` | `8090` | 改了要同时改 `SPOTIFY_REDIRECT_URI` 与 Dashboard |
| `SEGMENT_HALF_WIDTH_MS` / `SEGMENT_CENTERS` | `5000` / `1/6,1/2,5/6` | 片段规则（§4）。**改了等于改切片规则**，上层仓库须新建 collection（契约 §6） |
| `INTER_TRACK_PAUSE_MS` | `3000` | 曲间停顿。loopback 的 `--silence-len` 必须小于它 |
| `INTER_SEGMENT_GAP_MS` | `0` | 段间隔，默认无缝 |
| `SHORT_TRACK_THRESHOLD_MS` / `TAIL_GUARD_MS` | `30000` / `250` | 短曲退化阈值、段尾安全距离 |
| `LOG_DIR` | `../../audio/logs` | 播放日志目录。盘点在上层仓库 `audio/logs/` 找日志，**不要改** |
| `ONLY_OWN_PLAYLISTS` | `false` | `true` 只抓自己创建的歌单 |
| `SPOTIFY_MARKET`、`SPOTIFY_SCOPE`、`SPOTIFY_*_BASE_URL` | 见模板 | 一般不动 |

## 4. 片段计算规则

设曲目时长 `L`（毫秒），半宽 `H = 5000`：

```
centers   = [L/6, L/2, 5L/6]
segment_i = [ clamp(centers[i] - H, 0, L), clamp(centers[i] + H, 0, L - 250) ]
```

**边界规则：**

- `L < 30000`（不足 30s）：三段会互相重叠，退化为**单段**，中心 `L/2`，半宽 `min(H, L/2)`
- `L <= 12000`：直接整首播放一遍（`0 → L-250`）
- 计算结果若 `end - start < 1000`，跳过该段并记 `segment_skipped`

**示例**（240s 的曲目）：`[35s–45s]`、`[115s–125s]`、`[195s–205s]`。

**每首曲目的时序：**

```
段1 (10s) → [段间隔] → 段2 (10s) → [段间隔] → 段3 (10s) → pause() → 曲间停顿 3s → 下一首
```

段间隔原始需求未规定，默认 `0`（直接 seek 无缝衔接），由 `INTER_SEGMENT_GAP_MS` 配置。

> 短曲目（`L < 30s`）录出来的切片会短于上层盘点的 30±5s 容差而被拒绝，处理方式待定（上层 roadmap R4）。

## 5. 架构

```
浏览器 (public/)                      Node 本地服务 (127.0.0.1:8090)
┌────────────────────────┐            ┌──────────────────────────────┐
│ Web Playback SDK       │◄──token────│ auth.mjs    OAuth + 自动刷新  │
│ player.js 调度器       │───queue───►│ collect.mjs 抓取歌单/曲目     │
│  · 计算段落            │───log─────►│ logger.mjs  JSONL 落盘        │
│  · seek / pause / 计时 │            │ spotify.mjs API 封装 + 重试   │
│ index.html 最小 UI     │            │ server.mjs  静态资源 + 路由   │
└────────────────────────┘            └──────────────────────────────┘
             │                                       │
             └────── Spotify Web API / Accounts ─────┘
```

**职责边界：** 所有需要 `client_secret` 或写文件的操作都在后端；浏览器只负责播放调度与 UI。

### 文件结构

```
TAN_spotify_previewer/
├─ .env                     # 本地配置，从 .env.example 复制（gitignore）
├─ .env.example             # 提交到仓库，不含密钥
├─ .gitignore               # .env / .spotify_tokens.json / data / logs / node_modules
├─ readme.md
├─ package.json             # { "type": "module" }，无 dependencies
├─ docs/
│  ├─ HANDOFF.md            # 并入前的交接记录（归档）
│  └─ DEVLOG.md             # 开发期的原始需求与里程碑（归档）
├─ src/
│  ├─ server.mjs            # HTTP 服务 + 路由 + 静态文件
│  ├─ config.mjs            # 读取 .env，集中默认值与校验
│  ├─ auth.mjs              # authorize / callback / refresh / getAccessToken
│  ├─ spotify.mjs           # fetch 封装：Bearer 注入、429 退避、分页迭代器
│  ├─ collect.mjs           # 歌单 → 曲目 → 过滤 → 去重 → 与曲库合并
│  ├─ library.mjs           # 本地曲库：合并 / 已采集判定 / 原子写（纯函数部分可单测）
│  ├─ segments.mjs          # 片段计算（纯函数，可单测）
│  ├─ logger.mjs            # JSONL + 人读 .log 双写
│  └─ *.test.mjs            # node --test
├─ public/
│  ├─ index.html
│  ├─ player.js             # SDK 初始化 + 播放状态机
│  └─ style.css
├─ data/                    # 运行时状态（gitignore）
│  ├─ tracks.json           # 本地曲库（累积历史，含已移除曲目 —— 不可重建，勿随手删）
│  ├─ tracks.json.bak       # 上一次同步前的曲库
│  ├─ sync-history.jsonl    # 每次同步一行：新增 / 移除 / 重新出现的 track_id
│  └─ progress.json         # 断点续播游标
├─ (../../audio/logs/)      # 播放日志默认写到上层 TAN_audio_VDBBuilder 的 audio/logs（LOG_DIR）
│  └─ play-YYYYMMDD-HHMMSS.jsonl
└─ .spotify_tokens.json     # refresh_token（gitignore）
```

### 后端接口

| 方法 | 路径 | 说明 |
| --- | --- | --- |
| GET | `/v1/spotify/login` | 302 跳转到 Spotify 授权页 |
| GET | `/v1/spotify/callback` | 用 code 换 token，写入 `.spotify_tokens.json`，跳回 `/` |
| GET | `/v1/spotify/token` | 返回**短期** access token 供 SDK 使用（后端负责刷新） |
| GET (SSE) | `/v1/tracks/refresh` | 重新抓取全部歌单曲目，与本地曲库合并后写回 `tracks.json`，实时回传进度与增删统计 |
| GET | `/v1/tracks` | 返回整个曲库（`uri` / `name` / `artists` / `duration_ms` / `segments` / `sync` / `collected_at`） |
| POST | `/v1/log` | 追加日志事件（前端上报）；遇到 `track_end: completed` 时顺带登记已采集 |
| GET / POST | `/v1/progress` | 读写断点游标 |

### 曲库同步

`data/tracks.json` 是**累积的本地曲库**，不是可随时重建的缓存。每次「同步曲目」都把最新拉取结果与它对比：

| 情况 | 处理 |
| --- | --- |
| 新增曲目 | 追加到曲库**末尾**，`sync.first_seen_at` = 本次同步时间，待采集 |
| 用户从歌单移除 | **保留在本地，数据原样不动**，只写 `sync.removed_at`；不再进入播放队列 |
| 移除后又加回 | 计为「重新出现」，清掉 `removed_at`；若之前采集过仍算已采集 |
| 仍在歌单、已采集 | **冻结**：元数据与片段都不更新，保证与已录下的音频一一对应 |
| 仍在歌单、未采集 | 跟随最新元数据，片段按当前规则重算 |
| 所属歌单本次抓取失败 | 不判为移除（避免一次 403 把整张歌单标成已移除） |

**已采集的判据：** 同一次播放里 `track_end` 为 `completed`，且每个 `segment_end` 都是 `ok`、数量等于片段数。
超时、被打断、设备失联的都不算，下次仍待采集。登记在播放时实时完成；每次同步还会扫描日志目录（`LOG_DIR`）
全部历史日志补登一遍，所以旧版曲库升级时不会把播过的曲目当成新曲目，某次登记没写上也能补回来。

> 这个判据只看播放，不知道上层盘点是否接受了那次录音。被盘点拒绝的会话里的曲目仍被算作已采集，
> 重录方法见 [runbook §2](../../docs/runbook.md#2-盘点)（上层 roadmap R7）。

**播放模式：** 页面上「只采集未采集的」默认勾选，队列只含「仍在歌单且未采集」的曲目 ——
同步完直接点「开始播放」就只采新增的。取消勾选则播放全部仍在歌单里的曲目，并可从断点继续。

**安全：** `tracks.json` 解析失败时同步直接报错、**不会覆盖**（已移除曲目只存在这里），可从 `tracks.json.bak` 恢复。
写入走临时文件 + 改名，不会留下半个 JSON。

### 播放状态机（`player.js`）

```
IDLE ──click Start──► TRANSFER ──► TRACK_START ──► SEG_PLAY(i)
                                        ▲              │ 到时
                                        │              ▼
                       TRACK_GAP(3s) ◄── TRACK_END ◄── i<3? seek → SEG_PLAY(i+1)
                                        │
                                     队列尾 ──► DONE
```

- `TRACK_START`：`PUT /me/player/play {uris:[uri], position_ms: seg0.start}`
- `SEG_PLAY(i>0)`：`player.seek(seg_i.start)`（走 SDK，省一次网络往返）
- 每段结束由 deadline 定时器触发，并用 `player.getCurrentState()` 校验实际位置

## 6. 日志规范

写入 `LOG_DIR`（默认 `../../audio/logs`）下的 `play-YYYYMMDD-HHMMSS.jsonl`，每行一个 JSON 事件；同时写一份人读的 `.log`。

```json
{"ts":"2026-09-13T19:42:03.118+09:00","event":"track_start","index":7,"total":412,
 "track_id":"3n3Ppam7vgaVa1iaRUc9Lp","track_uri":"spotify:track:3n3Ppam7vgaVa1iaRUc9Lp",
 "name":"Mr. Brightside","artists":["The Killers"],"duration_ms":222586,
 "playlist":"Road Trip","segments":[[32097,42097],[106293,116293],[180489,190489]]}
```

**事件类型：** `session_start`、`track_start`、`segment_start`、`segment_end`、`track_end`、`track_skipped`（附 `reason`）、`error`、`session_end`（附汇总计数）。

原始需求要求的三要素 —— 时间戳 `ts`、歌名 `name`、Spotify ID `track_id` —— 在每个 track 级事件中都完整出现。

上层盘点依赖的是文件名里的时间戳和 `track_start` 事件的出现顺序与 `track_id`；改动这几处前先读[管线文档](../../docs/pipeline.md#映射规则隐式耦合务必知道)。

## 7. 开发

```bash
npm test
```

`node --test`，27 项（2026-10-05），覆盖片段计算与曲库合并 / 已采集判定。

开发期的原始需求、里程碑与验收记录见 [docs/DEVLOG.md](docs/DEVLOG.md)；并入本仓库前的交接记录与踩过的坑见 [docs/HANDOFF.md](docs/HANDOFF.md)。
