# TAN_recommender 测试套件

针对 `TAN_recommender`（推荐服务）的单元、集成与契约测试。
覆盖测试计划中的模块 B。

## 前置条件

```powershell
pip install -e ".[dev]"
```

`tests/conftest.py` 会把 `src/` 加入 `sys.path`，因此即使未做 editable 安装也能运行。
所有外部依赖（Chroma / OpenAI / Spotify / PostgreSQL）均被 mock，无需真实服务。

## 执行

在仓库根目录执行：

```powershell
pytest tests/
```

`tests/pytest.ini` 已设置 `asyncio_mode = auto`，同时每个 async 用例也加了显式
`@pytest.mark.asyncio`。

## 目录结构

```
tests/
  conftest.py        # 把 src/ 加入 import 路径
  builders.py        # 测试数据构造器（请求 / 候选 / VectorMatch）
  pytest.ini         # pytest 与 asyncio 配置
  smoke/             # 既有：应用可导入性
  unit/              # 单元测试（编排、过滤、RAG query、检索、token、OAuth、反馈）
  integration/       # FastAPI TestClient 集成（健康检查、推荐 API、410 迁出接口）
  contract/          # decide 请求/响应契约（跨仓库兼容）
```

| 文件 | 对应编号 | 内容 |
|------|---------|------|
| `unit/test_orchestrator.py` | B-U-01 | `_confidence_from_score`、来源分支、retrieval_limit、空召回降级、截断、trace |
| `unit/test_candidate_filter.py` | B-U-02 | artist diversity（max_per_artist=2、首歌手键、空歌手归 unknown） |
| `unit/test_rag_query_builder.py` | B-U-04 | 结构化 context 文本、LLM 关闭/无 key 时回退原文 |
| `unit/test_retrieval.py` | B-U-05 | `_pick`/`_line_value`/`_normalize_track_id`、去重/排序/截断、元数据补全 |
| `unit/test_token_repository.py` | B-U-07 | token 过期语义（含 30s 宽限）、DB 不可用时内存回退 |
| `unit/test_spotify_oauth.py` | B-U-06 | state 一次性消费、授权 URL、player-token 来源顺序 |
| `unit/test_feedback_compat.py` | B-U-08 | accept/skip/manual_change 映射、decide 委派 |
| `integration/test_healthz.py` | B-I-01 | `/healthz` |
| `integration/test_recommendations_api.py` | B-I-02/03 | `/v1/recommendations/decide` 与 `/feedback` |
| `integration/test_disabled_endpoints.py` | B-I-05 | 迁出接口返回 410 + `INGEST_MOVED_TO_EXTERNAL_PIPELINE` |
| `contract/test_decide_contract.py` | B-C-01 | decide 请求/响应契约、candidate_source 枚举 |

## Mock 策略

- `RecommendationOrchestrator` 替换 `_context_builder` / `_retriever` 以隔离编排逻辑。
- `SemanticRetriever` 替换 `_vector_store` / `_main_catalog` / `_spotify`。
- 推荐 API 集成通过 monkeypatch 模块级 `recommendation_service.decide` 注入桩响应。
- token 内存回退通过 monkeypatch `get_engine` 抛 `OperationalError` 触发。

## 备注

- 推荐服务的 API **未**自定义校验错误处理，校验失败返回 FastAPI 默认的 HTTP **422**
  （与 `TAN_mimamori` 的 400 不同）。
- `candidate_source` 在本服务为 `Literal` 枚举；新增策略名需先在此处扩展（见契约测试）。
