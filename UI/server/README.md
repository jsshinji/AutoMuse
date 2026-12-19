# server/ — 聚合服务（BFF）

> 状态（2026-12-02）：**M4**。事件模型、SSE、实时采集、回放、来源切换（M1）；预设触发、播放控制、反馈、自动播放、自动观测（M2）；介入转移的整理与时刻统一、模拟上游（M3）；录制、待机循环、录制文件入库工具（M4）。见[路线图](../docs/05-roadmap.md)。设计见 [ADR 0002](../docs/decisions/0002-bff-aggregation.md) 与[架构说明](../docs/02-architecture.md)。

独立的 FastAPI 服务（uv 项目，默认 `http://127.0.0.1:17870`）：

1. 轮询 TAN_tension、mimamori 的现有接口（只读），整理成统一的 UI 事件，通过 SSE 推给前端；
2. 代替 Gradio 模拟触发界面和播放器测试页，向 mimamori 发送预设判断、播放命令和反馈（仅实时模式）；
3. 回放模式下按时间轴读出场景文件中的事件，前端无需区分实时与回放；
4. 构建后托管 `../web/dist` 的静态文件。

实时模式下，Operator 的预设请求附带 `trigger_source="operator"`，并保留原始 `event_type`。mimamori 在取得允许自动播放的候选曲后，结束同一驾驶员的旧干预并开始新干预。危险场景、仅推荐模式或无候选曲时不会接管。传感器请求不带这个标记，已有干预期间仍只返回推荐。

部署时先更新并重启 mimamori，再更新并重启 UI/server。建议让 `UI_DRIVER_ID` 与 mimamori 的 `SPOTIFY_DEFAULT_DRIVER_ID` 一致。没有播放记录时，后台只对默认驾驶员执行播放操作，其他驾驶员的会话仍会检查超时。

它只通过 HTTP 调用其他服务，不导入 `mimamori/` 或 `recommender/` 的代码，也不读它们的数据库。

## 启动

```powershell
cd UI\server
uv sync
uv run python -m tan_ui
```

或双击 `server_start.bat`。前端需要先构建一次（`UI\web` 中 `npm run build`），之后打开：

| 地址 | 画面 |
|---|---|
| `http://127.0.0.1:17870/cockpit` | 车载屏 |
| `http://127.0.0.1:17870/explainer` | 讲解屏（`?theme=dark` 指定深色） |
| `http://127.0.0.1:17870/operator` | 操作员控制台 |

上游服务没有启动时也可以运行：车载屏显示“センサーに接続できません”，在操作员控制台切到“リプレイ”即可用场景文件演示。

## 设置

所有设置都可以用 `UI_` 前缀的环境变量或本目录的 `.env` 覆盖，默认值见 `src/tan_ui/settings.py`，示例见 `.env.example`。

| 键 | 默认值 | 说明 |
|---|---|---|
| `UI_HOST` / `UI_PORT` | `127.0.0.1` / `17870` | 监听地址。局域网访问需要显式改为 `0.0.0.0`，目前没有访问口令 |
| `UI_TENSION_BASE_URL` | `http://127.0.0.1:18081` | TAN_tension |
| `UI_MIMAMORI_BASE_URL` / `UI_MIMAMORI_API_PREFIX` | `http://127.0.0.1:18080` / `/poc/music` | mimamori |
| `UI_RECOMMENDER_BASE_URL` | `http://127.0.0.1:18090` | 只用于状态检查 |
| `UI_DRIVER_ID` | `driver_001` | Spotify 登录和预设请求使用的驾驶员 ID |
| `UI_HTTP_TIMEOUT_MS` / `UI_MIMAMORI_TIMEOUT_MS` | `2000` / `15000` | TAN_tension 轮询与 `/healthz` 的超时；发给 mimamori 的其他请求的超时（mimamori 无数据库时 ingest 约需 8 秒） |
| `UI_TENSION_POLL_SEC` / `UI_MIMAMORI_POLL_SEC` / `UI_HEALTH_POLL_SEC` | `1` / `2` / `10` | 轮询间隔 |
| `UI_INITIAL_MODE` / `UI_INITIAL_SCENARIO` | `live` / 无 | 启动时的来源。设为 `replay` 并指定场景时，循环回放该场景（离线展会用） |
| `UI_SCENARIOS_DIR` / `UI_WEB_DIST_DIR` | `../scenarios` / `../web/dist` | 场景目录和前端构建产物 |

## 目录

```text
server/
├── src/tan_ui/
│   ├── app.py        FastAPI 应用：/ui/events（SSE）、/ui/state、/ui/scenarios、/ui/actions/*、静态文件
│   ├── events.py     事件类型与信封
│   ├── state.py      把事件折叠成当前状态（前端 web/src/state.ts 用同样的规则）
│   ├── bus.py        事件总线：一个来源进，所有画面出
│   ├── live.py       实时来源：TAN_tension / mimamori 采集器、阶段推断、服务状态检查
│   ├── actions.py    对 mimamori 的操作：播放、反馈、预设、自动播放、自动观测
│   ├── presets.py    4 个预设与判断请求的生成（移植自 mock_event_trigger_ui.py）
│   ├── replay.py     回放来源：按场景时间轴发出事件，支持倍速、暂停、场景列表循环
│   ├── recorder.py   录制：实时事件写成场景文件（替换标识）
│   ├── demo.py       展示控制：待机循环的开始与退出、录制时长上限
│   ├── promote.py    录制文件截取为场景（tools/promote_recording.py 使用）
│   ├── scenario.py   场景文件的读取与校验
│   ├── sources.py    实时 / 回放的切换
│   └── settings.py   设置
├── tools/compose_demo_scenarios.py   生成手工编写的演示场景（origin: composed）
├── tools/fake_upstreams.py           模拟 TAN_tension 与 mimamori，用于没有传感器时检查实时画面
├── tools/promote_recording.py        把 scenarios/recorded/ 的录制截取为场景库中的场景
└── tests/
```

## 测试

```powershell
cd UI\server
uv run --extra dev pytest
uv run --extra dev ruff check src tests tools
```

## 演示场景

`../scenarios/composed_*.jsonl` 由 `uv run python tools/compose_demo_scenarios.py` 生成。数值是手工编写的，不是实测；画面上标为“シミュレーション”，不能当作真实记录展示。修改生成脚本后重新运行它，并提交生成的文件。

## 模拟上游

没有传感器和数据库时，可以用 `tools/fake_upstreams.py` 检查实时模式下的画面。它回答 BFF 轮询的只读接口（TAN_tension 的 driver-state，mimamori 的 decision/latest、intervention/active、transitions 等），按墙上时间播放一次介入；写入接口返回 503。

```powershell
cd UI\server
uv run python tools/fake_upstreams.py --port 18099 --scale 3
```

另开一个终端，让 BFF 连接它：

```powershell
cd UI\server
$env:UI_TENSION_BASE_URL="http://127.0.0.1:18099"; $env:UI_MIMAMORI_BASE_URL="http://127.0.0.1:18099"; uv run python -m tan_ui
```

`--scale` 加快故事（3 为 3 倍速，整个过程约 2 分钟），`--loop` 结束后重新开始。数据全为虚构，不能录成场景或当作实测展示。

## 录制与入库

操作员控制台的“展示モード”面板开始 / 停止录制，文件写入 `../scenarios/recorded/`（不入库）。审阅后截取为场景：

```powershell
cd UI\server
uv run python tools/promote_recording.py rec_20261210_051200 --id calm_down_switch_then_success --title "リラックス：曲を切り替えて目標へ" --from 12s --to 10m40s
```

步骤与注意事项见[展会模式 §4](../docs/04-demo-mode.md#4-录制)。
