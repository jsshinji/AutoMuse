# 开发记录 — TAN Spotify Previewer（归档）

> **不再更新。** 本文是 previewer 开发期（2026-09，并入 `TAN_audio_VDBBuilder` 之前）写在 readme 里的
> 原始需求、实施里程碑与验收记录，2026-10-05 从 [readme](../readme.md) 移出。
> 这里的 M0–M6 是 previewer 自己的里程碑，与上层仓库调研阶段的 M0–M5 无关。
> 文中的「下一步」「`.env` 已存在」等均指当时。现行用法以 [readme](../readme.md) 为准。

## 原始需求

1. 获取 Spotify 用户保存的歌单中的所有曲目
2. 将所有曲目串联成一个连续的播放列表
3. 按顺序播放曲目的片段：获取曲目总长度，三等分，在每个等分点取正负 5 秒的内容播放；播放完当前曲目后暂停 3 秒，再以同样方式播放下一首，直至播完
4. 开始播放时在后台记录 log，内容包括时间戳、歌曲名、歌曲的 Spotify ID

## 当时的进度（2026-09-13）

| 里程碑 | 状态 | 验收情况 |
| --- | --- | --- |
| M0 项目骨架 | ✅ 完成 | 服务在 `127.0.0.1:8090` 启动，静态资源与全部路由可访问，目录穿越返回 404 |
| M1 OAuth 与刷新 | ✅ 完成 | 已真人登录（Premium/JP），token 换取与自动刷新均正常工作 |
| M2 曲目抓取 | ✅ 完成 | 4 个歌单共 **84 首**，与各歌单 API 报的 27+25+25+7 完全吻合；零跳过、零失败；252 个片段全部落在 `[0, 时长-250ms]` 内 |
| M3 片段计算 | ✅ 完成 | `npm test` 10/10 通过，覆盖 240s 常规、30s 边界、<30s 退化、≤12s 整播、极短、非法输入 |
| M4 播放器 | ✅ 完成 | 实测「夏祭り」三段：结束位置与目标相差 27 / 55 / 129ms，段长 10.28 / 10.07 / 10.12s，曲间停顿 3.016s，段间隔 0.13s（seek 往返） |
| M5 日志落盘 | ✅ 完成 | 实测 JSONL 每行可 `JSON.parse`，时间戳/歌名/Spotify ID 齐全，人读 `.log` 同步产出 |
| M6 UI 与全量跑通 | ✅ 代码完成 | 页面、断点续播、跳过/暂停/停止已实现。**全量跑通待登录后验证** |

此后：2026-09-18 用它完成了 84 首的采集（上层仓库 `docs/surveys/m0-audio-inventory.md`）；
曲库同步与「只采集未采集的」模式在并入后加入，测试增至 27 项。

开发初期的另一个前提：当时 `.env` 里手工粘贴的 `SPOTIFY_TOKEN` 已失效（`GET /me` 返回 401）且没有 refresh token，
access token 只有 1 小时寿命，撑不完一次完整跑批，因此 M1 必须实现 OAuth 授权 + 自动刷新。

## 实施里程碑

> 每个里程碑都有可独立验证的验收标准，按顺序推进。

**M0 · 项目骨架**（~15 分钟）
`git init`、`.gitignore`、`package.json`（`"type":"module"`）、目录结构、`config.mjs` 读取并校验 `.env`、`.env.example`。
✅ 验收：`node src/server.mjs` 在 8090 启动，`GET /` 返回占位页。

**M1 · OAuth 与 token 自动刷新**（~1 小时，关键路径）
Authorization Code 流程（`client_secret` 留在后端；若想免密钥可改用 PKCE）。`/login` → `/callback` → 存 `refresh_token`；`getAccessToken()` 在过期前 60s 自动刷新，并串行化并发刷新请求。
✅ 验收：访问 `/v1/spotify/login` 完成授权后，`GET /v1/spotify/token` 稳定返回有效 token；手动把过期时间改成已过期，下次调用能自动续上。

**M2 · 曲目抓取与队列构建**（~1.5 小时）
`GET /me/playlists` 分页 → 每个歌单 `GET /playlists/{id}/tracks?market=JP&limit=100` 分页 → 过滤 + 按 `track.id` 去重（保留首次出现的歌单归属）→ 写 `data/tracks.json`。`spotify.mjs` 内实现 429 退避与 5xx 重试。
✅ 验收：`POST /v1/tracks/refresh` 后，`tracks.json` 的曲目数与 Spotify 客户端里各歌单总数（去重后）一致；日志打印被过滤掉的曲目及原因。

**M3 · 片段计算**（~30 分钟）
`segments.mjs` 纯函数 `computeSegments(durationMs, opts)`，含 readme §4 全部边界规则；用 `node --test` 覆盖：常规曲目、`L<30s`、`L<=12s`、极短曲目、`L` 恰为 30000 的边界。
✅ 验收：`node --test` 全绿。

**M4 · Web Playback SDK 播放器**（~2 小时，技术风险最高）
加载 SDK、`getOAuthToken` 回调打到 `/v1/spotify/token`、拿到 `device_id` 后 `PUT /me/player {device_ids:[id], play:false}` 转移播放，实现 readme §5 状态机。
✅ 验收：单首曲目能准确播放 3 个 10s 片段，段间衔接无卡顿，曲末暂停 3s；控制台无 `authentication_error` / `account_error`。

**M5 · 日志落盘**（~45 分钟）
`logger.mjs` 写 JSONL + `.log`；前端在每个状态迁移处上报 `POST /v1/log`，失败时本地缓冲重试，不阻塞播放。
✅ 验收：跑 3 首后 `logs/` 下文件包含全部事件，时间戳/歌名/ID 齐全，JSONL 每行可被 `JSON.parse` 解析。

**M6 · UI、健壮性与全量跑通**（~1.5 小时）
最小 UI：当前曲目 + 进度条 + 段落序号 + 队列位置（`7 / 412`）+ 开始/暂停/跳过按钮 + 实时日志尾部。加上断点续播、不可播曲目自动跳过、SDK 掉线自动重连。
✅ 验收：完整跑一遍全部曲目不中断；中途刷新页面能从断点继续；日志事件数与曲目数对得上。

**总计约 7–8 小时。** 关键路径是 M1 → M4。
