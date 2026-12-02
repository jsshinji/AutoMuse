# web/ — 前端

> 状态（2026-12-02）：**M4**。三个画面可用回放场景完整运行；实时模式下车载屏用 Spotify Web Playback SDK 播放并发送反馈，操作员控制台可触发预设，讲解屏显示实时字幕、日文理由与介入的评估结果；待机循环显示 `DEMO`，录制中显示“録画中”，操作员控制台有“展示モード”面板。技术栈见 [ADR 0003](../docs/decisions/0003-frontend-stack.md)。

一个单页应用，三个路由共用一条事件流（`/ui/events`）：

| 路由 | 画面 | 规格 |
|---|---|---|
| `/cockpit` | 车载屏（日常使用 + 展会） | [画面规格 §2](../docs/03-screens.md#2-车载屏-cockpit) |
| `/explainer` | 讲解屏（仅展会） | [画面规格 §3](../docs/03-screens.md#3-讲解屏-explainer) |
| `/operator` | 操作员控制台 | [画面规格 §4](../docs/03-screens.md#4-操作员控制台-operator) |

## 开发

先启动 BFF（`UI\server`，见其 README），再：

```powershell
cd UI\web
npm install
npm run dev
```

打开 `http://127.0.0.1:5173/cockpit`。开发服务器把 `/ui/*` 代理到 `http://127.0.0.1:17870`。

## 构建

```powershell
npm run build
```

产物在 `dist/`，由 BFF 托管，生产时不需要 Node。`npm run typecheck` 只做类型检查。

## 主题

右上角按钮在“自動 / ライト / ダーク”之间切换，选择保存在浏览器中。kiosk 启动时可以用 `?theme=dark` 固定主题。

## 目录

```text
src/
├── App.tsx            路由与顶栏
├── types.ts           事件与状态的类型（与 server/src/tan_ui/events.py、state.py 对应）
├── state.ts           事件折叠规则（与 server 的 state.py 一致）
├── useUiEvents.ts     SSE 订阅；回放时钟
├── useSpotifyPlayer.ts  车载屏的 Spotify SDK：连接、上报播放状态、就地暂停 / 继续
├── api.ts             BFF 接口调用
├── copy.ts            画面文案（日文）与等级、模式的映射
├── theme.ts           主题
├── components/        光球、Fusion 曲线、流程条、顶栏
├── pages/             Cockpit、Explainer、Operator
└── styles.css         颜色令牌（浅色 / 深色）与布局
```
