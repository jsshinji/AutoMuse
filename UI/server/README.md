# server/ — 聚合服务（BFF）

> 状态（2026-12-02）：**M1**。事件模型、SSE、实时采集、回放、来源切换已实现；播放上报、反馈、预设触发、录制尚未实现（见[路线图](../docs/05-roadmap.md)）。设计见 [ADR 0002](../docs/decisions/0002-bff-aggregation.md) 与[架构说明](../docs/02-architecture.md)。

独立的 FastAPI 服务（uv 项目，默认 `http://127.0.0.1:17870`）：

1. 轮询 TAN_tension、mimamori 的现有接口（只读），整理成统一的 UI 事件，通过 SSE 推给前端；
2. 回放模式下按时间轴读出场景文件中的事件，前端无需区分实时与回放；
3. 构建后托管 `../web/dist` 的静态文件。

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
│   ├── replay.py     回放来源：按场景时间轴发出事件，支持倍速、暂停
│   ├── scenario.py   场景文件的读取与校验
│   ├── sources.py    实时 / 回放的切换
│   └── settings.py   设置
├── tools/compose_demo_scenarios.py   生成手工编写的演示场景（origin: composed）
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
