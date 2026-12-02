# TAN_recommender テストスイート

`TAN_recommender`（推薦サービス）を対象とした単体テスト、統合テスト、契約テストです。
テスト計画のモジュール B をカバーします。

## 前提条件

```powershell
pip install -e ".[dev]"
```

`tests/conftest.py` が `src/` を `sys.path` に追加するため、editable インストールをしていなくても実行できます。
外部依存（Chroma / OpenAI / Spotify / PostgreSQL）はすべて mock 化されており、実際のサービスは不要です。

## 実行

リポジトリのルートディレクトリで実行します：

```powershell
pytest tests/
```

`tests/pytest.ini` で `asyncio_mode = auto` を設定しているほか、各 async テストケースにも明示的に
`@pytest.mark.asyncio` を付けています。

## ディレクトリ構成

```
tests/
  conftest.py        # src/ を import パスに追加
  builders.py        # テストデータのビルダー（リクエスト / 候補 / VectorMatch）
  pytest.ini         # pytest と asyncio の設定
  smoke/             # 既存：アプリケーションの import 可否
  unit/              # 単体テスト（オーケストレーション、フィルタ、RAG クエリ、検索、トークン、OAuth、フィードバック）
  integration/       # FastAPI TestClient による統合テスト（ヘルスチェック、推薦 API、410 を返す移管済みエンドポイント）
  contract/          # decide リクエスト/レスポンスの契約（リポジトリ間の互換性）
```

| ファイル | 対応番号 | 内容 |
|------|---------|------|
| `unit/test_orchestrator.py` | B-U-01 | `_confidence_from_score`、ソース分岐、retrieval_limit、リコール空時のフォールバック、切り詰め、trace |
| `unit/test_candidate_filter.py` | B-U-02 | アーティストの多様性（max_per_artist=2、筆頭アーティストのキー、アーティスト空は unknown 扱い） |
| `unit/test_rag_query_builder.py` | B-U-04 | 構造化 context のテキスト、LLM 無効/キーなしの場合は原文にフォールバック |
| `unit/test_retrieval.py` | B-U-05 | `_pick`/`_line_value`/`_normalize_track_id`、重複排除/並べ替え/切り詰め、メタデータ補完 |
| `unit/test_token_repository.py` | B-U-07 | トークン有効期限の意味論（30 秒の猶予を含む）、DB 利用不可時のメモリへのフォールバック |
| `unit/test_spotify_oauth.py` | B-U-06 | state の一回限りの消費、認可 URL、player-token の取得元の優先順位 |
| `unit/test_feedback_compat.py` | B-U-08 | accept/skip/manual_change のマッピング、decide への委譲 |
| `integration/test_healthz.py` | B-I-01 | `/healthz` |
| `integration/test_recommendations_api.py` | B-I-02/03 | `/v1/recommendations/decide` と `/feedback` |
| `integration/test_disabled_endpoints.py` | B-I-05 | 移管済みエンドポイントが 410 + `INGEST_MOVED_TO_EXTERNAL_PIPELINE` を返す |
| `contract/test_decide_contract.py` | B-C-01 | decide リクエスト/レスポンスの契約、candidate_source の列挙値 |

## Mock 方針

- `RecommendationOrchestrator` は `_context_builder` / `_retriever` を差し替えて、オーケストレーションのロジックを分離します。
- `SemanticRetriever` は `_vector_store` / `_main_catalog` / `_spotify` を差し替えます。
- 推薦 API の統合テストでは、モジュールレベルの `recommendation_service.decide` を monkeypatch してスタブのレスポンスを注入します。
- トークンのメモリへのフォールバックは、`get_engine` を monkeypatch して `OperationalError` を送出させることで発生させます。

## 備考

- 推薦サービスの API はバリデーションエラーの処理を独自に定義して**いない**ため、バリデーション失敗時は FastAPI デフォルトの HTTP **422** を返します
  （`TAN_mimamori` の 400 とは異なります）。
- 本サービスでは `candidate_source` は `Literal` の列挙型です。新しい戦略名を追加する場合は、まずここを拡張する必要があります（契約テストを参照）。
