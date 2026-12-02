# 04 展会模式

- **确认日**：2026-12-02
- **状态**：初稿。剧本时长以 2 分钟为暂定目标（[01 需求 Q-7](01-requirements.md#6-待确认事项)）。

## 1. 基本思路

展会模式 = 车载屏 + 讲解屏 + 操作员控制台 + 回放。核心矛盾是：

- 系统的卖点是“播放后测量效果、没达到目标就换歌”的闭环；
- 但 mimamori 的介入首次评估在播放 90 秒后，评估间隔 30 秒，连续 2 次确认，最多 3 次尝试，总预算 900 秒。实时演示中闭环要几分钟才能走完，观众等不了。

处理原则：**感知、判断、推荐、播放用实时演示；完整的验证闭环用录制的真实过程倍速回放，并在画面上明确标出。** 不为展会缩短 mimamori 的评估参数——过去验收中用过的缩短参数不能当作部署设置（见 `mimamori/docs/specifications/current_implementation_jp.md` §6），而且缩短后的行为和真实系统不同。

## 2. 剧本

### 2.1 剧本 A：观众体验（有座舱或座位、传感器可用）

| 时间 | 阶段 | 车载屏 | 讲解屏 | 讲解员操作 |
|---|---|---|---|---|
| 0:00 | 感知 | 光球随观众状态变化 | ① 感知亮起，AU / RRI / Fusion 实时变化 | 请观众坐下，看向前方 |
| 0:20 | 判断 | 模式切换为リラックス或リフレッシュ | ② 判断：显示命中的规则和目标 | 若系统未自然触发，按预设按钮触发 |
| 0:30 | 推荐 | 下一首列表出现 | ③ 推荐：候选曲和理由 | — |
| 0:40 | 播放 | 开始播放，显示选曲理由 | ④ 播放亮起，当前曲目高亮 | 请观众点“心地よい / 別の曲へ”试试 |
| 1:00 | 验证（回放） | 跟随回放 | ⑤ 验证：曲线、目标区间、切歌、达成 | 切到回放：“実際の効果の確認には数分かかるため、記録した例を早送りでご覧いただきます” |
| 1:50 | 结束 | 显示达成或结束说明 | 闭环总结 | 重置，回到待机循环 |

1:00 的切换是“实时 → 回放”的来源切换，徽章从 `LIVE` 变为 `REPLAY ×4`。

### 2.2 剧本 B：全回放（无传感器、无网络或人多时）

完整回放一个录制场景，覆盖五个阶段，倍速后约 2 分钟。讲解员可以随时暂停讲解。待机循环使用同一类场景。

### 2.3 场景库（首批）

> M1 已提交两个手工编写的场景，用于开发和检查画面：`composed_calm_down_switch_then_success`（对应下表第 2 行）与 `composed_refresh_up_first_track_success`（对应第 3 行）。它们由 `UI/server/tools/compose_demo_scenarios.py` 生成，数值不是实测，画面上标为“シミュレーション”。下表的场景仍需用真实运行录制。

| 场景 ID（暂定） | 内容 | 用途 |
|---|---|---|
| `calm_down_first_track_success` | 紧张度高 → リラックス → 第一首曲目进入目标区间 | 最简单的成功例 |
| `calm_down_switch_then_success` | 第一首没有改善 → 换歌 → 第二首达成 | 展示闭环和“再介入”，主推 |
| `refresh_up_success` | 疲劳 → リフレッシュ → 达成 | 展示另一种模式 |
| `unsafe_scene_recommend_only` | 危险场景，只推荐不自动播放 | 展示安全策略 |

每个场景都应由真实运行录制（试验车、驾驶模拟器或实验室），见 §4。在录到真实数据之前，可以先手工编写场景用于开发，但这类场景必须标为 `composed`，不能在展会上当作真实记录展示。

## 3. 场景文件格式

场景文件是 JSON Lines（`.jsonl`），第一行是头部，其余每行是一个按时间排序的条目。

```jsonl
{"kind":"header","format":"tan-ui-scenario/v1","id":"calm_down_switch_then_success","title":"リラックス：曲を切り替えて目標へ","origin":"recorded","recorded_at":"2026-12-10T05:12:00Z","duration_ms":612000,"default_speed":4.0,"notes":"驾驶模拟器，实验室录制"}
{"kind":"marker","t_ms":0,"stage":"sensing","caption":"表情と心拍から緊張度を推定しています"}
{"kind":"event","t_ms":1000,"type":"tension.snapshot","data":{"measurement_status":"valid","au_level":4,"rri_level":3,"fusion_level":4,"confidence":0.9}}
{"kind":"marker","t_ms":15000,"stage":"deciding"}
{"kind":"event","t_ms":15200,"type":"decision.created","data":{"context_id":"ctx-demo-001","target_effect":"calm_down","reason":["..."],"recommendations":[]}}
{"kind":"event","t_ms":20000,"type":"playback.state","data":{"track_id":"...","title":"...","artist":"...","is_playing":true,"position_ms":0,"duration_ms":245000}}
```

| 条目 | 字段 | 说明 |
|---|---|---|
| `header` | `format` | 固定为 `tan-ui-scenario/v1`，格式变化时升版本 |
| | `origin` | `recorded`（真实录制）或 `composed`（手工编写）。`composed` 的场景在画面上额外显示“シミュレーション” |
| | `duration_ms`、`default_speed` | 原始时长和默认倍速 |
| | `audio`（可选） | 曲目 ID 到本地音源文件的映射，用于不连 Spotify 的回放 |
| `marker` | `stage`、`caption`（可选） | 产生 `demo.stage` 事件；`caption` 显示在讲解屏流程条下方的字幕行 |
| `event` | `type`、`data` | 与 [02 架构 §3](02-architecture.md#3-事件模型) 的事件相同，只去掉信封中的 `ts` 和 `source` |

回放器按 `t_ms / speed` 的节奏发出事件。倍速只压缩时间，不改变任何数值。

## 4. 录制

- 操作员控制台“展示モード”面板的“録画を始める”把实时事件写入 `UI/scenarios/recorded/rec_YYYYMMDD_HHMMSS.jsonl`（M4，实现见 [02 架构 §7](02-architecture.md#7-录制与待机循环m4)）。录制中所有画面显示“録画中”。
- **默认关闭。** 每次启动都不在录制状态。展会上录制观众的生体数据需要事先取得同意；没有同意流程之前，展会上不录制观众，只录制工作人员或实验室数据。`start.ps1` 的 `Exhibit` 和 `Replay` 模式默认禁止录制（`UI_RECORDING_ALLOWED=false`），需要录制工作人员时加 `-AllowRecording`。
- 录制内容不含人脸图像和视频。`driver_id`、`context_id`、`intervention_id`、TAN_tension 的 `session_id` 在写入时就替换为演示用的值。曲名、艺人、专辑封面链接会原样记录。
- 一次录制最长 30 分钟，切换来源时自动停止。
- 入库前人工审阅，用 `server/tools/promote_recording.py` 截取片段：

  ```powershell
  cd UI\server
  uv run python tools/promote_recording.py rec_20261210_051200 --id calm_down_switch_then_success --title "リラックス：曲を切り替えて目標へ" --from 12s --to 10m40s
  ```

  工具把截取起点之前的状态补在开头（让片段能独立回放），时间从 0 开始，去掉专辑封面链接（离线时无法显示，公开展示的权利也未确认；需要时加 `--keep-images`），写入 `UI/scenarios/<id>.jsonl`，并列出画面上会出现的曲目。然后在操作员控制台按默认倍速看一遍，必要时给 `marker` 补 `caption`（没有 `caption` 时讲解屏显示各阶段的固定说明），确认曲目信息可以公开显示、被录制的人同意展示，再提交。

## 5. 兜底

| 故障 | 现象 | 处理 |
|---|---|---|
| TAN_tension 不可用或测量状态长时间不是 `valid` | 光球灰色 | 改用剧本 B |
| recommender 不可用 | 推荐降级，`degraded: true` | 车载屏正常显示降级说明；需要完整演示时改用剧本 B |
| Spotify 令牌失效或网络断开 | 无法播放 | 操作员控制台刷新令牌；无法恢复时改用剧本 B（本地音源或静音） |
| mimamori 不可用 | 无法触发场景 | 改用剧本 B |
| BFF 不可用 | 画面停止更新，前端显示“再接続中” | 用 `start.ps1` 启动时，BFF 退出后 3 秒自动重启，前端自动重连；日志在 `UI/logs/` |

切换到剧本 B 只需要在操作员控制台选“回放”或“今すぐ待機ループ”，不需要重启任何服务。

## 6. 现场检查清单

启动：

```powershell
cd UI
.\start.ps1 -Mode Exhibit -ExplainerPosition 1920,0
```

`-Mode Replay` 只用回放（无传感器、无网络）；`-Mode Daily` 日常使用（无待机循环、允许录制）。`-CockpitPosition` / `-ExplainerPosition` 是两个 kiosk 窗口左上角的屏幕坐标，第二块屏幕在右侧时一般为第一块屏幕的宽度。关闭时在脚本窗口按 Ctrl+C（同时停止 BFF），kiosk 窗口用 Alt+F4。

首次在现场电脑上使用时（需要网络）：在 `UI/server` 运行 `uv sync`，在 `UI/web` 运行 `npm ci` 和 `npm run build`。之后启动脚本不访问网络。

开展前：

- [ ] 各服务状态灯全绿（或确认今天只用回放）
- [ ] Spotify 令牌有效，播放设备是车载屏所在的浏览器
- [ ] 车载屏、讲解屏分别以 kiosk 模式打开，分辨率和缩放正确
- [ ] 音量和音频输出设备正确
- [ ] 场景库文件齐全，每个场景从头到尾回放过一次
- [ ] 录制处于关闭状态（操作员控制台显示“この環境では録画が無効になっています”或“録画していません”）
- [ ] 待机循环已开启，“今すぐ待機ループ”能进入、点“ライブ”能退出
- [ ] 坐进座舱 5 秒后待机循环自动退出（使用传感器时）

收展后：

- [ ] 确认 `UI/scenarios/recorded/` 中没有未经同意的观众数据
- [ ] 记录当天的故障和处理，补到本文 §5
