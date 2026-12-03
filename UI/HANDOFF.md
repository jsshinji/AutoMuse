# UI 模块交接文档

- **日期**：2026-12-03
- **基准提交**：`437c521`（main，已推送到 origin）
- **范围**：`UI/` 模块（车载屏、讲解屏、操作员控制台、BFF）及为它对 `mimamori/` 做的两处修改

本文是交接用的总览：现在做到哪里、哪些已验证、哪些还没做、接手后先做什么。设计细节不在这里重复，见文末的文档索引。

## 1. 一句话现状

M1–M5 的开发和评估都已完成并合入 main。**用回放场景和模拟上游能完整演示；与真实系统（Spotify、TAN_tension 实测、mimamori 介入循环）的联调、真实场景的录制和现场演练都还没有进行。** 这些剩余工作都需要实际环境（硬件、数据库、账号、展会现场），不是代码缺失。

## 2. 模块与端口

| 组件 | 位置 | 端口 | 说明 |
|---|---|---|---|
| BFF（聚合服务） | `UI/server/`（uv 项目，FastAPI） | 17870 | 轮询上游、统一事件流（SSE `/ui/events`）、实时 / 回放 / 待机循环切换、操作代理、录制；同时托管 `web/dist` |
| 前端 | `UI/web/`（React 19 + Vite 6 + TypeScript） | 开发时 5173 | `/cockpit` 车载屏、`/explainer` 讲解屏、`/operator` 操作员控制台 |
| 场景库 | `UI/scenarios/` | — | 回放用 JSONL；`recorded/` 是录制原始文件（不入库） |
| mimamori | `mimamori/` | 18080（`/poc/music`） | 判断、推荐、播放、介入循环；BFF 只通过 HTTP 访问 |
| recommender | `recommender/` | 18090 | 不由 UI 直接调用，结果经 mimamori 获取；BFF 只查 `/healthz` |
| TAN_tension | 仓库外 | 18081 | 状态推定；BFF 轮询 `/api/v1/driver-state/latest` |
| 模拟上游 | `UI/server/tools/fake_upstreams.py` | 18099 | 开发用，代替 TAN_tension 和 mimamori 的只读接口 |
| 设置界面（运维） | mimamori 17861 / recommender 7860 | — | 不并入 UI（ADR 0004） |

模块边界：UI 不导入其他服务的代码、不读写它们的数据库和 `.env`（[ADR 0002](docs/decisions/0002-bff-aggregation.md)、[ADR 0004](docs/decisions/0004-keep-settings-ui-separate.md)）。

## 3. 各阶段完成情况

| 阶段 | 提交 | 内容 | 状态 |
|---|---|---|---|
| M1 骨架与原型 | `a2f659f` | BFF、事件模型、回放器、三个画面、两个合成场景 | 完成；主题未在实际屏幕上对比 |
| M2 车载屏实时 | `b5e5405`、`018e371` | mimamori 新增 `GET /poc/music/decision/latest`（接口 A-1）；Spotify Web Playback SDK、播放控制、反馈、预设触发、自动观测 | 实现完成；**真实播放未联调** |
| M3 讲解屏实时 | `067c0f5` | 实时字幕、日文判断理由、介入过程与评估；模拟上游工具 | 实现完成；**真实介入未联调** |
| M4 回放与展会 | `1fdd136`、`13bed14` | 录制器、入库工具、待机循环（attract）、`start.ps1`；30 分钟加速耐久测试 | 实现完成；**真实场景录制、8 小时实测、剧本 A 演练未进行** |
| M5 收尾评估 | `0046f58` | ADR 0004–0006（均已确认）；`why` 的日文对照表；BFF `.env` 路径固定 | 完成 |
| mimamori 契约修正 | `e821b28`（合并 `437c521`） | `music_decision_response.schema.json` 与模型对齐（补 `album` / `image_url` / `external_url`，可空字段改为 nullable），新增契约测试 | 完成 |

每个阶段的完成标准与逐项结果见 [05 路线图](docs/05-roadmap.md)。

## 4. 已验证到什么程度

2026-12-03 在本机确认：

- `UI/server`：`pytest` 83 项通过，`ruff check` 无告警。
- `UI/web`：`npm run typecheck` 通过。
- 回放：`composed_calm_down_switch_then_success` 在浏览器中以 ×4、×8 完整检查过；`composed_refresh_up_first_track_success` 只通过了场景校验。
- 实时（模拟上游）：一次完整介入（判断 → 切歌 → 进入目标区间 → 达成）在讲解屏上正确显示；录制 → 入库 → 回放走通；待机循环的进入、有人坐下 5 秒退出、有人在座时不再进入都确认过。
- 实时（真实 mimamori，无数据库、无 recommender）：预设触发、判断理由、反馈 `accepted` 确认过；因为候选为 0 首，没有实际播放。
- `start.ps1 -Mode Replay`：直接进入待机循环、录制被禁止；结束 BFF 进程后约 3 秒自动重启。
- 耐久：×64、离线、两个 SSE 客户端，30 分钟内内存 60.4 → 61.0 MB，无断线、无错误日志（不等于 8 小时实测）。

**没有验证过的**：真实 Spotify 播放、真实 TAN_tension 数据、mimamori 开启介入循环（需要数据库）、recommender 返回真实候选、kiosk 双屏布局、展会实际屏幕上的主题、平板上的操作员控制台。

## 5. 剩余工作

### 5.1 需要实际环境的联调（按建议顺序）

1. **完整后端环境联调**（mimamori + 数据库 + recommender + Spotify Premium 登录）：
   - 4 个预设触发后能实际播放；BFF 远程发播放命令时的浏览器自动播放限制（车载屏需先点“音楽を有効にする”，kiosk 已加 `--autoplay-policy=no-user-gesture-required`）。
   - 真实 recommender 的 `why` 是否都能被 `whyLabel` 翻译（表外英文会被隐藏，不会报错）。
   - 自动观测与驾驶员反馈的去重。
2. **TAN_tension 实测 + mimamori 介入循环**：
   - 讲解屏能完整显示一次真实介入（含切歌或达成）。
   - 介入以 `abandoned` 或 `handoff` 结束时的显示；转移记录中 `reason` 的实际取值（画面目前只显示 `evaluation_result`）。
   - BFF 作为 TAN_tension 的第三个读取方时的负载。
3. **录制首批真实场景**：日常模式（`start.ps1 -Mode Daily`）录制，用 `server/tools/promote_recording.py` 截取入库，按工具列出的项目审阅（曲目、观众数据）。现在场景库只有两个合成场景，展会上会显示“シミュレーション”。
4. **现场**：展会电脑上 8 小时实测（剧本 B）、剧本 A 演练、kiosk 双屏位置、深色 / 浅色主题在实际屏幕上对比。检查清单见 [04 展会模式 §6](docs/04-demo-mode.md#6-现场检查清单)。

### 5.2 代码上可以先做的

- **局域网访问的访问口令未实现**。BFF 默认只监听 `127.0.0.1`；文档设想操作员控制台在平板上打开，届时要设 `UI_HOST` 并加访问口令（[02 架构 §7](docs/02-architecture.md#7-运行与部署)）。目前 BFF 没有任何认证，开放到局域网前必须先做。
- 模拟上游和手工场景中的 `rule_hits`（`strategy:hybrid`、`candidate_source:*`）不是真实系统的值。画面不显示，暂无影响；以后要显示规则命中时先改成真实值。
- `docs/02-architecture.md` 有两个“## 7.”（“运行与部署”和“录制与待机循环”），后者应改为 §9。

### 5.3 待决定的事项

需求中的待确认事项（[01 需求 §6](docs/01-requirements.md#6-待确认事项)）都还没有负责人和结论，其中影响最大的是：

| 编号 | 事项 | 影响 |
|---|---|---|
| Q-1 | 展会上用 Spotify 公开播放是否允许（使用条款、JASRAC） | 展会能否实时播放；不行则只能用授权音源或静音回放 |
| Q-3 | 展台屏幕配置、是否有座舱 | 布局、主题、剧本 A 能否进行 |
| Q-4 | 现场网络 | 实时模式是否可用 |
| Q-5 | 展示指标的措辞审查 | 讲解屏文案（`unsafe_scene` 等理由的日文也待定） |
| Q-7 | 演示目标时长 | 剧本与回放倍速 |

Q-2（摄像头共用）决定观众摄像头画面（E-9）能否做；Q-6（多语言）已按 ADR 0006 暂定只用日文。

另外：Gradio 模拟触发界面和播放器测试页在真实播放确认之前保留，之后是否删除另行决定（[05 路线图](docs/05-roadmap.md#与现有界面的退役关系)）。

## 6. 上手

```powershell
# 只用回放，不需要其他服务
cd UI\web; npm install; npm run build
cd ..\server; uv sync; uv run python -m tan_ui
# 打开 http://127.0.0.1:17870/operator
```

- 没有传感器时看实时画面：用模拟上游，步骤见 [server/README §模拟上游](server/README.md#模拟上游)。
- 前端开发：`UI/web` 中 `npm run dev`（5173，代理到 BFF）。
- 展会与日常启动：`UI/start.ps1`（`-Mode Exhibit | Replay | Daily`），参数见 [04 展会模式 §6](docs/04-demo-mode.md#6-现场检查清单)。
- 检查：`UI/server` 中 `uv run pytest`、`uv run ruff check .`；`UI/web` 中 `npm run typecheck`。

### 容易踩的坑

- **不要直接运行 `tsc -b` 或 `tsc`**：`tsconfig.json` 没有 `noEmit`，会在 `web/src` 里生成一堆 `.js` 文件。用 `npm run typecheck`（`tsc --noEmit`）。
- Windows 控制台是 cp932，脚本 `print` 中文或某些符号会 `UnicodeEncodeError`；输出到文件或改用 ASCII。
- 展会电脑上首次 `uv sync`、`npm ci`、`npm run build` 需要网络，之后 `start.ps1` 以 `uv run --offline --frozen` 启动，不访问网络。
- BFF 的 `.env` 固定读 `UI/server/.env`（与启动目录无关），示例见 `server/.env.example`。

## 7. 维护时要知道的约定

- **事件信封**：所有画面只订阅 `/ui/events`，连接时先收到 `state.sync`。`system.health`、`source.changed`、`state.sync`、`demo.control` 不推进回放时钟（前后端的 `CLOCKLESS` 集合要同步修改）。
- **事件总线的监听者**（录制器、展示控制）在分发时同步调用，不能在回调里直接发布事件；需要发布时用 `loop.call_soon`（见 `demo.py`）。
- **观众可见的文案**放在 `web/src/copy.ts`，包括数据到日文的对照表。recommender 修改 `retrieval.py` / `reranker.py` 中的 `why` 句子时，要同步更新 `copy.ts` 的 `WHY_BASE` / `WHY_SUFFIX`（[ADR 0005](docs/decisions/0005-recommendation-provenance.md)）。
- **mimamori 的契约**：`GET /decision/latest` 的响应以 `music_decision_response.schema.json` 为准，现在有契约测试（`mimamori/test/test_contract_schemas.py`）防止再次与模型不一致。
- **录制文件含个人数据的风险**：录制时替换标识，但曲目和测量值是真实的。`scenarios/recorded/` 已加入 `.gitignore`；入库只能经 `promote_recording.py` 并人工审阅。
- 新的设计决策复制 `docs/decisions/0000-template.md` 写 ADR。

## 8. 仓库状态

- main 与 origin/main 一致，工作区干净。
- 本地分支 `claude/sad-sammet-5d5ec4` 已合入 main，可以删除。

## 9. 文档索引

| 想了解 | 文档 |
|---|---|
| 要做什么、给谁用、待确认事项 | [01 需求](docs/01-requirements.md) |
| 组件、端口、事件模型、录制与待机循环 | [02 架构](docs/02-architecture.md) |
| 每个画面显示什么 | [03 画面规格](docs/03-screens.md) |
| 剧本、场景格式、录制、兜底、现场检查清单 | [04 展会模式](docs/04-demo-mode.md) |
| 各阶段完成标准与验证记录 | [05 路线图](docs/05-roadmap.md) |
| 设计决策 | [decisions/](docs/decisions/)（ADR 0001–0006） |
| BFF 的设置、目录、模拟上游、录制入库 | [server/README.md](server/README.md) |
| 前端结构 | [web/README.md](web/README.md) |
| 场景文件 | [scenarios/README.md](scenarios/README.md) |
