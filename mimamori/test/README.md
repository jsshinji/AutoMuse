# TAN_mimamori 测试套件

针对 `mimamori/backend`（编排服务）的单元、集成与契约测试。
覆盖测试计划中的模块 A。

## 前置条件

安装 `backend` 依赖及测试依赖：

```powershell
cd backend
pip install -e ".[dev]"
pip install jsonschema   # 契约测试用（可选；未安装时相关用例自动跳过）
```

`conftest.py` 会把 `backend/` 加入 `sys.path`，因此测试可直接 `import app.*`
（无需连接外部服务或数据库）。

## 执行

在 `mimamori/` 目录（原仓库根目录）执行：

```powershell
pytest test/
```

`test/pytest.ini` 已设置 `asyncio_mode = auto`。同时每个 async 用例也加了显式的
`@pytest.mark.asyncio`，因此在其它配置下也能正常运行。

## 目录结构

| 文件 | 对应编号 | 内容 |
|------|---------|------|
| `test_rule_engine.py` | A-U-01 | RuleEngine 的 target_effect / unsafe_scene / 阈值边界 |
| `test_normalize_candidate_source.py` | A-U-02 | candidate_source 标签归一化 |
| `test_feedback_engine.py` | A-U-03 | accept/skip/manual_change 映射 |
| `test_feedback_engine_ingest.py` | A-U-03 | `ingest_feedback`：可选 `current_state_delta`（自动检测无传感器读数时本地存 `{}`、转发时 0 值填充）、`source` 透传 |
| `test_idempotency.py` | A-U-07 | 幂等存储的取得 / TTL |
| `test_decision_service.py` | A-U-04 | 决策装配（策略、autoplay 真值表、degraded、trace） |
| `test_playback_service.py` | A-U-05 | 播放执行（幂等、track_id 必填、策略、失败） |
| `test_observation_service.py` | A-U-06 | 观测取入（best-effort） |
| `test_tension_config.py` | A-U-08 | 张力驱动上下文配置：`fusion_to_stress` 映射完整性/单调性、迟滞（enter/exit）校验、`validate_send_ready` fail-closed、Bridge 设置默认值与环境变量 |
| `test_tension_client.py` | A-U-09 | `TensionClient`：`/api/v1/driver-state/latest` 与 `/health` 解析；超时 / 连接失败 / 非 200（不泄漏响应体）/ 非法 JSON / schema 不符统一包装为受控异常 |
| `test_music_decision_client.py` | A-U-10 | `MusicDecisionClient`：POST `/poc/music/decision` 的载荷与响应校验；超时 / 连接失败 / 非 200 / 非法响应 / `context_id` 不一致的受控错误 |
| `test_tension_bridge_policy.py` | A-U-11 | 可用性判定（`is_actionable`，含契约反例与本地 age 上限）、快照水位追踪（首帧基线 / 重复 / 乱序 / 新会话重置）、触发策略（连续确认、冷却、迟滞保持与恢复、升级、启动高压抑制） |
| `test_tension_decision_mapper.py` | A-U-12 | 张力快照 → `MusicDecisionRequest` 映射：可追溯的 `context_id`、stress 换算、缺映射 / naive UTC 时间报错、字段来源清单（不把 fallback 冒充张力数据） |
| `test_fusion_coverage_probe.py` | A-U-13 | Fusion 覆盖率探针（Phase 0，自改进 reranker，见 [`docs/design/self-improving-reranker/`](../docs/design/self-improving-reranker/)）：样本构造与 usable 判定、统计汇总（有效率 / 掉线段 / 重复序号 / 动态范围 / 轮询错误）、播放窗口可评分模拟、GO/NO_GO/MARGINAL 判定、录制回放与 CLI |
| `test_healthz.py` | A-I-01 | 健康检查 |
| `test_decision_api.py` | A-I-02 | `/poc/music/decision`（recommender 走 mock） |
| `test_playback_api.py` | A-I-03 | `/poc/music/playback/execute`（mock 播放经路） |
| `test_observation_api.py` | A-I-04 | `/poc/music/observation/ingest` |
| `test_tension_bridge.py` | A-I-05 | `tools/tension_bridge` CLI 与 `TensionBridgeRunner`：轮询循环容错、CLI 参数（`--once` / `--dry-run` / `--send` 互斥）、send 模式 fail-closed、dry-run 不计投递、成功仅投递一次、失败不做歧义重试、mock 传输端到端（sequence → `context_id`） |
| `test_contract_schemas.py` | A-C-01 | JSON Schema / Pydantic / 样例整合 |
| `test_tension_contract.py` | A-C-02 | 张力 v1 契约：vendored schema 自身合法（Draft 2020-12）、冻结样例 × JSON Schema / Pydantic 双向一致、非法 fusion level / 未知 schema_version / 额外字段 / 非 Z 时间戳等拒绝 |
| `test_migration_revisions.py` | — | Alembic revision ID 不超过 `alembic_version` 列的 32 字符（原 `backend/app/tests/`） |
| `test_mock_event_trigger_ui.py` | — | `tools/mock_event_trigger_ui` 的 CSV 解析、事件类型推断、决策请求构造、自动播放 HTML（原 `backend/app/tests/`） |
| `test_recommender_service_models.py` | — | recommender 响应中 `candidate_source` 的接受与归一化（原 `backend/app/tests/`） |
| `test_spotify_player.py` | — | 播放器辅助接口：resolve / 测试页 / latest-recommendations / token / login / 无 token 时的 mock 播放（原 `backend/app/tests/`）。依赖本机环境：假定没有 Spotify token 且 recommender 不可达 |

辅助文件：

- `conftest.py`：把 `backend/` 加入 import 路径。
- `builders.py`：测试数据构造器（`make_decision_request` / `make_recommender_response` 等）。
- `pytest.ini`：pytest 与 asyncio 配置。
- `TEST_REPORT.md`：最近一次测试执行报告。

## Mock 策略

- 外部依赖（recommender HTTP、Spotify、数据库）均 mock 或退到 mock 经路。
- `DecisionService` 通过替换 `_recommender` / `_repo` 仅验证编排逻辑本身。
- 校验错误在当前实现返回 HTTP **400**（`VALIDATION_ERROR`），而非 422。

## 备注

- `PlaybackService` 共享模块级幂等存储，故各用例使用唯一的
  `context_id` / `idempotency_key` 保持隔离。
