# EOS Music PoC 推荐模块重做对接说明（面向新团队）

更新日期：2026-06-08  
适用对象：未参与 `TAN_mimamori` 现有开发、需要重做推荐模块的团队

## 1. 这份文档解决什么问题

你们只需要实现一个“外部推荐服务（recommender service）”，让当前 `backend` 可以直接调用。  
`backend` 已固定，推荐模块重做时必须兼容本文定义的 HTTP 接口与字段约束。

当前 `backend` 把推荐模块当作外部依赖，基地址由 `RECOMMENDER_BASE_URL` 配置，默认：

```text
http://127.0.0.1:8090
```

## 2. 架构边界（必须先统一）

- 你们实现：`/v1/recommendations/*` 与 `/v1/spotify/*` 接口（本文 4 个接口）
- 现有 backend 负责：驾驶舱请求接入、规则判断、播放执行、观测回流
- 不在本次范围：把推荐核心重新塞回 `backend` 仓库

## 3. 必须实现的 4 个接口

## 3.1 `POST /v1/recommendations/decide`

用途：根据驾驶上下文，返回候选歌曲和推荐结果。

### 请求体（字段与约束）

```json
{
  "request_id": "ctx-20260608-0001",
  "context_id": "ctx-20260608-0001",
  "driver_id": "driver_001",
  "target_effect": "calm_down",
  "event_type": "stress_high",
  "safety_context": {
    "unsafe_scene": false,
    "avoid_high_arousal": true,
    "autoplay_allowed": true
  },
  "music_preferences": {
    "preferred_genres": ["jazz", "lofi"],
    "disliked_genres": ["hard_metal"],
    "familiar_artists": ["artist_a"]
  },
  "state_summary": {
    "emotion_label": "anxious",
    "emotion_score": 0.72,
    "fatigue_score": 0.31,
    "stress_score": 0.68,
    "heart_rate_bpm": 92
  },
  "driving_summary": {
    "road_type": "highway",
    "traffic_density": "moderate",
    "speed_kmh": 96,
    "continuous_drive_min": 85,
    "weather": "light_rain",
    "cabin_mode": "normal",
    "local_time": "19:20"
  },
  "candidate_policy": {
    "limit": 3,
    "allowed_sources": ["item_cf", "cf_seed_fallback", "spotify_search_fallback"]
  }
}
```

关键枚举与范围：

- `target_effect`: `calm_down | refresh_up`
- `emotion_label`: `calm | anxious | drowsy | irritated`
- `road_type`: `highway | urban | local`
- `traffic_density`: `low | moderate | high`
- `weather`: `clear | rain | light_rain | snow`
- `cabin_mode`: `normal | quiet | focus`
- `heart_rate_bpm`: 30~220
- `emotion_score/fatigue_score/stress_score`: 0~1
- `speed_kmh`: 0~240
- `continuous_drive_min`: 0~1440
- `candidate_policy.limit`: 1~20（backend 当前固定传 3）

### 响应体（字段与约束）

```json
{
  "request_id": "ctx-20260608-0001",
  "recommendation_id": "rec-ctx-20260608-0001",
  "candidate_source": "item_cf",
  "degraded": false,
  "confidence": 0.82,
  "recommendations": [
    {
      "track_id": "spotify:track:001",
      "title": "Evening Drive",
      "artist": "artist_a",
      "album": "PoC Mock",
      "image_url": "https://example.com/cover.jpg",
      "external_url": "https://open.spotify.com/track/xxx",
      "score": 0.91,
      "score_detail": {
        "effect_fit": 0.9,
        "profile_fit": 0.8
      },
      "why": "low tempo and familiar style match calm_down target"
    }
  ],
  "trace": {
    "model_version": "v2.0.0",
    "strategy": "hybrid",
    "fallback_reason": null,
    "tool_calls": []
  }
}
```

关键约束：

- `candidate_source` 建议使用稳定字符串标识来源（例如 `item_cf`、`cf_seed_fallback`）
- 当前 backend 已做前向兼容：即使出现新值（如 `graph_rag_v2`）也不会因为枚举不匹配而解析失败
- 建议避免空字符串；若返回空/非法类型，backend 会按 `"none"` 处理
- `confidence` 范围：0~1
- 每个 `recommendations[*].score` 范围：0~1
- `score_detail` 类型是 `dict[str, float]`
- `track_id` 建议返回 Spotify Track URI（如 `spotify:track:...`）

### backend 对该响应的依赖方式（非常重要）

- `recommendations[0]` 会被视为首选曲目
- 若 `recommendations` 为空，backend 会把决策标记为 `degraded=true` 并不给自动播放动作
- `trace.strategy` 与 `candidate_source` 会被写入 backend trace 和数据库
- backend 会将 `candidate_source` 规范化后用于内部 trace 标签（小写、非法字符转 `_`）

如果这个接口异常（超时/5xx/非预期结构），`/poc/music/decision` 会失败。

## 3.2 `POST /v1/recommendations/feedback`

用途：接收播放后反馈，用于在线更新推荐策略。

### 请求体

```json
{
  "recommendation_id": "rec-ctx-20260608-0001",
  "context_id": "ctx-20260608-0001",
  "driver_id": "driver_001",
  "track_id": "spotify:track:001",
  "user_action": "accept",
  "observe_at_sec": 30,
  "state_delta": {
    "heart_rate_bpm_delta": -3,
    "stress_score_delta": -0.1,
    "emotion_score_delta": 0.05
  },
  "playback_snapshot": {
    "is_playing": true,
    "track_id": "spotify:track:001",
    "position_ms": 30000
  },
  "created_at_utc": "2026-06-08T03:00:00Z"
}
```

关键约束：

- `user_action`: `accept | skip | manual_change`
- `observe_at_sec`: `30 | 120`
- `heart_rate_bpm_delta`: -120~120
- `stress_score_delta/emotion_score_delta`: -1~1

### 响应体

```json
{
  "context_id": "ctx-20260608-0001",
  "result": "accepted",
  "mapped_action": "LIKE"
}
```

关键约束：

- `result`: `accepted | duplicate | rejected`
- `mapped_action`: `LIKE | DISLIKE | SKIP`

说明：

- backend 仅在“有 track_id 且能识别 driver_id”时才会调用此接口
- backend 目前主要记录该返回结果日志，不要求复杂返回字段

## 3.3 `GET /v1/spotify/player-token`

用途：给 backend/player test 页提供 Web Playback Token。

请求参数：

- `driver_id`（query，backend 总会传；未传时用默认 `driver_001`）

响应示例（有 token）：

```json
{
  "available": true,
  "access_token": "BQD....",
  "token_type": "Bearer",
  "scope": "streaming user-modify-playback-state",
  "expires_in": 1800,
  "source": "oauth"
}
```

响应示例（无 token）：

```json
{
  "available": false,
  "access_token": null,
  "token_type": null,
  "scope": null,
  "expires_in": null,
  "source": "none"
}
```

`source` 只能是：`oauth | static_env | none`。  
`available=true` 时建议返回有效 `access_token`。

## 3.4 `GET /v1/spotify/login`

用途：承接 backend 的登录跳转。

请求参数（query）：

- `driver_id`
- `return_url`

行为要求：

- 返回 302 跳转到你们实现的 Spotify OAuth 流程
- OAuth 完成后应回跳到 `return_url`

## 4. backend 到 recommender 的字段映射（重建时最有用）

`/poc/music/decision` 进入 backend 后，关键映射如下：

- `context_id -> request_id/context_id`
- `user_profile.driver_id -> driver_id`
- `RuleEngine 产出的 target_effect -> target_effect`
- `event_type -> event_type`
- `policy_constraints + unsafe_scene -> safety_context`
- `user_profile.music_preferences -> music_preferences`
- `current_state -> state_summary`
- `driving_context + environment -> driving_summary`
- `candidate_policy.limit` 当前固定传 `3`
- `candidate_policy.allowed_sources` 当前由 backend 发送已知集合（`item_cf | cf_seed_fallback | spotify_search_fallback`）

## 5. 时延与稳定性要求（按当前 backend 配置）

- backend 调 recommender 的超时：`RECOMMENDER_TIMEOUT_MS`，默认 3000ms
- 无内建重试，建议你们服务自己保证可用性
- `decide` 接口失败会直接影响主流程
- `player-token` 失败时 backend 会尝试本地 fallback（若无 fallback token 最终返回 404）

## 6. 新团队最低交付标准（建议按此验收）

1. `POST /v1/recommendations/decide` 能稳定返回合法 JSON，字段/枚举/数值范围完全匹配
2. `recommendations` 至少支持空列表和非空列表两种分支
3. `POST /v1/recommendations/feedback` 能正确回包 `result` 与 `mapped_action`
4. `GET /v1/spotify/player-token` 能返回可播放 token（或明确 unavailable）
5. `GET /v1/spotify/login` 支持 `driver_id + return_url` 的完整跳转

## 7. 不要做的事情（避免返工）

- 不要修改 backend 已有接口定义来迁就 recommender
- 不要引入旧版“sync/rebuild”管理接口作为 backend 依赖
- 不要返回超出枚举范围的字符串（Pydantic 会直接判失败）

## 8. 联调建议顺序（最快跑通）

1. 先打通 `decide` 最小假数据返回（1 首歌）
2. 再接 `player-token/login`，确保 test page 可以登录+拿 token
3. 最后接 `feedback`，完成闭环
