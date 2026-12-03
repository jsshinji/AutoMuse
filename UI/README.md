# UI — TAN 车载界面与展会演示

TAN 系统面向用户的界面模块。它取代 Gradio 模拟触发界面（`mimamori/backend/tools/mock_event_trigger_ui.py`）和播放器测试页（`/poc/music/player/test`），承担两种用途：

- **日常使用**：驾驶员或操作员看的车载屏，安静、一眼可读，只在需要时提示；
- **展会介绍**：车载屏 + 讲解大屏，在 1–3 分钟内讲清“感知 → 判断 → 推荐 → 播放 → 验证”的闭环；网络、Spotify 或传感器不可用时切换到回放模式，保证演示可以完成。

采用的方案是“双屏（车载屏 + 讲解屏）叠加回放驱动的展会模式”，决策记录见 [ADR 0001](docs/decisions/0001-dual-screen-with-replay.md)。

> 状态（2026-12-03）：**M5 评估完成（ADR 0004–0006 已确认）；M4 待现场演练**。三个画面可用回放场景完整运行；实时模式下可从操作员控制台触发预设、在车载屏用 Spotify 播放并反馈，讲解屏显示实时的判断理由与介入过程；可以录制实时过程、无人时循环播放待机演示，并用 `start.ps1` 一键启动。真实的 Spotify 播放、真实的介入循环、真实场景的录制和现场演练尚未进行，见[路线图](docs/05-roadmap.md)。

快速试用（不需要其他服务）：

```powershell
cd UI\web; npm install; npm run build
cd ..\server; uv sync; uv run python -m tan_ui
```

打开 `http://127.0.0.1:17870/operator`，选择场景并点“リプレイ開始”，再在其他窗口打开 `/cockpit` 和 `/explainer`。

## 目录

```text
UI/
├── docs/        需求、架构、画面规格、展会模式、路线图、设计决策、同类产品调研
├── web/         前端单页应用：车载屏、讲解屏、操作员控制台（React + Vite）
├── server/      聚合服务（BFF）：统一事件流、实时/回放切换（FastAPI，uv 项目）
└── scenarios/   展会回放用的场景文件
```

## 与其他模块的关系

```text
TAN_tension (18081) ─┐
                     ├─HTTP 轮询─► UI/server (17870) ─SSE─► UI/web（浏览器：车载屏 / 讲解屏 / 控制台）
mimamori   (18080) ──┘                 │                         │
     ▲                                 │ 操作代理                 │ Spotify Web Playback SDK
     └─────────────────────────────────┘                         ▼
                                                              Spotify
```

- 与 `mimamori/`、`recommender/` 一样，本模块是独立项目，只通过 HTTP 与其他服务通信，不导入它们的代码，不直接访问它们的数据库。
- 推荐服务（recommender）不由 UI 直接调用，推荐结果经由 mimamori 的接口获取。

## 文档

从 [docs/README.md](docs/README.md) 开始阅读。接手开发时先看 [HANDOFF.md](HANDOFF.md)（现状、已验证范围、剩余工作）。

## 启动（展会与日常）

```powershell
cd UI
.\start.ps1                 # 展会：实时 + 待机循环（剧本 A，可退回剧本 B）
.\start.ps1 -Mode Replay    # 只用回放：无传感器、无网络（剧本 B）
.\start.ps1 -Mode Daily     # 日常：只用实时，允许录制
```

脚本启动 BFF（退出后自动重启），并以 kiosk 模式打开车载屏和讲解屏。参数和现场检查清单见[展会模式 §6](docs/04-demo-mode.md#6-现场检查清单)。
