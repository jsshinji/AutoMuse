# TAN_mimamori 测试执行报告（Test Report）

- 报告对象：`TAN_mimamori/backend`（编排服务）
- 测试套件位置：`test/`
- 执行日期：2026-06-16
- 结果摘要：**77 passed, 0 failed, 0 skipped（1 warning）**

---

## 1. 执行环境

由于工作目录默认 Python 未安装项目依赖，验证时创建了临时虚拟环境并安装最小依赖集（验证后已删除）。

| 项 | 内容 |
|----|------|
| Python | 3.13（CPython） |
| 测试框架 | pytest + pytest-asyncio（`asyncio_mode = auto`） |
| 安装的最小依赖 | `fastapi pydantic pydantic-settings sqlalchemy httpx pytest pytest-asyncio jsonschema` |
| 外部依赖 | 全部 mock / 走 mock 经路（无真实 DB / Spotify / recommender / OpenAI 调用） |

复现命令：

```powershell
cd backend
pip install -e ".[dev]"
pip install jsonschema
cd ..
pytest test/
```

---

## 2. 执行结果总览

```
........................................................................ [ 93%]
.....                                                                    [100%]
77 passed, 1 warning in 11.48s
```

- 警告内容：`StarletteDeprecationWarning: Using httpx with starlette.testclient is deprecated`。
  - 来源：FastAPI `TestClient` 内部，与本测试代码无关，不影响结果。

---

## 3. 用例清单与结果

| 文件 | 计划编号 | 用例数 | 结果 | 覆盖点 |
|------|---------|-------|------|--------|
| `test_rule_engine.py` | A-U-01 | 14 | ✅ | target_effect 分支、stress 优先、阈值边界（0.59/0.60/0.61、89/90/91）、unsafe_scene 三条件 AND |
| `test_decision_service.py` | A-U-04 | 10 | ✅ | calm/refresh 策略、autoplay 真值表、unsafe 强制 recommend_only、空候选→degraded、trace、repo 失败吞掉 |
| `test_playback_service.py` | A-U-05 | 8 | ✅ | 幂等键生成/冲突、track_id 必填、策略 skip、pause/switch、provider 失败 |
| `test_observation_service.py` | A-U-06 | 3 | ✅ | best-effort 取入、时间戳保留 |
| `test_feedback_engine.py` | A-U-03 | 4 | ✅ | accept/skip/manual_change/未知动作映射 |
| `test_idempotency.py` | A-U-07 | 4 | ✅ | 首次取得/重复冲突/不同键/TTL 过期重取 |
| `test_normalize_candidate_source.py` | A-U-02 | 6 | ✅ | 已知值保留、小写化、合法标点保留、空白→none、全非法、截断 64 |
| `test_healthz.py` | A-I-01 | 1 | ✅ | `/healthz` 200 |
| `test_decision_api.py` | A-I-02 | 4 | ✅ | happy path、空候选 degraded、缺字段 400、枚举非法 400 |
| `test_playback_api.py` | A-I-03 | 5 | ✅ | mock 播放 ok、策略 skip、缺 track_id、幂等冲突、非法 action 400 |
| `test_observation_api.py` | A-I-04 | 4 | ✅ | accepted、120s 窗口、非法 observe_at_sec 400、非法 user_action 400 |
| `test_contract_schemas.py` | A-C-01 | 12 | ✅ | JSON Schema 校验（valid/invalid）+ Pydantic 与样例整合 |
| **合计** | | **77** | **✅ 全通过** | |

---

## 4. 用例明细

### 4.1 A-U-01 RuleEngine（`test_rule_engine.py`）
- `test_stress_at_threshold_yields_calm_down`
- `test_anxious_emotion_yields_calm_down_even_with_low_stress`
- `test_high_fatigue_yields_refresh_up`
- `test_long_continuous_drive_yields_refresh_up`
- `test_all_low_defaults_to_calm_down`
- `test_stress_takes_priority_over_fatigue`
- `test_stress_boundary[0.59/0.60/0.61]`（参数化 3 项）
- `test_continuous_drive_boundary[89/90/91]`（参数化 3 项）
- `test_unsafe_scene_requires_all_three_conditions`
- `test_clear_weather_is_not_unsafe`
- `test_non_highway_is_not_unsafe`
- `test_low_traffic_is_not_unsafe`

### 4.2 A-U-04 DecisionService（`test_decision_service.py`）
- `test_calm_down_strategy_shape`（tempo(60,85)/energy=low/avoid 含 high_arousal_edm + 保留 disliked）
- `test_refresh_up_strategy_shape`（tempo(90,115)/energy=medium）
- `test_autoplay_enabled_when_mode_and_policy_allow`
- `test_recommend_only_mode_disables_autoplay`
- `test_policy_disallow_disables_autoplay`
- `test_unsafe_scene_forces_recommend_only`（reasons 与 trace.rule_hits 校验）
- `test_empty_recommendations_marks_degraded`
- `test_confidence_and_candidate_source_propagate_to_trace`
- `test_recommender_called_with_rule_outputs`（透传 target_effect/driver_id/limit=3）
- `test_repo_save_failure_is_swallowed`

### 4.3 A-U-05 PlaybackService（`test_playback_service.py`）
- `test_play_happy_path`
- `test_default_idempotency_key_is_generated`（`ctx:action:track_id`）
- `test_duplicate_key_returns_conflict`
- `test_play_without_track_id_fails`
- `test_autoplay_blocked_by_policy`
- `test_pause_does_not_require_track_id`
- `test_switch_uses_switch_command`
- `test_provider_failure_returns_failed`

### 4.4 A-U-06 ObservationService（`test_observation_service.py`）
- `test_ingest_returns_accepted`
- `test_feedback_failure_is_swallowed`
- `test_supplied_timestamp_is_preserved`

### 4.5 A-U-03 / A-U-07 / A-U-02
- FeedbackEngine：accept→LIKE / skip→SKIP / manual_change→DISLIKE / 未知→SKIP
- Idempotency：首次成功 / 重复失败 / 不同键独立 / 过期可重取
- candidate_source 归一化：6 项边界

### 4.6 A-I 集成（TestClient）
- 决策 / 播放 / 观测 / 健康检查 4 个文件，覆盖 happy path 与校验错误（HTTP 400）。

### 4.7 A-C-01 契约（`test_contract_schemas.py`）
- 8 个 JSON Schema × 样例（含 1 个 invalid 反例）
- 4 个 Pydantic ↔ 样例整合校验

---

## 5. 执行中确认的实现事实

> 以下为运行测试时核对源码后确认的真实行为，已据此编写断言并回写到测试计划。

1. **校验错误返回 HTTP 400（`VALIDATION_ERROR`），非 422。**
   `app/api/errors.py` 将 `RequestValidationError` 统一映射为 400。
2. **仅当 recommender 返回空候选时 `degraded=True`。**
   `DecisionService.decide` 未捕获 recommender 异常；若 recommender 抛错会传播为 HTTP 500。
   规格中“依赖失败应降级返回”当前未实现（见测试计划 §13 差距项）。
3. **`PlaybackService` 使用模块级幂等存储（单例）。**
   故各用例使用唯一 `context_id` / `idempotency_key` 保持隔离。
4. **无 Spotify token 时 `SpotifyClient` 走 mock 播放经路**，集成测试无需真实凭据即可验证播放执行面。
5. **best-effort 持久化/反馈**：`DecisionService` 的 repo 保存与 `ObservationService` 的反馈写入失败均被吞掉，不影响主响应。

---

## 6. 未覆盖项（后续）

当前套件聚焦模块 A 的 P0/P1 单元、集成与契约。以下仍待补：

- L3 真实 PostgreSQL 持久化校验（snapshot/item/feedback 落库查询，A-I-06）。
- 播放器辅助接口的完整集成（login/callback/token/resolve/latest-recommendations，部分已在 `backend/app/tests/test_spotify_player.py` 覆盖）。
- 跨服务 E2E（L4）与非功能测试（L5）需联合 `TAN_recommender` 一并执行。
- 模块 B（`TAN_recommender`）测试尚未实现。

---

## 7. 附：警告原文

```
.venv_test\Lib\site-packages\fastapi\testclient.py:1: StarletteDeprecationWarning:
Using `httpx` with `starlette.testclient` is deprecated; install `httpx2` instead.
```
