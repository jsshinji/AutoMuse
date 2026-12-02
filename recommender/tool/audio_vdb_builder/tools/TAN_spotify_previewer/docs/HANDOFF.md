# 交接文档 — TAN Spotify Previewer

> **并入前快照（2026-09-13），不再更新。** 本工具已并入 TAN_audio_VDBBuilder 的 `tools/`（`db02d6f`），之后的变化：日志默认写到仓库根的 `audio/logs/`（`LOG_DIR`），不再是本目录的 `logs/`；曲库改为增量同步（见 readme §5「曲库同步」）；测试从 10 项增至 27 项。下文 §3.1「轮换 Client Secret」是否已完成未确认，已列入 [roadmap](../../../docs/roadmap.md) Q4。§4「踩过的坑」仍然有效。

**最后更新：** 2026-09-13
**当前状态：** M0–M5 全部实测通过，可以正常播放；只剩 M6 的「84 首完整跑一遍」没做。

---

## 1. 一分钟上手

```bash
npm start
```

浏览器打开 `http://127.0.0.1:8090`。Token 存在后端的 `.spotify_tokens.json` 里并会自动刷新，**已经授权过，不用重新登录**。曲目缓存也在（84 首），直接点「开始播放」即可。

三个前置条件都已满足，不必再确认：账号是 **Premium**（`テクノアクセルネットワークス`，JP 区）、Redirect URI 已在 Dashboard 登记、Node 24 自带 `fetch` 所以**零第三方依赖**（`npm install` 都不需要）。

---

## 2. 验收矩阵

| 里程碑 | 状态 | 实测依据 |
| --- | --- | --- |
| M0 骨架 | ✅ | 服务起在 8090，静态资源 200，目录穿越 404 |
| M1 OAuth + 自动刷新 | ✅ | 真人登录成功，token 换取与刷新均正常；未授权时 `/v1/spotify/token` 返回 401 |
| M2 曲目抓取 | ✅ | 4 个歌单 **84 首**，与 API 自报的 27+25+25+7 完全吻合；零跳过零失败；252 个片段全在 `[0, 时长-250ms]` 内 |
| M3 片段计算 | ✅ | `npm test` 10/10 |
| M4 播放器 | ✅ | 见下表 |
| M5 日志落盘 | ✅ | JSONL 每行可 `JSON.parse`，时间戳/歌名/Spotify ID 齐全，人读 `.log` 同步产出 |
| M6 全量跑通 | ⬜ **未做** | 代码完成，但没跑满 84 首 |

**M4 的实测数据**（第 2 首「夏祭り」，2026-09-13 19:45 那次运行）：

| 段 | 目标结束位置 | 实际结束位置 | 偏差 | 段长（目标 10s） |
| --- | --- | --- | --- | --- |
| seg1 32→42s | 41784ms | 41811ms | +27ms | 10.28s |
| seg2 105→115s | 115353ms | 115408ms | +55ms | 10.07s |
| seg3 179→189s | 188922ms | 189051ms | +129ms | 10.12s |

曲间停顿 **3.016s**（目标 3s）；段间隔 0.137 / 0.133s —— 这是 `seek()` 的往返耗时，配置的 `INTER_SEGMENT_GAP_MS` 本身是 0。

---

## 3. 待办（按优先级）

### 🔴 1. 轮换 Spotify Client Secret —— 还没做

根提交 `ba1a97d "first commit"` 把 `.env` 连同 `SPOTIFY_CLIENT_SECRET` 一起提交并**已推送到 GitHub**（`github.com/jsshinji/TAN_spotify_previewer`）。

后续提交 `67ca618` 已经用 `git rm --cached .env` 停止跟踪，`.gitignore` 也覆盖了它，但**旧密钥仍留在 `ba1a97d` 的历史里**。

→ Spotify Developer Dashboard → 应用 → Settings → **Rotate client secret**，新值写回本地 `.env`。这是唯一真正生效的补救；重写历史也不能保证旧值没被抓取过。

轮换之后，历史里的旧密钥已作废，可以不管。若仍想抹掉：仓库很小，压成一个干净的根提交最省事，但那是重写远端历史，动手前需确认。

### 🟡 2. 推送 3 个未推送的提交

远端 `main` 停在 `67ca618`。本地领先 3 个：

```bash
git log --oneline origin/main..HEAD
```

`8a8cdf4`（改用 `/items` 端点）、`fcecd23`（第一段超时、日志字段、刷新时序）、`a433c88`（去掉重复的 session_end）。

### 🟡 3. 跑满 84 首验证 M6

约 84 × 33s ≈ **47 分钟**。当前断点游标停在 `index: 2`（第 3 首），要从头跑就**取消勾选「从断点继续」**。

跑完后核对最新 `logs/*.jsonl`：应有 84 个 `track_start`、252 个 `segment_end`、`session_end` 里 `finished: true`，且 `session_end` 只有 1 条。

### ⚪ 4. 可选调整

均在 `.env` 改一行即可，默认值见 `.env.example`：

- `ONLY_OWN_PLAYLISTS=true` —— 只抓自建歌单（当前 4 个全是自建，改了没区别）
- `INTER_SEGMENT_GAP_MS` —— 段间加停顿（默认 0，即无缝 seek）
- `SEGMENT_CENTERS` / `SEGMENT_HALF_WIDTH_MS` —— 换取样点或窗口宽度
- 改动后**要重启服务**；只改 `public/` 下的前端文件则刷新页面即可（响应带 `no-store`）

---

## 4. 踩过的坑

> 这一节是本文档最有价值的部分 —— 四个坑都不是看代码能发现的，全靠实测暴露。

### 坑 1：`/playlists/{id}/tracks` 一律 403

**现象：** 4 个歌单全部 403，包括用户自建的。与 scope、参数、归属都无关 —— `/me/playlists` 正常返回，`/me/tracks` 正常，单独 `GET /playlists/{id}` 也是 200。

**真相：** 这个账号被切到了**新的 API 形状**，和 Spotify 官方文档不一致：

| | 旧形状（文档所写） | 新形状（本账号实际） |
| --- | --- | --- |
| 端点 | `/playlists/{id}/tracks` | `/playlists/{id}/**items**` |
| 分页对象位置 | `tracks` 字段 | 顶层 `items` 字段 |
| 每项的曲目键 | `track` | `item` |

关键线索是 `GET /playlists/{id}` 那个 200 响应：里面**没有** `tracks` 字段，而是一个顶层 `items` 分页对象，其 `href` 指向 `/playlists/{id}/items`。

**对策：** `src/collect.mjs` 的 `playlistEntries()` 先试 `/items`、失败回退 `/tracks`，用第一页的成败来判定，探明后记在 `preferredShape` 里，后续歌单不再重复试错。结果记录在 `tracks.json` 的 `api_shape` 字段（当前值 `items`）。

**顺带一提：** 这个账号的 Liked Songs 只有 1 首，不能当备用曲目来源。

### 坑 2：每首的第一段多播 1.5 秒

**现象：** 段1 播 10.5s，换首歌后更是 11.5s，而段2/段3 都贴着 10s。

**原因：** 第一段用 Web API `play` 启动，后续段用本地 `seek()`。`seek()` 会立刻更新 SDK 的本地位置，但 `play` 之后 SDK 的**上报位置滞后于真实播放**。`waitForSeek` 当时的判定是 `position >= start - 1500`，这 1.5s 容差每次都被滞后量吃满，于是从 `start - 1.5s` 就开始计时 —— 实际听到的是 30.5s→42s 而不是 32s→42s。

**对策：** 容差收窄到 200ms。这样起止两端的滞后量相等、互相抵消，段长稳定在 10s。**不要**为了「容忍 seek 不准」再把它放大。

### 坑 3：`await flushLogs()` 等了个寂寞

**现象：** `track_end` 的时间戳比 `session_end` 早，却被写进了**下一个**日志文件。

**原因：** 旧的 `flushLogs()` 在已有刷新进行中时 `if (flushing) return;` 直接返回，`await` 拿到的是个已完成的 promise。于是 `/v1/session/end` 抢先落地关掉会话，迟到的事件只好触发后端的自动建会话逻辑，另起一个文件。

**对策：** `flushLogs()` 改为**复用进行中的 promise**；收尾处用 `drainLogs()` 循环等到队列真正排空再关会话。

### 坑 4：`session_end` 记了两条

浏览器记一条、后端 `/v1/session/end` 里 `endSession()` 又记一条。这个重复一直存在，只是被坑 3 的分裂会话掩盖，等坑 3 修好、两条落进同一个文件才暴露。

**对策：** 去掉浏览器那条，保留后端的（它额外带各事件计数）。

---

## 5. 代码地图

```
src/config.mjs      读 .env（自己解析，无 dotenv），集中默认值与启动校验
src/auth.mjs        Authorization Code 流程；过期前 60s 自动刷新，并发刷新去重
src/spotify.mjs     API 封装：429 遵守 Retry-After、5xx 指数退避、401 强制刷新重试、分页迭代器
src/collect.mjs     歌单 → 曲目 → 过滤去重 → 预算片段 → data/tracks.json   ← 坑 1 在这
src/segments.mjs    片段计算（纯函数，10 个单测）
src/logger.mjs      JSONL + 人读 .log 双写，带本地时区偏移的时间戳
src/server.mjs      零依赖 HTTP 服务、路由、静态资源、抓取进度用 SSE
public/player.js    Web Playback SDK 状态机                              ← 坑 2/3/4 都在这
```

**几个设计前提，改代码前先知道：**

- **段落结束以实际播放位置判定，不是墙钟计时。** 所以用户中途暂停多久都不会让片段被提前判定结束（`playSegment` 的超时预算在 `state.paused` 时不消耗）。
- **段内推进走 `player.seek()`**，只有每首的第一段发 API 请求，省掉两次网络往返。
- **`client_secret` 和 refresh token 不进浏览器。** 前端只能通过 `GET /v1/spotify/token` 拿到短期 access token；播放控制走后端 `/v1/player/*` 代理。
- **首次播放必须由用户手势触发**（`player.activateElement()`），否则被浏览器自动播放策略拦截。

**片段规则**（`segments.mjs`，`L` = 时长）：中心点 `L/6`、`L/2`、`5L/6`，各取 ±5s；`L < 30s` 退化为单段（三段会重叠）；`L ≤ 12s` 整首播一遍；段尾统一 clamp 到 `L - 250ms` 以内，避免误触自动进入下一曲。

---

## 6. 命令速查

```bash
npm start                              # 启动服务（8090）
npm test                               # 片段计算单测，应 10/10
cat "$(ls -t logs/*.log | head -1)"    # 看最新一次运行的人读日志
```

核对某次运行的时序（段长偏差、曲间停顿、事件计数）：

```bash
node -e "const fs=require('fs');const f=fs.readdirSync('logs').filter(n=>n.endsWith('.jsonl')).sort().pop();const ev=fs.readFileSync('logs/'+f,'utf8').split('\n').filter(Boolean).map(JSON.parse);const c={};ev.forEach(e=>c[e.event]=(c[e.event]||0)+1);console.log(f,JSON.stringify(c));ev.filter(e=>e.event==='segment_end').forEach(e=>console.log(' seg'+(e.segment_index+1),e.outcome,'drift='+e.drift_ms+'ms','超出目标位置='+(e.end_position_ms-e.end_ms)+'ms'))"
```

Windows 上重启服务（端口被占时）：

```powershell
Get-NetTCPConnection -LocalPort 8090 -State Listen | Select-Object -ExpandProperty OwningProcess -Unique | ForEach-Object { Stop-Process -Id $_ -Force }
```

---

## 7. 运行时产物

均已 `.gitignore`，不进仓库：

| 路径 | 内容 | 丢了会怎样 |
| --- | --- | --- |
| `.env` | 凭据与播放参数 | 服务起不来，需重建 |
| `.spotify_tokens.json` | refresh token | 需重新走一次登录 |
| `data/tracks.json` | 84 首曲目 + 252 个片段 | 点「重新抓取」即可，约 10 秒 |
| `data/progress.json` | 断点游标（当前 `index: 2`） | 从头开始播 |
| `logs/play-*.{jsonl,log}` | 播放日志 | 历史记录丢失 |
