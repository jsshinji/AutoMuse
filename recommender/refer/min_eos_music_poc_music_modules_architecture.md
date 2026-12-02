# EOS Music PoC
# 音乐查询・推荐・播放控制模组 初步架构说明（Step-by-Step）

## 0. 文档目标

本说明基于 `min_eos_music_poc_schema.md`，聚焦先行开发的三块模组：

- 音乐查询（Spotify API）
- 音乐推荐决策（LLM Agent + Rule）
- 播放控制（Play / Pause / Switch）

目标是在 PoC 阶段先打通“事件触发 -> 上下文生成 -> LLM 调用工具 -> 播放执行 -> 结果观测”的闭环。

---

## Step 1. 初版总体架构（先跑通）

### 1.1 模组边界

1. `Event Trigger`
   - 接收触发事件（疲劳升高、紧张升高、长时驾驶、用户手动请求）。
2. `Context Builder`
   - 聚合静态信息（user_profile）与动态信息（current_state / driving_context / environment）。
3. `Policy/Rule Evaluator`
   - 先做硬约束过滤（驾驶安全、天气、道路场景）。
4. `LLM Agent Orchestrator`
   - 负责与 LLM 交互，并受控调用 Spotify 工具接口。
5. `Spotify Gateway`
   - 对 Spotify Web API 做统一封装（search/recommendation/playback）。
6. `Playback Controller`
   - 向车机/HMI执行播放、暂停、切歌、音量策略。
7. `Observation Logger`
   - 记录推荐前后状态与用户行为，用于 PoC 评估。

### 1.2 逻辑图（Mermaid）

```mermaid
flowchart LR
    A[Event Trigger] --> B[Context Builder]
    B --> C[Policy Rule Evaluator]
    C --> D[LLM Agent Orchestrator]
    D --> E[Spotify Gateway]
    E --> D
    D --> F[Playback Controller]
    F --> G[HMI Player]
    G --> H[Observation Logger]
    B --> H
```

---

## Step 2. 事件驱动流程细化（触发到执行）

### 2.1 触发事件定义（PoC最小集）

- `stress_high`: `stress.score >= 0.6`
- `fatigue_high`: `fatigue.score >= 0.6`
- `continuous_drive_long`: `continuous_drive_min >= 90`
- `manual_request`: 用户主动请求“放轻松/提神”音乐
- `unsafe_scene`: 高速 + 非晴天 + 高交通密度（触发保守策略）

### 2.2 时序流程（单次请求）

1. Event Trigger 产生 `event_id`
2. Context Builder 生成 `MinimalContext`（沿用 schema）
3. Policy/Rule Evaluator 计算：
   - `target_effect` 候选（`calm_down` / `refresh_up`）
   - 安全约束（禁高刺激、是否允许自动播放）
4. LLM Agent Orchestrator 读取上下文与约束
5. LLM 通过工具调用 `Spotify Gateway` 查询候选曲目
6. Orchestrator 汇总“规则结果 + LLM解释 + 曲目候选”
7. Playback Controller 执行 `play` / `pause` / `switch`
8. Observation Logger 在 T+30s / T+120s 记录变化

---

## Step 3. 模组接口细化（可直接拆任务）

### 3.1 Event Trigger -> Context Builder

```json
{
  "event_id": "evt-20260422-001",
  "event_type": "stress_high",
  "event_time_utc": "2026-04-22T07:10:00Z",
  "driver_id": "driver_001"
}
```

### 3.2 Context Builder -> LLM Agent Orchestrator

- 输入：`min_eos_music_poc_schema.md` 的输入结构（`intent=music_mood_regulation`）
- 输出补充字段（建议）：
  - `event_type`
  - `policy_constraints`
  - `execution_mode`（`autoplay` / `recommend_only`）

### 3.3 LLM Agent Orchestrator -> Spotify Gateway（工具接口）

1. `search_tracks`
   - 入参：`genre_bias`, `tempo_bpm_range`, `avoid`, `market`, `limit`
2. `get_recommendations`
   - 入参：`seed_genres`, `seed_artists`, `target_energy`, `target_valence`, `target_tempo`
3. `start_playback`
   - 入参：`device_id`, `track_uri` 或 `playlist_uri`
4. `pause_playback`
   - 入参：`device_id`
5. `switch_track`
   - 入参：`device_id`, `track_uri`

### 3.4 Orchestrator -> Playback Controller

```json
{
  "context_id": "ctx-20260422-001",
  "decision": {
    "target_effect": "calm_down",
    "confidence": 0.82
  },
  "music_strategy": {
    "tempo_bpm_range": [60, 85],
    "energy_level": "low",
    "valence": "positive"
  },
  "recommendations": [
    {
      "track_id": "spotify:track:xxx",
      "title": "track title",
      "artist": "artist name",
      "why": "reason text"
    }
  ],
  "playback_action": {
    "action": "play",
    "autoplay": true
  }
}
```

---

## Step 4. 决策分层细化（避免LLM越权）

### 4.1 分层原则

- Rule 层负责“安全底线与硬约束”
- LLM 层负责“候选探索、解释、排序”
- Execution 层负责“最终执行与幂等控制”

### 4.2 推荐决策优先级

1. 安全约束优先（道路/天气/驾驶负荷）
2. 用户禁忌优先（`disliked_genres` 必排除）
3. 场景目标匹配（`calm_down` vs `refresh_up`）
4. 熟悉偏好匹配（`familiar_artists` / `preferred_genres`）

### 4.3 自动播放保护策略（PoC版）

- 当 `unsafe_scene=true` 且当前已有播放时：仅允许“低刺激切歌”，禁止突发大音量/高能量曲
- 当 `confidence < 0.55`：降级为 `recommend_only`（不自动播放）
- 当 Spotify 接口失败：保持当前播放状态，不做强制切换

---

## Step 5. 状态机与失败处理细化（工程可落地）

### 5.1 播放状态机（最小）

`IDLE -> RECOMMENDING -> PLAYING -> OBSERVING`

异常分支：

- `RECOMMENDING -> DEGRADED`（LLM/Spotify失败）
- `PLAYING -> PAUSED_BY_POLICY`（场景变危险）

### 5.2 幂等与防抖

- 同一 `event_type` 在 60 秒内只处理一次（防抖）
- 用 `context_id + playback_action` 做幂等键，防止重复执行播放命令

### 5.3 失败降级策略

1. LLM不可用：回退到 Rule-based 固定 playlist
2. Spotify查询失败：回退本地缓存推荐池
3. 播放控制失败：回退 `ui_action.message` 提示手动操作

---

## Step 6. 日志与评估细化（PoC闭环）

### 6.1 关键日志字段

- 请求侧：`event_id`, `context_id`, `event_type`, `target_effect`
- 决策侧：`confidence`, `reason`, `selected_track_id`
- 执行侧：`action`, `result`, `latency_ms`
- 观测侧：`hr_change_30s`, `stress_change_120s`, `skip_or_accept`

### 6.2 最小评估指标

- 推荐受容率（accept / total）
- 有效调节率（目标方向变化的占比）
- 平均决策时延（事件触发到播放动作）

---

## Step 7. 建议的开发顺序（两周内）

1. 第1阶段：先实现 `Event Trigger + Context Builder + Rule Evaluator`
2. 第2阶段：实现 `Spotify Gateway`（mock 优先，再接真实 API）
3. 第3阶段：接入 `LLM Agent Orchestrator`（工具调用受控）
4. 第4阶段：接 `Playback Controller + Logger`，跑端到端
5. 第5阶段：基于日志调阈值与策略

---

## Step 8. 当前版本的边界与下一步

### 当前版本（v0.1）边界

- 单驾驶员、单设备、单会话
- 不处理长期个性化学习
- 不处理复杂权限和跨域数据治理

### 下一步（v0.2）建议

- 增加 `recommend_only` 与 `autoplay` 的动态切换策略
- 增加“黑名单曲风 + 高速场景白名单”双重过滤
- 引入 `A/B` 策略实验字段，便于比较推荐策略收益

---

## Step 9. API Contract 细化（Draft v0.1）

### 9.1 `POST /poc/music/decision`

用途：接收事件与上下文，返回推荐决策与播放动作（不直接执行）。

请求体：

- 基于 `MinimalContext`（来自 `min_eos_music_poc_schema.md`）
- 增加：
  - `event_type`
  - `policy_constraints`
  - `execution_mode`

响应体：

- `decision`
- `music_strategy`
- `recommendations`
- `playback_action`
- `trace`（可选，含 rule_hit 与 tool_call 摘要）

错误码建议：

- `400`: 字段缺失或枚举非法
- `409`: 同一幂等键重复请求
- `422`: 规则冲突（如 autoplay 与安全约束冲突）
- `503`: LLM/Spotify依赖不可用（已回退时可返回 `200 + degraded=true`）

### 9.2 `POST /poc/music/playback/execute`

用途：执行播放控制动作，单独隔离执行面。

请求体：

- `context_id`
- `device_id`
- `action` (`play` / `pause` / `switch`)
- `track_id`（`pause` 可为空）

响应体：

- `result` (`ok` / `failed` / `skipped_by_policy`)
- `provider_status`
- `latency_ms`

### 9.3 `POST /poc/music/observation/ingest`

用途：写入推荐后观测数据。

请求体：

- `context_id`
- `observe_at_sec`（30/120）
- `current_state_delta`（心拍、stress、emotion变化）
- `user_action`（accept/skip/manual_change）

---

## Step 10. JSON Schema 草案（关键字段）

### 10.1 Decision Request（节选）

```json
{
  "$schema": "https://json-schema.org/draft/2020-12/schema",
  "type": "object",
  "required": [
    "context_id",
    "timestamp_utc",
    "intent",
    "event_type",
    "user_profile",
    "current_state",
    "driving_context",
    "environment"
  ],
  "properties": {
    "intent": {
      "const": "music_mood_regulation"
    },
    "event_type": {
      "type": "string",
      "enum": [
        "stress_high",
        "fatigue_high",
        "continuous_drive_long",
        "manual_request",
        "unsafe_scene"
      ]
    },
    "execution_mode": {
      "type": "string",
      "enum": ["autoplay", "recommend_only"],
      "default": "autoplay"
    },
    "policy_constraints": {
      "type": "object",
      "properties": {
        "avoid_high_arousal": {"type": "boolean"},
        "autoplay_allowed": {"type": "boolean"}
      },
      "additionalProperties": false
    }
  },
  "additionalProperties": true
}
```

### 10.2 Decision Response（节选）

```json
{
  "type": "object",
  "required": [
    "context_id",
    "decision",
    "music_strategy",
    "recommendations",
    "playback_action"
  ],
  "properties": {
    "decision": {
      "type": "object",
      "required": ["target_effect", "confidence"],
      "properties": {
        "target_effect": {"type": "string", "enum": ["calm_down", "refresh_up"]},
        "confidence": {"type": "number", "minimum": 0, "maximum": 1}
      }
    },
    "playback_action": {
      "type": "object",
      "required": ["action", "autoplay"],
      "properties": {
        "action": {"type": "string", "enum": ["play", "pause", "switch", "none"]},
        "autoplay": {"type": "boolean"}
      }
    },
    "degraded": {"type": "boolean"}
  },
  "additionalProperties": true
}
```

---

## Step 11. LLM Agent 工具调用约束（必需）

### 11.1 Tool 白名单

- `spotify.search_tracks`
- `spotify.get_recommendations`
- `spotify.get_track_features`

不允许 LLM 直接调用：

- `start_playback`
- `pause_playback`
- `switch_track`

说明：播放类动作必须由 `Playback Controller` 二次确认后执行，避免 LLM 直接越权控制车内行为。

### 11.2 Tool 调用预算（PoC）

- 每次决策最多 3 次工具调用
- 单次调用超时 1200ms
- 总预算 3000ms，超时即降级

### 11.3 Prompt Contract（系统提示关键约束）

- 始终先检查 `policy_constraints`
- 不推荐 `disliked_genres`
- `unsafe_scene=true` 时避免高刺激音乐
- 输出必须满足响应 JSON 结构
- 当证据不足时输出 `degraded=true` + `recommend_only`

---

## Step 12. 状态机事件表与测试矩阵

### 12.1 状态机事件表（最小）

| 当前状态 | 事件 | 条件 | 动作 | 下一状态 |
|---|---|---|---|---|
| `IDLE` | `stress_high` | `autoplay_allowed=true` | `decision + play` | `PLAYING` |
| `IDLE` | `fatigue_high` | `autoplay_allowed=false` | `decision + recommend_only` | `RECOMMENDING` |
| `PLAYING` | `unsafe_scene` | always | `switch_to_low_arousal or pause` | `PAUSED_BY_POLICY` |
| `RECOMMENDING` | `user_accept` | track selected | `play` | `PLAYING` |
| `ANY` | `dependency_failure` | timeout/error | `degraded fallback` | `DEGRADED` |

### 12.2 测试用例矩阵（PoC首批）

1. 高压力场景触发 `calm_down`，并过滤 `disliked_genres`
2. 高疲劳场景触发 `refresh_up`，且不选择过刺激曲目
3. 高速 + 雨天时，`autoplay` 自动降级或低刺激切歌
4. Spotify 查询失败时，系统走本地缓存并返回 `degraded=true`
5. 同一事件 60 秒内重复触发，只执行一次播放动作
6. 播放执行失败时，返回 `recommend_only` 和HMI提示

### 12.3 验收标准（v0.1）

- 功能闭环通过率 >= 95%
- 端到端决策时延 P95 <= 3.5s
- 幂等冲突下无重复播放副作用
- 日志字段完整率 >= 99%

---

## Step 13. 已落地契约文件（v0.1）

- `docs/contracts/music_decision_request.schema.json`
- `docs/contracts/music_decision_response.schema.json`
- `docs/contracts/README.md`

说明：

- 以上 schema 可直接用于后端入参/出参校验中间件。
- 当前版本固定 `intent=music_mood_regulation`，并限制关键枚举，优先保证 PoC 稳定。

---
创建日期: 2026-04-22  
关联文档: `docs/min_eos_music_poc_schema.md`
