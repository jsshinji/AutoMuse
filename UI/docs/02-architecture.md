# 02 架构

- **确认日**：2026-12-02
- **基准代码**：`9fef0eb`
- **相关决策**：[ADR 0001](decisions/0001-dual-screen-with-replay.md)、[ADR 0002](decisions/0002-bff-aggregation.md)、[ADR 0003](decisions/0003-frontend-stack.md)

## 1. 组件

```text
                       ┌────────────────────── UI/server（BFF，17870）──────────────────────┐
TAN_tension (18081) ──►│ 采集器 ─┐                                                          │
mimamori    (18080) ──►│ 采集器 ─┼─► 事件总线 ─► SSE /ui/events ──────────┐                  │
                       │ 回放器 ─┘      │                                 │                  │
                       │ （场景文件）   └─► 录制器 ─► scenarios/recorded/ │                  │
                       │ 操作代理 ◄─ POST /ui/actions/* ◄─────────────────┼──┐               │
                       │ 静态文件托管（web/dist）                          │  │               │
                       └──────────────────────────────────────────────────┼──┼───────────────┘
                                                                          ▼  │
                       ┌──────────────────── UI/web（浏览器）─────────────────┴──────────────┐
                       │  /cockpit 车载屏     /explainer 讲解屏     /operator 操作员控制台     │
                       │  Spotify Web Playback SDK（仅车载屏所在的浏览器）                    │
                       └─────────────────────────────────────────────────────────────────────┘
```

| 组件 | 职责 | 不做什么 |
|---|---|---|
| 采集器 | 定时调用上游接口，把变化转换成 UI 事件 | 不写上游数据；不做业务判断 |
| 回放器 | 按时间轴从场景文件读出事件，支持倍速、暂停、跳转 | 不调用上游 |
| 事件总线 | 同一时刻只接一个来源（实时或回放），广播给所有已连接的画面 | — |
| 录制器 | 把实时事件写成场景文件 | 不录制图像 |
| 操作代理 | 执行操作员控制台的操作：发送场景请求、播放控制、切换来源、重置 | 不绕过 mimamori 的规则和策略 |
| 前端 | 三个画面，只消费事件、只调用 BFF | 不直接调用 TAN_tension 和 recommender |

播放由车载屏所在浏览器中的 Spotify Web Playback SDK 执行，与现有播放器测试页的做法相同：令牌从 mimamori 的 `/poc/music/player/token` 获取，播放命令走 mimamori 的 `/poc/music/playback/execute`。

## 2. 端口

| 服务 | 地址 | 说明 |
|---|---|---|
| UI/server（BFF） | `http://127.0.0.1:17870` | 新增。生产时同时托管前端 |
| UI/web 开发服务器 | `http://127.0.0.1:5173` | 仅开发时使用（Vite 默认端口），API 请求代理到 17870 |
| mimamori | `http://127.0.0.1:18080` | 现有 |
| recommender | `http://127.0.0.1:18090` | 现有，UI 不直接调用 |
| TAN_tension | `http://127.0.0.1:18081` | 现有，仓库外 |

17870 与现有的 17860（模拟触发界面）、17861（设置界面）不冲突。

## 3. 事件模型

前端只认识下面这些事件。实时和回放产生完全相同的事件，区别只在信封的 `source` 字段。

### 3.1 信封

```json
{
  "type": "tension.snapshot",
  "ts": "2026-12-02T09:30:15.000Z",
  "source": { "mode": "live" },
  "data": { }
}
```

`source` 的完整字段为 `mode`、`scenario`、`title`、`origin`（`recorded` / `composed`）、`speed`、`paused`。回放时例如 `{ "mode": "replay", "scenario": "composed_calm_down_switch_then_success", "origin": "composed", "speed": 4.0, "paused": false }`。

`ts` 的含义：

- 实时：BFF 收到数据时的时刻。
- 回放：**场景自身时间轴上的时刻**（场景头部的 `recorded_at` + `t_ms`），不是当前时刻。这样场景数据中的 `started_at_utc`、`deadline_at_utc` 与事件时间一致，倒计时和曲线不需要换算。
- 画面以“最新事件的 `ts`”作为回放时钟；实时时用本机时钟。`system.health`、`source.changed`、`state.sync` 始终使用当前时刻，不参与回放时钟。

### 3.2 事件类型

| 类型 | 来源接口（实时） | 产生时机 | `data` 的主要字段 |
|---|---|---|---|
| `tension.snapshot` | TAN_tension `GET /api/v1/driver-state/latest` | 每次轮询（约 1 秒） | `measurement_status`、`au_level`、`rri_level`、`rri_value`、`fusion_level`、`confidence`、`age_sec`、`reasons` |
| `decision.created` | 操作代理发出的 `POST /poc/music/decision` 的响应；或 `GET /poc/music/decision/latest`（需新增，见 §5） | 出现新的 `context_id` | `context_id`、`event_type`、`target_effect`、`reason[]`、`confidence`、`music_strategy`、`rule_hits[]`、`recommendations[]`、`degraded` |
| `playback.state` | 车载屏浏览器中的 Spotify SDK 上报给 BFF；回放时来自场景文件 | 曲目变化、播放/暂停、每 5 秒一次进度 | `track_id`、`title`、`artist`、`image_url`、`is_playing`、`position_ms`、`duration_ms` |
| `intervention.updated` | mimamori `GET /poc/music/intervention/active` | 字段有变化时 | `enabled`、`active`、`shadow`、`state`、`target_effect`、`target_low`、`target_high`、`attempt_no`、`max_attempts`、`baseline_fusion_mean`、`current_fusion_mean`、`started_at_utc`、`deadline_at_utc`、`end_reason` |
| `intervention.transition` | mimamori `GET /poc/music/intervention/{id}/transitions` | 出现新的状态转移记录 | `event_type`、`from_state`、`to_state`、`suggested_action`、`evaluation_result`、`current_distance`、`attempt_no`、`occurred_at_utc` |
| `feedback.sent` | 车载屏的反馈按钮经 BFF 转发到 `POST /poc/music/observation/ingest` | 用户点击 | `context_id`、`kind`（`accept` / `skip`） |
| `system.health` | TAN_tension、mimamori、recommender 的 `/healthz`；mimamori 的观测状态与介入开关（Spotify 令牌状态在 M2 加入） | 每 10 秒，实时与回放都运行 | `services.<名称>`：`status`（`ok` / `degraded` / `off` / `down`）、`detail` |
| `source.changed` | BFF 自身 | 切换实时 / 回放、暂停 / 继续、改变倍速 | `source`（同信封）、`reset`（为 `true` 时画面清空状态） |
| `demo.stage` | 回放器（来自场景文件中的标记）；实时时由 BFF 根据事件推断 | 进入流程的某一段 | `stage`：`idle` / `sensing` / `deciding` / `recommending` / `playing` / `verifying` / `done`；`caption`（可选） |
| `clock.tick` | 回放器 | 回放中每 1 秒（墙上时间）一次；结束时带 `ended: true` | 无（只推进回放时钟，让倒计时连续变化） |
| `state.sync` | BFF 自身 | 每次 SSE 连接（含重连）时的第一条 | 当前状态的全部内容（含 Fusion 历史） |

字段的取值与 mimamori 的模型一致：

- `measurement_status`：`not_started` / `waiting` / `valid` / `degraded` / `stale` / `stopped`（TAN_tension v1 契约）。另有 UI 自己的 `unreachable`：BFF 连不上 TAN_tension 时发出一次（附 `error`），恢复后回到契约中的值。
- `decision.created` 在 M1 来自 `/poc/music/player/latest-recommendations`，只有 `context_id`、`target_effect`、`recommendations`、`playback_track_id`，并带 `partial: true`；接口 A-1 完成后改为完整的判断结果。
- `target_effect`：`calm_down` / `refresh_up`。
- 介入状态 `state`：活动中为 `idle` / `selecting` / `playing` / `evaluating` / `verifying` / `suspended`，结束为 `completed` / `cancelled` / `abandoned` / `handoff` / `failed`（`mimamori/backend/app/services/intervention/state_machine.py`）。

### 3.3 Fusion 曲线

讲解屏的 Fusion 曲线由 BFF 用 `tension.snapshot` 自行累积（内存中的环形缓冲，默认保留 20 分钟）。不需要读取 mimamori 的 `music_playback_tension_sample` 表。代价是 BFF 重启后曲线从头开始，展会和日常使用都可以接受。

目标区间色带使用 `intervention.updated` 中的 `target_low` / `target_high`；没有活动介入时，按 mimamori 的默认区间显示（`calm_down` 为 1.0–2.0，`refresh_up` 为 2.5–3.5），并标注为“参考区间”。

### 3.4 BFF 对前端提供的接口

| 接口 | 调用方 | 用途 | 实现 |
|---|---|---|---|
| `GET /ui/events`（SSE） | 三个画面 | 订阅事件流；每次连接先收到一条 `state.sync`，画面打开即有内容 | M1 |
| `GET /ui/state` | 三个画面、调试 | 取当前状态快照 | M1 |
| `GET /ui/scenarios` | 操作员控制台 | 列出可回放的场景（读取失败的文件带 `error`） | M1 |
| `POST /ui/actions/source` | 操作员控制台 | `{mode: "live"}` 或 `{mode: "replay", scenario, speed?, loop?}`；场景不存在时返回 404，并保持当前来源 | M1 |
| `POST /ui/actions/replay` | 操作员控制台 | `{command: "pause" / "resume" / "restart" / "speed", speed?}`；非回放模式时返回 409 | M1 |
| `GET /healthz` | 启动脚本、监控 | BFF 自身是否存活 | M1 |
| `POST /ui/playback-state` | 车载屏 | 上报 Spotify SDK 的播放状态，BFF 转成 `playback.state` | M2 |
| `POST /ui/feedback` | 车载屏 | 反馈按钮，转发到 mimamori 的 `/observation/ingest` | M2 |
| `POST /ui/actions/trigger` | 操作员控制台 | 按预设触发场景 | M2 |
| `POST /ui/actions/reset` | 操作员控制台 | 停止播放，回到待机 | M2 |
| `POST /ui/actions/recording` | 操作员控制台 | 开始 / 停止录制 | M4 |

请求和响应的完整格式以运行中 BFF 的 `/openapi.json`（`/docs`）为准。

## 4. 实时与回放的切换

```text
              ┌──── 实时：采集器 ──┐
事件总线 ◄────┤                    ├──── 同一时刻只接一路
              └──── 回放：回放器 ──┘
```

- 切换来源时，BFF 先发 `source.changed`，前端收到后清空画面状态，再接收新来源的事件。
- 回放期间实时采集器继续运行，但其事件不进入事件总线，只用于更新 `system.health`，以便操作员知道何时可以切回实时。
- 回放时 BFF **不调用** mimamori 的 `decision`、`playback/execute` 等有副作用的接口。
- 回放时车载屏的播放：若场景指定了本地音源，播放本地文件；否则只显示曲目信息和进度，不发声（是否允许展会公开播放见 [01 需求 Q-1](01-requirements.md#6-待确认事项)）。

## 5. 需要新增或扩展的接口

为了不让 BFF 依赖 mimamori 的数据库，以下信息需要 mimamori 通过只读接口提供。都是小改动，需要在 mimamori 中实现并补测试。

| 编号 | 接口 | 用途 | 现状 | 优先级 |
|---|---|---|---|---|
| A-1 | `GET /poc/music/decision/latest`（可带 `context_id`） | 由 tension bridge 触发的推荐，也能在讲解屏显示判断理由、规则命中、音乐策略 | `/player/latest-recommendations` 只返回 `target_effect` 和推荐列表；完整的 `MusicDecisionResponse` 已保存在 `music_recommendation_snapshot`，只是没有对外提供 | MVP |
| A-2 | 推荐项增加检索来源（歌词 / 音频）和重排前后的名次 | 讲解屏 E-8 | `Recommendation` 模型没有这些字段；recommender 侧的检索快照中有相关信息，需要先确认契约 | 后续 |

接口契约模型在 mimamori 和 recommender 中各有一份（见仓库根目录 README），A-2 若涉及 recommender 的响应，两边都要改。

以下现有接口可以直接使用，不需要改动：

| 接口 | 用途 |
|---|---|
| `POST /poc/music/decision` | 操作员控制台触发场景 |
| `GET /poc/music/intervention/active`、`/intervention/{id}/transitions`、`/intervention/metrics` | 介入状态与审计 |
| `GET /poc/music/playback/observation/status` | 观测循环是否运行，用于服务状态显示 |
| `GET /poc/music/player/token`、`POST /poc/music/playback/execute` | 车载屏播放 |
| `POST /poc/music/observation/ingest` | 反馈按钮 |
| `GET /healthz`（mimamori、recommender） | 服务状态 |

## 6. 场景触发的流程（实时）

```text
操作员控制台 ──POST /ui/actions/trigger {preset}──► BFF
BFF：用预设生成 MusicDecisionRequest（逻辑移植自 mock_event_trigger_ui.py）
BFF ──POST /poc/music/decision──► mimamori ──► recommender
BFF ◄── MusicDecisionResponse ──  发出 decision.created
车载屏收到 decision.created，若 playback_action.autoplay 为 true，经 SDK 开始播放
mimamori 的观测与介入循环（若已开启）接管后续，BFF 通过轮询发出 intervention.* 事件
```

预设请求的生成逻辑从 `mimamori/backend/tools/mock_event_trigger_ui.py` 移植到 BFF。BFF 不能导入 mimamori 的代码，因此请求格式以 `mimamori/docs/contracts/music_decision_request.schema.json` 校验。

## 7. 运行与部署

- BFF 是独立的 uv 项目（`UI/server/pyproject.toml`），有自己的 `.env`：上游地址、轮询间隔、场景目录。
- 前端构建产物（`UI/web/dist`）由 BFF 托管，生产时只需启动 BFF 一个进程。
- 展会机上用 Chrome 的 kiosk 模式打开两个窗口：主屏 `/cockpit`、副屏 `/explainer`；操作员控制台在另一台设备上打开 `/operator`（同一局域网）。BFF 默认只监听 `127.0.0.1`，需要局域网访问时显式配置，并加访问口令。
- 离线展会：只启动 BFF，切到回放模式，不需要 mimamori、recommender、TAN_tension 和网络。

## 8. 已知限制

- BFF 也会轮询 TAN_tension，与 tension bridge、播放观测循环并列，成为第三个读取方。TAN_tension 接口是只读的，影响应很小，但需要在联调时确认其负载。
- `/poc/music/intervention/active` 只返回一个驾驶员的活动介入。本模块按“一台车一个驾驶员”设计，不支持多驾驶员同时显示。
- mimamori 的观测、介入循环默认关闭。关闭时讲解屏的“验证”一段只能显示参考区间和 Fusion 曲线，没有介入状态；展会需要完整闭环时，要么开启对应的运行模式，要么使用回放。
