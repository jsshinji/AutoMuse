# TAN_mimamori バックエンド ソースコード説明書

| 項目 | 内容 |
|---|---|
| 対象 | `backend/` 配下のバージョン管理対象ファイル（102 ファイル） |
| 基準コミット | `ccef674`（main ブランチ）以降、未使用コード整理のコミット `8887f32` |
| 作成日 | 2026-10-16（版 1.1 への改版：2026-11-11） |
| 版数 | 1.1 |

---

## 目次

- 第 1 章　総則
- 第 2 章　システム構成とレイヤー
- 第 3 章　プログラム一覧表
- 第 4 章　モジュール別説明
- 第 5 章　外部インターフェース一覧
- 第 6 章　設定項目一覧
- 第 7 章　データの取扱い
- 第 8 章　OSS・サードパーティ利用一覧
- 第 9 章　テストとの対応
- 付録 A　モジュール依存関係図

---

## 第 1 章　総則

### 1.1 本書の目的と適用範囲

本書は、TAN_mimamori のバックエンド（音楽による運転者の状態調整を行う編成サービス）を構成するソースコードについて、各ファイルの役割、処理内容、依存関係、外部との通信、取り扱うデータを説明するものである。

適用範囲は、リポジトリの `backend/` ディレクトリ配下でバージョン管理されている全 102 ファイルとする。ただし、`backend/` を検証するテストであるリポジトリ直下の `test/` については、第 9 章で対応関係を示す。同一プロジェクト内の別サービス（TAN_tension、TAN_recommender）のソースコードは対象外とする。

本書の記述は、基準コミット時点のソースコードを読んで確認した事実に基づく。コード中のコメントや docstring に設計経緯が書かれている場合でも、本書には現在の実装の動作を記載する。

### 1.2 基準バージョンと改版履歴

| 版数 | 日付 | 基準コミット | 内容 |
|---|---|---|---|
| 1.0 | 2026-10-16 | `ccef674` | 初版 |
| 1.1 | 2026-11-11 | `ccef674` 以降、未使用コード整理のコミット `8887f32` | 未使用コードの整理に伴う更新。①呼び出し元のないメソッド・関数・モデルの削除（`spotify_client.py` の検索・履歴系 6 メソッドほか）を反映 ②`app/infra/cache.py` の削除と、依存パッケージ `redis`（および `async-timeout`）の削除を反映 ③`backend/app/tests/` を廃止し、テストをリポジトリ直下の `test/` に統合（重複 3 ファイルを削除、4 ファイルを移設）したことを反映 |

版 1.1 では、上記の整理で変更されたファイルに限り、行数と記述を整理後の作業ツリーの内容に更新した。それ以外のファイルの行数は `ccef674` 時点の値のままである。また、「最終変更コミット」欄は版 1.0 作成時（`ccef674`）の値であり、未コミットである今回の整理は反映していない。本書で「基準コミット」というときは、版 1.1 で更新した箇所については整理後の作業ツリーを指す。

ソースコードを変更した場合は、変更したファイルに対応する第 3 章と第 4 章の該当箇所を更新し、基準コミットと版数を改める。

### 1.3 納品物の区分

第 3 章の「納品区分」欄では、次の区分を用いる。

| 区分 | 定義 | 該当するファイル |
|---|---|---|
| 納品対象 | サービスの稼働、運用、環境の再現に必要なファイル | `app/`、`migrations/`、`alembic.ini`、`pyproject.toml`、`uv.lock`、`.env.example`、`config/` のひな形、`tools/tension_bridge.py`、`tools/settings_ui.py`、`tools/__init__.py`、`backend_start.bat`、`tension_bridge_start.bat`、`settings_ui_start.bat` |
| 参考資料 | 稼働には不要だが、検証の根拠や開発者向けの情報として添付するファイル | `tools/mock_event_trigger_ui.py`、`tools/fusion_coverage_probe.py`、`tools/intervention_replay.py`、`mock_event_trigger_ui.bat`、`fusion_coverage_probe_start.bat`、`README.md` |

> 注：上記の区分は、ソースコードと運用ガイドの記載から判断した暫定案である。最終的な区分は、契約上の納品範囲に従って確定すること。

### 1.4 用語・略語

| 用語 | 説明 |
|---|---|
| TAN_tension | 運転者の緊張度を推定し、HTTP で提供する同一プロジェクト内のサービス |
| TAN_recommender | 楽曲の推薦、Spotify 認可の管理、効果データの学習を行う同一プロジェクト内のサービス |
| Fusion レベル | TAN_tension が複数の生体由来指標（表情（AU）、心拍間隔（RRI）など）から算出する緊張度の段階値 |
| 推薦判定（decision） | 運転者の状態と運転状況から目標効果を決め、推薦候補と再生方針を返す処理（`POST /poc/music/decision`） |
| 目標効果 | `calm_down`（鎮静）または `refresh_up`（覚醒）の 2 種類 |
| 再生観測 | Spotify の再生状態と TAN_tension の緊張度を周期的に取得し、曲ごとの効果を測定する処理 |
| 継続介入（intervention） | 介入開始後に緊張度を一定間隔で評価し、目標に達するまで曲の継続・切替・終了を判断する処理 |
| シャドーモード | 継続介入の判断を記録するだけで、再生指示を送らない動作モード |
| Phase A／B／C | 継続介入の段階。A：シャドーモード、B：実行モード（曲の切替を実行）、C：切替時の再推薦あり |
| オーナーリース | 複数のプロセスが起動した場合に、バックグラウンドループを 1 つのプロセスだけで動かすための排他の仕組み（DB の行で管理） |
| tick | 再生観測ループの 1 周期の処理 |
| ブリッジ | TAN_tension の緊張度を監視し、条件成立時に推薦判定を依頼する別プロセスのツール（`tools/tension_bridge.py`） |

### 1.5 関連文書

| 文書 | 場所 |
|---|---|
| ソフトウェア仕様書 | `docs/specifications/TAN_software_spec_ja_v1.0.docx` |
| 現行実装の説明 | `docs/specifications/current_implementation_jp.md` |
| DB 定義書 | `docs/specifications/database_schema_jp.md` |
| API 契約（JSON Schema、OpenAPI） | `docs/contracts/` |
| 運用ガイド | `docs/guides/operation_guide_jp.md`、`docs/guides/intervention_operation_guide_jp.md` |
| 継続介入ループの設計 | `docs/design/intervention-loop/` |

---

## 第 2 章　システム構成とレイヤー

### 2.1 ディレクトリ構成

```
backend/
├── app/                       アプリケーション本体（FastAPI）
│   ├── main.py                エントリポイント
│   ├── api/                   API 層（HTTP ルーター、エラーハンドラー）
│   ├── services/              サービス層（業務ロジック）
│   │   ├── playback_observation/   再生観測
│   │   └── intervention/           継続介入ループ
│   ├── schemas/               要求・応答・外部連携のデータモデル（Pydantic）
│   ├── infra/                 インフラ層（DB、設定、ログ、冪等性、オーナーリース）
│   │   ├── repositories/      DB アクセス
│   │   └── config_editor/     設定エディタの処理部
│   ├── adapters/              Spotify Web API との接続
│   ├── integrations/          TAN_tension、推薦判定 API のクライアント
│   └── static/                ブラウザ用の検証画面
├── migrations/                DB マイグレーション（Alembic）
├── tools/                     運用・検証ツール（別プロセス）
├── config/                    ブリッジ用の設定ファイルのひな形
├── *.bat                      Windows 用の起動スクリプト
├── pyproject.toml / uv.lock   依存パッケージの定義と固定
├── alembic.ini                Alembic の設定
└── .env.example               環境変数のひな形
```

### 2.2 レイヤー構成と依存方向

| レイヤー | ディレクトリ | 役割 | 依存してよい先 |
|---|---|---|---|
| API 層 | `app/api/` | HTTP 要求の受付、入力検証、応答の組立て | サービス層、スキーマ、インフラ層 |
| サービス層 | `app/services/` | 推薦判定、再生制御、観測、継続介入の業務ロジック | スキーマ、インフラ層、アダプタ、外部連携 |
| スキーマ | `app/schemas/` | データモデルの定義 | なし |
| インフラ層 | `app/infra/` | DB 接続、リポジトリ、設定、ログ、冪等性、オーナーリース | スキーマ（設定エディタのみ、ブリッジ設定の定義として `app/integrations/tension_config.py` を参照する） |
| アダプタ・外部連携 | `app/adapters/`、`app/integrations/` | 外部サービスとの HTTP 通信 | スキーマ、インフラ層（設定） |

API 層とサービス層は、下位のレイヤーから import されることはない。`tools/` は `app/` のモジュールを import して利用するが、`app/` から `tools/` を import することはない。モジュール間の依存の詳細は付録 A に示す。

### 2.3 外部システムとの接続

```
                ┌──────────────┐
  ブラウザ ─────►│              │──► TAN_recommender（推薦、Spotify トークン、効果データ）
  （検証画面）   │  backend      │──► Spotify Web API（再生状態、再生指示、検索）
  ブリッジ ─────►│  (FastAPI)    │──► TAN_tension（緊張度）
  （tools/）     │  :18080       │──► PostgreSQL（業務データ）
                └──────────────┘
```

| 接続先 | 用途 | 既定の接続先 |
|---|---|---|
| PostgreSQL | 推薦結果、フィードバック、再生観測、介入セッション、オーナーリースの保存 | `localhost:5432` |
| TAN_recommender | 推薦候補の取得、フィードバックと効果データの送信、Spotify アクセストークンの取得 | `http://127.0.0.1:18090` |
| TAN_tension | 運転者の緊張度（Fusion レベル等）の取得 | `http://127.0.0.1:18081` |
| Spotify Web API | 再生状態の取得、再生・一時停止の指示、楽曲検索 | `https://api.spotify.com/v1` |
| Redis | 接続設定（`REDIS_URL`）のみ存在し、これを読み取るコードはない。現行コードは Redis に接続しない | `redis://localhost:6379/0` |

接続先ごとのエンドポイント、タイムアウト、障害時の挙動は 5.2 に示す。

### 2.4 プロセス構成

| プロセス | 起動方法 | 待受 | 内容 |
|---|---|---|---|
| API サーバー | `backend_start.bat`（`uvicorn app.main:app --port 18080`） | 127.0.0.1:18080 | HTTP API を提供する。設定により、同じプロセス内で次の 2 つのバックグラウンドループを起動する |
| 　└ 再生観測ループ | `PLAYBACK_OBSERVATION_ENABLED=true` | ― | 5 秒ごとに再生状態と緊張度を取得し、曲ごとの効果を記録する（4.3.3） |
| 　└ 継続介入ループ | `INTERVENTION_LOOP_ENABLED=true`（再生観測ループが前提） | ― | 再生観測の tick ごとに評価と判断を行う（4.3.4） |
| ブリッジ | `tension_bridge_start.bat` またはコマンド | なし | TAN_tension を監視し、条件成立時に推薦判定を依頼する（4.11） |
| 設定エディタ | `settings_ui_start.bat` | 127.0.0.1:17861 | `.env` の編集と配備前チェック（4.7、4.11） |
| 模擬トリガー画面（検証用） | `mock_event_trigger_ui.bat` | 127.0.0.1:17860 | 手入力した状態から推薦判定を依頼する（4.11） |

API サーバーを複数起動した場合、バックグラウンドループはオーナーリースを取得した 1 プロセスだけで動作し、他のプロセスは待機する（4.5）。

---

## 第 3 章　プログラム一覧表

`backend/` 配下でバージョン管理されている全 102 ファイルを示す。行数は基準コミット時点の値（1.2 を参照）、納品区分は 1.3 の定義による。説明箇所は第 4 章の該当節を示す。

| No. | パス | 種別 | 行数 | 概要 | 納品区分 | 説明箇所 |
|---|---|---|---|---|---|---|
| 1 | `app/__init__.py` | Python ソース | 2 | app パッケージ宣言（コメントのみ） | 納品対象 | 4.1 |
| 2 | `app/adapters/__init__.py` | Python ソース | 2 | パッケージ宣言（コメントのみ） | 納品対象 | 4.8 |
| 3 | `app/adapters/player_client.py` | Python ソース | 68 | 再生・一時停止・切替指示の窓口 | 納品対象 | 4.8 |
| 4 | `app/adapters/recommender_spotify_token_client.py` | Python ソース | 32 | TAN_recommender から Spotify トークン取得 | 納品対象 | 4.8 |
| 5 | `app/adapters/spotify_client.py` | Python ソース | 283 | Spotify Web API クライアント（モック応答含む） | 納品対象 | 4.8 |
| 6 | `app/adapters/spotify_player_state_client.py` | Python ソース | 23 | 観測用の Spotify 再生状態取得 | 納品対象 | 4.8 |
| 7 | `app/api/__init__.py` | Python ソース | 2 | api パッケージ宣言（コメントのみ） | 納品対象 | 4.2 |
| 8 | `app/api/errors.py` | Python ソース | 38 | 検証エラー400・内部エラー500の共通応答 | 納品対象 | 4.2 |
| 9 | `app/api/routes_decision.py` | Python ソース | 36 | 推薦判定 API（POST /decision、GET /decision/latest） | 納品対象 | 4.2 |
| 10 | `app/api/routes_intervention.py` | Python ソース | 169 | 継続介入ループの状態参照 API（3 本） | 納品対象 | 4.2 |
| 11 | `app/api/routes_observation.py` | Python ソース | 20 | 観測登録 API（POST /observation/ingest） | 納品対象 | 4.2 |
| 12 | `app/api/routes_playback.py` | Python ソース | 20 | 再生指示 API（POST /playback/execute） | 納品対象 | 4.2 |
| 13 | `app/api/routes_playback_observation.py` | Python ソース | 158 | 再生観測ループの制御・参照 API（5 本） | 納品対象 | 4.2 |
| 14 | `app/api/routes_player.py` | Python ソース | 173 | Web 再生テスト画面と補助 API（7 本） | 納品対象 | 4.2 |
| 15 | `app/infra/__init__.py` | Python ソース | 2 | パッケージ宣言（コメントのみ） | 納品対象 | 4.5 |
| 16 | `app/infra/config_editor/__init__.py` | Python ソース | 6 | パッケージ宣言（docstring のみ） | 納品対象 | 4.7 |
| 17 | `app/infra/config_editor/catalog.py` | Python ソース | 196 | 設定クラスから編集可能項目を収集 | 納品対象 | 4.7 |
| 18 | `app/infra/config_editor/editor.py` | Python ソース | 493 | .env の読込み・差分・保存・監査記録 | 納品対象 | 4.7 |
| 19 | `app/infra/config_editor/env_file.py` | Python ソース | 272 | .env の解析と記述を保つ書換え・原子的書込み | 納品対象 | 4.7 |
| 20 | `app/infra/config_editor/i18n.py` | Python ソース | 62 | 設定エディタの多言語文言の取得 | 納品対象 | 4.7 |
| 21 | `app/infra/config_editor/locales/en.json` | リソース（JSON） | 345 | 設定エディタの英語文言 | 納品対象 | 4.7 |
| 22 | `app/infra/config_editor/locales/ja.json` | リソース（JSON） | 345 | 設定エディタの日本語文言 | 納品対象 | 4.7 |
| 23 | `app/infra/config_editor/locales/zh.json` | リソース（JSON） | 345 | 設定エディタの中国語文言 | 納品対象 | 4.7 |
| 24 | `app/infra/config_editor/preflight.py` | Python ソース | 448 | デプロイ前の接続先・ファイル確認 | 納品対象 | 4.7 |
| 25 | `app/infra/config_editor/presets.py` | Python ソース | 44 | 運用モードのプリセット定義と判定 | 納品対象 | 4.7 |
| 26 | `app/infra/config_editor/validation.py` | Python ソース | 199 | .env 候補の 3 段階検証と高リスク判定 | 納品対象 | 4.7 |
| 27 | `app/infra/db.py` | Python ソース | 17 | SQLAlchemy 非同期エンジンの生成 | 納品対象 | 4.5 |
| 28 | `app/infra/idempotency.py` | Python ソース | 20 | プロセス内メモリの冪等キーストア | 納品対象 | 4.5 |
| 29 | `app/infra/latest_decision.py` | Python ソース | 44 | 直近の推薦判定結果のメモリ保持と、保存済み判定の検索 | 納品対象 | 4.5 |
| 30 | `app/infra/logging.py` | Python ソース | 9 | ログ出力の初期化（標準エラー出力） | 納品対象 | 4.5 |
| 31 | `app/infra/owner_lease.py` | Python ソース | 358 | バックグラウンドループの単一オーナーリース | 納品対象 | 4.5 |
| 32 | `app/infra/repositories/__init__.py` | Python ソース | 2 | パッケージ宣言（docstring のみ） | 納品対象 | 4.6 |
| 33 | `app/infra/repositories/feedback_repository.py` | Python ソース | 78 | 行動フィードバックの冪等保存 | 納品対象 | 4.6 |
| 34 | `app/infra/repositories/intervention_repository.py` | Python ソース | 901 | 介入セッション・遷移記録・候補キューの永続化 | 納品対象 | 4.6 |
| 35 | `app/infra/repositories/playback_observation_repository.py` | Python ソース | 581 | 再生観測データと効果結果送信状態の永続化 | 納品対象 | 4.6 |
| 36 | `app/infra/repositories/recommendation_repository.py` | Python ソース | 267 | 推薦結果スナップショットと明細の保存・読出し | 納品対象 | 4.6 |
| 37 | `app/infra/settings.py` | Python ソース | 270 | アプリケーション設定の定義と整合性検査 | 納品対象 | 4.5 |
| 38 | `app/infra/settings_meta.py` | Python ソース | 45 | 設定項目に付ける UI メタデータの定義 | 納品対象 | 4.5 |
| 39 | `app/integrations/__init__.py` | Python ソース | 1 | パッケージ宣言（docstring のみ） | 納品対象 | 4.9 |
| 40 | `app/integrations/music_decision_client.py` | Python ソース | 97 | 推薦判定 API への送信クライアント | 納品対象 | 4.9 |
| 41 | `app/integrations/tension_client.py` | Python ソース | 95 | TAN_tension の状態取得クライアント | 納品対象 | 4.9 |
| 42 | `app/integrations/tension_config.py` | Python ソース | 181 | ブリッジ設定と運転者コンテキスト定義 | 納品対象 | 4.9 |
| 43 | `app/main.py` | Python ソース | 97 | FastAPI 生成、ルーター登録、ループ起動管理 | 納品対象 | 4.1 |
| 44 | `app/schemas/__init__.py` | Python ソース | 2 | パッケージ宣言（コメントのみ） | 納品対象 | 4.4 |
| 45 | `app/schemas/intervention_models.py` | Python ソース | 73 | 継続介入の参照 API の応答モデル | 納品対象 | 4.4 |
| 46 | `app/schemas/playback_observation_models.py` | Python ソース | 69 | 再生観測 API の要求・応答モデル | 納品対象 | 4.4 |
| 47 | `app/schemas/player_models.py` | Python ソース | 53 | Spotify プレーヤー API の要求・応答モデル | 納品対象 | 4.4 |
| 48 | `app/schemas/recommender_service_models.py` | Python ソース | 281 | TAN_recommender との送受信モデル | 納品対象 | 4.4 |
| 49 | `app/schemas/request_models.py` | Python ソース | 137 | 推薦判定・再生指示・観測の要求モデル | 納品対象 | 4.4 |
| 50 | `app/schemas/response_models.py` | Python ソース | 93 | 推薦判定・再生指示・観測の応答モデル | 納品対象 | 4.4 |
| 51 | `app/schemas/tension_models.py` | Python ソース | 246 | TAN_tension 運転者状態の契約 v1 検証モデル | 納品対象 | 4.4 |
| 52 | `app/services/__init__.py` | Python ソース | 2 | services パッケージの宣言（コメントのみ） | 納品対象 | 4.3.1 |
| 53 | `app/services/decision_service.py` | Python ソース | 358 | /decision の推薦判定・記録・介入開始 | 納品対象 | 4.3.1 |
| 54 | `app/services/feedback_engine.py` | Python ソース | 116 | 観測イベントのフィードバック保存と推薦サービスへの転送 | 納品対象 | 4.3.3 |
| 55 | `app/services/intervention/__init__.py` | Python ソース | 0 | パッケージ宣言（空ファイル） | 納品対象 | 4.3.4 |
| 56 | `app/services/intervention/coordinator.py` | Python ソース | 835 | 介入ループの制御部（評価・遷移・切替の統括） | 納品対象 | 4.3.4 |
| 57 | `app/services/intervention/executor.py` | Python ソース | 267 | 曲の切替指示の実行（Phase B 以降） | 納品対象 | 4.3.4 |
| 58 | `app/services/intervention/goal.py` | Python ソース | 273 | 評価窓による目標帯到達の判定 | 納品対象 | 4.3.4 |
| 59 | `app/services/intervention/rerecommender.py` | Python ソース | 279 | 切替時の再推薦と候補補充（Phase C） | 納品対象 | 4.3.4 |
| 60 | `app/services/intervention/starter.py` | Python ソース | 293 | 介入セッションの開始とトリガー抑止 | 納品対象 | 4.3.4 |
| 61 | `app/services/intervention/state_machine.py` | Python ソース | 651 | 介入セッションの状態遷移ロジック | 納品対象 | 4.3.4 |
| 62 | `app/services/loop_runtime.py` | Python ソース | 119 | 観測・介入ループの組立てと起動・停止 | 納品対象 | 4.3.5 |
| 63 | `app/services/music_recommender_client.py` | Python ソース | 85 | TAN_recommender への HTTP クライアント | 納品対象 | 4.3.5 |
| 64 | `app/services/observation_service.py` | Python ソース | 31 | 観測イベント受付 API の処理本体 | 納品対象 | 4.3.3 |
| 65 | `app/services/playback_observation/__init__.py` | Python ソース | 9 | 再生観測パッケージの宣言（docstring のみ） | 納品対象 | 4.3.3 |
| 66 | `app/services/playback_observation/forwarder.py` | Python ソース | 210 | 未転送の効果測定結果を推薦サービスへ送信 | 納品対象 | 4.3.3 |
| 67 | `app/services/playback_observation/scoring.py` | Python ソース | 271 | 再生終了時の効果採点（純粋関数） | 納品対象 | 4.3.3 |
| 68 | `app/services/playback_observation/service.py` | Python ソース | 851 | 再生観測の周期処理本体と介入ループへの通知 | 納品対象 | 4.3.3 |
| 69 | `app/services/playback_observation/session_state.py` | Python ソース | 317 | 再生セッションの開始・終了判定（純粋ロジック） | 納品対象 | 4.3.3 |
| 70 | `app/services/playback_service.py` | Python ソース | 96 | 再生指示の検証・冪等化・Spotify への送信 | 納品対象 | 4.3.2 |
| 71 | `app/services/rule_engine.py` | Python ソース | 29 | 目標効果と危険場面のルール判定 | 納品対象 | 4.3.1 |
| 72 | `app/services/spotify_player_service.py` | Python ソース | 61 | Spotify 楽曲検索と静的トークンの提供 | 納品対象 | 4.3.2 |
| 73 | `app/services/tension_bridge_policy.py` | Python ソース | 367 | スナップショット利用可否と推薦トリガー判定 | 納品対象 | 4.3.1 |
| 74 | `app/services/tension_decision_mapper.py` | Python ソース | 96 | TAN_tension スナップショットを推薦要求に変換 | 納品対象 | 4.3.1 |
| 75 | `app/static/player_test.html` | HTML | 1,475 | Spotify Web 再生の検証画面 | 納品対象 | 4.2 |
| 76 | `config/tension_driver_context.example.json` | リソース（JSON） | 50 | TAN_tension ブリッジ用運転者設定のひな形 | 納品対象 | 4.13 |
| 77 | `migrations/env.py` | マイグレーション | 62 | Alembic 実行環境（接続先は Settings） | 納品対象 | 4.10 |
| 78 | `migrations/script.py.mako` | マイグレーション | 19 | 新規リビジョン生成用テンプレート | 納品対象 | 4.10 |
| 79 | `migrations/versions/20260812_initial_schema.py` | マイグレーション | 337 | 初期スキーマ（推薦・フィードバック・観測 6 表） | 納品対象 | 4.10 |
| 80 | `migrations/versions/20260901_intervention_loop.py` | マイグレーション | 222 | 介入セッション・遷移監査テーブル作成 | 納品対象 | 4.10 |
| 81 | `migrations/versions/20260902_loop_owner_lease.py` | マイグレーション | 60 | ループ保持者リーステーブル作成 | 納品対象 | 4.10 |
| 82 | `migrations/versions/20260903_intervention_device.py` | マイグレーション | 35 | 介入セッションに last_device_id 追加 | 納品対象 | 4.10 |
| 83 | `migrations/versions/20260904_intervention_candidate.py` | マイグレーション | 83 | 介入候補キューテーブル作成 | 納品対象 | 4.10 |
| 84 | `migrations/versions/20260905_playback_intervention_link.py` | マイグレーション | 63 | 再生セッションに介入紐付け列を追加 | 納品対象 | 4.10 |
| 85 | `migrations/versions/20260906_candidate_source.py` | マイグレーション | 40 | 候補キューに source 列を追加 | 納品対象 | 4.10 |
| 86 | `migrations/versions/__init__.py` | マイグレーション | 1 | パッケージ宣言（コメントのみ） | 納品対象 | 4.10 |
| 87 | `tools/__init__.py` | Python ソース | 1 | tools パッケージ宣言（docstring のみ） | 納品対象 | 4.11 |
| 88 | `tools/fusion_coverage_probe.py` | Python ソース | 1,198 | TAN_tension Fusion 利用可能率の計測・レポート | 参考資料 | 4.11 |
| 89 | `tools/intervention_replay.py` | Python ソース | 444 | 介入状態機械のオフライン再実行による検証 | 参考資料 | 4.11 |
| 90 | `tools/mock_event_trigger_ui.py` | Python ソース | 600 | 模擬イベントから推薦依頼を送る検証用画面 | 参考資料 | 4.11 |
| 91 | `tools/settings_ui.py` | Python ソース | 660 | .env 編集とデプロイ前チェックの GUI | 納品対象 | 4.11 |
| 92 | `tools/tension_bridge.py` | Python ソース | 563 | TAN_tension 緊張度から推薦依頼を送るブリッジ | 納品対象 | 4.11 |
| 93 | `.env.example` | 設定ファイル | 164 | 環境変数のひな形 | 納品対象 | 4.13 |
| 94 | `README.md` | ドキュメント | 332 | backend の概要・起動・各機能の説明（英語） | 参考資料 | 4.13 |
| 95 | `alembic.ini` | 設定ファイル | 36 | Alembic の設定（スクリプト位置・ログ） | 納品対象 | 4.10 |
| 96 | `backend_start.bat` | スクリプト（BAT） | 5 | backend 本体（ポート 18080）の起動 | 納品対象 | 4.11 |
| 97 | `fusion_coverage_probe_start.bat` | スクリプト（BAT） | 7 | Fusion カバレッジ計測を 30 分間実行 | 参考資料 | 4.11 |
| 98 | `mock_event_trigger_ui.bat` | スクリプト（BAT） | 7 | 模擬イベント送信画面（17860）の起動 | 参考資料 | 4.11 |
| 99 | `pyproject.toml` | 設定ファイル | 33 | プロジェクト定義と依存関係の宣言 | 納品対象 | 4.13 |
| 100 | `settings_ui_start.bat` | スクリプト（BAT） | 8 | 設定エディタ（17861）の起動 | 納品対象 | 4.11 |
| 101 | `tension_bridge_start.bat` | スクリプト（BAT） | 7 | TAN_tension ブリッジを dry-run で起動 | 納品対象 | 4.11 |
| 102 | `uv.lock` | ロックファイル | 1,881 | 依存パッケージのバージョン固定（uv） | 納品対象 | 4.13 |

合計：102 ファイル、21,769 行（納品対象 96 ファイル、参考資料 6 ファイル）

---

## 第 4 章　モジュール別説明

各節は、(1) 概要、(2) ファイル別説明、(3) 取り扱うデータ、(4) 関連テスト・検証ツールの順に記載する。行数は基準コミット時点の値である。

### 4.1 エントリポイント：`app/main.py`、`app/__init__.py`

#### (1) パッケージ概要

| 項目 | 内容 |
|---|---|
| 目的 | FastAPI アプリケーションを生成し、API ルーターとエラーハンドラーを登録する。あわせて、バックグラウンドループ（再生観測・継続介入）の起動と停止をオーナーリース経由で管理する |
| ファイル数／行数 | 2 ファイル／99 行 |
| 最終変更コミット | `e1700e0`（2026-08-31） |
| 呼び出し元 | ASGI サーバー（`backend_start.bat` の `uv run uvicorn app.main:app --port 18080`）、テスト（リポジトリ直下 `test/` の `test_healthz.py`、`test_spotify_player.py` などが `app.main.app` を直接使用） |
| 永続化先 | 直接は行わない（オーナーリースと `LoopRuntime` に委譲する） |
| 外部通信 | 直接は行わない |
| 主な設定 | `APP_NAME`（アプリ名、既定 `EOS Music PoC API`）、`API_PREFIX`（ルーターの接頭辞、既定 `/poc/music`）、`PLAYBACK_OBSERVATION_ENABLED`（ループ起動、既定 false）、`INTERVENTION_LOOP_ENABLED`（既定 false）、`LOOP_OWNER_LEASE_TTL_SEC`（既定 60.0）、`LOOP_OWNER_LEASE_HEARTBEAT_SEC`（既定 10.0）。詳細は第 6 章を参照 |

---

#### (2) ファイル別説明

##### ① `main.py`（97 行）

| 項目 | 内容 |
|---|---|
| 役割 | アプリケーションのエントリポイント。モジュール読込み時に設定の取得（`get_settings()`）とログ設定（`configure_logging()`）を行い、FastAPI インスタンス `app` を生成する |
| 主要な公開要素 | `app`（FastAPI インスタンス）、`lifespan()`（起動・停止処理）、`healthz()`（`GET /healthz`） |
| 処理概要 | ・`register_error_handlers(app)` で共通エラーハンドラーを登録する<br>・6 つのルーター（decision、playback、observation、playback-observation、spotify-player、intervention）を、すべて `API_PREFIX`（既定 `/poc/music`）を接頭辞として登録する<br>・`GET /healthz` は接頭辞なしで定義し、常に `{"status": "ok"}` を返す。DB 等の依存先の状態は確認しない |
| 起動時の処理（`lifespan`） | ・`PLAYBACK_OBSERVATION_ENABLED=true` の場合：`LoopRuntime` と `OwnerLease` を生成し、`lease.start(on_acquired=runtime.start, on_lost=runtime.stop)` を呼ぶ。ループはリースを取得したインスタンスでのみ起動し、取得できないインスタンスは待機状態となる<br>・`PLAYBACK_OBSERVATION_ENABLED=false` かつ `INTERVENTION_LOOP_ENABLED=true` の場合：観測ループが無いため介入ループは動作しない旨の警告をログに出力する<br>・どちらも false の場合は何も起動しない（既定） |
| 停止時の処理 | 先にリースを停止・解放し、その後 `runtime.stop()` でループを停止する。待機中の別インスタンスが速やかに引き継げるようにするためである |
| 依存 | `api.errors`、`api.routes_*`（6 ファイル）、`infra.logging`、`infra.owner_lease`、`infra.settings`、`services.loop_runtime` |
| 障害時の挙動 | リースの開始に失敗した場合は例外をログに出力し、リースを無効（`None`）にしたまま起動を続行する。停止時のリース解放の失敗もログ出力のみで続行する |
| 認証・認可 | ミドルウェア（`add_middleware`）、認証用の依存関数、CORS 設定のいずれも登録していない。したがって、本アプリが公開するすべてのエンドポイントは認証・認可なしで呼び出せる |
| 備考 | FastAPI の既定設定のままインスタンスを生成しているため、`/docs`、`/redoc`、`/openapi.json` も公開される（第 5.1 節を参照）。`backend_start.bat` は `--host` を指定していない |

##### ② `__init__.py`（2 行）

`app` をパッケージとして宣言するためのファイル。内容はコメント 1 行（`# Package marker.`）のみで、処理は持たない。

---

#### (3) 本パッケージが取り扱うデータ

| データ | 区分 | 保存先 | 備考 |
|---|---|---|---|
| ループ起動・リース処理の結果 | 運用情報 | ログ | 例外の内容と警告文を出力する。個人データは含まない |

個人データ・認証情報は扱わない。ただし、上記 (2) ① のとおり公開する全エンドポイントに認証・認可の仕組みはない。

#### (4) 関連テスト・検証ツール
- `test/test_healthz.py`：`GET /healthz` が 200 と `{"status": "ok"}` を返すことを確認する
- `test/test_spotify_player.py`：`app.main.app` を `TestClient` で起動し、ルーターの登録結果を通して API を検証する（4.2 を参照）
- `lifespan()` の動作（ループとリースの起動・停止）を検証するテストはない。`test/test_playback_observation_api.py` は lifespan を伴ってアプリを起動するが、その動作は検証していない
- 検証ツール：`tools/` に本ファイルを直接対象とするものはない。起動は `backend_start.bat` で行う
- リポジトリ直下 `test/`：`test_healthz.py`（1 件）、`test_decision_api.py`（4 件）、`test_decision_latest_api.py`（6 件）、`test_observation_api.py`（4 件）、`test_playback_api.py`（5 件）、`test_playback_observation_api.py`（22 件）、`test_intervention_api.py`（11 件）（第 9 章を参照）

---

### 4.2 API 層：`app/api/`

#### (1) パッケージ概要

| 項目 | 内容 |
|---|---|
| 目的 | HTTP エンドポイントを定義し、リクエストの検証（Pydantic スキーマ）と、サービス層・リポジトリへの処理の委譲を行う。あわせて、共通のエラー応答形式を定める |
| ファイル数／行数 | 8 ファイル／600 行（このほか、本章で `app/static/player_test.html`（1,475 行）を扱う） |
| 最終変更コミット | `52d0219`（2026-08-31）。`app/static/player_test.html` は `91f9825`（2026-08-30） |
| 呼び出し元 | `main.py`（ルーターの登録）。HTTP の呼び出し元は、`tools/tension_bridge.py`（`integrations/music_decision_client.py` 経由で `/decision`、直接 `/intervention/active`）、`tools/mock_event_trigger_ui.py`（`/decision`、`/player/test` を開く URL の生成）、`app/static/player_test.html`（ブラウザから `/player/*`、`/playback/execute`、`/playback/observation/stop`、`/observation/ingest`）、`infra/config_editor/preflight.py`（`/healthz`、`/player/login` の URL 生成） |
| 永続化先 | 直接の書込みはない。書込みは `DecisionService`、`PlaybackService`、`ObservationService` に委譲する。参照のみ、リポジトリ経由で `music_recommendation_snapshot`、`music_intervention_session`、`music_intervention_transition`、`music_playback_session`、`music_playback_outcome`、`music_playback_tension_sample`（件数のみ）を読む |
| 外部通信 | `routes_player.py` のみ直接行う。TAN_recommender の `GET {RECOMMENDER_BASE_URL}/v1/spotify/player-token` を呼び出し、また `{RECOMMENDER_BASE_URL}/v1/spotify/login` へリダイレクトする。その他の外部通信はサービス層に委譲する |
| 主な設定 | `API_PREFIX`（既定 `/poc/music`）、`SPOTIFY_DEFAULT_DRIVER_ID`（既定 `driver_001`）、`RECOMMENDER_BASE_URL`（既定 `http://127.0.0.1:18090`）、`RECOMMENDER_TIMEOUT_MS`（既定 3,000 ms）、`SPOTIFY_SCOPE`、`SPOTIFY_TOKEN`（既定なし）、`AUTO_OBSERVATION_ENABLED`（既定 false）、`PLAYBACK_OBSERVATION_ENABLED`（既定 false）、`INTERVENTION_LOOP_ENABLED`（既定 false）、`OBSERVATION_FORWARD_MAX_ATTEMPTS`（既定 5）。詳細は第 6 章を参照 |

#### エンドポイントの構成

| ファイル | 担当するパス（`API_PREFIX` 以下） | 種別 |
|---|---|---|
| `routes_decision.py` | `POST /decision`、`GET /decision/latest` | 推薦判定、保存済み判定の参照 |
| `routes_playback.py` | `POST /playback/execute` | 再生指示 |
| `routes_observation.py` | `POST /observation/ingest` | 推薦後の観測（手動・自動フィードバック） |
| `routes_playback_observation.py` | `/playback/observation/*`（5 本） | 再生観測ループの制御・参照 |
| `routes_player.py` | `/player/*`（7 本） | Web 再生テスト画面とその補助 API |
| `routes_intervention.py` | `/intervention/*`（3 本、参照のみ） | 継続介入ループの状態参照 |

全一覧は第 5.1 節を参照。いずれのエンドポイントにも認証・認可の仕組みはない（4.1 を参照）。

#### エラー応答の形式

| 発生条件 | HTTP ステータス | 応答本文 |
|---|---|---|
| リクエストの検証エラー（`RequestValidationError`） | 400 | `{"error": {"code": "VALIDATION_ERROR", "message", "details": [{"field", "reason"}], "retryable": false}}` |
| 未処理の例外 | 500 | `{"error": {"code": "INTERNAL_ERROR", "message": "internal server error", "retryable": false}}` |
| ルート内で送出した `HTTPException`（`routes_player.py` の 404、409） | 404／409 | FastAPI 既定の形式 `{"detail": ...}` |

---

#### (2) ファイル別説明

##### ① `errors.py`（38 行）

| 項目 | 内容 |
|---|---|
| 役割 | アプリケーション共通の例外ハンドラーを登録する |
| 主要な公開要素 | `register_error_handlers(app)` |
| 処理概要 | ・`RequestValidationError`：各エラーの位置（`loc` を `.` で連結した文字列）と理由（`msg`）だけを `details` に詰め、HTTP 400 で返す。FastAPI 既定の 422 は使わない<br>・`Exception`：例外の内容を応答に含めず、固定文言で HTTP 500 を返す |
| 依存 | FastAPI のみ |
| 備考 | 検証エラーの応答には、入力値そのものは含めない |

##### ② `routes_decision.py`（36 行）

| 項目 | 内容 |
|---|---|
| 役割 | 推薦判定 API と、保存済み判定の参照 API |
| 主要な公開要素 | `router`、`get_service()`、`post_decision()`、`get_latest_decision()` |
| エンドポイント | `POST /decision`、`GET /decision/latest` |
| 入力 | `POST`：`MusicDecisionRequest`（コンテキスト ID、イベント種別、運転者プロファイル、現在の状態（感情・疲労・ストレス・心拍）、運転状況、環境、ポリシー制約）<br>`GET`：`context_id`（任意、1 文字以上） |
| 出力 | `MusicDecisionResponse` |
| 処理概要 | ・`POST /decision`：リクエストごとに `DecisionService` を生成し、`decide()` の結果をそのまま返す<br>・`GET /decision/latest`：`latest_decision.find_decision_response()` で保存済みの判定を探し、そのまま返す。見つからなければ 404。副作用はない。UI モジュール（`../UI/`）の解説画面が判定理由を表示するために使う |
| 依存 | `services.decision_service.DecisionService`、`infra.latest_decision`、`schemas.request_models`、`schemas.response_models` |

##### ③ `routes_playback.py`（20 行）

| 項目 | 内容 |
|---|---|
| 役割 | 再生指示 API |
| 主要な公開要素 | `router`、`get_service()`、`post_playback_execute()` |
| エンドポイント | `POST /playback/execute` |
| 入力 | `MusicPlaybackExecuteRequest`（コンテキスト ID、運転者 ID（任意）、デバイス ID、アクション（`play`／`pause`／`switch`）、楽曲 ID、ポリシー制約、冪等キー） |
| 出力 | `MusicPlaybackExecuteResponse` |
| 処理概要 | リクエストごとに `PlaybackService` を生成し、`execute()` の結果をそのまま返す |
| 依存 | `services.playback_service.PlaybackService`、`schemas.request_models`、`schemas.response_models` |

##### ④ `routes_observation.py`（20 行）

| 項目 | 内容 |
|---|---|
| 役割 | 推薦後の観測（フィードバック）登録 API |
| 主要な公開要素 | `router`、`get_service()`、`post_observation_ingest()` |
| エンドポイント | `POST /observation/ingest` |
| 入力 | `MusicObservationIngestRequest`（コンテキスト ID、観測時点（30 または 120 秒）、状態の変化量（心拍・ストレス・感情、任意）、ユーザー操作（`accept`／`skip`／`manual_change`）、再生状態、送信元（`manual`／`auto`）） |
| 出力 | `MusicObservationIngestResponse` |
| 処理概要 | リクエストごとに `ObservationService` を生成し、`ingest()` の結果をそのまま返す |
| 依存 | `services.observation_service.ObservationService`、`schemas.request_models`、`schemas.response_models` |

##### ⑤ `routes_playback_observation.py`（158 行）

| 項目 | 内容 |
|---|---|
| 役割 | 再生観測ループ（バックグラウンド処理）の状態参照と、クライアントからの補助的な通知を受け付ける。観測セッション自体はここでは開始しない |
| 主要な公開要素 | `router`、`get_repository()`、`get_observation_status()`、`post_observation_start()`、`post_observation_stop()`、`get_recent_observations()`、`get_observation_session()` |
| エンドポイント | ・`GET /playback/observation/status`：設定上の有効／無効、実行中か否か、オーナーリースの状態、最終 tick 時刻、最終エラー、バッファ中のサンプル数、転送待ち件数（`pending`／`exhausted`）、カウンタ、実行中セッションの概要を返す<br>・`POST /playback/observation/start`：入力 `track_id`。次の曲の切替をシステム起因として記録させる（`note_system_playback()`）<br>・`POST /playback/observation/stop`：入力 `end_reason`（`user_skip`／`stopped`）と `position_ms`。実行中セッションを終了させる（`report_stop()`）。`stopped` はサービスへ `pause_timeout` として渡す<br>・`GET /playback/observation/recent`：入力 `driver_id`（任意）、`limit`（1〜200、既定 20）、`window_hours`（1〜2,160、既定 24）。直近の評価結果と評価区分の分布を返す<br>・`GET /playback/observation/{play_session_id}`：セッション 1 件の詳細と評価結果、サンプル件数を返す |
| 出力 | `PlaybackObservationStatusResponse`、`PlaybackObservationActionResponse`（`accepted`／`ignored`／`disabled`）、`PlaybackObservationRecentResponse`、`PlaybackObservationSessionResponse`（`found`／`not_found`） |
| 処理概要 | プロセス内の観測サービス（`get_observation_service()`）が無い場合（観測が無効、または別インスタンスがリースを保持している待機状態）、`status` は `running=false` とリース状態を返し、`start`／`stop` は `result="disabled"` を返す。`recent` と `{play_session_id}` は DB からの参照のため、観測サービスの有無にかかわらず応答する |
| 依存 | `infra.repositories.playback_observation_repository`、`infra.owner_lease`、`infra.settings`、`services.playback_observation.service`、`schemas.playback_observation_models` |
| 永続化 | 参照のみ（`music_playback_session`、`music_playback_outcome`、`music_playback_tension_sample` の件数） |

##### ⑥ `routes_player.py`（173 行）

| 項目 | 内容 |
|---|---|
| 役割 | ブラウザ上の Web 再生テスト画面（`app/static/player_test.html`）と、その画面が使う補助 API を提供する |
| 主要な公開要素 | `router`、`PLAYER_TEST_HTML`（HTML ファイルのパス）、`REQUIRED_WEB_PLAYBACK_SCOPES`（`streaming`、`user-read-email`、`user-read-private`）、`get_service()`、各エンドポイント関数 |
| エンドポイント | ・`POST /player/resolve`：入力 `SpotifyTrackResolveRequest`（曲名、アーティスト、アルバム、市場、件数）。`SpotifyPlayerService.resolve_track()` で楽曲を検索し、`matched`／`not_found`／`mocked` を返す<br>・`GET /player/test`：`app/static/player_test.html` を `FileResponse` で返す<br>・`GET /player/config`：`AUTO_OBSERVATION_ENABLED` の値を返す<br>・`GET /player/latest-recommendations`：入力 `context_id`（任意）。最新、または指定コンテキストの推薦結果を返す<br>・`GET /player/token`：入力 `driver_id`（任意）。Spotify Web Playback SDK 用のアクセストークンを返す<br>・`GET /player/login`：入力 `driver_id`、`return_url`（任意）。TAN_recommender のログイン画面へ 302 でリダイレクトする<br>・`GET /player/callback`：「認可処理は推薦サービスに移った」旨の固定 HTML を返す。受け取った `code`、`state`、`error` は使用しない |
| 主な判定規則 | ・`latest-recommendations`：`context_id` 指定時は DB（`music_recommendation_snapshot`）を検索し、無ければプロセス内に保持した最新の判定結果（`latest_decision_store`）のコンテキスト ID が一致する場合に限りそれを使う。未指定時は DB の最新、無ければプロセス内の最新を使う。どちらも無ければ 404<br>・`token`：まず TAN_recommender の `/v1/spotify/player-token` に `driver_id` を付けて問い合わせ、`available=true` ならその結果を使う。通信エラー（`httpx.HTTPError`）の場合や利用不可の場合は、環境変数 `SPOTIFY_TOKEN` を使う（`source="static_env"`）。どちらも無ければ 404<br>・取得したトークンのスコープに `REQUIRED_WEB_PLAYBACK_SCOPES` が不足している場合は 409（`SPOTIFY_SCOPE_MISSING`、不足スコープと付与済みスコープを含む）を返す。ただし `source="static_env"` でスコープ情報が無い場合は検査しない<br>・`login`：`driver_id`（未指定時は `SPOTIFY_DEFAULT_DRIVER_ID`）、`return_url`（未指定時は `/player/test` の URL）、`SPOTIFY_SCOPE`、`show_dialog=true`、`force_reauthorize=true` をクエリに付ける |
| 出力 | `SpotifyTrackResolveResponse`、HTML ファイル、`PlayerConfigResponse`、`LatestRecommendationsResponse`、`SpotifyPlayerTokenResponse`（`access_token`、`token_type`、`scope`、`expires_in`、`source` を含む）、リダイレクト応答、固定 HTML |
| 依存 | `infra.settings`、`infra.latest_decision`（`find_decision_response()`）、`services.spotify_player_service`、`schemas.player_models`、`httpx` |
| 外部通信 | TAN_recommender `GET /v1/spotify/player-token`（タイムアウト `RECOMMENDER_TIMEOUT_MS`、既定 3,000 ms）。`/player/resolve` はサービス経由で Spotify Web API を利用する |
| 障害時の挙動 | TAN_recommender への問合せが失敗した場合は例外を握りつぶし、`SPOTIFY_TOKEN` による代替に進む |
| 備考 | `/player/token` は Spotify のアクセストークンを応答本文で返す。本 API に認証はないため、到達できる呼び出し元であれば取得できる |

##### ⑦ `routes_intervention.py`（169 行）

| 項目 | 内容 |
|---|---|
| 役割 | 継続介入ループの状態を参照する API。セッションの更新は一切行わない |
| 主要な公開要素 | `router`、`get_repository()`、`get_active_intervention()`、`get_intervention_metrics()`、`get_intervention_transitions()` |
| エンドポイント | ・`GET /intervention/active`：入力 `driver_id`（任意。未指定時は `SPOTIFY_DEFAULT_DRIVER_ID`）。その運転者に実行中の介入があるかと、その概要（`InterventionSummary`）を返す<br>・`GET /intervention/metrics`：入力 `window_hours`（1〜2,160、既定 24）。プロセス内の実行時の集計（`coordinator.status()`）と、DB の監査記録から集計した件数を返す<br>・`GET /intervention/{intervention_id}/transitions`：入力 `limit`（1〜1,000、既定 200）。介入セッションの状態遷移の監査記録を時刻順に返す |
| 出力 | `InterventionActiveResponse`（`enabled`、`active`、`driver_id`、`intervention`、`shadow`）、`InterventionMetricsResponse`、`InterventionTransitionsResponse`（`found`／`not_found`／`disabled`） |
| 処理概要 | ループの有効判定は、プロセス内の `coordinator` があればその `enabled`、無ければ設定 `INTERVENTION_LOOP_ENABLED` を使う。無効の場合は DB を参照せず、`enabled=false`（遷移一覧では `result="disabled"`）を返す。`coordinator` が無い場合（待機インスタンス等）、`shadow` は true、`runtime` は空として返す |
| 依存 | `infra.repositories.intervention_repository`、`infra.settings`、`services.intervention.coordinator`、`schemas.intervention_models` |
| 永続化 | 参照のみ（`music_intervention_session`、`music_intervention_transition`） |
| 備考 | `/intervention/active` の概要には Fusion サンプルの生値は含めないが、Fusion の平均値（基準値・現在値）と目標帯との距離を含む。遷移一覧には評価窓の詳細（`fusion_window_json`：窓の平均、有効サンプル数、カバレッジ率等）を含む |

##### ⑧ `__init__.py`（2 行）

`app.api` をパッケージとして宣言するためのファイル。内容はコメント 1 行（`# Package marker.`）のみで、処理は持たない。

##### ⑨ `app/static/player_test.html`（1,475 行）

| 項目 | 内容 |
|---|---|
| 役割 | ブラウザで動作する Web 再生の検証画面（HTML／CSS／JavaScript を 1 ファイルに含む）。最新の推薦結果を表示し、Spotify Web Playback SDK で再生し、フィードバックを送信する |
| 配信方法 | 静的ファイルのマウント（`StaticFiles`）は使っていない。`routes_player.py` の `GET {API_PREFIX}/player/test` が `FileResponse` で返す |
| 入力 | URL クエリ：`driver_id`（運転者 ID 欄の初期値。既定 `driver_001`）、`context_id`（読み込む推薦のコンテキスト）、`autoplay`（`1`／`true`／`yes` で読込み後に自動再生）。画面上の入力：運転者 ID、楽曲 URI、コンテキスト ID、観測の各値（観測時点、ユーザー操作、心拍・ストレス・感情の変化量、再生位置） |
| 呼び出す API | `GET /player/config`、`GET /player/latest-recommendations`、`GET /player/token`、`/player/login`（リンク）、`POST /playback/execute`、`POST /playback/observation/stop`、`POST /observation/ingest`。接頭辞は JavaScript 内で `/poc/music` に固定している |
| 処理概要 | ・読込み時に設定と最新の推薦を取得し、推薦一覧と「再生中」の曲を表示する<br>・再生ボタン等の操作時に、トークンを取得して SDK プレーヤー（名前 `TAN Test Web Player`）を接続し、`/playback/execute` で再生・一時停止を指示する。再生開始後も一時停止のままなら SDK の `resume`、再指示を試み、それでも再生されなければ音声有効化ボタンを表示する<br>・「次の曲」操作時と「別の曲へ」フィードバック時は、SDK のデバイスが接続済みであれば、先に `/playback/observation/stop`（`user_skip`）を送ってから推薦一覧の次の曲を再生する。推薦一覧が空の場合の前後移動は SDK の `nextTrack`／`previousTrack` で行い、API は呼ばない<br>・「心地よい」「別の曲へ」ボタンは、再生位置に近い観測時点（75 秒未満なら 30、以上なら 120）で `/observation/ingest`（`source=manual`）を送信する<br>・`AUTO_OBSERVATION_ENABLED=true` の場合、再生開始から 30 秒後と 120 秒後に、SDK の再生状態から `accept`／`skip`／`manual_change` を判定して自動送信する（`source=auto`）。同じ時点に運転者が回答済みの場合は送信しない |
| 外部通信 | ブラウザが `https://sdk.scdn.co/spotify-player.js`（Spotify Web Playback SDK）を読み込み、SDK を通じて Spotify と通信する |
| 永続化 | なし。アクセストークンは JavaScript の変数にのみ保持し、ブラウザのストレージには保存しない |
| 備考 | 画面内のログ欄（詳細設定内）には、デバイス ID、楽曲 URI、推薦内容、API 応答を表示する。トークンについては取得元・有効期限・スコープのみを表示し、トークン値は表示しない |

---

#### (3) 本パッケージが取り扱うデータ

| データ | 区分 | 保存先 | 備考 |
|---|---|---|---|
| 運転者 ID（`driver_id`） | 個人を識別し得る情報 | 本層では保存しない（サービス層で保存） | `/decision`、`/playback/execute` の入力、`/player/*` と `/intervention/active` 等のクエリ、`/intervention/active`・`/playback/observation/*` の応答、TAN_recommender へのクエリとリダイレクト URL に含まれる |
| 年齢帯、音楽・運転の嗜好 | 個人に関する情報 | 本層では保存しない | `/decision` の入力（`user_profile`） |
| 心拍数、感情・疲労・ストレスのスコア、およびその変化量 | 生体由来データ | 本層では保存しない | `/decision`、`/observation/ingest` の入力 |
| Fusion レベルの統計値（基準値・現在値の平均、目標帯との距離、評価窓の平均・サンプル数）、再生観測の評価値 | 生体由来データ | 参照のみ（intervention / playback 系テーブル） | `/intervention/*`、`/playback/observation/recent`・`/{play_session_id}` の応答に含まれる。サンプルの生値は返さない |
| 運転状況（道路種別、速度、交通量、連続運転時間）、環境（天候、現地時刻） | 運転状況 | 本層では保存しない | `/decision` の入力 |
| 再生デバイス ID（`device_id`） | 端末識別子 | 本層では保存しない | `/playback/execute` の入力。テスト画面のログ欄に表示する |
| Spotify アクセストークン、スコープ | 認証情報・トークン | 保存しない | `/player/token` の応答本文で返す。テスト画面では変数にのみ保持する |
| オーナーリースの所有者 ID（ホスト名・プロセス ID を含む） | 運用情報（ホスト識別子） | 参照のみ | `/playback/observation/status` の応答に含まれる |
| 楽曲 ID、推薦結果 | 一般情報 | 参照のみ（`music_recommendation_snapshot`） | |

本層のファイルはログを出力しない（ログ出力はサービス層以下で行う）。また、いずれのエンドポイントにも認証・認可の仕組みはない。

#### (4) 関連テスト・検証ツール
- `test/test_spotify_player.py`：`/player/resolve`（トークン無しでのモック応答）、`/player/test`（HTML の配信と主要要素）、`/player/latest-recommendations`、`/player/token`（未認可時の 404、スコープ不足時の 409）、`/player/login`（302 とクエリ内容）、`/playback/execute`（トークン無しでのモック成功）を検証する
- `test/test_mock_event_trigger_ui.py`：`tools/mock_event_trigger_ui.py` が生成する `/poc/music/player/test?...` の URL を検証する
- 検証ツール：`tools/mock_event_trigger_ui.py`（`/decision` への送信とテスト画面の起動）、`tools/tension_bridge.py`（`/decision` への送信、`/intervention/active` の参照）
- リポジトリ直下 `test/`：`test_decision_api.py`（4 件）、`test_decision_latest_api.py`（6 件）、`test_observation_api.py`（4 件）、`test_playback_api.py`（5 件）、`test_playback_observation_api.py`（22 件）、`test_intervention_api.py`（11 件）、`test_intervention_metrics.py`（15 件）（第 9 章を参照）

### 4.3 サービス層：`app/services/`

サービス層は、次の 5 つのグループに分けて説明する。4.3.1 推薦判定、4.3.2 再生制御、4.3.3 観測・フィードバック、4.3.4 継続介入ループ、4.3.5 ループ実行基盤。

### 4.3.1 推薦判定：`app/services/`（decision_service.py ほか）

#### (1) グループ概要

| 項目 | 内容 |
|---|---|
| 目的 | 運転者の状態・運転状況から目標効果（`calm_down` または `refresh_up`）を決め、推薦サービスに候補曲を問い合わせて `/decision` の応答を組み立てる。あわせて、TAN_tension の Fusion レベルから推薦要求を生成するための判定部品（トリガー判定、要求への変換）を提供する |
| ファイル数／行数 | 5 ファイル／852 行（`decision_service.py`、`rule_engine.py`、`tension_decision_mapper.py`、`tension_bridge_policy.py`、`__init__.py`） |
| 最終変更コミット | `5cef254`（2026-09-01） |
| 呼び出し元 | `api/routes_decision.py`（`POST /poc/music/decision`）、`tools/tension_bridge.py`（`tension_bridge_policy`、`tension_decision_mapper`）、`services/playback_observation/service.py` および `tools/fusion_coverage_probe.py`（`is_actionable()`） |
| 永続化先 | `music_recommendation_snapshot`、`music_recommendation_item`（`RecommendationRepository` 経由）。介入セッションの作成は `InterventionStarter` に委譲する（4.3.4 を参照）。直近の応答はプロセス内メモリ（`latest_decision_store`）にも保持する |
| 外部通信 | TAN_recommender（`MusicRecommenderClient.decide()` を経由。4.3.5 を参照）。`rule_engine.py`、`tension_decision_mapper.py`、`tension_bridge_policy.py` は外部通信を行わない |
| 主な設定 | `RECOMMENDER_BASE_URL`（既定 `http://127.0.0.1:18090`）、`RECOMMENDER_TIMEOUT_MS`（既定 3000）、`OBSERVATION_BASELINE_WINDOW_SEC`（ベースライン算出窓、既定 30.0）。トリガー判定の閾値は運転者コンテキスト設定ファイル（`TENSION_DRIVER_CONTEXT_FILE`、既定 `config/tension_driver_context.json`）の `trigger_policy` で与える。詳細は第 6 章を参照 |

#### 処理の流れ（`/decision`）

```
routes_decision ──► DecisionService.decide()
                       ├─ RuleEngine.evaluate()                 目標効果と危険場面を判定
                       ├─ _baseline()                           直前の Fusion 平均を取得（観測サービスのプリロールバッファ）
                       ├─ InterventionStarter.evaluate_trigger()  実行中の介入によるトリガー抑止の判定（4.3.4）
                       ├─ MusicRecommenderClient.decide()       TAN_recommender に候補を問い合わせる
                       ├─ 応答の組立て（自動再生の可否、トレース）
                       ├─ latest_decision_store.save() / RecommendationRepository.save_snapshot_and_items()
                       └─ InterventionStarter.open()            介入セッションの開始（抑止時は行わない。4.3.4）
```

---

#### (2) ファイル別説明

##### ① `decision_service.py`（358 行）

| 項目 | 内容 |
|---|---|
| 役割 | `/decision` の本体。ルール判定、推薦サービスへの問い合わせ、応答の組立て、記録、介入セッションの開始までを 1 回の呼び出しで行う |
| 主要な公開要素 | `DecisionService`（`decide()`）、`_normalize_candidate_source_tag()`（候補ソース名の正規化。テスト対象）、`_effect_arm_rule_hit()` |
| 入力 | `MusicDecisionRequest`（運転者プロファイル、現在状態、運転状況、環境、ポリシー制約、実行モード） |
| 出力 | `MusicDecisionResponse`（目標効果と理由、信頼度、音楽戦略、推薦曲リスト、再生アクション、`degraded` フラグ、トレース） |
| 処理概要 | ①`RuleEngine` で目標効果と `unsafe_scene` を判定する ②観測サービスから直前の Fusion 平均（ベースライン）を取得する。観測が無効の場合は値なし（件数 0）とする ③実行中の介入があるかを `InterventionStarter.evaluate_trigger()` で確認する ④`RecommendationDecideRequest`（候補数の上限 3）を組み立てて TAN_recommender に問い合わせる ⑤目標効果に応じた音楽戦略を設定する（`calm_down`：テンポ 60〜85、エネルギー low、`high_arousal_edm` を回避。`refresh_up`：テンポ 90〜115、エネルギー medium） ⑥自動再生の可否を決め、応答を組み立てる ⑦直近の応答をメモリに保存し、DB に記録する ⑧抑止されていなければ介入セッションを開始する |
| 主な判定規則 | ・自動再生は「`execution_mode` が `autoplay`」かつ「`autoplay_allowed` が true」の場合に限る<br>・`unsafe_scene` が真の場合、推薦曲がない場合、および介入中で抑止された場合は自動再生を行わない（`action="none"`）<br>・再生対象は推薦結果の先頭の曲とする<br>・推薦曲が 0 件の場合は `degraded=true` とする<br>・トレースの `rule_hits` には `unsafe_scene`、`strategy:{戦略名}`、`candidate_source:{正規化後のソース名}`、A/B 群（`effect_arm:control` または `effect_arm:treatment`。推薦側の個人化が無効の場合は付けない）、抑止判定の結果を記録する<br>・候補ソース名は小文字化し、英数字と `._:-` 以外を `_` に置き換えて 64 文字に切り詰める。空の場合は `none` とする |
| 依存 | `rule_engine`、`music_recommender_client`、`intervention.starter`、`playback_observation.service`（`get_observation_service()`）、`infra.settings`、`infra.latest_decision`、`RecommendationRepository`、`schemas.request_models` / `response_models` / `recommender_service_models` |
| 永続化 | `music_recommendation_snapshot`（応答全体とトレースを JSONB で保存。`context_id` 単位で上書き）、`music_recommendation_item`（推薦曲ごとの順位・スコア・選択有無）。介入セッションは `InterventionStarter.open()` が作成する（4.3.4） |
| 外部通信 | TAN_recommender（`POST {RECOMMENDER_BASE_URL}/v1/recommendations/decide`。`MusicRecommenderClient` 経由） |
| 障害時の挙動 | ・推薦サービスの失敗時は例外を捕捉し、推薦曲 0 件、信頼度 0.35、`degraded=true` の応答を返す。トレースの状態はタイムアウトの場合 `timeout`、それ以外は `error` とし、理由に `remote recommender {状態}: degraded` を追加する<br>・DB への記録、介入の抑止判定、介入セッションの開始に失敗した場合は警告ログを出して処理を続行し、応答には影響させない（抑止判定の失敗は「抑止しない」として扱う） |
| 備考 | ・本サービスは再生指示を送らない。`playback_action` は応答として返すのみであり、実際の再生は呼び出し側が `/playback/execute` で行う<br>・ベースラインは推薦サービスへの問い合わせ前に取得する<br>・トレースの `tool_calls` は 3 件（`candidate_provider.{ソース名}`、`llm.rank_tracks`、`recommender.rerank`）を固定で出力し、状態はすべて推薦サービス呼び出しの結果と同じ値、`latency_ms` は常に 0 とする |

##### ② `rule_engine.py`（29 行）

| 項目 | 内容 |
|---|---|
| 役割 | 推薦要求の内容から目標効果と危険場面を判定する純粋ロジック |
| 主要な公開要素 | `RuleEngine`（`evaluate()`） |
| 入力 | `MusicDecisionRequest` |
| 出力 | 目標効果（`calm_down` または `refresh_up`）、判定理由のリスト、`unsafe_scene`（真偽値） |
| 主な判定規則 | ・ストレススコアが 0.6 以上、または感情ラベルが `anxious` の場合は `calm_down`<br>・上記に該当せず、疲労スコアが 0.6 以上、または連続運転時間が 90 分以上の場合は `refresh_up`<br>・いずれにも該当しない場合は `calm_down`（理由は `default to calm profile`）<br>・道路種別が `highway`、天候が `clear` 以外、交通密度が `high` のすべてを満たす場合に `unsafe_scene` を真とする |
| 依存 | `schemas.request_models.MusicDecisionRequest` のみ |
| 永続化／外部通信 | なし |

##### ③ `tension_decision_mapper.py`（96 行）

| 項目 | 内容 |
|---|---|
| 役割 | TAN_tension の運転者状態スナップショットを、`/decision` に送る `MusicDecisionRequest` に変換する |
| 主要な公開要素 | `build_tension_decision_request()`、`make_tension_context_id()`、`tension_field_source_manifest()`、`TensionDecisionMappingError` |
| 入力 | `TensionDriverState`（スナップショット）、`TensionDriverContextConfig`（運転者コンテキスト設定）、評価時刻（UTC、タイムゾーン付き）、ローカル時刻（任意） |
| 出力 | `MusicDecisionRequest`（`event_type="stress_high"`、`intent="music_mood_regulation"` 固定） |
| 処理概要 | ・`context_id` は `ctx-tension-{TAN_tension のセッション ID（16 進）}-{シーケンス番号}` とする<br>・ストレススコアは Fusion レベルを設定ファイルの `fusion_to_stress` で変換した値とする<br>・感情、疲労スコア、心拍数は設定ファイルの代替値（`fallback_current_state`）を用いる<br>・運転者プロファイル、運転状況、環境、実行モード、ポリシー制約は設定ファイルの値を用いる<br>・ローカル時刻が指定されない場合は、実行環境のローカル時刻（`HH:MM`）を用いる |
| 主な判定規則 | セッション ID がない、Fusion レベルがない、`fusion_to_stress` に該当レベルがない、評価時刻にタイムゾーンがない、変換結果が `MusicDecisionRequest` の検証に通らない場合は `TensionDecisionMappingError` を送出する |
| 依存 | `integrations.tension_config`、`schemas.request_models`、`schemas.tension_models` |
| 永続化／外部通信 | なし |
| 備考 | `tension_field_source_manifest()` は、要求の各項目の値の出所（TAN_tension 由来か設定ファイル由来か）を返す。`tools/tension_bridge.py` が起動時のログ出力に用いる |

##### ④ `tension_bridge_policy.py`（367 行）

| 項目 | 内容 |
|---|---|
| 役割 | TAN_tension のスナップショットについて、利用可否の判定、重複・順序の検出、推薦トリガーを発行するかの判定を行う純粋ロジック |
| 主要な公開要素 | `is_actionable()`、`ActionableResult`、`TensionSnapshotTracker`（`observe()`）、`TensionTriggerEvaluator`（`evaluate()`、`commit_attempt()`）、`TensionBridgeState`、`TensionObservationResult`、`TensionTriggerResult` |
| 入力 | `TensionDriverState`（スナップショット）、許容する最大経過秒数、トリガーポリシー（`TensionTriggerPolicy`）、現在時刻 |
| 出力 | 利用可否と理由（`actionable`、`not_realtime`、`status_not_valid`、`not_live`、`not_running`、`fusion_invalid`、`fusion_missing`、`snapshot_stale`）、観測結果（基準取得、重複、順序逆転など）、トリガー判定結果（発行有無、理由、Fusion レベル） |
| 主な判定規則 | ・利用可とするのは、モードが `realtime`、計測状態が `valid`、ライブかつ計測中、Fusion の品質が有効、Fusion レベルがあり、経過秒数が「スナップショット側の失効秒数」と「許容最大経過秒数」の小さい方以下の場合に限る<br>・起動直後の最初のスナップショット、および TAN_tension のセッションが切り替わった最初のスナップショットは基準とし、通常の処理対象にしない。セッション切替時はトリガー状態をすべて初期化する<br>・同じシーケンス番号は `duplicate`、小さいシーケンス番号は `out_of_order` として処理しない<br>・Fusion レベルが入場閾値（`enter_fusion_level`）以上の状態が `consecutive_samples` 回（既定 2）続いた場合に `entered_high` としてトリガーを発行する<br>・高ストレス状態の継続中にレベルが前回の最高値を上回った場合は `escalated` として発行する（`emit_on_escalation`、既定 true）<br>・前回の発行から `cooldown_sec`（既定 60 秒）が経過していない場合は保留とし、経過後に発行する<br>・退出閾値（`exit_fusion_level`）以下が `consecutive_samples` 回続いた場合に回復とみなし、状態を解除する。入場閾値と退出閾値の間はヒステリシスとして状態を維持する<br>・起動時点で既に高ストレスの場合、`emit_on_startup_high`（既定 false）が偽であれば発行しない<br>・入場閾値または退出閾値が未設定の場合は発行しない（`trigger_not_configured`） |
| 依存 | `integrations.tension_config.TensionTriggerPolicy`、`schemas.tension_models.TensionDriverState` |
| 永続化／外部通信 | なし（状態はプロセス内メモリの `TensionBridgeState` に保持する） |
| 備考 | `commit_attempt()` は発行を試みた時刻とレベルを記録し、送信に成功した場合に限り送信済みの値も更新する。クールダウンは試行時刻を基準とする |

##### ⑤ `__init__.py`（2 行）

コメント（`# Package marker.`）のみを含む、パッケージを宣言するためのファイル。

---

#### (3) 本グループが取り扱うデータ

| データ | 区分 | 保存先 | 備考 |
|---|---|---|---|
| 運転者 ID（`driver_id`） | 個人を識別し得る情報 | `music_recommendation_snapshot`、TAN_recommender への送信、介入セッション（4.3.4） | `tension_decision_mapper` では設定ファイルの値を用いる |
| 年齢帯（`age_band`） | 個人に関する情報 | 保存しない（推薦要求の一部として受け取る） | `tension_decision_mapper` では設定ファイルの値を用いる |
| ストレス・疲労・感情スコア、心拍数 | 生体由来データ | TAN_recommender への送信、介入セッションの metadata（トリガー時の推薦要求として保存。4.3.4） | `music_recommendation_snapshot` には保存しない |
| Fusion レベル、ベースライン（直前の Fusion 平均） | 生体由来データ | ベースラインは介入セッション（4.3.4）。`tension_bridge_policy` ではプロセス内メモリのみ | |
| TAN_tension のセッション ID、シーケンス番号 | 計測セッションの識別子 | `context_id` に含めて `music_recommendation_snapshot` に保存 | |
| 音楽嗜好（好み・苦手なジャンル、よく聴くアーティスト） | 個人の嗜好 | TAN_recommender への送信。応答の音楽戦略（ジャンル）として `music_recommendation_snapshot.response_json` に保存 | |
| 運転状況・環境（道路種別、交通密度、速度、連続運転時間、天候、車室モード、ローカル時刻） | 運転状況 | TAN_recommender への送信、介入セッションの metadata（4.3.4） | |
| 推薦結果（楽曲 ID、曲名、アーティスト、スコア、推薦理由） | 一般情報 | `music_recommendation_snapshot`、`music_recommendation_item`、プロセス内メモリ（`latest_decision_store`） | |

ログには `context_id` と例外メッセージを出力する。運転者 ID や生体由来データは本グループのログには出力しない。認証情報・トークンは扱わない。

#### (4) 関連テスト・検証ツール
- `test/test_normalize_candidate_source.py`：`_normalize_candidate_source_tag()` の正規化（既知の値の維持、記号の置換、空文字の `none` 化）を検証する
- `tools/tension_bridge.py`：`tension_bridge_policy` と `tension_decision_mapper` を用いて TAN_tension をポーリングし、`/decision` に推薦要求を送る（ドライラン可）
- `tools/fusion_coverage_probe.py`：`is_actionable()` を用いて TAN_tension のスナップショットの利用可否を集計する
- `tools/mock_event_trigger_ui.py`：模擬イベントから `MusicDecisionRequest` を作り、`/poc/music/decision` に送信する UI（`test/test_mock_event_trigger_ui.py` が要求の生成を検証する）
- リポジトリ直下 `test/`：`test_rule_engine.py`（12 件）、`test_normalize_candidate_source.py`（6 件）、`test_decision_service.py`（19 件）、`test_intervention_suppression.py`（21 件）、`test_tension_bridge_policy.py`（14 件）、`test_tension_decision_mapper.py`（5 件）、`test_music_decision_client.py`（6 件）（第 9 章を参照）

---

### 4.3.2 再生制御：`app/services/`（playback_service.py ほか）

#### (1) グループ概要

| 項目 | 内容 |
|---|---|
| 目的 | 再生指示（再生・切替・一時停止）を Spotify に送る。また、Web Playback SDK 用の楽曲検索とアクセストークンの取得を提供する |
| ファイル数／行数 | 2 ファイル／157 行（`playback_service.py`、`spotify_player_service.py`） |
| 最終変更コミット | `e7e69db`（2026-10-07） |
| 呼び出し元 | `api/routes_playback.py`（`POST /poc/music/playback/execute`）、`services/loop_runtime.py`（介入ループの `InterventionExecutor` に `PlaybackService` を渡す。4.3.4 を参照）、`api/routes_player.py`（`POST /poc/music/player/resolve`、`GET /poc/music/player/token`） |
| 永続化先 | なし（冪等キーはプロセス内メモリに保持する） |
| 外部通信 | Spotify Web API（`PlayerClient` / `SpotifyClient` 経由）、TAN_recommender（運転者ごとの Spotify アクセストークンの取得。`RecommenderSpotifyTokenClient` 経由） |
| 主な設定 | `SPOTIFY_BASE_URL`（既定 `https://api.spotify.com/v1`）、`SPOTIFY_TOKEN`（静的アクセストークン、既定なし、機密）、`SPOTIFY_DEFAULT_DRIVER_ID`（既定 `driver_001`）、`RECOMMENDER_BASE_URL`、`RECOMMENDER_TIMEOUT_MS`。詳細は第 6 章を参照 |

---

#### (2) ファイル別説明

##### ① `playback_service.py`（96 行）

| 項目 | 内容 |
|---|---|
| 役割 | 再生指示を検証し、冪等性を確保したうえでプレーヤーに送る |
| 主要な公開要素 | `PlaybackService`（`execute()`） |
| 入力 | `MusicPlaybackExecuteRequest`（`context_id`、`driver_id`、`device_id`、`action`（`play`、`switch`、`pause`）、`track_id`、`autoplay`、ポリシー制約、冪等キー）、任意で `SystemPlaybackBinding`（介入ループからの指示であることを観測側に伝える情報） |
| 出力 | `MusicPlaybackExecuteResponse`（結果 `ok`、`failed`、`skipped_by_policy`、プロバイダの状態、実行したアクション、遅延、メッセージ、冪等キー） |
| 処理概要 | ①冪等キーを確保する。キーの指定がない場合は `{context_id}:{action}:{track_id}` とする ②`play`、`switch` で `track_id` がない場合は失敗を返す ③自動再生がポリシーで禁止されているのに `autoplay=true` の場合は `skipped_by_policy` を返す ④`play`、`switch` の場合は、システムによる再生であることを観測サービスに通知する（観測が有効な場合のみ） ⑤`PlayerClient` で再生・切替・一時停止を指示する |
| 冪等性 | 同じキーは 120 秒間受け付けず、`idempotency conflict` として失敗を返す。キーの記録はモジュール単位のプロセス内メモリ（`InMemoryIdempotencyStore`）であり、プロセス間では共有しない |
| 依存 | `adapters.player_client.PlayerClient`、`infra.idempotency`、`playback_observation.service`（`get_observation_service()`、`SystemPlaybackBinding`）、`schemas.request_models` / `response_models` |
| 外部通信 | `PlayerClient` を経由して、①TAN_recommender から運転者の Spotify アクセストークンを取得し（`GET {RECOMMENDER_BASE_URL}/v1/spotify/player-token`）、②Spotify Web API に再生・一時停止を指示する（`PUT {SPOTIFY_BASE_URL}/me/player/play`、`/me/player/pause`）。`switch` は `play` と同じ処理である |
| 障害時の挙動 | ・トークンの取得に失敗した場合は `SPOTIFY_TOKEN` を用いる。どちらもない場合は Spotify に送信せず、成功（`mock playback started` など）を返す<br>・Spotify の応答が 204 以外、タイムアウト（5 秒）、通信エラーの場合は `result="failed"` を返す。例外は送出しない |
| 備考 | 冪等キーは検証前に確保するため、検証で失敗した指示や Spotify で失敗した指示でも、同じキーでの再送は 120 秒間受け付けない |

##### ② `spotify_player_service.py`（61 行）

| 項目 | 内容 |
|---|---|
| 役割 | 曲名・アーティスト名から Spotify の楽曲を検索する。また、TAN_recommender からトークンを取得できない場合の代替として、静的トークンを返す |
| 主要な公開要素 | `SpotifyPlayerService`（`resolve_track()`、`get_web_playback_token()`） |
| 入力 | `SpotifyTrackResolveRequest`（曲名、アーティスト、アルバム、市場（既定 `JP`）、件数（既定 5、最大 20）） |
| 出力 | `SpotifyTrackResolveResponse`（結果 `matched`、`mocked`、`not_found`、選択した楽曲、候補一覧）、`SpotifyPlayerTokenResponse`（利用可否、アクセストークン、取得元 `static_env` または `none`） |
| 処理概要 | ・`resolve_track()`：Spotify の検索 API に問い合わせ、先頭の候補を選択する。曲名・アーティスト・アルバムで見つからず、アーティストが指定されている場合は、曲名のみで再検索する（`SpotifyClient` 側の処理）。`SPOTIFY_TOKEN` が未設定の場合は Spotify に問い合わせず、模擬の楽曲情報を返す<br>・`get_web_playback_token()`：`SPOTIFY_TOKEN` が設定されていればその値を返し、なければ利用不可を返す |
| 依存 | `adapters.spotify_client.SpotifyClient`、`infra.settings`、`schemas.player_models` |
| 外部通信 | Spotify Web API（`GET {SPOTIFY_BASE_URL}/search`、タイムアウト 3 秒） |
| 障害時の挙動 | 検索時の HTTP エラーやタイムアウトは捕捉せず、呼び出し元に送出する（API 層の共通エラーハンドラにより 500 応答となる） |
| 備考 | ・楽曲検索には `SPOTIFY_TOKEN` のみを用い、TAN_recommender が管理する運転者ごとのトークンは用いない<br>・`get_web_playback_token()` が返すトークンは、`GET /poc/music/player/token` の応答本文として呼び出し元のブラウザに渡される |

---

#### (3) 本グループが取り扱うデータ

| データ | 区分 | 保存先 | 備考 |
|---|---|---|---|
| 運転者 ID（`driver_id`） | 個人を識別し得る情報 | 保存しない | トークン取得時に TAN_recommender へのクエリパラメータとして送信する。未指定時は `SPOTIFY_DEFAULT_DRIVER_ID` を用いる |
| 再生デバイス ID（`device_id`） | 端末識別子 | 保存しない | Spotify へのクエリパラメータとして送信する |
| Spotify アクセストークン（TAN_recommender から取得） | 認証情報 | 保存しない（呼び出しごとにメモリ上でのみ扱う） | Spotify への `Authorization` ヘッダに付与する |
| Spotify 静的トークン（`SPOTIFY_TOKEN`） | 認証情報 | 環境変数（`.env`） | `/player/token` の応答本文に含めて返す |
| 楽曲 ID、検索語（曲名・アーティスト・アルバム） | 一般情報 | 冪等キー（楽曲 ID を含む）をプロセス内メモリに 120 秒保持 | 検索語は Spotify に送信する |

本グループはログを出力しない。

#### (4) 関連テスト・検証ツール
- `test/test_spotify_player.py`：
  - `test_player_resolve_returns_mock_track_without_spotify_token`：トークン未設定時に `resolve_track()` が模擬の楽曲を返すことを検証する
  - `test_playback_execute_keeps_mock_success_without_spotify_token`：トークン未設定時に `/playback/execute` が成功（`mock playback started`）を返すことを検証する
  - `test_player_token_returns_404_when_not_authorized` ほか：`/player/token` の応答を検証する（`api/routes_player.py` が対象。トークンがない場合に `get_web_playback_token()` の結果が使われる）
- 検証ツール：本グループを直接対象とするものはない
- リポジトリ直下 `test/`：`test_playback_service.py`（9 件）、`test_playback_api.py`（5 件）（第 9 章を参照）

---

### 4.3.3 観測・フィードバック：`app/services/`（observation_service.py、feedback_engine.py、playback_observation/）

#### (1) パッケージ概要

| 項目 | 内容 |
|---|---|
| 目的 | 推薦した楽曲の再生中に運転者の緊張度（Fusion レベル）を一定間隔で観測し、再生終了時に効果を採点して保存・転送する。あわせて、クライアントから送られる観測イベント（受容・スキップ・手動変更）をフィードバックとして保存し、推薦サービスへ転送する |
| ファイル数／行数 | 7 ファイル／1,805 行 |
| 最終変更コミット | `10c7bb9`（2026-09-01） |
| 呼び出し元 | `api/routes_observation.py`（`POST /observation/ingest`）、`services/loop_runtime.py`（再生観測の組立て・起動・停止、介入ループの接続）、`api/routes_playback_observation.py`（状態参照・開始通知・停止通知 API）、`services/playback_service.py`（システムによる再生の通知）、`services/decision_service.py`（介入開始時のベースライン取得）、`services/intervention/`（`coordinator.py`、`executor.py`、`goal.py`。4.3.4 を参照） |
| 永続化先 | `music_feedback_event`（`FeedbackRepository` 経由）、`music_playback_session`、`music_playback_tension_sample`、`music_playback_outcome`（`PlaybackObservationRepository` 経由）。参照のみ：`music_recommendation_snapshot`、`music_recommendation_item` |
| 外部通信 | TAN_tension（緊張度の取得）、Spotify Web API（再生状態の取得。アクセストークンは TAN_recommender から取得）、TAN_recommender（フィードバックおよび効果測定結果の転送） |
| 主な設定 | `PLAYBACK_OBSERVATION_ENABLED`（再生観測の有効化、既定 false）、`OBSERVATION_POLL_INTERVAL_SEC`（観測周期、既定 5.0 秒）、`OBSERVATION_PRE_ROLL_SEC`（リングバッファの保持時間、既定 60.0 秒）、`OBSERVATION_TENSION_BASE_URL`（既定 `http://127.0.0.1:18081`）、`OBSERVATION_TENSION_TIMEOUT_MS`（既定 2,000 ms）、`OBSERVATION_FORWARD_ENABLED`（効果測定結果の転送、既定 false）、`OBSERVATION_INCLUDE_UNRECOMMENDED`（推薦外の再生も観測、既定 false）、`OBSERVATION_SAMPLE_RETENTION_DAYS`（サンプルの保持日数、既定 90）、`RECOMMENDER_BASE_URL`（既定 `http://127.0.0.1:18090`）、`RECOMMENDER_TIMEOUT_MS`（既定 3,000 ms）ほか。詳細は第 6 章を参照 |

##### 構成

本グループは、互いに独立した次の 2 系統から成る。

| 系統 | ファイル | 起動契機 | 有効化の設定 |
|---|---|---|---|
| 観測イベントの取込み | `observation_service.py`、`feedback_engine.py` | `POST /observation/ingest` の受信時 | なし（常に有効） |
| 再生観測 | `playback_observation/`（5 ファイル） | バックグラウンドの周期処理（tick） | `PLAYBACK_OBSERVATION_ENABLED` |

##### 動作モード（再生観測）

| モード | 設定 | 動作 |
|---|---|---|
| 無効 | `PLAYBACK_OBSERVATION_ENABLED=false` | 周期処理を起動しない（既定）。関連 API は `disabled` を返す |
| 観測のみ | `PLAYBACK_OBSERVATION_ENABLED=true`、`OBSERVATION_FORWARD_ENABLED=false` | オーナーリースを取得したプロセスでのみ周期処理を起動する。採点結果は DB に保存し、未転送のまま残す |
| 観測＋転送 | 上記に加え `OBSERVATION_FORWARD_ENABLED=true` | 未転送の採点結果を TAN_recommender へ送信する |
| 観測＋介入ループ | 上記に加え `INTERVENTION_LOOP_ENABLED=true` | 介入ループ（`InterventionCoordinator`）を tick の通知先（`TickObserver`）として接続する。4.3.4 を参照 |

##### 処理の流れ

```
loop_runtime ──► build_default_service() → start()   残存セッションを閉じ、保持期間を過ぎたサンプルを削除
                         │
run() ── OBSERVATION_POLL_INTERVAL_SEC ごと ──► tick()
                         ├─ _read_tension()            TAN_tension の最新状態を取得し、リングバッファに追加
                         ├─ _read_player()             Spotify の再生状態を取得
                         ├─ _lookup_recommendation()   再生中の曲を推薦結果または介入の試行に対応付ける
                         ├─ tracker.observe()          再生セッションの開始・継続・終了を判定
                         ├─ _finalize()                （終了時）効果を採点して保存し、即時に転送を試みる
                         ├─ _open_session()            （開始時）セッションを作成し、直前のサンプルを遡って保存
                         ├─ _record_sample()           （継続中）今回のサンプルを保存
                         ├─ tick_observer.on_tick()    介入ループへ通知（4.3.4 を参照）
                         └─ _maybe_sweep_forwards()    未転送の採点結果を TAN_recommender へ送信

POST /observation/ingest ──► ObservationService.ingest() ──► FeedbackEngine.ingest_feedback()
                                                                 ├─ music_feedback_event に保存
                                                                 └─ TAN_recommender へフィードバックを転送
```

---

#### (2) ファイル別説明

##### ① `observation_service.py`（31 行）

| 項目 | 内容 |
|---|---|
| 役割 | `POST /observation/ingest` の処理本体。受信した観測イベントを `FeedbackEngine` に渡し、受付結果を返す |
| 主要な公開要素 | `ObservationService`（`ingest()`） |
| 入力 | `MusicObservationIngestRequest`（`context_id`、`observe_at_sec`（30 または 120）、`user_action`（`accept`、`skip`、`manual_change`）、`current_state_delta`、`playback_snapshot`、`ingested_at_utc`、`source`（`manual` または `auto`）） |
| 出力 | `MusicObservationIngestResponse`（`result="accepted"`、`stored_at_utc`、`message="observation stored"`）。`stored_at_utc` は `ingested_at_utc`、未指定の場合は現在時刻とする |
| 依存 | `FeedbackEngine` |
| 障害時の挙動 | `FeedbackEngine` の例外はすべて捕捉し、`context_id` を含む警告ログを出力する。保存や転送の成否にかかわらず、応答は常に `accepted` となる |

##### ② `feedback_engine.py`（116 行）

| 項目 | 内容 |
|---|---|
| 役割 | 観測イベントをフィードバックとして DB に保存し、TAN_recommender へ転送する |
| 主要な公開要素 | `FeedbackEngine`（`map_action()`、`ingest_feedback()`） |
| 処理概要 | ①`context_id` で推薦スナップショットを参照し、運転者 ID と選曲された楽曲 ID を得る（見つからない場合、運転者 ID は `unknown`） ②楽曲 ID は `playback_snapshot.track_id` を優先し、無ければスナップショットの選曲を用いる ③`user_action` を変換する（`accept`→`LIKE`、`manual_change`→`DISLIKE`、それ以外→`SKIP`） ④冪等キー `{context_id}:{observe_at_sec}:{user_action}:{track_id または none}` で `music_feedback_event` に追加する ⑤新規に追加でき、楽曲 ID があり、運転者 ID が `unknown` でない場合に限り、TAN_recommender へ転送する |
| 冪等性 | 冪等キーの一意制約により重複を排除する。既に存在する場合（または保存に失敗した場合）は転送しない |
| 永続化 | `music_feedback_event`（追加）、`music_recommendation_snapshot`（参照） |
| 外部通信 | `MusicRecommenderClient.ingest_feedback()`（TAN_recommender `POST /v1/recommendations/feedback`）。`recommendation_id` は `rec-{context_id}`。`current_state_delta` が無い場合は各差分値を 0.0 として送る |
| 障害時の挙動 | DB 保存の失敗は `FeedbackRepository` 内で警告ログとし、転送を行わずに終了する。転送の失敗は例外として呼び出し元（①）に伝わる。再送は行わない |
| 備考 | 処理の完了時に `context_id`、変換後の操作、運転者 ID、楽曲 ID を INFO ログに出力する |

##### ③ `playback_observation/service.py`（851 行）

| 項目 | 内容 |
|---|---|
| 役割 | 再生観測の周期処理（tick）の本体。TAN_tension と Spotify の状態を読み取り、再生セッションの管理、サンプルの保存、採点、転送、介入ループへの通知を行う |
| 主要な公開要素 | `PlaybackObservationService`（`start()`、`stop()`、`run()`、`tick()`、`note_system_playback()`、`attach_tick_observer()`、`sample_snapshot()`、`baseline_snapshot()`、`report_stop()`、`status()`）、`TickObserver`（通知先のプロトコル）、`SystemPlaybackBinding`、`ObservationConfig`、`build_config()`、`build_tension_sample()`、`build_default_service()`、`get_observation_service()` / `set_observation_service()`（プロセス内で共有するハンドル） |
| 処理概要 | ・`start()`：前回プロセスで `running` のまま残ったセッションを `discarded` に更新し、保持日数を過ぎたサンプルを削除してから、周期処理のタスクを起動する<br>・`run()`：`tick()` を実行し、`OBSERVATION_POLL_INTERVAL_SEC` 待機する。これを停止要求まで繰り返す<br>・`tick()`：「処理の流れ」の順に処理する<br>・`stop()`：タスクを停止し、実行中のセッションを `session_lost` として終了・採点し、TAN_tension クライアントを閉じる |
| サンプルの扱い | ・TAN_tension の応答を `tension_bridge_policy.is_actionable()`（4.3.1 を参照）で判定し、Fusion が有効かつ利用可かつレベルありの場合に限り「有効サンプル」とする<br>・取得に失敗した tick も、無効サンプル（理由 `tension_{例外名}`）として記録する<br>・直近 `OBSERVATION_PRE_ROLL_SEC` 分をリングバッファに保持し、セッション開始時に再生開始前のサンプルとして遡って保存する（オフセットは負の値） |
| 推薦との対応付け | 再生中でない場合と、実行中のセッションと同じ曲が再生され続けている場合は省略する。それ以外の場合は次の順で対応付ける。①`note_system_playback()` で登録された介入の試行（`SystemPlaybackBinding`）と楽曲 ID が一致すれば、その `context_id`・介入 ID・試行番号を用いる ②直近 `OBSERVATION_RECOMMENDATION_LOOKUP_WINDOW_MIN`（既定 120 分）以内の推薦結果に同じ楽曲があれば、最新のものを用いる ③いずれにも該当しなければ、`context_id` を `unmatched:{楽曲 ID}`、運転者 ID を `SPOTIFY_DEFAULT_DRIVER_ID` とする推薦外の再生として扱う |
| TickObserver の呼出し | 毎 tick、今回のサンプルを保存した後に `on_tick(now, session, samples, player)` を呼び出す。`samples` は実行中セッションのサンプル列のコピー、`player` は今回取得した再生状態（デバイス ID、再生位置を含む）である。通知先で発生した例外は警告ログとして握りつぶし、観測を継続する |
| 介入ループ向けの機能 | ・`baseline_snapshot()`：リングバッファ直近の指定秒数（`OBSERVATION_BASELINE_WINDOW_SEC`）の有効サンプルの平均と件数を返す（介入開始時のベースライン）<br>・`note_system_playback()`：システムが指示した再生として楽曲 ID（と試行情報）を登録する。次に始まるセッションの開始理由と、前の曲の終了理由（`replaced`）の判定に使う<br>・`report_stop()`：実行中のセッションを即時に終了・採点する。`policy_switch_reason` を付けて記録できる |
| 永続化 | `music_playback_session`（作成・終了更新・残存セッションの破棄）、`music_playback_tension_sample`（追加・保持期間超過分の削除）、`music_playback_outcome`（採点結果の追加・更新）、`music_recommendation_item` / `music_recommendation_snapshot`（参照） |
| 外部通信 | `TensionClient.get_latest_state()`（TAN_tension `GET /api/v1/driver-state/latest`）、`SpotifyPlayerStateClient.get_player_state()`（TAN_recommender `GET /v1/spotify/player-token` でトークンを取得したうえで Spotify Web API `GET /me/player`）、転送は `EffectOutcomeForwarder` に委譲する |
| 障害時の挙動 | ・tick 内の例外はすべて `run()` で捕捉し、`last_error` に保存してログ出力したうえで次の周期へ進む<br>・TAN_tension の取得失敗は無効サンプルとして記録し、処理を続行する<br>・DB 操作の失敗はリポジトリ内で警告ログとし、処理を続行する<br>・転送処理の例外は警告ログとし、処理を続行する |
| 運用監視 | `status()` で稼働状態、最終 tick 時刻、最終エラー、バッファ件数、各種カウンタ（tick 数、TAN_tension エラー数、プレーヤー到達不可数、セッション開始・終了数、採点結果の保存数、サンプル保存数、転送の成功・失敗・拒否数）、実行中セッションの概要を返す（`GET /playback/observation/status` で利用） |
| 備考 | セッション状態はプロセスのメモリ上に保持する。周期処理は `loop_runtime.py` によりオーナーリースを保持するプロセスでのみ起動される |

##### ④ `playback_observation/session_state.py`（317 行）

| 項目 | 内容 |
|---|---|
| 役割 | 再生セッションの開始・継続・終了を判定する純粋ロジック。I/O を持たない |
| 主要な公開要素 | `PlaybackSessionTracker`（`observe()`、`force_end()`、`note_system_playback()`、`active`）、`PlayerObservation`、`RecommendationRef`、`TrackerParams`、`ActiveSession`、`EndedSession`、`TrackerDecision` |
| 入力 | tick ごとの再生状態（`PlayerObservation`：到達可否、再生中か、楽曲 ID、再生位置、曲の長さ、デバイスの有無、デバイス ID）、対応付けた推薦（`RecommendationRef`）、現在時刻 |
| 出力 | `TrackerDecision`（終了したセッション、開始したセッション、今回のサンプルを割り当てるセッション） |
| 主な判定規則 | ・セッションの開始：実行中のセッションがなく、再生中かつ楽曲 ID があり、推薦と対応付いた場合に開始する。推薦外の再生は `OBSERVATION_INCLUDE_UNRECOMMENDED=true` の場合に限り開始する<br>・開始理由：システムが指示した楽曲であれば `switch`（直前の曲あり）または `autoplay`、それ以外は `manual_play`<br>・プレーヤーに到達できない、またはデバイスがない状態が `OBSERVATION_LOST_GRACE_SEC`（既定 30 秒）続いた場合は `session_lost`<br>・曲が変わった場合、残りが `OBSERVATION_COMPLETION_GRACE_MS`（既定 10,000 ms）以内であれば `completed`、システムが指示した楽曲であれば `replaced`、それ以外は `user_skip`<br>・停止中または曲が読み込まれていない場合、終了間際であれば `completed`、停止が `OBSERVATION_PAUSE_GRACE_SEC`（既定 20 秒）続けば `pause_timeout`<br>・終了時に再生時間（観測した最大再生位置）、完了率（再生時間 ÷ 曲の長さ、上限 1.0）を算出する。スキップ位置は `user_skip` の場合のみ設定する |
| 依存 | なし（標準ライブラリのみ） |
| 永続化／外部通信 | なし |
| 備考 | `force_end()` は停止処理と明示的な停止通知（`report_stop()`）から呼ばれ、指定の終了理由でセッションを即時に終了する |

##### ⑤ `playback_observation/scoring.py`（271 行）

| 項目 | 内容 |
|---|---|
| 役割 | 終了した再生セッションの効果を採点する純粋関数群 |
| 主要な公開要素 | `TensionSample`、`ScoringParams`、`PlaybackFacts`、`WindowStats`、`OutcomeMeasurement`、`compute_measurement()`、`compute_window_stats()`、`oriented_gain()`、`target_level()`、`RULE_VERSION="v1"` |
| 入力 | セッションの Fusion サンプル列（再生開始からのオフセット、レベル、有効可否）、再生の事実（運転者 ID、楽曲 ID、推薦の有無、目標効果、終了理由、スキップ位置、完了率） |
| 出力 | `OutcomeMeasurement`（ベースライン窓の平均・件数、効果窓の平均・件数、カバレッジ率、`oriented_gain`、暫定評価、評価不能の理由、規則バージョン） |
| 主な判定規則 | ・ベースライン窓は再生開始前 `OBSERVATION_BASELINE_WINDOW_SEC`（既定 30 秒）、効果窓は再生開始後 `OBSERVATION_EFFECT_START_SEC`（既定 60 秒）以降。カバレッジ率はベースライン窓の始点以降の全サンプルに対する有効サンプルの割合<br>・次の順に判定する。①推薦外、運転者 ID が空または `unknown`、楽曲 ID が空の場合は `discarded` ②`user_skip` の場合、スキップ位置がなければ `unknown`、`OBSERVATION_EARLY_SKIP_SEC`（既定 30 秒）未満で `early_skip`、完了率が `OBSERVATION_LATE_SKIP_COMPLETION`（既定 0.5）未満で `late_skip`、それ以外は③へ進む ③終了理由が `pause_timeout`、`replaced`、`session_lost`、`error` のいずれか、目標効果が不明、ベースラインまたは効果の有効サンプルが 3 件未満、カバレッジ率が 0.6 未満の場合は `unknown` ④`oriented_gain` を算出し、閾値 `OBSERVATION_GRADE_THRESHOLD`（既定 0.5）以上で `good`、−0.5 以下で `bad`、それ以外は `neutral`<br>・`oriented_gain` = \|ベースライン平均 − 目標値\| − \|効果窓平均 − 目標値\|。正の値は目標に近づいたことを示す。目標値は `calm_down` が 2.0、`refresh_up` が 3.0（既定値） |
| 依存 | なし（標準ライブラリのみ） |
| 永続化／外部通信 | なし |
| 備考 | 評価は暫定値である。窓の統計値は、スキップ等で評価が確定した場合も常に算出して保存する。`TensionSample` は介入ループ（`intervention/goal.py`）および `tools/intervention_replay.py` でもデータ型として使われる |

##### ⑥ `playback_observation/forwarder.py`（210 行）

| 項目 | 内容 |
|---|---|
| 役割 | DB に保存済みで未転送の採点結果を TAN_recommender へ送信する |
| 主要な公開要素 | `EffectOutcomeForwarder`（`sweep()`、`forward_row()`）、`ForwardSweepResult`、`EffectOutcomeSender`（送信先のプロトコル）、`build_request()` |
| 処理概要 | ①`forwarded_at` が未設定、暫定評価が `discarded` 以外、試行回数が `OBSERVATION_FORWARD_MAX_ATTEMPTS`（既定 5）未満の採点結果を、古い順に最大 `OBSERVATION_FORWARD_BATCH_SIZE`（既定 20）件取得する ②1 件ずつ要求に変換して送信する ③送信に失敗した時点でその回の処理を打ち切る |
| 送信内容 | 採点結果（セッション ID、`context_id`、運転者 ID、楽曲 ID、目標効果、各窓の統計値、`oriented_gain`、暫定評価、終了理由、完了率、スキップ位置、規則バージョン、発生時刻）と metadata（開始理由、直前の楽曲 ID、再生時間、曲の長さ、推薦の有無、介入 ID、試行番号、切替理由、開始時刻） |
| 結果の扱い | ・`accepted` または `duplicate`：`forwarded_at` を設定する（成功）<br>・`rejected`：エラー内容を記録し、試行回数を 1 増やす<br>・送信時の例外：エラー内容を記録し、試行回数を 1 増やす<br>・要求への変換失敗：エラー内容を記録し、試行回数を 1 増やす |
| 起動契機 | `service.py` から、`OBSERVATION_FORWARD_INTERVAL_SEC`（既定 60 秒）ごと、および採点結果を保存した直後（`discarded` を除く）に呼び出される |
| 永続化 | `music_playback_outcome`（`forwarded_at`、`forward_attempts`、`forward_error`、`forward_last_attempt_at` の更新）、`music_playback_session`（参照） |
| 外部通信 | `MusicRecommenderClient.ingest_effect_outcome()`（TAN_recommender `POST /v1/recommendations/effect-outcome`） |
| 障害時の挙動 | 送信の失敗は対象行を未転送のまま残し、次回以降に再送する。試行回数が上限に達した行は送信対象から外れる |

##### ⑦ `playback_observation/__init__.py`（9 行）

パッケージを宣言するファイル。処理は含まず、本パッケージの目的（推薦した楽曲が意図した効果を上げたかを測定し、測定結果のみを生成する。最終評価と集計は TAN_recommender が行う）を記した docstring のみを持つ。

---

#### (3) 本パッケージが取り扱うデータ

| データ | 区分 | 保存先 | 備考 |
|---|---|---|---|
| 運転者 ID（`driver_id`） | 個人を識別し得る情報 | `music_feedback_event`、`music_playback_session`、`music_playback_outcome`、ログ、`/playback/observation/status` の応答、TAN_recommender への送信内容 | 推薦外の再生では `SPOTIFY_DEFAULT_DRIVER_ID` を用いる |
| Fusion レベル、AU レベル、RRI レベル・RRI 値、計測状態、鮮度（`age_sec`） | 生体由来データ | `music_playback_tension_sample` | tick ごとに記録する。`OBSERVATION_SAMPLE_RETENTION_DAYS`（既定 90 日）を過ぎたものは起動時に削除する |
| 採点結果（ベースライン・効果窓の平均、カバレッジ率、`oriented_gain`、暫定評価） | 生体由来データの統計値 | `music_playback_outcome`、ログ、TAN_recommender への送信内容 | 再生終了時の INFO ログに平均値、件数、カバレッジ率、`oriented_gain` を出力する |
| 状態差分（心拍数差分、ストレス差分、感情スコア差分） | 生体由来データ | `music_feedback_event`（`delta_json`）、TAN_recommender への送信内容 | クライアントから受信したもの |
| TAN_tension のセッション ID、シーケンス番号 | 計測システムの識別子 | `music_playback_session`、`music_playback_tension_sample` | |
| 再生デバイス ID（`device_id`） | 端末識別子 | 保存しない | tick ごとに Spotify から取得し、メモリ上で介入ループに渡すのみ |
| 再生履歴（楽曲 ID、直前の楽曲 ID、再生時間、終了理由、スキップ位置、完了率、ユーザー操作） | 行動履歴 | `music_feedback_event`、`music_playback_session`、`music_playback_outcome`、ログ、TAN_recommender への送信内容 | |
| Spotify アクセストークン | 認証情報 | 保存しない | `SpotifyPlayerStateClient` が TAN_recommender から都度取得し、Spotify への要求にのみ使用する（第 4.8 節を参照） |
| `context_id`、推薦 ID、介入 ID、試行番号 | 一般情報 | 上記各テーブル、ログ | |

#### (4) 関連テスト・検証ツール
- `test/test_feedback_engine.py`：`FeedbackEngine.map_action()` の変換規則（`accept`→`LIKE`、`manual_change`→`DISLIKE`、`skip`→`SKIP`）を検証する
- `test/test_spotify_player.py`：プレーヤーのテストページに `/observation/ingest` の呼出しが含まれることを確認する（本グループの処理自体は検証しない）
- `tools/intervention_replay.py`：`scoring.TensionSample` をデータ型として使用する（介入ループの検証ツール。4.3.4 を参照）
- リポジトリ直下 `test/`：`test_feedback_engine.py`（4 件）、`test_feedback_engine_ingest.py`（3 件）、`test_observation_service.py`（3 件）、`test_playback_observation_scoring.py`（37 件）、`test_playback_observation_session_state.py`（30 件）、`test_playback_observation_service.py`（41 件）、`test_playback_observation_forwarder.py`（19 件）、`test_playback_observation_api.py`（22 件）（第 9 章を参照）

### 4.3.4 継続介入ループ：`app/services/intervention/`

#### (1) パッケージ概要

| 項目 | 内容 |
|---|---|
| 目的 | 音楽による介入を開始した後、運転者の緊張度（Fusion レベル）を一定間隔で評価し、目標帯に到達するまで「継続・曲の切替・終了・引継ぎ」を判断・実行する |
| ファイル数／行数 | 7 ファイル／2,598 行 |
| 最終変更コミット | `69008fe`（2026-09-27） |
| 呼び出し元 | `services/decision_service.py`（介入の開始）、`services/loop_runtime.py`（ループの組立て・起動）、`api/routes_intervention.py`（状態参照 API）、`tools/intervention_replay.py`（再生検証ツール） |
| 永続化先 | `music_intervention_session`、`music_intervention_candidate`、`music_intervention_transition`（`InterventionRepository` 経由） |
| 外部通信 | 直接は行わない。再生指示は `PlaybackCommandService`、再推薦は `MusicRecommenderClient` に委譲する |
| 主な設定 | `INTERVENTION_LOOP_ENABLED`（ループ有効化、既定 false）、`INTERVENTION_EXECUTE_ENABLED`（実行モード、既定 false＝シャドーモード）、`INTERVENTION_RERECOMMEND_ENABLED`（再推薦、既定 false）ほか。詳細は第 6 章を参照 |

##### 動作モード

| モード | 設定 | 動作 |
|---|---|---|
| 無効 | `INTERVENTION_LOOP_ENABLED=false` | 介入セッションを開始しない（既定） |
| Phase A：シャドーモード | `LOOP_ENABLED=true`、`EXECUTE_ENABLED=false` | 評価と判断のみを行い、DB に記録する。再生指示は送らない |
| Phase B：実行モード | `LOOP_ENABLED=true`、`EXECUTE_ENABLED=true` | 判断に基づき、曲の切替を実際に指示する。候補は介入開始時のキューに限る |
| Phase C：再推薦あり | Phase B の設定に加え `RERECOMMEND_ENABLED=true` | 曲を切り替える際に推薦サービスへ新しい候補を問い合わせる。失敗した場合は既存キューで継続する |

##### 処理の流れ

```
decision_service ──► starter.open()          介入セッションと候補キューを作成
                         │
playback_observation ─► coordinator.on_tick()  観測周期ごとに呼び出される
                         ├─ state_machine.check_deadlines()   時間切れの判定
                         ├─ goal.evaluate()                   目標帯との距離を評価
                         ├─ state_machine.apply_evaluation()  次の状態を決定
                         ├─ rerecommender.refresh()           （Phase C）候補を補充
                         └─ executor.switch()                 （Phase B 以降）曲を切り替える
```

##### 状態遷移

状態は `idle`、`selecting`、`playing`、`evaluating`、`verifying`、`suspended`、`completed`、`cancelled`、`abandoned`、`handoff`、`failed` の 11 種類である。このうち後の 5 種類が終了状態となる。`evaluating` は 1 回の呼び出しの間だけ存在する過渡状態であり、DB には保存しない。

---

#### (2) ファイル別説明

##### ① `state_machine.py`（651 行）

| 項目 | 内容 |
|---|---|
| 役割 | 介入セッションの状態遷移を決定する純粋ロジック。I/O と外部呼び出しを一切持たない |
| 主要な公開要素 | `StateMachineParams`（閾値パラメータ）、`SessionSnapshot`（判定入力）、`Decision`（判定結果）、`check_deadlines()`、`apply_event()`、`apply_evaluation()` |
| 入力 | セッションの現在値（`SessionSnapshot`）、評価結果（`goal.Evaluation`）、外部イベント（ユーザー取消、デバイス喪失、手動再生など 13 種類）、現在時刻 |
| 出力 | 次の状態、推奨アクション（`none`、`start_playback`、`switch_track`、`stop_auto`、`handoff`）、各カウンタの更新後の値、終了理由 |
| 主な判定規則 | ・同じ傾向（停滞または悪化）が `confirm_evaluations` 回続いた場合に限り、切替を判断する<br>・停滞は最小切替間隔（既定 60 秒）を守る。悪化は間隔を待たずに切り替えてよい<br>・評価不能（`unknown`）は試行回数を消費しない。ただし連続して上限（既定 4 回）に達した場合は一時停止する<br>・目標帯からの逸脱にはヒステリシス（`release_margin`）を設け、境界付近のノイズによる状態の往復を防ぐ<br>・試行回数の上限、または候補切れで `handoff` に遷移する |
| 依存 | `goal.Evaluation` のみ |
| 永続化／外部通信 | なし |
| 備考 | `shadow=True` の場合、切替判断は記録されるが状態は `playing` のままとなり、試行回数も進まない |

##### ② `goal.py`（273 行）

| 項目 | 内容 |
|---|---|
| 役割 | 直近の評価窓の Fusion サンプルから、目標帯への到達状況を判定する純粋関数群 |
| 主要な公開要素 | `TargetBand`、`GoalParams`、`Evaluation`、`evaluate()`、`band_for()`、`distance_to_target()`、`window_bounds()`、`RULE_VERSION="band-v1"` |
| 入力 | Fusion サンプル列（`TensionSample`）、再生開始からの経過時間、目標効果（`calm_down` または `refresh_up`）、ベースライン距離、前回距離 |
| 出力 | 判定結果（`achieved`、`improving`、`plateau`、`worsening`、`unknown`）と、その根拠値（窓の平均、有効サンプル数、カバレッジ率、目標帯との距離、直近の進捗、全体の進捗） |
| 主な判定規則 | ・評価窓は曲の効果開始時刻（既定 60 秒）より前にはさかのぼらない。前の曲の影響を除くためである<br>・有効サンプルが 3 件未満、またはカバレッジ率が 0.6 未満の場合は `unknown` とする<br>・目標帯は `calm_down` が 1.0〜2.0、`refresh_up` が 2.5〜3.5（既定値）<br>・進捗が閾値 ±0.5 以上の場合は改善または悪化、それ以外は停滞とする |
| 依存 | `playback_observation.scoring.TensionSample`（データ型のみ） |
| 永続化／外部通信 | なし |
| 備考 | `scoring.py` の効果スコア（`oriented_gain`）とは目的が異なる。本モジュールの判定結果は推薦モデルの学習には使用しない |

##### ③ `coordinator.py`（835 行）

| 項目 | 内容 |
|---|---|
| 役割 | 純粋ロジック（`goal`、`state_machine`）と、永続化・実行部品を結び付ける制御部。再生観測の周期処理（tick）から呼び出される |
| 主要な公開要素 | `InterventionConfig`、`build_config()`（設定値から構成を生成）、`InterventionCoordinator`（`on_tick()`、`cancel_for_manual_request()`、`status()`）、`get_coordinator()` / `set_coordinator()`（プロセス内で共有するハンドル） |
| 処理概要 | tick ごとに次の順で処理する。①アクティブなセッションを取得する ②時間切れを判定する ③プレーヤーが利用できない場合は一時停止する ④評価周期に達していれば評価し、状態を遷移させる ⑤`selecting` に遷移した場合は再推薦と曲の切替を即時に実行する |
| 永続化 | `InterventionRepository.advance()` で楽観的排他制御（version 比較）により更新する。すべての判断を `music_intervention_transition` に監査記録として追記する（評価値、推奨アクション、評価窓の詳細を含む） |
| 依存 | `goal`、`state_machine`、`executor`、`rerecommender`、`playback_observation.scoring` / `session_state`、`infra.settings`、`InterventionRepository` |
| 外部通信 | なし（`executor` と `rerecommender` に委譲する） |
| 運用監視 | `status()` で評価回数、切替回数と理由別の件数、更新競合の件数、再推薦結果の件数、実行中の介入の概要を返す（`GET /intervention/metrics` で利用） |
| 備考 | シャドーモードでは `executor` を生成しないため、再生指示は構造上送信されない |

##### ④ `executor.py`（267 行）

| 項目 | 内容 |
|---|---|
| 役割 | 介入ループの中で唯一、実際に再生指示を送る部品（Phase B 以降） |
| 主要な公開要素 | `InterventionExecutor`（`switch()`、`handoff()`）、`SwitchOutcome`（結果は `switched`、`queue_empty`、`no_device`、`failed`） |
| 処理概要 | ①出力先デバイスがあることを確認する ②次の候補を確保する ③再生中の曲を `policy_switch` として終了記録する ④新しい曲の再生を指示する ⑤指示に失敗した場合は候補の確保を解除する |
| 冪等性 | 冪等キー `{intervention_id}:{attempt_no}:play` により、同じ試行で再生指示が重複しないようにする |
| 永続化 | 候補の確保と解除（`music_intervention_candidate`） |
| 外部通信 | `PlaybackCommandService.execute()` を経由した再生指示（最終的には Spotify Web API） |
| 備考 | `handoff()` はログ出力のみを行い、外部への通知等はしない（設計判断 D7） |

##### ⑤ `starter.py`（293 行）

| 項目 | 内容 |
|---|---|
| 役割 | 推薦判定（`/decide`）の結果を受けて介入セッションを開始する。また、介入中に届いたトリガーの扱いを決める |
| 主要な公開要素 | `InterventionStarter`（`open()`、`evaluate_trigger()`）、`SuppressionDecision`、`AUTOMATIC_EVENTS` |
| 処理概要 | ・`open()`：目標帯を確定し、セッションと初期候補キューを作成する。同じ運転者のセッションが既にある場合は作成しない<br>・`evaluate_trigger()`：介入中に自動トリガー（`stress_high` など 4 種類）が届いた場合は、再生を抑止して監査記録のみ残す。手動リクエストの場合は実行中の介入を取り消し、リクエストを通す |
| 永続化 | セッションの作成、候補の登録、抑止したトリガーの監査記録。再推薦に使うため、トリガー時のリクエスト内容をセッションの metadata に保存する |
| 障害時の挙動 | すべての失敗を握りつぶし、推薦の応答には影響させない |
| 依存 | `goal`、`coordinator`、`infra.settings`、`InterventionRepository`、`schemas.recommender_service_models` |

##### ⑥ `rerecommender.py`（279 行）

| 項目 | 内容 |
|---|---|
| 役割 | 曲を切り替える際に推薦サービスへ新しい候補を問い合わせ、候補キューに追加する（Phase C） |
| 主要な公開要素 | `InterventionRerecommender`（`refresh()`）、`RerecommendOutcome`（結果は `appended`、`disabled`、`no_context`、`empty`、`timeout`、`failed`）、`attempt_context_id()` |
| 処理概要 | 保存済みのトリガー時リクエストをもとに、試行ごとの `context_id`（`{intervention_id}:attempt:{n}`）、再生済みの曲の除外、これまでの評価結果を付けて推薦を要求する |
| タイムアウト | `INTERVENTION_RERECOMMEND_TIMEOUT_MS`（既定 10,000 ms）。超過した場合は既存キューで切替を続行する |
| 永続化 | 候補の追加（`source=attempt_{n}`。一意制約により重複を排除する） |
| 外部通信 | `RecommenderClient.decide()`（TAN_recommender） |
| 障害時の挙動 | どのような失敗でも切替自体は止めない |

##### ⑦ `__init__.py`（0 行）

パッケージを宣言するための空ファイル。

---

#### (3) 本パッケージが取り扱うデータ

| データ | 区分 | 保存先 | 備考 |
|---|---|---|---|
| 運転者 ID（`driver_id`） | 個人を識別し得る情報 | session テーブル、ログ、`/intervention/active` の応答 | |
| Fusion レベル（緊張度）とその統計値 | 生体由来データ | session / transition テーブル | 平均、距離、評価窓の詳細を記録する |
| 再生デバイス ID（`last_device_id`） | 端末識別子 | session テーブル、`/intervention/active` の応答 | |
| トリガー時の推薦リクエスト | 運転状況（道路、天候、嗜好など） | session テーブルの metadata | 再推薦のために保存する |
| 楽曲 ID | 一般情報 | candidate テーブル、ログ | |

#### (4) 関連テスト・検証ツール
- `tools/intervention_replay.py`：記録済みのデータで `goal` と `state_machine` を再実行し、判定結果を検証する
- リポジトリ直下 `test/`：`test_intervention_goal.py`（37 件）、`test_intervention_state_machine.py`（53 件）、`test_intervention_coordinator.py`（35 件）、`test_intervention_executor.py`（15 件）、`test_intervention_live_mode.py`（22 件）、`test_intervention_rerecommender.py`（12 件）、`test_intervention_starter.py`（17 件）、`test_intervention_suppression.py`（21 件）、`test_intervention_metrics.py`（15 件）、`test_intervention_replay.py`（16 件）、`test_recommender_intervention_contract.py`（7 件）（第 9 章を参照）

### 4.3.5 ループ実行基盤：`app/services/`（loop_runtime.py ほか）

#### (1) グループ概要

| 項目 | 内容 |
|---|---|
| 目的 | バックグラウンドループ（再生観測と継続介入ループ）の起動と停止を管理する。また、推薦サービス（TAN_recommender）への HTTP クライアントを提供する |
| ファイル数／行数 | 2 ファイル／204 行（`loop_runtime.py`、`music_recommender_client.py`） |
| 最終変更コミット | `5cef254`（2026-09-01） |
| 呼び出し元 | `app/main.py`（起動時のライフサイクル処理。オーナーリースの取得・喪失に応じて `LoopRuntime.start()` / `stop()` を呼ぶ）。`MusicRecommenderClient` は `services/decision_service.py`、`services/feedback_engine.py`、`services/playback_observation/service.py`（効果結果の転送）、`loop_runtime.py`（再推薦用） |
| 永続化先 | なし |
| 外部通信 | TAN_recommender（`music_recommender_client.py`）。`loop_runtime.py` は外部通信を行わない |
| 主な設定 | `PLAYBACK_OBSERVATION_ENABLED`（既定 false。true の場合に限り `main.py` が `LoopRuntime` を生成する）、`INTERVENTION_LOOP_ENABLED`（既定 false）、`INTERVENTION_EXECUTE_ENABLED`（既定 false）、`INTERVENTION_RERECOMMEND_ENABLED`（既定 false）、`RECOMMENDER_BASE_URL`（既定 `http://127.0.0.1:18090`）、`RECOMMENDER_TIMEOUT_MS`（既定 3000）。詳細は第 6 章を参照 |

---

#### (2) ファイル別説明

##### ① `loop_runtime.py`（119 行）

| 項目 | 内容 |
|---|---|
| 役割 | 再生観測サービスと継続介入ループの組立て・起動・停止を行う。オーナーリースを保持するインスタンスでのみ起動されるよう、`main.py` から呼び出される |
| 主要な公開要素 | `LoopRuntime`（`start()`、`stop()`、`running`） |
| 処理概要 | ・`start()`：①既に起動済みであれば何もしない ②再生観測サービスを生成し、プロセス内で共有するハンドルに登録する ③`INTERVENTION_LOOP_ENABLED` が真であれば `InterventionCoordinator` を生成して観測サービスの周期処理に接続する。このとき、`INTERVENTION_EXECUTE_ENABLED` が真の場合に限り `InterventionExecutor`（`PlaybackService` を使用）を、さらに `INTERVENTION_RERECOMMEND_ENABLED` も真の場合に限り `InterventionRerecommender`（`MusicRecommenderClient` を使用）を生成する ④観測サービスを起動する<br>・`stop()`：観測サービスを停止し、共有ハンドルを解除する。未起動でも呼び出せる |
| 依存 | `infra.settings`、`intervention.coordinator` / `executor` / `rerecommender`（4.3.4）、`playback_observation.service`、`playback_service`、`music_recommender_client` |
| 永続化／外部通信 | なし（観測サービスの起動・停止を通じて間接的に DB 等を利用する） |
| 障害時の挙動 | 観測サービスの起動に失敗した場合は例外ログを出し、共有ハンドル（観測サービス、介入コーディネータ）を解除して未起動状態に戻る。プロセスの起動は止めない。停止時の失敗も例外ログのみとする |
| 備考 | ・シャドーモード（実行無効）では `InterventionExecutor` を生成しないため、介入ループから再生指示は送信されない<br>・介入ループを接続した場合は、その動作モード（シャドーか実行か、再推薦の有無）をログに出力する |

##### ② `music_recommender_client.py`（85 行）

| 項目 | 内容 |
|---|---|
| 役割 | TAN_recommender の推薦・フィードバック・効果結果の各 API を呼び出す HTTP クライアント |
| 主要な公開要素 | `MusicRecommenderClient`（`decide()`、`ingest_feedback()`、`ingest_effect_outcome()`） |
| 入力 | `RecommendationDecideRequest`、`RecommendationFeedbackRequest`、`RecommendationEffectOutcomeRequest` |
| 出力 | `RecommendationDecideResponse`、`RecommendationFeedbackResponse`、`RecommendationEffectOutcomeResponse` |
| 処理概要 | 要求を JSON に変換して POST し、HTTP 状態を確認したうえで応答をスキーマで検証して返す。呼び出しごとに HTTP クライアントを生成する |
| 外部通信 | TAN_recommender：`POST {RECOMMENDER_BASE_URL}/v1/recommendations/decide`、`/v1/recommendations/feedback`、`/v1/recommendations/effect-outcome`。タイムアウトはいずれも `RECOMMENDER_TIMEOUT_MS`（既定 3,000 ms） |
| 障害時の挙動 | 通信エラー、HTTP エラー、応答の検証エラーのいずれも警告ログを出したうえで、例外をそのまま呼び出し元に送出する。失敗時の扱いは呼び出し元が決める（`decision_service` は縮退応答、`rerecommender` は既存キューで継続、効果結果の転送は失敗を記録して再送） |
| 依存 | `infra.settings`、`schemas.recommender_service_models` |
| 永続化 | なし |

---

#### (3) 本グループが取り扱うデータ

| データ | 区分 | 保存先 | 備考 |
|---|---|---|---|
| 運転者 ID（`driver_id`） | 個人を識別し得る情報 | 保存しない | 推薦・フィードバックの各要求に含めて TAN_recommender に送信する |
| ストレス・疲労・感情スコア、心拍数、状態の変化量、Fusion に基づく効果結果 | 生体由来データ | 保存しない | 各要求に含めて TAN_recommender に送信する |
| 音楽嗜好、運転状況・環境 | 個人の嗜好、運転状況 | 保存しない | 推薦要求に含めて送信する |

`music_recommender_client.py` は失敗時に例外メッセージをログに出力する。`loop_runtime.py` は介入ループの動作モードと、起動・停止の失敗をログに出力する。いずれも運転者 ID や生体由来データはログに出力しない。認証情報・トークンは扱わない。

#### (4) 関連テスト・検証ツール
- `test/test_recommender_service_models.py`：`RecommendationDecideResponse` の候補ソース名の受理と正規化を検証する（スキーマが対象であり、本クライアントの通信処理は対象外）
- `music_recommender_client.py` を直接対象とするテストはない（各テストでは模擬オブジェクトに置き換えている）
- リポジトリ直下 `test/`：`test_owner_lease.py`（21 件）、`test_intervention_live_mode.py`（22 件）（第 9 章を参照）

### 4.4 スキーマ定義：`app/schemas/`

#### (1) パッケージ概要

| 項目 | 内容 |
|---|---|
| 目的 | 公開 API の入出力と、外部サービス（TAN_recommender、TAN_tension、Spotify）との送受信データについて、型と値域を Pydantic モデルで定義する。受信時の入力検証と応答の直列化に用いる |
| ファイル数／行数 | 8 ファイル／954 行 |
| 最終変更コミット | `5cef254`（2026-09-01） |
| 呼び出し元 | `api/`（全ルート）、`services/`（`decision_service.py`、`playback_service.py`、`observation_service.py`、`feedback_engine.py`、`rule_engine.py`、`tension_decision_mapper.py`、`tension_bridge_policy.py`、`music_recommender_client.py`、`spotify_player_service.py`、`intervention/`、`playback_observation/`）、`integrations/`（`music_decision_client.py`、`tension_client.py`、`tension_config.py`）、`adapters/spotify_client.py`、`infra/latest_decision.py`、`infra/repositories/recommendation_repository.py`、`tools/`（`tension_bridge.py`、`mock_event_trigger_ui.py`、`fusion_coverage_probe.py`） |
| 永続化先 | なし（型定義のみ。ただし `MusicDecisionResponse` は `RecommendationRepository` により JSON として保存される。第 4.6 節を参照） |
| 外部通信 | なし |
| 主な設定 | なし（設定値を参照しない） |

##### 契約スキーマとの対応

`docs/contracts/` の JSON Schema と本パッケージのモデルの対応は次のとおりである。

| JSON Schema | 対応するモデル | 実装ファイル |
|---|---|---|
| `music_decision_request.schema.json` | `MusicDecisionRequest` | `request_models.py` |
| `music_playback_execute_request.schema.json` | `MusicPlaybackExecuteRequest` | `request_models.py` |
| `music_observation_ingest_request.schema.json` | `MusicObservationIngestRequest` | `request_models.py` |
| `music_decision_response.schema.json` | `MusicDecisionResponse` | `response_models.py` |
| `music_playback_execute_response.schema.json` | `MusicPlaybackExecuteResponse` | `response_models.py` |
| `music_observation_ingest_response.schema.json` | `MusicObservationIngestResponse` | `response_models.py` |
| `music_error_response.schema.json` | 対応するモデルはない（エラー応答は `api/errors.py` が同じ構造の辞書を直接組み立てて返す） | — |
| `tension/v1/tension_driver_state_v1.schema.json` | `TensionDriverState` | `tension_models.py` |
| `music_policy_constraints.schema.json` | 対応するモデルはない（`PolicyConstraints` は `avoid_high_arousal`、`autoplay_allowed` の 2 項目のみを持ち、推薦判定要求スキーマ内の `policy_constraints` に対応する） | — |
| `music_llm_tool_call.schema.json` | 対応するモデルはない | — |

`intervention_models.py`、`playback_observation_models.py`、`player_models.py`、`recommender_service_models.py` に対応する JSON Schema は `docs/contracts/` にない。

---

#### (2) ファイル別説明

##### ① `request_models.py`（137 行）

| 項目 | 内容 |
|---|---|
| 役割 | 本システムが公開する 3 つの POST API（`/decision`、`/playback/execute`、`/observation/ingest`）の要求モデルと、共通の列挙型を定義する |
| 主要な公開要素 | ・`MusicDecisionRequest`：推薦判定の要求。`context_id`、`timestamp_utc`、`intent`（`music_mood_regulation` 固定）、`event_type`、`execution_mode`（`autoplay`／`recommend_only`、既定 `autoplay`）、`policy_constraints`、`user_profile`、`current_state`、`driving_context`、`environment` を持つ<br>・`UserProfile`：運転者 ID、年齢帯、`MusicPreferences`（好むジャンル、好まないジャンル、なじみのアーティスト）、`DrivingPreferences`（落ち着いた声の好み、高速道路での音楽の可否）<br>・`CurrentState`：感情（ラベルとスコア）、疲労度、ストレス度、心拍数<br>・`DrivingContext`（道路種別、速度、交通量、連続運転時間）、`Environment`（天候、現地時刻、車室モード）<br>・`PolicyConstraints`：`avoid_high_arousal`（既定 false）、`autoplay_allowed`（既定 true）<br>・`MusicPlaybackExecuteRequest`：再生指示の要求。`context_id`、`driver_id`（任意）、`device_id`（必須）、`action`（`play`／`pause`／`switch`）、`track_id`、`autoplay`、`policy_constraints`、`idempotency_key`<br>・`MusicObservationIngestRequest`：観測フィードバックの要求。`observe_at_sec`（30 または 120）、`current_state_delta`（心拍数・ストレス・感情スコアの変化量）、`user_action`（`accept`／`skip`／`manual_change`）、`playback_snapshot`（再生中か、track_id、再生位置）、`ingested_at_utc`、`source`（`manual`／`auto`）<br>・列挙型：`EmotionLabel`（4 種類）、`RoadType`、`TrafficDensity`、`Weather`、`CabinMode`、`EventType`（`stress_high`、`fatigue_high`、`continuous_drive_long`、`manual_request`、`unsafe_scene`）、`ExecutionMode`、`PlaybackAction`（Literal 型）、`UserAction`、`ObservationSource` |
| 主な検証規則 | ・感情・疲労・ストレスのスコアは 0〜1、心拍数は 30〜220 の整数、速度は 0〜240 km/h、連続運転時間は 0〜1,440 分<br>・変化量は心拍数が −120〜120、ストレス・感情スコアが −1〜1<br>・再生位置（`position_ms`）は 0 以上<br>・列挙型にない値は検証エラーとなる |
| 依存 | なし（Pydantic のみ） |
| 永続化／外部通信 | なし |
| 備考 | 契約スキーマにある文字列の最小長、`age_band`（`NN-NN`）と `local_time`（`HH:MM`）の形式、`additionalProperties: false` は本モデルでは検証しない。モデルに `extra` の指定がないため、未知のフィールドはエラーにならず無視される |

##### ② `response_models.py`（93 行）

| 項目 | 内容 |
|---|---|
| 役割 | 上記 3 つの POST API の応答モデル、および共通の列挙型を定義する |
| 主要な公開要素 | ・`MusicDecisionResponse`：推薦判定の応答。`decision`（`Decision`：目標効果、理由リスト、確信度）、`music_strategy`（`MusicStrategy`：テンポ範囲、エネルギー、valence、ジャンル傾向、回避対象）、`recommendations`（`Recommendation`：track_id、曲名、アーティスト、アルバム、画像 URL、外部 URL、推薦理由）、`playback_action`（`PlaybackAction`：action、autoplay、device_id、track_id）、`degraded`、`trace`（`Trace`：ルール適用履歴、`ToolCallTrace` のリスト）<br>・`MusicPlaybackExecuteResponse`：`result`（`ok`／`failed`／`skipped_by_policy`）、`provider_status`（`success`、`rate_limited`、`timeout`、`unauthorized`、`invalid_device`、`error`）、`action_executed`、`track_id`、`latency_ms`、`message`、`idempotency_key`<br>・`MusicObservationIngestResponse`：`observe_at_sec`、`result`（`accepted`／`duplicate`／`rejected`）、`stored_at_utc`<br>・列挙型：`TargetEffect`（`calm_down`／`refresh_up`）、`EnergyLevel`、`Valence`、`PlaybackResult`、`ProviderStatus`、`ExecutedAction`、`ObservationResult` |
| 主な検証規則 | 確信度は 0〜1、`latency_ms` は 0 以上 |
| 依存 | なし（Pydantic のみ） |
| 永続化／外部通信 | なし |
| 備考 | ・`MusicDecisionResponse` は `RecommendationRepository` で JSONB として保存され、`infra/latest_decision.py`、`player_models.py`、`tools/tension_bridge.py` でも使用する<br>・`PlaybackAction` は `request_models.py` の同名の Literal 型とは別のモデルである<br>・エラー応答のモデルは本ファイルにない。エラー応答は `api/errors.py` が契約スキーマ（`music_error_response.schema.json`）と同じ構造の辞書を直接組み立てて返す<br>・契約スキーマにある理由リストの最小件数（1 件）、テンポの値域（40〜220）、推薦件数の上限（10 件）は本モデルでは検証しない |

##### ③ `recommender_service_models.py`（281 行）

| 項目 | 内容 |
|---|---|
| 役割 | 外部の推薦サービス TAN_recommender との送受信モデルを定義する。推薦要求、行動フィードバックの送信、効果結果の送信の 3 種類がある |
| 主要な公開要素 | ・`RecommendationDecideRequest`／`RecommendationDecideResponse`：推薦要求（`/v1/recommendations/decide`）。要求は `request_id`、`context_id`、`driver_id`、`target_effect`、`event_type`、`RecommenderSafetyContext`（危険場面、高覚醒回避、自動再生可否）、`MusicPreferences`、`RecommenderStateSummary`（感情ラベルとスコア、疲労度、ストレス度、心拍数）、`RecommenderDrivingSummary`（道路種別、交通量、速度、連続運転時間、天候、車室モード、現地時刻）、`RecommenderCandidatePolicy`、`intervention_context`（任意）を持つ。応答は `recommendation_id`、`candidate_source`、`degraded`、`confidence`、`RecommendationCandidate` のリスト（track_id、曲名、アーティスト、スコア、スコア内訳、推薦理由など）、`RecommenderTrace`<br>・`RecommenderCandidatePolicy`：取得件数（1〜20、既定 3）、許可する候補ソース（`item_cf`、`cf_seed_fallback`、`spotify_search_fallback`）、除外する track_id のリスト<br>・`InterventionContext`／`InterventionPreviousAttempt`：継続介入ループ（Phase C）の再推薦時にのみ付与する。介入 ID、試行番号、ベースラインと現在の Fusion 平均、目標帯までの距離、再生済みの track_id、試行ごとの判定結果（`achieved`、`improving`、`plateau`、`worsening`、`unknown`）、残り試行回数<br>・`RecommendationFeedbackRequest`／`RecommendationFeedbackResponse`：行動フィードバック（`/v1/recommendations/feedback`）。`context_id`、`driver_id`、`track_id`、`user_action`、`observe_at_sec`、`RecommendationFeedbackStateDelta`（心拍数・ストレス・感情スコアの変化量）、`RecommendationFeedbackPlaybackSnapshot`。応答の `mapped_action` は `LIKE`／`DISLIKE`／`SKIP`<br>・`RecommendationEffectOutcomeRequest`／`RecommendationEffectOutcomeResponse`：効果結果（`/v1/recommendations/effect-outcome`）。`play_session_id`、`context_id`、`driver_id`、`track_id`、目標効果、ベースライン窓と効果窓の平均・件数、カバレッジ率、`oriented_gain`、暫定評価 `EffectGrade`（`good`、`neutral`、`bad`、`early_skip`、`late_skip`、`unknown`、`discarded`）、未判定理由、終了理由、完了率、スキップ位置、ルール版、発生時刻、`metadata`（任意の辞書）。応答は `event_key`、`baseline_band` を含む |
| 主な検証規則 | ・応答の `candidate_source` は任意の文字列を受け入れる。文字列以外の値と空文字は `"none"` に正規化する（`normalize_candidate_source()`）<br>・Fusion 平均は 1〜5、目標帯までの距離は 0〜4、`oriented_gain` は −4〜4、カバレッジ率・完了率・スコア・確信度は 0〜1<br>・試行番号は 1 以上、件数類と再生位置は 0 以上<br>・効果結果要求の ID 類（`play_session_id`、`context_id`、`driver_id`、`track_id`）と `rule_version` は 1 文字以上<br>・`observe_at_sec` は 30 または 120 |
| 依存 | `request_models`（`MusicPreferences` と列挙型）、`response_models`（`TargetEffect`） |
| 永続化／外部通信 | なし（送受信は `services/music_recommender_client.py` が行う） |
| 備考 | 継続介入ループ以外からの推薦要求では、`intervention_context` は null、`exclude_track_ids` は空リストとなる |

##### ④ `tension_models.py`（246 行）

| 項目 | 内容 |
|---|---|
| 役割 | 緊張度計測サービス TAN_tension から取得する運転者状態とヘルスチェック応答を、契約 v1 に沿って厳格に検証する |
| 主要な公開要素 | ・`TensionDriverState`：スキーマ版（`"1.0"` 固定）、送信元（`"TAN_tension"` 固定）、計測セッション ID（UUID）、通番 `sequence`、モード（`realtime`／`analysis`）、`is_live`、`running`、計測状態（`not_started`、`waiting`、`valid`、`degraded`、`stale`、`stopped`）、`freshness`、`measurement`、`quality`<br>・`TensionMeasurement`：`TensionAuMeasurement`（AU レベル）、`TensionRriMeasurement`（RRI の項目名、値、レベル、元のタイムスタンプ文字列、受信時刻）、`TensionFusionMeasurement`（Fusion レベル）<br>・`TensionQuality`：AU・RRI・Fusion それぞれの有効性、AU の成功フラグと信頼度、経過秒数、RRI の元状態、理由コードのリスト（`TensionReason`、12 種類）<br>・`TensionFreshness`：更新時刻、サーバー時刻、経過秒数、失効までの秒数<br>・`TensionHealthResponse`：ヘルスチェック応答（`status="ok"`、サービス名、スキーマ版、サーバー時刻）<br>・`TensionContractModel`：上記の共通基底クラス |
| 主な検証規則 | ・全モデルで未知のフィールドを拒否する（`extra="forbid"`）。数値・真偽値・文字列は厳密型とし、型の自動変換を行わない<br>・AU、RRI、Fusion のレベルは 1〜5 の整数<br>・時刻は末尾が `Z` の ISO 8601 文字列で、かつ UTC であること<br>・失効までの秒数は 1〜3,600、経過秒数は 0 以上、AU 信頼度は 0〜1、AU 成功フラグは 0 または 1<br>・`quality.reasons` に重複を許さない<br>・項目間の整合（`validate_contract_invariants()`）：AU が有効ならレベルがあり、成功フラグが 1、信頼度が 0.8 以上、経過秒数があること。RRI が有効なら計測値と元情報がすべて揃うこと。Fusion が有効なら AU と RRI も有効であること。それぞれ無効ならレベル（RRI は値も）が null であること。`analysis` モードは live にならない。live は `realtime` かつ `running` であること。`running` なら計測セッション ID が必須。`not_started` は計測セッション ID が null かつ通番 0 で、live・running でないこと。`valid` は running かつ AU・RRI・Fusion がすべて有効で、理由コードがないこと。`stopped` は live・running でないこと |
| 依存 | なし（Pydantic のみ） |
| 永続化／外部通信 | なし（受信は `integrations/tension_client.py` が行い、本モデルで検証する） |
| 備考 | `TensionDriverState` は `tension/v1/tension_driver_state_v1.schema.json` に対応する。`TensionHealthResponse` に対応する JSON Schema はない |

##### ⑤ `intervention_models.py`（73 行）

| 項目 | 内容 |
|---|---|
| 役割 | 継続介入ループの参照 API（`api/routes_intervention.py`）の応答モデルを定義する |
| 主要な公開要素 | ・`InterventionActiveResponse`（`GET /intervention/active`）：ループの有効・無効、介入中かどうか、運転者 ID、介入の概要、シャドーモードかどうか（既定 true）<br>・`InterventionSummary`：介入 ID、運転者 ID、状態、目標効果と目標帯の上下限、目標判定のルール版、試行番号と上限、残り候補数、ベースラインと現在の Fusion 平均、目標帯までの距離、連続評価不能回数、検証中の逆戻り回数、開始時刻、期限、最終評価時刻、終了理由。Fusion のサンプル列は含まない<br>・`InterventionTransitionsResponse`（`GET /intervention/{intervention_id}/transitions`）：結果（`found`／`not_found`／`disabled`）、介入 ID、遷移記録（辞書のリスト）<br>・`InterventionMetricsResponse`（`GET /intervention/metrics`）：ループの有効・無効、シャドーモードかどうか、集計時間幅（既定 24 時間）、`runtime`（プロセス内のカウンタ）、`history`（DB からの集計） |
| 主な検証規則 | 型の検証のみ。値域の制約はない |
| 依存 | なし（Pydantic のみ） |
| 永続化／外部通信 | なし |
| 備考 | 遷移記録は `music_intervention_transition` の行をそのまま返すため、評価窓の統計値（`fusion_window_json`）を含む |

##### ⑥ `playback_observation_models.py`（69 行）

| 項目 | 内容 |
|---|---|
| 役割 | 再生観測 API（`api/routes_playback_observation.py`）の要求・応答モデルを定義する |
| 主要な公開要素 | ・`PlaybackObservationStartRequest`（`POST /playback/observation/start`）：システムが再生を開始した曲の track_id<br>・`PlaybackObservationStopRequest`（`POST /playback/observation/stop`）：終了理由、再生位置<br>・`PlaybackObservationActionResponse`：結果（`accepted`／`ignored`／`disabled`）とメッセージ<br>・`PlaybackObservationStatusResponse`（`GET /playback/observation/status`）：設定上の有効・無効、ループ実行中かどうか、オーナーリースの状態、最終 tick 時刻、最終エラー、バッファ中のサンプル数、ポーリング間隔、効果結果送信の有効・無効、送信待ち件数（`pending`／`exhausted`）、各種カウンタ、実行中の再生セッション<br>・`PlaybackObservationSessionResponse`（`GET /playback/observation/{play_session_id}`）：結果（`found`／`not_found`）と再生セッションの詳細<br>・`PlaybackObservationRecentResponse`（`GET /playback/observation/recent`）：運転者 ID、直近の観測結果、評価別の件数分布 |
| 主な検証規則 | ・track_id は 1 文字以上<br>・クライアントが申告できる終了理由は `user_skip`（既定）と `stopped` の 2 種類に限る<br>・再生位置は 0 以上 |
| 依存 | なし（Pydantic のみ） |
| 永続化／外部通信 | なし |

##### ⑦ `player_models.py`（53 行）

| 項目 | 内容 |
|---|---|
| 役割 | Spotify プレーヤー関連 API（`api/routes_player.py`）の要求・応答モデルを定義する |
| 主要な公開要素 | ・`SpotifyTrackResolveRequest`／`SpotifyTrackResolveResponse`（`POST /player/resolve`）：曲名（必須）、アーティスト、アルバム、市場（既定 `JP`）、取得件数（既定 5）で楽曲を検索する。応答は結果（`matched`／`not_found`／`mocked`）、選択した曲、候補一覧<br>・`SpotifyTrackMetadata`：track_uri、曲名、アーティスト、アルバム、画像 URL、外部 URL、取得元（`spotify`／`mock`）<br>・`SpotifyPlayerTokenResponse`（`GET /player/token`）：トークンの有無、アクセストークン、トークン種別、スコープ、有効秒数、取得元（`oauth`／`static_env`／`none`）<br>・`LatestRecommendationsResponse`（`GET /player/latest-recommendations`）：context_id、目標効果、再生対象の track_id、推薦リスト（`response_models.Recommendation`）<br>・`PlayerConfigResponse`（`GET /player/config`）：自動観測の有効・無効 |
| 主な検証規則 | 曲名は 1 文字以上、市場は英大文字 2 文字、取得件数は 1〜20 |
| 依存 | `response_models`（`Recommendation`） |
| 永続化／外部通信 | なし |
| 備考 | `SpotifyPlayerTokenResponse` は Spotify のアクセストークンを含む。`/player/token` は TAN_recommender から取得したトークン、または本体側で保持するトークンを、このモデルでクライアントに返す（第 7.4 節を参照） |

##### ⑧ `__init__.py`（2 行）

パッケージを宣言するためのファイル。コメント 1 行（`# Package marker.`）のみで、実行されるコードはない。

---

#### (3) 本パッケージが取り扱うデータ

本パッケージは型定義のみを持ち、データの保存やログ出力は行わない。保存先は利用する側のモジュール（第 4.6 節など）で決まる。

| データ | 区分 | 定義するモデル | 備考 |
|---|---|---|---|
| 運転者 ID（`driver_id`） | 個人を識別し得る情報 | `UserProfile`、`MusicPlaybackExecuteRequest`、`RecommendationDecideRequest`、`RecommendationFeedbackRequest`、`RecommendationEffectOutcomeRequest`、`InterventionSummary`、`InterventionActiveResponse`、`PlaybackObservationRecentResponse` | |
| 年齢帯（`age_band`） | 個人の属性 | `UserProfile` | |
| 音楽・運転の嗜好 | 個人の嗜好 | `MusicPreferences`、`DrivingPreferences` | TAN_recommender にも送信される |
| 感情・疲労・ストレスのスコア、心拍数、およびその変化量 | 生体由来データ | `CurrentState`、`RecommenderStateSummary`、`CurrentStateDelta`、`RecommendationFeedbackStateDelta` | |
| AU・RRI・Fusion のレベル、RRI の値 | 生体由来データ | `TensionDriverState`（`TensionMeasurement`） | TAN_tension から受信する |
| Fusion 平均、目標帯までの距離、効果量などの統計値 | 生体由来データ（集計値） | `InterventionContext`、`InterventionSummary`、`RecommendationEffectOutcomeRequest` | Fusion のサンプル列そのものは API 応答に含めない |
| 運転状況（道路種別、速度、交通量、連続運転時間、天候、現地時刻、車室モード） | 運転状況 | `DrivingContext`、`Environment`、`RecommenderDrivingSummary` | |
| 再生デバイス ID（`device_id`） | 端末識別子 | `MusicPlaybackExecuteRequest`、`response_models.PlaybackAction` | |
| TAN_tension の計測セッション ID（`session_id`） | 計測の識別子 | `TensionDriverState` | |
| Spotify アクセストークン | 認証情報 | `SpotifyPlayerTokenResponse` | `/player/token` の応答としてクライアントに返す |
| 楽曲 ID、曲名、アーティスト | 一般情報 | 各推薦・再生関連モデル | |

#### (4) 関連テスト・検証ツール
- `test/test_recommender_service_models.py`：`RecommendationDecideResponse` の `candidate_source` について、未知の文字列を受け入れること、不正な値を `"none"` に正規化することを確認する
- `test/test_spotify_player.py`：`response_models` のモデルで最新の推薦を組み立て、`/player/latest-recommendations` などの応答を確認する
- `test/test_mock_event_trigger_ui.py`：`tools/mock_event_trigger_ui.py` が生成する推薦判定要求を確認する。同ツールは要求を `MusicDecisionRequest` で検証するため、間接的に本モデルを通る
- 検証ツール：`tools/tension_bridge.py`（`MusicDecisionRequest`、`MusicDecisionResponse`、`TensionDriverState` を使用）、`tools/fusion_coverage_probe.py`（`TensionDriverState` を使用）、`tools/mock_event_trigger_ui.py`（`MusicDecisionRequest` で要求を検証）
- リポジトリ直下 `test/`：`test_contract_schemas.py`（5 件）、`test_tension_contract.py`（9 件）、`test_recommender_intervention_contract.py`（7 件）（第 9 章を参照）

### 4.5 インフラ層：`app/infra/`

本節は `app/infra/` 直下の 8 ファイルを対象とする。サブパッケージの `repositories/` は 4.6、`config_editor/` は 4.7 で説明する。

#### (1) パッケージ概要

| 項目 | 内容 |
|---|---|
| 目的 | アプリケーション全体で共有する基盤部品を提供する。具体的には、設定値の読込み（`Settings`）、DB エンジンの生成、プロセス内の冪等性ストアと最新推薦結果ストア、ログ出力の初期化、バックグラウンドループの単一オーナーリースである |
| ファイル数／行数 | 8 ファイル／741 行 |
| 最終変更コミット | `e7e69db`（2026-10-07） |
| 呼び出し元 | `main.py`（ログ初期化、設定読込み、オーナーリースの生成）、`infra/repositories/` の各リポジトリ（DB エンジン）、`migrations/env.py`（DB 接続先）、`services/playback_service.py`（冪等性ストア）、`services/decision_service.py` と `api/routes_player.py`（最新推薦結果ストア）、`api/routes_playback_observation.py`（リースの状態参照）、サービス層・API 層・アダプタの各所（`get_settings()`）、`infra/config_editor/`（設定定義と UI メタデータ） |
| 永続化先 | `music_loop_owner_lease`（`owner_lease.py` のみ）。その他のファイルはプロセス内メモリにのみ保持する |
| 外部通信 | PostgreSQL（`db.py` のエンジン経由。`owner_lease.py` が直接 SQL を発行する）。Redis への接続処理は持たない |
| 主な設定 | `DATABASE_URL`（既定は localhost:5432 の `eos_music`）、`REDIS_URL`（既定 `redis://localhost:6379/0`。定義のみで、読み取るコードはない）、`LOOP_OWNER_LEASE_TTL_SEC`（既定 60 秒）、`LOOP_OWNER_LEASE_HEARTBEAT_SEC`（既定 10 秒）。全設定項目は第 6 章を参照 |

##### 部品の構成

| 区分 | ファイル | 保持場所 | 生成のタイミング |
|---|---|---|---|
| 設定 | `settings.py`、`settings_meta.py` | プロセス内（`lru_cache` で 1 インスタンス） | 初回の `get_settings()` 呼出し時 |
| 接続 | `db.py` | プロセス内のモジュール変数（シングルトン） | 初回の `get_engine()` 呼出し時 |
| プロセス内ストア | `idempotency.py`、`latest_decision.py` | プロセス内メモリ。再起動で消える | モジュール読込み時（利用側でインスタンスを保持） |
| 多重起動対策 | `owner_lease.py` | `music_loop_owner_lease` テーブル | `main.py` の lifespan で、`PLAYBACK_OBSERVATION_ENABLED=true` の場合のみ |
| ログ | `logging.py` | 標準エラー出力 | `main.py` の読込み時 |

##### オーナーリースの動作

```
main.py lifespan ──► OwnerLease.start()      1 回目の取得を同期的に試みる
                         │                    取得できれば on_acquired（ループ起動）
                         ▼
                     OwnerLease.run()         heartbeat_sec ごとに繰り返す
                         ├─ 保持中：renew()   失敗が TTL 以上続いたら on_lost（ループ停止）
                         │                    他者に奪われていたら直ちに on_lost
                         └─ 待機中：acquire() 期限切れのリースのみ取得できる
main.py 終了時 ────► OwnerLease.stop()       リース行を削除して手放す
```

---

#### (2) ファイル別説明

##### ① `settings.py`（270 行）

| 項目 | 内容 |
|---|---|
| 役割 | 環境変数および `.env` から読み込むアプリケーション設定の定義。pydantic-settings の `BaseSettings` を継承する |
| 主要な公開要素 | `Settings`（70 項目）、`get_settings()`（`lru_cache` によりプロセス内で 1 インスタンスを共有する） |
| 入力 | プロセスの環境変数、カレントディレクトリの `.env`（UTF-8）。未定義のキーは無視する（`extra="ignore"`） |
| 出力 | 型変換済みの設定値 |
| 主な判定規則 | モデル検証（`_check_intervention_invariants`）により、介入ループのパラメータ間の整合性とリース時間の関係を起動時に検査し、違反があれば例外で起動を止める。規則の一覧は第 6 章 6.9 を参照 |
| 依存 | `settings_meta.Ui`（各項目に UI 用メタデータを付ける） |
| 永続化／外部通信 | なし |
| 備考 | 各項目は `Annotated[型, Ui(...)]` で宣言され、設定エディタ（4.7）はこの定義から編集画面を組み立てる。`get_settings()` はキャッシュされるため、実行中に `.env` を変更しても再起動するまで反映されない |

##### ② `settings_meta.py`（45 行）

| 項目 | 内容 |
|---|---|
| 役割 | 設定項目に付与する UI メタデータの型定義。設定の解析・検証の動作には影響しない |
| 主要な公開要素 | `Ui`（frozen dataclass）、型エイリアス `Tier`、`Risk`、`Process` |
| `Ui` の属性 | `group`（画面上のグループ）、`tier`（`switch`／`tuning`／`connection`／`secret`／`internal`。既定 `tuning`）、`risk`（`normal`／`caution`／`high`。既定 `normal`）、`requires`（前提となる他のスイッチ）、`restart`（変更時に再起動が必要なプロセス。`backend`／`tension_bridge`／`fusion_probe`）、`pending_signoff`（業務確認待ちの値）、`locked`（UI からの変更を禁止する理由のロケールキー） |
| 依存 | なし（標準ライブラリのみ） |
| 永続化／外部通信 | なし |
| 備考 | `tier="secret"` の項目は設定エディタで値を表示しない（4.7 参照）。`locked` は現行では `INTERVENTION_OBSERVE_TAKEOVER` のみに付いている |

##### ③ `owner_lease.py`（358 行）

| 項目 | 内容 |
|---|---|
| 役割 | 再生観測ループと介入ループを 1 プロセスだけが動かすための、DB を調停役とする単一オーナーリース |
| 主要な公開要素 | `LeaseConfig`（`name="loop_owner"`、`ttl_sec`、`heartbeat_sec`）、`OwnerLeaseRepository`（`acquire()`、`renew()`、`release()`）、`OwnerLease`（`start()`、`run()`、`stop()`、`status()`、`held`）、`build_owner_id()`、`get_owner_lease()` / `set_owner_lease()`（プロセス内で共有するハンドル） |
| 入力 | TTL とハートビート間隔（`main.py` が設定値 `LOOP_OWNER_LEASE_TTL_SEC`、`LOOP_OWNER_LEASE_HEARTBEAT_SEC` から渡す）、リース取得・喪失時のコールバック |
| 出力 | コールバックの呼出し（取得時に `on_acquired`、喪失時に `on_lost`）、`status()` によるリース状態（オーナー ID、保持の有無、TTL、ハートビート間隔、連続更新失敗回数、最終更新時刻） |
| 主な判定規則 | ・オーナー ID は `ホスト名:PID:UUID 先頭 8 桁` とし、PID が再利用されても別のオーナーとして扱う<br>・取得は `INSERT ... ON CONFLICT (lease_name) DO UPDATE ... WHERE 期限切れ OR 自分自身` の 1 文で行い、同時に起動しても 1 プロセスしか取得できない<br>・更新は `heartbeat_sec` ごとに行う。1 回の失敗では手放さず、最後の成功から TTL 以上経過した時点でループを停止する<br>・更新対象の行が自分のものでなくなっていた場合は、直ちにループを停止する<br>・取得時に DB エラーが起きた場合は「空いている」とはみなさず、待機を続ける<br>・待機中のプロセスは周期的に取得を再試行し、リースが空けば自ら昇格する |
| 永続化 | `music_loop_owner_lease`（`lease_name`、`owner_id`、`acquired_at_utc`、`heartbeat_at_utc`、`expires_at_utc`、`hostname`、`pid`）。期限は DB の `NOW()` を基準とする。正常終了時は行を削除する |
| 依存 | `infra.db.get_engine` |
| 外部通信 | PostgreSQL のみ |
| 障害時の挙動 | `acquire()` と `renew()` は DB エラーを呼び出し元へ伝える（`OwnerLease` 側でログに記録し、待機または期限判定に回す）。`release()` は失敗をログに記録して処理を続ける。周期処理の予期しない例外はログに記録し、ループ自体は継続する |
| 運用監視 | `status()` の内容は `GET /playback/observation/status` の `owner` として返される。待機中のインスタンスと観測無効のインスタンスはこの値で区別できる |
| 備考 | リースを使うのは `PLAYBACK_OBSERVATION_ENABLED=true` の場合のみである。無効の場合はリースを生成せず、バックグラウンドループも起動しない |

##### ④ `db.py`（17 行）

| 項目 | 内容 |
|---|---|
| 役割 | SQLAlchemy の非同期エンジンをプロセス内で 1 つだけ生成して返す |
| 主要な公開要素 | `get_engine()` |
| 処理概要 | 初回呼出し時に `DATABASE_URL` から `create_async_engine(..., pool_pre_ping=True)` でエンジンを生成し、以後は同じエンジンを返す |
| 依存 | `infra.settings` |
| 外部通信 | PostgreSQL（asyncpg ドライバ）。接続は利用側の SQL 実行時に確立される |
| 備考 | 呼び出し元は `owner_lease.py` と `infra/repositories/` の 4 リポジトリである |

##### ⑤ `idempotency.py`（20 行）

| 項目 | 内容 |
|---|---|
| 役割 | 再生指示の重複実行を防ぐための、プロセス内メモリの冪等キーストア |
| 主要な公開要素 | `InMemoryIdempotencyStore`（`acquire(key, ttl_sec=120)`） |
| 処理概要 | `acquire()` のたびに期限切れのキーを削除する。同じキーが期限内に存在すれば `False`、存在しなければ期限（現在時刻＋`ttl_sec`）とともに登録して `True` を返す |
| 呼び出し元 | `services/playback_service.py`（キーは要求の `idempotency_key`、指定がなければ `{context_id}:{action}:{track_id}`、TTL 120 秒） |
| 永続化／外部通信 | なし |
| 備考 | プロセスごとに独立しており、複数プロセス間では重複を検出できない。再起動で内容は消える |

##### ⑥ `latest_decision.py`（44 行）

| 項目 | 内容 |
|---|---|
| 役割 | 直近 1 件の推薦判定結果をプロセス内メモリに保持し、保存済みの判定を検索する |
| 主要な公開要素 | `InMemoryLatestDecisionStore`（`save()`、`get()`、`clear()`）、モジュール共有インスタンス `latest_decision_store`、`find_decision_response(context_id=None, repository=None)` |
| 入力 | `MusicDecisionResponse`（推薦判定 API の応答） |
| 主な判定規則 | `find_decision_response()`：`context_id` 指定時は DB（`music_recommendation_snapshot`）を検索し、無ければメモリ上の判定のコンテキスト ID が一致する場合に限りそれを返す。未指定時は DB の最新、無ければメモリ上の最新を返す |
| 呼び出し元 | `services/decision_service.py`（判定のたびに `save()`）、`api/routes_player.py`（`/player/latest-recommendations`）と `api/routes_decision.py`（`/decision/latest`）が `find_decision_response()` を使う |
| 永続化／外部通信 | なし。保持するのは最後の 1 件のみで、運転者ごとには分けない |

##### ⑦ `logging.py`（9 行）

| 項目 | 内容 |
|---|---|
| 役割 | Python 標準 `logging` のルートロガーを初期化する |
| 主要な公開要素 | `configure_logging()` |
| 処理概要 | `logging.basicConfig(level=INFO, format="%(asctime)s %(levelname)s %(name)s %(message)s")` を呼ぶ |
| 出力先 | 標準エラー出力（`basicConfig` の既定のハンドラ）。ファイル出力、ローテーション、マスキングの設定は持たない |
| 呼び出し元 | `main.py`（モジュール読込み時） |
| 備考 | 各モジュールが出力するログの内容は、それぞれのモジュールの説明と第 7 章を参照 |

##### ⑧ `__init__.py`（2 行）

パッケージを宣言するためのファイル。コメント行（`# Package marker.`）のみを含む。

---

#### (3) 本パッケージが取り扱うデータ

| データ | 区分 | 保存先 | 備考 |
|---|---|---|---|
| DB 接続文字列（`DATABASE_URL`） | 認証情報（ユーザー名・パスワードを含み得る） | プロセス内メモリ（`Settings`）、`.env` | 本パッケージはログに出力しない |
| Spotify アクセストークン、クライアントシークレット（`SPOTIFY_TOKEN`、`SPOTIFY_CLIENT_SECRET`） | 認証情報 | プロセス内メモリ（`Settings`）、`.env` | 定義のみ。利用箇所は 4.8 を参照 |
| オーナー ID（ホスト名・PID・乱数） | 端末識別子（サーバーのホスト名） | `music_loop_owner_lease`、ログ、`/playback/observation/status` の応答 | リースの取得・待機時にログへ出力する |
| ホスト名、PID | 端末識別子（サーバーのホスト名） | `music_loop_owner_lease` | |
| 冪等キー | 一般情報（context_id、操作、楽曲 ID から成る） | プロセス内メモリ（最長 120 秒） | |
| 最新の推薦判定結果 | 一般情報（推薦内容、楽曲 ID） | プロセス内メモリ（直近 1 件） | 運転者 ID のフィールドは持たない |

個人を識別し得る情報および生体由来データは、本パッケージでは扱わない。

#### (4) 関連テスト・検証ツール
- `test/test_spotify_player.py`：`latest_decision_store` に推薦結果を保存し、最新推薦の取得 API を検証する（テスト後に `clear()` する）
- `settings.py`、`settings_meta.py` は `tools/settings_ui.py`（設定エディタの画面）から 4.7 のパッケージ経由で利用される
- `db.py`、`logging.py`、`settings_meta.py` を直接対象とするテストはない
- リポジトリ直下 `test/`：`test_idempotency.py`（4 件）、`test_owner_lease.py`（21 件）、`test_intervention_settings.py`（17 件）、`test_env_example_parity.py`（6 件）（第 9 章を参照）

### 4.6 リポジトリ：`app/infra/repositories/`

#### (1) パッケージ概要

| 項目 | 内容 |
|---|---|
| 目的 | PostgreSQL の業務テーブルに対する読み書きを、SQL 文（SQLAlchemy の `text()`）で行うデータアクセス層。推薦結果、行動フィードバック、再生観測、継続介入の各データを扱う |
| ファイル数／行数 | 5 ファイル／1,829 行 |
| 最終変更コミット | `5cef254`（2026-09-01） |
| 呼び出し元 | `services/decision_service.py`、`services/feedback_engine.py`、`services/playback_observation/service.py`・`forwarder.py`、`services/intervention/coordinator.py`・`executor.py`・`rerecommender.py`・`starter.py`、`api/routes_player.py`、`api/routes_playback_observation.py`、`api/routes_intervention.py` |
| 永続化先 | `music_recommendation_snapshot`、`music_recommendation_item`、`music_feedback_event`、`music_playback_session`、`music_playback_tension_sample`、`music_playback_outcome`、`music_intervention_session`、`music_intervention_transition`、`music_intervention_candidate` の 9 テーブル。列定義は DB 定義書（`docs/specifications/database_schema_jp.md`）および第 4.10 節のマイグレーションを参照 |
| 外部通信 | PostgreSQL への接続のみ（`app.infra.db.get_engine()` が生成する非同期エンジンを使用） |
| 主な設定 | `DATABASE_URL`（接続先。既定はローカルの `eos_music` データベース）。このほか、呼び出し元が設定値を引数として渡す：`OBSERVATION_RECOMMENDATION_LOOKUP_WINDOW_MIN`（推薦との照合範囲、既定 120 分）、`OBSERVATION_SAMPLE_RETENTION_DAYS`（Fusion サンプルの保持日数、既定 90 日）、`OBSERVATION_FORWARD_MAX_ATTEMPTS`（効果結果の送信試行上限、既定 5 回）。リポジトリ自身は設定を読まない |

##### テーブル別の操作

| テーブル | 書込み（クラスと操作） | 読出し |
|---|---|---|
| `music_recommendation_snapshot` | `RecommendationRepository`：UPSERT（`context_id` で一意） | `RecommendationRepository`、`PlaybackObservationRepository.find_recommended_track()` |
| `music_recommendation_item` | `RecommendationRepository`：スナップショット単位で全件 DELETE 後に再 INSERT | `PlaybackObservationRepository.find_recommended_track()` |
| `music_feedback_event` | `FeedbackRepository`：冪等キーによる INSERT（重複は無視） | なし（本パッケージに読出し処理はない） |
| `music_playback_session` | `PlaybackObservationRepository`：INSERT（重複は無視）、終了時の UPDATE、起動時の一括 UPDATE | `PlaybackObservationRepository`、`InterventionRepository.list_attempt_results()` |
| `music_playback_tension_sample` | `PlaybackObservationRepository`：一括 INSERT（重複は無視）、保持期間を過ぎた行の DELETE | `PlaybackObservationRepository.get_session_detail()`（件数のみ） |
| `music_playback_outcome` | `PlaybackObservationRepository`：UPSERT（`play_session_id` で一意）、送信状態の UPDATE | `PlaybackObservationRepository` |
| `music_intervention_session` | `InterventionRepository`：INSERT（トリガー単位で冪等）、楽観的排他制御付き UPDATE | `InterventionRepository` |
| `music_intervention_transition` | `InterventionRepository`：INSERT（追記のみ） | `InterventionRepository` |
| `music_intervention_candidate` | `InterventionRepository`：INSERT（重複は無視）、確保・解除の UPDATE | `InterventionRepository` |

##### 障害時の方針

| 方針 | 対象 |
|---|---|
| 例外を呼び出し元へ送出する | `InterventionRepository.advance()`、`InterventionRepository.claim_next_candidate()` |
| 例外を捕捉して警告ログを出し、False／None／0／空リストを返す | 上記以外のすべてのメソッド |

---

#### (2) ファイル別説明

##### ① `intervention_repository.py`（901 行）

| 項目 | 内容 |
|---|---|
| 役割 | 継続介入ループ（第 4.3.4 節）のセッション、状態遷移の監査記録、候補キューを永続化する |
| 主要な公開要素 | `InterventionRepository`、`InterventionSessionRow`（セッション 1 行の読取り結果）、`SessionUpdate`（1 回の状態遷移で書き込む項目）、`ClaimedCandidate`（確保した候補と残り件数）、`TransitionRow`（監査記録 1 行）、`ACTIVE_STATES`（`idle`、`selecting`、`playing`、`evaluating`、`verifying`、`suspended`） |
| 対象テーブル | `music_intervention_session`、`music_intervention_transition`、`music_intervention_candidate`（読み書き）、`music_playback_session`（読取りのみ） |
| 処理概要 | ・`create_if_absent()`：セッションを状態 `selecting` で INSERT する。介入 ID は UUID で採番する。`trigger_context_id` の一意制約に対して `ON CONFLICT DO NOTHING` とし、同じトリガーが再送された場合は既存のセッションを返す（冪等）。同じ運転者に別のアクティブなセッションがある場合は部分一意インデックスの違反となり、None を返す。トリガー時の情報は `metadata_json`（JSONB）に保存する<br>・`load()`／`load_by_trigger()`／`load_active()`／`list_active()`：介入 ID、トリガーの context_id、運転者 ID（アクティブな状態に限る）でセッションを SELECT する<br>・`advance()`：楽観的排他制御付きの UPDATE。`version` が期待値と一致する場合に限り更新し、`version` を 1 加算して新しい値を返す。一致しない場合は None を返す。Fusion 平均、距離、最終評価時刻は、渡された値が None の場合に既存の値を保持する。再生デバイス ID は明示的に消去を指定した場合に限り NULL にし、None の場合は既存の値を保持する<br>・`append_transition()`：監査記録を INSERT する（追記のみで、更新・削除は行わない）。評価窓の詳細は `fusion_window_json`（JSONB）に保存する<br>・`insert_candidates()`：候補を一括 INSERT する。順位は既存の最大順位の次から連番とし、入力の順序を保つ。既にキューにある track_id は除外し、一意制約の違反は `ON CONFLICT DO NOTHING` で無視する（冪等）。`source` に `initial` または `attempt_{n}` を記録する<br>・`claim_next_candidate()`：順位が最も小さい `pending` の候補を `FOR UPDATE SKIP LOCKED` で 1 件確保して `played` に更新し、同じ SQL 文で残りの件数を数える<br>・`release_candidate()`：`played` の候補を `pending` に戻し、試行番号と再生時刻を NULL にする<br>・`count_pending_candidates()`／`list_candidates()`：候補の件数・一覧を SELECT する<br>・`list_attempt_results()`：`music_playback_session` から、当該介入で終了済みの試行の track_id と切替理由（`policy_switch_reason`）を試行順に取得する。判定結果 5 種類以外の理由は `unknown` に置き換える<br>・`metrics_summary()`：指定時刻以降について、終了状態別の件数（session）、評価結果別の件数と遷移理由別の件数（transition）、評価間隔の統計（件数、最小、平均、中央値、最大）を集計する<br>・`list_transitions()`：介入 ID を指定して、遷移記録を発生時刻順に最大 `limit` 件取得する |
| 冪等性・排他制御 | トリガー単位のセッション作成（`trigger_context_id` の一意制約）、運転者ごとのアクティブなセッションは 1 件まで（部分一意インデックス）、セッション更新の楽観的排他制御（`version`）、候補の重複排除（介入 ID と順位、介入 ID と track_id の一意制約）、候補確保時の行ロック（`SKIP LOCKED`） |
| 依存 | `app.infra.db.get_engine` |
| 外部通信 | PostgreSQL のみ |
| 障害時の挙動 | `advance()` と `claim_next_candidate()` は例外を呼び出し元へ送出する。`create_if_absent()` はすべての例外を捕捉して None を返す。その他のメソッドは警告ログを出し、False／0／空リスト／None を返す |
| 備考 | `ACTIVE_STATES` は、マイグレーション `20260901_intervention_loop` の部分一意インデックスの条件と同じ状態の集合である |

##### ② `playback_observation_repository.py`（581 行）

| 項目 | 内容 |
|---|---|
| 役割 | 再生観測のデータ（曲ごとの再生セッション、Fusion サンプル、観測結果）を永続化し、TAN_recommender への効果結果の送信状態を管理する |
| 主要な公開要素 | `PlaybackObservationRepository`、`RecommendedTrackMatch`（照合した推薦の context_id、運転者 ID、目標効果）、`SampleRow`（Fusion サンプル 1 件：再生開始からの経過ミリ秒、取得時刻、Fusion・AU・RRI のレベル、RRI の値、計測状態、Fusion の有効性、経過秒数、TAN_tension の通番と計測セッション ID、判定に使用できるか、理由）、`utc_now()` |
| 対象テーブル | `music_playback_session`、`music_playback_tension_sample`、`music_playback_outcome`（読み書き）、`music_recommendation_snapshot`、`music_recommendation_item`（読取りのみ） |
| 処理概要 | ・`find_recommended_track()`：指定した track_id を含む推薦のうち、指定分数以内に作成された最新のスナップショットの context_id、運転者 ID、目標効果を取得する<br>・`create_session()`：再生セッションを状態 `running` で INSERT する。`play_session_id`（主キー）が重複する場合は `ON CONFLICT DO NOTHING` で無視する。介入 ID と試行番号を紐付けられる<br>・`insert_samples()`：Fusion サンプルを一括 INSERT する。（`play_session_id`、`offset_ms`）の一意制約の違反は無視する<br>・`finish_session()`：終了時刻、終了理由、介入による切替理由、再生時間、スキップ位置、完了率、状態を UPDATE する。曲の長さは値が渡された場合に限り上書きする<br>・`insert_outcome()`：観測結果を UPSERT する。`play_session_id` が衝突した場合は、計測値、評価、理由、ルール版、運転状況を上書きし、`scored_at` を現在時刻にする。運転状況は `driving_context_json`（JSONB）に保存するが、現行の唯一の呼び出し元（`services/playback_observation/service.py`）は None を渡すため、空オブジェクト `{}` が保存される<br>・`list_pending_forward()`：未送信（`forwarded_at` が NULL）で、評価が `discarded` ではなく、送信試行回数が上限未満の観測結果を、再生セッションと結合して古い順に取得する<br>・`record_forward_failure()`：送信試行回数を 1 加算し、エラー文字列（先頭 500 文字）と試行時刻を記録する<br>・`mark_forwarded()`：送信完了時刻を記録する<br>・`forward_backlog()`：未送信の件数を、送信待ち（上限未満）と断念（上限到達）に分けて数える<br>・`close_stale_running_sessions()`：状態が `running` のまま残っているすべての再生セッションを `discarded` にし、終了理由（既定 `error`）と終了時刻を未設定の場合に限り補う。観測サービスの開始時に呼ばれる<br>・`get_session_detail()`：再生セッション、観測結果、サンプル件数を結合して 1 件取得する<br>・`list_recent_outcomes()`：運転者 ID（任意）で絞り込んだ観測結果を新しい順に取得する<br>・`grade_distribution()`：運転者 ID と期間（いずれも任意）で絞り込み、評価と未判定理由の組み合わせごとの件数を集計する<br>・`delete_samples_older_than()`：取得時刻が指定日数より古い Fusion サンプルを DELETE する。観測サービスの開始時に、保持日数が 1 以上の場合に呼ばれる |
| 冪等性 | 再生セッション（主キー）とサンプル（再生セッションと経過ミリ秒の組）の重複挿入を無視する。観測結果は再生セッションごとに 1 行とし、再計算時は上書きする |
| 依存 | `app.infra.db.get_engine` |
| 外部通信 | PostgreSQL のみ |
| 障害時の挙動 | すべてのメソッドが例外を捕捉し、警告ログを出して False／None／空リスト／0 を返す（`forward_backlog()` は送信待ち 0 件・断念 0 件を返す） |

##### ③ `recommendation_repository.py`（267 行）

| 項目 | 内容 |
|---|---|
| 役割 | 推薦判定の結果（応答全体と推薦の明細）を保存し、読み出す |
| 主要な公開要素 | `RecommendationRepository`、`SnapshotMetadata`（運転者 ID、目標効果、選択された track_id） |
| 対象テーブル | `music_recommendation_snapshot`（読み書き）、`music_recommendation_item`（書込み） |
| 処理概要 | ・`save_snapshot_and_items()`：スナップショットを UPSERT する（`context_id` が衝突した場合は全項目を上書きし、`created_at` を現在時刻にする）。同じトランザクション内で、そのスナップショットの明細を全件 DELETE してから再 INSERT する。明細は呼び出し元から渡されたスコア付きの行（スコアとその内訳）を用い、渡されない場合は応答の推薦リストから順位、スコア 0、再生対象かどうか（`selected`）を組み立てる。応答全体は `response_json`、trace は `trace_json`、スコアの内訳は `score_detail_json`（いずれも JSONB）に保存する<br>・`get_latest_decision_response()`：作成日時が最も新しいスナップショットの応答を `MusicDecisionResponse` として復元する<br>・`get_decision_response_by_context()`：context_id を指定して応答を復元する<br>・`get_snapshot_metadata()`：context_id を指定して、運転者 ID、目標効果、応答内の `playback_action.track_id` を取得する |
| 依存 | `app.infra.db.get_engine`、`schemas.response_models.MusicDecisionResponse` |
| 外部通信 | PostgreSQL のみ |
| 障害時の挙動 | すべてのメソッドが例外を捕捉し、警告ログを出す。保存は何も返さず、読出しは None を返す |

##### ④ `feedback_repository.py`（78 行）

| 項目 | 内容 |
|---|---|
| 役割 | `/observation/ingest` で受け付けた行動フィードバックを保存する |
| 主要な公開要素 | `FeedbackRepository`（`insert_feedback_event()`） |
| 対象テーブル | `music_feedback_event`（INSERT のみ） |
| 処理概要 | 冪等キーの一意制約に対して `ON CONFLICT DO NOTHING` で INSERT し、新規に挿入できた場合に限り True を返す。冪等キーは呼び出し元の `feedback_engine.py` が `{context_id}:{observe_at_sec}:{user_action}:{track_id}` の形式で生成する。状態の変化量は `delta_json`（JSONB）に保存する |
| 依存 | `app.infra.db.get_engine` |
| 外部通信 | PostgreSQL のみ |
| 障害時の挙動 | 例外を捕捉し、警告ログを出して False を返す。重複による不挿入と障害は、どちらも False となる |

##### ⑤ `__init__.py`（2 行）

パッケージを宣言するためのファイル。モジュール docstring（`Infrastructure repositories for recommendation persistence.`）のみで、実行されるコードはない。

---

#### (3) 本パッケージが取り扱うデータ

| データ | 区分 | 保存先（テーブル・列） | 備考 |
|---|---|---|---|
| 運転者 ID（`driver_id`） | 個人を識別し得る情報 | `music_recommendation_snapshot`、`music_feedback_event`、`music_playback_session`、`music_playback_outcome`、`music_intervention_session` の各 `driver_id` 列。`music_intervention_session.metadata_json` 内の推薦要求にも含まれる | `music_feedback_event` では、推薦が見つからない場合 `unknown` が保存される。一部の警告ログに出力される（下記） |
| Fusion・AU・RRI のレベル、RRI の値（時系列） | 生体由来データ | `music_playback_tension_sample`（`fusion_level`、`au_level`、`rri_level`、`rri_value` ほか） | 保持日数（既定 90 日）を過ぎた行は観測サービスの開始時に削除される |
| Fusion の統計値（平均、件数、カバレッジ率、効果量、目標帯までの距離、進捗） | 生体由来データ（集計値） | `music_playback_outcome`（`baseline_mean`、`effect_mean`、`coverage_ratio`、`oriented_gain` ほか）、`music_intervention_session`（`baseline_fusion_mean`、`current_fusion_mean`、`current_distance`、`previous_distance`）、`music_intervention_transition`（`current_distance`、`recent_progress`、`overall_progress`、`oriented_gain_snapshot`、`fusion_window_json`） | 本パッケージに削除処理はない |
| 心拍数・ストレス・感情スコアの変化量 | 生体由来データ | `music_feedback_event.delta_json` | |
| トリガー時の推薦要求（運転者 ID、感情・疲労・ストレス・心拍数、音楽の嗜好、運転状況、安全条件） | 個人を識別し得る情報、生体由来データ、嗜好、運転状況 | `music_intervention_session.metadata_json` | 内容は呼び出し元（`intervention/starter.py`）が設定する |
| 再生デバイス ID | 端末識別子 | `music_intervention_session.last_device_id`。`music_recommendation_snapshot.response_json` 内にも `playback_action.device_id` 項目がある | 現行の `decision_service.py` は応答の `device_id` を設定しないため、`response_json` 内の値は null となる |
| TAN_tension の計測セッション ID | 計測の識別子 | `music_playback_tension_sample`、`music_playback_session`、`music_intervention_session` の各 `tension_session_id` 列 | |
| 楽曲 ID、曲名、アーティスト | 一般情報（運転者 ID と結び付くため再生履歴となる） | `music_recommendation_item`（`track_id`、`title`、`artist`）、`music_feedback_event.track_id`、`music_playback_session`（`track_id`、`prev_track_id`）、`music_playback_outcome.track_id`、`music_intervention_candidate.track_id`、`music_recommendation_snapshot.response_json` | |
| 自由形式の JSON | — | `music_recommendation_snapshot`（`response_json`、`trace_json`）、`music_recommendation_item.score_detail_json`、`music_feedback_event.delta_json`、`music_playback_outcome.driving_context_json`（現行は常に `{}`）、`music_intervention_session.metadata_json`、`music_intervention_transition.fusion_window_json` | |
| 効果結果の送信エラー | 運用情報 | `music_playback_outcome.forward_error`（先頭 500 文字） | |
| 認証情報・トークン | — | 扱わない | DB 接続情報は `app.infra.db`（第 4.5 節）が扱う |

**ログ出力項目**：すべて WARNING レベルで、障害時と `advance()` の更新競合時に限り出力する。出力する項目は、運転者 ID（`create_if_absent()` の失敗時）、context_id、track_id（`find_recommended_track()` と `release_candidate()` の失敗時）、介入 ID、再生セッション ID、期待した `version`（`advance()` の競合時）、および例外の文字列である。

#### (4) 関連テスト・検証ツール
- 検証ツール：`tools/` に本パッケージを直接使用するツールはない
- リポジトリ直下 `test/`：`test_intervention_repository.py`（17 件）、`test_intervention_candidates.py`（16 件）、`test_playback_observation_repository_queries.py`（3 件）、`test_feedback_engine_ingest.py`（3 件）（第 9 章を参照）
- `feedback_repository.py` を対象とするテストはない

### 4.7 設定エディタ：`app/infra/config_editor/`

#### (1) パッケージ概要

| 項目 | 内容 |
|---|---|
| 目的 | `backend/.env` を安全に編集するための処理一式。編集可能な項目の収集、値の検証、高リスク変更の確認、差分表示、バックアップと原子的な書込み、監査記録、デプロイ前チェック、画面表示用の多言語リソースを提供する。画面そのもの（Gradio）は持たない |
| ファイル数／行数 | 11 ファイル／2,755 行（Python 8 ファイル 1,720 行、言語リソース JSON 3 ファイル 1,035 行） |
| 最終変更コミット | `e7e69db`（2026-10-07） |
| 呼び出し元 | `tools/settings_ui.py`（設定エディタの画面。`127.0.0.1` で待ち受ける）のみ。API サーバー（`main.py`）からは呼び出されない |
| 永続化先 | `backend/.env`（編集対象）、`backend/.env.bak/`（バックアップ `YYYYMMDD-HHMMSS-ffffff.env` を最大 20 世代、監査記録 `audit.jsonl`）。DB には書き込まない |
| 外部通信 | `preflight.py` のみ。PostgreSQL への TCP 接続と読取り専用の問合せ、TAN_recommender・TAN_tension・backend 自身への HTTP GET |
| 主な設定 | 本パッケージ自体の設定項目はない。編集対象は `Settings`（4.5、第 6 章）と `TensionBridgeSettings`（4.9）の全 80 項目 |

##### 保存処理の流れ

```
settings_ui ──► editor.load()              .env を読む（無ければ .env.example を雛形にする）
                    │
                editor.collect_changes()   画面の値と初期値を比べ、変更された項目だけを集める
                    │
                editor.save()
                    ├─ ロック項目への変更を拒否          LockedFieldError
                    ├─ 読込み後の外部変更を検出          ConcurrentModificationError
                    ├─ validation.validate()             ValidationFailedError
                    ├─ validation.high_risk_changes()    未確認なら ConfirmationRequiredError
                    ├─ env_file.with_updates()           変更行だけを書き換え、読み戻して検証
                    ├─ バックアップ（.env.bak/、20 世代）
                    ├─ env_file.write_atomic()           一時ファイル → fsync → os.replace
                    └─ 監査記録（.env.bak/audit.jsonl、機密値はマスク）
```

##### 項目の扱い区分（`settings_meta.Ui` による）

| 区分 | 対象 | エディタでの扱い |
|---|---|---|
| `tier="secret"` | `SPOTIFY_TOKEN`、`SPOTIFY_CLIENT_SECRET` | 現在値を画面に表示しない。入力欄は常に空で始まり、空のままなら変更しない。差分と監査記録では `********` に置き換える |
| `risk="high"` | `INTERVENTION_EXECUTE_ENABLED`、`OBSERVATION_INCLUDE_UNRECOMMENDED`、`TENSION_BRIDGE_DRY_RUN`（`INTERVENTION_OBSERVE_TAKEOVER` はロック対象） | 既定値（安全側）から外す変更は、明示的な確認がないと保存しない |
| `locked` | `INTERVENTION_OBSERVE_TAKEOVER`（理由：プライバシーレビュー） | 変更を収集せず、保存時にも拒否する。不足キーの追記対象からも除く |

---

#### (2) ファイル別説明

##### ① `editor.py`（493 行）

| 項目 | 内容 |
|---|---|
| 役割 | `.env` の読込み、変更の収集、差分の作成、保存を行う。画面のボタンに対応する操作をまとめたもの |
| 主要な公開要素 | `Snapshot`（読込み時のファイル内容と更新時刻、ファイルが無い場合の雛形）、`Findings`（不明キー、重複キー、解析不能行、環境変数による上書き、`${` を含む値、不足キー、廃止キー）、`SaveResult`、`load()`、`findings()`、`missing_keys()`、`fill_values()`、`planned_writes()`、`initial_widget_values()`、`secret_is_set()`、`collect_changes()`、`check()`、`restart_targets()`、`diff()`、`save()`、`create_from_example()`、例外 `ConcurrentModificationError`・`LockedFieldError`・`ValidationFailedError`・`ConfirmationRequiredError` |
| 入力 | `backend/.env`、`backend/.env.example`、画面の入力値、機密項目の「消去」指定、高リスク変更の確認フラグ、プロセスの環境変数（上書き検出用） |
| 出力 | 検証結果、マスク済みの unified diff、保存結果（バックアップのパス、再起動が必要なプロセス、追記したキー、新規作成か否か） |
| 処理概要 | ・`.env` が無い場合は `.env.example` を雛形として編集し、最初の保存で雛形全体に変更を反映したファイルを作成する<br>・`fill_missing` 指定時は、ファイルにない項目を現在の既定値で追記する。機密項目は空値で追記する<br>・変更の有無は画面の初期値との比較で判定する。触れていない項目はファイルの元の文字列をそのまま残す<br>・保存の手順は (1) の「保存処理の流れ」のとおり<br>・再起動が必要なプロセスは、変更した項目の `Ui.restart`（未指定なら宣言クラスに応じて `backend` または `tension_bridge`）から求める。新規作成時は全項目分を返す |
| 永続化 | `backend/.env`（原子的な置換）、`backend/.env.bak/YYYYMMDD-HHMMSS-ffffff.env`（保存前のファイル全体のコピー。21 世代目以降は古い順に削除）、`backend/.env.bak/audit.jsonl`（1 保存 1 行。日時、ファイルパス、バックアップ名、変更キーごとの旧値・新値、新規作成の有無、追記したキー） |
| マスキング | 機密項目の値は `********`（空なら空文字）に置き換える。その他の値に含まれる URL のパスワード部分（`://ユーザー:パスワード@`）は `***` に置き換える。差分表示と監査記録の両方に適用する |
| 外部通信 | なし |
| 障害時の挙動 | 拒否条件に当たる場合は例外を送出し、ファイルには何も書き込まない。変更がなく既存ファイルもある場合は何もしない |
| 備考 | 環境変数による上書きの検出は、エディタ自身のプロセスの環境変数を見るため、backend の実行環境とは一致しない場合がある |

##### ② `validation.py`（199 行）

| 項目 | 内容 |
|---|---|
| 役割 | 保存候補の `.env` を 3 段階で検証する |
| 主要な公開要素 | `Issue`（重大度、コード、関係キー、詳細）、`Report`（`errors`、`warnings`、`ok`）、`Rule`、`RULES`（7 規則）、`typed_values()`、`validate()`、`high_risk_changes()` |
| 主な判定規則 | ・第 1 段（項目）と第 2 段（項目間）：`Settings` と `TensionBridgeSettings` を候補値で実際に生成し、pydantic の型・範囲・モデル検証のエラーを `error` として返す。全項目を引数で明示的に渡し、`.env` ファイルは読ませない（`_env_file=None`）<br>・第 3 段（運用上の警告）：次の組合せを `warning` として返す。介入ループ有効かつ再生観測無効、再推薦有効かつ介入実行無効、結果送信有効かつ再生観測無効、`INTERVENTION_OBSERVE_TAKEOVER` が true、目標帯を変更したのにルールバージョンが同じ、bridge 有効かつ dry-run 無効、再生観測と bridge の TAN_tension URL が異なる<br>・高リスク判定：`risk="high"` かつロックされていない項目のうち、新しい値が既定値と異なるものを返す。既定値へ戻す変更は対象外 |
| 依存 | `catalog` |
| 永続化／外部通信 | なし |
| 備考 | `error` が 1 件でもあれば保存できない。`warning` は保存を妨げない |

##### ③ `env_file.py`（272 行）

| 項目 | 内容 |
|---|---|
| 役割 | `.env` の解析と、記述内容を崩さない書換え |
| 主要な公開要素 | `EnvDocument`（`parse()`、`text`、`values()`、`duplicate_keys()`、`error_lines()`、`with_updates()`）、`render_value()`、`has_expansion()`、`sha256()`、`read_text()`、`write_atomic()`、`EnvRenderError` |
| 処理概要 | ・解析は pydantic-settings と同じ python-dotenv のパーサで行う。キーは大文字に正規化し、同じキーが複数あれば最後の行を有効とする<br>・書換えは変更キーの行（有効な最後の行）だけを置き換え、コメント、空行、順序、未知のキー、行末コメント、改行コードを保持する<br>・ファイルにないキーは `.env.example` の並びで直前のキーの後ろに挿入する<br>・値は、引用符なしで同じ値に読み戻せない場合のみ単引用符で囲む<br>・書換え後の文字列を再解析し、全キーが意図した値に読み戻せることを確認する。一致しなければ `EnvRenderError` とする<br>・`${` を含む値は読込み時に変数展開されるため、書込みを拒否する |
| 永続化 | `write_atomic()`：同じディレクトリに一時ファイルを作成し、書込み・`fsync` の後に `os.replace` で置き換える。失敗時は一時ファイルを削除する |
| 外部通信 | なし |

##### ④ `preflight.py`（448 行）

| 項目 | 内容 |
|---|---|
| 役割 | `.env` が指す接続先や外部ファイルが実際に用意されているかを、エディタを動かしているマシンから確認する（デプロイ前チェック） |
| 主要な公開要素 | `Check`（ID、状態、メッセージキー、パラメータ、対処キー）、`run()`、`worst()`、`CHECK_IDS`、各チェック関数、`tcp_open()`、`read_alembic_version()`、`alembic_heads()`、`DatabaseProbeError` |
| 入力 | 候補の `.env` 値（未保存の画面値を含む）、`backend/alembic.ini` と `migrations/`、`backend/backend_start.bat`、driver context ファイル |
| 出力 | チェック結果のリスト（状態は `ok`、`info`、`warning`、`error`、`skipped`）と、その中で最も重い状態 |
| チェック内容 | ・`database`：TCP 接続の可否、asyncpg で接続して `alembic_version` を読み、移行スクリプトの head と比較する<br>・`recommender`：`RECOMMENDER_BASE_URL` の `/` に GET し、応答の有無を見る<br>・`spotify`：TAN_recommender の `/v1/spotify/player-token` に `driver_id`（`SPOTIFY_DEFAULT_DRIVER_ID`）を付けて GET し、応答の `available` でログイン状態を判定する<br>・`tension`：`OBSERVATION_TENSION_BASE_URL` と `TENSION_API_BASE_URL` の `/healthz` に GET する（同じ URL は 1 回にまとめる）<br>・`driver_context`：ファイルの存在、内容の妥当性、送信モード時の条件、`driver_id` と `SPOTIFY_DEFAULT_DRIVER_ID` の一致を確認する<br>・`launcher`：再生観測が有効なのに起動スクリプトに `--reload` または `--workers` がある場合はエラー、`--port` と `MUSIC_BACKEND_BASE_URL` のポートの不一致は警告とする<br>・`backend`：`MUSIC_BACKEND_BASE_URL` の `/healthz` に GET する |
| タイムアウト | 各接続 2 秒（`DEFAULT_TIMEOUT_SEC`）。7 チェックをスレッドで並列に実行する。HTTP のリダイレクトは追わない |
| 外部通信 | PostgreSQL（TCP 接続、`SELECT to_regclass(...)`、`SELECT version_num FROM alembic_version`）、TAN_recommender、TAN_tension、backend への HTTP GET |
| 障害時の挙動 | 個々のチェックで発生した例外は `check_crashed` の結果に変換し、他のチェックは続行する |
| 備考 | 読取りのみを行い、コンテナの起動、マイグレーション、ファイルのコピーは行わない |

##### ⑤ `catalog.py`（196 行）

| 項目 | 内容 |
|---|---|
| 役割 | 設定クラスの定義から、編集可能な項目の一覧を組み立てる |
| 主要な公開要素 | `SETTINGS_CLASSES`（`Settings`、`TensionBridgeSettings`）、`GROUP_ORDER`（9 グループ）、`RETIRED_KEYS`、`FieldSpec`（`key`、`is_secret`、`is_locked`、`coerce()`、`default_text()`）、`fields()`、`by_key()`、`by_name()`、`in_group()`、`format_value()` |
| 処理概要 | 各設定クラスの項目から、型（bool／int／float／str）、Optional の有無、既定値、範囲（`ge`／`gt`／`le`／`lt`）、`Ui` メタデータ、再起動対象のプロセスを取り出す。`.env` のキーはフィールド名を大文字にしたものとする |
| 主な判定規則 | ・同じ項目名が複数のクラスにある場合、または `Ui` メタデータがない項目がある場合は `RuntimeError` とする<br>・`SPOTIFY_REDIRECT_URI` は廃止キーとして扱い、不明キーとは区別する（現在は TAN_recommender 側の設定） |
| 依存 | `infra.settings`、`infra.settings_meta`、`integrations.tension_config` |
| 永続化／外部通信 | なし |

##### ⑥ `i18n.py`（62 行）

| 項目 | 内容 |
|---|---|
| 役割 | 画面表示用の文言を言語リソースから取り出す |
| 主要な公開要素 | `LANGUAGES`（`ja`、`zh`、`en`）、`DEFAULT_LANGUAGE="ja"`、`LANGUAGE_NAMES`、`catalog()`、`has()`、`t()`、`field_label()`、`field_note()` |
| 処理概要 | ドット区切りのキー（例：`group.observation`）で文言を引く。指定言語に無ければ日本語、日本語にも無ければキー文字列そのものを返す。パラメータがあれば `str.format` で埋め込む |
| 入力 | `locales/<言語>.json`（UTF-8） |
| 永続化／外部通信 | なし |

##### ⑦ `presets.py`（44 行）

| 項目 | 内容 |
|---|---|
| 役割 | 運用モードのプリセット定義と、現在のスイッチの組合せがどのモードに当たるかの判定 |
| 主要な公開要素 | `MODE_SWITCHES`、`PRESETS`、`EXECUTING_PRESETS`、`preset_switches()`、`detect_mode()` |
| 処理概要 | 4 つのスイッチ（`PLAYBACK_OBSERVATION_ENABLED`、`INTERVENTION_LOOP_ENABLED`、`INTERVENTION_EXECUTE_ENABLED`、`INTERVENTION_RERECOMMEND_ENABLED`）の組合せとして、`default_demo`（すべて false）、`observation_only`、`phase_a_shadow`、`phase_b_execute`、`phase_c_rerecommend` の 5 種を定義する。どのプリセットにも一致しない組合せは `None`（カスタム）とする |
| 備考 | プリセットはこの 4 スイッチだけを変更し、調整値、`OBSERVATION_FORWARD_ENABLED`、ロック項目には触れない。`phase_b_execute` と `phase_c_rerecommend` は実際に再生指示を送るモードとして区別する |

##### ⑧ `locales/en.json`、`locales/ja.json`、`locales/zh.json`（各 345 行）

| 項目 | 内容 |
|---|---|
| 役割 | 設定エディタの英語・日本語・中国語の言語リソース |
| 構成 | 3 ファイルとも同じキー構成で、文言は各 255 件。最上位のキーは `ui`（画面の文言 61 件）、`process`（プロセス名 3 件）、`group`（グループ名 9 件）、`preset`（プリセット名 5 件）、`rule`（第 3 段の警告文 7 件）、`lock`（ロック理由 1 件）、`retired`（廃止キーの説明 1 件）、`preflight`（デプロイ前チェックの文言 57 件）、`field`（全 80 項目の名称と注記 111 件） |
| 利用 | `i18n.py` が読み込む |
| 備考 | プログラムの動作を決める値は含まない。表示用の文言とプレースホルダ（`{keys}` など）のみである |

##### ⑨ `__init__.py`（6 行）

パッケージの docstring のみを含む。`.env` の安全な編集を UI から独立して提供するパッケージであり、`tools/settings_ui.py` はその上の薄い画面層である旨を記している。

---

#### (3) 本パッケージが取り扱うデータ

| データ | 区分 | 保存先 | 備考 |
|---|---|---|---|
| Spotify アクセストークン、クライアントシークレット（`SPOTIFY_TOKEN`、`SPOTIFY_CLIENT_SECRET`） | 認証情報 | `backend/.env`、`backend/.env.bak/*.env`（平文のまま複製される） | 画面・差分・監査記録には表示しない（`********`） |
| DB 接続文字列（`DATABASE_URL`） | 認証情報（パスワードを含み得る） | `backend/.env`、`backend/.env.bak/*.env` | 差分・監査記録ではパスワード部分を `***` に置き換える。画面の入力欄には通常の文字列として表示される。デプロイ前チェックで DB への接続に使い、ユーザー名をメッセージに表示する |
| 既定のドライバー ID（`SPOTIFY_DEFAULT_DRIVER_ID`） | 個人を識別し得る情報 | `backend/.env`、監査記録（変更時、マスクなし） | デプロイ前チェックで TAN_recommender への GET のクエリ文字列に付与し、画面に表示する |
| driver context ファイルの内容 | 運転者の嗜好・状態の既定値 | 読取りのみ（`config/tension_driver_context.json`） | デプロイ前チェックで妥当性を確認し、`driver_id` のみを表示する |
| 変更の監査記録 | 操作記録 | `backend/.env.bak/audit.jsonl` | 日時、ファイルパス、変更キー、旧値・新値（機密値と URL パスワードはマスク）。操作者の情報は記録しない |

本パッケージはロガーを使用せず、ログ出力は行わない。生体由来データは扱わない。

#### (4) 関連テスト・検証ツール
- `tools/settings_ui.py`：本パッケージを利用する設定エディタの画面（Gradio、`127.0.0.1` で待ち受け）
- リポジトリ直下 `test/`：`test_config_editor_catalog.py`（15 件）、`test_config_editor_editor.py`（40 件）、`test_config_editor_env_file.py`（17 件）、`test_config_editor_preflight.py`（27 件）、`test_config_editor_validation.py`（14 件）、`test_settings_ui.py`（13 件）（第 9 章を参照）

### 4.8 外部アダプタ：`app/adapters/`

#### (1) パッケージ概要

| 項目 | 内容 |
|---|---|
| 目的 | Spotify Web API への HTTP 呼び出し（再生状態の取得、再生・一時停止の指示、楽曲検索）と、その呼び出しに使う Spotify アクセストークンの TAN_recommender からの取得を担う |
| ファイル数／行数 | 5 ファイル／408 行 |
| 最終変更コミット | `e7e69db`（2026-10-07） |
| 呼び出し元 | `services/playback_service.py`（`PlayerClient`：再生・一時停止・切替）、`services/spotify_player_service.py`（`SpotifyClient.resolve_track()`：楽曲解決）、`services/playback_observation/service.py`（`SpotifyPlayerStateClient`：再生状態の定期取得） |
| 永続化先 | なし（トークン・取得結果はいずれもメモリ上でのみ扱い、DB・ファイルに保存しない） |
| 外部通信 | Spotify Web API（`SPOTIFY_BASE_URL`）、TAN_recommender のトークン払出し API（`GET {RECOMMENDER_BASE_URL}/v1/spotify/player-token`） |
| 主な設定 | `SPOTIFY_BASE_URL`（既定 `https://api.spotify.com/v1`）、`SPOTIFY_TOKEN`（静的アクセストークン、既定なし）、`SPOTIFY_DEFAULT_DRIVER_ID`（既定 `driver_001`）、`RECOMMENDER_BASE_URL`（既定 `http://127.0.0.1:18090`）、`RECOMMENDER_TIMEOUT_MS`（既定 3000）。詳細は第 6 章を参照 |

##### Spotify アクセストークンの取得経路

本パッケージは Spotify の OAuth 認可フロー（認可コードの交換、リフレッシュトークンによる更新）を一切実装していない。アクセストークンは次の順で決まる。

| 順位 | 取得元 | 取得方法 | 保持 | 更新 |
|---|---|---|---|---|
| 1 | TAN_recommender | `RecommenderSpotifyTokenClient.get_access_token()` が `GET {RECOMMENDER_BASE_URL}/v1/spotify/player-token?driver_id=…` を呼び出し、応答の `available` が真かつ `access_token` が空でない文字列の場合に採用する | 呼び出しごとに取得し、ローカル変数としてのみ保持する（キャッシュしない） | 本パッケージでは行わない（TAN_recommender 側の責務） |
| 2 | 環境変数 `SPOTIFY_TOKEN` | 1 で取得できなかった場合に `Settings.spotify_token` を使用する | プロセスの設定値として保持する | 行わない。期限切れ後は Spotify が 401 を返し、`provider_status=unauthorized` となる |
| 3 | なし | トークンがない場合 | ― | ― |

- トークンは `Authorization: Bearer <token>` ヘッダーとして Spotify Web API に送信する。
- 再生状態の取得（`SpotifyPlayerStateClient`）は `driver_id` を指定せずにトークンを要求するため、常に `SPOTIFY_DEFAULT_DRIVER_ID` の運転者のトークンを使用する。
- 楽曲検索のメソッド（`resolve_track()`）は TAN_recommender のトークンを使用せず、`SPOTIFY_TOKEN` のみを参照する。
- `Settings` には `SPOTIFY_ACCOUNTS_BASE_URL`、`SPOTIFY_CLIENT_ID`、`SPOTIFY_CLIENT_SECRET` が定義されているが、本パッケージ（および `backend/app` 全体）から参照されない。
- 要求する OAuth スコープは `SPOTIFY_SCOPE`（既定：`streaming user-read-email user-read-private user-read-playback-state user-modify-playback-state user-read-recently-played user-library-read playlist-read-private playlist-read-collaborative user-top-read`）として設定される。この値は `api/routes_player.py` の `GET /player/login` が TAN_recommender のログイン URL へリダイレクトする際に渡すもので、本パッケージは参照しない。

##### Spotify Web API 呼び出し一覧

「関連スコープ」は Spotify Web API の公開仕様における対応であり、`SPOTIFY_SCOPE` 既定値の該当項目を示す。

| メソッド（`SpotifyClient`） | HTTP | エンドポイント（`SPOTIFY_BASE_URL` 相対） | 主なパラメータ | 関連スコープ | タイムアウト | 使用トークン | 現行コードからの呼び出し |
|---|---|---|---|---|---|---|---|
| `get_player_state()` | GET | `/me/player` | なし | `user-read-playback-state` | 3.0 秒 | 引数のトークン、なければ `SPOTIFY_TOKEN` | あり（再生観測ループ） |
| `start_playback()` | PUT | `/me/player/play` | クエリ `device_id`、本文 `{"uris": ["spotify:track:…"]}` | `user-modify-playback-state` | 5.0 秒 | 引数のトークン、なければ `SPOTIFY_TOKEN` | あり（`PlayerClient.play()` / `switch()`） |
| `pause_playback()` | PUT | `/me/player/pause` | クエリ `device_id` | `user-modify-playback-state` | 5.0 秒 | 引数のトークン、なければ `SPOTIFY_TOKEN` | あり（`PlayerClient.pause()`） |
| `resolve_track()`（内部で `_search_track_items()`） | GET | `/search` | `q`（`track:"…" artist:"…" album:"…"`）、`type=track`、`market`（既定 `JP`）、`limit` | なし | 3.0 秒 | `SPOTIFY_TOKEN` のみ | あり（`POST /player/resolve`） |

- 視聴履歴、保存済み楽曲、プレイリスト、よく聴く楽曲を取得するメソッドはない（`SPOTIFY_SCOPE` の既定値には、これらに対応するスコープ `user-read-recently-played`、`user-library-read`、`playlist-read-private`、`playlist-read-collaborative`、`user-top-read` が残っているが、本パッケージに対応する呼び出しはない）。
- いずれのメソッドもリトライを行わない。HTTP クライアント（`httpx.AsyncClient`）は呼び出しごとに生成・破棄する。
- Spotify のユーザープロフィール（`GET /me`）は呼び出さない。

---

#### (2) ファイル別説明

##### ① `spotify_client.py`（283 行）

| 項目 | 内容 |
|---|---|
| 役割 | Spotify Web API を呼び出す唯一のクライアント。トークンがない場合のモック応答も持つ |
| 主要な公開要素 | `SpotifyClient`（上表の各メソッド）、`SpotifyPlayerState`（再生状態の不変データクラス） |
| 入力 | アクセストークン（引数または `SPOTIFY_TOKEN`）、デバイス ID、楽曲 ID（`spotify:track:` 形式に正規化する）、検索条件（曲名・アーティスト・アルバム・市場） |
| 出力 | ・`get_player_state()`：`SpotifyPlayerState`（`reachable`、`is_playing`、`track_id`、`progress_ms`、`duration_ms`、`device_available`、`device_id`、`unreachable_reason`）<br>・`start_playback()` / `pause_playback()`：`(成否, 遅延 ms, provider_status, メッセージ)` のタプル<br>・`resolve_track()`：`SpotifyTrackMetadata` のリスト |
| 主な判定規則 | ・`get_player_state()`：HTTP 204 は「Spotify には到達できるが再生中のデバイスがない」として `reachable=True`、`device_available=False` を返す。200 以外は `reachable=False` とし、理由を `unauthorized`（401）、`invalid_device`（404）、`rate_limited`（429）、`error`（その他）に分類する。トークンなしは `no_token`、タイムアウトは `timeout`、通信エラーは `transport`、JSON 不正は `invalid_payload`<br>・`get_player_state()` は、トークンがない場合にもモックの再生状態を作らない（`reachable=False` を返す）<br>・`start_playback()` / `pause_playback()`：HTTP 200・202・204 を成功とする。`provider_status` は 200・202・204 を `success`、401 を `unauthorized`、404 を `invalid_device`、429 を `rate_limited`、その他を `error` とする<br>・`resolve_track()`：アーティスト指定ありの検索で 0 件の場合、曲名のみで 1 回だけ再検索する |
| トークンがない場合の挙動 | ・`start_playback()` / `pause_playback()`：Spotify を呼び出さず、成功（`"mock playback started"` / `"mock playback paused"`、遅延 0 ms）を返す<br>・`resolve_track()`：Spotify を呼び出さず、モック楽曲 1 件（`track_uri` は `spotify:track:001` 固定、曲名・アルバムは要求の値、アーティストは要求の値または `mock_artist`、`source="mock"`）を返す |
| 依存 | `httpx`、`infra.settings`、`schemas.player_models.SpotifyTrackMetadata` |
| 永続化 | なし |
| 外部通信 | Spotify Web API（上表） |
| 障害時の挙動 | ・`get_player_state()`、`start_playback()`、`pause_playback()`：例外を送出せず、失敗を戻り値で表す<br>・`resolve_track()`：`raise_for_status()` による HTTP エラー、タイムアウトなどの例外を捕捉せず呼び出し元へ送出する |
| ログ出力 | `get_player_state()` の通信エラー時に、例外メッセージを DEBUG レベルで出力する。トークンは出力しない |

##### ② `recommender_spotify_token_client.py`（32 行）

| 項目 | 内容 |
|---|---|
| 役割 | TAN_recommender が保持する運転者の Spotify アクセストークンを取得する |
| 主要な公開要素 | `RecommenderSpotifyTokenClient`（`get_access_token(driver_id=None)`） |
| 入力 | 運転者 ID（省略時は `SPOTIFY_DEFAULT_DRIVER_ID`） |
| 出力 | アクセストークン文字列、または `None` |
| 処理概要 | `GET {RECOMMENDER_BASE_URL}/v1/spotify/player-token?driver_id=…` を呼び出す。応答が辞書で `available` が真、かつ `access_token` が空でない文字列の場合にそれを返す。それ以外は `None` を返す |
| タイムアウト | `RECOMMENDER_TIMEOUT_MS`（既定 3,000 ms）。リトライなし |
| 永続化 | なし（取得したトークンをキャッシュしない） |
| 外部通信 | TAN_recommender |
| 障害時の挙動 | 通信エラー、HTTP エラー（`httpx.HTTPError`）、JSON 不正（`ValueError`）はすべて `None` として扱う。ログは出力しない |

##### ③ `player_client.py`（68 行）

| 項目 | 内容 |
|---|---|
| 役割 | 再生指示（再生・一時停止・切替）の窓口。トークンを取得してから `SpotifyClient` を呼び出す |
| 主要な公開要素 | `PlayerClient`（`play()`、`pause()`、`switch()`）、`PlayerCommandResult`（`ok`、`latency_ms`、`provider_status`、`message`） |
| 入力 | デバイス ID、楽曲 ID、運転者 ID（任意） |
| 出力 | `PlayerCommandResult` |
| 処理概要 | 指示のたびに `RecommenderSpotifyTokenClient.get_access_token(driver_id)` でトークンを取得し、`SpotifyClient.start_playback()` または `pause_playback()` に渡す。`switch()` は `play()` と同一の処理である |
| 依存 | `recommender_spotify_token_client`、`spotify_client` |
| 永続化 | なし |
| 外部通信 | TAN_recommender（トークン取得）、Spotify Web API（`PUT /me/player/play`、`PUT /me/player/pause`） |
| 障害時の挙動 | トークン取得に失敗した場合は `SPOTIFY_TOKEN` にフォールバックし、それもなければモックの成功応答となる（`spotify_client.py` の規則による） |

##### ④ `spotify_player_state_client.py`（23 行）

| 項目 | 内容 |
|---|---|
| 役割 | 再生観測ループ向けに、TAN_recommender のトークンで Spotify の再生状態を取得する |
| 主要な公開要素 | `SpotifyPlayerStateClient`（`get_player_state()`）。トークンクライアントと Spotify クライアントは差し替え可能（テスト用） |
| 処理概要 | `driver_id` を指定せずにトークンを取得し（＝`SPOTIFY_DEFAULT_DRIVER_ID` の運転者）、`SpotifyClient.get_player_state(access_token=…)` を呼び出す。トークンが取得できない場合は `None` を渡し、`SPOTIFY_TOKEN` が使われる |
| 出力 | `SpotifyPlayerState` |
| 外部通信 | TAN_recommender（トークン取得）、Spotify Web API（`GET /me/player`） |
| 備考 | 再生観測ループ（既定の周期 `OBSERVATION_POLL_INTERVAL_SEC`＝5 秒）から周期ごとに呼び出されるため、トークン取得と再生状態の取得がそれぞれ周期ごとに 1 回発生する |

##### ⑤ `__init__.py`（2 行）

パッケージを宣言するためのファイル。コメント 1 行のみで、実行される処理はない。

---

#### (3) 本パッケージが取り扱うデータ

| データ | 区分 | 保存先 | 備考 |
|---|---|---|---|
| Spotify アクセストークン | 認証情報・トークン | 保存しない（呼び出し中のメモリのみ） | TAN_recommender から都度取得するか、環境変数 `SPOTIFY_TOKEN`（`.env`）から読む。`Authorization` ヘッダーで Spotify にのみ送信する。本パッケージのログには出力しない |
| 運転者 ID（`driver_id`） | 個人を識別し得る情報 | 保存しない | TAN_recommender へのトークン要求のクエリパラメータとして送信する。`httpx` は INFO レベルで要求 URL（クエリを含む）をログに出力するため、`configure_logging()`（INFO）の下ではログに現れる |
| Spotify デバイス ID（`device_id`） | 端末識別子 | 本パッケージでは保存しない | `GET /me/player` の応答から取得して返す（呼び出し側の介入ループが `music_intervention_session.last_device_id` に保存する）。再生・一時停止の要求 URL のクエリに含まれるため、`httpx` の INFO ログに現れる |
| 再生状態（再生中の楽曲 ID、再生位置、曲長、再生中か否か） | 視聴行動 | 本パッケージでは保存しない | 再生観測ループに返す |
| 楽曲検索条件（曲名・アーティスト・アルバム） | 一般情報 | 保存しない | `/search` の要求 URL のクエリに含まれ、`httpx` の INFO ログに現れる |

- Spotify のユーザープロフィール（メールアドレス、氏名等）、視聴履歴、保存済み楽曲、プレイリスト、よく聴く楽曲は取得しない。

#### (4) 関連テスト・検証ツール

- `test/test_spotify_player.py`：API 経由で間接的に検証する。`test_player_resolve_returns_mock_track_without_spotify_token`（トークンなしで `resolve_track()` がモック楽曲を返すこと）、`test_playback_execute_keeps_mock_success_without_spotify_token`（トークンなしで `PlayerClient.play()` がモック成功を返すこと）
- 検証ツール：`tools/` に本パッケージを直接使用するツールはない
- リポジトリ直下 `test/`：`test_spotify_player_state_client.py`（8 件）、`test_spotify_playback_commands.py`（2 件）、`test_playback_service.py`（9 件）（第 9 章を参照）

---

### 4.9 外部連携クライアント：`app/integrations/`

#### (1) パッケージ概要

| 項目 | 内容 |
|---|---|
| 目的 | TAN_tension（緊張度推定サービス）からの運転者状態の取得、本バックエンドの推薦判定 API（`/poc/music/decision`）への送信、およびそれらを結ぶブリッジの設定・運転者コンテキストファイルの読込みと検証を担う |
| ファイル数／行数 | 4 ファイル／374 行 |
| 最終変更コミット | `a8bf4e4`（2026-09-30） |
| 呼び出し元 | `services/playback_observation/service.py`（`TensionClient`）、`services/tension_bridge_policy.py`（`TensionTriggerPolicy`）、`services/tension_decision_mapper.py`（`TensionDriverContextConfig`）、`infra/config_editor/catalog.py`・`preflight.py`（`TensionBridgeSettings`、`load_tension_driver_context()`）、`tools/tension_bridge.py`、`tools/fusion_coverage_probe.py` |
| 永続化先 | なし |
| 外部通信 | TAN_tension（`GET /healthz`、`GET /api/v1/driver-state/latest`）、本バックエンドの推薦判定 API（`POST /poc/music/decision`） |
| 主な設定 | `TensionBridgeSettings`：`TENSION_BRIDGE_ENABLED`（既定 false）、`TENSION_API_BASE_URL`（既定 `http://127.0.0.1:18081`）、`TENSION_API_TIMEOUT_MS`（既定 2000）、`TENSION_POLL_INTERVAL_SEC`（既定 5）、`TENSION_MAX_ACCEPTABLE_AGE_SEC`（既定 15）、`TENSION_BRIDGE_DRY_RUN`（既定 true）、`MUSIC_BACKEND_BASE_URL`（既定 `http://127.0.0.1:18080`）、`MUSIC_BACKEND_TIMEOUT_MS`（既定 5000）、`TENSION_DECISION_COOLDOWN_SEC`（既定 60）、`TENSION_DRIVER_CONTEXT_FILE`（既定 `config/tension_driver_context.json`）。詳細は第 6 章を参照 |

---

#### (2) ファイル別説明

##### ① `tension_client.py`（95 行）

| 項目 | 内容 |
|---|---|
| 役割 | TAN_tension の HTTP API を呼び出し、応答を凍結済みの契約スキーマで検証する |
| 主要な公開要素 | `TensionClient`（`get_health()`、`get_latest_state()`、`aclose()`、非同期コンテキストマネージャ）、例外 `TensionClientError` とその派生（`TensionTransportError`、`TensionTimeoutError`、`TensionHttpStatusError`、`TensionPayloadError`） |
| 入力 | 接続先 URL、タイムアウト（既定 2,000 ms。0 以下は `ValueError`） |
| 出力 | `get_health()`：`TensionHealthResponse`／`get_latest_state()`：`TensionDriverState`（Fusion・AU・RRI の各レベル、RRI 値、品質、鮮度、セッション ID、シーケンス番号など） |
| 処理概要 | `GET /healthz` または `GET /api/v1/driver-state/latest` を `Accept: application/json` で呼び出す。HTTP 200 以外、JSON 不正、JSON オブジェクト以外、スキーマ不一致をそれぞれ例外に変換する |
| 依存 | `httpx`、`schemas.tension_models` |
| 永続化 | なし |
| 外部通信 | TAN_tension |
| タイムアウト／リトライ | コンストラクタで指定したタイムアウト（観測ループは `OBSERVATION_TENSION_TIMEOUT_MS`、ブリッジは `TENSION_API_TIMEOUT_MS`、いずれも既定 2,000 ms）。リトライなし |
| 障害時の挙動 | すべての失敗を `TensionClientError` の派生例外として送出する。再試行や代替値の判断は呼び出し側が行う |
| 備考 | 内部の `httpx.AsyncClient` を保持し続けるため、利用後に `aclose()` で解放する（外部から渡したクライアントは解放しない）。`get_health()` は現行コードから呼び出されない（設定エディタの事前確認は独自に `/healthz` を呼び出す） |

##### ② `music_decision_client.py`（97 行）

| 項目 | 内容 |
|---|---|
| 役割 | 本バックエンドの推薦判定 API に判定リクエストを送信する（`tools/tension_bridge.py` から使用） |
| 主要な公開要素 | `MusicDecisionClient`（`post_decision()`、`aclose()`、非同期コンテキストマネージャ）、例外 `MusicDecisionClientError` とその派生（`MusicDecisionTransportError`、`MusicDecisionTimeoutError`、`MusicDecisionHttpStatusError`、`MusicDecisionPayloadError`） |
| 入力 | `MusicDecisionRequest`（運転者プロフィール、現在の状態、運転状況、環境など） |
| 出力 | `MusicDecisionResponse` |
| 処理概要 | `POST /poc/music/decision` に JSON を送信する。HTTP 200 以外、JSON 不正、スキーマ不一致、および応答の `context_id` がリクエストと異なる場合を例外に変換する |
| 依存 | `httpx`、`schemas.request_models`、`schemas.response_models` |
| 永続化 | なし |
| 外部通信 | 本バックエンド（`MUSIC_BACKEND_BASE_URL`） |
| タイムアウト／リトライ | 既定 5,000 ms（ブリッジは `MUSIC_BACKEND_TIMEOUT_MS` を渡す）。リトライなし |
| 障害時の挙動 | すべての失敗を `MusicDecisionClientError` の派生例外として送出する |

##### ③ `tension_config.py`（181 行）

| 項目 | 内容 |
|---|---|
| 役割 | ブリッジ（`tools/tension_bridge.py`）と Fusion カバレッジプローブの接続設定、および運転者コンテキストファイルのスキーマと読込み処理を定義する |
| 主要な公開要素 | `TensionBridgeSettings`（`.env` と環境変数から読む設定クラス）、`TensionDriverContextConfig`（運転者コンテキスト全体）と構成要素（`TensionMusicPreferences`、`TensionDrivingPreferences`、`TensionFallbackCurrentState`、`TensionDrivingContext`、`TensionEnvironment`、`TensionDecisionPolicy`、`TensionTriggerPolicy`）、`load_tension_driver_context()`、`TensionConfigError` |
| 入力 | 環境変数・`.env`、運転者コンテキスト JSON ファイル（UTF-8） |
| 出力 | 検証済みの設定オブジェクト |
| 主な判定規則 | ・運転者コンテキストは未定義のキーを許可しない（`extra="forbid"`）<br>・`age_band` は `NN-NN` 形式、心拍数は 30〜220、各スコアは 0〜1、速度は 0〜240 km/h、連続運転時間は 0〜1440 分<br>・`fusion_to_stress` は空、またはレベル 1〜5 をすべて含み、値が単調非減少であること<br>・`trigger_policy` は `exit_fusion_level` が `enter_fusion_level` より小さいこと（ヒステリシス）<br>・`validate_send_ready()`（送信モードの前提確認）：`fusion_to_stress` が 1〜5 すべてを含むこと、`enter_fusion_level` と `exit_fusion_level` が設定されていること、開始レベルに対応するストレス値が 0.6 以上であること<br>・`decision_policy` の既定値は `execution_mode="recommend_only"`、`autoplay_allowed=False`、`avoid_high_arousal=True` |
| 依存 | `pydantic`、`pydantic_settings`、`infra.settings_meta`（設定エディタ用の注釈）、`schemas.request_models`（列挙型） |
| 永続化 | なし（ファイルの読込みのみ） |
| 外部通信 | なし |
| 障害時の挙動 | ファイルがない、読めない、JSON 不正、スキーマ不一致の場合は、ファイルパスを含むメッセージの `TensionConfigError` を送出する |
| 備考 | 設定項目には設定エディタ用の注釈（`Ui(...)`）が付与され、`infra/config_editor/catalog.py` が `Settings` と並べて編集対象として扱う |

##### ④ `__init__.py`（1 行）

パッケージを宣言するためのファイル。パッケージの説明を記した docstring 1 行のみで、実行される処理はない。

---

#### (3) 本パッケージが取り扱うデータ

| データ | 区分 | 保存先 | 備考 |
|---|---|---|---|
| Fusion・AU・RRI の各レベル、RRI 値、計測品質、TAN_tension のセッション ID | 生体由来データ | 本パッケージでは保存しない | `TensionClient` が取得して呼び出し側に返す（再生観測ループが `music_playback_tension_sample` に保存する） |
| 運転者 ID、年齢帯（`age_band`） | 個人を識別し得る情報 | 運転者コンテキストファイル（読込みのみ） | `MusicDecisionClient` が推薦判定 API へ送信する |
| 代替用の現在状態（感情ラベル・スコア、疲労度、心拍数） | 生体由来データ（設定値） | 運転者コンテキストファイル（読込みのみ） | 判定リクエストの組立てに使われる |
| 音楽・運転の嗜好、運転状況、環境 | 運転状況・嗜好 | 運転者コンテキストファイル（読込みのみ） | 判定リクエストに含めて送信する |

- 認証情報・トークンは扱わない。TAN_tension および推薦判定 API への要求に認証ヘッダーは付与しない。
- 本パッケージ自体はログを出力しない。ただし `httpx` は INFO レベルで要求 URL をログに出力する（上記 2 API の URL にはクエリパラメータを含まない）。

#### (4) 関連テスト・検証ツール

- `tools/tension_bridge.py`：`TensionClient`、`MusicDecisionClient`、`TensionBridgeSettings`、`load_tension_driver_context()` を使用するブリッジ本体
- `tools/fusion_coverage_probe.py`：`TensionClient` と `TensionBridgeSettings` を使用し、TAN_tension の Fusion 取得状況を読取り専用で記録する
- 設定エディタの事前確認（`app/infra/config_editor/preflight.py`）が `load_tension_driver_context()` と `validate_send_ready()` でコンテキストファイルを検証する
- リポジトリ直下 `test/`：`test_tension_client.py`（7 件）、`test_tension_config.py`（9 件）、`test_music_decision_client.py`（6 件）、`test_tension_bridge.py`（11 件）（第 9 章を参照）

---

### 4.10 DB マイグレーション：`migrations/`

#### (1) パッケージ概要

| 項目 | 内容 |
|---|---|
| 目的 | Alembic により PostgreSQL のスキーマ（10 個のアプリケーションテーブル）を作成・変更する |
| ファイル数／行数 | 11 ファイル／958 行（`alembic.ini` を含む） |
| 最終変更コミット | `69008fe`（2026-09-27） |
| 呼び出し元 | `alembic` コマンド（`backend/` で `uv run alembic upgrade head` 等を実行）。設定エディタの事前確認（`infra/config_editor/preflight.py`）は `alembic.ini` と `migrations/` のスクリプトから head を読み、DB の `alembic_version` と比較する |
| 永続化先 | PostgreSQL（`DATABASE_URL` の接続先）。Alembic 自身が `alembic_version` テーブルを管理する |
| 外部通信 | PostgreSQL（オンラインモードのみ） |
| 主な設定 | `DATABASE_URL`（既定 `postgresql+asyncpg://postgres:****@localhost:5432/eos_music`）。`alembic.ini` の `sqlalchemy.url` は `env.py` で使用されない |

##### リビジョンチェーン

```
20260812_initial_schema
  └─► 20260901_intervention_loop
        └─► 20260902_loop_owner_lease
              └─► 20260903_intervention_device
                    └─► 20260904_intervention_candidate
                          └─► 20260905_playback_link
                                └─► 20260906_candidate_source（head）
```

分岐・マージはなく、直列の 7 リビジョンである。`20260905_playback_link` のファイル名は `20260905_playback_intervention_link.py` であり、リビジョン ID とファイル名が一致しない。テーブル定義の詳細は DB 定義書（`docs/specifications/database_schema_jp.md`）を参照。

---

#### (2) ファイル別説明

##### ① `alembic.ini`（36 行、`backend/` 直下）

| 項目 | 内容 |
|---|---|
| 役割 | Alembic の設定ファイル |
| 主な設定 | `script_location = migrations`、`prepend_sys_path = .`、`sqlalchemy.url = postgresql+asyncpg://postgres:****@localhost:5432/eos_music`、ロガー設定（root：WARN、`sqlalchemy.engine`：WARN、`alembic`：INFO、標準エラー出力へ `%(levelname)-5.5s [%(name)s] %(message)s` 形式で出力） |
| 備考 | `sqlalchemy.url` に既定の接続情報（ユーザー名・パスワードを含む）が記載されているが、`env.py` は接続先を `Settings.database_url` から取得するため、この値は使用されない |

##### ② `migrations/env.py`（62 行）

| 項目 | 内容 |
|---|---|
| 役割 | Alembic の実行環境。接続先の決定とマイグレーションの実行を行う |
| 処理概要 | ・`backend/` を `sys.path` に追加し、`app.infra.settings.get_settings().database_url` を接続先とする<br>・`alembic.ini` のロガー設定を `fileConfig()` で適用する<br>・オフラインモード：SQL を出力する（`literal_binds=True`）<br>・オンラインモード：`create_async_engine(…, poolclass=NullPool)` で接続し、`run_sync()` 経由で同期 API としてマイグレーションを実行する<br>・`target_metadata=None`（ORM モデルとの自動比較は行わない）、`compare_type=True` |
| 依存 | `alembic`、`sqlalchemy`（asyncio 拡張）、`app.infra.settings` |
| 外部通信 | PostgreSQL（オンラインモード） |
| タイムアウト／リトライ | 明示的な設定なし。リトライなし |
| 障害時の挙動 | 接続・実行エラーは捕捉せず、`alembic` コマンドが異常終了する |

##### ③ `migrations/script.py.mako`（19 行）

| 項目 | 内容 |
|---|---|
| 役割 | `alembic revision` で新規リビジョンファイルを生成する際のテンプレート |
| 内容 | docstring（メッセージ、Revision ID、Revises、Create Date）、`alembic.op` と `sqlalchemy` の import、`upgrade()` / `downgrade()` の雛形 |

##### ④ `migrations/versions/__init__.py`（1 行）

パッケージを宣言するためのファイル。コメント 1 行のみで、実行される処理はない。

##### ⑤ リビジョンファイル（`migrations/versions/`、7 ファイル）

| リビジョン ID | ファイル | 前リビジョン | 内容（作成・変更するテーブル／列／インデックス） |
|---|---|---|---|
| `20260812_initial_schema` | `20260812_initial_schema.py`（337 行） | なし | 6 テーブルを作成する。<br>・`music_recommendation_snapshot`：推薦応答のスナップショット（`context_id` 一意、`driver_id`、`strategy`、`event_type`、`target_effect`、`autoplay`、`degraded`、`confidence`、`trace_json`、`response_json`）。索引 `idx_music_recommendation_snapshot_driver`（`driver_id`, `created_at`）<br>・`music_recommendation_item`：推薦明細（`snapshot_id` 外部キー・CASCADE、`rank`、`track_id`、`title`、`artist`、`score_final`、`score_detail_json`、`why`、`selected`）。一意制約（`snapshot_id`, `rank`）、索引 `idx_music_recommendation_item_snapshot`<br>・`music_feedback_event`：行動フィードバック（`idempotency_key` 一意、`context_id`、`driver_id`、`observe_at_sec`、`user_action`、`mapped_action`、`track_id`、`delta_json`、`source`）。索引 `…_driver`（`driver_id`, `created_at`）、`…_context`（`context_id`）<br>・`music_playback_session`：1 曲の再生ごとのセッション（主キー `play_session_id` UUID、`context_id`、`driver_id`、`track_id`、`recommendation_id`、`target_effect`、開始・終了時刻と理由、`track_duration_ms`、`played_ms`、`skip_at_ms`、`completion_ratio`、`prev_track_id`、`tension_session_id`、`is_recommended`、`state`）。索引 `…_driver`、`…_track`、`…_state`<br>・`music_playback_tension_sample`：Fusion サンプル（`play_session_id` 外部キー・CASCADE、`offset_ms`、`sampled_at_utc`、`fusion_level`、`au_level`、`rri_level`、`rri_value`、`measurement_status`、`fusion_valid`、`age_sec`、`tension_sequence`、`tension_session_id`、`actionable`、`reason`）。一意制約（`play_session_id`, `offset_ms`）、索引 `…_session`<br>・`music_playback_outcome`：再生ごとの効果測定結果（主キー兼外部キー `play_session_id`、`driver_id`、`track_id`、`context_id`、ベースライン・効果窓の平均と件数、`coverage_ratio`、`oriented_gain`、`driving_context_json`、`provisional_grade`、`unknown_reason`、`rule_version`、`scored_at`、送信管理列 `forwarded_at`・`forward_attempts`・`forward_error`・`forward_last_attempt_at`）。索引 `…_driver`、`…_grade`、部分索引 `…_pending_forward`（`forwarded_at IS NULL`） |
| `20260901_intervention_loop` | `20260901_intervention_loop.py`（222 行） | `20260812_initial_schema` | 2 テーブルを作成する。<br>・`music_intervention_session`：介入セッション（主キー `intervention_id` UUID、`driver_id`、`tension_session_id`、`trigger_context_id` 一意、`target_effect`、目標帯 `target_low`・`target_high`・`target_rule_version`、ベースライン、現在値・距離、`state`（既定 `idle`）、試行回数と上限、各種カウンタ、開始・期限・一時停止・完了時刻、`end_reason`、楽観ロック用 `version`、評価・切替時刻、`candidates_remaining`、確認待ちの判定方向と回数、`metadata_json`）。索引 `…_driver`、`…_state`、部分一意索引 `uq_music_intervention_active_driver`（`state` が `idle`／`selecting`／`playing`／`evaluating`／`verifying`／`suspended` の行について `driver_id` を一意とする）<br>・`music_intervention_transition`：状態遷移・評価の監査記録（`intervention_id` 外部キー・CASCADE、`event_type`、遷移前後の状態、`reason`、`suggested_action`、`evaluation_result`、距離・進捗、`oriented_gain_snapshot`、`fusion_window_json`、`attempt_no`、`play_session_id`、`occurred_at_utc`）。索引 `…_session`、`…_event` |
| `20260902_loop_owner_lease` | `20260902_loop_owner_lease.py`（60 行） | `20260901_intervention_loop` | `music_loop_owner_lease` を作成する（主キー `lease_name`、`owner_id`、`acquired_at_utc`、`heartbeat_at_utc`、`expires_at_utc`、`hostname`、`pid`、`created_at`）。バックグラウンドループの単一保持者を DB で調停するためのテーブル |
| `20260903_intervention_device` | `20260903_intervention_device.py`（35 行） | `20260902_loop_owner_lease` | `music_intervention_session` に `last_device_id`（Text、NULL 可）を追加する |
| `20260904_intervention_candidate` | `20260904_intervention_candidate.py`（83 行） | `20260903_intervention_device` | `music_intervention_candidate` を作成する（`intervention_id` 外部キー・CASCADE、`rank`、`track_id`、`state`（既定 `pending`）、`attempt_no`、`played_at_utc`、`created_at`）。一意制約（`intervention_id`, `rank`）と（`intervention_id`, `track_id`）、部分索引 `idx_music_intervention_candidate_pending`（`state = 'pending'`） |
| `20260905_playback_link` | `20260905_playback_intervention_link.py`（63 行） | `20260904_intervention_candidate` | `music_playback_session` に `intervention_id`（UUID、NULL 可）、`attempt_no`（Integer、NULL 可）、`policy_switch_reason`（Text、NULL 可）を追加する。部分索引 `idx_music_playback_session_intervention`（`intervention_id`, `attempt_no`、`intervention_id IS NOT NULL`） |
| `20260906_candidate_source` | `20260906_candidate_source.py`（40 行） | `20260905_playback_link` | `music_intervention_candidate` に `source`（Text、NOT NULL、既定 `initial`）を追加する。既存行は既定値 `initial` で埋まる |

- すべてのリビジョンに `downgrade()` があり、`upgrade()` で作成・追加した索引・列・テーブルを逆順に削除する。
- 各リビジョンはアプリケーションコードを import しない（`20260901` の有効状態一覧も、リビジョン内に定数として持つ）。
- 初期スキーマは 2026-08-12 時点で、それ以前のリビジョン群を空の DB から作成する形に圧縮したものである。圧縮前のリビジョンが記録された DB はそのままではアップグレードできない（DB 定義書「運用上の制約」を参照）。

---

#### (3) 本パッケージが取り扱うデータ

本パッケージはテーブル構造のみを定義し、データ行を投入しない（`20260906` の既定値による既存行の補完を除く）。定義するテーブルのうち、次の列が個人データ等を保持する。

| データ | 区分 | 保存先（テーブル.列） | 備考 |
|---|---|---|---|
| 運転者 ID | 個人を識別し得る情報 | `music_recommendation_snapshot.driver_id`、`music_feedback_event.driver_id`、`music_playback_session.driver_id`、`music_playback_outcome.driver_id`、`music_intervention_session.driver_id` | 各テーブルで索引の先頭列となる |
| Fusion・AU・RRI のレベル、RRI 値、計測状態 | 生体由来データ | `music_playback_tension_sample` | 保存期間は `OBSERVATION_SAMPLE_RETENTION_DAYS`（アプリケーション側で削除） |
| Fusion の統計値（ベースライン・効果窓の平均、距離、進捗、評価窓） | 生体由来データ | `music_playback_outcome`、`music_intervention_session`、`music_intervention_transition.fusion_window_json` | |
| TAN_tension のセッション ID | 計測セッション識別子 | `music_playback_session.tension_session_id`、`music_playback_tension_sample.tension_session_id`、`music_intervention_session.tension_session_id` | |
| 再生デバイス ID | 端末識別子 | `music_intervention_session.last_device_id` | |
| ホスト名、プロセス ID | 実行環境の識別子 | `music_loop_owner_lease.hostname`、`pid` | |
| 推薦応答・トレース、運転状況、トリガー時のリクエスト | 運転状況・嗜好 | `music_recommendation_snapshot.response_json`・`trace_json`、`music_playback_outcome.driving_context_json`、`music_intervention_session.metadata_json` | JSONB |
| 視聴行動（再生・スキップ位置、完了率、ユーザー操作） | 視聴行動 | `music_playback_session`、`music_playback_outcome`、`music_feedback_event` | |

- 認証情報・トークンを保存するテーブルはない（Spotify トークン用テーブル `music_spotify_token` は初期スキーマの圧縮時に除外されている）。
- `alembic.ini` には DB 接続文字列の既定値（ユーザー名・パスワードを含む）が記載されているが、実行時には使用されない。
- ログ出力：`alembic` ロガー（INFO）が実行したリビジョンを標準エラー出力に出す。データ値は出力しない。

#### (4) 関連テスト・検証ツール

- `test/test_migration_revisions.py`：すべてのリビジョン ID が PostgreSQL の `alembic_version.version_num` 列（VARCHAR(32)）に収まる 32 文字以内であることを検証する
- 設定エディタの事前確認（`app/infra/config_editor/preflight.py`、`tools/settings_ui.py` から利用）：DB の `alembic_version` とスクリプトの head を比較し、未適用・遅れを表示する
- 各リビジョンの `upgrade()` / `downgrade()` を実 DB に適用するテストはない

### 4.11 運用・検証ツール：`tools/`、`*.bat`

#### (1) パッケージ概要

| 項目 | 内容 |
|---|---|
| 目的 | backend 本体（FastAPI）とは別のプロセスとして動作する、運用補助・検証用のツール群と、Windows 用の起動スクリプト |
| ファイル数／行数 | 11 ファイル／3,500 行（`tools/` 6 ファイル 3,466 行、`*.bat` 5 ファイル 34 行） |
| 最終変更コミット | `e7e69db`（2026-10-07） |
| 呼び出し元 | 運用者が bat ファイルのダブルクリック、または `uv run python ...` で手動起動する。`app/` 配下からは import されない。`backend_start.bat` は設定エディタのデプロイ前チェック（`app/infra/config_editor/preflight.py`）が内容を読み取る |
| 永続化先 | DB への書込みはない。ファイル出力は `phase0_reports/`（Fusion カバレッジ計測）、`.env` と `.env.bak/`（設定エディタ）のみ |
| 外部通信 | TAN_tension（`GET /api/v1/driver-state/latest`）、backend（`POST /poc/music/decision`、`GET /poc/music/intervention/active`）、設定エディタのデプロイ前チェックによる PostgreSQL・TAN_recommender・TAN_tension・backend への確認接続 |
| 主な設定 | `TENSION_BRIDGE_ENABLED`（既定 false）、`TENSION_BRIDGE_DRY_RUN`（既定 true）、`TENSION_API_BASE_URL`（既定 `http://127.0.0.1:18081`）、`TENSION_POLL_INTERVAL_SEC`（既定 5）、`TENSION_MAX_ACCEPTABLE_AGE_SEC`（既定 15）、`MUSIC_BACKEND_BASE_URL`（既定 `http://127.0.0.1:18080`）、`TENSION_DECISION_COOLDOWN_SEC`（既定 60）、`TENSION_DRIVER_CONTEXT_FILE`（既定 `config/tension_driver_context.json`）ほか。いずれも `TensionBridgeSettings`（`app/integrations/tension_config.py`）で定義される。詳細は第 6 章を参照 |

#### ツール一覧と運用上の位置付け

| ツール | 起動スクリプト | 待受ポート | 外部への接続 | 位置付け |
|---|---|---|---|---|
| backend 本体（`app.main:app`） | `backend_start.bat` | 18080（uvicorn の既定ホスト 127.0.0.1） | ― | 本番運用で必要（サービス本体） |
| `tension_bridge.py` | `tension_bridge_start.bat`（dry-run 固定） | なし | TAN_tension、backend | TAN_tension の緊張度から推薦を依頼する場合の運用構成要素（トリガー送信元）。送信（`--send`）は bat からは起動できず、コマンドで明示的に起動する |
| `settings_ui.py` | `settings_ui_start.bat` | 17861（127.0.0.1 のみ。`--port` で変更可） | PostgreSQL、TAN_recommender、TAN_tension、backend（デプロイ前チェック時のみ） | 運用補助（`.env` の作成・編集とデプロイ前チェック） |
| `mock_event_trigger_ui.py` | `mock_event_trigger_ui.bat` | 17860（127.0.0.1 のみ。固定） | backend | 検証用。コックピット側のトリガーの代わりに、手入力した状態から推薦を依頼する |
| `fusion_coverage_probe.py` | `fusion_coverage_probe_start.bat` | なし | TAN_tension（読取りのみ） | 検証用（任意）。TAN_tension の Fusion がどの程度利用可能かを計測する |
| `intervention_replay.py` | なし（`uv run python -m tools.intervention_replay`） | なし | なし | 検証用。継続介入ループの状態遷移をオフラインで再実行する |

運用ガイド（`docs/guides/operation_guide_jp.md` 第 13.1 節）の起動順序では、backend（`backend_start.bat`）の後に「モック画面（`mock_event_trigger_ui.bat`）または TAN_tension ブリッジ」を起動する手順となっている。

---

#### (2) ファイル別説明

##### ① `tools/tension_bridge.py`（563 行）

| 項目 | 内容 |
|---|---|
| 役割 | TAN_tension の最新スナップショットを一定間隔で取得し、品質・鮮度の判定とトリガー判定を行う。トリガーが成立した場合は、推薦依頼（`MusicDecisionRequest`）を組み立てて backend の `POST /poc/music/decision` に送信する（send モード時のみ） |
| 起動方法 | `uv run python tools/tension_bridge.py [--dry-run｜--send] [--once] [--context-file <パス>] [--log-level DEBUG｜INFO｜WARNING｜ERROR]`。`tension_bridge_start.bat` は `--dry-run` で起動する |
| 主要な公開要素 | `TensionBridgeRunner`（`poll_once()`、`commit_trigger()`）、`TensionBridgePollResult`、`InterventionStateClient`、`map_fusion_to_stress()`、`run_poll_loop()`、`handle_trigger_result()`、`run_bridge()`、`main()` |
| 入力 | TAN_tension のスナップショット（`TensionDriverState`）、driver context ファイル（JSON。運転者 ID、嗜好、代替値、Fusion レベルからストレス値への対応表、トリガー条件）、環境変数（`TensionBridgeSettings`） |
| 出力 | send モード：backend への推薦依頼。dry-run：送信予定内容のログのみ |
| 処理概要 | ①`TENSION_POLL_INTERVAL_SEC` ごとにスナップショットを取得する ②`is_actionable()` で利用可否を判定し、`TensionSnapshotTracker` でセッション・シーケンスの重複や順序を確認する ③`TensionTriggerEvaluator` でトリガーの成否を判定する ④成立した場合は `build_tension_decision_request()` で推薦依頼を作成する（`context_id` は `ctx-tension-<セッション UUID>-<シーケンス番号>`）⑤send モードでは、事前に `GET /poc/music/intervention/active` で当該運転者の介入実行中を確認し、実行中であれば送信を省略する ⑥推薦依頼を送信し、結果を `commit_trigger()` で評価器に通知する |
| 起動時の判定 | ・`--send` 指定時に `TENSION_BRIDGE_ENABLED=false` の場合はエラー終了（終了コード 2）<br>・`TENSION_BRIDGE_ENABLED=false` で `--dry-run`／`--once` のいずれもない場合は何もせず終了（0）<br>・`TENSION_BRIDGE_ENABLED=true`、`TENSION_BRIDGE_DRY_RUN=false` で `--send` がない場合はエラー終了（2）<br>・dry-run か否かは `--send` の有無のみで決まる<br>・send モードでは driver context ファイルの `fusion_to_stress` がレベル 1〜5 すべてそろい、`enter_fusion_level`／`exit_fusion_level` が設定され、開始レベルのストレス値が 0.6 以上であることを要求する（`validate_send_ready()`）。満たさない場合はエラー終了（2）<br>・driver context ファイルのクールダウン値は `TENSION_DECISION_COOLDOWN_SEC` で上書きされる |
| 依存 | `app.integrations.tension_client`、`app.integrations.music_decision_client`、`app.integrations.tension_config`、`app.services.tension_bridge_policy`、`app.services.tension_decision_mapper`、`app.schemas`（`request_models`、`response_models`、`tension_models`） |
| 永続化 | なし（トリガー判定の状態はプロセス内のメモリにのみ保持する） |
| 外部通信 | TAN_tension `GET /api/v1/driver-state/latest`（タイムアウト `TENSION_API_TIMEOUT_MS`、既定 2,000 ms）、backend `POST /poc/music/decision` および `GET /poc/music/intervention/active`（タイムアウト `MUSIC_BACKEND_TIMEOUT_MS`、既定 5,000 ms） |
| 障害時の挙動 | ・スナップショット取得の失敗は警告ログを出してポーリングを継続する（`--once` の場合は終了コード 1）<br>・推薦依頼の組立てに失敗した場合はエラーログを出し、未送信として通知する<br>・送信に失敗した場合は警告ログを出し、未送信として通知する。本ツール内での再試行はしない<br>・介入実行中の確認に失敗した場合は「実行中でない」とみなして送信する（抑止は backend 側でも行われる） |
| ログ出力 | 標準ロギング（`logging.basicConfig`）でコンソールに出力する。項目は TAN_tension のセッション ID、シーケンス番号、モード、計測状態、Fusion レベル、対応するストレス値、判定理由、`context_id`、送信結果（目標効果、推薦件数など）。起動時に各入力項目の取得元（`field_sources`）を出力する。既定のログレベル（INFO）では httpx のリクエストログ（メソッドと URL）も出力されるため、send モードでは介入実行中の確認要求の URL に含まれる運転者 ID がログに出る |
| 備考 | backend とは独立したプロセスであり、それぞれ個別に再起動できる。設定を変更した場合はブリッジのプロセスを再起動する |

##### ② `tools/settings_ui.py`（660 行）

| 項目 | 内容 |
|---|---|
| 役割 | `backend/.env` を編集するためのローカル GUI（Gradio）。保存可否の判定、検証、差分表示、バックアップ、デプロイ前チェックの処理はすべて `app/infra/config_editor/` に委譲し、本ファイルは画面の構成と表示文の組立てのみを行う |
| 起動方法 | `uv run python tools/settings_ui.py [--port <番号>] [--env-file <パス>]` または `settings_ui_start.bat`。既定は `http://127.0.0.1:17861`、編集対象は `backend/.env` |
| 主要な公開要素 | `build_ui()`、`main()`、表示文の組立て関数（`field_label()`、`field_info()`、`header_markdown()`、`mode_markdown()`、`report_markdown()`、`diff_markdown()`、`preflight_markdown()` ほか） |
| 画面の機能 | ・設定項目をグループ別に表示する（`switch`／`connection`／`secret` 以外の項目は「詳細」に折りたたむ）<br>・運用モードのプリセットを適用する<br>・「検証して差分を表示」「保存」「再読込」<br>・`.env` がない場合は `.env.example` から作成する<br>・既存の `.env` に不足しているキーを、現在の実効値で追記する<br>・高リスク項目を変更する場合は確認チェックを必須とする<br>・デプロイ前チェックを実行する<br>・表示言語を日本語（既定）／中文／English から選択する（ブラウザのセッション内でのみ保持し、ファイルには書かない） |
| 入力 | `backend/.env`、`backend/.env.example`、画面の入力値 |
| 出力 | `backend/.env`（保存時）、画面表示 |
| 永続化 | `.env` の更新。保存前の `.env` を `.env.bak/<日時>.env` に複製する（最新 20 件を保持）。変更履歴を `.env.bak/audit.jsonl` に追記する（機密項目の値は伏せ字、URL 中のパスワードはマスクして記録する）。いずれも `app/infra/config_editor/editor.py` の処理 |
| 外部通信 | デプロイ前チェック実行時のみ：PostgreSQL（`alembic_version` の読取り）、TAN_recommender（`/v1/spotify/player-token` によるログイン状態の確認）、TAN_tension（`/healthz`）、backend（`/healthz`）。チェックは読取りのみで、起動・マイグレーション・複製等は行わない |
| 依存 | `app.infra.config_editor`（`catalog`、`editor`、`preflight`、`env_file`、`i18n`、`presets`、`validation`） |
| 備考 | 待受けは 127.0.0.1 のみで、`share=False` を指定する。機密項目（`SPOTIFY_TOKEN`、`SPOTIFY_CLIENT_SECRET`）はパスワード欄で表示し、入力欄は常に空で始まる（空のまま保存すると現在値を維持する）。変更は対象プロセスの再起動後に反映される。詳細は 4.7 を参照 |

##### ③ `tools/mock_event_trigger_ui.py`（600 行）

| 項目 | 内容 |
|---|---|
| 役割 | 運転者の状態・運転状況・嗜好を画面で入力し、イベント情報と backend 互換の推薦依頼（`MusicDecisionRequest`）を生成して、`POST /poc/music/decision` に送信する検証用 GUI（Gradio） |
| 起動方法 | `uv run python tools/mock_event_trigger_ui.py` または `mock_event_trigger_ui.bat`。`http://127.0.0.1:17860` で待ち受ける（ポートは固定） |
| 主要な公開要素 | `PRESETS`（4 種類：`stress_high_calm_down`、`fatigue_high_refresh_up`、`continuous_drive_long_refresh_up`、`unsafe_scene_recommend_only`）、`parse_csv()`、`infer_event_type()`、`build_event_and_decision_request()`、`build_player_autoplay_html()`、`send_to_backend()`、`build_ui()`、`main()` |
| 入力 | 画面の入力値（運転者 ID、イベント種別、実行モード、感情ラベルとスコア、ストレス・疲労スコア、心拍数、道路種別、速度、交通量、連続運転時間、天候、車内モード、現地時刻、好み・嫌いなジャンル、よく聴くアーティスト、年齢帯など）、送信先 URL（既定 `http://127.0.0.1:18080`） |
| 出力 | 生成したイベント情報と推薦依頼の JSON、backend の応答 JSON とその要約、プレイヤー起動用 HTML |
| 主な判定規則 | イベント種別が `auto` の場合、次の順で決定する。①高速道路・天候が晴れ以外・交通量が多い場合は `unsafe_scene` ②ストレス 0.6 以上または感情が `anxious` の場合は `stress_high` ③疲労 0.6 以上の場合は `fatigue_high` ④連続運転 90 分以上の場合は `continuous_drive_long` ⑤それ以外は `manual_request` |
| 処理概要 | ・イベント ID と `context_id` は現在時刻（UTC）から `evt-YYYYMMDD-HHMMSS`／`ctx-YYYYMMDD-HHMMSS` 形式で生成する<br>・推薦依頼は `MusicDecisionRequest` で検証してから出力する<br>・送信後、応答の `playback_action.autoplay` が true で曲 ID がある場合は、プレイヤー試験ページ（`/poc/music/player/test?driver_id=…&context_id=…&autoplay=1`）へのリンクと、別ウィンドウで開くスクリプトを生成する |
| 依存 | `app.schemas.request_models`、`httpx`、`gradio` |
| 永続化 | なし |
| 外部通信 | backend `POST /poc/music/decision`（タイムアウト 35 秒） |
| 障害時の挙動 | 送信失敗や HTTP 400 以上の応答は、エラー内容を画面に表示する |
| 備考 | 入力値はすべて操作者が入力する試験用の値である |

##### ④ `tools/fusion_coverage_probe.py`（1,198 行）

| 項目 | 内容 |
|---|---|
| 役割 | TAN_tension の Fusion（緊張度）が実際の運転条件でどの程度利用可能かを、読取りのみで計測し、判定付きのレポートを出力する。推薦依頼は一切送信せず、`TENSION_BRIDGE_ENABLED` にも依存しない |
| 起動方法 | 記録：`uv run python tools/fusion_coverage_probe.py --duration-min 30`（`fusion_coverage_probe_start.bat` と同じ）。再分析：`... --analyze <記録ファイル.jsonl>`。主なオプションは `--interval-sec`、`--max-age-sec`、`--tension-base-url`、`--output-dir`（既定 `phase0_reports`）、`--label`、評価窓のパラメータ（`--baseline-window-sec` 既定 30、`--effect-start-sec` 既定 60、`--track-length-sec` 既定 180、`--min-baseline-samples` 既定 3、`--min-effect-samples` 既定 3、`--min-coverage-ratio` 既定 0.6、`--grade-threshold` 既定 0.5） |
| 主要な公開要素 | `CoverageSample`、`build_sample()`、`is_usable()`、`WindowParams`、`WindowFeasibility`、`simulate_playback_windows()`、`decide_verdict()`、`CoverageReport`、`summarize()`、`render_markdown_report()`、`write_recording()`、`read_recording()`、`run_probe()`、`main()`、`SCHEMA_VERSION="phase0-fusion-coverage-1"` |
| 入力 | TAN_tension のスナップショット、または既存の記録ファイル（JSONL） |
| 出力 | 出力先ディレクトリに次の 3 ファイルを書き出す。`<名前>.jsonl`（ポーリング 1 回につき 1 行の記録。再分析時は出力しない）、`<名前>.summary.json`（集計値）、`<名前>.md`（判定付きレポート）。ファイル名は `fusion_coverage_<UTC 日時>[_<ラベル>]`、再分析時は `<元の名前>_reanalyzed[_<ラベル>]` |
| 主な判定規則 | ・「利用可能」は、Fusion が有効、かつ `is_actionable()` を満たし、かつ Fusion レベルがある場合とする<br>・3 分間の仮想的な再生をサンプル位置ごとにずらして当てはめ、ベースライン・効果窓のサンプル数とカバレッジ率から採点可能な割合を求める<br>・判定は次のとおり。評価できる窓がない場合は `INCONCLUSIVE`、Fusion 有効率が利用可能率を 0.2 を超えて上回る場合は `INVALID_RUN`、利用可能率が 50% 未満の場合は `NO_GO`、採点可能率が 50% 未満の場合は `MARGINAL`、それ以外は `GO` |
| 依存 | `app.integrations.tension_client`、`app.integrations.tension_config`（`TensionBridgeSettings`）、`app.schemas.tension_models`、`app.services.tension_bridge_policy.is_actionable` |
| 永続化 | 上記の出力ファイルのみ（`backend/phase0_reports/` は Git の管理対象外） |
| 外部通信 | TAN_tension `GET /api/v1/driver-state/latest`（読取りのみ。タイムアウト `TENSION_API_TIMEOUT_MS`） |
| 障害時の挙動 | 取得に失敗したポーリングは、例外の型名のみを記録したエラーサンプルとして残し、計測を継続する。記録ファイルの行が不正な場合は行番号を示して終了する（終了コード 2） |
| ログ出力 | 12 サンプルごとの進捗（件数、経過時間、Fusion 有効率）、出力ファイルのパス、判定結果。httpx のリクエストログは DEBUG 以外では抑止する |

##### ⑤ `tools/intervention_replay.py`（444 行）

| 項目 | 内容 |
|---|---|
| 役割 | 継続介入ループの純粋ロジック（`goal`、`state_machine`）を、台本化した Fusion の推移と外部イベントで実行し、すべてのシナリオが終了状態に到達することを確認する検証ツール。DB、Spotify、実時間の時計を使わない |
| 起動方法 | `uv run python -m tools.intervention_replay [--repeats <回数>] [--verbose]`（`backend/` で実行。`--repeats` の既定は 8） |
| 主要な公開要素 | `Scenario`、`ScriptedEvent`、`ReplayResult`、`Replay`（`run()`）、`build_scenarios()`、`run_all()`、`main()` |
| シナリオ | 8 種類：`achieved_steady`（目標帯に入り維持）、`achieved_after_rebound`（一度逸脱して再到達）、`plateau_switches_to_handoff`（変化なし→候補を使い切り引継ぎ）、`worsening`（悪化）、`unknown_suspends`（センサー喪失→一時停止→放棄）、`user_takeover_cancels`（手動再生で取消）、`user_takeover_observes`（手動再生後も観測を継続し時間切れ）、`suspend_then_recover`（危険場面で一時停止→回復） |
| 処理概要 | 5 秒刻みの仮想時刻で tick を進め、①時間切れの判定 ②台本イベントの適用 ③`selecting` の場合は候補を消費して再生開始 ④再生開始 90 秒後から 30 秒ごとに `goal.evaluate()` で評価し `apply_evaluation()` で遷移する。状態機械のパラメータは `shadow=False`（実行モードの動作）で与える |
| 出力 | 各シナリオの終了状態、終了理由、試行回数、評価回数、tick 数（`--verbose` では遷移の一覧も表示）。最後に全実行数と終了状態に到達しなかった件数を表示する |
| 終了コード | 終了状態に到達しなかったシナリオがあれば 1、なければ 0 |
| 依存 | `app.services.intervention.goal`、`app.services.intervention.state_machine`、`app.services.playback_observation.scoring.TensionSample` |
| 永続化／外部通信 | なし |
| 備考 | 評価パラメータ（目標帯 `calm_down` 1.0〜2.0、`refresh_up` 2.5〜3.5、最小切替間隔 60 秒、試行上限 3 など）は本ファイル内に固定値で持ち、`.env` の設定値は読まない |

##### ⑥ `tools/__init__.py`（1 行）

`tools` をパッケージとして宣言するファイル。内容はモジュール説明の docstring 1 行のみである。

##### ⑦ `backend_start.bat`（5 行）

| 項目 | 内容 |
|---|---|
| 役割 | backend 本体を起動する |
| 処理内容 | bat のあるディレクトリ（`backend/`）に移動し、`uv run uvicorn app.main:app --port 18080` を実行する。終了後は `pause` で待機する |
| 備考 | `--reload`、`--workers` を付けない単一プロセスでの起動である。設定エディタのデプロイ前チェックは、再生観測が有効な場合にこのファイルに `--reload`／`--workers` が含まれているとエラー、`--port` の値が `MUSIC_BACKEND_BASE_URL` のポートと異なると警告を出す |

##### ⑧ `tension_bridge_start.bat`（7 行）

| 項目 | 内容 |
|---|---|
| 役割 | TAN_tension ブリッジを dry-run（送信なし）で継続起動する |
| 処理内容 | `backend/` に移動し、`PYTHONPATH` に `backend/` を追加して、`uv run python .\tools\tension_bridge.py --dry-run` を実行する |
| 備考 | send モードでは起動できない。送信する場合はコマンドで `--send` を指定して起動する |

##### ⑨ `settings_ui_start.bat`（8 行）

| 項目 | 内容 |
|---|---|
| 役割 | 設定エディタを起動する |
| 処理内容 | `backend/` に移動し、`PYTHONPATH` に `backend/` を追加して、URL（`http://127.0.0.1:17861`）を表示した後、`uv run python .\tools\settings_ui.py` を実行する |

##### ⑩ `mock_event_trigger_ui.bat`（7 行）

| 項目 | 内容 |
|---|---|
| 役割 | モックイベント送信画面を起動する |
| 処理内容 | `backend/` に移動し、`PYTHONPATH` に `backend/` を追加して、`uv run python .\tools\mock_event_trigger_ui.py` を実行する |

##### ⑪ `fusion_coverage_probe_start.bat`（7 行）

| 項目 | 内容 |
|---|---|
| 役割 | Fusion カバレッジ計測を 30 分間実行する |
| 処理内容 | `backend/` に移動し、`PYTHONPATH` に `backend/` を追加して、`uv run python .\tools\fusion_coverage_probe.py --duration-min 30` を実行する |

---

#### (3) 本パッケージが取り扱うデータ

| データ | 区分 | 取扱いツール | 保存先・出力先 | 備考 |
|---|---|---|---|---|
| 運転者 ID（`driver_id`） | 個人を識別し得る情報 | `tension_bridge.py`、`mock_event_trigger_ui.py` | 保存しない。推薦依頼として backend に送信する | ブリッジは driver context ファイルから、モック画面は入力値から取得する。ブリッジ自身のログ文には含めないが、send モードでは httpx のリクエストログ（`GET /poc/music/intervention/active?driver_id=…`）に出力される。モック画面はプレイヤー試験ページの URL パラメータに含める |
| 年齢帯、音楽の嗜好、運転時の嗜好 | 個人に関する情報 | `tension_bridge.py`、`mock_event_trigger_ui.py` | 保存しない。推薦依頼として送信する | |
| Fusion レベル（緊張度）と、それから対応付けたストレス値 | 生体由来データ | `tension_bridge.py` | 保存しない。ログ、推薦依頼 | |
| Fusion レベル、Fusion・AU・RRI の有効フラグ、AU の信頼度、データの経過時間、品質判定理由 | 生体由来データ | `fusion_coverage_probe.py` | `phase0_reports/` の JSONL・JSON・Markdown | 運転者 ID は記録しない。TAN_tension のセッション ID を記録する |
| 感情・ストレス・疲労スコア、心拍数 | 生体由来データ（試験用の入力値または代替値） | `mock_event_trigger_ui.py`、`tension_bridge.py` | 保存しない。推薦依頼として送信する | ブリッジでは driver context ファイルの代替値（`fallback_current_state`）を用いる |
| TAN_tension のセッション ID、シーケンス番号 | 計測セッションの識別子 | `tension_bridge.py`、`fusion_coverage_probe.py` | ログ、`context_id`、計測記録 | |
| `.env` の内容（DB 接続文字列、`SPOTIFY_TOKEN`、`SPOTIFY_CLIENT_SECRET` 等） | 認証情報・トークン | `settings_ui.py` | `.env`、`.env.bak/<日時>.env`（`.env` の完全な複製）、`.env.bak/audit.jsonl` | 画面では機密項目を表示しない。`audit.jsonl` と差分表示では機密項目の値を伏せ字にし、URL 中のパスワードをマスクする。バックアップには機密項目がそのまま含まれる |
| Spotify アクセストークン | 認証情報・トークン | `settings_ui.py`（デプロイ前チェック） | 保存しない | TAN_recommender の応答を受信するが、`available` の有無のみを判定に用いる |
| `intervention_replay.py` の入力 | 合成データ | `intervention_replay.py` | 保存しない | 個人データ・認証情報は扱わない |

#### (4) 関連テスト・検証ツール
- `test/test_mock_event_trigger_ui.py`：`tools/mock_event_trigger_ui.py` の入力変換、イベント種別の推定、推薦依頼の生成、プレイヤー起動用 HTML の生成を検証する（5 件）
- 本パッケージ自体が検証ツールであり、`intervention_replay.py` は `app/services/intervention/`、`fusion_coverage_probe.py` は TAN_tension 連携（`tension_client`、`is_actionable()`）の検証に用いる
- リポジトリ直下 `test/`：`test_tension_bridge.py`（11 件）、`test_settings_ui.py`（13 件）、`test_fusion_coverage_probe.py`（40 件）、`test_intervention_replay.py`（16 件）、`test_intervention_suppression.py`（21 件）（第 9 章を参照）

---

### 4.12 テストコード（リポジトリ直下 `test/` へ統合）

`backend/` 配下にテストコードはない。版 1.0 の時点では `backend/app/tests/` に 7 ファイル（テスト関数 22 件）があったが、未使用コードの整理に伴い、リポジトリ直下の `test/` に統合した。`test/` に同等のテストが既にあった 3 ファイル（`test_decision_service_candidate_source.py`、`test_feedback_engine.py`、`test_healthz.py`）は削除し、残る 4 ファイル（`test_migration_revisions.py`、`test_mock_event_trigger_ui.py`、`test_recommender_service_models.py`、`test_spotify_player.py`）は `test/` へ移設した。

`test/` は `backend/` の外にあるため、本書の対象ファイル数（第 3 章）には含めない。各テストと被検証モジュールの対応、統合の内訳、テストのないモジュールの一覧、実行方法は第 9 章を参照。なお、移設したテストが扱うデータは、運転者 ID（`driver_001`）、ダミーのアクセストークン（`token-without-streaming`）、曲 ID、`context_id` などの試験用の固定値であり、実在の個人データ・認証情報は扱わない。

---

### 4.13 設定・ビルド関連

#### (1) パッケージ概要

| 項目 | 内容 |
|---|---|
| 目的 | Python プロジェクトの定義と依存関係の固定、環境変数のひな形、TAN_tension ブリッジ用の運転者設定のひな形、および backend の概要説明 |
| ファイル数／行数 | 5 ファイル／2,460 行（本節の対象。`alembic.ini` は 4.10 を参照） |
| 最終変更コミット | `e612d28`（2026-10-14） |
| 呼び出し元 | `uv`（`pyproject.toml`、`uv.lock`）、`Settings`／`TensionBridgeSettings`（`.env`。`.env.example` はそのひな形）、設定エディタ（`.env.example`）、`tools/tension_bridge.py`（driver context ファイル） |
| 永続化先 | なし |
| 外部通信 | なし |
| 主な設定 | 第 6 章を参照 |

---

#### (2) ファイル別説明

##### ① `pyproject.toml`（33 行）

| 項目 | 内容 |
|---|---|
| 役割 | Python プロジェクトの定義 |
| プロジェクト | 名前 `eos-music-poc-backend`、バージョン `0.1.0`、Python 3.11 以上 |
| 実行時依存 | `fastapi>=0.115.0`、`uvicorn[standard]>=0.30.0`、`pydantic>=2.8.0`、`pydantic-settings>=2.3.0`、`alembic>=1.13.0`、`sqlalchemy>=2.0.0`、`asyncpg>=0.29.0`、`httpx>=0.27.0`、`gradio>=6.14.0` |
| 追加依存（extras） | `dev`：`pytest>=8.0.0`、`pytest-asyncio>=0.23.0`、`jsonschema>=4.23.0`、`ruff>=0.5.0`。`mock-ui`：`gradio>=5.0.0` |
| ツール設定 | ruff（行長 100、対象 Python 3.11）。pytest の設定はない |
| 備考 | 依存のインストールは `uv sync --extra dev --extra mock-ui`（運用ガイドの手順）。各ライブラリのライセンスは第 8 章を参照 |

##### ② `uv.lock`（1,881 行）

| 項目 | 内容 |
|---|---|
| 役割 | `uv` が生成する依存関係のロックファイル。直接依存と間接依存の正確なバージョンを固定し、環境を再現可能にする |
| 内容 | 形式 version 1（revision 3）、Python 3.11 以上。パッケージ 73 件（本プロジェクト自身を含む）。各パッケージの取得元は PyPI（`https://pypi.org/simple`） |
| 備考 | 手作業では編集しない。依存の一覧は第 8 章で本ファイルから作成する |

##### ③ `.env.example`（164 行）

| 項目 | 内容 |
|---|---|
| 役割 | backend 本体（`Settings`）と TAN_tension ブリッジ（`TensionBridgeSettings`）が読む環境変数のひな形。運用時はこれを `backend/.env` に複製して編集する（設定エディタは `.env` がない場合に本ファイルから作成する） |
| 内容 | 基本設定（アプリ名、API プレフィックス、DB 接続先、Redis 接続先（`REDIS_URL`。読み取るコードはない））、Spotify、TAN_recommender、TAN_tension ブリッジ、再生観測（Phase 1）、観測結果の転送（Phase 2）、継続介入ループ（Phase A〜C）、ループのオーナーリースの各設定と、その説明コメント |
| 備考 | 機密項目（`SPOTIFY_TOKEN`、`SPOTIFY_CLIENT_SECRET` 等）は空欄である。`DATABASE_URL` にはローカル開発用の例（`postgres:****@localhost:5432/eos_music`）が入っている。各項目は第 6 章を参照 |

##### ④ `README.md`（332 行）

| 項目 | 内容 |
|---|---|
| 役割 | backend の概要説明（英語） |
| 内容 | backend の責務と責務外、起動方法、主な環境変数、エンドポイント一覧、プレイヤー連携、モックイベント送信画面、設定エディタ、TAN_tension ブリッジ（dry-run／send モード、トリガー条件、`context_id` の形式、入力項目の取得元）、Fusion カバレッジ計測、再生観測（Phase 1）と転送（Phase 2）、DB マイグレーション |
| 備考 | テストの実行方法は記載されていない。詳細な手順は `docs/guides/` の運用ガイドを参照 |

##### ⑤ `config/tension_driver_context.example.json`（50 行）

| 項目 | 内容 |
|---|---|
| 役割 | TAN_tension ブリッジが読む driver context ファイルのひな形。運用時は `config/tension_driver_context.json` に複製して編集する（複製先は Git の管理対象外） |
| 内容 | `driver_id`、`age_band`、`music_preferences`（好み・嫌いなジャンル、よく聴くアーティスト）、`driving_preferences`、`fallback_current_state`（TAN_tension から得られない感情・疲労・心拍数の代替値）、`driving_context`、`environment`、`fusion_to_stress`（Fusion レベル 1〜5 からストレス値への対応表）、`decision_policy`（実行モード `recommend_only`、自動再生なし）、`trigger_policy`（開始・終了レベル、連続サンプル数 2、クールダウン 60 秒ほか） |
| 検証規則 | `TensionDriverContextConfig`（`app/integrations/tension_config.py`）で検証する。未定義のキーは拒否する。`fusion_to_stress` は空、またはレベル 1〜5 をすべて含み単調非減少であること。終了レベルは開始レベルより低いこと |
| 備考 | ひな形は `fusion_to_stress` が空、開始・終了レベルが `null` であり、send モードは起動を拒否する（dry-run のみ可能）。含まれる値（`driver_001` 等）は例示用である |

---

#### (3) 本パッケージが取り扱うデータ

| データ | 区分 | 保存先 | 備考 |
|---|---|---|---|
| DB 接続文字列の例（ユーザー名・パスワード `postgres`） | 認証情報（ローカル開発用の例） | `.env.example` | |
| Spotify のトークン・クライアントシークレット | 認証情報・トークン | `.env.example`（空欄） | 実際の値は `.env` に設定する（Git の管理対象外） |
| 運転者 ID、年齢帯、嗜好、心拍数等の代替値 | 個人に関する情報（例示値） | `config/tension_driver_context.example.json` | 実際の値は `config/tension_driver_context.json` に設定する（Git の管理対象外） |

#### (4) 関連テスト・検証ツール
- `tools/settings_ui.py`（設定エディタ）が `.env.example` をひな形として読み、デプロイ前チェックで driver context ファイルの有無と妥当性を確認する
- リポジトリ直下 `test/`：`test_env_example_parity.py`（6 件）（第 9 章を参照）

---

## 第 5 章　外部インターフェース一覧

### 5.1 公開 HTTP API 一覧

本アプリケーション（`app/main.py` の `app`）が登録するすべてのルートを示す。パスは `API_PREFIX` を既定値 `/poc/music` とした場合のものである。`/healthz` と FastAPI が自動生成するルートには接頭辞は付かない。静的ファイルのマウント（`StaticFiles`）は登録していない。

いずれのルートにも認証・認可の仕組み（ミドルウェア、認証用の依存関数）はない。CORS 設定も行っていない。

契約スキーマの列は `docs/contracts/` 配下の該当ファイルを示す。`docs/contracts/music_poc_openapi.yaml` が定義するのは `/decision`、`/playback/execute`、`/observation/ingest` の 3 本のみである。同ファイルに記載された応答のうち、実装が実際に返すのは 200、400（検証エラー）と、未処理の例外による 500 である。

| メソッド | パス | 実装ファイル | 概要 | 契約スキーマ |
|---|---|---|---|---|
| POST | `/poc/music/decision` | `app/api/routes_decision.py` | 走行中の状態・運転状況から推薦判定を行い、推薦曲と再生アクションを返す | `music_poc_openapi.yaml`（`postMusicDecision`）、`music_decision_request.schema.json`、`music_decision_response.schema.json`、`music_error_response.schema.json` |
| GET | `/poc/music/decision/latest` | `app/api/routes_decision.py` | 保存済みの判定結果（最新、または指定コンテキスト）を返す | `music_poc_openapi.yaml`（`getLatestMusicDecision`）、`music_decision_response.schema.json` |
| POST | `/poc/music/playback/execute` | `app/api/routes_playback.py` | 指定デバイスへの再生・一時停止・切替を指示する | `music_poc_openapi.yaml`（`postPlaybackExecute`）、`music_playback_execute_request.schema.json`、`music_playback_execute_response.schema.json`、`music_error_response.schema.json` |
| POST | `/poc/music/observation/ingest` | `app/api/routes_observation.py` | 推薦後 30／120 秒時点の観測（ユーザー操作、状態の変化量）を登録する | `music_poc_openapi.yaml`（`postObservationIngest`）、`music_observation_ingest_request.schema.json`、`music_observation_ingest_response.schema.json`、`music_error_response.schema.json` |
| GET | `/poc/music/playback/observation/status` | `app/api/routes_playback_observation.py` | 再生観測ループの有効状態、実行状態、オーナーリース、転送待ち件数、カウンタを返す | ― |
| POST | `/poc/music/playback/observation/start` | `app/api/routes_playback_observation.py` | 指定曲の再生をシステム起因として記録させる | ― |
| POST | `/poc/music/playback/observation/stop` | `app/api/routes_playback_observation.py` | 実行中の観測セッションを終了させる（`user_skip`／`stopped`） | ― |
| GET | `/poc/music/playback/observation/recent` | `app/api/routes_playback_observation.py` | 直近の再生評価結果と評価区分の分布を返す | ― |
| GET | `/poc/music/playback/observation/{play_session_id}` | `app/api/routes_playback_observation.py` | 再生観測セッション 1 件の詳細を返す | ― |
| POST | `/poc/music/player/resolve` | `app/api/routes_player.py` | 曲名・アーティスト等から Spotify の楽曲を検索する | ― |
| GET | `/poc/music/player/test` | `app/api/routes_player.py` | Web 再生テスト画面（`app/static/player_test.html`）を返す | ― |
| GET | `/poc/music/player/config` | `app/api/routes_player.py` | テスト画面用の設定（自動観測の有効・無効）を返す | ― |
| GET | `/poc/music/player/latest-recommendations` | `app/api/routes_player.py` | 最新、または指定コンテキストの推薦結果を返す | ― |
| GET | `/poc/music/player/token` | `app/api/routes_player.py` | Spotify Web Playback SDK 用のアクセストークンを返す | ― |
| GET | `/poc/music/player/login` | `app/api/routes_player.py` | TAN_recommender の Spotify ログイン画面へリダイレクトする | ― |
| GET | `/poc/music/player/callback` | `app/api/routes_player.py` | 認可処理が推薦サービスに移った旨の固定 HTML を返す | ― |
| GET | `/poc/music/intervention/active` | `app/api/routes_intervention.py` | 運転者に実行中の介入があるかと、その概要を返す | ― |
| GET | `/poc/music/intervention/metrics` | `app/api/routes_intervention.py` | 介入ループの実行時集計と監査記録の集計を返す | ― |
| GET | `/poc/music/intervention/{intervention_id}/transitions` | `app/api/routes_intervention.py` | 介入セッションの状態遷移の監査記録を返す | ― |
| GET | `/healthz` | `app/main.py` | 稼働確認。常に `{"status": "ok"}` を返す（依存先の状態は確認しない） | ― |
| GET | `/openapi.json` | FastAPI 既定（`app/main.py` で無効化していない） | 実行時の OpenAPI 定義を返す | ― |
| GET | `/docs` | FastAPI 既定（同上） | Swagger UI | ― |
| GET | `/docs/oauth2-redirect` | FastAPI 既定（同上） | Swagger UI 用の OAuth2 リダイレクト画面 | ― |
| GET | `/redoc` | FastAPI 既定（同上） | ReDoc | ― |

注：FastAPI 既定の 4 ルートは HEAD メソッドにも応答する。

### 5.2 外部呼び出し先一覧

`backend/app` から発生するすべての外向き通信を示す。表中の環境変数の既定値は `app/infra/settings.py`（`Settings`）および `app/integrations/tension_config.py`（`TensionBridgeSettings`）による。いずれの通信にも、明示的なリトライ処理（同一要求の即時再送）は実装されていない。周期処理による次回の再取得、または未送信行の再送は「タイムアウト／リトライ」欄に記載する。

#### (1) API サーバー・バックグラウンドループ（`app/`）

| 接続先 | 用途 | 実装ファイル | 通信方式・エンドポイント | タイムアウト／リトライ | 障害時の挙動 |
|---|---|---|---|---|---|
| PostgreSQL | 業務データの読み書き（推薦スナップショット、フィードバック、再生観測、介入セッション、オーナーリース） | `app/infra/db.py`（`get_engine()`）、`app/infra/repositories/*.py`、`app/infra/owner_lease.py` | SQLAlchemy `AsyncEngine`＋asyncpg。接続先 `DATABASE_URL`（既定 `postgresql+asyncpg://postgres:****@localhost:5432/eos_music`）。`pool_pre_ping=True` でプール接続を使用前に確認する | 明示的な設定なし（ドライバ既定）。リトライなし | 各リポジトリはほとんどの読み書きで例外を捕捉し、WARNING ログを出力して空結果・未保存として処理を継続する（推薦応答や観測ループは止めない）。オーナーリースは取得失敗時に待機状態を保ち `LOOP_OWNER_LEASE_HEARTBEAT_SEC`（既定 10 秒）ごとに再試行する。更新失敗が `LOOP_OWNER_LEASE_TTL_SEC`（既定 60 秒）続くと保持を放棄し、バックグラウンドループを停止する |
| PostgreSQL（マイグレーション） | スキーマの作成・変更 | `migrations/env.py` | SQLAlchemy `create_async_engine`（`NullPool`）＋asyncpg。接続先 `DATABASE_URL` | 明示的な設定なし。リトライなし | 例外を捕捉せず、`alembic` コマンドが異常終了する |
| PostgreSQL（設定エディタの事前確認） | DB への到達確認と、適用済みリビジョンの読取り | `app/infra/config_editor/preflight.py`（`check_database()`） | TCP 接続確認（`socket.create_connection`）の後、`asyncpg.connect()` で `alembic_version` を読む | 2.0 秒（`DEFAULT_TIMEOUT_SEC`）。リトライなし | 結果を確認項目（error／warning）として設定エディタに表示する。例外は画面に送出しない |
| Redis | なし（接続設定のみ） | なし（設定 `REDIS_URL` が `app/infra/settings.py` に定義されているのみ。既定 `redis://localhost:6379/0`） | ― | ― | Redis クライアントを生成するコードおよび依存パッケージ `redis` はなく、`REDIS_URL` を読み取るコードもないため、Redis への接続は発生しない |
| TAN_recommender：推薦 | 推薦候補の取得（`/decide` の処理、介入中の再推薦） | `app/services/music_recommender_client.py`（`decide()`）。呼び出し元 `services/decision_service.py`、`services/intervention/rerecommender.py` | HTTP `POST {RECOMMENDER_BASE_URL}/v1/recommendations/decide`（既定 `http://127.0.0.1:18090`） | `RECOMMENDER_TIMEOUT_MS`（既定 3,000 ms）。再推薦時はさらに `INTERVENTION_RERECOMMEND_TIMEOUT_MS`（既定 10,000 ms）の上限を `asyncio.wait_for` で掛ける。リトライなし | WARNING ログを出力して例外を送出する。`decision_service` は推薦候補なし・`degraded` として応答を返す（推薦状態は `timeout` または `error`）。再推薦は失敗しても既存の候補キューで曲の切替を続行する |
| TAN_recommender：フィードバック | 行動フィードバックの転送 | `music_recommender_client.py`（`ingest_feedback()`）。呼び出し元 `services/feedback_engine.py` | HTTP `POST {RECOMMENDER_BASE_URL}/v1/recommendations/feedback` | `RECOMMENDER_TIMEOUT_MS`（既定 3,000 ms）。リトライなし | `ObservationService` が例外を捕捉して WARNING ログを出力し、`/observation/ingest` は `accepted` を返す（ローカルの `music_feedback_event` への保存は転送前に完了している） |
| TAN_recommender：効果測定結果 | 再生ごとの効果測定結果の送信 | `music_recommender_client.py`（`ingest_effect_outcome()`）。呼び出し元 `services/playback_observation/forwarder.py` | HTTP `POST {RECOMMENDER_BASE_URL}/v1/recommendations/effect-outcome` | `RECOMMENDER_TIMEOUT_MS`（既定 3,000 ms）。即時リトライはしないが、`OBSERVATION_FORWARD_INTERVAL_SEC`（既定 60 秒）ごとの送信処理で未送信行（最大 `OBSERVATION_FORWARD_BATCH_SIZE`＝20 件）を再送し、`OBSERVATION_FORWARD_MAX_ATTEMPTS`（既定 5 回）で断念する | 行を未送信のまま残し、試行回数と `forward_error` を `music_playback_outcome` に記録する。送信処理全体の例外は WARNING ログを出して次周期に持ち越す |
| TAN_recommender：Spotify トークン | 運転者の Spotify アクセストークンの取得 | `app/adapters/recommender_spotify_token_client.py`、`app/api/routes_player.py`（`GET /player/token`） | HTTP `GET {RECOMMENDER_BASE_URL}/v1/spotify/player-token?driver_id=…` | `RECOMMENDER_TIMEOUT_MS`（既定 3,000 ms）。リトライなし。再生観測中は観測周期（既定 5 秒）ごと、再生指示のたびに取得する | アダプタは `None` を返し、環境変数 `SPOTIFY_TOKEN` にフォールバックする（それもない場合、再生状態は取得不可、再生指示はモック成功）。`GET /player/token` は `SPOTIFY_TOKEN` にフォールバックし、それもなければ HTTP 404 を返す |
| TAN_recommender：Spotify ログイン | Spotify 認可画面への誘導 | `app/api/routes_player.py`（`GET /player/login`） | ブラウザを `{RECOMMENDER_BASE_URL}/v1/spotify/login?driver_id=…&scope=…` へ HTTP 302 でリダイレクトする（バックエンドからの通信は発生しない） | ― | ― |
| TAN_recommender：到達確認 | 設定エディタの事前確認 | `app/infra/config_editor/preflight.py`（`check_recommender()`、`check_spotify()`） | HTTP `GET {RECOMMENDER_BASE_URL}/`、`GET …/v1/spotify/player-token?driver_id=…` | 2.0 秒。リトライなし。リダイレクトは追跡しない | 到達不可・未ログインを確認項目として表示する |
| Spotify Web API：再生状態 | 再生中の楽曲・位置・デバイスの取得 | `app/adapters/spotify_client.py`（`get_player_state()`）。呼び出し元 `adapters/spotify_player_state_client.py` → `services/playback_observation/service.py` | HTTPS `GET {SPOTIFY_BASE_URL}/me/player`（既定 `https://api.spotify.com/v1`）。`Authorization: Bearer` | 3.0 秒。リトライなし。観測周期 `OBSERVATION_POLL_INTERVAL_SEC`（既定 5 秒）ごとに再取得する | 例外を送出せず `reachable=False` と理由（`no_token`、`timeout`、`transport`、`unauthorized`、`invalid_device`、`rate_limited`、`error`、`invalid_payload`）を返す。観測ループは `player_unreachable` を計数し、再生状態を推定しない。HTTP 204 は「再生中デバイスなし」として扱う |
| Spotify Web API：再生指示 | 再生（切替）・一時停止 | `app/adapters/spotify_client.py`（`start_playback()`、`pause_playback()`）。呼び出し元 `adapters/player_client.py` → `services/playback_service.py`（`/playback/execute`、介入ループの `executor`） | HTTPS `PUT {SPOTIFY_BASE_URL}/me/player/play?device_id=…`（本文 `{"uris": [...]}`）、`PUT …/me/player/pause?device_id=…` | 5.0 秒。リトライなし | 例外を送出せず、失敗（`provider_status`：`timeout`、`error`、`unauthorized`、`invalid_device`、`rate_limited`）を返す。`PlaybackService` は `result="failed"` として応答し、介入ループは候補の確保を解除する。トークンがない場合は Spotify を呼び出さずにモック成功を返す |
| Spotify Web API：楽曲検索 | 曲名・アーティストからの楽曲解決 | `app/adapters/spotify_client.py`（`resolve_track()`）。呼び出し元 `services/spotify_player_service.py`（`POST /player/resolve`） | HTTPS `GET {SPOTIFY_BASE_URL}/search?q=…&type=track&market=…&limit=…` | 3.0 秒。リトライなし（0 件時に条件を緩めた再検索を 1 回行う） | 例外を捕捉せず送出する（API はエラー応答となる）。`SPOTIFY_TOKEN` がない場合は Spotify を呼び出さずモック楽曲を返す |
| TAN_tension：運転者状態 | 最新の Fusion レベル等の取得 | `app/integrations/tension_client.py`（`get_latest_state()`）。呼び出し元 `services/playback_observation/service.py` | HTTP `GET {OBSERVATION_TENSION_BASE_URL}/api/v1/driver-state/latest`（既定 `http://127.0.0.1:18081`） | `OBSERVATION_TENSION_TIMEOUT_MS`（既定 2,000 ms）。リトライなし。観測周期（既定 5 秒）ごとに再取得する | `TensionClientError` を観測ループが捕捉し、その時刻のサンプルを無効（`fusion_valid=False`、理由 `tension_<例外名>`）として扱い、`tension_errors` を計数する |
| TAN_tension：到達確認 | 設定エディタの事前確認 | `app/infra/config_editor/preflight.py`（`check_tension()`） | HTTP `GET {OBSERVATION_TENSION_BASE_URL および TENSION_API_BASE_URL}/healthz` | 2.0 秒。リトライなし | 到達不可を確認項目として表示する（利用する機能が無効なら情報扱い） |
| 本バックエンド自身 | 起動確認 | `app/infra/config_editor/preflight.py`（`check_backend()`） | HTTP `GET {MUSIC_BACKEND_BASE_URL}/healthz`（既定 `http://127.0.0.1:18080`） | 2.0 秒。リトライなし | 未起動を確認項目として表示する |

#### (2) 運用・検証ツール（`tools/`）

| 接続先 | 用途 | 実装ファイル | 通信方式・エンドポイント | タイムアウト／リトライ | 障害時の挙動 |
|---|---|---|---|---|---|
| TAN_tension | 運転者状態の定期取得 | `tools/tension_bridge.py`（`app/integrations/tension_client.py` を使用） | HTTP `GET {TENSION_API_BASE_URL}/api/v1/driver-state/latest` | `TENSION_API_TIMEOUT_MS`（既定 2,000 ms）。リトライなし。`TENSION_POLL_INTERVAL_SEC`（既定 5 秒）ごとに再取得する | WARNING ログ（例外の種類のみ）を出力し、次の周期に進む。単発実行（`--once`）では終了コード 1 |
| 本バックエンド：推薦判定 | トリガー発生時の判定要求 | `tools/tension_bridge.py`（`app/integrations/music_decision_client.py` を使用） | HTTP `POST {MUSIC_BACKEND_BASE_URL}/poc/music/decision` | `MUSIC_BACKEND_TIMEOUT_MS`（既定 5,000 ms）。リトライなし | WARNING ログを出力し、トリガーを未送信として確定する。ドライラン（既定）では送信しない |
| 本バックエンド：介入状態 | 介入中か否かの事前確認 | `tools/tension_bridge.py`（`InterventionStateClient`） | HTTP `GET {MUSIC_BACKEND_BASE_URL}/poc/music/intervention/active?driver_id=…` | `MUSIC_BACKEND_TIMEOUT_MS`（既定 5,000 ms）。リトライなし | 失敗時は「介入なし」とみなし、判定要求を送信する（抑止はサーバー側で行われる） |
| TAN_tension | Fusion 取得状況の記録 | `tools/fusion_coverage_probe.py`（`app/integrations/tension_client.py` を使用） | HTTP `GET {TENSION_API_BASE_URL または引数}/api/v1/driver-state/latest` | `TENSION_API_TIMEOUT_MS`（既定 2,000 ms）。リトライなし。指定間隔（既定 `TENSION_POLL_INTERVAL_SEC`）ごとに再取得する | 失敗した回をエラーサンプル（例外の種類を記録）として集計に含め、記録を継続する |
| 本バックエンド：推薦判定 | 模擬イベントの送信 | `tools/mock_event_trigger_ui.py` | HTTP `POST {画面で指定した backend_url}/poc/music/decision` | 35.0 秒。リトライなし | 例外内容を画面に表示する |

#### (3) 参考：ブラウザ側の通信

| 接続先 | 用途 | 実装ファイル | 通信方式 | 備考 |
|---|---|---|---|---|
| Spotify Web Playback SDK（`https://sdk.scdn.co/spotify-player.js`） | ブラウザ上の再生デバイス | `app/static/player_test.html` | ブラウザがスクリプトを読み込み、`GET /player/token` で得たアクセストークンを SDK に渡す | バックエンドのプロセスからの通信ではない |

- `LLM_BASE_URL`、`SPOTIFY_ACCOUNTS_BASE_URL` は `Settings` に定義されているが、`backend/app` から参照されず、これらへの通信は発生しない。
- `httpx` は要求ごとに INFO レベルで「メソッド・URL（クエリを含む）・ステータス」をログに出力する。`app/main.py` はルートロガーを INFO に設定するため、上記の要求 URL（`driver_id`、`device_id`、検索語を含むもの）が API サーバーのログに記録される。要求ヘッダー（`Authorization`）は出力されない。

---

## 第 6 章　設定項目一覧

本章は `app/infra/settings.py` の `Settings` が定義する全 70 項目を記載する。TAN_tension bridge 用の `TensionBridgeSettings`（`app/integrations/tension_config.py`）の 10 項目は 4.9 で説明し、本章では 6.10 に一覧のみを示す。

**読込みの仕組み**

| 項目 | 内容 |
|---|---|
| 読込み元 | プロセスの環境変数と、カレントディレクトリの `.env`（UTF-8）。環境変数の値が `.env` の値より優先される。どちらにも無い項目はコード上の既定値を使う |
| 環境変数名 | フィールド名を大文字にしたもの。大文字・小文字は区別しない |
| 未定義のキー | `.env` に `Settings` が定義しないキーがあっても無視する（`extra="ignore"`） |
| 反映のタイミング | `get_settings()` が初回に生成したインスタンスをプロセス内で共有する。値を変更した場合は backend プロセスの再起動が必要である（設定エディタの `Ui.restart` もすべて `backend`） |
| 起動時の検査 | 型変換に失敗した場合、または 6.9 の整合性チェックに違反した場合は、例外により起動を中止する |
| 雛形 | `backend/.env.example`（全項目を記載。6.10 参照） |

**凡例**

- 型：`str | None` は未設定（`None`）を許す項目である。
- 機密区分：「機密」はトークン・シークレット・認証情報を含む接続文字列、「注意」は接続先の URL・ホストおよび個人や契約を識別し得る値、「一般」はそれ以外とする。
- 変更時の影響の「エディタ：」以降は、設定エディタ（4.7）での扱いを示す。高リスク＝既定値から外す変更に保存時の確認が必要、注意＝画面上で注意表示、業務確認待ち＝値が業務の承認待ち、前提＝前提となるスイッチ、ロック＝画面から変更不可。
- 「参照箇所なし」は、基準コミットの `app/` と `tools/` に、設定エディタ以外でその項目を参照するコードがないことを示す。

### 6.1 運用モード（`run_mode`）

| 環境変数名 | 型 | 既定値 | 用途 | 機密区分 | 変更時の影響 |
|---|---|---|---|---|---|
| `PLAYBACK_OBSERVATION_ENABLED` | bool | `false` | 再生観測のバックグラウンドループを有効にする。TAN_tension と Spotify を周期的に取得し、被験者の生体データ（Fusion サンプル）を保存する | 一般 | true にするとオーナーリース（4.5）を取得し、取得できたプロセスで観測ループ（介入ループが有効ならそれも）を起動する。生体データの収集が始まる。エディタ：注意 |
| `OBSERVATION_FORWARD_ENABLED` | bool | `false` | 観測結果を TAN_recommender へ送信する（Phase 2） | 一般 | true にすると観測ループ内で送信処理が動き、外部への送信が発生する。エディタ：前提 `PLAYBACK_OBSERVATION_ENABLED` |
| `INTERVENTION_LOOP_ENABLED` | bool | `false` | 継続介入ループを有効にする（Phase A：評価と記録のみ） | 一般 | 再生観測が無効のままだと起動時に警告ログを出し、ループは動かない。エディタ：前提 `PLAYBACK_OBSERVATION_ENABLED` |
| `INTERVENTION_EXECUTE_ENABLED` | bool | `false` | 介入ループの判断を実際の再生指示として実行する（Phase B） | 一般 | true にすると運転者のプレーヤーの曲が実際に切り替わる。`INTERVENTION_LOOP_ENABLED=false` のまま true にすると起動時エラー。エディタ：高リスク、前提 `INTERVENTION_LOOP_ENABLED` |
| `INTERVENTION_RERECOMMEND_ENABLED` | bool | `false` | 曲の切替時に推薦サービスへ新しい候補を問い合わせる（Phase C） | 一般 | true にすると切替のたびに TAN_recommender への問合せが発生する。実行モードでなければ効果はない。エディタ：前提 `INTERVENTION_EXECUTE_ENABLED` |

### 6.2 基本サービス（`base`）

| 環境変数名 | 型 | 既定値 | 用途 | 機密区分 | 変更時の影響 |
|---|---|---|---|---|---|
| `APP_NAME` | str | `EOS Music PoC API` | FastAPI アプリケーションのタイトル（OpenAPI 文書に表示） | 一般 | 表示名のみが変わる。エディタ：非表示（internal） |
| `APP_ENV` | str | `local` | 実行環境名 | 一般 | 参照箇所なし。動作は変わらない |
| `API_PREFIX` | str | `/poc/music` | 全 API ルーターのパスの接頭辞 | 一般 | すべてのエンドポイントの URL が変わる。呼出し側（TAN_tension bridge、画面、テスト用ページ）の設定も合わせる必要がある |
| `DATABASE_URL` | str | `postgresql+asyncpg://postgres:****@localhost:5432/eos_music`（パスワード部分は本書では伏せる） | PostgreSQL の接続文字列（asyncpg 形式）。アプリケーションと Alembic マイグレーション（`migrations/env.py`）の両方が使う | 機密 | 接続先 DB が変わる。マイグレーションの適用先も変わる。ユーザー名・パスワードを含むため取扱いに注意する |
| `REDIS_URL` | str | `redis://localhost:6379/0` | Redis の接続先 | 注意 | この設定を読み取るコードがないため（`app/infra/cache.py` は削除済み）、現行では動作に影響しない。パスワードを含める場合は機密として扱う |

### 6.3 Spotify（`spotify`）

| 環境変数名 | 型 | 既定値 | 用途 | 機密区分 | 変更時の影響 |
|---|---|---|---|---|---|
| `SPOTIFY_BASE_URL` | str | `https://api.spotify.com/v1` | Spotify Web API のベース URL（`adapters/spotify_client.py` が楽曲検索、再生状態の取得、再生・一時停止の指示に使う） | 注意 | Spotify API の呼出し先が変わる |
| `SPOTIFY_ACCOUNTS_BASE_URL` | str | `https://accounts.spotify.com` | Spotify アカウント API のベース URL | 注意 | 参照箇所なし。動作は変わらない |
| `SPOTIFY_TOKEN` | str \| None | なし（`None`） | 固定の Spotify アクセストークン。設定されている場合、Spotify API 呼出しとプレーヤー用トークンに使う | 機密 | 設定すると、運転者ごとのログインによらずこのトークンで Spotify にアクセスする。エディタ：機密（値を表示しない） |
| `SPOTIFY_CLIENT_ID` | str \| None | なし（`None`） | Spotify アプリケーションのクライアント ID | 注意 | 参照箇所なし。OAuth は TAN_recommender 側で行う |
| `SPOTIFY_CLIENT_SECRET` | str \| None | なし（`None`） | Spotify アプリケーションのクライアントシークレット | 機密 | 参照箇所なし。エディタ：機密（値を表示しない） |
| `SPOTIFY_DEFAULT_DRIVER_ID` | str | `driver_001` | `driver_id` を指定しない API 呼出し、再生観測ループ、介入状態の参照で使う運転者 ID | 注意 | 観測・介入の対象となる運転者が変わる。driver context ファイルの `driver_id` と一致させる必要がある（4.7 のデプロイ前チェックで確認） |
| `SPOTIFY_SCOPE` | str | 下記の注を参照 | Spotify ログイン時に要求する OAuth スコープ（`/player/login` が TAN_recommender のログイン URL に付与する） | 一般 | 要求する権限が変わる。変更後は再ログインが必要になる |

注：`SPOTIFY_SCOPE` の既定値は `streaming user-read-email user-read-private user-read-playback-state user-modify-playback-state user-read-recently-played user-library-read playlist-read-private playlist-read-collaborative user-top-read` である。

### 6.4 推薦とフィードバック（`recommender`）

| 環境変数名 | 型 | 既定値 | 用途 | 機密区分 | 変更時の影響 |
|---|---|---|---|---|---|
| `LLM_BASE_URL` | str \| None | なし（`None`） | LLM サービスのベース URL | 注意 | 参照箇所なし。動作は変わらない |
| `RECOMMENDER_STORE_MODE` | str | `memory_db_fallback` | 推薦ストアのモード | 一般 | 参照箇所なし。動作は変わらない |
| `RECOMMENDER_BASE_URL` | str | `http://127.0.0.1:18090` | TAN_recommender のベース URL。推薦判定、フィードバック送信、Spotify ログイン・プレーヤー用トークンの取得、観測結果の送信に使う | 注意 | 推薦・Spotify 認証の連携先が変わる |
| `RECOMMENDER_TIMEOUT_MS` | int | `3000` | TAN_recommender 呼出しのタイムアウト（ミリ秒） | 一般 | 短くすると推薦やトークン取得が失敗しやすくなり、長くすると障害時の応答が遅くなる |
| `AUTO_OBSERVATION_ENABLED` | bool | `false` | テスト用プレーヤー画面（`player_test.html`）が 30 秒／120 秒の再生観測を自動で送信するかどうか。`/player/config` で画面に渡す | 一般 | 画面の動作のみが変わる。介入ループとは無関係 |

### 6.5 再生観測（`observation`）

| 環境変数名 | 型 | 既定値 | 用途 | 機密区分 | 変更時の影響 |
|---|---|---|---|---|---|
| `OBSERVATION_POLL_INTERVAL_SEC` | float | `5.0` | 観測ループのポーリング間隔（秒） | 一般 | 短くすると TAN_tension・Spotify への呼出し回数と保存サンプル数が増える |
| `OBSERVATION_PRE_ROLL_SEC` | float | `60.0` | 再生開始前のサンプルを保持するリングバッファの長さ（秒）。再生開始後にベースラインを遡って求めるために使う | 一般 | ベースラインに使える過去データの範囲が変わる |
| `OBSERVATION_BASELINE_WINDOW_SEC` | float | `30.0` | ベースライン窓の長さ（秒）。推薦判定時のベースライン取得にも使う | 一般 | 効果スコアの基準値が変わる |
| `OBSERVATION_EFFECT_START_SEC` | float | `60.0` | 再生開始から効果窓が始まるまでの時間（秒）。介入の評価窓の起点にも使う | 一般 | 効果判定と介入評価の両方に影響する。6.9 の規則 1 を満たす必要がある |
| `OBSERVATION_MIN_BASELINE_SAMPLES` | int | `3` | ベースラインに必要な最小サンプル数 | 一般 | 大きくすると採点不能になる再生が増える |
| `OBSERVATION_MIN_EFFECT_SAMPLES` | int | `3` | 効果窓に必要な最小サンプル数 | 一般 | 同上 |
| `OBSERVATION_MIN_COVERAGE_RATIO` | float | `0.6` | 採点に必要な最小カバレッジ率 | 一般 | 同上 |
| `OBSERVATION_EARLY_SKIP_SEC` | float | `30.0` | この秒数以内のスキップを早期スキップと判定する | 一般 | 再生結果の分類が変わる |
| `OBSERVATION_LATE_SKIP_COMPLETION` | float | `0.5` | 後半スキップと判定する再生割合 | 一般 | 再生結果の分類が変わる |
| `OBSERVATION_PAUSE_GRACE_SEC` | float | `20.0` | 一時停止を許容する猶予（秒） | 一般 | 再生セッションの終了判定が変わる |
| `OBSERVATION_LOST_GRACE_SEC` | float | `30.0` | 再生情報を取得できない状態を許容する猶予（秒） | 一般 | 同上 |
| `OBSERVATION_COMPLETION_GRACE_MS` | int | `10000` | 再生完了とみなす猶予（ミリ秒）。クロスフェード等による自然な曲送りをスキップと誤判定しないため | 一般 | 再生完了／スキップの判定が変わる |
| `OBSERVATION_GRADE_THRESHOLD` | float | `0.5` | 効果の評価（等級付け）のしきい値 | 一般 | 推薦モデルへ渡す効果の評価が変わる |
| `OBSERVATION_TARGET_LEVEL_CALM_DOWN` | float | `2.0` | `calm_down` の目標 Fusion レベル（効果スコア `oriented_gain` が使う単一の目標点） | 一般 | 効果スコアが変わる。介入の目標帯（6.7）とは別の値。エディタ：業務確認待ち |
| `OBSERVATION_TARGET_LEVEL_REFRESH_UP` | float | `3.0` | `refresh_up` の目標 Fusion レベル（同上） | 一般 | 同上 |
| `OBSERVATION_TENSION_BASE_URL` | str | `http://127.0.0.1:18081` | 観測ループが参照する TAN_tension の URL | 注意 | 生体データの取得元が変わる。通常は `TENSION_API_BASE_URL` と同じ値にする（異なるとエディタが警告） |
| `OBSERVATION_TENSION_TIMEOUT_MS` | int | `2000` | 観測ループの TAN_tension 呼出しのタイムアウト（ミリ秒） | 一般 | 取得失敗の発生しやすさが変わる |
| `OBSERVATION_TENSION_MAX_AGE_SEC` | float | `15.0` | 受け入れる TAN_tension スナップショットの最大経過時間（秒） | 一般 | 古いデータの扱いが変わる |
| `OBSERVATION_RECOMMENDATION_LOOKUP_WINDOW_MIN` | int | `120` | 再生された曲を推薦結果と照合する際に遡る時間（分） | 一般 | 推薦由来とみなす再生の範囲が変わる |
| `OBSERVATION_INCLUDE_UNRECOMMENDED` | bool | `false` | 推薦に対応しない曲の再生も観測するかどうか | 一般 | true にすると、運転者が自分で選んだ曲についても生体データを保存する。エディタ：高リスク |
| `OBSERVATION_SAMPLE_RETENTION_DAYS` | int | `90` | 生体サンプルの保存日数 | 一般 | 生体データの保持期間が変わる。研究のデータポリシーに従って設定する |

### 6.6 結果の送信（`forward`）

| 環境変数名 | 型 | 既定値 | 用途 | 機密区分 | 変更時の影響 |
|---|---|---|---|---|---|
| `OBSERVATION_FORWARD_INTERVAL_SEC` | float | `60.0` | 観測結果を TAN_recommender へ送信する間隔（秒） | 一般 | 送信頻度が変わる |
| `OBSERVATION_FORWARD_BATCH_SIZE` | int | `20` | 1 回に送信する件数 | 一般 | 1 回あたりの送信量が変わる |
| `OBSERVATION_FORWARD_MAX_ATTEMPTS` | int | `5` | 1 件あたりの最大送信試行回数。超えた行は送信を諦める。観測状態 API の未送信件数の集計にも使う | 一般 | 送信を諦めるまでの回数が変わる |

### 6.7 継続介入（`intervention`）

| 環境変数名 | 型 | 既定値 | 用途 | 機密区分 | 変更時の影響 |
|---|---|---|---|---|---|
| `INTERVENTION_EVALUATION_FIRST_SEC` | float | `90.0` | 再生開始から最初の評価までの時間（秒） | 一般 | 6.9 の規則 1、6 を満たす必要がある |
| `INTERVENTION_EVALUATION_INTERVAL_SEC` | float | `30.0` | 評価の間隔（秒） | 一般 | 0 以下は起動時エラー |
| `INTERVENTION_EVALUATION_WINDOW_SEC` | float | `30.0` | 評価窓の長さ（秒） | 一般 | 0 以下は起動時エラー。6.9 の規則 1 に関係する |
| `INTERVENTION_TARGET_HOLD_SEC` | float | `30.0` | 目標帯に入った状態をこの時間維持すると達成とみなす（秒） | 一般 | 達成判定が変わる |
| `INTERVENTION_MIN_VALID_SAMPLES` | int | `3` | 評価に必要な最小有効サンプル数 | 一般 | 1 未満は起動時エラー |
| `INTERVENTION_MIN_COVERAGE_RATIO` | float | `0.6` | 評価に必要な最小カバレッジ率 | 一般 | 評価不能（`unknown`）の発生しやすさが変わる |
| `INTERVENTION_PROGRESS_THRESHOLD` | float | `0.5` | 改善・悪化と判定する進捗のしきい値 | 一般 | 切替判断の感度が変わる |
| `INTERVENTION_CONFIRM_EVALUATIONS` | int | `2` | 切替に必要な、同じ傾向の連続評価回数 | 一般 | 1 未満は起動時エラー。小さくするとノイズで切り替わりやすくなる |
| `INTERVENTION_MIN_SWITCH_INTERVAL_SEC` | float | `60.0` | 停滞による切替の最小間隔（秒） | 一般 | 切替頻度の上限が変わる |
| `INTERVENTION_MAX_CONSECUTIVE_UNKNOWN` | int | `4` | 連続して評価不能を許す回数。超えると一時停止する | 一般 | 1 未満は起動時エラー |
| `INTERVENTION_MAX_VERIFY_REBOUNDS` | int | `2` | 検証中に目標帯から外れることを許す回数 | 一般 | 0 未満は起動時エラー |
| `INTERVENTION_SUSPEND_MAX_SEC` | float | `180.0` | 一時停止状態の最大時間（秒） | 一般 | 0 以下は起動時エラー |
| `INTERVENTION_MAX_ATTEMPTS` | int | `3` | 1 回の介入で試す曲数の上限 | 一般 | 1 未満は起動時エラー。上限到達で引継ぎ（`handoff`）となる |
| `INTERVENTION_MAX_DURATION_SEC` | float | `900.0` | 1 回の介入の最大時間（秒） | 一般 | 0 以下、または `INTERVENTION_EVALUATION_FIRST_SEC` 未満は起動時エラー |
| `INTERVENTION_OBSERVE_TAKEOVER` | bool | `false` | 運転者が手動で選んだ曲へ介入の観測を引き継ぐかどうか（設計判断 D8） | 一般 | true にすると手動選曲時の生体データを保存することになる。false の間、手動再生は介入を取り消す。エディタ：ロック（プライバシーレビュー完了まで）、高リスク |
| `INTERVENTION_TARGET_RULE_VERSION` | str | `band-v1` | 目標ルールのバージョン。各介入セッションに記録して固定する | 一般 | 目標帯を変更した場合は上げる必要がある（変えないとエディタが警告） |
| `INTERVENTION_CALM_DOWN_LOW` | float | `1.0` | `calm_down` の目標帯の下限（達成判定用） | 一般 | 切替・達成の判断が変わる。下限＞上限は起動時エラー。エディタ：業務確認待ち |
| `INTERVENTION_CALM_DOWN_HIGH` | float | `2.0` | `calm_down` の目標帯の上限 | 一般 | 同上 |
| `INTERVENTION_REFRESH_UP_LOW` | float | `2.5` | `refresh_up` の目標帯の下限 | 一般 | 同上 |
| `INTERVENTION_REFRESH_UP_HIGH` | float | `3.5` | `refresh_up` の目標帯の上限 | 一般 | 同上 |
| `INTERVENTION_RERECOMMEND_TIMEOUT_MS` | int | `10000` | 再推薦全体のタイムアウト（ミリ秒）。超過時は既存キューで切替を続ける | 一般 | 大きくすると切替が遅れる |
| `INTERVENTION_RERECOMMEND_LIMIT` | int | `3` | 1 回の再推薦で要求する候補数 | 一般 | TAN_recommender への要求件数が変わる |

### 6.8 実行時 / lease（`runtime`）

| 環境変数名 | 型 | 既定値 | 用途 | 機密区分 | 変更時の影響 |
|---|---|---|---|---|---|
| `LOOP_OWNER_LEASE_TTL_SEC` | float | `60.0` | バックグラウンドループのオーナーリースの有効期間（秒） | 一般 | 短くすると待機プロセスへの切替が早まるが、DB の一時的な遅延でリースを失いやすくなる。ハートビート間隔の 3 倍未満は起動時エラー |
| `LOOP_OWNER_LEASE_HEARTBEAT_SEC` | float | `10.0` | リースの更新間隔（秒）。待機プロセスの取得再試行間隔も兼ねる | 一般 | 0 以下は起動時エラー |

### 6.9 設定値の整合性チェック

`Settings` のモデル検証（`_check_intervention_invariants`）は、各ループの有効・無効にかかわらず起動時に次の規則を検査し、違反があれば例外により起動を中止する。

| No. | 規則 | 既定値での値 |
|---|---|---|
| 1 | `INTERVENTION_EVALUATION_FIRST_SEC` − `INTERVENTION_EVALUATION_WINDOW_SEC` ≥ `OBSERVATION_EFFECT_START_SEC`（最初の評価窓が効果窓の内側に収まること） | 90 − 30 = 60 ≥ 60 |
| 2 | `INTERVENTION_CALM_DOWN_LOW` ≤ `INTERVENTION_CALM_DOWN_HIGH`、`INTERVENTION_REFRESH_UP_LOW` ≤ `INTERVENTION_REFRESH_UP_HIGH` | 1.0 ≤ 2.0、2.5 ≤ 3.5 |
| 3 | `INTERVENTION_MIN_VALID_SAMPLES`、`INTERVENTION_CONFIRM_EVALUATIONS`、`INTERVENTION_MAX_CONSECUTIVE_UNKNOWN`、`INTERVENTION_MAX_ATTEMPTS` がいずれも 1 以上 | 3、2、4、3 |
| 4 | `INTERVENTION_MAX_VERIFY_REBOUNDS` ≥ 0 | 2 |
| 5 | `INTERVENTION_EVALUATION_INTERVAL_SEC`、`INTERVENTION_EVALUATION_WINDOW_SEC`、`INTERVENTION_MAX_DURATION_SEC`、`INTERVENTION_SUSPEND_MAX_SEC` がいずれも 0 より大きい | 30、30、900、180 |
| 6 | `INTERVENTION_EVALUATION_FIRST_SEC` ≤ `INTERVENTION_MAX_DURATION_SEC` | 90 ≤ 900 |
| 7 | `INTERVENTION_EXECUTE_ENABLED=true` の場合は `INTERVENTION_LOOP_ENABLED=true` であること | 両方 false |
| 8 | `LOOP_OWNER_LEASE_HEARTBEAT_SEC` > 0 | 10 |
| 9 | `LOOP_OWNER_LEASE_TTL_SEC` ≥ 3 × `LOOP_OWNER_LEASE_HEARTBEAT_SEC` | 60 ≥ 30 |

上記以外に、`Settings` の項目には型以外の値の範囲制約はない。

次の組合せは起動時には拒否されない。設定エディタ（4.7 の `validation.py`）が警告として表示する。

| 組合せ | 実行時の挙動 |
|---|---|
| `INTERVENTION_LOOP_ENABLED=true` かつ `PLAYBACK_OBSERVATION_ENABLED=false` | 起動時に警告ログを出し、介入ループは動かない |
| `INTERVENTION_RERECOMMEND_ENABLED=true` かつ `INTERVENTION_EXECUTE_ENABLED=false` | 再推薦は行われない（実行モードでのみ組み込まれる） |
| `OBSERVATION_FORWARD_ENABLED=true` かつ `PLAYBACK_OBSERVATION_ENABLED=false` | 観測結果が生成されないため、送信するものがない |
| `INTERVENTION_OBSERVE_TAKEOVER=true` | そのまま有効になる。エディタではロック項目のため変更できず、`.env` を直接編集した場合にのみ生じる |
| 目標帯（`INTERVENTION_*_LOW/HIGH`）を変更し、`INTERVENTION_TARGET_RULE_VERSION` を変更していない | 変更前後のセッションが同じルールバージョンとして記録される |
| `OBSERVATION_TENSION_BASE_URL` と `TENSION_API_BASE_URL` が異なる | 再生観測と bridge が別々の TAN_tension を参照する |

### 6.10 `.env.example` との対応

| 確認項目 | 結果 |
|---|---|
| `Settings` にあり `.env.example` にないキー | なし（70 項目すべてを記載している） |
| `.env.example` にあり `Settings` にないキー | 10 項目。いずれも `TensionBridgeSettings`（`app/integrations/tension_config.py`）が同じ `.env` から読み込む項目である（下表） |
| 重複キー | なし |
| 既定値との差異 | `.env.example` の値はコード上の既定値と一致する。ただし `LLM_BASE_URL`、`SPOTIFY_TOKEN`、`SPOTIFY_CLIENT_ID`、`SPOTIFY_CLIENT_SECRET` は `.env.example` では空文字で記載されており、読み込むと `None` ではなく空文字になる（参照側は空文字を未設定と同じに扱う） |
| 廃止キー | `SPOTIFY_REDIRECT_URI` は現在どの設定クラスも読まない（Spotify OAuth は TAN_recommender 側で行う）。`.env.example` には記載されていない |

`.env.example` に記載され、`TensionBridgeSettings` が定義する項目（詳細は 4.9 を参照）：

| 環境変数名 | 型 | 既定値 | 機密区分 |
|---|---|---|---|
| `TENSION_BRIDGE_ENABLED` | bool | `false` | 一般 |
| `TENSION_API_BASE_URL` | URL | `http://127.0.0.1:18081` | 注意 |
| `TENSION_API_TIMEOUT_MS` | int（1〜60,000） | `2000` | 一般 |
| `TENSION_POLL_INTERVAL_SEC` | float（0.1〜3,600） | `5` | 一般 |
| `TENSION_MAX_ACCEPTABLE_AGE_SEC` | float（1〜3,600） | `15` | 一般 |
| `TENSION_BRIDGE_DRY_RUN` | bool | `true` | 一般 |
| `MUSIC_BACKEND_BASE_URL` | URL | `http://127.0.0.1:18080` | 注意 |
| `MUSIC_BACKEND_TIMEOUT_MS` | int（1〜60,000） | `5000` | 一般 |
| `TENSION_DECISION_COOLDOWN_SEC` | int（0〜86,400） | `60` | 一般 |
| `TENSION_DRIVER_CONTEXT_FILE` | パス | `config/tension_driver_context.json` | 一般 |

---

## 第 7 章　データの取扱い

本章では、バックエンドが取り扱うデータのうち、個人を識別し得る情報、生体由来データ、端末識別子、認証情報について、受取り元、保存先、送信先、ログへの出力を示す。テーブルの列定義は DB 定義書（`docs/specifications/database_schema_jp.md`）を参照する。

### 7.1 取り扱うデータの種類

| データ | 区分 | 受取り元 | 送信先 |
|---|---|---|---|
| 運転者 ID（`driver_id`） | 個人を識別し得る情報 | `POST /decision` 等の要求、設定 `SPOTIFY_DEFAULT_DRIVER_ID`（既定 `driver_001`）、ブリッジの設定ファイル | TAN_recommender（推薦要求、フィードバック、効果データ、Spotify トークン取得時のクエリ） |
| 年齢帯（`age_band`） | 個人に関する情報 | `POST /decision` の `user_profile` | TAN_recommender |
| 音楽の嗜好（好きなジャンル、苦手なジャンル、よく聴くアーティスト） | 個人に関する情報 | `POST /decision` の `user_profile` | TAN_recommender |
| 生体由来の状態値（ストレス・疲労・感情のスコア、心拍数） | 生体由来データ | `POST /decision` の `current_state` | TAN_recommender |
| 状態の変化量（心拍数・ストレス・感情の変化） | 生体由来データ | `POST /observation/ingest` | TAN_recommender |
| 緊張度サンプル（Fusion レベル、AU レベル、RRI レベル、RRI 値、計測状態） | 生体由来データ | TAN_tension（再生観測ループが 5 秒ごとに取得） | なし（統計値のみ送信） |
| 緊張度の統計値（ベースライン平均、効果窓平均、目標帯との距離、効果スコア） | 生体由来データから算出した値 | 再生観測・継続介入の処理 | TAN_recommender（効果データ、再推薦要求の介入文脈） |
| 運転状況（道路種別、速度、交通量、連続運転時間、天候、車室モード、現地時刻） | 運転に関する情報 | `POST /decision` の `driving_context` | TAN_recommender |
| 再生履歴（楽曲 ID、前の曲、再生時間、終了理由、スキップ位置） | 利用履歴 | Spotify の再生状態、要求 | TAN_recommender（効果データ、フィードバック） |
| 再生デバイス ID（Spotify の `device.id`） | 端末識別子 | Spotify `GET /me/player`、`POST /playback/execute` | Spotify（再生指示のクエリ） |
| TAN_tension のセッション ID とシーケンス番号 | 計測の識別子 | TAN_tension | なし（DB に保存し、`context_id` にも組み込まれる） |
| サーバーのホスト名とプロセス ID | 運用情報 | オーナーリース | なし |
| Spotify アクセストークン | 認証情報 | TAN_recommender（`GET /v1/spotify/player-token`）、設定 `SPOTIFY_TOKEN` | Spotify（`Authorization` ヘッダー）、ブラウザ（`GET /player/token` の応答） |
| DB 接続情報（`DATABASE_URL`） | 認証情報 | `.env` | PostgreSQL |

Spotify のユーザープロフィール（`GET /me`）は呼び出していないため、Spotify アカウントのメールアドレスや氏名をバックエンドが取得することはない。

### 7.2 保存先と保存項目

#### (1) データベース

| テーブル | 運転者 ID | 保存される主なデータ | 削除・保持期間 |
|---|---|---|---|
| `music_recommendation_snapshot`／`_item` | あり | 推薦結果（`response_json`、`trace_json`）、楽曲 ID・曲名・アーティスト、`context_id` | 削除処理なし |
| `music_feedback_event` | あり（対応する推薦がない場合は `unknown`） | 操作種別、楽曲 ID、状態の変化量（`delta_json`） | 削除処理なし |
| `music_playback_session` | あり | 再生セッション（楽曲 ID、前の曲、再生位置、終了理由）、TAN_tension のセッション ID | 削除処理なし |
| `music_playback_tension_sample` | なし（セッション経由で紐付く） | 緊張度サンプルの生値（Fusion・AU・RRI のレベル、RRI 値） | `OBSERVATION_SAMPLE_RETENTION_DAYS`（既定 90 日）を超えた行を、再生観測サービスの起動時にのみ削除する |
| `music_playback_outcome` | あり | 緊張度の統計値、効果スコア、評価、送信状態、送信エラー（500 文字まで） | 削除処理なし |
| `music_intervention_session` | あり | 介入の状態、緊張度の統計値、最後の再生デバイス ID（`last_device_id`）、トリガー時の推薦要求全体（`metadata_json`。運転者 ID、生体由来の状態値、嗜好、運転状況を含む） | 削除処理なし |
| `music_intervention_candidate` | なし | 介入の候補楽曲 ID | 削除処理なし |
| `music_intervention_transition` | なし | 判断の監査記録（評価値、距離、評価窓の詳細 `fusion_window_json`） | 削除処理なし |
| `music_loop_owner_lease` | なし | ホスト名、プロセス ID | 行の更新のみ |

緊張度サンプルの生値以外のデータには、削除や保持期間の仕組みがない。

#### (2) ファイル

| ファイル | 作成元 | 内容 | 備考 |
|---|---|---|---|
| `backend/.env` | 設定エディタ、または手作業 | 全設定値（Spotify トークン、DB 接続情報を含む） | Git の管理対象外 |
| `backend/.env.bak/<日時>.env` | 設定エディタ（保存のたびに作成） | 保存前の `.env` 全体の写し。**機密値を平文で含む** | 最新 20 件を保持する。ファイルのアクセス権は設定しない。Git の管理対象外 |
| `backend/.env.bak/audit.jsonl` | 設定エディタ | 変更履歴。機密値は `********`、URL 中のパスワードは `***` に置き換える | 変更者は記録しない。`SPOTIFY_DEFAULT_DRIVER_ID` の変更はマスクせずに記録する |
| `backend/phase0_reports/` | `tools/fusion_coverage_probe.py` | 緊張度サンプル（Fusion レベル、有効性、データの経過時間）と集計 | 運転者 ID は記録しない。Git の管理対象外 |
| `backend/config/tension_driver_context.json` | 運用者が作成 | 運転者 ID、年齢帯、嗜好、代替の状態値 | ブリッジと設定エディタが読み込むのみ |

#### (3) プロセスのメモリ

| データ | 内容 |
|---|---|
| 最新の推薦結果（`latest_decision_store`） | プロセス全体で 1 件だけ保持する。運転者ごとには分けていない |
| 冪等キー | `context_id:action:track_id` を 120 秒間保持する |
| Spotify アクセストークン | 要求のたびに取得し、その処理の間だけ保持する。キャッシュしない |
| 再生デバイス ID | 継続介入ループが最後に観測した値を保持する |

### 7.3 ログ出力

ログは `app/infra/logging.py` が設定し、INFO 以上を標準エラー出力に書き出す。ファイルへの出力、ローテーション、マスキングの仕組みはない。保存と保持期間は、プロセスを起動する側（サービス管理の仕組み等）で決める必要がある。

| 出力元 | レベル | 出力される主な項目 |
|---|---|---|
| httpx（外部への HTTP 要求） | INFO | 要求のメソッド、URL（クエリを含む）、ステータス。このため、運転者 ID（Spotify トークン取得時、介入状態の照会時）、再生デバイス ID（再生指示時）、楽曲検索の語句（曲名・アーティスト）が URL の一部としてログに出る。ヘッダーは出力しないため、アクセストークンは出ない |
| 再生観測（`playback_observation/service.py`）、フィードバック（`feedback_engine.py`） | INFO | 運転者 ID、楽曲 ID、効果の評価、緊張度の統計値 |
| 継続介入（`intervention/`） | INFO／WARNING | 介入 ID、試行回数、楽曲 ID、終了理由 |
| リポジトリ（`app/infra/repositories/`） | WARNING（失敗時のみ） | 運転者 ID、`context_id`、楽曲 ID、例外の文字列。SQLAlchemy の例外文字列には、既定でバインドパラメータの値が含まれ得る（`hide_parameters` は設定していない） |
| オーナーリース（`owner_lease.py`） | INFO／WARNING | オーナー ID（ホスト名、プロセス ID、乱数）、DB 例外の文字列 |
| ブリッジ（`tools/tension_bridge.py`） | INFO | Fusion レベル、換算したストレス値、TAN_tension のセッション ID とシーケンス番号 |

生体由来の状態値（心拍数、ストレス等のスコア）と状態の変化量は、ログに出力しない。

### 7.4 認証情報とアクセス制御

| 項目 | 内容 |
|---|---|
| API の認証 | 公開するすべてのエンドポイント（5.1）に、認証・認可の仕組みはない。CORS の設定もない。API サーバーは既定で 127.0.0.1 で待ち受ける |
| Spotify アクセストークンの取得 | TAN_recommender から要求のたびに取得する。取得できない場合は設定 `SPOTIFY_TOKEN` を使う。トークンの更新（リフレッシュ）はバックエンドでは行わない（TAN_recommender の役割） |
| Spotify アクセストークンの保存 | DB にもファイルにも保存しない |
| Spotify アクセストークンの外部への提供 | `GET /poc/music/player/token` は、ブラウザの検証画面（Spotify Web Playback SDK）で使うため、アクセストークンを応答本文で返す。この API にも認証はない |
| Spotify の権限範囲（scope） | 設定 `SPOTIFY_SCOPE` の既定値は `streaming user-read-email user-read-private user-read-playback-state user-modify-playback-state user-read-recently-played user-library-read playlist-read-private playlist-read-collaborative user-top-read`。ログイン時（`GET /player/login`）に TAN_recommender へ渡す。バックエンドが実際に呼び出すのは、再生状態の取得、再生・一時停止、楽曲検索のみである（4.8） |
| 使用していない認証設定 | `SPOTIFY_CLIENT_ID`、`SPOTIFY_CLIENT_SECRET`、`SPOTIFY_ACCOUNTS_BASE_URL` は設定項目として定義されているが、コードからは参照されない |
| DB 接続情報 | `DATABASE_URL` で指定する。コード上の既定値と `.env.example` には、ローカル開発用の既定の資格情報が含まれる。`alembic.ini` にも同じ値があるが、`migrations/env.py` は `DATABASE_URL` を使う |
| 設定エディタでの扱い | `SPOTIFY_TOKEN` と `SPOTIFY_CLIENT_SECRET` は入力欄を常に空で表示し、差分と監査記録ではマスクする。`DATABASE_URL` は入力欄に平文で表示する（差分と監査記録ではパスワード部分をマスクする）。設定エディタは 127.0.0.1 でのみ待ち受ける |
| `.env.example` | 実際の機密値は含まない（トークン等の欄は空） |

### 7.5 データの取扱いに関わる設定

| 設定 | 既定値 | 内容 |
|---|---|---|
| `OBSERVATION_SAMPLE_RETENTION_DAYS` | 90 | 緊張度サンプルの生値の保持日数 |
| `OBSERVATION_INCLUDE_UNRECOMMENDED` | false | true にすると、推薦していない曲（運転者が自分で選んだ曲）の再生も観測・記録する |
| `INTERVENTION_OBSERVE_TAKEOVER` | false | true にすると、介入中に運転者が自分で選んだ曲も観測を続ける。設定エディタでは変更を制限している |
| `OBSERVATION_FORWARD_ENABLED` | false | true にすると、効果データを TAN_recommender へ送信する |
| `SPOTIFY_DEFAULT_DRIVER_ID` | `driver_001` | 再生観測で用いる運転者 ID（再生観測は単一の運転者を前提とする） |

---

## 第 8 章　OSS・サードパーティ利用一覧

本章は、`backend/` が利用する OSS（Python パッケージ）と外部サービスを一覧化するものである。対象は、未使用コード整理後の作業ツリー（1.2 の版 1.1）の `backend/pyproject.toml` および `backend/uv.lock` であり、フロントエンド、`TAN_recommender`、`TAN_tension` などの他リポジトリ、ならびに PostgreSQL 等のサーバソフトウェア本体は対象外である（後者は Python クライアントライブラリ `asyncpg` のみを本章に含める）。版 1.0 からの差分は、直接依存 `redis` と、`redis` 経由でのみ導入されていた `async-timeout` の 2 パッケージの削除である。

ライセンス欄は SPDX ライセンス式で記載する。「根拠」欄は判定に用いた情報源を示し、記号の意味は次のとおりである。

| 記号 | 情報源 |
|:-:|---|
| E | `METADATA` の `License-Expression` 欄（SPDX 式がそのまま記載されているもの） |
| L | `METADATA` の `License` 欄（SPDX 識別子相当の短い記載） |
| C | `METADATA` の `Classifier: License :: ...`（単一の分類子から一意に定まるもの） |
| F | `dist-info` 同梱の LICENSE ファイル本文（メタデータが「BSD」等で版が特定できないもの） |
| — | 判定不能。ライセンス欄に「要確認」と原文を記載 |

「区分」は、各節の起点（8.1 は `[project].dependencies`、8.2 は `[project.optional-dependencies]` の `dev`／`mock-ui`）から見た直接依存／間接依存の別である。「導入元」は、当該パッケージを依存グラフ上で最短経路で導入する直接依存を代表 1 つ記載したものであり、複数の直接依存から導入されるパッケージもある。

### 8.1 実行時依存

`[project].dependencies` に記載された直接依存 9 件と、その推移的依存を合わせた **62 パッケージ**（直接依存 9、間接依存 53）である。件数は `uv export --frozen --no-emit-project`（extras なし）の出力件数と一致する。

このうち 2 パッケージ（`audioop-lts`、`uvloop`）は環境マーカーにより Windows／Python 3.12 の検証環境には導入されないため、`.venv` にメタデータがなく、ライセンスは「要確認」としている。マーカー付きのパッケージは表に含め、備考欄にマーカーを記載した。

**gradio の位置付けについて**：`gradio` は `[project].dependencies`（`gradio>=6.14.0`）と extras `mock-ui`（`gradio>=5.0.0`）の両方に記載されている。`backend/app/` 配下には `gradio` の import が存在せず、利用箇所は `backend/tools/mock_event_trigger_ui.py` と `backend/tools/settings_ui.py`（いずれも関数内での遅延 import）に限られる。すなわち、本番プロセス（`uvicorn app.main:app`）は `gradio` を使用しないが、主依存に含まれるため実行時依存として解決・導入される。なお、両ツールの起動スクリプト（`mock_event_trigger_ui.bat`、`settings_ui_start.bat`）は `uv run` を `--extra` 指定なしで実行している。下表の備考「gradio 経由のみ」は、`gradio` 以外の直接依存からは到達しないパッケージであり、`gradio` 自身を含め 32 件ある。

| No. | 名称 | バージョン（uv.lock） | ライセンス | 根拠 | 区分 | 導入元 | 備考 |
|---:|---|---|---|:-:|---|---|---|
| 1 | `alembic` | 1.18.4 | MIT | E | 直接依存 | （直接） | — |
| 2 | `annotated-doc` | 0.0.4 | MIT | E | 間接依存 | fastapi | — |
| 3 | `annotated-types` | 0.7.0 | MIT | C | 間接依存 | pydantic | — |
| 4 | `anyio` | 4.13.0 | MIT | E | 間接依存 | httpx | — |
| 5 | `asyncpg` | 0.31.0 | Apache-2.0 | E | 直接依存 | （直接） | — |
| 6 | `audioop-lts` | 0.2.2 | 要確認（メタデータなし） | — | 間接依存 | gradio | gradio 経由のみ。マーカー `python_full_version >= '3.13'`（Python 3.13 以降のみ）。当環境（Windows／Python 3.12）ではマーカー不一致のため .venv 未導入 |
| 7 | `brotli` | 1.2.0 | MIT | L | 間接依存 | gradio | gradio 経由のみ |
| 8 | `certifi` | 2026.4.22 | MPL-2.0 | L | 間接依存 | httpx | — |
| 9 | `click` | 8.3.3 | BSD-3-Clause | E | 間接依存 | uvicorn | — |
| 10 | `colorama` | 0.4.6 | BSD-3-Clause | F | 間接依存 | uvicorn | click／tqdm／uvicorn 経由。マーカー `sys_platform == 'win32'`（Windows のみ）。メタデータは「分類子 BSD License」のみ。LICENSE 本文で条項数を判定 |
| 11 | `fastapi` | 0.136.1 | MIT | E | 直接依存 | （直接） | — |
| 12 | `filelock` | 3.29.0 | MIT | E | 間接依存 | gradio | gradio 経由のみ |
| 13 | `fsspec` | 2026.4.0 | BSD-3-Clause | E | 間接依存 | gradio | gradio 経由のみ |
| 14 | `gradio` | 6.14.0 | Apache-2.0 | E | 直接依存 | （直接） | — |
| 15 | `gradio-client` | 2.5.0 | Apache-2.0 | E | 間接依存 | gradio | gradio 経由のみ。dist-info に LICENSE ファイル同梱なし |
| 16 | `greenlet` | 3.5.0 | MIT AND PSF-2.0 | E | 間接依存 | sqlalchemy | sqlalchemy 経由。`platform_machine` が x86_64／AMD64／aarch64／ppc64le／win32 等の場合のみ（マーカー全文は uv.lock 参照） |
| 17 | `groovy` | 0.1.2 | 要確認（MIT License） | — | 間接依存 | gradio | gradio 経由のみ。分類子は MIT、同梱 LICENSE 本文は Apache License 2.0 で不一致 |
| 18 | `h11` | 0.16.0 | MIT | L | 間接依存 | uvicorn | — |
| 19 | `hf-gradio` | 0.4.1 | MIT | E | 間接依存 | gradio | gradio 経由のみ |
| 20 | `hf-xet` | 1.4.3 | Apache-2.0 | E | 間接依存 | gradio | gradio 経由のみ。huggingface-hub 経由。`platform_machine` が x86_64／AMD64／aarch64／arm64 の場合のみ（マーカー全文は uv.lock 参照） |
| 21 | `httpcore` | 1.0.9 | BSD-3-Clause | E | 間接依存 | httpx | — |
| 22 | `httptools` | 0.7.1 | MIT | E | 間接依存 | uvicorn | — |
| 23 | `httpx` | 0.28.1 | BSD-3-Clause | L | 直接依存 | （直接） | — |
| 24 | `huggingface-hub` | 1.13.0 | Apache-2.0 | L | 間接依存 | gradio | gradio 経由のみ |
| 25 | `idna` | 3.13 | BSD-3-Clause | E | 間接依存 | httpx | — |
| 26 | `jinja2` | 3.1.6 | BSD-3-Clause | F | 間接依存 | gradio | gradio 経由のみ。メタデータは「分類子 BSD License」のみ。LICENSE 本文で条項数を判定 |
| 27 | `mako` | 1.3.12 | MIT | L | 間接依存 | alembic | — |
| 28 | `markdown-it-py` | 4.0.0 | MIT | C | 間接依存 | gradio | gradio 経由のみ |
| 29 | `markupsafe` | 3.0.3 | BSD-3-Clause | E | 間接依存 | gradio | — |
| 30 | `mdurl` | 0.1.2 | MIT | C | 間接依存 | gradio | gradio 経由のみ |
| 31 | `numpy` | 2.4.4 | BSD-3-Clause AND 0BSD AND MIT AND Zlib AND CC0-1.0 | E | 間接依存 | gradio | gradio 経由のみ |
| 32 | `orjson` | 3.11.8 | MPL-2.0 AND (Apache-2.0 OR MIT) | E | 間接依存 | gradio | gradio 経由のみ |
| 33 | `packaging` | 26.2 | Apache-2.0 OR BSD-2-Clause | E | 間接依存 | gradio | gradio 経由のみ |
| 34 | `pandas` | 3.0.2 | BSD-3-Clause | F | 間接依存 | gradio | gradio 経由のみ。License 欄にライセンス全文（BSD 3-Clause License）が記載されており、LICENSE 本文で確認 |
| 35 | `pillow` | 12.2.0 | MIT-CMU | E | 間接依存 | gradio | gradio 経由のみ |
| 36 | `pydantic` | 2.13.3 | MIT | E | 直接依存 | （直接） | — |
| 37 | `pydantic-core` | 2.46.3 | MIT | E | 間接依存 | pydantic | — |
| 38 | `pydantic-settings` | 2.14.0 | MIT | E | 直接依存 | （直接） | — |
| 39 | `pydub` | 0.25.1 | MIT | L | 間接依存 | gradio | gradio 経由のみ |
| 40 | `pygments` | 2.20.0 | BSD-2-Clause | E | 間接依存 | gradio | gradio 経由のみ |
| 41 | `python-dateutil` | 2.9.0.post0 | 要確認（Dual License） | — | 間接依存 | gradio | gradio 経由のみ。License 欄は「Dual License」、分類子は BSD と Apache の併記。LICENSE 本文は 2017 年 12 月以降の寄与を Apache-2.0／BSD-3-Clause の二重ライセンス、それ以前を BSD-3-Clause と記載 |
| 42 | `python-dotenv` | 1.2.2 | BSD-3-Clause | L | 間接依存 | pydantic-settings | — |
| 43 | `python-multipart` | 0.0.27 | Apache-2.0 | E | 間接依存 | gradio | gradio 経由のみ |
| 44 | `pytz` | 2026.2 | MIT | L | 間接依存 | gradio | gradio 経由のみ |
| 45 | `pyyaml` | 6.0.3 | MIT | L | 間接依存 | uvicorn | — |
| 46 | `rich` | 15.0.0 | MIT | L | 間接依存 | gradio | gradio 経由のみ |
| 47 | `safehttpx` | 0.1.7 | 要確認（MIT License） | — | 間接依存 | gradio | gradio 経由のみ。分類子は MIT、同梱 LICENSE 本文は Apache License 2.0 で不一致 |
| 48 | `semantic-version` | 2.10.0 | BSD-2-Clause | F | 間接依存 | gradio | gradio 経由のみ。メタデータは「BSD」のみ。LICENSE 本文で条項数を判定 |
| 49 | `shellingham` | 1.5.4 | ISC | L | 間接依存 | gradio | gradio 経由のみ |
| 50 | `six` | 1.17.0 | MIT | L | 間接依存 | gradio | gradio 経由のみ |
| 51 | `sqlalchemy` | 2.0.49 | MIT | L | 直接依存 | （直接） | — |
| 52 | `starlette` | 1.0.0 | BSD-3-Clause | E | 間接依存 | fastapi | — |
| 53 | `tomlkit` | 0.14.0 | MIT | L | 間接依存 | gradio | gradio 経由のみ |
| 54 | `tqdm` | 4.67.3 | MPL-2.0 AND MIT | L | 間接依存 | gradio | gradio 経由のみ |
| 55 | `typer` | 0.25.1 | MIT | E | 間接依存 | gradio | gradio 経由のみ |
| 56 | `typing-extensions` | 4.15.0 | PSF-2.0 | E | 間接依存 | alembic | — |
| 57 | `typing-inspection` | 0.4.2 | MIT | E | 間接依存 | fastapi | — |
| 58 | `tzdata` | 2026.2 | Apache-2.0 | L | 間接依存 | gradio | gradio 経由のみ。pandas 経由、マーカー `sys_platform == 'emscripten' or sys_platform == 'win32'` |
| 59 | `uvicorn` | 0.46.0 | BSD-3-Clause | E | 直接依存 | （直接） | — |
| 60 | `uvloop` | 0.22.1 | 要確認（メタデータなし） | — | 間接依存 | uvicorn | uvicorn[standard] 経由。マーカー `platform_python_implementation != 'PyPy' and sys_platform != 'cygwin' and sys_platform != 'win32'`（Windows では導入されない）。当環境（Windows／Python 3.12）ではマーカー不一致のため .venv 未導入 |
| 61 | `watchfiles` | 1.1.1 | MIT | L | 間接依存 | uvicorn | — |
| 62 | `websockets` | 16.0 | BSD-3-Clause | E | 間接依存 | uvicorn | — |

### 8.2 開発・検証ツール専用の依存

extras `dev`（`pytest`、`pytest-asyncio`、`jsonschema`、`ruff`）または `mock-ui`（`gradio`）からのみ到達し、8.1 に含まれないパッケージである。**10 パッケージ**（直接依存 4、間接依存 6）で、すべて `dev` 由来である。

- `mock-ui` extra の推移的閉包（51 パッケージ）は、`gradio` が主依存にも記載されているため、すべて 8.1 に含まれる。したがって `mock-ui` 固有の追加パッケージはない。
- `dev` extra の推移的閉包は 14 パッケージであり、うち 4 パッケージ（`colorama`、`packaging`、`pygments`、`typing-extensions`）は 8.1 と重複するため本表から除いた。
- 件数は `uv export --frozen --no-emit-project --extra dev` の出力件数 72 から 8.1 の 62 を差し引いた値と一致する。

| No. | 名称 | バージョン（uv.lock） | ライセンス | 根拠 | 区分 | 導入元 | 備考 |
|---:|---|---|---|:-:|---|---|---|
| 1 | `attrs` | 26.1.0 | MIT | E | 間接依存 | jsonschema | — |
| 2 | `iniconfig` | 2.3.0 | MIT | E | 間接依存 | pytest | — |
| 3 | `jsonschema` | 4.26.0 | MIT | E | 直接依存 | （直接） | — |
| 4 | `jsonschema-specifications` | 2025.9.1 | MIT | E | 間接依存 | jsonschema | — |
| 5 | `pluggy` | 1.6.0 | MIT | L | 間接依存 | pytest | — |
| 6 | `pytest` | 9.0.3 | MIT | E | 直接依存 | （直接） | — |
| 7 | `pytest-asyncio` | 1.3.0 | Apache-2.0 | E | 直接依存 | （直接） | — |
| 8 | `referencing` | 0.37.0 | MIT | E | 間接依存 | jsonschema | — |
| 9 | `rpds-py` | 2026.6.3 | MIT | E | 間接依存 | jsonschema | — |
| 10 | `ruff` | 0.15.12 | MIT | E | 直接依存 | （直接） | — |

### 8.3 ライセンス種別の集計

8.1 と 8.2 のパッケージをライセンス式ごとに集計した結果を次に示す。複数ライセンスの組合せ（`AND`／`OR`）は、式全体を 1 区分として数えている。

| ライセンス（SPDX 式） | 実行時依存（8.1） | 開発・検証専用（8.2） | 計 |
|---|---:|---:|---:|
| MIT | 26 | 9 | 35 |
| BSD-3-Clause | 13 | 0 | 13 |
| Apache-2.0 | 7 | 1 | 8 |
| BSD-2-Clause | 2 | 0 | 2 |
| Apache-2.0 OR BSD-2-Clause | 1 | 0 | 1 |
| BSD-3-Clause AND 0BSD AND MIT AND Zlib AND CC0-1.0 | 1 | 0 | 1 |
| ISC | 1 | 0 | 1 |
| MIT AND PSF-2.0 | 1 | 0 | 1 |
| MIT-CMU | 1 | 0 | 1 |
| MPL-2.0 | 1 | 0 | 1 |
| MPL-2.0 AND (Apache-2.0 OR MIT) | 1 | 0 | 1 |
| MPL-2.0 AND MIT | 1 | 0 | 1 |
| PSF-2.0 | 1 | 0 | 1 |
| 要確認 | 5 | 0 | 5 |
| **合計** | **62** | **10** | **72** |

#### (1) コピーレフト型ライセンスを含むパッケージ

パッケージ自体のライセンス（8.1／8.2 のライセンス欄）に GPL／LGPL／AGPL／MPL／EPL を含むものを抽出した結果、該当は次の 3 件であり、いずれも MPL-2.0（ファイル単位の弱いコピーレフト）である。GPL／LGPL／AGPL／EPL をパッケージ自体のライセンスとするものは、`.venv` に導入済みで本章の対象である 70 パッケージには存在しなかった（未導入の 2 パッケージは対象外）。

| パッケージ | バージョン | ライセンス式 | 位置付け | 備考 |
|---|---|---|---|---|
| `certifi` | 2026.4.22 | MPL-2.0 | 実行時（httpx 経由。gradio を除いても残る） | パッケージ全体が MPL-2.0（Mozilla 由来の CA 証明書バンドル）。 |
| `orjson` | 3.11.8 | MPL-2.0 AND (Apache-2.0 OR MIT) | 実行時（gradio 経由のみ） | ライセンス式上、MPL-2.0 が適用される部分と、Apache-2.0 または MIT を選択できる部分を含む。 |
| `tqdm` | 4.67.3 | MPL-2.0 AND MIT | 実行時（gradio 経由のみ） | ライセンス式上、MPL-2.0 が適用される部分と MIT が適用される部分を含む。 |

MPL-2.0 では一般に、対象ファイルを頒布する場合に当該ファイルのソースコード形式の入手方法を受領者に知らせること、MPL-2.0 の条文（またはその所在）を示すこと、対象ファイルを改変した場合は改変後の当該ファイルを MPL-2.0 で提供すること、が求められるとされる。義務の範囲はファイル単位であり、MPL-2.0 対象ファイルと組み合わせた他のファイルには及ばないとされる。本システムにおける具体的な扱い（頒布形態に該当するか否かを含む）は、法務・知財部門の確認により決定するものとする。

一方、バイナリ配布物（wheel）に同梱された第三者コンポーネントのライセンス文書には、次のとおり GPL 系ライセンスの記載がある。いずれも例外条項付き、または他のライセンスとの選択が可能な形で記載されているが、同梱範囲と適用条件は 8.3 (2) と同様に要確認とする。

| パッケージ | 記載箇所 | 記載内容 |
|---|---|---|
| `numpy` 2.4.4 | `dist-info/licenses/LICENSE.txt` | Windows 向けバイナリに同梱される `numpy.libs/libscipy_openblas*.dll` に GCC runtime library を含み、そのライセンスを `GPL-3.0-or-later WITH GCC-exception-3.1`（GCC ランタイムライブラリ例外付き）と記載 |
| `pillow` 12.2.0 | `dist-info/licenses/LICENSE` | 同梱ライブラリのライセンス文として、FreeType（FreeType License と GPL-2.0 の選択制）、XZ Utils（liblzma は 0BSD。同パッケージ内の一部ツール・スクリプトは LGPL-2.1+／GPL-2.0+ と記載）等を収録 |
| `pydantic-core` 2.46.3 | `dist-info/sboms/pydantic-core.cyclonedx.json` | SBOM 上の構成要素 `r-efi` 5.2.0 のライセンスを `MIT OR Apache-2.0 OR LGPL-2.1-or-later`（選択制）と記載 |

#### (2) 要確認パッケージ

ライセンスを自動判定できなかった、またはメタデータと同梱 LICENSE 本文に不一致があったパッケージは次の 5 件である。納品前に上流の配布物（PyPI の配布ファイルおよびリポジトリの LICENSE）で確認する必要がある。

| パッケージ | バージョン | メタデータ上の記載（原文） | 確認が必要な理由 |
|---|---|---|---|
| `audioop-lts` | 0.2.2 | メタデータなし | 当環境（Windows／Python 3.12）ではマーカー不一致のため .venv 未導入 |
| `groovy` | 0.1.2 | MIT License | 分類子は MIT、同梱 LICENSE 本文は Apache License 2.0 で不一致 |
| `python-dateutil` | 2.9.0.post0 | Dual License | License 欄は「Dual License」、分類子は BSD と Apache の併記。LICENSE 本文は 2017 年 12 月以降の寄与を Apache-2.0／BSD-3-Clause の二重ライセンス、それ以前を BSD-3-Clause と記載 |
| `safehttpx` | 0.1.7 | MIT License | 分類子は MIT、同梱 LICENSE 本文は Apache License 2.0 で不一致 |
| `uvloop` | 0.22.1 | メタデータなし | 当環境（Windows／Python 3.12）ではマーカー不一致のため .venv 未導入 |

#### (3) その他の留意事項

- Apache-2.0 のパッケージは、配布物に NOTICE ファイルが含まれる場合、再頒布時に NOTICE の内容を保持することが一般に求められる。`.venv` の `dist-info` 内で NOTICE ファイルを同梱するパッケージは確認されなかった。
- `gradio` は `gradio/_vendor/` に `aiofiles`（Apache-2.0、NOTICE あり）と `ffmpy`（MIT）を同梱しており、各ライセンス文は `gradio/_vendor/licenses/` にある。また `gradio/templates/frontend/` にはビルド済みの JavaScript 資産が含まれ、その構成ライブラリのライセンスは Python パッケージのメタデータには現れないため、`gradio` を納品物に含める場合は別途確認を要する。
- `gradio-client` は `License-Expression: Apache-2.0` を持つが、`dist-info` に LICENSE ファイルが同梱されていない。
- `numpy`（`BSD-3-Clause AND 0BSD AND MIT AND Zlib AND CC0-1.0`）、`greenlet`（`MIT AND PSF-2.0`）、`pillow`（`MIT-CMU`）、`typing-extensions`（`PSF-2.0`）はいずれも許諾型（パーミッシブ）であるが、著作権表示および許諾文の保持が一般に求められる。

### 8.4 外部サービス利用規約

#### (1) Spotify Web API（第三者サービス）

`backend/app/adapters/spotify_client.py` は、`httpx` を用いて Spotify Web API（設定 `SPOTIFY_BASE_URL`、既定値 `https://api.spotify.com/v1`）を直接呼び出す。呼び出すエンドポイントは次のとおりである。

| メソッド | パス | 用途 |
|---|---|---|
| GET | `/me/player` | 再生状態の取得 |
| GET | `/search` | 楽曲検索 |
| PUT | `/me/player/play` | 指定曲の再生開始（再生制御） |
| PUT | `/me/player/pause` | 一時停止（再生制御） |

- Spotify Web API の利用は、Spotify Developer Terms および Spotify Developer Policy に従う。納品時点で有効な版を確認する必要がある。
- 本 PoC は再生制御エンドポイント（`PUT /me/player/play`、`PUT /me/player/pause`）を使用する。Spotify の API リファレンス上、これらは Spotify Premium のユーザーアカウントでのみ利用可能とされており、本 PoC は運転者の Spotify アカウントが Premium であることを前提とする。
- アクセストークンは backend が直接取得するのではなく、`backend/app/adapters/recommender_spotify_token_client.py` が `TAN_recommender` の `/v1/spotify/player-token` から取得する。Spotify のユーザー認可（OAuth）は `TAN_recommender` 側が担当する。なお、設定 `SPOTIFY_ACCOUNTS_BASE_URL` は定義されているが、基準コミット時点で `backend/app/` 内に参照箇所はない（設定エディタの項目としてのみ存在する）。

#### (2) 同一プロジェクト内のサービス（第三者サービスではない）

次の 2 サービスは本プロジェクト内で開発する社内サービスであり、第三者サービスではない。各サービスの OSS 利用状況は、それぞれのリポジトリの文書で管理する。

| サービス | 接続設定（既定値） | backend から利用する機能 |
|---|---|---|
| TAN_recommender | `RECOMMENDER_BASE_URL`（`http://127.0.0.1:18090`） | 推薦決定（`/v1/recommendations/decide`）、フィードバック送信（`/v1/recommendations/feedback`）、Spotify プレーヤー用トークン取得（`/v1/spotify/player-token`） |
| TAN_tension | `OBSERVATION_TENSION_BASE_URL`（`http://127.0.0.1:18081`） | 読み取り専用スナップショットの取得（tension bridge および再生観測からのポーリング） |

### 8.5 本書作成時の確認方法

本章の一覧は、次の手順で作成した。ネットワークからの取得は行っていない。

| 項目 | 内容 |
|---|---|
| 基準コミット | `ccef674`（`ccef6741ebf415921e701365121ecffa3f238399`、main）。版 1.1 では、未使用コード整理のコミット `8887f32` の内容で件数を再確認した |
| 依存定義 | `backend/pyproject.toml`、`backend/uv.lock`（版 1.0 時点の最終変更コミットは `cef8607`、2026-07-26。版 1.1 では、コミット `8887f32` で `redis` を削除している） |
| ロックファイル形式 | `version = 1`、`revision = 3`（uv 0.9.1 で確認） |
| メタデータ取得環境 | `backend/.venv`（Windows 11 x64、CPython 3.12.11） |
| 作成日 | 2026-10-16（版 1.1 での再確認：2026-11-11） |

1. **依存グラフの算出**：`uv.lock` の各 `[[package]]` の `dependencies` と `optional-dependencies` をたどり、(a) `[project].dependencies`、(b) extras `dev`、(c) extras `mock-ui` を起点とする推移的閉包をそれぞれ求めた。`uvicorn[standard]` のように extras 付きで指定された依存は、その extras の依存も含めた。環境マーカーは評価せず、マーカー付きの依存も一覧に含めて備考に記載した。
2. **件数の照合**：`uv export --offline --frozen --no-hashes --no-emit-project` の出力が 62 件（extras なし）、`--extra dev` 付きで 72 件であり、手順 1 の結果と一致することを確認した。マーカー付きの行も同出力で一致を確認した。
3. **ライセンスの取得**：`backend/.venv/Lib/site-packages/*.dist-info/METADATA` の `License-Expression`、`License`、`Classifier: License :: ...` 欄、および `dist-info/licenses/` 等に同梱された LICENSE／COPYING ファイルを、スクリプト（`python -I` で実行）で読み取った。判定の優先順位は E → L → C → F（8 章冒頭の記号表）とし、情報源間に不一致があるもの、または判定できないものは「要確認」とした。あわせて、全 dist-info の LICENSE 類と SBOM を「GPL」で全文検索し、該当した `numpy`・`pillow`・`pydantic-core` の同梱コンポーネント記載を目視で確認した（8.3 (1)）。
4. **バージョンの照合**：版 1.0 の作成時、`.venv` に導入済みの 71 パッケージは、すべて当時の `uv.lock` のバージョンと一致した。このうち `redis` は版 1.1 で `uv.lock` から削除されたため、本章の対象は残る 70 パッケージである（版 1.1 では `.venv` の再同期とライセンスの再取得は行っておらず、70 パッケージの記載は版 1.0 の確認結果による）。`uv.lock` にあって `.venv` にないパッケージは、環境マーカーにより当環境に導入されない 2 件（`audioop-lts`、`uvloop`）のみである。
5. **gradio の利用箇所確認**：`backend/app/` と `backend/tools/` を `gradio` で全文検索し、import が `backend/tools/` の 2 ファイルに限られることを確認した。

再現する場合は、基準コミットを checkout し、`backend/` で `uv sync --frozen --all-extras` を実行したうえで、上記 1〜5 を行う。依存関係の木構造は `uv tree --frozen` でも確認できる。

**納品前の再確認**：本一覧は上記コミット時点のものである。納品物の基準コミットで `uv.lock` が変更されている場合は、本章を再作成する必要がある。また、8.3 (2) の要確認パッケージ、`gradio` の依存区分の扱い、および Spotify Developer Terms／Developer Policy の最新版について、納品前に改めて確認することを推奨する。

---

## 第 9 章　テストとの対応

バックエンドのテストは、すべてリポジトリ直下の `test/` に置かれている。`backend/` 配下にテストコードはない。

| 置き場所 | ファイル数 | テスト関数 | 実行ケース数 | 位置付け |
|---|---|---|---|---|
| リポジトリ直下の `test/` | 57（ほかに補助ファイル 5） | 827 | 1,043 | バックエンドを対象とする単体・結合・契約テスト一式。`conftest.py` が `backend/` を import パスに加え、`app.*` と `tools.*` を直接テストする |

「実行ケース数」は、パラメータ化による展開後の件数である。`test/` はリポジトリ直下にあるが、本書の対象であるバックエンドを検証するテストであるため、本章に含める。

### 9.1 旧 `backend/app/tests/` の統合

版 1.0 の時点で `backend/app/tests/` にあった 7 ファイル（テスト関数 22 件）は、未使用コードの整理に伴い、次のとおり `test/` に統合した。`backend/app/tests/` は現存しない。

| 旧ファイル（`backend/app/tests/`） | テスト数 | 扱い | `test/` での対応 |
|---|---|---|---|
| `test_decision_service_candidate_source.py` | 3 | 削除（重複） | `test_normalize_candidate_source.py`（6 件）が同じ関数を検証する |
| `test_feedback_engine.py` | 3 | 削除（重複） | `test_feedback_engine.py`（4 件）が同じ変換規則を検証する |
| `test_healthz.py` | 1 | 削除（重複） | `test_healthz.py`（1 件）が同じ内容を検証する |
| `test_migration_revisions.py` | 1 | 移設 | `test_migration_revisions.py`（マイグレーションの場所の指定のみ `backend/migrations` に変更） |
| `test_mock_event_trigger_ui.py` | 5 | 移設 | `test_mock_event_trigger_ui.py`（内容の変更なし） |
| `test_recommender_service_models.py` | 2 | 移設 | `test_recommender_service_models.py`（内容の変更なし） |
| `test_spotify_player.py` | 7 | 移設 | `test_spotify_player.py`（内容の変更なし。実行条件は 9.6 を参照） |

### 9.2 リポジトリ直下 `test/` のテスト

テスト数はテスト関数の件数である。

#### (1) 推薦判定・再生制御・観測取込

| テストファイル | 被検証モジュール | テスト数 | 検証内容 |
|---|---|---|---|
| `test_rule_engine.py` | `app/services/rule_engine.py` | 12 | 目標効果の判定（ストレス・不安・疲労・連続運転時間の閾値と境界、優先順位）、危険場面の 3 条件判定 |
| `test_normalize_candidate_source.py` | `app/services/decision_service.py` | 6 | 候補取得元タグの正規化 |
| `test_decision_service.py` | `app/services/decision_service.py`、`app/services/intervention/starter.py` | 19 | 推薦判定の組立て（ルールの適用、音楽戦略、自動再生の真理値表、縮退応答、トレース） |
| `test_decision_api.py` | `app/api/routes_decision.py`、`app/main.py` | 4 | `POST /poc/music/decision` の結合試験（推薦サービスは模擬）。検証エラー時の 400（`VALIDATION_ERROR`）を含む |
| `test_decision_latest_api.py` | `app/api/routes_decision.py`、`app/infra/latest_decision.py` | 6 | `GET /poc/music/decision/latest`（判定全体の返却、`context_id` 指定、未保存時の 404、空の `context_id` の 400）と、DB 優先・メモリ代替の検索順（リポジトリは模擬） |
| `test_feedback_engine.py` | `app/services/feedback_engine.py` | 4 | 操作種別からフィードバック種別への変換 |
| `test_feedback_engine_ingest.py` | `app/services/feedback_engine.py`、`app/infra/repositories/recommendation_repository.py` | 3 | 状態変化量の任意指定と、`source` の引継ぎ |
| `test_observation_service.py` | `app/services/observation_service.py` | 3 | 観測取込（保存・転送の失敗を許容する動作） |
| `test_observation_api.py` | `app/api/routes_observation.py`（`app/main.py` 経由） | 4 | `POST /poc/music/observation/ingest` の結合試験 |
| `test_idempotency.py` | `app/infra/idempotency.py` | 4 | 冪等キーの取得と有効期限 |
| `test_playback_service.py` | `app/services/playback_service.py`、`app/adapters/player_client.py` | 9 | 再生・一時停止・切替の指示、冪等性、`track_id` の必須チェック、ポリシー、失敗時の応答 |
| `test_playback_api.py` | `app/api/routes_playback.py`（`app/main.py` 経由） | 5 | `POST /poc/music/playback/execute` の結合試験（トークン未設定時の模擬再生経路） |
| `test_healthz.py` | `app/main.py` | 1 | ヘルスチェック |
| `test_spotify_player.py` | `app/api/routes_player.py`、`app/static/player_test.html`、`app/services/spotify_player_service.py`、`app/infra/latest_decision.py`、`app/api/routes_playback.py`、`app/services/playback_service.py`、`app/adapters/player_client.py`、`app/adapters/spotify_client.py`（トークンなしの模擬応答の経路）、`app/schemas/response_models.py`、`app/schemas/player_models.py` | 7 | トークンなしでの曲検索の模擬応答、プレイヤー試験ページの配信内容（所定の要素を含み、廃止した機能を含まないこと）、最新推薦結果の取得、トークンがない場合の 404、Spotify ログインのリダイレクト先とパラメータ、スコープ不足トークンの 409（`SPOTIFY_SCOPE_MISSING`）、トークンなしでの再生指示の模擬成功。実行環境に依存する（9.6 を参照） |
| `test_spotify_playback_commands.py` | `app/adapters/spotify_client.py`（`start_playback()`、`pause_playback()`） | 2 | Spotify の応答が 200・202・204 のいずれでも再生・一時停止の指示を成功として扱うこと、エラー応答を `provider_status` とメッセージに反映すること（HTTP クライアントは模擬） |
| `test_mock_event_trigger_ui.py` | `tools/mock_event_trigger_ui.py`、`app/schemas/request_models.py`（間接） | 5 | CSV 入力の分解、イベント種別の推定（危険場面の優先）、イベント情報と推薦依頼の生成、自動再生時のプレイヤー起動 HTML の生成と、自動再生しない場合の抑止（Gradio の画面は起動しない） |

#### (2) 再生観測

| テストファイル | 被検証モジュール | テスト数 | 検証内容 |
|---|---|---|---|
| `test_playback_observation_scoring.py` | `app/services/playback_observation/scoring.py` | 37 | 目標レベル、`oriented_gain` の算出、ベースライン窓と効果窓の統計、カバレッジ、破棄条件、早期スキップの判定 |
| `test_playback_observation_session_state.py` | `app/services/playback_observation/session_state.py` | 30 | 推薦曲の再生による観測セッションの開始、推薦外の曲の扱い、一時停止・通信断の猶予、前曲の記録、進捗の記録 |
| `test_playback_observation_service.py` | `app/services/playback_observation/service.py` ほか | 41 | tick 処理（サンプルの有効判定、セッションの開始と終了、緊張度取得の失敗時の継続、プレーヤー到達不能の計数、端末間の採点） |
| `test_playback_observation_forwarder.py` | `app/services/playback_observation/forwarder.py` | 19 | 効果結果の契約への変換、送信済み・重複・失敗・拒否の扱い、バッチ件数と試行回数の上限 |
| `test_playback_observation_repository_queries.py` | `app/infra/repositories/playback_observation_repository.py` | 3 | 任意パラメータの型変換と、方針切替理由の書込み（SQL 文とパラメータの検証。DB 不要） |
| `test_playback_observation_api.py` | `app/api/routes_playback_observation.py` | 22 | 状態参照、開始・停止の受付条件、停止理由の変換、セッション詳細と最近の結果の取得 |
| `test_spotify_player_state_client.py` | `app/adapters/spotify_player_state_client.py`、`app/adapters/recommender_spotify_token_client.py`、`app/adapters/spotify_client.py` | 8 | TAN_recommender からのトークン取得と不正応答の扱い、`/me/player` の 204 応答とデバイス ID の読取り |
| `test_owner_lease.py` | `app/infra/owner_lease.py`、`app/services/loop_runtime.py` | 21 | オーナーリースの取得・更新・引継ぎ、待機中のインスタンスがループを起動しないこと |

#### (3) 継続介入ループ

| テストファイル | 被検証モジュール | テスト数 | 検証内容 |
|---|---|---|---|
| `test_intervention_goal.py` | `app/services/intervention/goal.py` | 37 | 目標帯の判定、効果開始時刻による評価窓の制限、評価不能の条件、進捗の判定 |
| `test_intervention_state_machine.py` | `app/services/intervention/state_machine.py` | 53 | 状態遷移の各規則（傾向の確定、最小切替間隔、評価不能の連続、ヒステリシス、期限）と、シャドーモードと実行モードの差 |
| `test_intervention_coordinator.py` | `app/services/intervention/coordinator.py` | 35 | 評価周期、期限の処理、楽観的排他制御、監査記録の内容 |
| `test_intervention_executor.py` | `app/services/intervention/executor.py` | 15 | 切替の処理順序（停止→再生）、指示失敗時の候補の解放 |
| `test_intervention_live_mode.py` | `app/services/intervention/` 全般、`app/services/loop_runtime.py` | 22 | 実行モードへの切替と、シャドーモードの動作が変わらないこと |
| `test_intervention_rerecommender.py` | `app/services/intervention/rerecommender.py` | 12 | 再推薦のタイムアウト・通信失敗・空応答・文脈なしの場合に切替を止めないこと |
| `test_intervention_starter.py` | `app/services/intervention/starter.py` | 17 | 介入セッションの作成と、失敗時に推薦応答へ影響しないこと |
| `test_intervention_suppression.py` | `app/services/intervention/starter.py`、`app/services/decision_service.py`、`tools/tension_bridge.py` | 21 | 介入中のトリガー抑止（サーバー側の判定と、ブリッジ側の事前確認） |
| `test_intervention_repository.py` | `app/infra/repositories/intervention_repository.py` | 17 | 介入セッションの SQL 文とパラメータ（DB 不要） |
| `test_intervention_candidates.py` | `app/infra/repositories/intervention_repository.py` | 16 | 候補キューの確保が重複しないこと、残数の算出 |
| `test_intervention_api.py` | `app/api/routes_intervention.py` | 11 | 介入状態参照 API（ループ無効時と、有効だが実行中の介入がない場合の区別） |
| `test_intervention_metrics.py` | `app/api/routes_intervention.py`、`app/services/intervention/` | 15 | 指標と監査記録の網羅性、評価間隔の実測 |
| `test_intervention_settings.py` | `app/infra/settings.py` | 17 | 介入ループの設定値の起動時チェック |
| `test_intervention_replay.py` | `tools/intervention_replay.py`、`app/services/intervention/state_machine.py` | 16 | 再生検証ツールによる受入れ確認（複数回の試行を含むシナリオ） |
| `test_recommender_intervention_contract.py` | `app/schemas/recommender_service_models.py`、`app/services/intervention/goal.py` | 7 | `/decide` 要求に付ける介入文脈の契約 |

#### (4) TAN_tension 連携

| テストファイル | 被検証モジュール | テスト数 | 検証内容 |
|---|---|---|---|
| `test_tension_client.py` | `app/integrations/tension_client.py` | 7 | 最新状態とヘルスの応答解析、タイムアウト・接続失敗・200 以外・不正 JSON・スキーマ不一致の例外化 |
| `test_tension_config.py` | `app/integrations/tension_config.py` | 9 | Fusion からストレス値への換算表、ヒステリシス設定のチェック、送信可否のチェック、ブリッジ設定の既定値 |
| `test_tension_contract.py` | `app/schemas/tension_models.py` | 9 | 緊張度 v1 契約（JSON Schema と Pydantic モデルの一致、不正値の拒否） |
| `test_tension_bridge_policy.py` | `app/services/tension_bridge_policy.py` | 14 | 利用可否の判定、スナップショットの追跡、トリガー方針（連続確認、クールダウン、ヒステリシス） |
| `test_tension_decision_mapper.py` | `app/services/tension_decision_mapper.py` | 5 | 緊張度スナップショットから推薦要求への変換 |
| `test_music_decision_client.py` | `app/integrations/music_decision_client.py` | 6 | `POST /poc/music/decision` の要求と応答のチェック、各種エラー |
| `test_tension_bridge.py` | `tools/tension_bridge.py` | 11 | ブリッジのポーリングと CLI 引数、送信モードの安全側の停止、失敗時に再送しないこと |
| `test_fusion_coverage_probe.py` | `tools/fusion_coverage_probe.py` | 40 | サンプルの有効判定、統計の集計、判定（GO／NO_GO／MARGINAL）、記録の再生と CLI |

#### (5) 設定・契約・マイグレーション

| テストファイル | 被検証モジュール | テスト数 | 検証内容 |
|---|---|---|---|
| `test_config_editor_catalog.py` | `app/infra/config_editor/catalog.py`、`presets.py`、`validation.py` | 15 | 全設定項目に画面表示用の情報と 3 言語の文言があること |
| `test_config_editor_editor.py` | `app/infra/config_editor/editor.py` ほか | 40 | `.env` の読込み・変更・保存 |
| `test_config_editor_env_file.py` | `app/infra/config_editor/env_file.py` | 17 | 変更箇所のみを書き換え、コメント・順序・改行コードを保つこと、読み戻した値が一致すること |
| `test_config_editor_preflight.py` | `app/infra/config_editor/preflight.py` | 27 | 配備前チェック（通信と DB は模擬）と、全メッセージの多言語文言 |
| `test_config_editor_validation.py` | `app/infra/config_editor/validation.py` | 14 | バックエンドと同じ入力を受け付けること、意図と異なる組合せへの警告 |
| `test_settings_ui.py` | `tools/settings_ui.py` | 13 | 設定画面のイベント処理の配線（ブラウザ不要） |
| `test_env_example_parity.py` | `app/infra/settings.py`、`.env.example` | 6 | `.env.example` と `Settings` の項目の一致 |
| `test_contract_schemas.py` | `app/schemas/request_models.py` | 5 | Pydantic モデル、JSON Schema、`docs/contracts/` のサンプルの整合（`jsonschema` 未導入時はスキップ） |
| `test_recommender_service_models.py` | `app/schemas/recommender_service_models.py`（`RecommendationDecideResponse`） | 2 | `candidate_source` の未知の文字列の受理と、文字列以外の値の `none` への正規化 |
| `test_migration_revisions.py` | `migrations/`（リビジョン定義） | 1 | すべてのリビジョン ID が 32 文字以内であること（`alembic_version` 列の長さ）。DB には接続しない |

#### (6) 補助ファイル

| ファイル | 内容 |
|---|---|
| `conftest.py` | `backend/` を import パスに加える |
| `builders.py` | テストデータの生成関数 |
| `pytest.ini` | pytest と asyncio の設定（`asyncio_mode = auto`） |
| `README.md` | テストの一覧と実行方法（中国語） |
| `TEST_REPORT.md` | 過去の実行報告（2026-06-16 時点、77 件）。現行のテスト件数とは一致しない |

### 9.3 テストから直接参照されていないモジュール

`test/` のいずれのテストからも import されていないモジュールを示す（パッケージ宣言の `__init__.py` を除く）。

| モジュール | 状況 |
|---|---|
| `app/api/errors.py` | 直接のテストはない。`test_decision_api.py` が検証エラー時の 400 応答を確認している |
| `app/infra/db.py` | 直接のテストはない。リポジトリのテストは DB 接続を模擬している |
| `app/infra/logging.py` | 直接のテストはない |
| `app/infra/settings_meta.py` | 直接のテストはない。設定エディタのテストから間接的に実行される |
| `app/infra/repositories/feedback_repository.py` | テストはない |
| `app/schemas/intervention_models.py`、`playback_observation_models.py`、`player_models.py` | 直接のテストはない。API のテストで応答モデルとして使用される |
| `app/services/music_recommender_client.py` | テストはない。各テストでは模擬オブジェクトに置き換えている |
| `app/services/spotify_player_service.py` | 直接のテストはない。`test_spotify_player.py` が曲検索 API の模擬応答を確認している |
| `migrations/versions/` の `upgrade()`／`downgrade()` | 実 DB に適用するテストはない。`test_migration_revisions.py` はリビジョン ID の長さのみを確認する |

### 9.4 テストの実行方法

依存は、`backend/` で `uv sync --extra dev` を実行して導入する。

すべてのテストは、リポジトリのルートで次を実行する。外部サービスと DB は不要である（`test_spotify_player.py` の実行条件は 9.6 を参照）。

```powershell
backend\.venv\Scripts\python.exe -m pytest test/
```

- pytest の設定は `test/pytest.ini` にある。`test/` を実行ディレクトリとして `python -m pytest -q` を実行しても同じテストが実行される。
- `app` と `tools` の import は、`test/conftest.py` が `backend/` を import パスに加えることで解決する。`backend/pyproject.toml` に pytest の設定はない。
- `backend/README.md` にはテストの実行方法の記載がない。

### 9.5 本書作成時の実行結果

未使用コード整理後の作業ツリー（版 1.1）で、2026-11-10 に `test/` を実行ディレクトリとして `python -m pytest -q` を実行した結果を示す。

| 対象 | 結果 | 実行時間 |
|---|---|---|
| リポジトリ直下 `test/` | 1,037 件成功、失敗 0 | 記録なし |

版 1.0 の作成時（2026-10-16、基準コミット `ccef674`、Windows、Python 3.12）の結果は、`test/` が 1,015 件成功（約 55 秒）、`backend/app/tests/` が 21 件成功・1 件失敗（約 12 秒）であった。この失敗は `test_spotify_player.py::test_player_login_returns_redirect_when_oauth_is_configured` であり、`backend/` を実行ディレクトリとしたために `backend/.env` が読み込まれ、`RECOMMENDER_BASE_URL` が既定値（`http://127.0.0.1:18090`）と異なっていたことによる。コードの不具合ではなく、テストが実行環境の設定に依存していることによる失敗である（9.6 を参照）。

### 9.6 `test/test_spotify_player.py` の実行条件

`test/` のテストのうち、`test_spotify_player.py`（旧 `backend/app/tests/` から移設）は、次のとおり実行環境に依存する。

| 項目 | 内容 |
|---|---|
| PostgreSQL | 不要。ただし `GET /poc/music/player/latest-recommendations` のテストでは、被試験コードが `DATABASE_URL` への接続を試みる。接続できない場合は警告ログを出してメモリ上の値を返すため、期待結果は変わらない |
| 背景ループ | `TestClient` を `with` なしで使うため、lifespan が実行されず、再生観測・介入ループ・オーナーリースは起動しない |
| TAN_recommender | 不要。ただし `GET /poc/music/player/token`（404 を確認するテスト）と `POST /poc/music/playback/execute` のテストでは、被試験コードが `RECOMMENDER_BASE_URL` の `/v1/spotify/player-token` への接続を試みる。テストは「トークンが得られない」ことを前提としており、TAN_recommender が起動していて運転者が Spotify にログイン済みの場合、または `SPOTIFY_TOKEN` が設定されている場合は、期待結果と一致しない。再生指示のテストでは、トークンが得られると実際の Spotify Web API への再生指示が送られる |
| `.env` | `Settings` は実行ディレクトリの `.env` を読み込む。リポジトリのルートまたは `test/` を実行ディレクトリとする場合、`backend/.env` は読み込まれず、環境変数と既定値が使われる。`backend/` を実行ディレクトリとした場合は `backend/.env` の内容に結果が依存する。ログインのリダイレクトのテストは `RECOMMENDER_BASE_URL` が `http://127.0.0.1:18090`、`SPOTIFY_DEFAULT_DRIVER_ID` が `driver_001`（いずれも既定値）であることを前提とする |
| ネットワーク | 外部インターネットへの接続は前提としない |

---

## 付録 A　モジュール依存関係図

パッケージ単位の import 関係を示す。基準コミットのソースコードの import 文から機械的に抽出した（同一パッケージ内の import は省略）。

```
 main.py ──► api ──► services ──► infra/repositories ──► infra ──► schemas
                        │                                 ▲
                        ├──► adapters ────────────────────┤
                        └──► integrations ────────────────┘
 tools ──► services / integrations / infra/config_editor / schemas
 migrations ──► infra（設定の読込み）
```

| パッケージ | 依存先（import しているパッケージ） |
|---|---|
| `api` | `services/playback_observation`、`services/intervention`、`services（直下）`、`schemas`、`infra/repositories`、`infra（直下）` |
| `services/playback_observation` | `services（直下）`、`schemas`、`infra/repositories`、`infra（直下）`、`adapters`、`integrations` |
| `services/intervention` | `services/playback_observation`、`schemas`、`infra/repositories`、`infra（直下）` |
| `services（直下）` | `services/playback_observation`、`services/intervention`、`schemas`、`infra/repositories`、`infra（直下）`、`adapters`、`integrations` |
| `schemas` | なし |
| `infra/repositories` | `schemas`、`infra（直下）` |
| `infra/config_editor` | `infra（直下）`、`integrations` |
| `infra（直下）` | `schemas` |
| `adapters` | `schemas`、`infra（直下）` |
| `integrations` | `schemas`、`infra（直下）` |
| `main.py` | `api`、`services（直下）`、`infra（直下）` |
| `tools` | `services/playback_observation`、`services/intervention`、`services（直下）`、`schemas`、`infra/config_editor`、`integrations` |
| `migrations` | `infra（直下）` |

サービス層の内部では、`services`（直下）の `loop_runtime.py` が `playback_observation/` と `intervention/` を組み立て、`decision_service.py` が `intervention/starter.py` を呼び出す。`intervention/` は `playback_observation/` の採点用データ型とセッション状態を参照する。
