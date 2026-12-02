# TAN_recommender ソースコード説明書

| 項目 | 内容 |
|---|---|
| 対象 | リポジトリのバージョン管理対象ファイルのうち、`docs/`、`refer/`、`tool/lyric_vdb_builder/docs/` を除く全 208 ファイル |
| 基準コミット | `b3e4b37` 以降、未使用コード整理のコミット `66b27ca` |
| 作成日 | 2026-10-16 |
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

本書は、TAN_recommender（運転状況を受け取り、楽曲の推薦、Spotify 認可の管理、効果データの学習を行う推薦サービス）を構成するソースコードについて、各ファイルの役割、処理内容、依存関係、外部との通信、取り扱うデータを説明するものである。

適用範囲は、リポジトリでバージョン管理されているファイルのうち、文書類（`docs/`、`refer/`、`tool/lyric_vdb_builder/docs/`）を除く全 208 ファイルとする。推薦サービス本体（`src/tan_recommender/`）のほか、DB マイグレーション（`alembic/`、`sql/`）、運用・検証スクリプト（`scripts/`）、テスト（`tests/`）、およびリポジトリ内で独立した uv プロジェクトとして管理されている 2 つのツール（`tool/settings_ui/`、`tool/lyric_vdb_builder/`）を含む。同一プロジェクト内の別サービス（TAN_mimamori、TAN_tension）と、音声ベクトルを構築する外部リポジトリ TAN_audio_VDBBuilder のソースコードは対象外とする。

本書の記述は、基準コミット時点のソースコードを読んで確認した事実に基づく。コード中のコメントや docstring に設計経緯が書かれている場合でも、本書には現在の実装の動作を記載する。

### 1.2 基準バージョンと改版履歴

| 版数 | 日付 | 基準コミット | 内容 |
|---|---|---|---|
| 1.0 | 2026-10-16 | `b3e4b37` | 初版 |
| 1.1 | 2026-11-11 | `b3e4b37` 以降、未使用コード整理のコミット `66b27ca` | 未使用コードの整理に伴う更新。どこからも呼び出されていなかった 8 ファイル（`application/core/` の 3 ファイル、`application/debug/` の 2 ファイル、`application/recommendation_v2/`・`application/track_features/`・`infrastructure/adapters/` の各 1 ファイル）と、参照されていなかったメソッド・モデル・定数の削除、および docstring の修正を、第 1 章〜第 5 章、第 8 章、第 9 章、付録 A の該当箇所に反映した。対象ファイル数は 216 から 208 となった。`b3e4b37` より後のコミットによるその他の変更は、本版では反映していない |

ソースコードを変更した場合は、変更したファイルに対応する第 3 章と第 4 章の該当箇所を更新し、基準コミットと版数を改める。

### 1.3 納品物の区分

第 3 章の「納品区分」欄では、次の区分を用いる。

| 区分 | 定義 | 該当するファイル |
|---|---|---|
| 納品対象 | サービスの稼働、運用、環境の再現に必要なファイル | `src/tan_recommender/` の全ファイル、`alembic/`、`alembic.ini`、`sql/schema.sql`、`sql/drop_deprecated_tables.sql`、`pyproject.toml`、`uv.lock`、`.env*.example`（3 種）、`scripts/rebuild_vector_index.py`、`scripts/serve_clap_embeddings.py`、`*.bat`（3 種）、`docker-compose.llm.yml`、`tool/settings_ui/`（README とテストを除く）、`tool/lyric_vdb_builder/`（README とテストを除く） |
| 参考資料 | 稼働には不要だが、検証の根拠や開発者向けの情報として添付するファイル | `tests/`、`tool/settings_ui/tests/`、`tool/lyric_vdb_builder/tests/`、`scripts/` のうち上記 2 本以外の 9 本（スモーク、評価、計測、旧方式の特徴量構築、`.env.example` の生成）、`sql/add_music_spotify_token_public.sql`、`sql/audio_branch_attribution.sql`、`README.md`、`CHANGELOG.md`、`.gitignore`、`tool/README*.md`、`tool/settings_ui/README*.md`、`tool/lyric_vdb_builder/README*.md` |

> 注：上記の区分は、ソースコードと運用ガイドの記載から判断した暫定案である。最終的な区分は、契約上の納品範囲に従って確定すること。特に次のファイルは判断が分かれ得る。①`start_llama_server_vulkan.bat` は開発端末固有のモデルの絶対パスを含む（4.12）。②`application/track_features/` は `scripts/feature_builder_runner.py`（参考資料）からのみ使われる（4.6）。

### 1.4 用語・略語

| 用語 | 説明 |
|---|---|
| TAN_mimamori | 運転者の状態観測、再生制御、継続介入を行う同一プロジェクト内のサービス。本サービスの主な呼び出し元であり、推薦要求、フィードバック、効果測定結果を送り、Spotify アクセストークンを取得する |
| TAN_tension | 運転者の緊張度（Fusion レベル）を推定する同一プロジェクト内のサービス。本サービスは直接通信しない（緊張度は TAN_mimamori 経由で効果データ・介入文脈として受け取る） |
| TAN_audio_VDBBuilder | 楽曲の音声から CLAP 埋め込みを作り、Chroma の音声 collection（`audio_v1`）を構築する外部リポジトリ |
| 目標効果（target effect） | `calm_down`（鎮静）または `refresh_up`（覚醒）。推薦要求に含まれ、検索クエリの組立てと効果スコアの集計単位に用いる |
| RAG クエリ | 運転状況から検索用の文章を組み立てたもの。LLM による書換えが有効な場合は LLM が生成する |
| 歌詞ベクトル検索 | 歌詞のチャンクを埋め込んだ Chroma collection に対する意味検索 |
| 音声ベクトル検索（CLAP） | 目標効果ごとの固定テキストを CLAP のテキストエンコーダーで埋め込み、音声 collection を検索する処理。既定では無効 |
| スコア統合（fusion） | 歌詞・音声の 2 系統の類似度を楽曲 ID で結合し、重み（`FUSION_WEIGHT_LYRICS`／`FUSION_WEIGHT_AUDIO`）で合成する処理。TAN_tension の「Fusion レベル」とは別の概念である |
| リランク | 検索候補の並べ替え。フィードバックに基づく親和度、効果スコア、探索項、同一介入内の反復ペナルティを用いる |
| 効果データ（effect outcome） | TAN_mimamori が再生ごとに測定し送信する、緊張度の変化に基づく評価結果 |
| 効果スコア（effect score） | 効果データを楽曲・アーティスト・ジャンル単位に集計した推定値。リランクに用いる |
| A/B 群（arm） | 音声検索と効果リランクのそれぞれについて、運転者を `control`／`treatment` に割り当てる仕組み |
| スナップショット | 推薦 1 回ごとの候補検索結果（retrieval snapshot）と、クエリベクトル（query snapshot）の記録 |
| OpenAI 互換 API | `/v1/chat/completions`、`/v1/embeddings` 形式の HTTP API。OpenAI、Ollama、llama.cpp のいずれでも動作する |
| ingest/build 系ルート | 旧仕様で楽曲取込みと特徴量構築を行っていた HTTP ルート。現在は常に HTTP 410 を返す |

### 1.5 関連文書

| 文書 | 場所 |
|---|---|
| ソフトウェア仕様書 | `docs/specifications/TAN_recommender_software_spec_ja_v1.0.docx`、`docs/specifications/software-specification.ja.md` |
| サービス概要・推薦フロー | `docs/architecture/service-overview.ja.md`、`docs/architecture/recommendation-flow.ja.md` |
| API ガイド | `docs/product/api-guide.ja.md` |
| 運用ガイド（デプロイ、ローカル開発） | `docs/operations/deployment.ja.md`、`docs/operations/local-development.ja.md` |
| 評価用の合成サンプル | `docs/evaluation/audio-retrieval-example.json` |
| DB 構築ツールの説明 | `tool/lyric_vdb_builder/README.ja.md`、`tool/lyric_vdb_builder/docs/` |
| 設定エディタの説明 | `tool/settings_ui/README.ja.md` |

---

## 第 2 章　システム構成とレイヤー

### 2.1 ディレクトリ構成

```
TAN_recommender/
├── src/tan_recommender/          推薦サービス本体（FastAPI）
│   ├── app/                      エントリポイント（main.py）、API 専用スキーマ、静的画面
│   ├── schemas/                  サービス間契約の要求・応答モデル（Pydantic）
│   ├── compatibility/            旧インターフェースとの互換レイヤー（API とアプリケーション層の仲介）
│   ├── application/              アプリケーション層（業務ロジック）
│   │   ├── recommendation_v2/    推薦処理（検索、統合、リランク、効果学習、A/B）
│   │   ├── core/                 Spotify 利用データの同期
│   │   ├── dashboard/            ダッシュボード・DB ビューア
│   │   ├── track_features/       楽曲特徴量の構築
│   │   └── spotify_oauth.py      Spotify OAuth
│   ├── infrastructure/           インフラ層（設定、DB、外部 API、ベクトルストア）
│   │   ├── repositories/         DB アクセス
│   │   ├── adapters/             Spotify Web API ほか
│   │   ├── ai/                   OpenAI 互換のチャット・埋め込みクライアント
│   │   └── vector_store/         Chroma
│   └── clap_service/             CLAP テキスト埋め込みサービス（別プロセス）
├── alembic/、alembic.ini         DB マイグレーション（Alembic）
├── sql/                          SQL の補助スクリプト
├── scripts/                      運用・検証スクリプト
├── tests/                        テスト（pytest）
├── tool/
│   ├── settings_ui/              .env の設定エディタ（独立した uv プロジェクト）
│   └── lyric_vdb_builder/                  楽曲 DB・歌詞ベクトルの構築ツール（独立した uv プロジェクト）
├── *.bat                         Windows 用の起動スクリプト
├── docker-compose.llm.yml        ローカル LLM（Ollama）のコンテナ定義
├── pyproject.toml / uv.lock      依存パッケージの定義と固定
└── .env*.example                 環境変数のひな形（3 種類）
```

### 2.2 レイヤー構成と依存方向

| レイヤー | ディレクトリ | 役割 | 依存してよい先 |
|---|---|---|---|
| API 層 | `app/` | HTTP 要求の受付、入力検証、応答の組立て、デバッグ画面の配信 | 互換レイヤー、アプリケーション層、スキーマ、リポジトリ（デバッグ用の参照） |
| 互換レイヤー | `compatibility/` | 公開 API から推薦処理（v2）への委譲 | アプリケーション層、スキーマ |
| アプリケーション層 | `application/` | 推薦、効果学習、Spotify OAuth、ダッシュボードの業務ロジック | インフラ層、スキーマ |
| インフラ層 | `infrastructure/` | 設定、DB 接続、リポジトリ、外部 API クライアント、ベクトルストア | スキーマ |
| スキーマ | `schemas/`、`app/schemas/` | データモデルの定義 | `app/schemas/` は `schemas/` のみ |
| CLAP サービス | `clap_service/` | 別プロセスで動く CLAP テキスト埋め込み API | なし（他のパッケージを import しない） |

上表の依存方向に反する参照が 2 か所ある。①`infrastructure/repositories/effect_score_repository.py` がアプリケーション層の `application/recommendation_v2/effect_scoring.py` のデータ型を import する。②`application/dashboard/` が API 層の `app/schemas/` を応答モデルとして import する。いずれも循環 import にはなっていない。`scripts/` と `tool/settings_ui/` は本体のモジュールを import して利用するが、本体から両者を import することはない。モジュール間の依存の詳細は付録 A に示す。

### 2.3 外部システムとの接続

```
                    ┌────────────────┐──► PostgreSQL（public.music_*：トークン・フィードバック・効果・スナップショット
  TAN_mimamori ────►│                │              music.*：楽曲メタデータ（lyric_vdb_builder が構築））
  （推薦・効果送信）  │ TAN_recommender │──► Chroma（歌詞 collection、音声 collection）
  ブラウザ ─────────►│   (FastAPI)    │──► OpenAI 互換 API（LLM：クエリ書換え、埋め込み）
  （OAuth、画面）     │    :18090      │──► CLAP 埋め込みサービス（:8091、音声検索時のみ）
                    └────────────────┘──► Spotify Web API／Accounts（OAuth、メタデータ補完）
```

| 接続先 | 用途 | 既定の接続先 |
|---|---|---|
| PostgreSQL | `public.music_*`（OAuth トークン、フィードバック、効果データ、嗜好スコア、検索スナップショット）の読み書き。`music` スキーマ（楽曲メタデータ、lyric_vdb_builder が構築）の参照 | `localhost:5432`（コード既定値。`.env*.example` の例は `127.0.0.1:5431`） |
| Chroma | 歌詞 collection・音声 collection のベクトル検索 | `CHROMA_HOST` 未設定時はローカルディレクトリ `./.chroma`。設定時は HTTP（ポート既定 8000） |
| OpenAI 互換 API（LLM） | 運転状況から検索クエリ文への書換え | `LLM_BASE_URL`。未設定時は `OPENAI_BASE_URL`（既定 `https://api.openai.com/v1`） |
| OpenAI 互換 API（埋め込み） | 検索クエリ文の埋め込み | `EMBEDDING_BASE_URL`。未設定時は同上 |
| CLAP 埋め込みサービス | 音声検索用テキストの埋め込み（音声検索が有効な場合のみ） | `AUDIO_EMBEDDING_BASE_URL`（既定なし。`clap_start.bat` の既定は `http://127.0.0.1:8091/v1`） |
| Spotify Accounts | OAuth の認可画面、認可コードの交換、トークン更新 | `https://accounts.spotify.com` |
| Spotify Web API | 楽曲メタデータの補完（DB・Chroma に情報がない場合） | `https://api.spotify.com/v1` |
| TAN_mimamori | 本サービスの呼び出し元。本サービスから接続することはない | ― |

既定値のままでは、クエリ書換えと埋め込みの接続先が OpenAI の公開 API になる点に注意する（第 6 章を参照）。

接続先ごとのエンドポイント、タイムアウト、障害時の挙動は 5.2 に示す。

### 2.4 プロセス構成

| プロセス | 起動方法 | 待受 | 内容 |
|---|---|---|---|
| 推薦サービス（API サーバー） | `recommender_start.bat`（`uvicorn tan_recommender.app.main:app --host 127.0.0.1 --port 18090 --reload --reload-include .env`） | 127.0.0.1:18090 | HTTP API を提供する（4.1）。バックグラウンドで常駐する処理はない。`.env` を変更すると自動で再起動する |
| CLAP 埋め込みサービス | `clap_start.bat`（`scripts/serve_clap_embeddings.py`。extras `clap` が必要） | 127.0.0.1:8091（`CLAP_SERVICE_HOST`／`CLAP_SERVICE_PORT`） | 音声検索が有効な場合にのみ必要（4.10）。初回の要求でモデルを読み込む |
| ローカル LLM（任意） | `docker-compose.llm.yml`（Ollama）、または `start_llama_server_vulkan.bat`（llama.cpp） | 127.0.0.1:11434（Ollama）、127.0.0.1:8080（llama.cpp） | OpenAI 互換 API を提供する。OpenAI を使う構成では不要（4.12） |
| 設定エディタ | `tool/settings_ui/settings_ui_start.bat` | 127.0.0.1:7860 | `.env` の編集と接続チェック（4.14） |
| DB 構築ツール | `tool/lyric_vdb_builder` で `uvicorn backend.app.main:app`（README の手順） | 127.0.0.1:8080（README の例） | 楽曲 DB の構築、歌詞の取込み、歌詞ベクトルの同期（4.15） |
| PostgreSQL、Chroma（コンテナ） | `tool/lyric_vdb_builder/docker-compose.postgres.yml`、`docker-compose.chroma.yml`、`docker-compose.chroma.local.yml` | 5431、8000、8100（ホスト側アドレスの指定なし） | 推薦サービスと DB 構築ツールが共有するデータストア（4.15） |

llama.cpp と DB 構築ツールの README の例は、ともにポート 8080 を使う。同じ端末で両方を動かす場合は、どちらかのポートを変える必要がある。

---

## 第 3 章　プログラム一覧表

バージョン管理されている対象ファイル全 208 件を示す。`src/tan_recommender/` 配下のファイルは同ディレクトリからの相対パスで、それ以外はリポジトリルートからの相対パスで示す。行数は基準コミット時点の値（版数 1.1 で変更したファイルは変更後の作業ツリーの値）、納品区分は 1.3 の定義による。説明箇所は第 4 章の該当節を示す。

| No. | パス | 種別 | 行数 | 概要 | 納品区分 | 説明箇所 |
|---|---|---|---|---|---|---|
| 1 | `__init__.py` | Python ソース | 9 | パッケージ宣言（.env 読込み方針の説明のみ） | 納品対象 | 4.1 |
| 2 | `app/__init__.py` | Python ソース | 1 | app パッケージ宣言 | 納品対象 | 4.1 |
| 3 | `app/main.py` | Python ソース | 356 | FastAPI 生成と全ルートの定義 | 納品対象 | 4.1 |
| 4 | `app/static/dashboard.html` | HTML | 1,210 | デバッグ用ダッシュボード画面 | 納品対象 | 4.1 |
| 5 | `app/static/db_viewer.html` | HTML | 719 | DB・Chroma 閲覧画面 | 納品対象 | 4.1 |
| 6 | `app/schemas/__init__.py` | Python ソース | 2 | パッケージ宣言 | 納品対象 | 4.2 |
| 7 | `app/schemas/dashboard_models.py` | Python ソース | 56 | ダッシュボード集計の応答モデル | 納品対象 | 4.2 |
| 8 | `app/schemas/db_viewer_models.py` | Python ソース | 47 | DB ビューアの応答モデル | 納品対象 | 4.2 |
| 9 | `app/schemas/effect_outcome_models.py` | Python ソース | 21 | 効果観測デバッグの応答モデル | 納品対象 | 4.2 |
| 10 | `app/schemas/effect_score_models.py` | Python ソース | 26 | 効果スコアデバッグの応答モデル | 納品対象 | 4.2 |
| 11 | `app/schemas/spotify_sync_debug_models.py` | Python ソース | 25 | 同期デバッグの応答モデル（ルートは 410） | 納品対象 | 4.2 |
| 12 | `app/schemas/track_feature_models.py` | Python ソース | 24 | 特徴量構築の要求・応答（ルートは 410） | 納品対象 | 4.2 |
| 13 | `schemas/__init__.py` | Python ソース | 2 | パッケージ宣言 | 納品対象 | 4.2 |
| 14 | `schemas/recommender_service_models.py` | Python ソース | 251 | decide／feedback／effect-outcome の契約モデル | 納品対象 | 4.2 |
| 15 | `schemas/request_models.py` | Python ソース | 19 | 共通列挙型と MusicPreferences | 納品対象 | 4.2 |
| 16 | `schemas/response_models.py` | Python ソース | 6 | 列挙型 TargetEffect | 納品対象 | 4.2 |
| 17 | `schemas/spotify_auth_models.py` | Python ソース | 21 | Spotify トークン・認可状態の応答モデル | 納品対象 | 4.2 |
| 18 | `schemas/sync_models.py` | Python ソース | 35 | Spotify 同期の要求・応答モデル | 納品対象 | 4.2 |
| 19 | `application/recommendation_v2/__init__.py` | Python ソース | 2 | パッケージ宣言 | 納品対象 | 4.3.1 |
| 20 | `application/recommendation_v2/audio_evaluation.py` | Python ソース | 150 | 歌詞のみと歌詞＋音声の順位をオフラインで比較 | 納品対象 | 4.3.1 |
| 21 | `application/recommendation_v2/audio_query_adapter.py` | Python ソース | 41 | 目標効果を CLAP 用の固定文に変換 | 納品対象 | 4.3.1 |
| 22 | `application/recommendation_v2/filters.py` | Python ソース | 119 | 再生済み曲の除外、アーティスト・ジャンル件数の上限 | 納品対象 | 4.3.1 |
| 23 | `application/recommendation_v2/models.py` | Python ソース | 34 | 検索文脈と候補のデータクラス | 納品対象 | 4.3.1 |
| 24 | `application/recommendation_v2/orchestrator.py` | Python ソース | 514 | decide の統括、スナップショット記録、段階時間 | 納品対象 | 4.3.1 |
| 25 | `application/recommendation_v2/profile.py` | Python ソース | 160 | 検索クエリ作成と埋め込み、CLAP 結果のキャッシュ | 納品対象 | 4.3.1 |
| 26 | `application/recommendation_v2/rag_query_builder.py` | Python ソース | 113 | 構造化文脈を LLM で情景文に書き換える | 納品対象 | 4.3.1 |
| 27 | `application/recommendation_v2/rag_query_prompt.py` | Python ソース | 19 | クエリ書換え用のシステムプロンプト定義 | 納品対象 | 4.3.1 |
| 28 | `application/recommendation_v2/retrieval.py` | Python ソース | 431 | 歌詞・音声のベクトル検索、スコア統合、メタデータ補完 | 納品対象 | 4.3.1 |
| 29 | `application/recommendation_v2/stage_timing.py` | Python ソース | 85 | decide の段階ごとの経過時間計測 | 納品対象 | 4.3.1 |
| 30 | `application/recommendation_v2/ab_bucketing.py` | Python ソース | 74 | SHA-256 による決定的な A/B 群の割当て | 納品対象 | 4.3.2 |
| 31 | `application/recommendation_v2/effect_outcome_recorder.py` | Python ソース | 62 | 効果結果の冪等な受付・保存 | 納品対象 | 4.3.2 |
| 32 | `application/recommendation_v2/effect_score_service.py` | Python ソース | 159 | 効果結果を DB から読み効果スコアを提供 | 納品対象 | 4.3.2 |
| 33 | `application/recommendation_v2/effect_scoring.py` | Python ソース | 582 | 再生観測から効果スコアを算出する純粋関数群 | 納品対象 | 4.3.2 |
| 34 | `application/recommendation_v2/feedback_recorder.py` | Python ソース | 33 | 推薦フィードバックの記録と親和度の再集計 | 納品対象 | 4.3.2 |
| 35 | `application/recommendation_v2/reranker.py` | Python ソース | 507 | 親和度・効果・探索・反復罰で候補を再ランク | 納品対象 | 4.3.2 |
| 36 | `application/__init__.py` | Python ソース | 1 | application パッケージ宣言（docstring のみ） | 納品対象 | 4.4 |
| 37 | `application/core/__init__.py` | Python ソース | 2 | パッケージ宣言（docstring のみ） | 納品対象 | 4.4 |
| 38 | `application/core/spotify_user_data_sync_service.py` | Python ソース | 200 | Spotify 利用データの同期（スクリプトからのみ使用） | 納品対象 | 4.4 |
| 39 | `application/spotify_oauth.py` | Python ソース | 154 | Spotify OAuth の認可・コード交換・更新・player-token | 納品対象 | 4.4 |
| 40 | `application/dashboard/__init__.py` | Python ソース | 2 | パッケージ宣言（docstring のみ） | 納品対象 | 4.5 |
| 41 | `application/dashboard/db_viewer_service.py` | Python ソース | 165 | DB ビューア：許可 6 表・秘匿列マスク・Chroma 行 | 納品対象 | 4.5 |
| 42 | `application/dashboard/summary_service.py` | Python ソース | 204 | ダッシュボードの件数・トークン状態の集計 | 納品対象 | 4.5 |
| 43 | `application/track_features/__init__.py` | Python ソース | 2 | パッケージ宣言（docstring のみ） | 納品対象 | 4.6 |
| 44 | `application/track_features/builder.py` | Python ソース | 218 | 歌詞・プレイリスト語から楽曲特徴の埋め込みを構築 | 納品対象 | 4.6 |
| 45 | `application/track_features/providers.py` | Python ソース | 38 | LRCLIB から歌詞と言語を取得 | 納品対象 | 4.6 |
| 46 | `application/track_features/repository.py` | Python ソース | 347 | music_track_feature の SQL 群 | 納品対象 | 4.6 |
| 47 | `compatibility/__init__.py` | Python ソース | 1 | パッケージ宣言 | 納品対象 | 4.7 |
| 48 | `compatibility/api_compat/__init__.py` | Python ソース | 2 | パッケージ宣言 | 納品対象 | 4.7 |
| 49 | `compatibility/api_compat/recommendation_service.py` | Python ソース | 55 | 公開 API から v2 推薦処理への委譲 | 納品対象 | 4.7 |
| 50 | `infrastructure/__init__.py` | Python ソース | 1 | インフラ層のパッケージ宣言 | 納品対象 | 4.8 |
| 51 | `infrastructure/adapters/__init__.py` | Python ソース | 2 | パッケージ宣言 | 納品対象 | 4.8 |
| 52 | `infrastructure/adapters/spotify_client.py` | Python ソース | 366 | Spotify Web API から楽曲・ライブラリを取得 | 納品対象 | 4.8 |
| 53 | `infrastructure/ai/__init__.py` | Python ソース | 16 | factory とインターフェースの再公開 | 納品対象 | 4.8 |
| 54 | `infrastructure/ai/factory.py` | Python ソース | 67 | 設定からチャット・埋め込みクライアントを生成 | 納品対象 | 4.8 |
| 55 | `infrastructure/ai/openai_compatible_chat.py` | Python ソース | 82 | OpenAI 互換の chat/completions クライアント | 納品対象 | 4.8 |
| 56 | `infrastructure/ai/openai_compatible_embedding.py` | Python ソース | 106 | OpenAI 互換の embeddings クライアント | 納品対象 | 4.8 |
| 57 | `infrastructure/ai/protocols.py` | Python ソース | 30 | チャット・埋め込みのインターフェース定義 | 納品対象 | 4.8 |
| 58 | `infrastructure/db.py` | Python ソース | 17 | PostgreSQL 非同期エンジンの生成・共有 | 納品対象 | 4.8 |
| 59 | `infrastructure/settings.py` | Python ソース | 1,472 | 全設定 88 項目の定義、.env 読込み、旧変数フォールバック | 納品対象 | 4.8 |
| 60 | `infrastructure/settings_meta.py` | Python ソース | 126 | 設定エディタ向け UI メタデータとグループ定義 | 納品対象 | 4.8 |
| 61 | `infrastructure/vector_store/__init__.py` | Python ソース | 2 | パッケージ宣言 | 納品対象 | 4.8 |
| 62 | `infrastructure/vector_store/chroma_store.py` | Python ソース | 391 | Chroma の登録・検索と collection の整合検査 | 納品対象 | 4.8 |
| 63 | `infrastructure/repositories/__init__.py` | Python ソース | 5 | パッケージ宣言（MainMusicCatalogRepository を再公開） | 納品対象 | 4.9 |
| 64 | `infrastructure/repositories/effect_score_repository.py` | Python ソース | 155 | 効果スコア集計用のイベント・楽曲属性の読出し | 納品対象 | 4.9 |
| 65 | `infrastructure/repositories/feedback_event_repository.py` | Python ソース | 37 | 運転者ごとのフィードバック件数を数える | 納品対象 | 4.9 |
| 66 | `infrastructure/repositories/interaction_repository.py` | Python ソース | 247 | 行動イベント記録と嗜好スコアの再構築・参照 | 納品対象 | 4.9 |
| 67 | `infrastructure/repositories/main_music_catalog_repository.py` | Python ソース | 77 | music スキーマから楽曲の表示情報を取得 | 納品対象 | 4.9 |
| 68 | `infrastructure/repositories/recommendation_feedback_repository.py` | Python ソース | 90 | フィードバック明細（生体の変化量を含む）の UPSERT | 納品対象 | 4.9 |
| 69 | `infrastructure/repositories/recommendation_query_snapshot_repository.py` | Python ソース | 146 | 推薦要求ごとの検索クエリと埋め込みを記録 | 納品対象 | 4.9 |
| 70 | `infrastructure/repositories/recommendation_retrieval_snapshot_repository.py` | Python ソース | 185 | 推薦候補ごとの検索構成を記録 | 納品対象 | 4.9 |
| 71 | `infrastructure/repositories/spotify_token_repository.py` | Python ソース | 164 | Spotify トークンの保存・取得（DB 障害時はメモリ） | 納品対象 | 4.9 |
| 72 | `infrastructure/repositories/track_catalog_repository.py` | Python ソース | 85 | 楽曲カタログの一括 UPSERT | 納品対象 | 4.9 |
| 73 | `infrastructure/repositories/track_effect_event_repository.py` | Python ソース | 238 | 効果イベントの UPSERT とデバッグ用の集計 | 納品対象 | 4.9 |
| 74 | `clap_service/__init__.py` | Python ソース | 0 | パッケージ宣言（空ファイル） | 納品対象 | 4.10 |
| 75 | `clap_service/api.py` | Python ソース | 158 | CLAP の OpenAI 互換埋め込み HTTP API | 納品対象 | 4.10 |
| 76 | `clap_service/encoder.py` | Python ソース | 72 | CLAP テキスト側モデルで文をベクトル化 | 納品対象 | 4.10 |
| 77 | `alembic.ini` | 設定ファイル | 36 | Alembic の設定（接続 URL は空） | 納品対象 | 4.11 |
| 78 | `alembic/env.py` | マイグレーション | 74 | 接続先を決めてマイグレーションを実行 | 納品対象 | 4.11 |
| 79 | `alembic/script.py.mako` | マイグレーション | 26 | 新規リビジョン生成用のテンプレート | 納品対象 | 4.11 |
| 80 | `alembic/versions/20260812_0001_initial_schema.py` | マイグレーション | 332 | 初期スキーマ（public.music_* 7 テーブル） | 納品対象 | 4.11 |
| 81 | `alembic/versions/20260920_0002_retrieval_snapshot.py` | マイグレーション | 98 | 検索候補記録テーブルの作成 | 納品対象 | 4.11 |
| 82 | `alembic/versions/20260922_0003_query_snapshot.py` | マイグレーション | 71 | 検索クエリ記録テーブルの作成（head） | 納品対象 | 4.11 |
| 83 | `sql/add_music_spotify_token_public.sql` | SQL | 18 | トークンテーブルのみを個別作成 | 参考資料 | 4.11 |
| 84 | `sql/audio_branch_attribution.sql` | SQL | 135 | 音声検索の効果分析用の参照 SQL 5 本 | 参考資料 | 4.11 |
| 85 | `sql/drop_deprecated_tables.sql` | SQL | 25 | 旧仕様の 3 テーブルを削除（既存 DB 移行時） | 納品対象 | 4.11 |
| 86 | `sql/schema.sql` | SQL | 241 | 10 テーブルを IF NOT EXISTS で一括作成 | 納品対象 | 4.11 |
| 87 | `clap_start.bat` | スクリプト（BAT） | 6 | CLAP 埋め込みサービスの起動 | 納品対象 | 4.12 |
| 88 | `docker-compose.llm.yml` | Docker Compose | 24 | ローカル構成用の Ollama コンテナ定義 | 納品対象 | 4.12 |
| 89 | `recommender_start.bat` | スクリプト（BAT） | 6 | 推薦サービスを 127.0.0.1:18090 で起動 | 納品対象 | 4.12 |
| 90 | `scripts/contract_smoke.py` | Python ソース | 184 | 稼働中サービスの API 契約を確認する最小スモーク | 参考資料 | 4.12 |
| 91 | `scripts/contract_smoke_strict.py` | Python ソース | 261 | 推薦が空なら失敗とし診断を表示する厳格スモーク | 参考資料 | 4.12 |
| 92 | `scripts/decide_latency_probe.py` | Python ソース | 217 | /decide の段階別レイテンシを計測し p95 で判定 | 参考資料 | 4.12 |
| 93 | `scripts/effect_score_replay.py` | Python ソース | 223 | 蓄積済みの効果データをパラメータを変えて再採点 | 参考資料 | 4.12 |
| 94 | `scripts/evaluate_audio_retrieval.py` | Python ソース | 129 | 歌詞のみ検索と統合検索の再現率を比較評価 | 参考資料 | 4.12 |
| 95 | `scripts/export_audio_evaluation_samples.py` | Python ソース | 214 | 保存済みクエリベクトルを評価用 JSON に書出し | 参考資料 | 4.12 |
| 96 | `scripts/feature_builder_runner.py` | Python ソース | 329 | 旧方式の Spotify 同期・特徴量構築を手動実行 | 参考資料 | 4.12 |
| 97 | `scripts/gen_env_example.py` | Python ソース | 115 | 設定クラスから .env.example を生成・鮮度確認 | 参考資料 | 4.12 |
| 98 | `scripts/rebuild_vector_index.py` | Python ソース | 499 | 歌詞チャンクから Chroma 歌詞 collection を再構築 | 納品対象 | 4.12 |
| 99 | `scripts/serve_clap_embeddings.py` | Python ソース | 38 | CLAP 埋め込みサービスを uvicorn で起動 | 納品対象 | 4.12 |
| 100 | `scripts/smoke_audio_retrieval.py` | Python ソース | 140 | 音声ベクトル検索経路のスモーク（LLM 不使用） | 参考資料 | 4.12 |
| 101 | `start_llama_server_vulkan.bat` | スクリプト（BAT） | 43 | llama.cpp の LLM サーバーを 8080 で起動 | 納品対象 | 4.12 |
| 102 | `tests/README.ja.md` | ドキュメント | 65 | テストの概要と実行方法（日本語） | 参考資料 | 4.13 |
| 103 | `tests/README.md` | ドキュメント | 65 | テストの概要と実行方法（中国語） | 参考資料 | 4.13 |
| 104 | `tests/builders.py` | テスト | 148 | テストデータの生成関数（要求・候補など） | 参考資料 | 4.13 |
| 105 | `tests/conftest.py` | テスト | 17 | src/ を import パスに追加 | 参考資料 | 4.13 |
| 106 | `tests/contract/test_decide_contract.py` | テスト | 191 | decide 要求・応答と介入文脈の契約 | 参考資料 | 4.13 |
| 107 | `tests/integration/test_disabled_endpoints.py` | テスト | 37 | 移管済み 3 エンドポイントの 410 | 参考資料 | 4.13 |
| 108 | `tests/integration/test_effect_outcome_api.py` | テスト | 199 | 効果結果 API と一覧の結合テスト | 参考資料 | 4.13 |
| 109 | `tests/integration/test_effect_scores_api.py` | テスト | 148 | 効果スコアのデバッグ API の結合テスト | 参考資料 | 4.13 |
| 110 | `tests/integration/test_healthz.py` | テスト | 18 | ヘルスチェックとアプリのタイトル | 参考資料 | 4.13 |
| 111 | `tests/integration/test_recommendations_api.py` | テスト | 123 | decide・feedback API の結合テスト | 参考資料 | 4.13 |
| 112 | `tests/pytest.ini` | 設定ファイル | 8 | pytest・asyncio の設定 | 参考資料 | 4.13 |
| 113 | `tests/smoke/test_imports.py` | テスト | 5 | アプリケーションの import 可否 | 参考資料 | 4.13 |
| 114 | `tests/unit/test_ab_bucketing.py` | テスト | 242 | A/B 割当てと音声検索の群の配線 | 参考資料 | 4.13 |
| 115 | `tests/unit/test_ai_providers.py` | テスト | 116 | OpenAI 互換のチャット・埋め込みクライアント | 参考資料 | 4.13 |
| 116 | `tests/unit/test_audio_evaluation.py` | テスト | 89 | 歌詞のみと統合検索の比較評価 | 参考資料 | 4.13 |
| 117 | `tests/unit/test_audio_evaluation_cli.py` | テスト | 122 | 音声検索の評価スクリプトの CLI | 参考資料 | 4.13 |
| 118 | `tests/unit/test_audio_evaluation_export.py` | テスト | 71 | 評価標本の書出しスクリプト | 参考資料 | 4.13 |
| 119 | `tests/unit/test_audio_query_adapter.py` | テスト | 21 | 目標効果ごとの音声検索文 | 参考資料 | 4.13 |
| 120 | `tests/unit/test_candidate_filter.py` | テスト | 150 | アーティスト上限・除外・多様性制約 | 参考資料 | 4.13 |
| 121 | `tests/unit/test_chroma_collection_config.py` | テスト | 68 | Chroma collection の設定とメタデータ | 参考資料 | 4.13 |
| 122 | `tests/unit/test_chroma_model_consistency.py` | テスト | 147 | Chroma ストアの絞込み・次元数・厳格検証 | 参考資料 | 4.13 |
| 123 | `tests/unit/test_clap_embeddings_api.py` | テスト | 80 | CLAP 埋め込み API と設定の読込み | 参考資料 | 4.13 |
| 124 | `tests/unit/test_db_viewer_redaction.py` | テスト | 102 | DB ビューアのトークン伏字化 | 参考資料 | 4.13 |
| 125 | `tests/unit/test_effect_outcome_recorder.py` | テスト | 229 | 効果結果の記録・帯の導出・契約 | 参考資料 | 4.13 |
| 126 | `tests/unit/test_effect_score_service.py` | テスト | 321 | 効果スコアサービスと replay | 参考資料 | 4.13 |
| 127 | `tests/unit/test_effect_scoring.py` | テスト | 619 | 効果スコアの残差化・減衰・層・探索 | 参考資料 | 4.13 |
| 128 | `tests/unit/test_env_examples.py` | テスト | 73 | .env 設定例と生成結果の一致 | 参考資料 | 4.13 |
| 129 | `tests/unit/test_feedback_compat.py` | テスト | 66 | 互換サービスの操作種別変換と委譲 | 参考資料 | 4.13 |
| 130 | `tests/unit/test_feedback_recorder.py` | テスト | 58 | フィードバック記録の配線 | 参考資料 | 4.13 |
| 131 | `tests/unit/test_local_model_settings.py` | テスト | 51 | LLM・埋め込み設定と旧設定の優先順位 | 参考資料 | 4.13 |
| 132 | `tests/unit/test_orchestrator.py` | テスト | 362 | 推薦の統括処理（信頼度・縮退・介入） | 参考資料 | 4.13 |
| 133 | `tests/unit/test_query_snapshot.py` | テスト | 144 | クエリスナップショットの記録 | 参考資料 | 4.13 |
| 134 | `tests/unit/test_query_snapshot_schema_consistency.py` | テスト | 61 | クエリスナップショットの列定義の一致 | 参考資料 | 4.13 |
| 135 | `tests/unit/test_rag_query_builder.py` | テスト | 57 | RAG クエリ文の構築と LLM の代替 | 参考資料 | 4.13 |
| 136 | `tests/unit/test_reranker.py` | テスト | 1,001 | 再ランキング（嗜好・効果・探索・A/B） | 参考資料 | 4.13 |
| 137 | `tests/unit/test_retrieval.py` | テスト | 313 | 意味検索・スコア統合・メタデータ補完 | 参考資料 | 4.13 |
| 138 | `tests/unit/test_retrieval_context_builder_audio.py` | テスト | 198 | 検索文脈構築と音声埋め込みキャッシュ | 参考資料 | 4.13 |
| 139 | `tests/unit/test_retrieval_snapshot.py` | テスト | 260 | 検索スナップショットの記録内容 | 参考資料 | 4.13 |
| 140 | `tests/unit/test_retrieval_snapshot_schema_consistency.py` | テスト | 83 | 検索スナップショットの列定義の一致 | 参考資料 | 4.13 |
| 141 | `tests/unit/test_settings_metadata.py` | テスト | 151 | 全設定項目の画面用メタデータ | 参考資料 | 4.13 |
| 142 | `tests/unit/test_spotify_oauth.py` | テスト | 94 | OAuth の state・認可 URL・トークン取得元 | 参考資料 | 4.13 |
| 143 | `tests/unit/test_stage_timing.py` | テスト | 60 | 段階ごとの所要時間の計測 | 参考資料 | 4.13 |
| 144 | `tests/unit/test_token_repository.py` | テスト | 78 | トークン期限とメモリへの退避 | 参考資料 | 4.13 |
| 145 | `tests/unit/test_track_effect_event_repository_queries.py` | テスト | 70 | 集計 SQL の NULL パラメータの型変換 | 参考資料 | 4.13 |
| 146 | `tool/settings_ui/README.ja.md` | ドキュメント | 77 | 設定エディタの説明（日本語） | 参考資料 | 4.14 |
| 147 | `tool/settings_ui/README.md` | ドキュメント | 77 | 設定エディタの説明（中国語） | 参考資料 | 4.14 |
| 148 | `tool/settings_ui/app.py` | Python ソース | 886 | Gradio 画面の構築・起動（127.0.0.1:7860） | 納品対象 | 4.14 |
| 149 | `tool/settings_ui/checks.py` | Python ソース | 275 | DB／Chroma／LLM／埋め込み等の接続チェック | 納品対象 | 4.14 |
| 150 | `tool/settings_ui/env_file.py` | Python ソース | 214 | .env の記述を保つ解析と書換え | 納品対象 | 4.14 |
| 151 | `tool/settings_ui/field_text.py` | Python ソース | 1,722 | 設定項目の日本語・英語の説明文 | 納品対象 | 4.14 |
| 152 | `tool/settings_ui/i18n.py` | Python ソース | 814 | 画面文言の日中英 3 言語リソース | 納品対象 | 4.14 |
| 153 | `tool/settings_ui/pyproject.toml` | 設定ファイル | 27 | 独立した uv プロジェクトの定義 | 納品対象 | 4.14 |
| 154 | `tool/settings_ui/rules.py` | Python ソース | 222 | 項目間の整合チェックと実験概要 | 納品対象 | 4.14 |
| 155 | `tool/settings_ui/schema.py` | Python ソース | 168 | 本体の設定定義から画面項目を生成 | 納品対象 | 4.14 |
| 156 | `tool/settings_ui/service.py` | Python ソース | 867 | 有効値判定・検証・保存・バックアップ・監査 | 納品対象 | 4.14 |
| 157 | `tool/settings_ui/settings_ui_start.bat` | スクリプト（BAT） | 6 | 設定エディタの起動 | 納品対象 | 4.14 |
| 158 | `tool/settings_ui/tests/test_env_file.py` | テスト | 85 | .env 読込みのテスト（8 件） | 参考資料 | 4.14 |
| 159 | `tool/settings_ui/tests/test_env_writer.py` | テスト | 155 | .env 書換えのテスト（17 件） | 参考資料 | 4.14 |
| 160 | `tool/settings_ui/tests/test_i18n.py` | テスト | 132 | 3 言語文言と言語別画面のテスト（10 件） | 参考資料 | 4.14 |
| 161 | `tool/settings_ui/tests/test_p3.py` | テスト | 280 | 接続チェック・プリセット・復元のテスト（21 件） | 参考資料 | 4.14 |
| 162 | `tool/settings_ui/tests/test_rules.py` | テスト | 207 | 項目間規則のテスト（20 件） | 参考資料 | 4.14 |
| 163 | `tool/settings_ui/tests/test_save.py` | テスト | 251 | 差分・保存・拒否条件のテスト（23 件） | 参考資料 | 4.14 |
| 164 | `tool/settings_ui/tests/test_schema_and_app.py` | テスト | 413 | スキーマ生成と画面動作のテスト（27 件） | 参考資料 | 4.14 |
| 165 | `tool/settings_ui/tests/test_service.py` | テスト | 238 | 取得元判定とマスクのテスト（26 件） | 参考資料 | 4.14 |
| 166 | `tool/settings_ui/uv.lock` | ロックファイル | 3,694 | 設定エディタの依存固定（111 件） | 納品対象 | 4.14 |
| 167 | `tool/lyric_vdb_builder/.env.example` | 設定ファイル | 37 | DB ツールの環境変数の汎用雛形 | 納品対象 | 4.15 |
| 168 | `tool/lyric_vdb_builder/.env.local.example` | 設定ファイル | 46 | Ollama 構成の環境変数雛形 | 納品対象 | 4.15 |
| 169 | `tool/lyric_vdb_builder/.env.openai.example` | 設定ファイル | 54 | OpenAI 構成の環境変数雛形 | 納品対象 | 4.15 |
| 170 | `tool/lyric_vdb_builder/README.ja.md` | ドキュメント | 447 | DB ツールの説明（日本語） | 参考資料 | 4.15 |
| 171 | `tool/lyric_vdb_builder/README.md` | ドキュメント | 447 | DB ツールの説明（中国語） | 参考資料 | 4.15 |
| 172 | `tool/lyric_vdb_builder/backend/app/__init__.py` | Python ソース | 1 | パッケージ宣言 | 納品対象 | 4.15 |
| 173 | `tool/lyric_vdb_builder/backend/app/config.py` | Python ソース | 69 | Web コンソールの設定読込み | 納品対象 | 4.15 |
| 174 | `tool/lyric_vdb_builder/backend/app/db_store.py` | Python ソース | 995 | music スキーマへの取込み・参照 SQL | 納品対象 | 4.15 |
| 175 | `tool/lyric_vdb_builder/backend/app/main.py` | Python ソース | 486 | Web コンソールの FastAPI（25 ルート） | 納品対象 | 4.15 |
| 176 | `tool/lyric_vdb_builder/backend/app/spotify.py` | Python ソース | 114 | Spotify OAuth（PKCE）と Web API 呼出し | 納品対象 | 4.15 |
| 177 | `tool/lyric_vdb_builder/backend/db/postgres/alembic.ini` | 設定ファイル | 37 | DB ツール用 Alembic の設定 | 納品対象 | 4.15 |
| 178 | `tool/lyric_vdb_builder/backend/db/postgres/alembic/env.py` | マイグレーション | 66 | Alembic 実行環境（接続先の決定） | 納品対象 | 4.15 |
| 179 | `tool/lyric_vdb_builder/backend/db/postgres/alembic/script.py.mako` | マイグレーション | 26 | リビジョンの雛形 | 納品対象 | 4.15 |
| 180 | `tool/lyric_vdb_builder/backend/db/postgres/alembic/versions/20260824_0001_init_main_db.py` | マイグレーション | 147 | music スキーマ一括作成のリビジョン | 納品対象 | 4.15 |
| 181 | `tool/lyric_vdb_builder/backend/db/postgres/init/001_schema.sql` | SQL | 339 | music スキーマの DDL（14 表） | 納品対象 | 4.15 |
| 182 | `tool/lyric_vdb_builder/backend/scripts/__init__.py` | Python ソース | 1 | パッケージ宣言 | 納品対象 | 4.15 |
| 183 | `tool/lyric_vdb_builder/backend/scripts/build_lyrics_chunks.py` | Python ソース | 342 | 歌詞のチャンク分割 | 納品対象 | 4.15 |
| 184 | `tool/lyric_vdb_builder/backend/scripts/sync_chroma_embeddings.py` | Python ソース | 705 | 埋め込み計算と Chroma への同期 | 納品対象 | 4.15 |
| 185 | `tool/lyric_vdb_builder/docker-compose.chroma.local.yml` | Docker Compose | 20 | ローカル LLM 用 Chroma（8100）の定義 | 納品対象 | 4.15 |
| 186 | `tool/lyric_vdb_builder/docker-compose.chroma.yml` | Docker Compose | 19 | OpenAI 用 Chroma（8000）の定義 | 納品対象 | 4.15 |
| 187 | `tool/lyric_vdb_builder/docker-compose.postgres.yml` | Docker Compose | 27 | PostgreSQL 16（5431）の定義 | 納品対象 | 4.15 |
| 188 | `tool/lyric_vdb_builder/frontend/app.js` | JavaScript | 312 | Dashboard（Spotify・LRCLIB 操作） | 納品対象 | 4.15 |
| 189 | `tool/lyric_vdb_builder/frontend/db.html` | HTML | 51 | DB Console 画面 | 納品対象 | 4.15 |
| 190 | `tool/lyric_vdb_builder/frontend/db.js` | JavaScript | 110 | DB Console の操作 | 納品対象 | 4.15 |
| 191 | `tool/lyric_vdb_builder/frontend/index.html` | HTML | 75 | Dashboard 画面 | 納品対象 | 4.15 |
| 192 | `tool/lyric_vdb_builder/frontend/styles.css` | CSS | 190 | 3 画面共通のスタイル | 納品対象 | 4.15 |
| 193 | `tool/lyric_vdb_builder/frontend/vector_db.html` | HTML | 56 | Vector DB Console 画面 | 納品対象 | 4.15 |
| 194 | `tool/lyric_vdb_builder/frontend/vector_db.js` | JavaScript | 97 | 埋め込み同期・参照の操作 | 納品対象 | 4.15 |
| 195 | `tool/lyric_vdb_builder/pyproject.toml` | 設定ファイル | 18 | 独立した uv プロジェクトの定義 | 納品対象 | 4.15 |
| 196 | `tool/lyric_vdb_builder/tests/__init__.py` | テスト | 1 | テストパッケージ宣言 | 参考資料 | 4.15 |
| 197 | `tool/lyric_vdb_builder/tests/local_embedding_contract.py` | テスト | 132 | 埋め込み設定と契約のテスト（5 件） | 参考資料 | 4.15 |
| 198 | `tool/lyric_vdb_builder/uv.lock` | ロックファイル | 2,608 | DB ツールの依存固定（96 件） | 納品対象 | 4.15 |
| 199 | `.env.example` | 設定ファイル | 533 | 全キーの既定値と説明（自動生成、全行コメント） | 納品対象 | 4.16 |
| 200 | `.env.local.example` | 設定ファイル | 113 | 完全ローカル（Ollama）構成のひな形 | 納品対象 | 4.16 |
| 201 | `.env.openai.example` | 設定ファイル | 95 | OpenAI API 構成のひな形 | 納品対象 | 4.16 |
| 202 | `.gitignore` | 設定ファイル | 18 | Git 管理対象外の指定 | 参考資料 | 4.16 |
| 203 | `CHANGELOG.md` | ドキュメント | 184 | 変更履歴（2026-08-12 で更新停止） | 参考資料 | 4.16 |
| 204 | `README.md` | ドキュメント | 376 | サービス概要・起動・マイグレーション手順（英語） | 参考資料 | 4.16 |
| 205 | `pyproject.toml` | 設定ファイル | 44 | プロジェクト定義と依存（extras：clap、dev） | 納品対象 | 4.16 |
| 206 | `tool/README.ja.md` | ドキュメント | 10 | tool 配下ツールの索引（日本語） | 参考資料 | 4.16 |
| 207 | `tool/README.md` | ドキュメント | 10 | tool 配下ツールの索引（中国語） | 参考資料 | 4.16 |
| 208 | `uv.lock` | ロックファイル | 3,457 | 依存パッケージのバージョン固定（123 件） | 納品対象 | 4.16 |

合計：208 ファイル、45,433 行（納品対象 134 ファイル、参考資料 74 ファイル）

---

## 第 4 章　モジュール別説明

各節は、(1) 概要、(2) ファイル別説明、(3) 取り扱うデータ、(4) 関連テスト・検証ツールの順に記載する。行数は基準コミット時点の値である（版数 1.1 で変更したファイルは変更後の作業ツリーの値）。

### 4.1 エントリポイントと HTTP ルート：`app/main.py`、`app/static/`、パッケージ宣言

#### (1) パッケージ概要

| 項目 | 内容 |
|---|---|
| 目的 | FastAPI アプリケーション `app` を生成し、推薦・フィードバック・効果観測の受付、Spotify 認可、デバッグ参照の各 HTTP ルートを登録する。あわせて、ブラウザ用のデバッグ画面 2 種（ダッシュボード、DB ビューア）を配信する |
| ファイル数／行数 | 5 ファイル／2,295 行（`app/main.py` 356 行、`app/static/dashboard.html` 1,210 行、`app/static/db_viewer.html` 719 行、`app/__init__.py` 1 行、`__init__.py` 9 行） |
| 最終変更コミット | `80e7ba9`（2026-10-05）。`app/main.py` は `cca7ae8`（2026-08-03） |
| 呼び出し元 | ASGI サーバー（`recommender_start.bat` の `uv run python -m uvicorn tan_recommender.app.main:app --host 127.0.0.1 --port 18090 --reload --reload-include .env`。`README.md` にも同等の起動例がある）、テスト（`tests/integration/` の 5 ファイルと `tests/smoke/test_imports.py` が `tan_recommender.app.main.app` を直接使用）。HTTP の呼び出し元は TAN_mimamori（`/v1/recommendations/*`、`/v1/spotify/player-token`、`/v1/spotify/login`）と、本節の 2 画面 |
| 永続化先 | 直接は行わない。書込み・参照はサービス層とリポジトリに委譲する（4.3〜4.5、4.9 を参照） |
| 外部通信 | 直接は行わない。ただし、モジュール読込み時に生成するサービスのインスタンスが Chroma へ接続する（下記「モジュール読込み時の処理」を参照）。ルート経由で Spotify Accounts（トークン交換・更新）、OpenAI 互換 API（埋め込み・LLM）、Chroma、PostgreSQL への通信が発生する（第 5.2 節を参照） |
| 主な設定 | `app/main.py` は設定値を直接参照しない。読込み時に生成するサービスが `CHROMA_HOST`、`CHROMA_PORT`、`CHROMA_PERSIST_PATH`、`CHROMA_COLLECTION`、`AUDIO_RETRIEVAL_ENABLED` 等を参照し、Spotify 認可のルートが `SPOTIFY_CLIENT_ID`、`SPOTIFY_CLIENT_SECRET`、`SPOTIFY_REDIRECT_URI`、`SPOTIFY_SCOPE`、`SPOTIFY_ACCOUNTS_BASE_URL`、`SPOTIFY_TOKEN` を参照する。待受けアドレス・ポートは起動コマンドで指定する（既定 `127.0.0.1:18090`）。詳細は第 6 章を参照 |

#### モジュール読込み時の処理

`app/main.py` は `lifespan` を定義せず、起動・停止時の処理を持たない。その代わり、モジュールの読込み時に次のインスタンスを生成し、全リクエストで共有する。

| 変数 | 生成するインスタンス | 読込み時に発生する処理 |
|---|---|---|
| `recommendation_service` | `RecommendationServiceCompat`（4.7） | 内部で `RecommendationOrchestrator` を生成する。その中の `SemanticRetriever` が `ChromaTrackVectorStore` を 1 個（`AUDIO_RETRIEVAL_ENABLED=true` かつ音声の重みが正の場合は 2 個）生成する |
| `track_effect_event_repository` | `TrackEffectEventRepository` | なし |
| `effect_score_service` | `EffectScoreService` | なし |
| `dashboard_summary_service` | `DashboardSummaryService`（4.5） | `ChromaTrackVectorStore` を 1 個生成する |
| `db_viewer_service` | `DbViewerService`（4.5） | `ChromaTrackVectorStore` を 1 個生成する |

`ChromaTrackVectorStore` は生成時に、`CHROMA_HOST` が設定されていれば `chromadb.HttpClient` で Chroma サーバーに接続し（chromadb 1.5.9 はクライアント生成時にテナント・データベースの確認要求を送る）、未設定なら `CHROMA_PERSIST_PATH` のローカル永続化ディレクトリを開く。いずれも続けて `get_or_create_collection()` を呼ぶため、コレクションが無ければ作成する。接続や検証に失敗した場合は例外を握りつぶして ERROR ログを出力し、そのインスタンスを利用不可（`available=false`）としてアプリケーションの起動を続行する（4.8 を参照）。したがって、Chroma が停止していても本アプリは起動し、`/healthz` は 200 を返す。

#### エンドポイントの構成

| 区分 | パス | 本数 | 処理の委譲先 |
|---|---|---|---|
| 稼働確認 | `GET /healthz` | 1 | なし（固定応答） |
| デバッグ画面 | `GET /dashboard`、`GET /db-viewer` | 2 | `app/static/*.html` を `FileResponse` で返す |
| 推薦・観測の受付 | `POST /v1/recommendations/decide`、`/feedback`、`/effect-outcome` | 3 | `RecommendationServiceCompat`（4.7） |
| Spotify 認可 | `GET /v1/spotify/login`、`/callback`、`/player-token`、`/status` | 4 | `SpotifyOAuthService`、`oauth_state_store`（4.4） |
| デバッグ参照 | `GET /v1/debug/dashboard/summary`、`/v1/debug/db/tables`、`/v1/debug/db/table/{table_name}`、`/v1/debug/chroma/rows`、`/v1/debug/effect-outcomes`、`/v1/debug/effect-scores` | 6 | `DashboardSummaryService`、`DbViewerService`（4.5）、`TrackEffectEventRepository`（4.9）、`EffectScoreService`（4.3.2） |
| 無効化済み（常に 410） | `POST /v1/users/{driver_id}/spotify/sync`、`POST /v1/debug/users/{driver_id}/spotify/sync`、`POST /v1/track-features/build` | 3 | なし |

このほか FastAPI 既定の `/openapi.json`、`/docs`、`/docs/oauth2-redirect`、`/redoc` が公開される。全一覧は第 5.1 節を参照。いずれのルートにも認証・認可の仕組みはなく、CORS も設定していない。

#### エラー応答の形式

| 発生条件 | HTTP ステータス | 応答本文 |
|---|---|---|
| リクエストの検証エラー（`RequestValidationError`） | 422 | FastAPI 既定の `{"detail": [{"type", "loc", "msg", "input", ...}]}`。独自の例外ハンドラーは登録していないため、入力値（`input`）も応答に含まれる |
| ルート内で送出した `HTTPException`（400／503） | 400／503 | `{"detail": "文字列"}`。`/effect-outcome` の 503 のみ `{"detail": {"code": "EFFECT_OUTCOME_STORAGE_UNAVAILABLE", "message"}}` |
| 無効化済みルート | 410 | `{"detail": {"code": "INGEST_MOVED_TO_EXTERNAL_PIPELINE", "endpoint", "message", "action"}}` |
| `DbViewerService` が送出する `HTTPException` | 400／503 | `{"detail": "文字列"}`。許可リスト外のテーブル名は 400、DB 読取りの失敗は 503（例外メッセージをそのまま `detail` に入れる） |
| 未処理の例外 | 500 | Starlette 既定のテキスト応答 `Internal Server Error` |

---

#### (2) ファイル別説明

##### ① `app/main.py`（356 行）

| 項目 | 内容 |
|---|---|
| 役割 | アプリケーションのエントリポイント。FastAPI インスタンス `app`（タイトル `EOS Music Recommender Service`）を生成し、全 23 ルートのうち FastAPI 既定の 4 本を除く 19 本をデコレーターで直接定義する（`APIRouter` は使わない） |
| 主要な公開要素 | `app`、モジュール変数 `recommendation_service`、`track_effect_event_repository`、`effect_score_service`、`dashboard_summary_service`、`db_viewer_service`、`dashboard_html`、`db_viewer_html`（HTML のパス）、各ルート関数、`_ingest_disabled_detail()` |
| 処理概要 | ・`GET /healthz`：常に `{"status": "ok"}` を返す。DB、Chroma、埋め込み・LLM の状態は確認しない<br>・`GET /dashboard`、`GET /db-viewer`：`app/static/` の HTML を返す。どちらも `include_in_schema=False` のため OpenAPI 定義には現れない<br>・`POST /v1/recommendations/decide`：`RecommendationDecideRequest` を受け取り、`recommendation_service.decide()` の結果を返す<br>・`POST /v1/recommendations/feedback`：`RecommendationFeedbackRequest` を受け取り、`recommendation_service.ingest_feedback()` の結果を返す<br>・`POST /v1/recommendations/effect-outcome`：`RecommendationEffectOutcomeRequest` を受け取り、`recommendation_service.ingest_effect_outcome()` の結果を返す。`play_session_id` について冪等<br>・`GET /v1/spotify/login`：入力 `driver_id`（既定 `driver_001`、1 文字以上）、`return_url`（任意）。`SpotifyOAuthService.build_authorization_url()` で Spotify の認可 URL を作り、302 でリダイレクトする<br>・`GET /v1/spotify/callback`：入力 `code`、`state`、`error`。`state` をプロセス内の `oauth_state_store` と照合して消費し、`exchange_code()` でトークンを取得・保存する。`return_url` があればそこへ 302、無ければ「認可完了」の固定 HTML を返し、応答ヘッダー `X-Spotify-Token-Expires-In` に有効秒数を付ける<br>・`GET /v1/spotify/player-token`：入力 `driver_id`（既定 `driver_001`）。`get_player_token()` の結果（`SpotifyPlayerTokenResponse`。アクセストークンを含む）を返す<br>・`GET /v1/spotify/status`：同じく `get_player_token()` を呼び、トークン値を除いた認可状態（`authorized`、`scope`、`expires_in`）を返す<br>・`GET /v1/debug/dashboard/summary`：入力 `driver_id`（任意）。`DashboardSummaryService.get_summary()` の結果を返す<br>・`GET /v1/debug/db/tables`、`GET /v1/debug/db/table/{table_name}`（`limit` 1〜500、既定 100、`offset` 0 以上）、`GET /v1/debug/chroma/rows`（`limit` 1〜200、既定 50、`offset`、`include_embeddings` 既定 false）：`DbViewerService` に委譲する<br>・`GET /v1/debug/effect-outcomes`：入力 `driver_id`（任意）、`limit`（1〜500、既定 50）。`TrackEffectEventRepository` から総件数、直近のイベント、評価区分の分布、baseline band の統計を取得して返す<br>・`GET /v1/debug/effect-scores`：入力 `track_ids`（複数指定可、既定は空）、`driver_id`（任意）。`EffectScoreService.score()` の結果と、適用中のパラメーター 11 項目（`window_days`、`half_life_days`、`shrinkage_k`、`grade_threshold`、`residualize_min_n`、`layer_prior_track`／`artist`／`genre`、`layer_credibility_k`、`personal_k`、`explore_c`）、層別の根拠、トレースを返す<br>・`POST /v1/users/{driver_id}/spotify/sync`、`POST /v1/debug/users/{driver_id}/spotify/sync`、`POST /v1/track-features/build`：要求本文を検証した後、内容にかかわらず 410（`INGEST_MOVED_TO_EXTERNAL_PIPELINE`）を返す |
| 主な判定規則 | ・`/v1/spotify/callback`：`error` があれば 400（`Spotify authorization failed: {error}`）、`code` が無ければ 400、`state` が未登録・使用済みなら 400（`invalid OAuth state`）<br>・Spotify のクライアント ID／シークレット未設定（`SpotifyOAuthConfigError`）は `/login`、`/callback` とも 503。トークン交換の通信失敗（`httpx.HTTPError`）は 503、トークン保存時の DB 例外（`SQLAlchemyError`）は「トークン保存先が初期化されていない」旨の 503<br>・`/effect-outcome`：保存時の `SQLAlchemyError` を 503（`EFFECT_OUTCOME_STORAGE_UNAVAILABLE`）に変換する。送信側が状態コードで再送を判断するため、成功として扱わない |
| 依存 | `schemas.recommender_service_models`、`schemas.spotify_auth_models`、`schemas.sync_models`、`app.schemas.*`（6 ファイル）、`compatibility.api_compat.recommendation_service`、`application.dashboard.db_viewer_service`、`application.dashboard.summary_service`、`application.spotify_oauth`、`application.recommendation_v2.effect_score_service`、`infrastructure.repositories.track_effect_event_repository`、FastAPI、httpx（例外型のみ）、SQLAlchemy（例外型のみ） |
| 永続化 | 直接は行わない。`/v1/spotify/callback` 経由で `music_spotify_token`、`/v1/recommendations/*` 経由でフィードバック・効果観測・スナップショット系テーブルに書き込まれる（4.3、4.9 を参照） |
| 外部通信 | 直接は行わない（上記「モジュール読込み時の処理」を参照） |
| 障害時の挙動 | 上記の判定規則以外の例外（`/decide`、`/feedback`、`/player-token`、`/status`、`/effect-outcomes`、`/effect-scores` 内の例外）は捕捉せず、500 となる |
| 認証・認可 | ミドルウェア（`add_middleware`）、認証用の依存関数、CORS 設定のいずれも登録していない（実行時の `app.user_middleware` は空）。したがって、Spotify のアクセストークンを返す `/v1/spotify/player-token`、DB とベクトルストアの中身を返す `/v1/debug/*` を含め、すべてのルートは到達できる呼び出し元であれば認証なしで呼び出せる |
| 備考 | ・FastAPI の既定設定のままインスタンスを生成しているため、`/docs`、`/redoc`、`/openapi.json` も公開される<br>・例外ハンドラーを登録していないため、検証エラーは FastAPI 既定の 422 となる（`docs/product/api-guide.ja.md` の記載と一致する）<br>・ログ設定（`logging` の構成）を行わない。ログの出力形式は uvicorn の既定に従う<br>・`oauth_state_store` はプロセス内メモリで、`state` に有効期限はない（消費されない `state` は残り続ける）。複数ワーカーで起動した場合、`/login` と `/callback` が別ワーカーに振り分けられると `invalid OAuth state` となる<br>・`/v1/spotify/login` の `return_url` は検証せずに保持し、`/callback` でそのままリダイレクト先に使う<br>・無効化済み 3 ルートの応答モデル（`SpotifySyncResponse`、`SpotifySyncDebugResponse`、`TrackFeatureBuildResponse`）は OpenAPI 定義上に残っているが、実際には返されない<br>・起動コマンドは `--host 127.0.0.1` を指定しており、既定ではローカルホストからのみ到達できる |

##### ② `app/static/dashboard.html`（1,210 行）

| 項目 | 内容 |
|---|---|
| 役割 | ブラウザで動作するデバッグ用ダッシュボード（HTML／CSS／JavaScript を 1 ファイルに含む）。DB・特徴量・ベクトルストアの件数、運転者の Spotify 認可状態とフィードバック件数を定期表示し、推薦・フィードバックの試験送信を行う。画面の文言は主に中国語と英語 |
| 配信方法 | 静的ファイルのマウント（`StaticFiles`）は使っていない。`app/main.py` の `GET /dashboard` が `FileResponse` で返す |
| 入力 | 画面上の入力：API Base URL（初期値は画面の配信元 `window.location.origin`）、Driver ID（初期値 `driver_001`）、自動更新の秒数（初期値 10、3〜120 に丸める）、Spotify Sync／TrackFeature Build の各パラメーター、decide 要求とフィードバック要求の JSON（編集可能な見本を自動生成する） |
| 呼び出す API | `GET /healthz`、`GET /v1/debug/dashboard/summary?driver_id=…`（読込み時と、以後 10 秒ごとの定期取得）、`POST /v1/recommendations/decide`、`POST /v1/recommendations/feedback`、`POST /v1/debug/users/{driver_id}/spotify/sync`、`POST /v1/track-features/build`。ボタン操作で `GET /v1/spotify/login?driver_id=…&return_url=（現在の画面 URL）` と `GET /db-viewer` を別タブで開く |
| 処理概要 | ・読込み時に `/healthz` と集計 API を並行して呼び、件数（カタログ曲数、特徴量の状態別件数と準備完了率、ベクトル登録件数、運転者のイベント件数・直近 7 日件数・正負スコア件数・最新イベント時刻）、ベクトルストアの接続先・コレクション名・初期化エラー、使用中の埋め込み・LLM モデル名を表示する<br>・「Run Decide」は編集した JSON を `/decide` に送り、応答全体を表示する。「填充首个推荐 track_id」で先頭の推薦曲をフィードバック要求に転記できる<br>・「Send Feedback」は JSON を `/feedback` に送る<br>・API ごとの呼出し回数、失敗回数、平均・95 パーセンタイルの応答時間を画面内（JavaScript の変数）で集計して表示する。サーバー側の指標ではない |
| 外部通信 | なし。外部のスクリプト・スタイルシート・フォントは読み込まない。通信先は API Base URL 欄の値（既定は配信元）のみ |
| 永続化 | なし。入力値・応答・集計値は JavaScript の変数と画面要素にのみ保持し、ブラウザのストレージ（`localStorage` 等）や Cookie には保存しない |
| 表示する個人データ | 運転者 ID、Spotify 認可の有無・トークンの期限切れ有無・残り秒数、運転者別のイベント件数とスコア件数、decide・フィードバックの要求と応答（状態要約、心拍数・ストレスの値や変化量を含む JSON） |
| 備考 | ・「Run Sync」と「Run Build」が呼ぶ 2 つの API は現在常に 410 を返すため、これらの操作は必ず失敗表示になる<br>・decide の見本 JSON は `driving_summary.local_time` に ISO 8601 形式の日時を入れる（API ガイドの例は `HH:MM`）。`local_time` は文字列として受け付けられる<br>・API Base URL に配信元と異なるオリジンを指定した場合、本アプリは CORS 応答ヘッダーを返さないため、ブラウザの同一オリジン制約により応答を読み取れない |

##### ③ `app/static/db_viewer.html`（719 行）

| 項目 | 内容 |
|---|---|
| 役割 | ブラウザで動作する DB・ベクトルストアの閲覧画面（HTML／CSS／JavaScript を 1 ファイルに含む）。許可リスト内の PostgreSQL テーブルの行と、Chroma コレクションのレコードをページ単位で表示する |
| 配信方法 | `app/main.py` の `GET /db-viewer` が `FileResponse` で返す |
| 入力 | 画面上の入力：API Base URL（初期値は配信元）、既定の 1 ページ件数（初期値 50、1〜200）、テーブル名（選択式）、`limit`（1〜500）、`offset`、Chroma の `limit`（1〜200）・`offset`・埋め込みの表示有無 |
| 呼び出す API | `GET /v1/debug/db/tables`、`GET /v1/debug/db/table/{table_name}?limit=…&offset=…`、`GET /v1/debug/chroma/rows?limit=…&offset=…&include_embeddings=…`。ボタン操作で `GET /dashboard` を別タブで開く |
| 処理概要 | ・読込み時にテーブル一覧（6 テーブルと各件数）、先頭テーブルの行、Chroma のレコードを順に取得して表示する<br>・PostgreSQL の行は先頭行の列名を見出しとし、各値を最大 280 文字に切り詰めて表で表示する。Chroma のレコードは track_id、文書（`document`）、メタデータ、埋め込みの次元数、先頭 8 次元のプレビューを表示する<br>・応答 JSON 全体を読取り専用のテキスト欄にも表示する<br>・前後ページの移動は `offset` を `limit` 分だけ増減させて再取得する |
| 外部通信 | なし。外部のスクリプト等は読み込まない |
| 永続化 | なし。ブラウザのストレージや Cookie には保存しない |
| 表示する個人データ | 許可リスト内のテーブルの全列。運転者 ID と楽曲ごとの行動イベント（`music_user_track_event`）、運転者別の楽曲スコア（`music_user_track_score`）、フィードバック（`music_recommendation_feedback`：心拍数・ストレス・感情スコアの変化量、再生位置を含む）、Spotify トークン（`music_spotify_token`：運転者 ID、スコープ、有効期限。`access_token` と `refresh_token` はサーバー側で `***redacted***` に置き換えられる） |
| 備考 | ・表のセルや `<option>` の生成時に、DB と Chroma から取得した値を HTML エスケープせずに `innerHTML` へ埋め込む<br>・許可リストと秘匿列の置換はサーバー側（`application/dashboard/db_viewer_service.py`、4.5）で行い、本画面は制御しない |

##### ④ `app/__init__.py`（1 行）

`tan_recommender.app` をパッケージとして宣言するためのファイル。内容は docstring 1 行（`"""FastAPI app package."""`）のみで、処理は持たない。

##### ⑤ `__init__.py`（9 行）

`tan_recommender` パッケージの宣言ファイル。docstring のみで、実行されるコードはない。docstring には、設定は `infrastructure.settings`（pydantic-settings）が `.env` を実環境変数より低い優先度で読み込むこと、`uvicorn --reload` の再起動時に `.env` の変更が反映されなくなるため、ここで `load_dotenv` を呼んではならないことが記されている。

---

#### (3) 本パッケージが取り扱うデータ

| データ | 区分 | 保存先 | 備考 |
|---|---|---|---|
| 運転者 ID（`driver_id`） | 個人を識別し得る情報 | 本層では保存しない（リポジトリで保存） | `/v1/recommendations/*` の要求本文、`/v1/spotify/*`・`/v1/debug/*` のクエリまたはパスに含まれる。ダッシュボード・DB ビューアに表示する |
| 状態要約（感情・疲労・ストレスのスコア、心拍数）とその変化量 | 生体由来データ | 本層では保存しない | `/decide`、`/feedback` の入力。変化量は `music_recommendation_feedback` に保存され、DB ビューアで表示できる |
| Fusion 平均、効果量（`oriented_gain`）、評価区分 | 生体由来データ（集計値） | 本層では保存しない（`music_track_effect_event`） | `/effect-outcome` の入力、`/v1/debug/effect-outcomes` の応答に含まれる |
| 運転状況（道路種別、交通量、速度、連続運転時間、天候、車室モード、現地時刻） | 運転状況 | 本層では保存しない | `/decide` の入力 |
| 音楽の嗜好（好み・苦手なジャンル、なじみのアーティスト） | 個人の嗜好 | 本層では保存しない | `/decide` の入力 |
| 楽曲ごとの行動イベント、運転者別の楽曲スコア | 利用履歴 | 参照のみ | `/v1/debug/db/table/*` の応答、ダッシュボードの件数表示 |
| Spotify アクセストークン | 認証情報・トークン | 本層では保存しない（`music_spotify_token`） | `/v1/spotify/player-token` の応答本文で返す。DB ビューアではサーバー側で伏せ字にする |
| OAuth の認可コード・`state` | 認証情報・トークン | `state` はプロセス内メモリ（`oauth_state_store`） | `/v1/spotify/callback` のクエリ |
| `return_url` | 一般情報 | プロセス内メモリ（`oauth_state_store`） | |
| Chroma の接続先・永続化パス、初期化エラー文、使用モデル名 | 運用情報 | 参照のみ | ダッシュボード・DB ビューアと `/v1/debug/*` の応答に含まれる |
| 楽曲 ID、推薦結果、Chroma の文書・メタデータ・埋め込み | 一般情報 | 参照のみ | |

本層のファイルはログを出力しない（ログ出力はサービス層以下で行う）。ただし、uvicorn のアクセスログは既定で有効であり、要求行をクエリ文字列付きで出力するため、`driver_id`、`return_url`、`/v1/spotify/callback` の `code`・`state` がアクセスログに記録される。いずれのルートにも認証・認可の仕組みはない。

#### (4) 関連テスト・検証ツール
- `tests/integration/test_healthz.py`（2 件）：`GET /healthz` が 200 と `{"status": "ok"}` を返すこと、`app.title` を確認する
- `tests/smoke/test_imports.py`（1 件）：`app.main` が読み込めることと `app.title` を確認する
- `tests/integration/test_disabled_endpoints.py`（3 件）：無効化済み 3 ルートが 410 と `INGEST_MOVED_TO_EXTERNAL_PIPELINE` を返すことを確認する
- `tests/integration/test_recommendations_api.py`（5 件）：モジュール変数 `recommendation_service` の `decide()` をモックに差し替えて `/decide` の正常系と検証エラー（422）を確認する。`/feedback` の行動の対応付け（2 件）はモックを使わず、実際の記録処理（DB への書込み）を通して確認する
- `tests/integration/test_effect_outcome_api.py`（7 件）：`/effect-outcome` の受付、重複、DB 失敗時の 503、契約違反の拒否、`/v1/debug/effect-outcomes` の応答と `limit` の検証を確認する
- `tests/integration/test_effect_scores_api.py`（6 件）：`/v1/debug/effect-scores` の応答（層別の根拠、パラメーター、トレース、空指定、`driver_id` 省略）と、`/decide` の処理に影響しないことを確認する
- `tests/unit/test_db_viewer_redaction.py`（2 件）：DB ビューアの API が `music_spotify_token` のトークン列を伏せ字にすることを確認する（4.5 を参照）
- Spotify 認可の 4 ルート、`/dashboard`、`/db-viewer`、`/v1/debug/dashboard/summary`、`/v1/debug/db/*`、`/v1/debug/chroma/rows` を HTTP 経由で検証するテストはない。2 つの HTML 画面を対象とするテストもない
- 検証ツール：`scripts/contract_smoke.py`、`scripts/contract_smoke_strict.py`（稼働中のサービスに HTTP で `/healthz`、`/decide`、`/feedback`、無効化済みルートの 410 等を確認する）、`scripts/decide_latency_probe.py`（`/decide` の応答時間計測）、`tool/settings_ui/checks.py`（`/healthz` の到達確認、コールバック URL のパスが `/v1/spotify/callback` かの確認）（4.12、4.14 を参照）。起動は `recommender_start.bat` で行う

---

### 4.2 スキーマ定義：`schemas/`、`app/schemas/`

#### (1) パッケージ概要

| 項目 | 内容 |
|---|---|
| 目的 | 公開 HTTP API の要求・応答の型と値域を Pydantic モデルで定義する。`schemas/` は推薦の中核（TAN_mimamori との送受信契約、Spotify 認可、旧取込み API）のモデル、`app/schemas/` はデバッグ用 API と無効化済み API の応答モデルを持つ。受信時の入力検証と応答の直列化に用いる |
| ファイル数／行数 | 13 ファイル／535 行（`schemas/` 6 ファイル 334 行、`app/schemas/` 7 ファイル 201 行） |
| 最終変更コミット | `b6594b7`（2026-09-01）。`app/schemas/` は `cca7ae8`（2026-08-03） |
| 呼び出し元 | `app/main.py`（全ルート）、`compatibility/api_compat/recommendation_service.py`、`application/recommendation_v2/`（`orchestrator.py`、`profile.py`、`rag_query_builder.py`、`audio_query_adapter.py`、`reranker.py`、`ab_bucketing.py`、`feedback_recorder.py`、`effect_outcome_recorder.py`）、`application/spotify_oauth.py`、`application/dashboard/`（`summary_service.py`、`db_viewer_service.py`）、`application/core/spotify_user_data_sync_service.py`、`infrastructure/repositories/`（`recommendation_feedback_repository.py`、`track_effect_event_repository.py`）、`scripts/feature_builder_runner.py`、テスト（`tests/builders.py` ほか） |
| 永続化先 | なし（型定義のみ。保存先は利用する側のモジュールで決まる。4.3、4.9 を参照） |
| 外部通信 | なし |
| 主な設定 | なし（設定値を参照しない） |

##### 契約文書との対応

本リポジトリには JSON Schema や OpenAPI の契約ファイルはない。外部向けの契約は `docs/product/api-guide.ja.md` が文章で説明し、正確な項目と制約は `schemas/recommender_service_models.py` を参照するよう記している。実行時の定義は `/openapi.json` で取得できる（第 5.1 節を参照）。

| 公開 API | 要求モデル | 応答モデル | 実装ファイル |
|---|---|---|---|
| `POST /v1/recommendations/decide` | `RecommendationDecideRequest` | `RecommendationDecideResponse` | `schemas/recommender_service_models.py` |
| `POST /v1/recommendations/feedback` | `RecommendationFeedbackRequest` | `RecommendationFeedbackResponse` | 同上 |
| `POST /v1/recommendations/effect-outcome` | `RecommendationEffectOutcomeRequest` | `RecommendationEffectOutcomeResponse` | 同上 |
| `GET /v1/spotify/player-token`、`/status` | — | `SpotifyPlayerTokenResponse`、`SpotifyTokenStatusResponse` | `schemas/spotify_auth_models.py` |
| `GET /v1/debug/dashboard/summary` | — | `DashboardSummaryResponse` | `app/schemas/dashboard_models.py` |
| `GET /v1/debug/db/*`、`/v1/debug/chroma/rows` | — | `DbViewerTablesResponse`、`DbViewerTableRowsResponse`、`DbViewerChromaRecordsResponse` | `app/schemas/db_viewer_models.py` |
| `GET /v1/debug/effect-outcomes` | — | `EffectOutcomeDebugResponse` | `app/schemas/effect_outcome_models.py` |
| `GET /v1/debug/effect-scores` | — | `EffectScoreDebugResponse` | `app/schemas/effect_score_models.py` |
| `POST /v1/users/{driver_id}/spotify/sync`（無効化済み） | `SpotifySyncRequest` | `SpotifySyncResponse` | `schemas/sync_models.py` |
| `POST /v1/debug/users/{driver_id}/spotify/sync`（無効化済み） | `SpotifySyncRequest` | `SpotifySyncDebugResponse` | `app/schemas/spotify_sync_debug_models.py` |
| `POST /v1/track-features/build`（無効化済み） | `TrackFeatureBuildRequest` | `TrackFeatureBuildResponse` | `app/schemas/track_feature_models.py` |

`schemas/recommender_service_models.py` の介入コンテキストと効果観測の 2 ブロックには、TAN_mimamori 側の同名モジュールに同じ定義の複製があり、両者を同時に変更しなければならない旨のコメントがある。

---

#### (2) ファイル別説明

##### ① `schemas/recommender_service_models.py`（251 行）

| 項目 | 内容 |
|---|---|
| 役割 | TAN_mimamori との送受信契約（推薦要求、行動フィードバック、効果観測）の要求・応答モデルを定義する |
| 主要な公開要素 | ・`RecommendationDecideRequest`（`/decide` の要求）：`request_id`、`context_id`、`driver_id`、`target_effect`（`calm_down`／`refresh_up`）、`event_type`（任意の文字列、既定 `manual_request`）、`safety_context`（`RecommenderSafetyContext`：`unsafe_scene` 既定 false、`avoid_high_arousal` 既定 false、`autoplay_allowed` 既定 true）、`music_preferences`（`MusicPreferences`：好むジャンル、好まないジャンル、なじみのアーティスト。いずれも既定は空リスト）、`state_summary`（`RecommenderStateSummary`：感情ラベルとスコア、疲労度、ストレス度、心拍数）、`driving_summary`（`RecommenderDrivingSummary`：道路種別、交通量、速度、連続運転時間、天候、車室モード、現地時刻）、`candidate_policy`、`intervention_context`（任意、既定 null）。必須は `request_id`、`context_id`、`driver_id`、`target_effect`、`state_summary`、`driving_summary`<br>・`RecommenderCandidatePolicy`：`limit`（1〜20、既定 3）、`allowed_sources`（既定 `item_cf`、`cf_seed_fallback`、`spotify_search_fallback` の 3 種）、`exclude_track_ids`（既定は空リスト。継続介入ループ以外では空）<br>・`InterventionContext`：継続介入ループ（Phase C）の再推薦時にのみ付与する。介入 ID（1 文字以上）、試行番号（1 以上）、ベースラインと現在の Fusion 平均（1〜5、任意）、目標帯までの距離（0〜4、任意）、再生済みの track_id のリスト、試行ごとの結果（`InterventionPreviousAttempt`：track_id、試行番号、結果 `achieved`／`improving`／`plateau`／`worsening`／`unknown`）、残り試行回数（0 以上、既定 0）<br>・`RecommendationDecideResponse`（`/decide` の応答）：`request_id`、`recommendation_id`、`candidate_source`、`degraded`（既定 false）、`confidence`（0〜1、既定 0.55）、`recommendations`（`RecommendationCandidate` のリスト：track_id、曲名、アーティスト、アルバム・画像 URL・外部 URL（任意）、スコア 0〜1、スコア内訳 `score_detail`（名前→数値の辞書）、推薦理由 `why`）、`trace`（`RecommenderTrace`：モデル版、戦略、フォールバック理由、`tool_calls`（辞書のリスト））<br>・`CandidateSource`：`item_cf`、`cf_seed_fallback`、`spotify_search_fallback`、`none` の 4 値<br>・`RecommendationFeedbackRequest`（`/feedback` の要求）：`recommendation_id`（任意）、`context_id`、`driver_id`、`track_id`、`user_action`（`accept`／`skip`／`manual_change`）、`observe_at_sec`（30 または 120）、`state_delta`（`RecommendationFeedbackStateDelta`：心拍数の変化量 −120〜120、ストレス・感情スコアの変化量 −1〜1）、`playback_snapshot`（任意。再生中か、track_id、再生位置 0 以上）、`created_at_utc`（任意）<br>・`RecommendationFeedbackResponse`：`context_id`、`result`（`accepted`／`duplicate`／`rejected`、既定 `accepted`）、`mapped_action`（`LIKE`／`DISLIKE`／`SKIP`）<br>・`RecommendationEffectOutcomeRequest`（`/effect-outcome` の要求）：`play_session_id`、`context_id`、`driver_id`、`track_id`（いずれも 1 文字以上）、`target_effect`（任意）、ベースライン窓と効果窓の平均（1〜5、任意）と件数（0 以上、既定 0）、カバレッジ率（0〜1）、`oriented_gain`（−4〜4）、暫定評価 `provisional_grade`（`EffectGrade`：`good`、`neutral`、`bad`、`early_skip`、`late_skip`、`unknown`、`discarded`）、未判定理由、終了理由、完了率（0〜1）、スキップ位置（0 以上）、`rule_version`（1 文字以上）、`occurred_at_utc`（必須）、`metadata`（任意の辞書、既定は空）<br>・`RecommendationEffectOutcomeResponse`：`play_session_id`、`result`（既定 `accepted`）、`event_key`、`baseline_band`（任意）、`message` |
| 主な検証規則 | ・感情・疲労・ストレスのスコアは 0〜1、心拍数は 30〜220 の整数、速度は 0〜240 km/h、連続運転時間は 0〜1,440 分（`RecommenderStateSummary`、`RecommenderDrivingSummary`）<br>・感情ラベル、道路種別、交通量、天候、車室モード、`user_action` は `request_models.py` の列挙型で検証する<br>・応答の `candidate_source` は上記 4 値の Literal 型であり、それ以外の値は検証エラーとなる<br>・列挙型にない値、値域外の値は検証エラー（HTTP 422）となる |
| 依存 | `request_models`（`MusicPreferences` と列挙型 `EmotionLabel`、`RoadType`、`TrafficDensity`、`Weather`、`CabinMode`、`UserAction`）、`response_models`（`TargetEffect`） |
| 永続化／外部通信 | なし |
| 備考 | ・`event_type` と `local_time` は任意の文字列を受け付ける（値の列挙や `HH:MM` 形式は検証しない）<br>・モデルに `extra` の指定がないため、未知のフィールドはエラーにならず無視される<br>・`docs/product/api-guide.ja.md` は、`allowed_sources` に `item_cf` または `cf_seed_fallback` を含めないと Chroma 検索が行われないと説明している（判定の実装は 4.3.1 を参照） |

##### ② `schemas/request_models.py`（19 行）

| 項目 | 内容 |
|---|---|
| 役割 | 共通の列挙型と、音楽の嗜好のモデル `MusicPreferences` を定義する |
| 主要な公開要素 | ・列挙型：`EmotionLabel`（`calm`、`anxious`、`drowsy`、`irritated`）、`RoadType`（`highway`、`urban`、`local`）、`TrafficDensity`（`low`、`moderate`、`high`）、`Weather`（`clear`、`rain`、`light_rain`、`snow`）、`CabinMode`（`normal`、`quiet`、`focus`）、`UserAction`（`accept`／`skip`／`manual_change`）<br>・`MusicPreferences`：好むジャンル、好まないジャンル、なじみのアーティスト（既定はいずれも空リスト） |
| 主な検証規則 | 列挙型はいずれも Literal 型であり、列挙にない値は検証エラーとなる。`MusicPreferences` の 3 項目は文字列のリストである |
| 依存 | なし（Pydantic のみ） |
| 永続化／外部通信 | なし |
| 備考 | 本リポジトリの公開 API が直接使うモデルはない。`recommender_service_models.py` が列挙型 6 種と `MusicPreferences` を取り込む |

##### ③ `schemas/response_models.py`（6 行）

| 項目 | 内容 |
|---|---|
| 役割 | 列挙型 `TargetEffect` を定義する |
| 主要な公開要素 | 列挙型 `TargetEffect`（`calm_down`／`refresh_up`） |
| 依存 | なし（標準ライブラリの `typing` のみ） |
| 永続化／外部通信 | なし |
| 備考 | `recommender_service_models.py` が `TargetEffect` を取り込む。本アプリのエラー応答は FastAPI 既定の形式である（4.1 を参照） |

##### ④ `schemas/spotify_auth_models.py`（21 行）

| 項目 | 内容 |
|---|---|
| 役割 | Spotify 認可関連 API の応答モデルを定義する |
| 主要な公開要素 | ・`SpotifyPlayerTokenResponse`（`GET /v1/spotify/player-token`）：`available`（必須）、`access_token`、`token_type`、`scope`、`expires_in`（いずれも任意）、`source`（`oauth`／`static_env`／`none`、既定 `none`）<br>・`SpotifyTokenStatusResponse`（`GET /v1/spotify/status`）：`driver_id`、`authorized`、`scope`、`expires_in`（0 以上、任意） |
| 依存 | なし（Pydantic のみ） |
| 永続化／外部通信 | なし |
| 備考 | `SpotifyPlayerTokenResponse` は Spotify のアクセストークンを含み、`application/spotify_oauth.py` が生成する。`SpotifyTokenStatusResponse` はトークン値を含まない |

##### ⑤ `schemas/sync_models.py`（35 行）

| 項目 | 内容 |
|---|---|
| 役割 | Spotify の利用データ同期 API の要求・応答モデルを定義する |
| 主要な公開要素 | ・`SpotifySyncSource`：`recently_played`、`saved_tracks`、`playlists`、`top_tracks`<br>・`SpotifySyncRequest`：`driver_id`（1 文字以上）、`sources`（既定は 4 種すべて）、`limit`（1〜200、既定 50）<br>・`SpotifySyncResponse`：`driver_id`、`sources`、追加・更新した楽曲数、追加したイベント数（既定 0）、`status`（`ok`／`partial`／`failed`、既定 `ok`）、`message` |
| 依存 | なし（Pydantic のみ） |
| 永続化／外部通信 | なし |
| 備考 | 公開 API の同期 2 ルートは常に 410 を返すため（4.1）、HTTP 経由では要求の検証にのみ使われる。`application/core/spotify_user_data_sync_service.py`、`scripts/feature_builder_runner.py` も本モデルを使う（4.4、4.12 を参照） |

##### ⑥ `app/schemas/dashboard_models.py`（56 行）

| 項目 | 内容 |
|---|---|
| 役割 | `GET /v1/debug/dashboard/summary` の応答モデルを定義する |
| 主要な公開要素 | ・`DashboardSummaryResponse`：生成時刻、`db`、`driver`、`vector_store`、`runtime`<br>・`DashboardDbSummary`：カタログ曲数、特徴量の総数と状態別件数（ready／pending／building／failed）、準備完了率（0〜1、既定 0.0）、利用イベント総数、スコア総数、最新イベント時刻、最新の特徴量作成時刻（件数の既定はいずれも 0）<br>・`DashboardDriverSummary`：運転者 ID、Spotify 認可の有無（既定 false）、トークンの期限切れ有無、残り秒数、スコープ、イベント総数・直近 7 日件数、正負スコア件数、最新イベント時刻<br>・`DashboardVectorStoreSummary`：利用可否、初期化エラー、永続化パス（または接続先 URL）、コレクション名、登録件数<br>・`DashboardRuntimeSummary`：埋め込みモデル名、シーン書換え（LLM）の有効・無効、LLM モデル名、アーティストごとの最大曲数 |
| 依存 | なし（Pydantic のみ） |
| 永続化／外部通信 | なし |
| 備考 | `DashboardDriverSummary` はトークン値を含まない。`DashboardRuntimeSummary` の項目名は `openai_` で始まるが、値は OpenAI 互換の設定値（`effective_embedding_model` 等）であり、OpenAI 以外のモデル名も入る（4.5 を参照） |

##### ⑦ `app/schemas/db_viewer_models.py`（47 行）

| 項目 | 内容 |
|---|---|
| 役割 | DB ビューア API の応答モデルを定義する |
| 主要な公開要素 | ・`DbViewerTablesResponse`：生成時刻、`DbViewerTableInfo`（テーブル名、件数）のリスト<br>・`DbViewerTableRowsResponse`：生成時刻、テーブル名、`limit`、`offset`、総件数、行（列名→値の辞書）のリスト<br>・`DbViewerChromaRecordsResponse`：生成時刻、`limit`、`offset`、埋め込みを含めるか（既定 false）、利用可否（既定 false）、初期化エラー、永続化パス、コレクション名、総件数、`DbViewerChromaItem`（track_id、メタデータ、文書、埋め込みの次元数、埋め込みのプレビュー）のリスト |
| 依存 | なし（Pydantic のみ） |
| 永続化／外部通信 | なし |
| 備考 | 行は型を定めない辞書であり、テーブルの全列がそのまま入る。秘匿列の置換はサービス側で行う（4.5 を参照） |

##### ⑧ `app/schemas/effect_outcome_models.py`（21 行）

| 項目 | 内容 |
|---|---|
| 役割 | `GET /v1/debug/effect-outcomes` の応答モデルを定義する |
| 主要な公開要素 | `EffectOutcomeDebugResponse`：運転者 ID（任意）、総件数（既定 0）、イベント（辞書のリスト）、評価区分の分布（辞書のリスト）、baseline band の統計（辞書のリスト） |
| 依存 | なし（Pydantic のみ） |
| 永続化／外部通信 | なし |
| 備考 | イベントは `music_track_effect_event` の行（運転者 ID、track_id、Fusion 平均、`oriented_gain`、評価区分等）をそのまま返す |

##### ⑨ `app/schemas/effect_score_models.py`（26 行）

| 項目 | 内容 |
|---|---|
| 役割 | 効果スコアの確認用 API の応答モデルを定義する |
| 主要な公開要素 | ・`EffectScoreDebugResponse`（`GET /v1/debug/effect-scores`）：運転者 ID（任意）、適用パラメーター（辞書）、`EffectScoreEntry` のリスト、トレース（辞書）<br>・`EffectScoreEntry`：track_id、効果の平均、探索ボーナス、実効件数、層別の根拠（辞書のリスト） |
| 依存 | なし（Pydantic のみ） |
| 永続化／外部通信 | なし |
| 備考 | `app/main.py` 以外からは参照されていない。効果スコアのリプレイ（`scripts/effect_score_replay.py`）は本ファイルのモデルを使わない |

##### ⑩ `app/schemas/spotify_sync_debug_models.py`（25 行）

| 項目 | 内容 |
|---|---|
| 役割 | 同期のデバッグ API（`POST /v1/debug/users/{driver_id}/spotify/sync`）の応答モデルを定義する |
| 主要な公開要素 | ・`SpotifySyncDebugResponse`：開始・終了時刻（文字列）、所要時間、要求、同期結果（`SpotifySyncResponse`）、取得元別の詳細、生成したイベントのプレビュー、取得曲数・生成イベント数の合計<br>・`SpotifySyncSourceDebugDetail`：取得元、取得件数、楽曲（辞書のリスト） |
| 依存 | `schemas.sync_models` |
| 永続化／外部通信 | なし |
| 備考 | 公開 API は常に 410 を返すため、HTTP 応答として本モデルが返されることはない。`app/main.py` が応答モデルとして宣言するのみで、本モデルを生成する箇所はない |

##### ⑪ `app/schemas/track_feature_models.py`（24 行）

| 項目 | 内容 |
|---|---|
| 役割 | 楽曲特徴量の構築 API（`POST /v1/track-features/build`）の要求・応答モデルを定義する |
| 主要な公開要素 | ・`TrackFeatureBuildRequest`：運転者 ID（任意）、`limit`（1〜2,000、既定 200）、`background`（既定 true）、`seed_from_catalog`（既定 true）、`seed_limit`（1〜5,000、既定 400）<br>・`TrackFeatureBuildResponse`：`status`（`accepted`／`completed`／`failed`、既定 `accepted`）、投入・登録・待ち・処理・成功・失敗の各件数（既定 0）、`message` |
| 依存 | なし（Pydantic のみ） |
| 永続化／外部通信 | なし |
| 備考 | `app/main.py` 以外からは参照されていない。公開 API は常に 410 を返すため、要求の検証にのみ使われる |

##### ⑫ `schemas/__init__.py`（2 行）

`tan_recommender.schemas` をパッケージとして宣言するためのファイル。内容は docstring 1 行（`"""Pydantic models owned by the recommender core."""`）のみで、処理は持たない。

##### ⑬ `app/schemas/__init__.py`（2 行）

`tan_recommender.app.schemas` をパッケージとして宣言するためのファイル。内容は docstring 1 行（`"""Schema models owned by recommender_service."""`）のみで、処理は持たない。

---

#### (3) 本パッケージが取り扱うデータ

本パッケージは型定義のみを持ち、データの保存やログ出力は行わない。保存先は利用する側のモジュール（4.3、4.9 など）で決まる。

| データ | 区分 | 定義するモデル | 備考 |
|---|---|---|---|
| 運転者 ID（`driver_id`） | 個人を識別し得る情報 | `RecommendationDecideRequest`、`RecommendationFeedbackRequest`、`RecommendationEffectOutcomeRequest`、`SpotifyTokenStatusResponse`、`SpotifySyncRequest`／`Response`、`DashboardDriverSummary`、`EffectOutcomeDebugResponse`、`EffectScoreDebugResponse`、`TrackFeatureBuildRequest` | |
| 音楽の嗜好 | 個人の嗜好 | `MusicPreferences` | `/decide` の入力 |
| 感情・疲労・ストレスのスコア、心拍数、およびその変化量 | 生体由来データ | `RecommenderStateSummary`、`RecommendationFeedbackStateDelta` | |
| Fusion 平均、目標帯までの距離、効果量、評価区分 | 生体由来データ（集計値） | `InterventionContext`、`RecommendationEffectOutcomeRequest` | Fusion のサンプル列そのものは含まない |
| 運転状況（道路種別、交通量、速度、連続運転時間、天候、車室モード、現地時刻） | 運転状況 | `RecommenderDrivingSummary` | |
| 再生状態（再生中か、再生位置、スキップ位置、完了率） | 利用履歴 | `RecommendationFeedbackPlaybackSnapshot`、`RecommendationEffectOutcomeRequest` | |
| Spotify アクセストークン、スコープ、有効秒数 | 認証情報・トークン | `SpotifyPlayerTokenResponse`（トークン値を含む）、`SpotifyTokenStatusResponse`・`DashboardDriverSummary`（トークン値を含まない） | |
| DB の行、Chroma の文書・メタデータ・埋め込み | 区分はテーブルによる（利用履歴、個人に関する情報を含む） | `DbViewerTableRowsResponse`、`DbViewerChromaRecordsResponse` | 型を定めない辞書 |
| Chroma の永続化パス・接続先、初期化エラー、モデル名 | 運用情報 | `DashboardVectorStoreSummary`、`DashboardRuntimeSummary`、`DbViewerChromaRecordsResponse` | |
| 楽曲 ID、曲名、アーティスト、推薦理由 | 一般情報 | 各推薦関連モデル | |

#### (4) 関連テスト・検証ツール
- `tests/contract/test_decide_contract.py`（11 件）：`RecommendationDecideRequest` の既定値（`candidate_policy`、介入コンテキストなしでの解析）、`candidate_source` の既知 4 値の受入れと未知値の拒否、`InterventionContext` の既定値・値域外の拒否・試行結果の語彙を確認する
- `tests/integration/test_recommendations_api.py`（5 件）、`tests/integration/test_effect_outcome_api.py`（7 件）、`tests/integration/test_effect_scores_api.py`（6 件）、`tests/integration/test_disabled_endpoints.py`（3 件）：HTTP 経由で要求モデルの検証（422）と応答モデルを確認する（4.1 を参照）
- `tests/unit/test_feedback_compat.py`（3 件）：`RecommendationFeedbackRequest` を用いて行動の対応付けを確認する（4.7 を参照）
- `tests/unit/test_ab_bucketing.py`、`tests/unit/test_orchestrator.py`、`tests/unit/test_reranker.py`、`tests/unit/test_effect_outcome_recorder.py`：`InterventionContext` や `RecommendationEffectOutcomeRequest` を入力として用いる（4.3 を参照）
- `tests/builders.py`：テスト用の要求モデルを組み立てる補助関数（テスト関数なし）
- `TrackFeatureBuildResponse` を対象とするテストはない

---

### 4.3 推薦処理：`application/recommendation_v2/`

推薦処理は、次の 2 つのグループに分けて説明する。4.3.1 推薦の統括と候補検索、4.3.2 再ランキングと効果学習。

### 4.3.1 推薦の統括と候補検索：`application/recommendation_v2/`（orchestrator.py ほか）

#### (1) グループ概要

| 項目 | 内容 |
|---|---|
| 目的 | `POST /v1/recommendations/decide` の 1 回の処理を統括する。運転者の状態・運転状況から検索クエリを組み立て（LLM による情景文への書換え）、歌詞ベクトル（Chroma）と音声ベクトル（CLAP、任意）で候補曲を検索してスコアを統合し、再ランキング（4.3.2）とアーティスト・ジャンルの偏り制限を経て応答を組み立てる。あわせて、検索条件と返却候補のスナップショット記録、段階ごとの処理時間の計測、音声検索のオフライン評価を行う |
| ファイル数／行数 | 11 ファイル／1,668 行（`orchestrator.py`、`retrieval.py`、`rag_query_builder.py`、`rag_query_prompt.py`、`audio_query_adapter.py`、`audio_evaluation.py`、`profile.py`、`filters.py`、`models.py`、`stage_timing.py`、`__init__.py`） |
| 最終変更コミット | `cff9de7`（2026-10-01） |
| 呼び出し元 | `compatibility/api_compat/recommendation_service.py` の `RecommendationServiceCompat`（`RecommendationOrchestrator` を生成し `decide()` を委譲。4.7 を参照）。`RecommendationServiceCompat` は `app/main.py` のモジュール読込み時に 1 個だけ生成され、`POST /v1/recommendations/decide` から呼ばれる（4.1 を参照）。`audio_evaluation.py` は `scripts/evaluate_audio_retrieval.py`、`scripts/export_audio_evaluation_samples.py` から、`retrieval.py`・`audio_query_adapter.py`・`models.py` は `scripts/smoke_audio_retrieval.py` からも使われる（4.12 を参照） |
| 永続化先 | 書込み：`music_track_catalog`（`TrackCatalogRepository`）、`music_recommendation_query_snapshot`（`RecommendationQuerySnapshotRepository`）、`music_recommendation_retrieval_snapshot`（`RecommendationRetrievalSnapshotRepository`）。参照：`music.tracks`、`music.songs`、`music.albums`（`MainMusicCatalogRepository`、メタデータ補完）。いずれもリポジトリ経由（4.9 を参照）。再ランキング時の参照・書込みは 4.3.2 を参照 |
| 外部通信 | ・LLM（OpenAI 互換の Chat API。`LLM_BASE_URL`、未設定時は `OPENAI_BASE_URL`＝既定 `https://api.openai.com/v1`）：クエリ書換え<br>・埋め込みサービス（OpenAI 互換。`EMBEDDING_BASE_URL`、未設定時は `OPENAI_BASE_URL`）：歌詞検索用クエリの埋め込み<br>・CLAP 埋め込みサービス（`AUDIO_EMBEDDING_BASE_URL`。音声検索有効時のみ。4.10 を参照）<br>・Chroma（歌詞 collection、音声 collection）<br>・Spotify Web API `GET /tracks/{id}`（メタデータ補完で本体 DB に無い曲のみ）<br>いずれも `infrastructure/` のクライアント経由（4.8 を参照） |
| 主な設定 | `LLM_ENABLED`（未設定時は `OPENAI_RAG_QUERY_ENABLED`＝既定 true）、`LLM_MODEL`（未設定時は `OPENAI_RAG_QUERY_MODEL`＝既定 `gpt-4.1`）、`LLM_TEMPERATURE`（未設定時は `OPENAI_RAG_QUERY_TEMPERATURE`＝既定 0.3）、`LLM_MAX_OUTPUT_TOKENS`（既定 200）、`LLM_TIMEOUT_SECONDS`（既定 20.0）、`EMBEDDING_MODEL`（未設定時は `OPENAI_EMBEDDING_MODEL`＝既定 `text-embedding-3-small`）、`CHROMA_COLLECTION`／`CHROMA_COLLECTION_NAME`、`AUDIO_RETRIEVAL_ENABLED`（既定 false）、`AUDIO_COLLECTION`（既定なし）、`FUSION_WEIGHT_LYRICS`／`FUSION_WEIGHT_AUDIO`（既定 0.5／0.5）、`AUDIO_RETRIEVAL_AB_ENABLED`（既定 false）、`AUDIO_RETRIEVAL_AB_TREATMENT_RATIO`（既定 0.5）、`RECOMMENDER_MAX_PER_ARTIST`（既定 2）、`RECOMMENDER_INTERVENTION_MAX_PER_ARTIST`（既定 1）、`RECOMMENDER_INTERVENTION_MAX_PER_GENRE`（既定 2）、`RETRIEVAL_SNAPSHOT_ENABLED`（既定 true）、`SPOTIFY_MARKET`（既定 `JP`）。詳細は第 6 章を参照 |

#### 処理の流れ（`/v1/recommendations/decide`）

```
main.py ──► RecommendationServiceCompat.decide() ──► RecommendationOrchestrator.decide()   [total]
               ├─ _audio_arm()                                   音声検索の A/B 群を決定（namespace "audio_retrieval"）
               ├─ allowed_sources に item_cf / cf_seed_fallback が無い ─► 検索を省略（fallback_reason="semantic_not_allowed"）
               ├─ RetrievalContextBuilder.build()               （profile.py）
               │    ├─ RagQueryBuilder.build()                   [llm_rewrite]   構造化文脈 → LLM で情景文に書換え（失敗時は構造化文脈のまま）
               │    ├─ AudioQueryAdapter.adapt()                 目標効果ごとの固定キャプション（treatment 群のみ）
               │    └─ 埋め込み（歌詞・音声を並行）               [embedding]     失敗した側は None。音声は固定文のためキャッシュ
               ├─ SemanticRetriever.retrieve()                  （retrieval.py）
               │    ├─ Chroma 歌詞検索 ∥ Chroma 音声検索          [vector_query]  失敗した側は 0 件として継続
               │    ├─ rank_hits()                               曲単位に重複排除し、重み付きでスコア統合
               │    └─ _enrich_missing_metadata()                [metadata_enrichment]  上位 6 件の曲名・歌手不明分を本体 DB → Spotify で補完
               ├─ CandidateFilter.exclude_tracks()              介入中に再生済みの曲を除外
               ├─ PersonalizationReranker.rerank()              [rerank]        個人化・効果スコア・介入時の反復回避（4.3.2）。effect の A/B 群を決定
               ├─ CandidateFilter.apply()                       [filter]        アーティスト（介入中はジャンルも）の件数上限
               ├─ 上位 candidate_policy.limit 件に切詰め（0 件なら fallback_reason="semantic_empty"）
               ├─ _persist_catalog()                            [catalog_persist]  music_track_catalog へ upsert
               ├─ _persist_query_snapshot() / _persist_retrieval_snapshot()  [snapshot_persist]
               ├─ 応答の組立て（信頼度、degraded、trace.tool_calls）
               └─ _log_latency() / _apply_latencies()           段階時間を INFO ログ 1 行と trace に反映
```

`[ ]` は `StageTimings` に記録する段階名である。段階時間は例外が発生した場合も記録する。Spotify 検索で代替候補を取得する処理は実装されていない（`candidate_policy.allowed_sources` の既定値に `spotify_search_fallback` が含まれるが、候補 0 件時に Spotify 検索で補うことはない）。

#### 障害時の挙動（まとめ）

| 障害 | 本グループの挙動 | 応答への影響 |
|---|---|---|
| LLM の呼出し失敗（タイムアウト含む）・空応答 | 警告ログ（プロバイダ名、モデル名、例外の型名）を出し、構造化文脈の文字列をそのまま検索クエリとする | なし（trace の `context_builder.compose_and_embed` は常に `status="ok"`） |
| 歌詞クエリの埋め込み失敗 | 警告ログを出し、歌詞の埋め込みを `None` とする。音声の埋め込みがあれば音声のみで検索する | 音声も無ければ候補 0 件 → `degraded=true`、`fallback_reason="semantic_empty"`、信頼度 0.55 |
| CLAP（音声）埋め込みの失敗 | 警告ログを出し `None` とする。失敗結果はキャッシュしない。歌詞のみで検索する（重みは歌詞 1.0 に切り替わる） | 群は treatment のまま、`audio_used=0` となる |
| Chroma の検索失敗（接続不可、次元不一致等） | 枝（歌詞／音声）ごとに例外を捕捉して警告ログを出し、その枝を 0 件とする。Chroma が未初期化の場合はストア側が 0 件を返す | 両枝とも 0 件なら候補 0 件 → `degraded=true` |
| 本体 DB（`music.*`）の参照失敗 | リポジトリが警告ログを出して空を返し、Spotify での補完に進む | 曲名・歌手が `Unknown Title`／`Unknown Artist` のまま返ることがある |
| Spotify `/tracks/{id}` の失敗・トークン無し | 曲ごとに警告ログを出して補完を省略する（タイムアウト 1.2 秒、同時 4 件） | 同上 |
| DB 書込み失敗（カタログ、各スナップショット） | リポジトリが例外を捕捉し警告ログのみ出す（4.9） | なし |
| 再ランキング中の効果スコア取得失敗 | 4.3.2 側で捕捉し、効果スコアなしで並べ替える | なし |
| 上記以外の例外 | 本グループでは捕捉しない（`orchestrator.py` に try 文はない） | FastAPI 既定の 500 応答となる |
| 起動時の設定不備 | 音声検索有効かつ `FUSION_WEIGHT_AUDIO>0` で、`AUDIO_COLLECTION` が空、重みの和が 1 でない（`RuntimeError`）、`AUDIO_EMBEDDING_BASE_URL` が空（`ValueError`）。未対応のプロバイダ名（`ValueError`） | `main.py` のモジュール読込み時に例外となり、サービスが起動しない |

---

#### (2) ファイル別説明

##### ① `orchestrator.py`（514 行）

| 項目 | 内容 |
|---|---|
| 役割 | `/v1/recommendations/decide` の本体。クエリ作成・検索・再ランキング・フィルタ・記録・応答組立てを 1 回の呼出しで行い、段階ごとの処理時間を応答の trace とログに出す |
| 主要な公開要素 | `RecommendationOrchestrator`（`decide()`）、`_confidence_from_score()`（テスト対象） |
| 入力 | `RecommendationDecideRequest`（`request_id`、`context_id`、`driver_id`、`target_effect`（`calm_down`／`refresh_up`）、安全条件、音楽嗜好、状態要約（感情・疲労・ストレス・心拍）、運転状況、`candidate_policy`（`limit` 既定 3・1〜20、`allowed_sources` 既定 `item_cf`／`cf_seed_fallback`／`spotify_search_fallback`、`exclude_track_ids`）、`intervention_context`（介入ループからの再推薦時のみ）） |
| 出力 | `RecommendationDecideResponse`（`recommendation_id`＝`rec-{context_id}`、`candidate_source`、`degraded`、`confidence`、`recommendations`、`trace`（`model_version="semantic_v4_configurable_models"`、`strategy`、`fallback_reason`、`tool_calls`）） |
| 処理概要 | 「処理の流れ」のとおり。再ランキングには取得候補全件を渡し、フィルタ後に `candidate_policy.limit` 件へ切り詰める |
| 主な判定規則 | ・検索の実施：`allowed_sources` に `item_cf` または `cf_seed_fallback` が含まれる場合のみ。含まれない場合は検索せず `fallback_reason="semantic_not_allowed"`、候補 0 件<br>・`candidate_source`：候補が 1 件以上あれば、`item_cf` を許可していれば `item_cf`、そうでなければ `cf_seed_fallback`。0 件なら `none`。実際の取得元はどちらも Chroma 検索である<br>・取得件数：`max(30, limit × 10)`（既定 limit 3 で 30 件）。Chroma への問合せ件数は `retrieval.py` で別途決まる（②）<br>・`strategy`：既定 `CHROMA_RAG_TOP_N`。再ランキングが適用された場合は `CHROMA_RAG_RERANKED`、効果スコアも適用された場合は `CHROMA_RAG_RERANKED_EFFECT`<br>・`degraded`：返却候補が 0 件の場合に true<br>・信頼度：0 件なら 0.55。それ以外は先頭候補のスコアを用いて `0.55 + score × 0.4` を 0.55〜0.95 に収め、小数 2 桁に丸める<br>・音声検索の群（`_audio_arm()`）：`AUDIO_RETRIEVAL_ENABLED=false` または `FUSION_WEIGHT_AUDIO≦0` なら `control`。有効かつ `AUDIO_RETRIEVAL_AB_ENABLED=false` なら全件 `treatment`。両方有効なら `ab_bucketing.assign_arm()`（namespace `audio_retrieval`、比率 `AUDIO_RETRIEVAL_AB_TREATMENT_RATIO`）で決める。キーは `bucket_key()`（介入 ID ＞ `context_id` ＞ `driver_id` の優先順）。`control` 群では音声の埋め込みを作らない<br>・効果再ランキングの群は 4.3.2 の `PersonalizationReranker` が `ab_bucketing` の空 namespace で決める。namespace を分けているため、2 つの実験の群は互いに独立となる（4.3.2 を参照）<br>・介入中（`intervention_context` あり）は、フィルタの多様性制限を強め（⑥）、trace に `intervention.re_recommend` を追加する<br>・カタログへの upsert は、曲名が `Unknown Title` または歌手が `Unknown Artist` の候補を除いて行う（`source="chroma_rag"`） |
| trace の `tool_calls` | 検索を実施した場合：`context_builder.compose_and_embed`（LLM・埋め込みのプロバイダとモデル名、`llm_rewrite_ms`、`embedding_ms`）、`candidate_provider.chroma_rag_retrieval`（collection 名。未設定時 `track_features_v1`、`vector_query_ms`、`metadata_enrichment_ms`）、`retrieval.audio_arm`（`status` に群、`audio_used`）、`reranker.personalize`（`status` に再ランキングの理由、`latency_ms` は rerank＋filter）、`reranker.effect_arm`（`status` に effect の群）、介入中のみ `intervention.re_recommend`（試行番号、介入 ID、除外曲数、前回結果数、残り試行数、`ab_bucket_key="intervention_id"`）。常に最後に `decide.total`（全体時間、`catalog_persist_ms`、`snapshot_persist_ms`）を追加する |
| 依存 | `ab_bucketing`、`filters`、`models`、`profile`、`reranker`、`retrieval`、`stage_timing`、`infrastructure.repositories`（track_catalog、query_snapshot、retrieval_snapshot）、`infrastructure.settings`、`schemas.recommender_service_models` |
| 永続化 | ・`music_track_catalog`：返却候補の曲名・歌手・アルバム・URL を upsert<br>・`music_recommendation_query_snapshot`：`RETRIEVAL_SNAPSHOT_ENABLED=true` かつ検索を実施した場合に 1 行（`context_id` 単位で上書き）。候補 0 件でも記録する。内容は `driver_id`、目標効果、群、歌詞・音声のクエリ文とその埋め込みベクトル、collection 名、埋め込みモデルの識別情報（音声の項目は音声の埋め込みを試みた場合のみ）<br>・`music_recommendation_retrieval_snapshot`：`RETRIEVAL_SNAPSHOT_ENABLED=true` かつ返却候補がある場合に、返却候補ごとに 1 行（`context_id`、`track_id` 単位で上書き）。順位、歌詞・音声類似度、統合重み、統合スコア、最終スコア、理由、群 |
| 外部通信 | 直接は行わない（②③⑦ およびリポジトリ経由） |
| 障害時の挙動 | 「障害時の挙動（まとめ）」を参照。本ファイル自体は例外を捕捉しない |
| 備考 | ・スナップショットの `audio_enabled` と `audio_similarity` は「群が `treatment`」かつ「音声検索が実際に 1 件以上の曲を返した」場合のみ値を持つ。群の割当てだけでは音声に曝露したとみなさない<br>・`lyrics_similarity`／`audio_similarity` は、その枝で当該曲がヒットしなかった場合 NULL とし、0 と区別する<br>・`_log_latency()` は全リクエストについて INFO ログを 1 行出し、`context_id`、`driver_id`、介入 ID、試行番号、各段階の時間を含む（ただし API サーバーはルートロガーを設定しないため、既定の起動方法では INFO ログは出力されない。7.3 を参照）<br>・`allowed_sources` の `spotify_search_fallback` は受理するが、本ファイルでは参照しない |

##### ② `retrieval.py`（431 行）

| 項目 | 内容 |
|---|---|
| 役割 | 歌詞 collection と音声 collection に対するベクトル検索を並行して行い、曲単位にまとめて重み付きでスコアを統合する。曲名・歌手が不明な上位候補のメタデータを補完する |
| 主要な公開要素 | `SemanticRetriever`（`retrieve()`、`rank_hits()`（クラスメソッド。オフライン評価と共用））、内部関数 `_pick()`、`_line_value()`、`_genres()`、`_normalize_track_id()`（テスト対象） |
| 入力 | `RetrievalContext`（歌詞・音声のクエリ埋め込み）、取得件数 `limit`、`driver_id`（Spotify トークン解決用）、`StageTimings` |
| 出力 | `RetrievedCandidate` のリスト（スコア降順、同点は `track_id` 昇順）。`score_detail` に `semantic_similarity`（統合スコア）、`lyrics_similarity`、`audio_similarity`、`lyrics_hit`、`audio_hit`（1.0／0.0）、`fusion_weight_lyrics`、`fusion_weight_audio`、`vector_distance` を持つ |
| 処理概要 | ①歌詞の埋め込みがあれば歌詞 collection、音声が有効で音声の埋め込みがあれば音声 collection を、`asyncio.gather` で同時に検索する。どちらも無ければ空を返す ②各枝のヒットを曲 ID で重複排除し、類似度の高い方を残す ③`rank_hits()` で統合スコアを計算する ④上位 `limit` 件に切り詰め、そのうち上位 6 件について曲名または歌手が不明なものを補完する |
| 主な判定規則 | ・Chroma への問合せ件数：枝ごとに `max(40, limit × 6)`（既定では 30 × 6 ＝ 180 件）<br>・統合スコア：`歌詞重み × 歌詞類似度 + 音声重み × 音声類似度`（各類似度と結果は 0〜1 に丸める）。ヒットしなかった枝の類似度は 0 とする<br>・重みの切替え：両枝に類似度 0 超のヒットがあれば設定値（`FUSION_WEIGHT_LYRICS`／`FUSION_WEIGHT_AUDIO`）。歌詞のみにあれば歌詞 1.0・音声 0.0。それ以外（音声のみ、またはどちらも 0）は歌詞 0.0・音声 1.0<br>・音声が実際に使われた（`audio_retrieval_used`）とするのは、音声検索が曲 ID を解決できるヒットを 1 件以上返した場合（類似度 0 を含む）。音声が使われ、歌詞に類似度 0 超のヒットが無い場合は「音声のみの順位付けに縮退した」旨の警告ログを出す<br>・曲 ID：メタデータの `track_id`、`spotify_track_id`、`spotify_track_uri`、`spotify_uri`、`uri` の順に探し、`spotify:track:` を付けた URI に揃える（`spotify:` で始まる値はそのまま）。メタデータに無ければ Chroma 側の ID が `spotify:track:` で始まる場合のみ使い、それ以外のヒットは捨てる<br>・曲名・歌手・アルバム：メタデータ、無ければ埋め込み文書の `title:`／`artist:`／`album:` 行。曲名・歌手が見つからなければ `Unknown Title`／`Unknown Artist`<br>・ジャンル：メタデータの `genres`／`genre`、無ければ文書の `genres:` 行をカンマで分割し、小文字化・重複排除する<br>・理由（`why`）：両枝ヒットは `weighted lyrics/audio semantic fusion`、音声のみは `audio semantic match`、歌詞のみは `lyrics semantic match`<br>・メタデータ補完：対象は上位 6 件。まず本体 DB（`music.tracks`／`music.songs`／`music.albums`）を参照し、見つからない曲のみ Spotify Web API `GET /tracks/{id}?market={SPOTIFY_MARKET}` で取得する。空の項目（曲名、歌手、アルバム、画像 URL、外部 URL）だけを埋める |
| 依存 | `models`、`stage_timing`、`infrastructure.vector_store.chroma_store`（`ChromaTrackVectorStore`、`audio_collection_config`、`VectorMatch`）、`infrastructure.repositories.main_music_catalog_repository`、`infrastructure.adapters.spotify_client`、`infrastructure.settings` |
| 永続化 | 参照のみ（`music.tracks`、`music.songs`、`music.albums`） |
| 外部通信 | Chroma（歌詞・音声 collection）、Spotify Web API `GET /tracks/{id}`（運転者の OAuth トークン、無ければ `SPOTIFY_TOKEN`。タイムアウト 1.2 秒、同時 4 件） |
| 障害時の挙動 | ・検索失敗は枝ごとに捕捉し、警告ログ（枝名と例外）を出してその枝を 0 件とする<br>・初期化時、音声検索有効（`AUDIO_RETRIEVAL_ENABLED=true` かつ `FUSION_WEIGHT_AUDIO>0`）で `AUDIO_COLLECTION` が空、または `FUSION_WEIGHT_LYRICS + FUSION_WEIGHT_AUDIO` が 1 から 1e-6 を超えてずれている場合は `RuntimeError` を送出する |
| 備考 | ・`FUSION_WEIGHT_LYRICS=0` でも歌詞検索は実行され、音声に有効なヒットが無い場合の代替として使われる<br>・メタデータ補完の情報ログには `driver_id` と件数を出力する。Spotify 取得失敗の警告ログには `driver_id`、曲 ID、HTTP ステータス、応答本文の先頭 200 文字を出力する（4.8 を参照） |

##### ③ `profile.py`（160 行）

| 項目 | 内容 |
|---|---|
| 役割 | 検索文脈（`RetrievalContext`）を組み立てる。歌詞用クエリの作成（③→④）と、歌詞・音声のクエリの埋め込みを並行して行う。ファイル名は `profile` だが、運転者プロファイルの管理は行わない |
| 主要な公開要素 | `RetrievalContextBuilder`（`build()`、`warm_audio_query_cache()`） |
| 入力 | `RecommendationDecideRequest`、`StageTimings`、`audio_allowed`（音声検索の群が `treatment` の場合 true） |
| 出力 | `RetrievalContext`（構造化文脈、歌詞用クエリ文とその埋め込み、音声用クエリ文とその埋め込み） |
| 処理概要 | ①`RagQueryBuilder.build()` で歌詞用クエリ文を作る（段階 `llm_rewrite`） ②音声検索が有効かつ `audio_allowed` の場合のみ `AudioQueryAdapter.adapt()` で音声用クエリ文を得る ③両方の埋め込みを `asyncio.gather` で同時に求める（段階 `embedding`） |
| 主な判定規則 | ・音声の埋め込みモデルは、`AUDIO_RETRIEVAL_ENABLED=true` かつ `FUSION_WEIGHT_AUDIO>0` の場合のみ生成する<br>・音声用クエリ文が `AudioQueryAdapter.known_queries`（固定文 2 種）に含まれる場合は、埋め込み結果をプロセス内メモリにキャッシュする。初回の同時要求はロックで 1 回の呼出しにまとめる。失敗（`None`）はキャッシュしない<br>・固定文以外のクエリはキャッシュせず、ロックも取らずに毎回埋め込む |
| 依存 | `audio_query_adapter`、`rag_query_builder`、`models`、`stage_timing`、`infrastructure.ai.factory`（`create_embedding_model`、`create_audio_embedding_model`）、`infrastructure.settings` |
| 永続化 | なし（キャッシュはプロセス内メモリ） |
| 外部通信 | 埋め込みサービス（歌詞用クエリ文）、CLAP 埋め込みサービス（音声用の固定文） |
| 障害時の挙動 | 歌詞・音声とも、埋め込みの失敗は警告ログ（モデル ID、例外の型名）を出して `None` を返す。例外は送出しない。`AUDIO_EMBEDDING_BASE_URL` が空のまま音声検索を有効にすると、生成時に `ValueError` となる |
| 備考 | `warm_audio_query_cache()`（固定文を起動時に埋め込んでおくための関数）は、テスト以外のどこからも呼び出されていない |

##### ④ `rag_query_builder.py`（113 行）

| 項目 | 内容 |
|---|---|
| 役割 | 推薦要求を構造化文脈（`key=value` 形式の複数行テキスト）にし、LLM で歌詞の意味検索向けの英語の情景文に書き換える |
| 主要な公開要素 | `RagQueryBuilder`（`build()`）、`RagQueryBuildResult`、`OpenAIRagQueryBuilder`（`RagQueryBuilder` の別名。既存テスト・連携向けに残したもの） |
| 入力 | `RecommendationDecideRequest` |
| 出力 | `RagQueryBuildResult`（`raw_context_text`、`retrieval_query_text`（最大 3,000 文字）） |
| 処理概要 | ①構造化文脈を作る。項目は目標効果、イベント種別、安全条件 3 項目、感情ラベル、感情・疲労・ストレスのスコア、心拍数、道路種別、交通密度、速度、連続運転時間、天候、車室モード、現地時刻、好き・苦手なジャンル、よく聴くアーティスト（各リストは先頭 6 件） ②システムプロンプト（⑤）と、構造化文脈を埋め込んだユーザープロンプトで LLM を呼ぶ ③応答が空なら構造化文脈をそのまま使う |
| 主な判定規則 | 次の場合は LLM を呼ばず、構造化文脈をそのまま検索クエリとする：構造化文脈が空、LLM が無効（`LLM_ENABLED`、未設定時 `OPENAI_RAG_QUERY_ENABLED`）、モデル名が空、接続先 URL に `api.openai.com` を含むのに API キーが無い。温度は `LLM_TEMPERATURE`（数値に変換できなければ 0.3）、最大出力は `LLM_MAX_OUTPUT_TOKENS` |
| 依存 | `rag_query_prompt`、`infrastructure.ai.factory.create_chat_model`、`infrastructure.settings` |
| 永続化 | なし（書換え後のクエリ文は ① がクエリスナップショットに保存する） |
| 外部通信 | LLM（OpenAI 互換 Chat API。`LLM_BASE_URL`、未設定時 `OPENAI_BASE_URL`） |
| 障害時の挙動 | LLM 呼出しの例外は捕捉し、警告ログ（プロバイダ、モデル、例外の型名）を出して構造化文脈を返す |
| 備考 | 構造化文脈には `driver_id` は含まないが、感情・疲労・ストレスのスコア、心拍数、運転状況、音楽嗜好を含み、これが LLM に送信される。LLM が無効の場合は、この構造化文脈がそのまま埋め込みサービスに送られる |

##### ⑤ `rag_query_prompt.py`（19 行）

`rag_query_builder.py` が使うシステムプロンプト `RAG_QUERY_BUILDER_SYSTEM_PROMPT`（英語）だけを定義する。内容は、運転状況の構造化文脈を具体的な情景描写に変換し、歌詞の意味検索向けの英語 1 段落（60〜140 語、Markdown・JSON・箇条書き不可、項目名をそのまま書かない、高覚醒を避ける安全条件を反映）を出力させる指示である。

##### ⑥ `filters.py`（119 行）

| 項目 | 内容 |
|---|---|
| 役割 | 候補リストから、介入中に再生済みの曲を除外し、1 アーティスト（介入中は 1 ジャンルも）が占める件数を制限する |
| 主要な公開要素 | `CandidateFilter`（`exclude_tracks()`、`apply()`） |
| 入力 | `RetrievedCandidate` のリスト、除外する曲 ID のリスト、`intervention_diversity`（介入中は true）、`limit` |
| 出力 | 条件を満たす `RetrievedCandidate` のリスト（順序は維持） |
| 主な判定規則 | ・`exclude_tracks()`：除外リストが空または `None` の場合は入力をそのまま返す。再ランキング前に適用する<br>・`apply()`：順位順に走査し、アーティストごとの上限 `RECOMMENDER_MAX_PER_ARTIST`（既定 2、最小 1）を超える曲を除く。アーティストは `effect_scoring.artist_key()`（カンマ区切りの先頭を小文字化）で判定する（4.3.2）<br>・介入中：アーティスト上限を `min(通常上限, RECOMMENDER_INTERVENTION_MAX_PER_ARTIST（既定 1）)` に下げ、ジャンル上限 `RECOMMENDER_INTERVENTION_MAX_PER_GENRE`（既定 2）を加える。ジャンル情報の無い曲はジャンル上限の対象外、曲のジャンルが「すべて」上限に達している場合のみ除く<br>・介入中の結果が `limit` 件未満になった場合は、通常のアーティスト上限・ジャンル上限なしで作り直し、件数が増えるならそちらを返す（情報ログを出す） |
| 依存 | `effect_scoring.artist_key`、`models`、`infrastructure.settings` |
| 永続化／外部通信 | なし |

##### ⑦ `audio_query_adapter.py`（41 行）

| 項目 | 内容 |
|---|---|
| 役割 | 目標効果を、CLAP の文埋め込みに渡す短い英語キャプションに変換する |
| 主要な公開要素 | `AUDIO_EFFECT_QUERIES`（`calm_down`：落ち着いた低エネルギー・遅いテンポの曲、`refresh_up`：明るく高エネルギー・速いテンポの曲 を表す固定文）、`AudioQueryAdapter`（`adapt()`、`known_queries`、`prompt_version="v1"`） |
| 入力／出力 | `RecommendationDecideRequest` の `target_effect` ／ 固定キャプション文字列 |
| 主な判定規則 | 上記 2 値以外の目標効果は `ValueError`（スキーマ検証で先に拒否されるため通常は発生しない） |
| 依存 | `schemas.recommender_service_models` のみ |
| 永続化／外部通信 | なし |
| 備考 | クエリは目標効果だけで決まり、運転者の状態は含まない。`prompt_version` 属性はどこからも参照されていない（スナップショットに記録する版数は設定 `AUDIO_PROMPT_VERSION`） |

##### ⑧ `audio_evaluation.py`（150 行）

| 項目 | 内容 |
|---|---|
| 役割 | 保存済みの検索ヒットから、歌詞のみ（ベースライン）と歌詞＋音声（ハイブリッド）の順位をオフラインで比較する。モデル呼出し、永続化、再ランキングは行わない |
| 主要な公開要素 | `RecallHit`、`EvaluationSample`（Pydantic。未知の項目は拒否）、`evaluate()`、`compare_sample()`、`dispersion()` |
| 入力 | `EvaluationSample` のリスト（`context_id`、目標効果、歌詞・音声のヒット（類似度 0〜1）、埋め込み（任意）、曲ごとの過去の効果量 `historical_gains`）、`limit`（既定 10）、`audio_weight`（既定 0.5） |
| 出力 | 評価レポート（dict）。`report_version=1`、重み、`scope="retrieval_before_reranking_and_constraints"`、注記 3 件、目標効果別の集計（`mean_overlap_at_k` 等）、サンプルごとの比較結果（両順位、`overlap_at_k`、Jaccard 係数、入れ替わった曲、順位変化、類似度の分散、ヒットの重なり、過去効果量の付いた曲数と平均） |
| 主な判定規則 | ・ハイブリッドの重みは歌詞 `1 − audio_weight`、音声 `audio_weight`。統合は `SemanticRetriever.rank_hits()` を共用し、本番と同じ計算とする<br>・両枝に類似度 0 超のヒットがあるサンプルのみ `comparable=true`。集計は `comparable` かつ両順位が `limit` 件そろうサンプルに限る<br>・`limit<1`、`audio_weight` が 0〜1 の範囲外、サンプル 0 件、`(context_id, 目標効果)` の重複は `ValueError` |
| 依存 | `models`、`retrieval.SemanticRetriever`（`rank_hits()` と内部メソッド `_best_hits_by_track()`）、`infrastructure.vector_store.chroma_store.VectorMatch` |
| 永続化／外部通信 | なし |
| 備考 | 呼出し元は `scripts/evaluate_audio_retrieval.py`、`scripts/export_audio_evaluation_samples.py`（4.12）。サービスの稼働時には使われない |

##### ⑨ `models.py`（34 行）

本グループ内で受け渡すデータクラス 2 つを定義する。`RetrievalContext`（構造化文脈、歌詞用クエリ文と埋め込み、音声用クエリ文と埋め込み、音声検索が実際に使われたかを示す `audio_retrieval_used`）と、`RetrievedCandidate`（曲 ID、曲名、歌手、アルバム、画像 URL、外部 URL、スコア、スコア内訳、理由、ジャンルのタプル）である。`RetrievedCandidate` は 4.3.2 の再ランキングでも使う。

##### ⑩ `stage_timing.py`（85 行）

| 項目 | 内容 |
|---|---|
| 役割 | 1 回の `/decide` について段階ごとの経過時間（ミリ秒）を集める |
| 主要な公開要素 | `StageTimings`（`measure()`、`record()`、`ms()`、`as_log_fields()`）、段階名の定数 9 個（`llm_rewrite`、`embedding`、`vector_query`、`metadata_enrichment`、`rerank`、`filter`、`catalog_persist`、`snapshot_persist`、`total`） |
| 主な判定規則 | ・`measure()` はブロックが例外で終わった場合も時間を記録する<br>・同じ段階を複数回計測した場合は合算する<br>・`ms()` は指定段階の合計を整数に丸める（未記録は 0）<br>・`as_log_fields()` は段階名の昇順に `{段階名}_ms={値}` を空白区切りで返す |
| 備考 | リクエストごとに生成し、共有しない（協調オブジェクトは全リクエストで共有されるため、インスタンス変数に時間を保持しない設計）。`scripts/decide_latency_probe.py` が応答の trace からこの値を集計する（4.12） |

##### ⑪ `__init__.py`（2 行）

`application.recommendation_v2` をパッケージとして宣言するためのファイル。内容は docstring 1 行（`"""Recommendation v2 modules."""`）のみで、処理は持たない。

---

#### (3) 本グループが取り扱うデータ

| データ | 区分 | 保存先 | 備考 |
|---|---|---|---|
| 運転者 ID（`driver_id`） | 個人を識別し得る情報 | `music_recommendation_query_snapshot`、`music_recommendation_retrieval_snapshot` | 段階時間の INFO ログ、メタデータ補完のログに出力する（INFO は既定では出力されない。7.3 を参照）。Spotify トークンの解決に使う |
| 感情ラベル・スコア、疲労・ストレスのスコア、心拍数 | 生体由来データ | 値そのものは保存しない | 構造化文脈として LLM（既定接続先は `api.openai.com`）に送信する。LLM 無効時は構造化文脈がそのまま埋め込みサービスに送られ、クエリ文として `music_recommendation_query_snapshot` に保存される |
| 道路種別、交通密度、速度、連続運転時間、天候、車室モード、現地時刻 | 運転状況 | 同上 | 同上 |
| 好き・苦手なジャンル、よく聴くアーティスト | 個人の嗜好 | 同上 | 同上 |
| 歌詞用クエリ文（LLM による情景文）とその埋め込み、音声用クエリ文とその埋め込み | 個人に関する情報（運転者の状態から生成した文） | `music_recommendation_query_snapshot` | 音声用クエリ文は目標効果ごとの固定文。CLAP の埋め込みはプロセス内メモリにもキャッシュする |
| 目標効果、A/B 群（音声・効果）、検索スコア、順位 | 利用履歴 | `music_recommendation_query_snapshot`、`music_recommendation_retrieval_snapshot` | `context_id` 単位で上書き |
| 楽曲 ID、曲名、歌手、アルバム、画像・外部 URL | 一般情報 | `music_track_catalog` | 本体 DB・Spotify から補完した値を含む |
| 段階ごとの処理時間、モデル名・collection 名 | 運用情報 | 応答の trace、ログ | |

ログには `context_id`、`driver_id`、介入 ID、段階時間、件数、例外の型名またはメッセージを出力する。生体由来データ、クエリ文、埋め込みはログに出力しない。認証情報・トークンは本グループでは直接扱わない（LLM・埋め込みの API キーと Spotify トークンは `infrastructure/` のクライアントが使う。4.8 を参照）。

#### (4) 関連テスト・検証ツール
- `tests/unit/test_orchestrator.py`（25 件）：信頼度の計算、`candidate_source` の選択、検索不許可・0 件時の `degraded`、取得件数（`max(30, limit×10)`）、件数の切詰め、`strategy`、カタログ upsert（不明曲の除外）、trace の段階時間とログ 1 行、介入時の除外・多様性強化・trace、非介入時に挙動が変わらないこと
- `tests/unit/test_retrieval.py`（22 件）：補助関数、曲 ID の正規化、重複排除・並べ替え、歌詞・音声のスコア統合と片側失敗時の重み切替え、音声重み 0 の扱い、本体 DB からのメタデータ補完、ジャンルの抽出
- `tests/unit/test_retrieval_context_builder_audio.py`（8 件）：歌詞・音声の埋め込み作成、音声失敗時の継続、音声クエリ埋め込みのキャッシュと同時要求の集約、失敗の非キャッシュ、`warm_audio_query_cache()`
- `tests/unit/test_rag_query_builder.py`（5 件）：構造化文脈の項目、LLM 無効・API キー無し・空入力時に構造化文脈を返すこと
- `tests/unit/test_audio_query_adapter.py`（2 件）：目標効果ごとの固定文
- `tests/unit/test_candidate_filter.py`（15 件）：アーティスト上限、除外リスト、介入時のアーティスト・ジャンル上限と緩和
- `tests/unit/test_stage_timing.py`（6 件）：計測、例外時の記録、合算、丸め、ログ文字列、インスタンス間の独立
- `tests/unit/test_query_snapshot.py`（5 件）、`tests/unit/test_retrieval_snapshot.py`（10 件）：スナップショットの内容（群、曝露、NULL と 0 の区別、順位）、設定による無効化、書込み失敗の握りつぶし
- `tests/unit/test_ab_bucketing.py`（16 件）：割当ての安定性、namespace による独立、キーの優先順位（4.3.2 と共通）、音声検索の群の決定と control 群で音声埋め込みを作らないこと
- `tests/unit/test_audio_evaluation.py`（8 件）、`tests/unit/test_audio_evaluation_cli.py`（5 件）、`tests/unit/test_audio_evaluation_export.py`（2 件）：オフライン評価と、そのスクリプト（4.12）
- `tests/unit/test_feedback_compat.py`（3 件）：`RecommendationServiceCompat.decide()` が本グループに委譲すること（4.7）
- `tests/integration/test_recommendations_api.py`（5 件）、`tests/contract/test_decide_contract.py`（11 件）：`/v1/recommendations/decide` の API と要求・応答スキーマ（4.1、4.2）
- 検証ツール：`scripts/decide_latency_probe.py`（段階時間の p50／p95 集計）、`scripts/smoke_audio_retrieval.py`（CLAP 埋め込みと音声 collection 検索の疎通確認。LLM を呼ばない）、`scripts/evaluate_audio_retrieval.py`、`scripts/export_audio_evaluation_samples.py`、`scripts/contract_smoke.py`／`contract_smoke_strict.py`（4.12 を参照）

---

### 4.3.2 再ランキングと効果学習：`application/recommendation_v2/`（reranker.py ほか）

#### (1) グループ概要

| 項目 | 内容 |
|---|---|
| 目的 | 候補検索（4.3.1）で得た候補を、運転者のフィードバック（親和度）、再生観測から学習した効果スコア、探索項、介入中の反復ペナルティで並べ替える。あわせて、効果スコアの算出、A/B 群の割当て、フィードバックと効果結果（再生観測の測定値）の記録を行う |
| ファイル数／行数 | 6 ファイル／1,417 行（`reranker.py`、`effect_scoring.py`、`effect_score_service.py`、`effect_outcome_recorder.py`、`feedback_recorder.py`、`ab_bucketing.py`） |
| 最終変更コミット | `6114919`（2026-09-20） |
| 呼び出し元 | `orchestrator.py`（`PersonalizationReranker.rerank()`、`ab_bucketing` による音声検索の A/B 割当て）、`compatibility/api_compat/recommendation_service.py`（`FeedbackRecorder`、`EffectOutcomeRecorder`。4.7 を参照）、`app/main.py`（`GET /v1/debug/effect-scores` が `EffectScoreService` を使用）、`filters.py`（`effect_scoring.artist_key()`）、`infrastructure/repositories/effect_score_repository.py`（`EffectEvent`、`TrackAttributes` の型）、`scripts/effect_score_replay.py`（`EffectScoreService.replay()`、`build_params()`） |
| 永続化先 | 参照：`music_user_track_event`（件数）、`music_user_track_score`＋`music_track_catalog`（親和度）、`music_track_effect_event`（効果結果）、`music_track_catalog`＋`music_track_feature`（アーティスト・ジャンル）。書込み：`music_user_track_event`、`music_user_track_score`（再集計）、`music_recommendation_feedback`、`music_track_effect_event`。いずれもリポジトリ経由（4.9 を参照） |
| 外部通信 | なし（DB のみ） |
| 主な設定 | 親和度：`RECOMMENDER_RERANKER_ENABLED`（既定 true）、`RECOMMENDER_RERANKER_MIN_FEEDBACK_EVENTS`（既定 20）、重み `_WEIGHT_SEMANTIC`／`_TRACK`／`_ARTIST`（既定 0.7／0.2／0.1）、`RECOMMENDER_RERANKER_TRACK_SIGNAL_SCALE`（既定 8.0）、`_ARTIST_SIGNAL_SCALE`（既定 12.0）、`RECOMMENDER_ARTIST_EXCLUDE_THRESHOLD`（既定 −6.0）、`_MIN_EVENTS`（既定 2）。効果項：`RECOMMENDER_EFFECT_RERANK_ENABLED`（既定 false）、`RECOMMENDER_EFFECT_WEIGHT`（既定 0.35）、`RECOMMENDER_EFFECT_SCALE`（既定 1.0）、`RECOMMENDER_EXPLORE_WEIGHT`（既定 0.15）、`RECOMMENDER_EFFECT_AB_ENABLED`（既定 false）、`RECOMMENDER_EFFECT_AB_TREATMENT_RATIO`（既定 0.5）。効果スコア算出：`RECOMMENDER_EFFECT_WINDOW_DAYS` ほか 11 項目（下表）。介入：`RECOMMENDER_INTERVENTION_REPEAT_PENALTY_WEIGHT`（既定 0.35）、`_GENRE_PENALTY_RATIO`（既定 0.5）、`_CONSERVATIVE_DISTANCE`（既定 1.5）、`_CONSERVATIVE_EXPLORE_FACTOR`（既定 0.0）。詳細は第 6 章を参照 |

#### 処理の流れ（`/v1/recommendations/decide` 内の再ランキング）

```
orchestrator ──► PersonalizationReranker.rerank(candidates, driver_id, context_id, intervention)
                   ├─ RECOMMENDER_RERANKER_ENABLED=false または候補 0 件 → そのまま返す（reason=disabled）
                   ├─ _ab_arm()                    A/B 群（control／treatment）を決める（ab_bucketing）
                   ├─ _load_personalization()      フィードバック件数の確認と親和度の読込み
                   ├─ _repeat_profile()            介入中の「効果がなかった試行」のアーティスト・ジャンル
                   ├─ _is_conservative()           目標帯との距離による保守モードの判定
                   ├─ （3 信号すべて無し）          → そのまま返す（reason=insufficient_feedback／no_signal）
                   ├─ _load_effect_scores()        treatment 群かつ効果項有効時のみ EffectScoreService.score()
                   │                                  └─ effect_score_repository → effect_scoring（純粋関数）
                   ├─ _excluded_artists()          否定が続いたアーティストを除外（親和度が使える場合のみ）
                   ├─ _blend() × 候補              生スコア（raw）を計算
                   ├─ raw の降順に並べ替え
                   └─ _annotate() / _explain()     score を squash 値に置換し、score_detail と推薦理由を追記
```

#### 再ランキングのスコア式

生スコア（並べ替えに使う値）は次のとおりである。応答の `score` には、生スコアをロジスティック関数 `1 / (1 + exp(−2 × raw))` で (0, 1) に写した値を入れる。並べ替えは生スコアで行う。

```
raw = W_sem × 意味スコア
    + W_trk × tanh(曲の累計フィードバック分 ÷ S_trk)
    + W_art × tanh(アーティストの累計フィードバック分 ÷ S_art)
    + W_eff × tanh(effect_mean ÷ S_eff)
    + W_exp × explore_bonus
    − W_rep × repeat_penalty
    − explore_damping
```

| 項 | 係数（設定、既定値） | 値の求め方 | 適用条件 |
|---|---|---|---|
| 意味スコア | `RECOMMENDER_RERANKER_WEIGHT_SEMANTIC`（0.7） | 候補検索のスコア（`candidate.score`） | 常に |
| 曲の親和度 | `_WEIGHT_TRACK`（0.2）、`_TRACK_SIGNAL_SCALE`（8.0） | `music_user_track_score.score`（イベント重みの合計。accept +4、manual_change −3、skip −1 等）を tanh で −1〜1 に写す | 親和度が使える場合（下記）。使えない場合は 0 |
| アーティスト親和度 | `_WEIGHT_ARTIST`（0.1）、`_ARTIST_SIGNAL_SCALE`（12.0） | 同一アーティスト（先頭アーティストを小文字化）の曲スコアの合計を tanh で写す | 同上 |
| 効果項 | `RECOMMENDER_EFFECT_WEIGHT`（0.35）、`RECOMMENDER_EFFECT_SCALE`（1.0） | 効果スコア `effect_mean`（下記）を tanh で写す | `RECOMMENDER_EFFECT_RERANK_ENABLED=true` かつ A/B 群が `treatment` |
| 探索項 | `RECOMMENDER_EXPLORE_WEIGHT`（0.15） | 効果スコアの `explore_bonus`（下記） | 同上 |
| 反復ペナルティ | `RECOMMENDER_INTERVENTION_REPEAT_PENALTY_WEIGHT`（0.35）、`_GENRE_PENALTY_RATIO`（0.5） | 同じ介入の過去の試行のうち判定が `plateau`／`worsening` の曲と同じアーティストなら 1.0。そうでなければ、候補のジャンルのうち当該試行のジャンルと重なる割合 × 0.5（0〜1 に制限） | 要求に `intervention_context` がある場合のみ |
| 探索の減衰 | `_CONSERVATIVE_EXPLORE_FACTOR`（0.0） | `W_exp × explore_bonus × (1 − 残存率)`。既定では探索項を全量打ち消す | `intervention_context.distance_to_target` ≥ `_CONSERVATIVE_DISTANCE`（1.5）の場合のみ |

親和度が「使える」とは、①当該運転者の `music_user_track_event` のうち `event_source='poc_observation'`（`/feedback` 由来）の件数が `RECOMMENDER_RERANKER_MIN_FEEDBACK_EVENTS`（既定 20）以上で、②`music_user_track_score` に曲またはアーティストのスコアがある場合をいう。使えない場合の理由はそれぞれ `insufficient_feedback`、`no_signal` である。親和度・効果項・反復ペナルティの 3 つは独立に判定し、いずれか 1 つでも有効なら並べ替えを行う。

#### 結果の理由コード（`RerankResult.reason`）

| 理由 | 条件 | `applied` |
|---|---|---|
| `disabled` | `RECOMMENDER_RERANKER_ENABLED=false`、または候補 0 件 | false |
| `insufficient_feedback`／`no_signal` | 親和度が使えず、効果項が無効で、反復ペナルティの対象も無い | false |
| `all_excluded` | アーティスト除外で候補が 0 件になった（元の順序のまま返す） | false |
| `intervention_only` | 反復ペナルティのみ有効 | true |
| `effect_only` | 効果項のみ有効（親和度は使えない） | true |
| `personalized` | 親和度のみ有効 | true |
| `personalized_with_effect` | 親和度と効果項がともに有効 | true |
| 上記 3 つ ＋ `+intervention` | `effect_only`／`personalized`／`personalized_with_effect` に反復ペナルティが加わった場合 | true |

`orchestrator.py` は、理由を `reranker.personalize`、A/B 群を `reranker.effect_arm` としてトレースの `tool_calls` に出力し、`applied=true` の場合の戦略名を `CHROMA_RAG_RERANKED`（効果項有効時は `CHROMA_RAG_RERANKED_EFFECT`）とする（4.3.1 を参照）。

#### 効果スコアの算出（`effect_scoring.py`）

| 段階 | 処理 | 既定値（設定） |
|---|---|---|
| ① 残差化 | 推薦はストレスの高い時点で起動するため、何を流しても状態が改善しやすい（平均への回帰）。そこで、全運転者の効果結果を「目標効果 × 開始時 Fusion 帯（`baseline_band`、1〜5）」ごとに平均し、各結果の改善量（`oriented_gain`）からその平均を差し引く。帯の件数が閾値未満なら差し引かず、生の改善量を使う | `RECOMMENDER_EFFECT_RESIDUALIZE_MIN_N`＝20 |
| ② 等級付け | `early_skip`＝−2、`late_skip`＝−1 は送信側の等級をそのまま使う。`good`／`neutral`／`bad` は送信側の等級を使わず、残差が閾値以上なら `good`（+1）、−閾値以下なら `bad`（−1）、その間は `neutral`（0）とし直す。`unknown`／`discarded` と未知の等級は採点しない | `RECOMMENDER_EFFECT_GRADE_THRESHOLD`＝0.5 |
| ③ 時間減衰 | 重み＝`exp(−経過日数 × ln2 ÷ 半減期)`。窓を超えたものは重み 0。未来時刻（時計ずれ）は経過 0 日とみなす | `RECOMMENDER_EFFECT_HALF_LIFE_DAYS`＝10.0、`RECOMMENDER_EFFECT_WINDOW_DAYS`＝30 |
| ④ 縮小推定 | 各キーの平均＝`Σ(重み×点数) ÷ (Σ重み ＋ k)`。0 に向けて縮小する | `RECOMMENDER_EFFECT_SHRINKAGE_K`＝3.0 |
| ⑤ 個人化 | 層ごとに、個人の平均と全運転者の平均を `β＝個人の証拠量 ÷ (個人の証拠量 ＋ k)` で混合する | `RECOMMENDER_EFFECT_PERSONAL_K`＝5.0 |
| ⑥ 階層の統合 | 曲（track）、アーティスト（artist）、ジャンル（genre）の 3 層について、寄与＝信頼度 × 事前分布の重みとし、加重平均を `effect_mean` とする。信頼度＝`全体の証拠量 ÷ (全体の証拠量 ＋ k)`。ジャンル層は曲の持つ複数ジャンルの集計値を平均して 1 キーとして扱う。3 層とも証拠が無ければ 0 | 事前分布：track 1.0／artist 0.6／genre 0.3（`RECOMMENDER_EFFECT_LAYER_PRIOR_*`）、`RECOMMENDER_EFFECT_LAYER_CREDIBILITY_K`＝4.0 |
| ⑦ 探索項 | `explore_bonus＝c × √( ln(1 ＋ 全事象の重み合計) ÷ (1 ＋ 当該曲の証拠量) )`（UCB 型）。証拠の少ない曲ほど大きい | `RECOMMENDER_EXPLORE_C`＝1.0 |

アーティストのキーは先頭アーティスト（`,` の前）を小文字化した値で、空の場合は `_unknown` とする。ジャンルは `music_track_feature` の `genres_json` と `tags_json` を合わせ、小文字化・重複除去した値である（`effect_score_repository.py`）。

#### A/B 群の割当て（`ab_bucketing.py`）

| 項目 | 内容 |
|---|---|
| キー | `intervention_context.intervention_id` → `context_id` → `driver_id` の順で最初に空でない値。介入中は試行ごとに `context_id` が変わるため、介入 ID を優先して 1 つの介入を同じ群に固定する |
| ハッシュ | `SHA-256(キー)`（名前空間を指定した場合は `"{名前空間}:{キー}"`）の先頭 4 バイトを符号なし整数とし、`0xFFFFFFFF` で割った値が比率未満なら `treatment`、それ以外は `control` |
| 名前空間 | 効果項の実験は空文字（抽出前の実装と同じ値になる）。音声検索の実験は `audio_retrieval`（`orchestrator.py`）。名前空間を分けて、2 つの実験の割当てが一致しないようにしている |
| 比率 | 効果項：`RECOMMENDER_EFFECT_AB_TREATMENT_RATIO`（既定 0.5）。0〜1 に制限する |
| 無効時の扱い | `RECOMMENDER_EFFECT_RERANK_ENABLED=false` なら常に `control`。有効かつ `RECOMMENDER_EFFECT_AB_ENABLED=false` なら常に `treatment`。キーが無い場合は `control` |

---

#### (2) ファイル別説明

##### ① `reranker.py`（507 行）

| 項目 | 内容 |
|---|---|
| 役割 | 候補の再ランキング。親和度・効果項・探索項・反復ペナルティを合成した生スコアで並べ替え、否定が続いたアーティストを除外する |
| 主要な公開要素 | `PersonalizationReranker`（`rerank()`）、`RerankResult`（`candidates`、`applied`、`reason`、`arm`、`effect_applied`） |
| 入力 | 候補（`RetrievedCandidate` のリスト）、`driver_id`、`context_id`、`InterventionContext`（任意） |
| 出力 | `RerankResult`。各候補の `score` を squash 値に置き換え、`score_detail` に `track_affinity`、`artist_affinity`、`rerank_raw`、`rerank_score` を書き込む。効果スコアの根拠となる層があれば `effect_mean`、`effect_signal`、`effect_n`、`explore_bonus` を、反復ペナルティ・探索の減衰が発生した場合に限り `repeat_penalty`、`explore_damping` を追加する |
| 処理概要 | 上記「処理の流れ」「再ランキングのスコア式」「結果の理由コード」のとおり |
| 主な判定規則 | ・アーティスト除外：アーティストの累計スコアが `RECOMMENDER_ARTIST_EXCLUDE_THRESHOLD`（既定 −6.0）以下、かつ否定イベント数が `RECOMMENDER_ARTIST_EXCLUDE_MIN_EVENTS`（既定 2）以上。親和度が使える場合にのみ適用する<br>・反復ペナルティの対象は `intervention.previous_results` のうち `result` が `plateau`／`worsening` の曲に限る。`previous_track_ids`（除外リスト）は使わない。対象曲のアーティストとジャンルは `EffectScoreRepository.fetch_track_attributes()` で DB から引く。アーティスト不明（`_unknown`）は対象から外す。ジャンル情報の無い候補はジャンルでは減点しない<br>・推薦理由（`why`）への追記：`effect_mean` > 0.05 かつ根拠の主たる層が track なら「this one measurably helped you before」、track 以外なら「similar tracks helped you before」、それ以外で曲の親和度 > 0.05 なら「you've liked this track before」、アーティスト親和度 > 0.05 なら「you like this artist」（英文を `; ` で連結） |
| 依存 | `ab_bucketing`、`effect_score_service`、`effect_scoring`（`artist_key`、`EffectScore`）、`models.RetrievedCandidate`、`FeedbackEventRepository`、`InteractionRepository`、`EffectScoreRepository`、`infrastructure.settings`、`schemas.recommender_service_models.InterventionContext` |
| 永続化 | 参照のみ（`music_user_track_event` の件数、`music_user_track_score`＋`music_track_catalog`、効果スコア経由で `music_track_effect_event`、`music_track_feature`） |
| 障害時の挙動 | 効果スコアの取得、反復ペナルティ用の属性取得で例外が発生した場合は警告ログを出し、その項を 0 として並べ替えを続ける。なお、各リポジトリ自体が DB 例外を捕捉して空の結果（件数 0、空集合）を返すため、DB 障害時は通常「フィードバック不足」「証拠なし」と同じ扱いになり、例外はここまで届かない |
| 備考 | ・`not personalization_ok and not effect_enabled and repeats.empty` の分岐の理由 `personalization_reason or "effect_disabled"` は、親和度が使えない場合に理由が必ず設定されるため、`effect_disabled` が返ることはない<br>・応答の `score` は squash 値であり、生スコアは `score_detail.rerank_raw` に残る<br>・反復ペナルティのジャンルには `tags_json` 由来の値も含まれるが、候補側のジャンルは検索結果の `genres` のみである |

##### ② `effect_scoring.py`（582 行）

| 項目 | 内容 |
|---|---|
| 役割 | 効果結果（`music_track_effect_event` の行）から、候補ごとの効果スコアを算出する純粋関数群。I/O は持たない |
| 主要な公開要素 | `EffectEvent`、`TrackAttributes`、`EffectScoringParams`（既定値は上表）、`EffectStatistics`、`EffectScore`（`effect_mean`、`explore_bonus`、`n_track_effective`、`layers`、`as_trace()`）、`LayerScore`、`artist_key()`、`compute_band_stats()`、`residualize()`、`grade_from_residual()`、`score_event()`、`decay_weight()`、`build_statistics()`、`score_candidate()`、`score_candidates()`、`explore_bonus()`、`grade_distribution()`、`grade_shift()`、定数 `TERMINAL_SCORES`、`NON_SCORING_GRADES`、`PHYSIOLOGICAL_GRADES`、`LAYERS`、`UNKNOWN_ARTIST` |
| 入力 | 効果結果のリスト、曲 ID → 属性（アーティスト、ジャンル）、パラメータ、基準時刻、運転者 ID |
| 出力 | 曲 ID → `EffectScore`。層ごとの全体・個人の証拠量と平均、混合値、信頼度、β を含む |
| 処理概要 | 上記「効果スコアの算出」①〜⑦のとおり。`build_statistics()` が①〜④を行って層ごと（全体／運転者別）の集計を作り、`score_candidate()` が⑤〜⑦を行う |
| 主な判定規則 | ・帯ごとの平均（①）は `good`／`neutral`／`bad` で、改善量と帯の両方がある事象のみから求める。運転者を区別しない全体の値で、当該事象自身も平均に含む（leave-one-out ではない）<br>・窓外の事象も等級付けは行い、重み 0 として集計に加える（再計算時の等級分布が窓に依存しないようにするため）<br>・`grade_shift()` は、残差化により送信側の等級から変わった件数を `good->neutral` 等の形で数える |
| 依存 | 標準ライブラリのみ |
| 永続化／外部通信 | なし |

##### ③ `effect_score_service.py`（159 行）

| 項目 | 内容 |
|---|---|
| 役割 | DB から効果結果と曲属性を読み、`effect_scoring` で効果スコアを算出する。過去履歴の再採点（リプレイ）も提供する |
| 主要な公開要素 | `EffectScoreService`（`score()`、`replay()`、`params`）、`EffectScoreBundle`（`scores`、`statistics`、`events`、`trace()`）、`build_params()` |
| 入力 | `score()`：候補の曲 ID、運転者 ID、基準時刻（既定は現在 UTC）、パラメータ（任意）。`replay()`：パラメータ、基準時刻、`all_history`（既定 true） |
| 出力 | `EffectScoreBundle`。`trace()` は窓内の事象数、採点数、除外数、重み合計、等級分布、残差化による等級の移動、帯ごとの件数・平均・残差化の適用有無を返す |
| 処理概要 | ・`score()`：窓（`window_days`）内の事象を取得し、事象のある全曲と候補曲の属性を取得してから統計を作り、候補を採点する。候補以外の曲の属性も取得するのは、アーティスト層・ジャンル層を埋めるためである<br>・`replay()`：全履歴（`fetch_all_events()`。実体は窓 36,500 日）または窓内の事象で統計を作り、候補は採点しない<br>・`build_params()`：設定 11 項目を `EffectScoringParams` に写す。コンストラクタでパラメータを渡さない場合は、呼び出しのたびに設定から作る |
| 依存 | `effect_scoring`、`EffectScoreRepository`、`infrastructure.settings` |
| 永続化 | 参照のみ（`music_track_effect_event`（`discarded` を除く）、`music_track_catalog`、`music_track_feature`） |
| 障害時の挙動 | リポジトリが DB 例外を捕捉して空リスト／空辞書を返すため、事象 0 件として算出し、全候補の `effect_mean`、`explore_bonus` は 0 になる |
| 備考 | ・`reranker.py` から `/decide` の経路で使われる（効果項有効かつ treatment 群の場合）<br>・`app/main.py` のモジュール変数 `effect_score_service` が `GET /v1/debug/effect-scores` で使う。同エンドポイントは確認用であり、並べ替えには影響しない |

##### ④ `effect_outcome_recorder.py`（62 行）

| 項目 | 内容 |
|---|---|
| 役割 | `POST /v1/recommendations/effect-outcome`（TAN_mimamori が再生観測の測定値を送る）の受付処理 |
| 主要な公開要素 | `EffectOutcomeRecorder`（`record()`）、`NON_SCORING_GRADES`（`unknown`、`discarded`） |
| 入力 | `RecommendationEffectOutcomeRequest`（再生セッション ID、コンテキスト ID、運転者 ID、曲 ID、目標効果、開始時・再生中の Fusion 平均と件数、カバレッジ率、改善量、暫定等級、不明理由、終了理由、完了率、スキップ位置、判定規則の版、発生時刻、metadata） |
| 出力 | `RecommendationEffectOutcomeResponse`（`result`＝`accepted`／`duplicate`、`event_key`、`baseline_band`、`message`） |
| 処理概要 | `TrackEffectEventRepository.record()` で 1 行を書き込み、INFO ログを出して応答を返す。`message` は、採点対象の等級なら「stored; not yet used for ranking (Phase 2 observation period)」、`unknown`／`discarded` なら「stored as {等級}; carries no learning signal」とする |
| 主な判定規則 | ・冪等性：キー `outcome:{play_session_id}` で `INSERT ... ON CONFLICT (event_key) DO UPDATE` を行う。再送時は全項目と `received_at` を上書きし（後勝ち）、`result="duplicate"` を返す。新規か更新かは `RETURNING (xmax = 0)` で判定する<br>・`baseline_band` は送信値を使わず、`baseline_mean` を四捨五入して 1〜5 に制限した値をリポジトリで求める<br>・`unknown`／`discarded` も保存する（集計時に除外する） |
| 依存 | `TrackEffectEventRepository`、`schemas.recommender_service_models` |
| 永続化 | `music_track_effect_event`（1 再生セッション 1 行） |
| 障害時の挙動 | 本クラスは例外を捕捉しない。リポジトリから `SQLAlchemyError` が送出された場合、`app/main.py` が HTTP 503（`{"detail": {"code": "EFFECT_OUTCOME_STORAGE_UNAVAILABLE", "message": ...}}`）に変換する。送信側が再送の要否をステータスで判断するためである。それ以外の例外は 500 になる。スキーマ違反（等級の値、各範囲外の値、空の再生セッション ID 等）は FastAPI の既定の 422 となり、本クラスは呼ばれない |
| 備考 | ・応答 `result` の型は `rejected` も許すが、本処理が `rejected` を返すことはない<br>・`message` の「まだ並べ替えに使わない（Phase 2 観測期間）」は、`RECOMMENDER_EFFECT_RERANK_ENABLED=true` の場合は実態と異なる<br>・`NON_SCORING_GRADES` は `effect_scoring.py` にも同じ定義がある |

##### ⑤ `feedback_recorder.py`（33 行）

| 項目 | 内容 |
|---|---|
| 役割 | `POST /v1/recommendations/feedback`（推薦後の運転者の反応）の記録 |
| 主要な公開要素 | `FeedbackRecorder`（`record()`） |
| 入力 | `RecommendationFeedbackRequest`（推薦 ID、コンテキスト ID、運転者 ID、曲 ID、ユーザー操作、観測時点（30／120 秒）、心拍・ストレス・感情の変化量、再生状態、送信元時刻）、変換後の操作（`LIKE`／`DISLIKE`／`SKIP`。`compatibility` 側で `accept`→`LIKE`、`manual_change`→`DISLIKE`、その他→`SKIP` に変換） |
| 出力 | `"accepted"` または `"duplicate"` |
| 処理概要 | ①`InteractionRepository.record_feedback_interaction()` で `music_user_track_event` に 1 行を追加する（重み `LIKE` +4、`DISLIKE` −3、`SKIP` −1、`event_source='poc_observation'`） ②新規に追加できた場合のみ、当該運転者の `music_user_track_score` を削除して全イベントから再集計する ③`RecommendationFeedbackRepository.record()` で `music_recommendation_feedback` に詳細を書き込む（重複でも毎回行う） |
| 主な判定規則 | ・`music_user_track_event` の冪等キーは `poc:{context_id}:{track_id}:{observe_at_sec}:{user_action}`（`ON CONFLICT DO NOTHING`）。同じキーの再送は `duplicate`<br>・`music_recommendation_feedback` は `(context_id, track_id, observe_at_sec)` で一意とし、再送時は内容を上書きする（後勝ち） |
| 依存 | `InteractionRepository`、`RecommendationFeedbackRepository`、`schemas.recommender_service_models` |
| 永続化 | `music_user_track_event`、`music_user_track_score`、`music_recommendation_feedback` |
| 障害時の挙動 | 3 つの書込みはいずれもリポジトリ内で例外を捕捉し、警告ログのみで続行する。このため、本 API は DB 障害時も 503 を返さない。イベントの追加に失敗した場合は追加件数 0 となり、応答は `duplicate` になる |
| 備考 | ・同じコンテキスト・曲・観測時点で操作だけが異なる再送は、`music_user_track_event` では別イベントとして追加される一方、`music_recommendation_feedback` では上書きとなり、両表の件数が一致しなくなる<br>・ここで追加したイベント数が、再ランキングの親和度を使い始める閾値（既定 20 件）の判定に使われる |

##### ⑥ `ab_bucketing.py`（74 行）

| 項目 | 内容 |
|---|---|
| 役割 | 決定的な A/B 群の割当て。効果項の実験（`reranker.py`）と音声検索の実験（`orchestrator.py`）が共用する |
| 主要な公開要素 | `CONTROL`（`"control"`）、`TREATMENT`（`"treatment"`）、`bucket_key()`、`assign_arm()` |
| 入力 | `bucket_key()`：`context_id`、`driver_id`、`InterventionContext`（任意）。`assign_arm()`：キー、treatment の比率、名前空間（既定は空文字） |
| 出力 | キー文字列（無ければ `None`）、群名 |
| 処理概要 | 上記「A/B 群の割当て」のとおり。状態を持たないため、同じ要求の再試行は同じ群に入る |
| 依存 | `hashlib`、`schemas.recommender_service_models.InterventionContext` |
| 永続化／外部通信 | なし。割当て結果は `orchestrator.py` がトレースと検索スナップショット（`effect_arm`、`audio_arm`）に記録する（4.3.1 を参照） |
| 備考 | 設定項目 `RECOMMENDER_EFFECT_AB_ENABLED` の UI 説明文（`settings.py`）は「`context_id` で分桶する」としているが、実装は介入 ID → `context_id` → `driver_id` の優先順である |

---

#### (3) 本グループが取り扱うデータ

| データ | 区分 | 保存先 | 備考 |
|---|---|---|---|
| 運転者 ID（`driver_id`） | 個人を識別し得る情報 | `music_user_track_event`、`music_user_track_score`、`music_recommendation_feedback`、`music_track_effect_event` | 効果結果の受付時に INFO ログへ出力する（既定では出力されない。7.3 を参照）。A/B 群のハッシュキーにもなり得る（介入 ID、`context_id` が無い場合） |
| フィードバック（操作、変換後の操作、観測時点）とその累計スコア・否定回数 | 利用履歴／個人の嗜好 | `music_user_track_event`、`music_user_track_score`、`music_recommendation_feedback` | 親和度とアーティスト除外の根拠になる |
| 心拍・ストレス・感情の変化量 | 生体由来データ | `music_recommendation_feedback` | 再ランキングには使わない |
| Fusion 平均（開始時・再生中）とその件数、開始時 Fusion 帯、改善量、カバレッジ率、等級 | 生体由来データ | `music_track_effect_event` | 効果スコアの根拠。帯ごとの平均は全運転者の値から求める |
| 再生状態（再生中か、曲 ID、再生位置）、終了理由、完了率、スキップ位置 | 利用履歴 | `music_recommendation_feedback`、`music_track_effect_event` | |
| 再生セッション ID、コンテキスト ID、介入 ID | 運用情報 | `music_track_effect_event`、`music_recommendation_feedback`、`music_user_track_event`（キーと metadata） | 介入 ID は保存しない（A/B キーとしてのみ使う） |
| 効果結果の metadata（送信側が任意に付ける辞書） | 運用情報 | `music_track_effect_event.metadata_json` | 内容は送信側（TAN_mimamori）に依存し、本サービスは検査しない |
| 効果スコア、層ごとの集計、A/B 群、理由コード | 運用情報 | 保存しない（応答の `score_detail`、トレースに含める） | |
| 曲 ID、アーティスト、ジャンル | 一般情報 | 参照のみ（`music_track_catalog`、`music_track_feature`） | |

ログには、効果結果の受付ごとに再生セッション ID、運転者 ID、曲 ID、等級、不明理由、開始時 Fusion 帯、改善量を INFO で出力する（`effect_outcome_recorder.py`）（ただし API サーバーはルートロガーを設定しないため、既定の起動方法では INFO ログは出力されない。7.3 を参照）。そのほかは、DB 障害時の警告（例外文）と効果スコア算出件数の DEBUG ログのみである。認証情報・トークンは扱わない。

#### (4) 関連テスト・検証ツール
- `tests/unit/test_reranker.py`（41 件）：有効・無効の判定、フィードバック件数による親和度の判定、スコア合成とアーティスト除外、squash による順序の保持、効果項と探索項、効果スコア取得失敗時の続行、A/B 群（効果項無効時の `control`、A/B 無効時の `treatment`、介入 ID によるキー固定）、反復ペナルティと保守モード、推薦理由の追記を検証する
- `tests/unit/test_effect_scoring.py`（45 件）：帯ごとの平均、残差化（件数不足時の生値利用）、等級付け、時間減衰と窓、縮小推定、層の統合と個人化、探索項、等級分布と等級の移動を検証する
- `tests/unit/test_effect_score_service.py`（16 件）：ジャンル JSON の正規化、窓と属性取得の範囲、トレース（残差化中の帯、閾値未満の帯、採点対象外の件数）、履歴が空の場合の 0 点、リプレイ（全履歴／窓内、閾値変更による等級の移動）、`build_params()` による設定の写しと既定値を検証する
- `tests/unit/test_effect_outcome_recorder.py`（17 件）：冪等キーの生成、`baseline_band` の算出（四捨五入、1〜5 への制限、基準値なし）、`accepted`／`duplicate` の応答、`unknown`／`discarded` の保存と文言、リポジトリ例外の伝播、および要求スキーマの検証（等級の語彙、値の範囲、空の識別子、目標効果）を検証する
- `tests/unit/test_feedback_recorder.py`（3 件）：イベント追加とスコア再集計、重複時の `duplicate`、重複時も詳細表へ書き込むことを検証する
- `tests/unit/test_ab_bucketing.py`（16 件）：割当ての決定性、キーが無い場合の `control`、比率 0／1 と範囲外の比率、空の名前空間が抽出前と同じ値になること、名前空間による独立性、比率への概ねの一致、キーの優先順位を検証する。あわせて、`orchestrator.py` の音声検索の A/B（総スイッチ無効・音声の重み 0 での `control`、A/B 無効時の `treatment`、`control` 群で音声埋め込みを求めないこと、検索スナップショットへの群の記録）も検証する
- `tests/unit/test_feedback_compat.py`（3 件）：操作の変換（`LIKE`／`DISLIKE`／`SKIP`）と `duplicate` の受け渡しを検証する（4.7 を参照）
- `tests/integration/test_effect_outcome_api.py`（7 件）：`/v1/recommendations/effect-outcome` の受付、再送時の `duplicate`、DB 障害時の 503、スキーマ違反の 422、デバッグ一覧を検証する
- `tests/integration/test_effect_scores_api.py`（6 件）：`GET /v1/debug/effect-scores` の応答（層ごとのトレース、適用中のパラメータ、曲 ID 未指定時の空リスト、`driver_id` の省略）と、同エンドポイントが `/decide` の処理を呼ばないことを検証する
- `tests/unit/test_orchestrator.py`：再ランキング結果のトレースへの反映と、介入時の `ab_bucket_key` を検証する（4.3.1 を参照）
- 検証ツール：`scripts/effect_score_replay.py`（パラメータを変えて保存済みの効果結果を再採点し、等級分布と残差化による移動を表示する。DB は参照のみ。4.12 を参照）

---

### 4.4 Spotify 連携：`application/spotify_oauth.py`、`application/core/`

#### (1) パッケージ概要

| 項目 | 内容 |
|---|---|
| 目的 | 運転者ごとの Spotify OAuth（認可コードフロー）を実行し、取得したアクセストークンを保存・更新して、Web 再生用のトークンを提供する。あわせて、Spotify の利用者データ（最近の再生、保存曲、プレイリスト、トップ曲）を取り込んで利用履歴として記録する同期処理を含む |
| ファイル数／行数 | 4 ファイル／357 行（`application/__init__.py` 1 行、`spotify_oauth.py` 154 行、`core/` 2 ファイル 202 行） |
| 最終変更コミット | `9b5ee53`（2026-07-21） |
| 呼び出し元 | ・`spotify_oauth.py`：`app/main.py`（`GET /v1/spotify/login`、`/v1/spotify/callback`、`/v1/spotify/player-token`、`/v1/spotify/status`）。HTTP の呼び出し元は TAN_mimamori（`/v1/spotify/player-token` の問合せと `/v1/spotify/login` へのリダイレクト）、`app/static/dashboard.html`（OAuth ボタンから `/v1/spotify/login` を開く）<br>・`core/spotify_user_data_sync_service.py`：`scripts/feature_builder_runner.py`（`--mode sync`、または `--mode pipeline --with-sync`） |
| 永続化先 | `music_spotify_token`（トークン。DB に書けない場合はプロセス内メモリ）、OAuth の state はプロセス内メモリのみ。同期処理は `music_track_catalog`、`music_user_track_event`、`music_user_track_score`（いずれもリポジトリ経由） |
| 外部通信 | Spotify Accounts サービス（`{SPOTIFY_ACCOUNTS_BASE_URL}/api/token`。コード交換・リフレッシュ）。同期処理は `SpotifyClient` 経由で Spotify Web API（`/me/player/recently-played`、`/me/tracks`、`/me/playlists`、`/playlists/{id}/tracks`、`/me/top/tracks` 等。4.8 を参照） |
| 主な設定 | `SPOTIFY_CLIENT_ID`、`SPOTIFY_CLIENT_SECRET`（いずれも既定なし、OAuth に必須）、`SPOTIFY_REDIRECT_URI`（既定 `http://127.0.0.1:18090/v1/spotify/callback`）、`SPOTIFY_SCOPE`（別名 `SPOTIFY_SCOPES`。既定 `streaming user-read-playback-state user-modify-playback-state user-read-recently-played user-library-read playlist-read-private playlist-read-collaborative user-top-read`）、`SPOTIFY_ACCOUNTS_BASE_URL`（既定 `https://accounts.spotify.com`）、`SPOTIFY_TOKEN`（静的トークン、既定なし）、`SPOTIFY_BASE_URL`（既定 `https://api.spotify.com/v1`。同期処理で使用）。詳細は第 6 章を参照 |

#### 処理の流れ（OAuth とトークン提供）

```
GET /v1/spotify/login?driver_id&return_url
   └─ SpotifyOAuthService.build_authorization_url()
        ├─ oauth_state_store.create()        state を発行しメモリに保持（driver_id, return_url）
        └─ 302 → {ACCOUNTS}/authorize?client_id&response_type=code&redirect_uri&scope&state&show_dialog=true
                         │（運転者が Spotify で許可）
GET /v1/spotify/callback?code&state&error
   ├─ oauth_state_store.consume(state)       一度限り取り出し（無ければ 400）
   ├─ SpotifyOAuthService.exchange_code()    POST {ACCOUNTS}/api/token（grant_type=authorization_code）
   │     └─ SpotifyTokenRepository.save_token_response()   music_spotify_token へ UPSERT（失敗時はメモリ）
   └─ return_url があれば 302、無ければ完了画面（HTML）
GET /v1/spotify/player-token?driver_id      ／   GET /v1/spotify/status?driver_id
   └─ SpotifyOAuthService.get_player_token()
        ├─ refresh_if_needed()  期限切れかつリフレッシュトークンありなら POST {ACCOUNTS}/api/token（grant_type=refresh_token）
        ├─ 有効な OAuth トークン → source="oauth"
        ├─ SPOTIFY_TOKEN が設定済み → source="static_env"
        └─ いずれも無し → available=false, source="none"
```

#### エンドポイントの構成（`app/main.py` 側、本パッケージを使うもの）

| パス | 入力 | 応答 | 異常時 |
|---|---|---|---|
| `GET /v1/spotify/login` | `driver_id`（既定 `driver_001`、1 文字以上）、`return_url`（任意） | 302（Spotify の認可画面） | `SPOTIFY_CLIENT_ID`／`SPOTIFY_CLIENT_SECRET` 未設定時 503 |
| `GET /v1/spotify/callback` | `code`、`state`、`error`（いずれも任意） | `return_url` があればそこへ 302。無ければ完了を知らせる HTML（ヘッダー `X-Spotify-Token-Expires-In` に残り秒数） | `error` 指定時 400、`code` 欠落時 400、state 不明・使用済み時 400（`invalid OAuth state`）、設定不足 503、トークン交換の HTTP エラー 503、`SQLAlchemyError` 503 |
| `GET /v1/spotify/player-token` | `driver_id`（既定 `driver_001`） | `SpotifyPlayerTokenResponse`（`available`、`access_token`、`token_type`、`scope`、`expires_in`、`source`） | 例外の捕捉なし（下記 (2) ① 障害時の挙動） |
| `GET /v1/spotify/status` | `driver_id`（既定 `driver_001`） | `SpotifyTokenStatusResponse`（`driver_id`、`authorized`、`scope`、`expires_in`）。トークン値は含めない | 同上 |
| `POST /v1/users/{driver_id}/spotify/sync`、`POST /v1/debug/users/{driver_id}/spotify/sync` | `SpotifySyncRequest` | 常に 410（`detail.code="INGEST_MOVED_TO_EXTERNAL_PIPELINE"`）。本パッケージの同期処理は呼ばない | — |

いずれのエンドポイントにも認証・認可の仕組みはない（4.1 を参照）。

---

#### (2) ファイル別説明

##### ① `spotify_oauth.py`（154 行）

| 項目 | 内容 |
|---|---|
| 役割 | Spotify OAuth（認可コードフロー）の認可 URL 生成、コード交換、トークンのリフレッシュ、Web 再生用トークンの提供 |
| 主要な公開要素 | `SpotifyOAuthService`（`build_authorization_url()`、`exchange_code()`、`refresh_if_needed()`、`get_player_token()`）、`InMemoryOAuthStateStore`（`create()`、`consume()`）、`oauth_state_store`（モジュール単位の唯一のインスタンス）、`OAuthState`（`driver_id`、`return_url`）、`SpotifyOAuthConfigError` |
| 入力 | 運転者 ID、戻り先 URL（任意）、認可コード、state |
| 出力 | 認可 URL（文字列）、`SpotifyTokenSnapshot`（4.9 を参照）、`SpotifyPlayerTokenResponse` |
| 処理概要 | ・認可 URL：`{SPOTIFY_ACCOUNTS_BASE_URL}/authorize` に `client_id`、`response_type=code`、`redirect_uri`（`SPOTIFY_REDIRECT_URI`）、`scope`（`SPOTIFY_SCOPE` をそのまま）、`state`、`show_dialog=true` を付ける。PKCE（`code_challenge`）は使わない<br>・state：`secrets.token_urlsafe(24)`（32 文字）で生成し、`OAuthState(driver_id, return_url)` と対応付けてプロセス内の辞書に保持する。`consume()` は辞書から取り出して削除するため一度限り有効である。空・未知の state は `None` を返す<br>・コード交換：`POST {SPOTIFY_ACCOUNTS_BASE_URL}/api/token`（`grant_type=authorization_code`、`code`、`redirect_uri`）。クライアント認証は `Authorization: Basic base64(client_id:client_secret)`。タイムアウト 8 秒。応答 JSON を `SpotifyTokenRepository.save_token_response()` で state に記録された運転者 ID に対して保存する<br>・リフレッシュ（`refresh_if_needed()`）：保存済みトークンが無ければ `None`、有効期限内ならそのまま返す。期限切れでリフレッシュトークンが無ければ `None`。期限切れでリフレッシュトークンがあれば `grant_type=refresh_token` で同じエンドポイントを呼び、結果を保存して返す<br>・`get_player_token()`：リフレッシュ後のトークンが有効なら `source="oauth"`（`access_token`、`token_type`、`scope`、`expires_in` を設定）、そうでなく `SPOTIFY_TOKEN` が設定されていれば `source="static_env"`（`token_type="Bearer"`、`scope` と `expires_in` は `None`）、どちらも無ければ `available=false`、`source="none"` を返す |
| 主な判定規則 | ・`SPOTIFY_CLIENT_ID` または `SPOTIFY_CLIENT_SECRET` が空の場合、認可 URL 生成・コード交換・リフレッシュの各処理で `SpotifyOAuthConfigError` を送出する（リフレッシュは実際に交換が必要な場合のみ検査する）<br>・トークンの期限切れ判定は `SpotifyTokenSnapshot.is_expired`（有効期限まで 30 秒以内なら期限切れとみなす。有効期限が無いトークンは期限切れにならない）<br>・リフレッシュ応答にリフレッシュトークンが含まれない場合は、既存のリフレッシュトークンを引き継ぐ（リポジトリ側の処理） |
| 依存 | `infrastructure.repositories.spotify_token_repository`（`SpotifyTokenRepository`、`SpotifyTokenSnapshot`）、`infrastructure.settings`、`schemas.spotify_auth_models`、`httpx` |
| 永続化 | state：プロセス内メモリ（`oauth_state_store`）のみ。有効期限・件数上限・削除処理はなく、使われなかった state はプロセス終了まで残る。プロセス間・複数ワーカー間では共有されない<br>トークン：`music_spotify_token`（`driver_id` を主キーとする UPSERT。`access_token`、`token_type`、`scope`、`expires_at`、`refresh_token`、`updated_at`）。`SQLAlchemyError` で書けない場合はプロセス内メモリ（`_memory_tokens`）に保存し、読込み時も DB エラー時・該当行なしの場合はメモリを参照する（4.9 を参照） |
| 外部通信 | Spotify Accounts `POST {SPOTIFY_ACCOUNTS_BASE_URL}/api/token`（コード交換・リフレッシュ、タイムアウト 8 秒） |
| 障害時の挙動 | ・トークンエンドポイントが 4xx／5xx を返した場合は `raise_for_status()` で `httpx.HTTPStatusError` を送出する。`/v1/spotify/callback` は `HTTPError` を捕捉して 503 を返す<br>・`/v1/spotify/player-token`・`/v1/spotify/status` はリフレッシュ時の例外（`HTTPError`、`SpotifyOAuthConfigError`）を捕捉しないため、FastAPI 既定の 500 となり、`SPOTIFY_TOKEN` への代替には進まない |
| スコープ検査 | 本リポジトリにはスコープの充足を検査する処理はない。要求するスコープは `SPOTIFY_SCOPE` の値をそのまま認可 URL に付け、付与されたスコープ（トークン応答の `scope`）をそのまま保存・返却する |
| 備考 | ・`/v1/spotify/callback` は state に記録した `return_url` へ検証なしでリダイレクトする（許可するホストの制限はない）<br>・`/v1/spotify/login` が受け付けるクエリは `driver_id` と `return_url` のみで、他のクエリ（`scope`、`show_dialog` 等）は無視される<br>・`SPOTIFY_SCOPE` の既定値には `user-read-email`、`user-read-private` を含まない<br>・リポジトリ層が `SQLAlchemyError` を捕捉してメモリに退避するため、`/v1/spotify/callback` の `SQLAlchemyError` 分岐（503）に到達する経路は本リポジトリのコードからは確認できない<br>・トークンのリフレッシュを行うのは本ファイルのみである。`SpotifyClient`（4.8）は保存済みトークンが期限切れの場合リフレッシュせず、`SPOTIFY_TOKEN`、さらに無ければ模擬データに切り替える<br>・本ファイル自体はログを出力しない |

##### ② `core/spotify_user_data_sync_service.py`（200 行）

| 項目 | 内容 |
|---|---|
| 役割 | 運転者の Spotify 利用データを取得し、楽曲カタログと利用履歴イベントを保存して、運転者×楽曲のスコアを再計算する |
| 主要な公開要素 | `SpotifyUserDataSyncService`（`sync()`）、`EVENT_WEIGHTS` |
| 入力 | `SpotifySyncRequest`（`driver_id`、`sources`：`recently_played`／`saved_tracks`／`playlists`／`top_tracks` の部分集合（既定は全て）、`limit`：1〜200、既定 50） |
| 出力 | `SpotifySyncResponse`（`upserted_tracks`、`inserted_events`、`status`：`ok`／`partial`／`failed`、`message`） |
| 処理概要 | ①指定された取得元ごとに `SpotifyClient` で曲を取得し、曲ごとにイベントを作る（最近の再生 → `recent_play`、保存曲 → `saved`、プレイリスト → 各プレイリストの曲ごとに `playlist_add`、トップ曲 → `top_track`） ②`TrackCatalogRepository.upsert_tracks()` で楽曲を `music_track_catalog` に UPSERT する ③`InteractionRepository.insert_events()` でイベントを `music_user_track_event` に追加する（`event_key` 重複は無視） ④`rebuild_user_track_scores(driver_id)` で当該運転者の `music_user_track_score` を作り直す |
| 主な判定規則 | ・イベントの重み：`recent_play` 1.0、`saved` 5.0、`playlist_add` 3.0、`top_track` 4.0<br>・イベント時刻：`played_at`／`saved_at`／`playlist_added_at` を ISO 8601 として解釈し、無い・解釈できない場合は現在時刻（UTC）。`top_track` は常に現在時刻<br>・`event_key` は `spotify:{driver_id}:{event_type}:{track_id}:{playlist_id}:{識別値}` とする。識別値は `played_at`、`saved_at`、`playlist_added_at`、`rank` の最初に存在するもの、いずれも無ければ `snapshot`<br>・`track_id` が空の曲はイベントにしない<br>・新規イベントまたは UPSERT 件数が 1 件以上なら `ok`、いずれも 0 件なら `partial` |
| 依存 | `infrastructure.adapters.spotify_client.SpotifyClient`、`infrastructure.repositories.interaction_repository`、`infrastructure.repositories.track_catalog_repository`、`schemas.sync_models` |
| 永続化 | `music_track_catalog`、`music_user_track_event`（`metadata_json` に再生・保存・追加時刻、プレイリスト ID と名前、順位）、`music_user_track_score`（当該運転者分を削除して再作成） |
| 外部通信 | Spotify Web API（`SpotifyClient` 経由。4.8 を参照） |
| 障害時の挙動 | 取得中の例外はすべて捕捉し、警告ログ（運転者 ID と例外メッセージ）を出して `status="failed"`（`message` に例外メッセージ）を返す。この場合 DB には書き込まない。DB 書込み時の例外は捕捉しない |
| 備考 | ・`app/main.py` の `POST /v1/users/{driver_id}/spotify/sync` は 410 を返すのみで本クラスを呼ばない。現在の呼び出し元は `scripts/feature_builder_runner.py` のみである<br>・`SpotifyClient` は有効なトークン（運転者の OAuth トークン、無ければ `SPOTIFY_TOKEN`）が無い場合に模擬楽曲を返すため、その場合は模擬楽曲がカタログとイベントに保存される |

##### ③ `core/__init__.py`（2 行）

`application.core` をパッケージとして宣言するためのファイル。内容は docstring（`"""Recommendation services."""`）のみで、処理は持たない。

##### ④ `application/__init__.py`（1 行）

`application` をパッケージとして宣言するためのファイル。内容は docstring 1 行（`"""Application services."""`）のみで、処理は持たない。

---

#### (3) 本パッケージが取り扱うデータ

| データ | 区分 | 保存先 | 備考 |
|---|---|---|---|
| 運転者 ID（`driver_id`） | 個人を識別し得る情報 | `music_spotify_token`、`music_user_track_event`、`music_user_track_score`、OAuth state（メモリ） | `/v1/spotify/*` のクエリ、`/v1/spotify/status` の応答、警告ログに含まれる |
| Spotify アクセストークン、リフレッシュトークン | 認証情報・トークン | `music_spotify_token`（平文）、DB 不可時はプロセス内メモリ | アクセストークンは `/v1/spotify/player-token` の応答本文で返す。リフレッシュトークンは応答に含めない |
| トークンのスコープ、有効期限 | 認証情報・トークン（付随情報） | `music_spotify_token` | `/v1/spotify/player-token`・`/v1/spotify/status` の応答に含まれる |
| `SPOTIFY_CLIENT_SECRET`、`SPOTIFY_TOKEN` | 認証情報・トークン | 設定（環境変数・`.env`） | クライアント秘密鍵は Basic 認証ヘッダーとしてのみ送信する。`SPOTIFY_TOKEN` は `/v1/spotify/player-token` の応答本文で返し得る |
| OAuth state、戻り先 URL（`return_url`） | 運用情報 | プロセス内メモリ（期限なし） | |
| 再生履歴（再生時刻）、保存曲（保存時刻）、プレイリスト（ID・名前・追加時刻）、トップ曲の順位 | 個人の嗜好／利用履歴 | `music_user_track_event`（`metadata_json`）、`music_user_track_score` | 同期処理（②）のみ |
| 楽曲情報（楽曲 ID、曲名、アーティスト、アルバム等） | 一般情報 | `music_track_catalog` | |

`spotify_oauth.py` はログを出力しない。トークン保存のメモリ退避時と読込み失敗時に、リポジトリ（4.9）が運転者 ID と例外メッセージを警告ログに出力する。同期処理（②）は取得失敗時に運転者 ID と例外メッセージを警告ログに出力する。トークン値をログに出力する箇所はない。

#### (4) 関連テスト・検証ツール
- `tests/unit/test_spotify_oauth.py`（7 件）：state の生成と一度限りの消費、未知・空の state、認可 URL の内容（client_id、state）、設定不足時の `SpotifyOAuthConfigError`、player-token の取得元の優先順位（`static_env` への代替、取得元なしで `available=false`）を検証する
- `tests/unit/test_token_repository.py`（6 件）：`SpotifyTokenSnapshot` の期限切れ判定（期限なし、未来、過去、30 秒の猶予）、DB エラー時のメモリへの退避と読込み、期限切れ時に `get_access_token()` が `None` を返すことを検証する（4.9 を参照）
- `tests/integration/test_disabled_endpoints.py`（3 件）：`/v1/users/{driver_id}/spotify/sync`、`/v1/debug/users/{driver_id}/spotify/sync`（ほか `/v1/track-features/build`）が 410 を返すことを検証する
- 検証ツール：`scripts/feature_builder_runner.py`（`--mode sync`、`--mode pipeline --with-sync` で②を実行）、`scripts/contract_smoke.py`・`scripts/contract_smoke_strict.py`（同期エンドポイントが 410 と `INGEST_MOVED_TO_EXTERNAL_PIPELINE` を返すことを確認）、`tool/settings_ui/checks.py`（`SPOTIFY_CLIENT_ID`／`SECRET` の有無と `SPOTIFY_REDIRECT_URI` のパス・ホストを点検。4.14 を参照）

---

### 4.5 ダッシュボード・DB ビューア：`application/dashboard/`

#### (1) パッケージ概要

| 項目 | 内容 |
|---|---|
| 目的 | 開発・運用確認用の画面（`/dashboard`、`/db-viewer`。HTML は 4.1 を参照）が使う参照 API の処理を提供する。DB とベクトルストア（Chroma）の件数・状態の集計と、許可した DB テーブル・Chroma コレクションの内容の閲覧を行う |
| ファイル数／行数 | 3 ファイル／371 行 |
| 最終変更コミット | `c089b15`（2026-10-02） |
| 呼び出し元 | `app/main.py`（モジュール読込み時に `DashboardSummaryService()`、`DbViewerService()` を 1 つずつ生成し、`GET /v1/debug/dashboard/summary`、`/v1/debug/db/tables`、`/v1/debug/db/table/{table_name}`、`/v1/debug/chroma/rows` から呼ぶ）。HTTP の呼び出し元は `app/static/dashboard.html`（サマリー）、`app/static/db_viewer.html`（テーブル一覧・行・Chroma 行）、`scripts/contract_smoke_strict.py`（推薦が空の場合の診断情報として `/v1/debug/chroma/rows`、`/v1/debug/dashboard/summary` を取得） |
| 永続化先 | 参照のみ（`music_track_catalog`、`music_track_feature`、`music_user_track_event`、`music_user_track_score`、`music_recommendation_feedback`、`music_spotify_token`、Chroma の歌詞・メタデータ用コレクション）。ただし後述のとおり、Chroma のコレクションが存在しない場合はサービス生成時に作成される |
| 外部通信 | なし（PostgreSQL と Chroma への接続のみ。`CHROMA_HOST` 設定時は Chroma サーバーへの HTTP 接続） |
| 主な設定 | DB 接続（`DATABASE_URL`）、Chroma の接続・コレクション設定（`CHROMA_PERSIST_PATH`、`CHROMA_HOST`、`CHROMA_PORT`、`CHROMA_COLLECTION`、`CHROMA_NAMESPACE` 等）、サマリーに表示する実行時設定（埋め込みモデル、LLM の有効・モデル、`RECOMMENDER_MAX_PER_ARTIST`）。詳細は第 6 章を参照 |

#### エンドポイントの構成（`app/main.py` 側）

| パス | 入力 | 処理 | 応答 |
|---|---|---|---|
| `GET /v1/debug/dashboard/summary` | `driver_id`（任意） | `DashboardSummaryService.get_summary()` | `DashboardSummaryResponse`（`db`、`driver`、`vector_store`、`runtime`） |
| `GET /v1/debug/db/tables` | なし | `DbViewerService.list_tables()` | 許可テーブルごとの行数 |
| `GET /v1/debug/db/table/{table_name}` | `limit`（1〜500、既定 100）、`offset`（0 以上、既定 0） | `DbViewerService.list_table_rows()` | 指定テーブルの行（秘匿列はマスク） |
| `GET /v1/debug/chroma/rows` | `limit`（1〜200、既定 50）、`offset`（0 以上、既定 0）、`include_embeddings`（既定 false） | `DbViewerService.list_chroma_rows()` | Chroma のレコード |

いずれのエンドポイントにも認証・認可の仕組みはない（4.1 を参照）。

---

#### (2) ファイル別説明

##### ① `db_viewer_service.py`（165 行）

| 項目 | 内容 |
|---|---|
| 役割 | DB ビューア画面の API。許可したテーブルの行数と行を返し、Chroma コレクションのレコードを返す |
| 主要な公開要素 | `DbViewerService`（`list_tables()`、`list_table_rows()`、`list_chroma_rows()`）、`REDACTED`（`***redacted***`）、`_ALLOWED_TABLES`、`_SECRET_COLUMNS`、`_redact_row()` |
| 入力 | テーブル名、件数（`limit`）、開始位置（`offset`）、埋め込みベクトルを含めるか（`include_embeddings`） |
| 出力 | `DbViewerTablesResponse`（テーブル名と行数）、`DbViewerTableRowsResponse`（テーブル名、`limit`、`offset`、総行数、行の辞書の一覧）、`DbViewerChromaRecordsResponse`（`available`、`init_error`、`persist_path`、`collection_name`、総件数、レコード一覧） |
| 表示するテーブル（並び順） | `music_track_catalog`（`updated_at` 降順）、`music_track_feature`（`updated_at` 降順）、`music_user_track_event`（`event_at` 降順、`id` 降順）、`music_user_track_score`（`updated_at` 降順）、`music_recommendation_feedback`（`received_at` 降順、`id` 降順）、`music_spotify_token`（`updated_at` 降順）の 6 テーブル。いずれも NULL は末尾、同値は主キー相当の列で整列する |
| 処理概要 | ・`list_tables()`：6 テーブルそれぞれについて `SELECT COUNT(*)` を実行して行数を返す<br>・`list_table_rows()`：テーブル名を前後空白除去して許可リストと照合し、`SELECT * FROM {テーブル} ORDER BY {上記の並び順} LIMIT :limit OFFSET :offset` を実行する。全列を取得し、各行に秘匿列のマスキングを適用して返す。総行数も別途取得する<br>・`list_chroma_rows()`：`ChromaTrackVectorStore.list_tracks()` でコレクションからメタデータと文書（`include_embeddings=true` の場合は埋め込みも）を取得し、レコードごとに `track_id`、`metadata`、`document`、`embedding_dim`（次元数）、`embedding_preview`（先頭 8 要素）を返す。埋め込みベクトルの全体は返さない |
| 主な判定規則 | ・許可リストに無いテーブル名は 400（`table '{名前}' is not allowed for debug viewer`）。SQL に埋め込むテーブル名と並び順は許可リストの値に限られる<br>・秘匿列のマスキング（redaction）：`music_spotify_token` の `access_token` と `refresh_token` は、値がある場合に `***redacted***` に置き換える。列自体は残すため、トークンの有無は分かる。値が空・NULL の場合はそのまま返す。他のテーブルには適用しない<br>・`limit` はテーブル行で 1〜500（既定 100）、Chroma 行で 1〜200（既定 50）、`offset` は 0 以上に丸める（API 側の検証と同じ範囲）<br>・Chroma 行は `CHROMA_NAMESPACE` が設定されていれば `vector_namespace` で絞り込む。絞り込み結果が 0 件で、厳格検証（`VECTOR_COLLECTION_STRICT_VALIDATION`）が無効の場合は絞り込みなしで再取得する（4.8 を参照）。総件数（`total_rows`）はコレクション全体の件数（絞り込みなし）である |
| 依存 | `infrastructure.db.get_engine`、`infrastructure.vector_store.chroma_store.ChromaTrackVectorStore`、`app.schemas.db_viewer_models`、FastAPI（`HTTPException`）、SQLAlchemy |
| 永続化 | 参照のみ（上記 6 テーブル、Chroma の歌詞・メタデータ用コレクション（既定名 `track_features_v1`）） |
| 障害時の挙動 | ・行数の取得失敗は 0 件として扱う（例外は返さない）<br>・行の取得失敗は 503 とし、例外メッセージを `detail` にそのまま返す<br>・Chroma が利用できない場合は `available=false`、`init_error`（初期化時の例外メッセージ）、空の一覧を返す。取得中の例外は空の一覧として扱う |
| 備考 | ・サービス生成時に `ChromaTrackVectorStore()` を既定（読取り専用でない）で生成するため、コレクションが存在しない場合は `get_or_create_collection()` により作成される<br>・`music_track_feature` の行には埋め込みベクトル（`embedding_vector_json`）と歌詞本文（`lyrics_text`）がそのまま含まれる<br>・`music_recommendation_feedback` の行には運転者 ID と心拍・ストレス・感情の変化量が含まれ、マスキングの対象外である |

##### ② `summary_service.py`（204 行）

| 項目 | 内容 |
|---|---|
| 役割 | ダッシュボード画面に表示する集計値（DB の件数、運転者別の状況、ベクトルストアの状態、実行時設定）を返す |
| 主要な公開要素 | `DashboardSummaryService`（`get_summary(driver_id=None)`） |
| 入力 | 運転者 ID（任意） |
| 出力 | `DashboardSummaryResponse`（生成時刻、`db`、`driver`、`vector_store`、`runtime`） |
| 処理概要 | ・`db`：楽曲カタログ件数、楽曲特徴量の件数（全体、`ready`、`pending`、`building`、`failed` 別）、特徴量の準備率（`ready` 件数÷カタログ件数、上限 1.0、小数 4 桁）、利用履歴イベント件数、運転者×楽曲スコア件数、最新イベント時刻、最新の特徴量構築時刻を 1 本の SQL で集計する<br>・`driver`（運転者 ID 指定時のみ）：保存済み Spotify トークンの有無（`spotify_authorized`）、期限切れか、残り秒数、スコープ（`SpotifyTokenRepository.get_snapshot()`）と、その運転者のイベント件数（全体、直近 7 日）、正・負のスコア件数、最新イベント時刻<br>・`vector_store`：Chroma の利用可否、初期化エラー、保存先パス（`CHROMA_HOST` 設定時は `http://{host}:{port}`）、コレクション名、件数<br>・`runtime`：埋め込みモデル名（`effective_embedding_model`）、LLM の有効・無効（`effective_llm_enabled`）とモデル名、`RECOMMENDER_MAX_PER_ARTIST` |
| 主な判定規則 | 運転者 ID は前後空白を除去し、空なら運転者別の集計を行わない（既定値の `DashboardDriverSummary` を返す） |
| 依存 | `infrastructure.db.get_engine`、`infrastructure.repositories.spotify_token_repository`、`infrastructure.settings`、`infrastructure.vector_store.chroma_store`、`app.schemas.dashboard_models` |
| 永続化 | 参照のみ（`music_track_catalog`、`music_track_feature`、`music_user_track_event`、`music_user_track_score`、`music_spotify_token`、Chroma） |
| 障害時の挙動 | DB 集計の失敗は既定値（0 件）で返す。運転者別集計の失敗も 0 件として返す。トークン取得は DB エラー時にメモリの値を参照する（4.9）。Chroma が使えない場合は件数 `None` |
| 備考 | ・トークンのリフレッシュは行わない。アクセストークン・リフレッシュトークンの値は応答に含めない<br>・①と同様に、サービス生成時に `ChromaTrackVectorStore()` を既定（読取り専用でない）で生成する<br>・ダッシュボード画面（`app/static/dashboard.html`）には、410 を返す `POST /v1/debug/users/{driver}/spotify/sync` と `POST /v1/track-features/build` を呼ぶ操作が残っている（4.1、4.4、4.6 を参照） |

##### ③ `__init__.py`（2 行）

`application.dashboard` をパッケージとして宣言するためのファイル。内容は docstring（`"""Dashboard support services."""`）のみで、処理は持たない。

---

#### (3) 本パッケージが取り扱うデータ

| データ | 区分 | 保存先 | 備考 |
|---|---|---|---|
| 運転者 ID（`driver_id`） | 個人を識別し得る情報 | 参照のみ | サマリーのクエリと応答、DB ビューアの `music_user_track_event`・`music_user_track_score`・`music_recommendation_feedback`・`music_spotify_token` の行に含まれる |
| 利用履歴イベント（再生・保存・プレイリスト追加の時刻、プレイリスト名）、運転者×楽曲スコア | 利用履歴／個人の嗜好 | 参照のみ | DB ビューアで行単位に表示する。サマリーは件数のみ |
| 推薦後のフィードバック（ユーザー操作、心拍・ストレス・感情の変化量、再生状態） | 利用履歴／生体由来データ | 参照のみ（`music_recommendation_feedback`） | DB ビューアでマスクせずに表示する |
| Spotify アクセストークン、リフレッシュトークン | 認証情報・トークン | 参照のみ（`music_spotify_token`） | DB ビューアでは `***redacted***` に置き換える。サマリーには値を含めない |
| トークンのスコープ、有効期限 | 認証情報・トークン（付随情報） | 参照のみ | DB ビューアとサマリーの両方で表示する |
| 楽曲情報、歌詞本文、埋め込みベクトル（Chroma では次元数と先頭 8 要素のみ） | 一般情報 | 参照のみ | |
| Chroma の保存先パス・接続先、初期化エラー、例外メッセージ | 運用情報 | 参照のみ | 応答に含まれる |

本パッケージのファイルはログを出力しない。DB の行取得に失敗した場合は、例外メッセージを 503 応答の本文で返す。いずれのエンドポイントにも認証・認可の仕組みはなく、秘匿列のマスキングは `music_spotify_token` の 2 列に限られる。

#### (4) 関連テスト・検証ツール
- `tests/unit/test_db_viewer_redaction.py`（2 件）：`music_spotify_token` の `access_token`・`refresh_token` が `***redacted***` に置き換わり（値が無い列はそのまま）、他の列は変わらないこと、他のテーブルの行は変更されないことを、DB 接続を差し替えて検証する
- `summary_service.py` と `list_chroma_rows()` を対象とするテストはない
- 検証ツール：`scripts/contract_smoke_strict.py`（推薦結果が空の場合の診断として `/v1/debug/chroma/rows`、`/v1/debug/dashboard/summary` を取得する）。画面は `/dashboard`、`/db-viewer`（4.1 を参照）

---

### 4.6 楽曲特徴量の構築：`application/track_features/`

#### (1) パッケージ概要

| 項目 | 内容 |
|---|---|
| 目的 | 楽曲カタログの曲について、歌詞（LRCLIB から取得）とプレイリスト名から得た語を含む埋め込み用テキストを作り、埋め込みベクトルを生成して、DB（`music_track_feature`）とベクトルストア（Chroma の歌詞・メタデータ用コレクション）に登録する |
| ファイル数／行数 | 4 ファイル／605 行 |
| 最終変更コミット | `25af203`（2026-09-30） |
| 呼び出し元 | `scripts/feature_builder_runner.py` のみ（`TrackFeatureBuilderService` を生成し、`--mode` に応じて `seed_known_metadata()`、`index_ready()`、`build_missing()`、`count_missing()` を呼ぶ）。サービス本体（`app/main.py`）からは呼ばれない。`POST /v1/track-features/build` は常に 410（`detail.code="INGEST_MOVED_TO_EXTERNAL_PIPELINE"`）を返し、本パッケージを使わない |
| 永続化先 | `music_track_feature`（登録・更新）、Chroma の歌詞・メタデータ用コレクション（既定名 `track_features_v1`。UPSERT）。参照のみ：`music_track_catalog`、`music_user_track_event` |
| 外部通信 | LRCLIB（`GET {LRCLIB_BASE_URL}/get`、歌詞の取得）、埋め込み API（OpenAI 互換。`create_embedding_model()` 経由、4.8 を参照） |
| 主な設定 | `LRCLIB_BASE_URL`（既定 `https://lrclib.net/api`）、埋め込みの設定（`EMBEDDING_PROVIDER`、`EMBEDDING_BASE_URL`、`EMBEDDING_API_KEY`、`EMBEDDING_MODEL`、`EMBEDDING_TIMEOUT_SECONDS`、`EMBEDDING_DIMENSIONS`。未設定時は `OPENAI_*` の値を用いる）、Chroma の設定（`CHROMA_PERSIST_PATH`、`CHROMA_HOST`、`CHROMA_COLLECTION`、`CHROMA_NAMESPACE` 等）、DB 接続（`DATABASE_URL`）。詳細は第 6 章を参照 |

#### 処理の流れ（`scripts/feature_builder_runner.py` の `pipeline` モード）

```
（--with-sync 指定時）SpotifyUserDataSyncService.sync()      4.4 (2) ②
  │
  ├─ seed_known_metadata()   music_track_catalog → music_track_feature に pending で登録
  ├─ index_ready()           埋め込み済みの行を Chroma に再登録
  └─ build_missing()         埋め込み未作成の行ごとに：
        ├─ mark_building()                 状態を building に
        ├─ LrclibMetadataClient.fetch_lyrics()   歌詞と言語を取得
        ├─ load_playlist_context_terms()   その曲を含むプレイリスト名を取得し語に分解
        ├─ 埋め込み用テキストの作成 → EmbeddingModel.embed()
        ├─ ChromaTrackVectorStore.upsert_track()
        └─ save_feature_success()（失敗時 save_feature_failure()）
```

`--mode` は `pipeline`（既定）、`sync`、`seed`、`index`、`build`、`status` の 6 種で、`--driver-scoped`（既定 true）の場合、seed と index は `--driver-id`（既定 `driver_001`）の利用履歴に現れる曲に限定する（4.12 を参照）。

---

#### (2) ファイル別説明

##### ① `builder.py`（218 行）

| 項目 | 内容 |
|---|---|
| 役割 | 楽曲特徴量の構築処理の本体 |
| 主要な公開要素 | `TrackFeatureBuilderService`（`seed_known_metadata()`、`count_missing()`、`index_ready()`、`build_missing()`）、`TrackFeatureBuildStats`（`processed`、`succeeded`、`failed`） |
| 入力 | 件数の上限、運転者 ID（任意。seed と index の対象の絞り込みにのみ使う）。生成時に埋め込みモデルを差し替え可能（`embedder`。既定は `create_embedding_model()`） |
| 出力 | 登録件数（seed、index）、未構築件数（`count_missing()`）、`TrackFeatureBuildStats`（build） |
| 処理概要 | ・`seed_known_metadata()`／`count_missing()`：リポジトリ（③）に委譲する<br>・`index_ready()`：埋め込み済みの行を取得し、ベクトルを `float` の一覧に変換できたものだけを Chroma に UPSERT する。文書は `title`／`artist`／`album`／`source` の 4 行、メタデータは `track_id`、`title`、`artist`、`album`、`source`、`embedding_model`<br>・`build_missing()`：未構築の行ごとに、状態を `building` にし、歌詞の取得、プレイリスト名の取得（最大 6 件）と語の抽出（最大 12 語）、埋め込み用テキストの作成、埋め込みの生成を行い、Chroma に UPSERT した後、DB に結果を保存する<br>・埋め込み用テキストは `title:`、`artist:`、`album:`、`genres:`、`tags:`、`playlist_context_terms:`、`lyrics:` の 7 行で、歌詞は先頭 1,800 文字までとする。Chroma の文書にはこのテキストを、メタデータには `index_ready()` と同じ 6 項目を登録する |
| 主な判定規則 | ・プレイリスト名からの語の抽出は、小文字化した名前から正規表現 `[a-z0-9]+` に一致する部分を取り出し、重複を除く。英数字以外（日本語等）の文字は語にならない<br>・`track_id` が空の行は失敗として数える<br>・1 曲ごとの例外はすべて捕捉し、`save_feature_failure()` で `failed` として記録して次の曲に進む |
| 依存 | `providers.LrclibMetadataClient`、`repository.TrackFeatureRepository`、`infrastructure.ai.factory.create_embedding_model`、`infrastructure.ai.protocols.EmbeddingModel`、`infrastructure.vector_store.chroma_store`（`ChromaTrackVectorStore`、`VectorTrackRecord`） |
| 永続化 | `music_track_feature`（③経由）、Chroma の歌詞・メタデータ用コレクション（`ChromaTrackVectorStore()` を既定設定・書込み可能で生成。存在しなければ作成される） |
| 外部通信 | LRCLIB（②経由）、埋め込み API（`EmbeddingModel.embed()`） |
| 障害時の挙動 | ・Chroma への UPSERT 後に DB 保存が失敗した場合も、その曲は `failed` として記録される（Chroma には登録済みのまま残る）<br>・`save_feature_failure()` 自体の例外は捕捉しないため、`build_missing()` の呼び出し元に伝わる<br>・Chroma が利用できない場合、`upsert_track()` が例外を送出し、各曲が `failed` になる（`index_ready()` では例外が呼び出し元に伝わる） |
| 備考 | ・`genres` と `tags` は常に空の一覧で、埋め込み用テキストの `genres:`・`tags:` 行は値が空になる。`application/recommendation_v2/retrieval.py` の `_genres()` の docstring は本処理がジャンルを埋め込みテキストに書き込むとしているが、本処理が書き込む値は常に空である<br>・`index_ready()` は Chroma の文書を 4 行の短いテキスト（歌詞を含まない）で上書きする |

##### ② `providers.py`（38 行）

| 項目 | 内容 |
|---|---|
| 役割 | LRCLIB から歌詞とその言語を取得するクライアント |
| 主要な公開要素 | `LrclibMetadataClient`（`fetch_lyrics(track_name, artist_name)`） |
| 入力 | 曲名、アーティスト名 |
| 出力 | （歌詞、言語）の組。取得できない場合は（`None`、`None`） |
| 処理概要 | `GET {LRCLIB_BASE_URL}/get?track_name=…&artist_name=…`（タイムアウト 8 秒、API キーなし）を呼び、`plainLyrics`、無ければ `syncedLyrics` を歌詞とし、先頭 7,000 文字に切り詰める。言語は `language`、無ければ `lang` の値 |
| 主な判定規則 | 曲名またはアーティスト名が空なら問い合わせない。HTTP 404 は歌詞なしとして扱う |
| 外部通信 | LRCLIB `GET {LRCLIB_BASE_URL}/get`（既定 `https://lrclib.net/api/get`） |
| 障害時の挙動 | 通信エラー・HTTP エラー・JSON の解釈エラーを含むすべての例外を捕捉し、歌詞なし（`None`、`None`）として返す。ログは出力しない |
| 備考 | 利用箇所は `builder.py` のみ |

##### ③ `repository.py`（347 行）

| 項目 | 内容 |
|---|---|
| 役割 | `music_track_feature` の登録・状態更新・参照を行う SQL をまとめたリポジトリ |
| 主要な公開要素 | `TrackFeatureRepository`（`seed_known_metadata()`、`count_missing()`、`list_missing()`、`list_ready_rows()`、`mark_building()`、`load_playlist_context_terms()`、`save_feature_success()`、`save_feature_failure()`） |
| 処理概要 | ・`seed_known_metadata()`：運転者 ID 指定時は `music_user_track_event` でその運転者が最後に関わった時刻の新しい順に `limit` 曲、未指定時は `music_track_catalog` の `updated_at` の新しい順に `limit` 曲を選び、カタログの曲名・アーティスト・アルバム・取得元と `metadata_json.artist_ids` を `music_track_feature` に `pending` で INSERT する。既存行は曲情報を更新し metadata を結合する。既存行の状態は、埋め込みが無ければ `pending` に戻して `last_error` を消し、あれば維持する。登録・更新した件数を返す<br>・`count_missing()`／`list_missing()`：埋め込みが無く状態が `pending` または `failed` の行（`list_missing()` は `updated_at`、`track_id` の昇順に `limit` 件）<br>・`list_ready_rows()`：埋め込みのある行。運転者 ID 指定時はその運転者の直近の曲（`limit` 曲）に限る<br>・`mark_building()`：埋め込みが無い行の状態を `building` にする<br>・`load_playlist_context_terms()`：`music_user_track_event.metadata_json` の `playlist_name` を、その曲について重複なく名前順に最大 `limit` 件取得する（運転者は限定しない）<br>・`save_feature_success()`：`genres_json`、`tags_json`、`lyrics_text`、`lyrics_language`、`metadata_json`（既存に結合）、`embedding_vector_json`（ベクトルを JSON 配列で保存）、`embedding_model` を保存し、状態を `ready`、`built_at` を現在時刻にする<br>・`save_feature_failure()`：状態を `failed` にし、`last_error` に例外メッセージ（先頭 500 文字、空なら `unknown error`）を保存する |
| 主な判定規則 | `build_missing()` の対象は状態が `pending` または `failed` の行に限られ、`building` の行は対象にならない。処理中に中断した等で `building` のまま残った行は、`seed_known_metadata()` で再度対象に選ばれた場合に限り `pending` に戻る |
| 依存 | `infrastructure.db.get_engine`、SQLAlchemy |
| 永続化 | `music_track_feature`（INSERT／UPDATE）。参照：`music_track_catalog`、`music_user_track_event` |
| 外部通信 | なし |
| 障害時の挙動 | `seed_known_metadata()`、`count_missing()`、`list_missing()`、`list_ready_rows()`、`mark_building()`、`load_playlist_context_terms()` は例外を捕捉し、0 件・空の一覧・何もしないとして扱う（ログは出力しない）。`save_feature_success()` と `save_feature_failure()` は例外を捕捉しない |
| 備考 | `metadata_json` には `playlist_names`（プレイリスト名の原文）、`playlist_context_terms`、`lyrics_available`、`source` が保存される |

##### ④ `__init__.py`（2 行）

`application.track_features` をパッケージとして宣言するためのファイル。内容は docstring（`"""Track feature build pipeline services."""`）のみで、処理は持たない。

---

#### (3) 本パッケージが取り扱うデータ

| データ | 区分 | 保存先 | 備考 |
|---|---|---|---|
| 運転者 ID（`driver_id`） | 個人を識別し得る情報 | 保存しない | seed と index の対象を絞り込む条件としてのみ使う |
| プレイリスト名、プレイリスト名から抽出した語 | 個人の嗜好 | `music_track_feature.metadata_json`、埋め込み用テキスト（Chroma の文書） | 運転者の Spotify プレイリスト名に由来する。運転者を区別せず楽曲単位で保存する |
| 楽曲情報（楽曲 ID、曲名、アーティスト、アルバム、取得元） | 一般情報 | `music_track_feature`、Chroma のメタデータ | 曲名とアーティスト名は LRCLIB へのクエリとして送信する |
| 歌詞本文（最大 7,000 文字）と言語 | 一般情報（第三者の著作物） | `music_track_feature.lyrics_text`、Chroma の文書（先頭 1,800 文字） | 埋め込み用テキストとして埋め込み API に送信する |
| 埋め込みベクトル | 一般情報 | `music_track_feature.embedding_vector_json`、Chroma | |
| 構築エラーのメッセージ | 運用情報 | `music_track_feature.last_error` | 例外メッセージの先頭 500 文字 |
| `EMBEDDING_API_KEY`（または `OPENAI_API_KEY`） | 認証情報・トークン | 設定（環境変数・`.env`） | 埋め込みアダプター（4.8）が使用する。本パッケージは値を直接扱わない |

本パッケージのファイルはログを出力しない。認証情報は埋め込みアダプター（4.8）の生成時に設定から渡されるのみで、本パッケージでは保存・出力しない。

#### (4) 関連テスト・検証ツール
- `tests/integration/test_disabled_endpoints.py`（3 件）：`POST /v1/track-features/build`（ほか同期エンドポイント 2 本）が 410 を返すことを検証する
- `tests/unit/test_settings_metadata.py`：`LRCLIB_BASE_URL` が設定項目として読み込まれることを検証する 1 件を含む（4.13 を参照）
- `builder.py`、`providers.py`、`repository.py` の処理を直接対象とするテストはない
- 検証ツール：`scripts/feature_builder_runner.py`（本パッケージの唯一の実行手段。4.12 を参照）、`scripts/contract_smoke.py`・`scripts/contract_smoke_strict.py`（`/v1/track-features/build` が 410 と `INGEST_MOVED_TO_EXTERNAL_PIPELINE` を返すことを確認）
- `app/static/dashboard.html` には `POST /v1/track-features/build` を呼ぶ操作が残っているが、常に 410 となる（4.1 を参照）

---

### 4.7 互換レイヤー：`compatibility/`

#### (1) パッケージ概要

| 項目 | 内容 |
|---|---|
| 目的 | 外部向け API のスキーマ（`schemas/recommender_service_models.py`）を保ったまま、推薦・フィードバック・効果観測の処理を内部の推薦処理（`application/recommendation_v2/`）へ委譲する。あわせて、フィードバックの行動を内部の行動種別（`LIKE`／`DISLIKE`／`SKIP`）に対応付ける |
| ファイル数／行数 | 3 ファイル／58 行 |
| 最終変更コミット | `b2fee12`（2026-08-03） |
| 呼び出し元 | `app/main.py`（モジュール変数 `recommendation_service` として読込み時に 1 個生成し、`/v1/recommendations/decide`、`/feedback`、`/effect-outcome` から呼ぶ）、テスト（`tests/unit/test_feedback_compat.py`） |
| 永続化先 | 直接は行わない（`FeedbackRecorder`、`EffectOutcomeRecorder`、`RecommendationOrchestrator` に委譲する。4.3 を参照） |
| 外部通信 | 直接は行わない（委譲先の `RecommendationOrchestrator` が埋め込み・LLM・Chroma・Spotify と通信する。4.3.1 を参照） |
| 主な設定 | なし（設定値を参照しない） |

#### 処理の流れ

```
app/main.py ──► RecommendationServiceCompat
                  ├─ decide()                ──► RecommendationOrchestrator.decide()     （4.3.1）
                  ├─ ingest_feedback()       ──► _map_action() ──► FeedbackRecorder.record()   （4.3.2）
                  └─ ingest_effect_outcome() ──► EffectOutcomeRecorder.record()          （4.3.2）
```

---

#### (2) ファイル別説明

##### ① `api_compat/recommendation_service.py`（55 行）

| 項目 | 内容 |
|---|---|
| 役割 | 公開 API の 3 つの POST ルートと、内部の推薦処理との間の薄い委譲層 |
| 主要な公開要素 | `RecommendationServiceCompat`（`decide()`、`ingest_feedback()`、`ingest_effect_outcome()`）、`_map_action()` |
| 入力 | `RecommendationDecideRequest`、`RecommendationFeedbackRequest`、`RecommendationEffectOutcomeRequest` |
| 出力 | `RecommendationDecideResponse`、`RecommendationFeedbackResponse`、`RecommendationEffectOutcomeResponse` |
| 処理概要 | ・生成時に `RecommendationOrchestrator`、`FeedbackRecorder`、`EffectOutcomeRecorder` を 1 個ずつ生成して保持する<br>・`decide()`：`RecommendationOrchestrator.decide()` の結果をそのまま返す<br>・`ingest_feedback()`：`user_action` を `_map_action()` で変換し、要求と変換後の行動を `FeedbackRecorder.record()` に渡す。記録結果（`accepted`／`duplicate` 等）、`context_id`、変換後の行動から `RecommendationFeedbackResponse` を組み立てる<br>・`ingest_effect_outcome()`：`EffectOutcomeRecorder.record()` の結果をそのまま返す |
| 主な判定規則 | `_map_action()`：`accept` → `LIKE`、`manual_change` → `DISLIKE`、それ以外（`skip`）→ `SKIP` |
| 依存 | `schemas.recommender_service_models`、`application.recommendation_v2.orchestrator`、`application.recommendation_v2.feedback_recorder`、`application.recommendation_v2.effect_outcome_recorder` |
| 永続化 | 直接は行わない |
| 外部通信 | 直接は行わない |
| 障害時の挙動 | 例外を捕捉しない。委譲先の例外はそのまま `app/main.py` に伝わる（`/effect-outcome` の `SQLAlchemyError` は `app/main.py` で 503 に変換される。4.1 を参照） |
| 備考 | ・コンストラクタで生成する `RecommendationOrchestrator` は、内部で Chroma への接続を伴う `ChromaTrackVectorStore` を生成する。`app/main.py` がモジュール読込み時に本クラスを生成するため、この接続はアプリの読込み時に発生する（4.1 を参照）<br>・`_map_action()` は `accept`、`manual_change` 以外をすべて `SKIP` とする。要求モデルが `user_action` を 3 値に制限しているため、実際に `SKIP` となるのは `skip` のみである |

##### ② `api_compat/__init__.py`（2 行）

`compatibility.api_compat` をパッケージとして宣言するためのファイル。内容は docstring 1 行（`"""API compatibility layer for recommendation service."""`）のみで、処理は持たない。

##### ③ `__init__.py`（1 行）

`compatibility` をパッケージとして宣言するためのファイル。内容は docstring 1 行（`"""Compatibility adapters for legacy contracts."""`）のみで、処理は持たない。

---

#### (3) 本パッケージが取り扱うデータ

| データ | 区分 | 保存先 | 備考 |
|---|---|---|---|
| 運転者 ID（`driver_id`） | 個人を識別し得る情報 | 本層では保存しない（委譲先で保存） | 3 つの要求すべてに含まれる |
| 状態要約（感情・疲労・ストレスのスコア、心拍数）、状態の変化量 | 生体由来データ | 本層では保存しない | `/decide`、`/feedback` の要求に含まれる |
| Fusion 平均、効果量、評価区分 | 生体由来データ（集計値） | 本層では保存しない | `/effect-outcome` の要求に含まれる |
| 運転状況、音楽の嗜好 | 運転状況／個人の嗜好 | 本層では保存しない | `/decide` の要求に含まれる |
| フィードバックの行動（`user_action`、変換後の `mapped_action`） | 利用履歴 | 本層では保存しない | |
| 楽曲 ID、推薦結果 | 一般情報 | 本層では保存しない | |

本層のファイルはログを出力しない。認証情報・トークンは扱わない。

#### (4) 関連テスト・検証ツール
- `tests/unit/test_feedback_compat.py`（3 件。うち 1 件は 3 通りのパラメーター化）：`accept`／`manual_change`／`skip` が `LIKE`／`DISLIKE`／`SKIP` に変換されて記録処理に渡ること、記録結果 `duplicate` が応答に反映されること、`decide()` が `RecommendationOrchestrator.decide()` に委譲することを、記録処理と推薦処理をモックに差し替えて確認する。ただし、インスタンスの生成自体は実物で行うため、テスト実行時にも `ChromaTrackVectorStore` の生成（Chroma への接続の試行）が発生する
- `tests/integration/test_recommendations_api.py`（5 件）、`tests/integration/test_effect_outcome_api.py`（7 件）：HTTP 経由で本クラスを通る（4.1 を参照）
- 検証ツール：`scripts/contract_smoke.py`、`scripts/contract_smoke_strict.py`（稼働中のサービスの `/decide`、`/feedback` を呼ぶ。4.12 を参照）

---

### 4.8 インフラ層：`infrastructure/`（repositories を除く）

#### (1) パッケージ概要

| 項目 | 内容 |
|---|---|
| 目的 | 推薦サービス全体が共有する基盤部品を提供する。具体的には、設定の読込み（`settings.py`）と設定エディタ向けの説明情報（`settings_meta.py`）、PostgreSQL の非同期エンジン（`db.py`）、Spotify Web API クライアント（`adapters/`）、OpenAI 互換のチャット／埋め込みクライアント（`ai/`）、Chroma ベクトルストア（`vector_store/`）である。DB テーブルごとのリポジトリは 4.9 で扱う |
| ファイル数／行数 | 13 ファイル／2,678 行（`settings.py` 1,472 行、`settings_meta.py` 126 行、`db.py` 17 行、`adapters/` 2 ファイル 368 行、`ai/` 5 ファイル 301 行、`vector_store/` 2 ファイル 393 行、`__init__.py` 1 行） |
| 最終変更コミット | `bf6815e`（2026-10-13）。内訳：`settings.py`・`settings_meta.py` は `bf6815e`（2026-10-13）、`vector_store/` は `cff9de7`（2026-10-01）、`ai/` は `25af203`（2026-09-30）、`db.py` は `ba2da11`（2026-06-08）、`adapters/` は `ebc5892`（2026-06-08） |
| 呼び出し元 | ・`settings.get_settings()`：アプリケーション層のほぼ全体（`application/recommendation_v2/`、`application/spotify_oauth.py`、`application/dashboard/`、`application/track_features/`）、本層の各ファイル、`alembic/env.py`、`scripts/`（`rebuild_vector_index.py`、`evaluate_audio_retrieval.py`、`export_audio_evaluation_samples.py`、`smoke_audio_retrieval.py`、`gen_env_example.py`）、`tool/settings_ui/`<br>・`settings_meta`：`scripts/gen_env_example.py`、`tool/settings_ui/schema.py`・`service.py`<br>・`db.get_engine()`：`infrastructure/repositories/`（4.9）、`application/dashboard/db_viewer_service.py`・`summary_service.py`、`application/track_features/repository.py`、`scripts/rebuild_vector_index.py`・`feature_builder_runner.py`・`export_audio_evaluation_samples.py`<br>・`SpotifyClient`：`application/core/spotify_user_data_sync_service.py`、`application/recommendation_v2/retrieval.py`<br>・`ai.factory`：`application/recommendation_v2/rag_query_builder.py`（チャット）、`application/recommendation_v2/profile.py`（歌詞・音声の埋め込み）、`application/track_features/builder.py`、`scripts/rebuild_vector_index.py`、`scripts/smoke_audio_retrieval.py`、`tool/settings_ui/checks.py`<br>・`ChromaTrackVectorStore`：`application/recommendation_v2/retrieval.py`（歌詞・音声）、`application/dashboard/db_viewer_service.py`・`summary_service.py`、`application/track_features/builder.py`（書込み）、`scripts/evaluate_audio_retrieval.py`（読取り専用） |
| 永続化先 | PostgreSQL（`db.py` はエンジンの生成のみで、テーブルへの読み書きはリポジトリ（4.9）が行う）、Chroma の collection（`chroma_store.py`。`upsert_track()` で書込み）。`SpotifyClient` は `music_spotify_token` を `SpotifyTokenRepository` 経由で参照する |
| 外部通信 | Spotify Web API（既定 `https://api.spotify.com/v1`）、OpenAI 互換のチャット・埋め込みエンドポイント（`LLM_BASE_URL`／`EMBEDDING_BASE_URL`、未設定時は `OPENAI_BASE_URL` 既定 `https://api.openai.com/v1`）、CLAP 埋め込みサービス（`AUDIO_EMBEDDING_BASE_URL`。4.10）、Chroma サーバー（`CHROMA_HOST` 設定時。HTTP）、PostgreSQL（`DATABASE_URL`） |
| 主な設定 | 本層で全 88 項目を定義する。本節では読込みの仕組みと構成のみを述べ、全項目の一覧（環境変数名、既定値、意味）は第 6 章に記載する |

#### 設定の読込みの仕組み（`settings.py`）

| 観点 | 内容 |
|---|---|
| 設定クラス | `RecommenderCoreSettings`（pydantic-settings の `BaseSettings`）1 クラスに全項目を定義する。各項目は `Field(validation_alias=AliasChoices(...))` で環境変数名を指定する |
| `.env` の場所 | `settings.py` の 3 階層上（`src/tan_recommender/infrastructure/` → リポジトリルート）の `.env` に固定している（`_ENV_FILE`）。カレントディレクトリには依存しない。ファイルが無い場合は読み飛ばす。文字コードは UTF-8 |
| 優先順位 | pydantic-settings の既定の順序に従い、①コンストラクタ引数 ②プロセスの環境変数 ③`.env` ④項目の既定値 の順に採用する。環境変数名の大文字・小文字は区別しない（`case_sensitive` は既定のまま）。`.env` 内の未定義のキーは無視する（`extra="ignore"`） |
| 別名（AliasChoices） | 1 項目に複数の環境変数名を許すものがあり、先に書かれた名前が優先される。`DATABASE_URL`／`PG_DSN`、`EMBEDDING_MODEL_VERSION`／`OPENAI_EMBED_MODEL_VERSION`、`EMBEDDING_DIMENSIONS`／`OPENAI_EMBED_DIMENSIONS`、`EMBEDDING_BATCH_SIZE`／`EMBED_BATCH_SIZE`、`EMBEDDING_PROMPT_VERSION`／`OPENAI_EMBED_PROMPT_VERSION`、`AUDIO_COLLECTION`／`AUDIO_CHROMA_COLLECTION`、`SPOTIFY_SCOPE`／`SPOTIFY_SCOPES`、`OPENAI_EMBEDDING_MODEL`／`OPENAI_EMBED_MODEL` |
| 旧 `OPENAI_*` 変数へのフォールバック | 次の `effective_*` プロパティで解決する。呼び出し側（`ai/factory.py`、`rag_query_builder.py` 等）はこのプロパティを使う<br>・`effective_llm_enabled`：`LLM_ENABLED` が未設定なら `OPENAI_RAG_QUERY_ENABLED`（既定 true）<br>・`effective_llm_base_url`：`LLM_BASE_URL` が空なら `OPENAI_BASE_URL`（既定 `https://api.openai.com/v1`）<br>・`effective_llm_api_key`：`LLM_API_KEY` が空なら `OPENAI_API_KEY`<br>・`effective_llm_model`：`LLM_MODEL` が空なら `OPENAI_RAG_QUERY_MODEL`（既定 `gpt-4.1`）<br>・`effective_llm_temperature`：`LLM_TEMPERATURE` が未設定なら `OPENAI_RAG_QUERY_TEMPERATURE`（既定 0.3）<br>・`effective_embedding_base_url`：`EMBEDDING_BASE_URL` が空なら `OPENAI_BASE_URL`<br>・`effective_embedding_api_key`：`EMBEDDING_API_KEY` が空なら `OPENAI_API_KEY`<br>・`effective_embedding_model`：`EMBEDDING_MODEL` が空なら `OPENAI_EMBEDDING_MODEL`（既定 `text-embedding-3-small`）<br>判定は文字列の真偽（`or`）で行うため、空文字列も「未設定」として旧変数に回る。音声埋め込み（`AUDIO_EMBEDDING_*`）には旧変数へのフォールバックはない |
| 読込みの時期 | `get_settings()` は `lru_cache` で 1 回だけインスタンスを生成し、以後同じ値を返す。したがって `.env` や環境変数の変更はプロセスの再起動まで反映されない |
| 起動時の検査 | ・`settings.py` の読込み（import）時：各項目の `ui()`（`settings_meta.py`）が、グループ名・ウィジェット種別・リスク区分が既知の値かを検査し、不正なら `ValueError` で import が失敗する<br>・最初の `get_settings()` 呼び出し時：pydantic が型と範囲（`ge`／`le`／`gt`。例：`LLM_TIMEOUT_SECONDS` > 0、`LLM_MAX_OUTPUT_TOKENS` 1〜4,096、`EMBEDDING_BATCH_SIZE` 1〜1,024、`FUSION_WEIGHT_*` 0〜1、A/B の比率 0〜1）を検査し、違反すると `ValidationError` を送出する<br>・項目間の整合（`FUSION_WEIGHT_LYRICS`＋`FUSION_WEIGHT_AUDIO`＝1、音声検索有効時の `AUDIO_COLLECTION` 必須）は設定クラスでは検査しない（`model_validator` は無い）。これらは `SemanticRetriever` の生成時に検査する（4.3.1 を参照）。`AUDIO_EMBEDDING_BASE_URL` の必須検査は `ai/factory.py` が行う<br>・Chroma の collection の整合検査は `ChromaTrackVectorStore` の生成時に行う（下記 ⑨） |
| 共通関数 | `get_settings()`、`get_project_root()`（リポジトリルートの `Path`。Chroma の相対パスの解決等に使う）、`OPENAI_COMPATIBLE_PROVIDERS`（`openai_compatible`、`openai`、`ollama`） |

#### 設定クラスの構成

項目は `settings_meta.GROUPS` の表示順に並べてあり、各項目の `json_schema_extra` に設定エディタ用の説明（グループ、ラベル、ウィジェット、説明文、例、秘匿フラグ、リスク区分、依存先、フォールバック先）を持つ。

| グループ（キー） | 表示名 | 項目数 | 主な項目 |
|---|---|---|---|
| `connection` | 基础连接 | 8 | `DATABASE_URL`、`CHROMA_HOST`、`CHROMA_PORT`、`CHROMA_COLLECTION`、`CHROMA_COLLECTION_NAME`、`CHROMA_NAMESPACE`、`CHROMA_PERSIST_PATH`、`VECTOR_COLLECTION_STRICT_VALIDATION` |
| `llm` | LLM（查询改写） | 8 | `LLM_ENABLED`、`LLM_PROVIDER`、`LLM_BASE_URL`、`LLM_API_KEY`、`LLM_MODEL`、`LLM_TEMPERATURE`、`LLM_TIMEOUT_SECONDS`、`LLM_MAX_OUTPUT_TOKENS` |
| `embedding` | 歌词向量 | 9 | `EMBEDDING_PROVIDER`、`EMBEDDING_BASE_URL`、`EMBEDDING_API_KEY`、`EMBEDDING_MODEL`、`EMBEDDING_MODEL_VERSION`、`EMBEDDING_DIMENSIONS`、`EMBEDDING_TIMEOUT_SECONDS`、`EMBEDDING_BATCH_SIZE`、`EMBEDDING_PROMPT_VERSION` |
| `audio` | 音频检索与融合 | 14 | `AUDIO_RETRIEVAL_ENABLED`、`AUDIO_EMBEDDING_*`（7 項目）、`AUDIO_PROMPT_VERSION`、`AUDIO_COLLECTION`、`FUSION_WEIGHT_LYRICS`、`FUSION_WEIGHT_AUDIO`、`AUDIO_RETRIEVAL_AB_ENABLED`、`AUDIO_RETRIEVAL_AB_TREATMENT_RATIO` |
| `recommender` | 推荐与个性化重排 | 10 | `RECOMMENDER_MAX_PER_ARTIST`、`RECOMMENDER_RERANKER_*`、`RECOMMENDER_ARTIST_EXCLUDE_*` |
| `effect_scoring` | Effect 打分 | 11 | `RECOMMENDER_EFFECT_WINDOW_DAYS`、`RECOMMENDER_EFFECT_HALF_LIFE_DAYS`、`RECOMMENDER_EFFECT_SHRINKAGE_K` ほか |
| `effect_rerank` | Effect 重排与实验 | 6 | `RECOMMENDER_EFFECT_RERANK_ENABLED`、`RECOMMENDER_EFFECT_WEIGHT`、`RECOMMENDER_EFFECT_AB_*` ほか |
| `intervention` | 干预上下文 | 6 | `RECOMMENDER_INTERVENTION_*` |
| `observability` | 可观测性 | 1 | `RETRIEVAL_SNAPSHOT_ENABLED` |
| `spotify` | Spotify | 8 | `SPOTIFY_BASE_URL`、`SPOTIFY_ACCOUNTS_BASE_URL`、`SPOTIFY_TOKEN`、`SPOTIFY_CLIENT_ID`、`SPOTIFY_CLIENT_SECRET`、`SPOTIFY_REDIRECT_URI`、`SPOTIFY_SCOPE`、`SPOTIFY_MARKET` |
| `external` | 外部数据源 | 1 | `LRCLIB_BASE_URL` |
| `openai_legacy` | OpenAI（旧配置） | 6 | `OPENAI_API_KEY`、`OPENAI_BASE_URL`、`OPENAI_EMBEDDING_MODEL`、`OPENAI_RAG_QUERY_ENABLED`、`OPENAI_RAG_QUERY_MODEL`、`OPENAI_RAG_QUERY_TEMPERATURE` |

秘匿フラグ（`secret=True`）を持つのは 7 項目（`DATABASE_URL`、`LLM_API_KEY`、`EMBEDDING_API_KEY`、`AUDIO_EMBEDDING_API_KEY`、`SPOTIFY_TOKEN`、`SPOTIFY_CLIENT_SECRET`、`OPENAI_API_KEY`）である。

#### 外部接続先の一覧（本層のクライアント）

| クライアント | 接続先 | タイムアウト | リトライ | 認証 |
|---|---|---|---|---|
| `SpotifyClient` | `{SPOTIFY_BASE_URL}` の `/tracks/{id}`、`/me/player/recently-played`、`/me/tracks`、`/me/playlists`、`/playlists/{id}/items`、`/me/top/tracks`（すべて GET） | `/tracks/{id}` 1.2 秒（同時 4 件まで）、その他 5.0 秒 | なし | `Authorization: Bearer {アクセストークン}`。運転者の OAuth トークン、無ければ `SPOTIFY_TOKEN` |
| `OpenAICompatibleChatModel` | `POST {base_url}/chat/completions` | `LLM_TIMEOUT_SECONDS`（既定 20 秒） | なし | API キーが空でない場合のみ `Authorization: Bearer {キー}` |
| `OpenAICompatibleEmbeddingModel`（歌詞） | `POST {base_url}/embeddings` | `EMBEDDING_TIMEOUT_SECONDS`（既定 30 秒） | なし | 同上 |
| `OpenAICompatibleEmbeddingModel`（音声、CLAP） | `POST {AUDIO_EMBEDDING_BASE_URL}/embeddings` | `AUDIO_EMBEDDING_TIMEOUT_SECONDS`（既定 30 秒） | なし | 同上（`AUDIO_EMBEDDING_API_KEY`） |
| `ChromaTrackVectorStore` | `CHROMA_HOST` 設定時は `chromadb.HttpClient`（`http://{host}:{port}`、ポート未設定時 8000）、未設定時はローカルの `CHROMA_PERSIST_PATH`（既定 `./.chroma`） | chromadb の既定 | なし | なし（ヘッダー・TLS の設定は行わない） |
| `db.get_engine()` | `DATABASE_URL`（既定 `postgresql+asyncpg://postgres:****@localhost:5432/eos_music`） | SQLAlchemy／asyncpg の既定 | なし（`pool_pre_ping=True` で切断済み接続を検出する） | 接続文字列内の資格情報 |

---

#### (2) ファイル別説明

##### ① `settings.py`（1,472 行）

| 項目 | 内容 |
|---|---|
| 役割 | サービスの全設定を 1 つの設定クラスで定義し、`.env` と環境変数から読み込む |
| 主要な公開要素 | `RecommenderCoreSettings`、`get_settings()`、`get_project_root()`、`OPENAI_COMPATIBLE_PROVIDERS`、`effective_*` プロパティ（8 個） |
| 入力 | リポジトリルートの `.env`、プロセスの環境変数 |
| 出力 | 設定値を保持する `RecommenderCoreSettings` インスタンス（プロセス内で共有） |
| 処理概要 | 上記「設定の読込みの仕組み」「設定クラスの構成」のとおり。項目定義が行数の大半を占め、ロジックは `effective_*` プロパティ（旧変数へのフォールバック）と `get_settings()`・`get_project_root()` のみである |
| 依存 | `pydantic`、`pydantic-settings`、`settings_meta.ui` |
| 永続化／外部通信 | なし |
| 障害時の挙動 | 範囲外・型不一致の値があると、最初の `get_settings()` 呼び出しで `ValidationError` を送出し、呼び出し元の処理（アプリの起動やスクリプト）が失敗する |
| 備考 | ・各項目のラベルと説明文（`ui()` の `label`・`help`・例の注記）は中国語で記述している。サービスの動作には影響せず、`tool/settings_ui`（4.14）と `scripts/gen_env_example.py`（`.env.example` の生成）が使う<br>・`DATABASE_URL` の既定値と説明文の例には、パスワードを含む接続文字列（`postgres:****`、`music_app:****`）が書かれている<br>・`LLM_PROVIDER`・`EMBEDDING_PROVIDER` は、3 つの取値のいずれでも同じ OpenAI 互換クライアントを使う。`EMBEDDING_PROVIDER` は Chroma の collection メタデータとの照合にも使う<br>・`.env` の場所は `__file__` からの相対位置で決めているため、ソースツリー（`src/` 配置）のまま実行することを前提とする |

##### ② `settings_meta.py`（126 行）

| 項目 | 内容 |
|---|---|
| 役割 | 設定項目に付ける説明情報（UI メタデータ）の型と生成関数を定める。サービスが設定を読む動作には影響しない |
| 主要な公開要素 | `ui()`（`json_schema_extra` 用の辞書 `{"ui": {...}}` を返す）、`GROUPS`（12 グループの表示順・表示名・説明）、`GROUP_KEYS`、`SettingsGroup`、`Widget`（`toggle`、`number`、`slider`、`select`、`text`、`url`、`dsn`、`secret`、`textarea`）、`Risk`（`low`／`medium`／`high`）、`WIDGETS`、`RISKS`、`UI_META_KEY`、`EXTERNAL_ENV_KEYS` |
| 主な判定規則 | `ui()` は、未知のグループ・ウィジェット・リスク区分を `ValueError` で拒否する。値が `None` の要素は辞書から除く |
| `EXTERNAL_ENV_KEYS` | 同じ `.env` に置くが設定クラスでは読まないキーとその説明。`OLLAMA_IMAGE`（`docker-compose.llm.yml` 用）と、CLAP 埋め込みサービス（4.10）が読む `CLAP_SERVICE_HOST`、`CLAP_SERVICE_PORT`、`CLAP_SERVICE_DEVICE`、`CLAP_SERVICE_MAX_BATCH_SIZE`、`CLAP_SERVICE_MODEL`、`CLAP_SERVICE_DIMENSIONS`、`CLAP_SERVICE_API_KEY` の 8 個。設定エディタがこれらを未知のキーと報告しないために使う |
| 依存 | 標準ライブラリのみ |
| 永続化／外部通信 | なし |
| 備考 | グループの表示名・説明と `EXTERNAL_ENV_KEYS` の説明文は中国語で記述している。`CLAP_SERVICE_HOST`・`CLAP_SERVICE_PORT` の説明は「空欄なら 127.0.0.1／8091」としているが、CLAP 起動スクリプトの実際の動作は 4.10 の備考を参照 |

##### ③ `db.py`（17 行）

| 項目 | 内容 |
|---|---|
| 役割 | PostgreSQL への非同期エンジンをプロセス内で 1 つだけ生成して共有する |
| 主要な公開要素 | `get_engine()` |
| 処理概要 | 初回呼び出し時に `create_async_engine(DATABASE_URL, pool_pre_ping=True)` でエンジンを生成し、モジュール変数 `_engine` に保持する。以後は同じエンジンを返す。接続プールの大きさ等は SQLAlchemy の既定のまま |
| 依存 | `sqlalchemy.ext.asyncio`、`settings.get_settings` |
| 外部通信 | PostgreSQL（`DATABASE_URL`。ドライバは接続文字列で指定。既定は asyncpg） |
| 障害時の挙動 | エンジンの生成自体は接続を伴わない。接続失敗は利用側の `connect()`／`begin()` で例外となる |
| 備考 | エンジンの破棄（`dispose()`）を行う関数は持たない |

##### ④ `adapters/spotify_client.py`（366 行）

| 項目 | 内容 |
|---|---|
| 役割 | Spotify Web API から楽曲情報と、運転者のライブラリ（再生履歴、保存曲、プレイリスト、トップ曲）を取得する |
| 主要な公開要素 | `SpotifyClient`（`get_tracks_by_ids()`、`get_recently_played_tracks()`、`get_saved_tracks()`、`get_current_user_playlists()`、`get_playlist_tracks()`、`get_top_tracks()`） |
| 入力 | 楽曲 ID の一覧、プレイリスト ID、件数、運転者 ID（任意） |
| 出力 | 楽曲の辞書のリスト（`track_id`（`spotify:track:…` 形式の URI）、`title`、`artist`（カンマ区切り）、`artist_ids`、`album`、`image_url`、`external_url`、`source`）。メソッドに応じて `played_at`、`saved_at`、`playlist_id`、`playlist_added_at`、`top_rank` を加える。`get_tracks_by_ids()` は URI をキーとする辞書を返す |
| 呼び出すエンドポイント | すべて `GET {SPOTIFY_BASE_URL}…`（既定 `https://api.spotify.com/v1`）<br>・`get_tracks_by_ids()`：`/tracks/{id}`（`market` は `SPOTIFY_MARKET`、空なら `JP`）を 1 曲ずつ、セマフォで同時 4 件までに制限して並行に呼ぶ。タイムアウト 1.2 秒<br>・`get_recently_played_tracks()`：`/me/player/recently-played`（`limit` 最大 50）、5.0 秒<br>・`get_saved_tracks()`：`/me/tracks`（`limit` 最大 50）、5.0 秒<br>・`get_current_user_playlists()`：`/me/playlists`（`limit` 最大 50）、5.0 秒<br>・`get_playlist_tracks()`：`/playlists/{id}/items`（`limit` 最大 50）、5.0 秒<br>・`get_top_tracks()`：`/me/top/tracks`（`limit` 最大 50、`time_range=medium_term`）、5.0 秒<br>いずれもページ送り（`next`）は行わず、1 回の要求で取得できた分のみを返す |
| 主な判定規則 | ・アクセストークンは、運転者 ID が与えられれば `SpotifyTokenRepository.get_access_token()`（`music_spotify_token`。有効期限切れなら `None`）を使い、無ければ設定 `SPOTIFY_TOKEN`（`static_env`）を使う。トークンの更新（リフレッシュ）は本クラスでは行わない<br>・トークンが無い場合、`get_tracks_by_ids()` 以外のメソッドは Spotify を呼ばず、固定の模擬データ（`spotify:track:001`〜`004` の 4 曲、またはプレイリスト `spotify:playlist:mock001`、`source="mock"`）を返す。`get_tracks_by_ids()` は空の辞書を返す<br>・URI・曲名・アーティスト名のいずれかが欠ける楽曲は結果から除く<br>・`get_tracks_by_ids()` は入力 ID の `spotify:track:` 接頭辞を外し、重複を除いてから問い合わせる |
| 依存 | `httpx`、`settings.get_settings`、`repositories.spotify_token_repository.SpotifyTokenRepository` |
| 永続化 | 参照のみ（`music_spotify_token`） |
| 外部通信 | Spotify Web API（上記）。認証は `Authorization: Bearer {トークン}` |
| 障害時の挙動 | ・`get_tracks_by_ids()` 以外：HTTP エラー（`raise_for_status()`）や通信エラーは捕捉せず、呼び出し元に送出する<br>・`get_tracks_by_ids()`：曲ごとに `HTTPStatusError`（応答本文の先頭 200 文字を含む）と `HTTPError` を捕捉して WARNING ログを出し、その曲を除いて続行する。1 件も取得できなかった場合は INFO ログを出して空の辞書を返す<br>・リトライは行わない |
| ログ出力 | `get_tracks_by_ids()` のみ。運転者 ID、楽曲 ID、市場、HTTP ステータス、トークンの取得元（`driver_oauth`／`static_env`）を出力する。トークン値は出力しない |
| 備考 | `get_recently_played_tracks()` 等は、トークンの有無の確認と `Authorization` ヘッダーの作成でトークンを 2 回解決する（DB 参照が 2 回発生する） |

##### ⑤ `ai/factory.py`（67 行）

| 項目 | 内容 |
|---|---|
| 役割 | 設定から、チャットモデル・歌詞埋め込みモデル・音声（CLAP）埋め込みモデルのクライアントを生成する |
| 主要な公開要素 | `create_chat_model()`、`create_embedding_model()`、`create_audio_embedding_model()`（いずれも引数省略時は `get_settings()` を使う） |
| 処理概要 | ・`create_chat_model()`：`LLM_PROVIDER` を検査し、`effective_llm_base_url`／`effective_llm_api_key`／`effective_llm_model`／`LLM_TIMEOUT_SECONDS` で `OpenAICompatibleChatModel` を生成する<br>・`create_embedding_model()`：`EMBEDDING_PROVIDER` を検査し、`effective_embedding_*` と `EMBEDDING_TIMEOUT_SECONDS`、`EMBEDDING_DIMENSIONS` で `OpenAICompatibleEmbeddingModel` を生成する<br>・`create_audio_embedding_model()`：`AUDIO_EMBEDDING_BASE_URL`、`AUDIO_EMBEDDING_API_KEY`、`AUDIO_EMBEDDING_MODEL`、`AUDIO_EMBEDDING_TIMEOUT_SECONDS`、`AUDIO_EMBEDDING_DIMENSIONS` で `OpenAICompatibleEmbeddingModel` を生成する |
| 主な判定規則 | ・プロバイダー名は小文字化し `-` を `_` に置き換えたうえで、`openai_compatible`／`openai`／`ollama` 以外なら `ValueError`。検査結果は生成するクラスの選択には使わない（常に同じ OpenAI 互換クライアント）<br>・`AUDIO_EMBEDDING_BASE_URL` が空なら `ValueError`。`AUDIO_EMBEDDING_PROVIDER` は検査しない |
| 依存 | `openai_compatible_chat`、`openai_compatible_embedding`、`protocols`、`settings` |
| 永続化／外部通信 | なし（生成のみ） |

##### ⑥ `ai/openai_compatible_chat.py`（82 行）

| 項目 | 内容 |
|---|---|
| 役割 | OpenAI 互換の Chat Completions API（OpenAI、Ollama、llama.cpp 等）を 1 回呼び出して応答文を得る |
| 主要な公開要素 | `OpenAICompatibleChatModel`（`generate()`、`model_id`） |
| 入力 | システムプロンプト、ユーザープロンプト、temperature、最大出力トークン数 |
| 出力 | 応答の先頭候補（`choices[0].message.content`）の前後空白を除いた文字列 |
| 処理概要 | `POST {base_url}/chat/completions` に `{"model", "temperature", "max_tokens"（1 以上）, "messages": [system, user]}` を JSON で送る。呼び出しごとに `httpx.AsyncClient` を生成・破棄する |
| 外部通信 | 上記エンドポイント。ヘッダーは `Content-Type: application/json` と、API キーが空でない場合に限り `Authorization: Bearer {キー}`。タイムアウトは生成時の `timeout_seconds`（`LLM_TIMEOUT_SECONDS`）を接続・読込み等すべてに適用する |
| 障害時の挙動 | ・生成時に base URL またはモデル名が空なら `ValueError`、ユーザープロンプトが空なら `ValueError`<br>・HTTP エラーは `raise_for_status()` の例外をそのまま送出する<br>・`choices` が無い、`message` が無い、`content` が空の場合は `RuntimeError`<br>・リトライは行わない（再試行・代替の判断は呼び出し元が行う。4.3.1 を参照） |
| 備考 | テスト用に `transport`（httpx のトランスポート）を差し替えられる |

##### ⑦ `ai/openai_compatible_embedding.py`（106 行）

| 項目 | 内容 |
|---|---|
| 役割 | OpenAI 互換の Embeddings API を呼び出して文のベクトルを得る。歌詞用と CLAP 用で共用する |
| 主要な公開要素 | `OpenAICompatibleEmbeddingModel`（`embed()`、`embed_many()`、`model_id`、`dimensions`） |
| 入力 | 文字列 1 件（`embed`）または複数件（`embed_many`） |
| 出力 | 浮動小数のベクトル（のリスト）。応答の `index` の順に並べ替えて返す |
| 処理概要 | `POST {base_url}/embeddings` に `{"model", "input": [各文の先頭 8,000 文字]}` を送り、次元数が設定されていれば `"dimensions"` も付ける。呼び出しごとに `httpx.AsyncClient` を生成・破棄する |
| 主な判定規則 | 入力が空、または空文字列を含む場合は `ValueError`。応答の `data` が空、件数が入力と異なる、ベクトルが無い・数値でない、次元数が設定値と異なる場合は `RuntimeError`。`index` が数値でない行は並び順の位置を使う |
| 外部通信 | 上記エンドポイント。ヘッダーと認証はチャットと同じ（API キーが空でない場合のみ `Authorization: Bearer`）。タイムアウトは `EMBEDDING_TIMEOUT_SECONDS` または `AUDIO_EMBEDDING_TIMEOUT_SECONDS` |
| 障害時の挙動 | HTTP エラーはそのまま送出する。リトライは行わない |
| 備考 | 1 回の要求で渡せる件数の分割は行わない（バッチ分割は呼び出し側。例：`scripts/rebuild_vector_index.py` の `EMBEDDING_BATCH_SIZE`） |

##### ⑧ `ai/protocols.py`（30 行）

| 項目 | 内容 |
|---|---|
| 役割 | チャットモデルと埋め込みモデルのインターフェース（`typing.Protocol`）を定義する。テストでの模擬実装の差替えに使う |
| 主要な公開要素 | `ChatModel`（`model_id`、`generate()`）、`EmbeddingModel`（`model_id`、`embed()`、`embed_many()`） |

##### ⑨ `vector_store/chroma_store.py`（391 行）

| 項目 | 内容 |
|---|---|
| 役割 | Chroma の 1 つの collection に対する楽曲ベクトルの登録・一覧・類似検索と、collection の設定（モデル・版・次元）の整合検査を行う |
| 主要な公開要素 | `ChromaTrackVectorStore`（`upsert_track()`、`count_tracks()`、`list_tracks()`、`query_similar()`、`available`、`init_error`、`persist_path`、`collection_name`、`namespace`）、`VectorCollectionConfig`、`VectorTrackRecord`、`VectorMatch`、`lyrics_collection_config()`、`audio_collection_config()`、`expected_collection_metadata()`、`collection_metadata_mismatches()` |
| 接続方式 | `CHROMA_HOST` が設定されていれば `chromadb.HttpClient(host, port)`（`CHROMA_PORT` 未設定時は 8000）、空なら `chromadb.PersistentClient(path=CHROMA_PERSIST_PATH)`。相対パスはリポジトリルート基準で解決する。歌詞と音声の collection は同じ接続先（同じ Chroma インスタンス）を使う |
| collection の選択 | ・歌詞（既定）：`CHROMA_COLLECTION`、空なら `CHROMA_COLLECTION_NAME`、どちらも空なら `track_features_v1`。モデル情報は `EMBEDDING_PROVIDER`、`effective_embedding_model`、`EMBEDDING_MODEL_VERSION`、`EMBEDDING_PROMPT_VERSION`、`EMBEDDING_DIMENSIONS`<br>・音声：`AUDIO_COLLECTION`、`AUDIO_EMBEDDING_PROVIDER`、`AUDIO_EMBEDDING_MODEL`、`AUDIO_EMBEDDING_MODEL_VERSION`、`AUDIO_PROMPT_VERSION`、`AUDIO_EMBEDDING_DIMENSIONS`<br>・読取り専用（`read_only=True`）の場合は `get_collection()` を使い、collection が無ければ失敗とする。それ以外は `get_or_create_collection()` を使い、無ければ下記メタデータ付きで作成する |
| モデル整合性チェック | ・collection の期待メタデータは `hnsw:space=cosine`、`embedding_provider`、`embedding_model`、`embedding_model_version`、`prompt_version`、（次元数が設定されていれば）`embedding_dimensions`<br>・`VECTOR_COLLECTION_STRICT_VALIDATION=true` の場合、生成時に実際のメタデータと照合し、1 つでも異なれば相違点を列挙した `RuntimeError` とする（下記「障害時の挙動」のとおり、ストアは無効になる）。false（既定）の場合は照合しない<br>・登録・検索のたびに、ベクトルの次元数が設定値と異なれば `ValueError` を送出する |
| 名前空間 | `CHROMA_NAMESPACE` が空でなければ、検索・一覧を `vector_namespace` が一致する行に限定し、登録時にも同じ値を付ける。厳格検査が無効で、名前空間付きの結果が 0 件の場合に限り、条件を外して再検索する（旧データへの互換動作） |
| 処理概要 | ・`upsert_track()`：1 曲分の ID・ベクトル・メタデータ・文書を登録（上書き）する。読取り専用またはストア無効時は `RuntimeError`<br>・`list_tracks()`：件数を 1〜500 に丸めて取得し、ベクトルを含める指定時は次元数と先頭 8 要素のみを返す<br>・`query_similar()`：上位 `n_results` 件を検索し、類似度を `1 − 距離` を 0〜1 に丸めた値として返す（cosine 距離を前提とする）<br>・`count_tracks()`：件数（失敗時は `None`） |
| 依存 | `chromadb`（生成時に import）、`settings` |
| 永続化 | Chroma の collection（`upsert_track()` による登録、collection の作成） |
| 外部通信 | Chroma サーバー（HTTP 接続時）。認証ヘッダー・TLS の設定は行わない |
| 障害時の挙動 | ・生成時の失敗（chromadb の import 失敗、接続失敗、collection の不在（読取り専用時）、メタデータ不一致）はすべて捕捉し、ストアを無効（`available=false`、`init_error` に理由）にして ERROR ログ（`semantic retrieval unavailable collection=… error_type=…`）を出す。例外は送出しない<br>・無効時、`query_similar()` は空リスト、`list_tracks()` は空、`count_tracks()` は `None` を返す<br>・`list_tracks()` は取得時の例外を捕捉して空を返す。`query_similar()` の chromadb 呼び出しの例外は捕捉しない |
| 備考 | ・メソッドは `async def` だが、内部の chromadb 呼び出しは同期 API であり、実行中はイベントループを占有する<br>・推薦処理（`retrieval.py`）は読取り専用を指定しないため、指定した collection が Chroma に無い場合は空の collection を作成する。読取り専用を使うのは `scripts/evaluate_audio_retrieval.py` のみである |

##### ⑩ `__init__.py`（1 行）、⑪ `adapters/__init__.py`（2 行）、⑫ `vector_store/__init__.py`（2 行）

いずれもパッケージを宣言するためのファイルで、docstring 1 行のみを含み、処理は持たない。

##### ⑬ `ai/__init__.py`（16 行）

`ai.factory` の 3 関数（`create_chat_model`、`create_embedding_model`、`create_audio_embedding_model`）と `ai.protocols` の 2 インターフェース（`ChatModel`、`EmbeddingModel`）を再公開する（`__all__`）。処理は持たない。

---

#### (3) 本パッケージが取り扱うデータ

| データ | 区分 | 保存先 | 備考 |
|---|---|---|---|
| DB 接続文字列（ユーザー名・パスワードを含む） | 認証情報・トークン | `.env`／環境変数（本層は読込みのみ） | 既定値と説明文の例にもパスワードを含む文字列がある |
| LLM・埋め込み・CLAP の API キー、`OPENAI_API_KEY` | 認証情報・トークン | `.env`／環境変数 | `Authorization: Bearer` ヘッダーで各エンドポイントに送る |
| Spotify のクライアントシークレット、静的アクセストークン（`SPOTIFY_TOKEN`） | 認証情報・トークン | `.env`／環境変数 | 静的トークンは運転者の OAuth トークンが無い場合に Spotify 呼び出しに使う |
| 運転者の Spotify アクセストークン | 認証情報・トークン | `music_spotify_token`（参照のみ。4.9） | Spotify 呼び出しのヘッダーにのみ使い、ログには出力しない |
| 運転者 ID（`driver_id`） | 個人を識別し得る情報 | 保存しない | トークンの検索に使う。`get_tracks_by_ids()` のログに出力する |
| 運転者の再生履歴（再生日時）、保存曲（保存日時）、プレイリスト（名前・追加日時）、トップ曲（順位） | 利用履歴／個人の嗜好 | 本層では保存しない（保存は 4.4 の同期処理と 4.9 のリポジトリ） | Spotify から取得して呼び出し元に返す |
| チャット・埋め込みの入力文 | 生体由来データ／運転状況を含み得る | 本層では保存しない | 呼び出し元（`rag_query_builder.py`）が組み立てる文脈には感情・疲労・ストレスのスコア、心拍数、道路種別、天候等が含まれ、`LLM_BASE_URL`／`EMBEDDING_BASE_URL`（未設定時は OpenAI）へ送信される（4.3.1 を参照）。CLAP には固定の検索文のみを送る（4.10） |
| 楽曲のベクトル、メタデータ、文書（歌詞由来のテキスト） | 一般情報 | Chroma の collection | |
| 楽曲情報（ID、曲名、アーティスト、アルバム、画像 URL） | 一般情報 | 保存しない | |
| 模擬楽曲データ（`spotify:track:001`〜`004`、`spotify:playlist:mock001`） | 試験用の固定値 | ソースコード内 | トークンが無い場合に返す |

ログを出力するのは `spotify_client.py`（運転者 ID、楽曲 ID、HTTP ステータス、応答本文の先頭 200 文字、トークンの取得元）と `chroma_store.py`（collection 名と例外の内容）のみで、トークン値・API キー・接続文字列は出力しない。認証情報はすべて `.env` または環境変数から読み、本層からファイルや DB へ書き込むことはない。

#### (4) 関連テスト・検証ツール
- `tests/unit/test_ai_providers.py`（4 件）：チャットのエンドポイントと、API キー未設定時に `Authorization` を付けないこと・設定時に付けること、埋め込みの `index` 順への並べ替え、次元数の不一致の拒否を検証する
- `tests/unit/test_local_model_settings.py`（2 件）：`LLM_*`／`EMBEDDING_*` が旧 `OPENAI_*` より優先されることと、旧変数がフォールバックとして働くことを検証する
- `tests/unit/test_settings_metadata.py`（15 件）：全項目に有効な UI メタデータと説明があること、例の値が検証を通ること、`depends_on`・`fallback` の参照先が存在すること、秘匿ウィジェットの秘匿フラグ、環境変数名の一意性、`EXTERNAL_ENV_KEYS` との重複がないこと、`ui()` の不正値の拒否、A/B 比率の範囲、プロバイダーの選択肢と `factory` の受理範囲の一致などを検証する
- `tests/unit/test_env_examples.py`（4 件）：`.env.example` が設定クラスから生成した内容と一致すること、各 `.env*.example` が既知のキーのみを使い検証を通ることを検証する
- `tests/unit/test_chroma_collection_config.py`（5 件）：collection 名のフォールバック、歌詞・音声の設定の取得、期待メタデータ、相違点の列挙を検証する
- `tests/unit/test_chroma_model_consistency.py`（5 件）：名前空間付きで 0 件の場合の再検索の有無（厳格検査の有無による）、次元数の不一致の拒否、メタデータ不一致によるストアの無効化、読取り専用で collection を作成しないことを検証する
- `tests/unit/test_audio_evaluation_cli.py`（5 件）、`tests/unit/test_audio_evaluation_export.py`（2 件）：評価スクリプトから `ChromaTrackVectorStore` を利用する部分を検証する（4.12 を参照）
- `tool/settings_ui/tests/`：`test_schema_and_app.py`（27 件）、`test_i18n.py`（10 件）、`test_p3.py`（21 件）が `settings_meta` と `factory`・`chroma_store` を通して設定エディタを検証する（4.14 を参照）
- `SpotifyClient`、`db.py` を直接対象とするテストはない
- 検証ツール：`scripts/smoke_audio_retrieval.py`（埋め込みクライアントと Chroma への実接続による確認）、`tool/settings_ui/checks.py`（設定エディタからの接続確認）（4.12、4.14 を参照）

---

### 4.9 リポジトリ：`infrastructure/repositories/`

#### (1) パッケージ概要

| 項目 | 内容 |
|---|---|
| 目的 | PostgreSQL のテーブルに対する読み書きを、SQL 文（SQLAlchemy の `text()`）で行うデータアクセス層。本サービスが所有する `public.music_*` テーブル（楽曲カタログ、利用者の行動イベントと嗜好スコア、Spotify トークン、フィードバック、効果測定の記録、検索結果の記録）の読み書きと、DB 構築ツール（lyric_vdb_builder）が所有する `music` スキーマの楽曲メタデータの参照を行う |
| ファイル数／行数 | 11 ファイル／1,429 行 |
| 最終変更コミット | `565836c`（2026-09-22） |
| 呼び出し元 | `app/main.py`（`TrackEffectEventRepository` を直接使用）、`application/recommendation_v2/` の `orchestrator.py`・`retrieval.py`・`reranker.py`・`effect_score_service.py`・`effect_outcome_recorder.py`・`feedback_recorder.py`、`application/core/spotify_user_data_sync_service.py`、`application/spotify_oauth.py`、`application/dashboard/summary_service.py`、`infrastructure/adapters/spotify_client.py`。間接的に `scripts/effect_score_replay.py`（`EffectScoreService` 経由） |
| 永続化先 | `public` スキーマの `music_track_catalog`、`music_user_track_event`、`music_user_track_score`、`music_spotify_token`、`music_recommendation_feedback`、`music_track_effect_event`、`music_recommendation_retrieval_snapshot`、`music_recommendation_query_snapshot` の 8 テーブル（読み書き）、`music_track_feature`（読取りのみ）。`music` スキーマの `tracks`、`songs`、`albums`（読取りのみ）。テーブル定義は第 4.11 節を参照。このほか、`spotify_token_repository.py` は DB 障害時にトークンをプロセスのメモリ（モジュール変数 `_memory_tokens`）に保持する |
| 外部通信 | PostgreSQL への接続のみ（`infrastructure.db.get_engine()` が生成する非同期エンジン。`create_async_engine(DATABASE_URL, pool_pre_ping=True)`） |
| 主な設定 | `DATABASE_URL`（別名 `PG_DSN`。既定 `postgresql+asyncpg://postgres:****@localhost:5432/eos_music`）。このほか、呼び出し元が設定値を引数として渡す：`RECOMMENDER_EFFECT_WINDOW_DAYS`（効果イベントの集計期間、既定 30 日）。`RECOMMENDER_RERANKER_MIN_FEEDBACK_EVENTS`（既定 20 件）と `RETRIEVAL_SNAPSHOT_ENABLED`（既定 true）は、呼び出し元がリポジトリを呼ぶか否かの判定に使う。リポジトリ自身は設定を読まない。詳細は第 6 章を参照 |

##### テーブル別の操作

| スキーマ（所有者） | テーブル | 書込み（クラスと操作） | 読出し（本パッケージ） | 本パッケージ以外からの操作 |
|---|---|---|---|---|
| `public`（本サービス） | `music_track_catalog` | `TrackCatalogRepository`：UPSERT（`track_id` で一意。衝突時は全項目と `updated_at` を上書き） | `InteractionRepository.get_driver_personalization_signals()`（アーティスト名）、`EffectScoreRepository.fetch_track_attributes()` | `application/track_features/repository.py`（参照、4.6）、`application/dashboard/`（件数・一覧、4.5） |
| `public`（本サービス） | `music_track_feature` | なし | `EffectScoreRepository.fetch_track_attributes()`（`genres_json`、`tags_json`） | `application/track_features/repository.py`（UPSERT、4.6）、`scripts/feature_builder_runner.py`、`application/dashboard/` |
| `public`（本サービス） | `music_user_track_event` | `InteractionRepository`：一括 INSERT（`event_key` で一意。重複は `ON CONFLICT DO NOTHING` で無視） | `InteractionRepository.rebuild_user_track_scores()`（集計元）、`FeedbackEventRepository.count_feedback_events()`（件数） | `application/track_features/repository.py`（参照）、`application/dashboard/`（件数・一覧） |
| `public`（本サービス） | `music_user_track_score` | `InteractionRepository.rebuild_user_track_scores()`：運転者単位で全件 DELETE 後に、`music_user_track_event` から集計して INSERT | `InteractionRepository.get_driver_personalization_signals()` | `application/dashboard/`（件数・一覧） |
| `public`（本サービス） | `music_spotify_token` | `SpotifyTokenRepository`：UPSERT（`driver_id` で一意。`refresh_token` は新しい値が NULL の場合に既存の値を保持） | `SpotifyTokenRepository.get_snapshot()`／`get_access_token()` | `application/dashboard/db_viewer_service.py`（一覧。`access_token`・`refresh_token` は `***redacted***` に置換、4.5） |
| `public`（本サービス） | `music_recommendation_feedback` | `RecommendationFeedbackRepository`：UPSERT（（`context_id`, `track_id`, `observe_at_sec`）で一意。衝突時は操作・状態の変化量・再生状態を上書きし、`received_at` を現在時刻にする） | なし | `application/dashboard/db_viewer_service.py`（一覧） |
| `public`（本サービス） | `music_track_effect_event` | `TrackEffectEventRepository.record()`：UPSERT（`event_key` = `outcome:{play_session_id}` で一意） | `TrackEffectEventRepository`（件数・一覧・集計）、`EffectScoreRepository.fetch_events()` | `scripts/export_audio_evaluation_samples.py`（参照）、`sql/audio_branch_attribution.sql`（手動の分析用 SELECT） |
| `public`（本サービス） | `music_recommendation_retrieval_snapshot` | `RecommendationRetrievalSnapshotRepository`：複数行の UPSERT（（`context_id`, `track_id`）で一意） | なし | `sql/audio_branch_attribution.sql`（手動の分析用 SELECT） |
| `public`（本サービス） | `music_recommendation_query_snapshot` | `RecommendationQuerySnapshotRepository`：UPSERT（`context_id` で一意） | なし | `scripts/export_audio_evaluation_samples.py`（参照） |
| `music`（lyric_vdb_builder） | `tracks`、`songs`、`albums` | なし | `MainMusicCatalogRepository.get_tracks_by_ids()` | `tool/lyric_vdb_builder/`（作成・書込み、4.15）、`scripts/rebuild_vector_index.py`（`music.tracks` 等の参照） |

本パッケージは `music` スキーマへ書き込まない。また、本パッケージが行う DELETE は `music_user_track_score` の再構築時のみであり、その他のテーブルの行を削除・期限切れにする処理はない。

##### 障害時の方針

| 方針 | 対象 |
|---|---|
| 例外を呼び出し元へ送出する | `TrackEffectEventRepository.record()`（すべての例外）。`app/main.py` の `POST /v1/recommendations/effect-outcome` は `SQLAlchemyError` を HTTP 503（`EFFECT_OUTCOME_STORAGE_UNAVAILABLE`）に変換し、送信元（TAN_mimamori）に再送を促す |
| `SQLAlchemyError` のみ捕捉し、プロセスのメモリで代替する（それ以外の例外は送出する） | `SpotifyTokenRepository.save_snapshot()`／`get_snapshot()`（`get_access_token()`、`save_token_response()` も同様） |
| 例外を捕捉して警告ログを出し、0／False／None／空のリスト・辞書・オブジェクトを返す | 上記以外のすべてのメソッド |

---

#### (2) ファイル別説明

##### ① `interaction_repository.py`（247 行）

| 項目 | 内容 |
|---|---|
| 役割 | 運転者と楽曲の間の行動イベント（Spotify の利用データ、推薦へのフィードバック）を記録し、運転者・楽曲ごとの嗜好スコアを再構築・参照する |
| 主要な公開要素 | `InteractionRepository`、`DriverPersonalizationSignals`（楽曲別スコアとアーティスト別の集計）、`ArtistAffinity`（スコア合計と否定的イベント数）、`utc_now()` |
| 対象テーブル | `music_user_track_event`、`music_user_track_score`（読み書き）、`music_track_catalog`（読取りのみ） |
| 処理概要 | ・`insert_events()`：イベントの辞書のリストを一括 INSERT する。`event_key`、`driver_id`、`track_id`、`event_type`、`event_source` のいずれかが空の要素は除外する。`metadata` は `metadata_json`（JSONB）に保存し、`event_at` が無い場合は現在時刻を使う。`event_key` の一意制約に対して `ON CONFLICT DO NOTHING` とし、`RETURNING id` の件数（新規に挿入できた件数）を返す<br>・`rebuild_user_track_scores()`：`music_user_track_score` を DELETE し、`music_user_track_event` を運転者・楽曲ごとに集計（`event_weight` の合計、正負の件数、最終イベント時刻）して、合計が 0 でない組を INSERT する。同じトランザクションで行う。`driver_id` を指定した場合はその運転者の行のみを対象とし、未指定の場合は全運転者を対象とする<br>・`record_feedback_interaction()`：推薦へのフィードバックを 1 件のイベントに変換して `insert_events()` を呼ぶ。重みは `mapped_action` が `LIKE` なら 4.0、`DISLIKE` なら −3.0、それ以外は −1.0。`event_key` は `poc:{context_id}:{track_id}:{observe_at_sec}:{user_action}`、`event_source` は `poc_observation`、`metadata` は `context_id`、`mapped_action`、`observe_at_sec`<br>・`get_driver_personalization_signals()`：運転者の `music_user_track_score` を `music_track_catalog` と結合して取得し、楽曲別スコアと、アーティスト名（カンマ区切りの先頭を小文字化）別のスコア合計・否定的イベント数を返す |
| 依存 | `infrastructure.db.get_engine` |
| 外部通信 | PostgreSQL のみ |
| 障害時の挙動 | すべてのメソッドが例外を捕捉し、警告ログを出して 0 または空の `DriverPersonalizationSignals` を返す |
| 備考 | 現行の呼び出し元（Spotify 同期 2 種、`feedback_recorder.py`）はいずれも `rebuild_user_track_scores()` に `driver_id` を渡しており、全運転者を対象とする再構築を呼ぶ箇所はない。Spotify 同期で記録するイベント種別（`recent_play`、`saved`、`playlist_add`、`top_track`）と重みは呼び出し元（4.4）が決める |

##### ② `track_effect_event_repository.py`（238 行）

| 項目 | 内容 |
|---|---|
| 役割 | TAN_mimamori から受け取った再生ごとの効果測定結果（効果イベント）を記録し、デバッグ API 用の一覧・集計を提供する |
| 主要な公開要素 | `TrackEffectEventRepository`、`EffectEventWriteResult`（新規挿入か否か、`event_key`、ベースライン帯）、`event_key_for()`（`outcome:{play_session_id}` を返す）、`baseline_band_of()`（ベースライン平均を四捨五入し 1〜5 に丸めた値。None は None） |
| 対象テーブル | `music_track_effect_event`（読み書き） |
| 処理概要 | ・`record()`：効果イベントを UPSERT する。`event_key` が衝突した場合は全項目を上書きし、`received_at` を現在時刻にする。ベースライン帯は呼び出し元から受け取らず、本メソッドで `baseline_mean` から算出する。`metadata` は `metadata_json`（JSONB）に保存する。`RETURNING (xmax = 0)` により新規挿入か更新かを判定し、呼び出し元はこれを `accepted`／`duplicate` として返す<br>・`count_events()`：件数を数える（運転者 ID で絞込み可）<br>・`list_recent()`：発生時刻の新しい順に最大 `limit` 件を返す（運転者 ID で絞込み可）。`metadata_json` は含めない<br>・`grade_distribution()`：暫定評価（`provisional_grade`）と未判定理由の組み合わせごとの件数を集計する（運転者 ID、開始時刻で絞込み可）<br>・`baseline_band_stats()`：目標効果とベースライン帯ごとに、`oriented_gain` の件数・平均・母標準偏差を集計する |
| 依存 | `infrastructure.db.get_engine`、`schemas.recommender_service_models.RecommendationEffectOutcomeRequest` |
| 外部通信 | PostgreSQL のみ |
| 障害時の挙動 | `record()` は例外を捕捉せず、呼び出し元へ送出する（上記「障害時の方針」）。その他のメソッドは警告ログを出し、0 または空リストを返す |
| 備考 | 件数・一覧・集計の 4 メソッドは `app/main.py` の `GET /v1/debug/effect-outcomes` からのみ呼ばれる。NULL を許す絞込み条件は `CAST(:x AS TEXT)`／`CAST(:x AS TIMESTAMPTZ)` で型を明示している |

##### ③ `recommendation_retrieval_snapshot_repository.py`（185 行）

| 項目 | 内容 |
|---|---|
| 役割 | `/decide` が返した推薦候補 1 件ごとに、その候補を生んだ検索の構成（歌詞・音声それぞれの類似度、融合の重み、A/B の割当て等）を記録する。後から届く効果イベントと（`context_id`, `track_id`）で結合して、音声検索の効果を分析するためのもの |
| 主要な公開要素 | `RecommendationRetrievalSnapshotRepository`、`RetrievalSnapshotRow`（`context_id`、`recommendation_id`、運転者 ID、`track_id`、目標効果、順位（0 始まり）、候補の取得元、戦略、音声検索の利用有無（`audio_enabled`）、音声検索の割当て（`audio_arm`）、再ランキングの割当て（`effect_arm`）、歌詞・音声の類似度、融合の重み、融合スコア、最終スコア、推薦理由（`why`）、コレクション名、音声埋め込みのモデル名・プロンプト版） |
| 対象テーブル | `music_recommendation_retrieval_snapshot`（書込みのみ） |
| 処理概要 | `record()`：行のリストを 1 回の複数行 UPSERT で書き込み、試行した行数を返す（空リストの場合は 0）。（`context_id`, `track_id`）が衝突した場合は運転者 ID 以外の項目と `created_at` を上書きする。同じ `context_id` で再要求された場合は最新の並びに置き換わる |
| 依存 | `infrastructure.db.get_engine` |
| 外部通信 | PostgreSQL のみ |
| 障害時の挙動 | 例外を捕捉し、警告ログ（先頭行の `context_id`、行数、例外文字列）を出して 0 を返す。推薦の応答には影響しない |
| 備考 | 呼び出し元は `orchestrator.py` のみで、`RETRIEVAL_SNAPSHOT_ENABLED=true`（既定）かつ候補がある場合に、処理を切り離さずに待機して書き込む。類似度の None は「その経路が寄与しなかった」、0.0 は「実行して 0 点だった」を表す（docstring による。値の設定は 4.3.1 の `orchestrator.py`） |

##### ④ `spotify_token_repository.py`（164 行）

| 項目 | 内容 |
|---|---|
| 役割 | 運転者ごとの Spotify のアクセストークン・リフレッシュトークンを保存・取得する |
| 主要な公開要素 | `SpotifyTokenRepository`、`SpotifyTokenSnapshot`（運転者 ID、アクセストークン、種別、スコープ、有効期限、リフレッシュトークン。`expires_in`（残り秒数）と `is_expired`（期限の 30 秒前から期限切れとみなす）を持つ） |
| 対象テーブル | `music_spotify_token`（読み書き） |
| 処理概要 | ・`save_token_response()`：Spotify のトークン応答から `SpotifyTokenSnapshot` を組み立てて保存する。有効期限は `expires_in`（整数の場合のみ）から算出する。応答にリフレッシュトークンが無い場合は、既存の値を引き継ぐ<br>・`save_snapshot()`：UPSERT する（`refresh_token` は `COALESCE` により NULL で上書きしない）<br>・`get_snapshot()`：運転者 ID で 1 行取得する。DB に行が無い場合はメモリ上の値を返す。タイムゾーンの無い有効期限は UTC とみなす<br>・`get_access_token()`：期限切れ（30 秒の猶予を含む）でなければアクセストークンを返し、それ以外は None を返す |
| 依存 | `infrastructure.db.get_engine`、`sqlalchemy.exc.SQLAlchemyError` |
| 外部通信 | PostgreSQL のみ |
| 障害時の挙動 | `SQLAlchemyError` の場合に限り捕捉する。保存時はトークンをモジュール変数 `_memory_tokens`（プロセスのメモリ）に保存して警告ログを出す。取得時は警告ログを出してメモリ上の値を返す。`SQLAlchemyError` 以外の例外、およびトークン応答に `access_token` が無い場合の `KeyError` は呼び出し元へ送出する |
| 永続化 | DB（平文の TEXT 列）。DB 障害時はプロセスのメモリ（プロセス終了で消える。期限切れの値も削除しない） |
| 備考 | 呼び出し元は `application/spotify_oauth.py`（認可コールバック時と更新時の保存、更新要否の判定）、`infrastructure/adapters/spotify_client.py`（Spotify API 呼出し時の取得）、`application/dashboard/summary_service.py`（ダッシュボードの運転者別概要）。保存失敗時の警告ログは SQLAlchemy の例外文字列を含み、`infrastructure/db.py` は `hide_parameters` を設定していないため、SQL 実行時のエラーではバインドパラメータ（トークン値を含む）がログに出力され得る |

##### ⑤ `effect_score_repository.py`（155 行）

| 項目 | 内容 |
|---|---|
| 役割 | 効果スコアの集計（`application/recommendation_v2/effect_scoring.py`）に必要な効果イベントと楽曲属性を読み出す。計算は行わない |
| 主要な公開要素 | `EffectScoreRepository` |
| 対象テーブル | `music_track_effect_event`、`music_track_catalog`、`music_track_feature`（いずれも読取りのみ） |
| 処理概要 | ・`fetch_events()`：基準時刻から `window_days` 日以内で、暫定評価が `discarded` でない効果イベントを発生時刻順に取得し、`EffectEvent`（楽曲 ID、運転者 ID、暫定評価、発生時刻、目標効果、ベースライン帯、`oriented_gain`）に変換する<br>・`fetch_all_events()`：`window_days=365×100` で `fetch_events()` を呼ぶ（全履歴の再計算用）<br>・`fetch_track_attributes()`：楽曲 ID の集合について、`music_track_catalog` のアーティスト名と、`music_track_feature` の `genres_json`・`tags_json`（小文字化し、重複を除いて結合）を取得し、`TrackAttributes` に変換する |
| 依存 | `infrastructure.db.get_engine`、`application.recommendation_v2.effect_scoring`（`EffectEvent`、`TrackAttributes`） |
| 外部通信 | PostgreSQL のみ |
| 障害時の挙動 | 例外を捕捉し、警告ログを出して空のリスト・辞書を返す |
| 備考 | インフラ層のモジュールがアプリケーション層（`effect_scoring`）のデータクラスを import している。呼び出し元は `effect_score_service.py`（`score()`、`replay()`）と `reranker.py`（楽曲属性のみ）。`fetch_all_events()` は `replay()`（`scripts/effect_score_replay.py` から使用）でのみ使われる |

##### ⑥ `recommendation_query_snapshot_repository.py`（146 行）

| 項目 | 内容 |
|---|---|
| 役割 | 推薦要求（`context_id`）ごとに、検索に使ったクエリ文とクエリの埋め込みベクトル、および埋め込みの構成を 1 行記録する。オフラインで同じ検索を再現・比較するためのもの |
| 主要な公開要素 | `RecommendationQuerySnapshotRepository`、`QuerySnapshotRow`（`context_id`、`recommendation_id`、運転者 ID、目標効果、`audio_arm`、音声検索の利用有無、歌詞・音声のクエリ文、歌詞・音声のクエリ埋め込み（浮動小数の配列）、ベクトルの名前空間、歌詞・音声それぞれのコレクション名・埋め込みの提供元・モデル・モデル版・プロンプト版・次元数） |
| 対象テーブル | `music_recommendation_query_snapshot`（書込みのみ） |
| 処理概要 | `record()`：`QuerySnapshotRow` の全項目を UPSERT する（`context_id` が衝突した場合は全項目と `created_at` を上書き）。成功時 True、失敗時 False を返す |
| 依存 | `infrastructure.db.get_engine` |
| 外部通信 | PostgreSQL のみ |
| 障害時の挙動 | 例外を捕捉し、警告ログ（`context_id` と例外文字列）を出して False を返す。推薦の応答には影響しない |
| 備考 | 呼び出し元は `orchestrator.py` のみで、`RETRIEVAL_SNAPSHOT_ENABLED=true`（既定）かつ検索文脈がある場合に書き込む。INSERT 文の列は `QuerySnapshotRow` のフィールドと一致させる必要があり、`tests/unit/test_query_snapshot_schema_consistency.py` がこれを検証する |

##### ⑦ `recommendation_feedback_repository.py`（90 行）

| 項目 | 内容 |
|---|---|
| 役割 | `POST /v1/recommendations/feedback` で受け付けたフィードバックの明細（状態の変化量と再生状態を含む）を保存する |
| 主要な公開要素 | `RecommendationFeedbackRepository`（`record()`） |
| 対象テーブル | `music_recommendation_feedback`（書込みのみ） |
| 処理概要 | `recommendation_id`、`context_id`、運転者 ID、`track_id`、ユーザー操作、変換後の操作（`mapped_action`）、観測時点（秒）、心拍数・ストレス・感情スコアの変化量、再生状態（再生中か、再生中の楽曲 ID、再生位置）、クライアント側の作成時刻を UPSERT する。（`context_id`, `track_id`, `observe_at_sec`）が衝突した場合は運転者 ID 以外の項目を上書きし、`received_at` を現在時刻にする |
| 依存 | `infrastructure.db.get_engine`、`schemas.recommender_service_models.RecommendationFeedbackRequest` |
| 外部通信 | PostgreSQL のみ |
| 障害時の挙動 | 例外を捕捉し、警告ログを出す。戻り値はない |
| 備考 | 呼び出し元は `feedback_recorder.py` のみ。同じフィードバックは `InteractionRepository.record_feedback_interaction()` によって `music_user_track_event` にも記録される（重み付きイベントとして）。本テーブルを読み出すコードは、DB ビューア（4.5）以外にない |

##### ⑧ `track_catalog_repository.py`（85 行）

| 項目 | 内容 |
|---|---|
| 役割 | 楽曲の基本情報（曲名、アーティスト、アルバム、URL、画像 URL）を本サービスのカタログテーブルに登録・更新する |
| 主要な公開要素 | `TrackCatalogRepository`（`upsert_tracks()`） |
| 対象テーブル | `music_track_catalog`（書込みのみ） |
| 処理概要 | 楽曲の辞書のリストを一括 UPSERT する。`track_id`、`title`、`artist` のいずれかが空の要素は除外する。`artist_ids` は `artist_ids_json`（JSONB）に、`source` が無い場合は `spotify` を保存する。衝突時は全項目と `updated_at` を上書きし、対象件数を返す |
| 依存 | `infrastructure.db.get_engine` |
| 外部通信 | PostgreSQL のみ |
| 障害時の挙動 | 例外を捕捉し、警告ログを出して 0 を返す |
| 備考 | 呼び出し元は Spotify 同期 2 種（4.4）と `orchestrator.py`（推薦結果のうち曲名・アーティストが判明しているものを `source="chroma_rag"` で登録） |

##### ⑨ `main_music_catalog_repository.py`（77 行）

| 項目 | 内容 |
|---|---|
| 役割 | lyric_vdb_builder が構築した `music` スキーマから、楽曲 ID に対応する曲名・アーティスト・アルバム・URL・画像 URL を取得する |
| 主要な公開要素 | `MainMusicCatalogRepository`（`get_tracks_by_ids()`） |
| 対象テーブル | `music.tracks`、`music.songs`、`music.albums`（いずれも読取りのみ） |
| 入力 | 楽曲 ID のリスト（`spotify:track:` 接頭辞の有無を問わない） |
| 出力 | `spotify:track:{ID}` をキーとする辞書（`track_id`、`title`、`artist`、`album`、`image_url`、`external_url`、`source="main_db"`） |
| 処理概要 | 接頭辞を除いて重複を除いた ID で `music.tracks` を検索し、`music.songs`（曲名・主アーティスト）、`music.albums`（アルバム名・画像）を左外部結合する。曲名は `songs.title` が空なら `tracks.name` を使う。画像 URL は `albums.images_json` の先頭要素の `url` を使う |
| 依存 | `infrastructure.db.get_engine` |
| 外部通信 | PostgreSQL のみ |
| 障害時の挙動 | 例外を捕捉し、警告ログを出して空の辞書を返す |
| 備考 | 呼び出し元は `retrieval.py` のみ（候補の表示情報が欠けている場合の補完）。`__init__.py` から再公開される唯一のクラスである |

##### ⑩ `feedback_event_repository.py`（37 行）

| 項目 | 内容 |
|---|---|
| 役割 | 運転者ごとのフィードバック件数を数える。再ランキングで個人化を有効にするか否かの判定に使われる |
| 主要な公開要素 | `FeedbackEventRepository`（`count_feedback_events()`） |
| 対象テーブル | `music_user_track_event`（読取りのみ） |
| 処理概要 | 運転者 ID が空なら 0 を返す。それ以外は `event_source='poc_observation'`（`record_feedback_interaction()` で記録したイベント）の件数を返す |
| 依存 | `infrastructure.db.get_engine` |
| 外部通信 | PostgreSQL のみ |
| 障害時の挙動 | 例外を捕捉し、警告ログ（運転者 ID と例外文字列）を出して 0 を返す |
| 備考 | 呼び出し元は `reranker.py` のみで、件数が `RECOMMENDER_RERANKER_MIN_FEEDBACK_EVENTS`（既定 20）未満の場合は個人化を行わない。クラス名に反して `music_recommendation_feedback` ではなく `music_user_track_event` を数える |

##### ⑪ `__init__.py`（5 行）

パッケージを宣言するためのファイル。モジュール docstring と、`MainMusicCatalogRepository` の再公開（`import … as …`）のみを持つ。

---

#### (3) 本パッケージが取り扱うデータ

| データ | 区分 | 保存先（テーブル・列） | 備考 |
|---|---|---|---|
| 運転者 ID（`driver_id`） | 個人を識別し得る情報 | `music_user_track_event`、`music_user_track_score`、`music_spotify_token`、`music_recommendation_feedback`、`music_track_effect_event`、`music_recommendation_retrieval_snapshot`、`music_recommendation_query_snapshot` の各 `driver_id` 列 | 一部の警告ログに出力される（下記） |
| Spotify のアクセストークン、リフレッシュトークン、スコープ、有効期限 | 認証情報・トークン | `music_spotify_token`（`access_token`、`refresh_token` は平文の TEXT）。DB 障害時はプロセスのメモリ（`_memory_tokens`） | 削除処理はない。DB ビューアでは伏せ字にされる（4.5） |
| 心拍数・ストレス・感情スコアの変化量 | 生体由来データ | `music_recommendation_feedback`（`heart_rate_bpm_delta`、`stress_score_delta`、`emotion_score_delta`） | |
| 効果測定の統計値（Fusion のベースライン・効果窓の平均と件数、カバレッジ率、`oriented_gain`、ベースライン帯） | 生体由来データ（集計値） | `music_track_effect_event` | TAN_mimamori から受信した値。`metadata_json` には送信元が付けた任意の JSON が入る |
| 視聴行動（ユーザー操作、再生状態・位置、終了理由、完了率、スキップ位置、Spotify の再生履歴・保存曲・プレイリスト追加・上位曲） | 利用履歴 | `music_user_track_event`（`event_type`、`metadata_json`。Spotify 同期ではプレイリスト ID・名称、順位を含む）、`music_recommendation_feedback`、`music_track_effect_event` | |
| 運転者・楽曲ごとの嗜好スコア | 個人の嗜好 | `music_user_track_score` | `music_user_track_event` から再計算される |
| 推薦の検索クエリ文とクエリ埋め込みベクトル | 個人に関する情報（推薦要求から生成） | `music_recommendation_query_snapshot`（`lyrics_query_text`、`audio_query_text`、`lyrics_query_embedding`、`audio_query_embedding`） | クエリ文の生成元は 4.3.1 を参照 |
| 推薦候補ごとの検索構成・スコア・推薦理由 | 運用情報（運転者 ID と結び付く） | `music_recommendation_retrieval_snapshot` | |
| 楽曲 ID、曲名、アーティスト、アルバム、URL、画像 URL | 一般情報 | `music_track_catalog`。`music.tracks`・`songs`・`albums` は参照のみ | |

**ログ出力項目**：すべて WARNING レベルで、障害時に限り出力する。出力する項目は、運転者 ID（`count_feedback_events()` の失敗時、`SpotifyTokenRepository` の保存・取得失敗時）、`context_id`（検索記録 2 種の失敗時）、行数、および例外の文字列である。`infrastructure/db.py` のエンジンは `hide_parameters` を設定していないため、SQL 実行時のエラーでは例外文字列にバインドパラメータの値（運転者 ID、生体由来の変化量、トークン値等）が含まれ得る。

#### (4) 関連テスト・検証ツール
- `tests/unit/test_token_repository.py`（6 件）：有効期限の判定（30 秒の猶予を含む）、DB 障害時のメモリへの保存・取得、期限切れトークンで `get_access_token()` が None を返すこと
- `tests/unit/test_track_effect_event_repository_queries.py`（1 件）：デバッグ用の絞込み条件に PostgreSQL の型が明示されていること（DB はモックで代替）
- `tests/unit/test_effect_outcome_recorder.py`（17 件）：`event_key_for()`、`baseline_band_of()` を含む効果イベントの受付処理
- `tests/unit/test_query_snapshot.py`（5 件）、`tests/unit/test_query_snapshot_schema_consistency.py`（1 件）：検索クエリ記録の内容、障害時に False を返すこと、`sql/schema.sql`・マイグレーション・INSERT 文・`QuerySnapshotRow` の列の一致
- `tests/unit/test_retrieval_snapshot.py`（10 件）、`tests/unit/test_retrieval_snapshot_schema_consistency.py`（3 件）：候補記録の内容、障害時に 0 を返すこと、`sql/schema.sql`・マイグレーション・INSERT 文・`RetrievalSnapshotRow` の列の一致
- `tests/unit/test_feedback_recorder.py`（3 件）、`tests/unit/test_reranker.py`（41 件）、`tests/unit/test_retrieval.py`（22 件）、`tests/integration/test_effect_outcome_api.py`（7 件）：本パッケージのメソッドをモックに置き換えて、呼び出し元を検証する
- `interaction_repository.py`、`effect_score_repository.py`、`recommendation_feedback_repository.py`、`track_catalog_repository.py`、`main_music_catalog_repository.py`、`feedback_event_repository.py` の SQL を実 DB で検証するテストはない
- 検証ツール：`scripts/effect_score_replay.py` が `EffectScoreService` 経由で `EffectScoreRepository` を使用する（4.12）

---

### 4.10 CLAP 埋め込みサービス：`clap_service/`

#### (1) パッケージ概要

| 項目 | 内容 |
|---|---|
| 目的 | 音声検索（CLAP の音声ベクトルとの類似検索）の検索文を、LAION-CLAP のテキスト側モデルで 512 次元のベクトルに変換する。推薦サービス本体とは別プロセスとして起動し、OpenAI 互換の Embeddings API（`POST /v1/embeddings`）として提供する。本体が torch を読み込まずに済むようにし、開発時の `--reload` でモデルが再読込みされないようにするためである（モジュールの docstring による） |
| ファイル数／行数 | 3 ファイル／230 行（`api.py` 158 行、`encoder.py` 72 行、`__init__.py` 0 行） |
| 最終変更コミット | `bf6815e`（2026-10-13） |
| 呼び出し元 | ・起動：`scripts/serve_clap_embeddings.py`（uvicorn の factory 指定で `create_app` を読み込む）、`clap_start.bat`（同スクリプトを実行する）<br>・HTTP の呼び出し元：推薦サービスの `ai/factory.create_audio_embedding_model()` が生成するクライアント（4.8）。利用するのは `application/recommendation_v2/profile.py`（音声検索が有効な場合）、`scripts/smoke_audio_retrieval.py`、`tool/settings_ui/checks.py` |
| 永続化先 | なし（モデルはプロセス内メモリに保持する） |
| 外部通信 | 初回のモデル読込み時に、transformers の `from_pretrained(モデル ID)` がモデルを取得する（Hugging Face Hub のモデル ID を指定するため、ローカルのキャッシュが無い場合は Hub からダウンロードする）。推論時の外部通信はない |
| 主な設定 | 環境変数（設定クラスは使わず `os.getenv` で読む）：`CLAP_SERVICE_HOST`（既定 `127.0.0.1`）、`CLAP_SERVICE_PORT`（既定 8091）、`CLAP_SERVICE_MODEL`（未設定時 `AUDIO_EMBEDDING_MODEL`、さらに未設定時 `laion/larger_clap_general`）、`CLAP_SERVICE_DIMENSIONS`（未設定時 `AUDIO_EMBEDDING_DIMENSIONS`、さらに未設定時 512）、`CLAP_SERVICE_API_KEY`（未設定時 `AUDIO_EMBEDDING_API_KEY`、さらに未設定時は認証なし）、`CLAP_SERVICE_DEVICE`（未設定時は GPU があれば `cuda`、無ければ `cpu`）、`CLAP_SERVICE_MAX_BATCH_SIZE`（既定 64）。詳細は第 6 章を参照 |

#### 起動方法と待受

| 観点 | 内容 |
|---|---|
| 起動コマンド | `clap_start.bat`：バッチファイルのあるディレクトリに移動し、`uv run --extra clap python scripts\serve_clap_embeddings.py` を実行する（終了後 `pause`）。手動では `uv sync --extra clap` の後に同じコマンドを実行する |
| 起動スクリプト（`scripts/serve_clap_embeddings.py`） | `src/` を `sys.path` に加え、`python-dotenv` でリポジトリルートの `.env` を読み込む（既存の環境変数は上書きしないため、プロセスの環境変数が優先される）。その後 `uvicorn.run("tan_recommender.clap_service.api:create_app", factory=True, host=CLAP_SERVICE_HOST, port=CLAP_SERVICE_PORT, workers=1)` を呼ぶ |
| 待受 | 既定 `127.0.0.1:8091`、ワーカー 1。推薦サービス側は `AUDIO_EMBEDDING_BASE_URL` に `http://{CLAP_SERVICE_HOST}:{CLAP_SERVICE_PORT}/v1` を設定する |
| 依存（extras `clap`） | `pyproject.toml` の optional-dependencies `clap`：`torch>=2.0`、`transformers>=4.40,<4.58`（コメントでは、音声ベクトルを構築した TAN_audio_VDBBuilder と版を合わせるためとしている）、`numpy>=1.26`。FastAPI、uvicorn、python-dotenv は通常の依存に含まれる |
| モデルの読込み | 起動時には読み込まない。最初の `POST /v1/embeddings` で `ClapTextEncoder` を生成する（遅延読込み）。以後は同じインスタンスを使う |

#### エンドポイントの構成

| メソッド・パス | 入力 | 出力 | 備考 |
|---|---|---|---|
| `GET /healthz` | なし | `{"status": "ok", "model", "dimensions", "model_loaded"}` | モデルを読み込まずに応答する。認証なし |
| `POST /v1/embeddings` | `EmbeddingRequest`（`model`、`input`（文字列または文字列のリスト）、`dimensions`（任意）、`encoding_format`（`float` のみ）） | `EmbeddingResponse`（`object="list"`、`data`（`index`、`embedding`）、`model`、`usage`（`prompt_tokens`、`total_tokens`）） | OpenAI の Embeddings API と同じ形式。API キー設定時は `Authorization: Bearer {キー}` が必要 |

FastAPI の既定設定のままアプリを生成しているため、`/docs`、`/redoc`、`/openapi.json` も公開される。

---

#### (2) ファイル別説明

##### ① `api.py`（158 行）

| 項目 | 内容 |
|---|---|
| 役割 | CLAP テキスト側モデルを OpenAI 互換の HTTP API として公開する FastAPI アプリケーションを生成する |
| 主要な公開要素 | `create_app(runtime=None)`、`load_config()`、`ServiceConfig`（`model_id`、`dimensions`、`api_key`、`device`、`max_batch_size`）、`ClapEmbeddingRuntime`（`embed()`、`loaded`）、`EmbeddingRequest`、`EmbeddingData`、`EmbeddingUsage`、`EmbeddingResponse` |
| 入力 | 環境変数（`load_config()`）、`POST /v1/embeddings` の要求本文と `Authorization` ヘッダー |
| 出力 | 上記エンドポイントの応答 |
| 処理概要 | ・`create_app()` は、引数が無ければ `load_config()` の設定で `ClapEmbeddingRuntime` を生成し、2 つのエンドポイントを登録する<br>・`load_config()` は `CLAP_SERVICE_*` を優先し、未設定（空文字列を含む）なら推薦サービス側の `AUDIO_EMBEDDING_*` を使う。1 つの `.env` で両側をそろえるためである<br>・`ClapEmbeddingRuntime.embed()` は `asyncio.Lock` で要求を 1 件ずつ直列化し、モデルの読込み（初回のみ）と推論を `asyncio.to_thread` で別スレッドで実行する<br>・`usage` のトークン数は、各文を空白で区切った語数（最低 1）の合計による概算である |
| 主な判定規則 | 次の順に検査する。①API キーが設定されていて、`Authorization` が `Bearer {キー}` と一致しなければ 401（`invalid API key`） ②`model` が設定のモデル ID と異なれば 400（`unsupported embedding model`） ③`dimensions` が指定され、設定の次元数と異なれば 400 ④前後の空白を除いて空の文が含まれる、または入力が空なら 400 ⑤件数が `max_batch_size`（既定 64）を超えれば 400 |
| 依存 | `fastapi`、`pydantic`、`encoder.ClapTextEncoder` |
| 永続化／外部通信 | なし（モデルの取得は ② による） |
| 障害時の挙動 | ・モデル読込み時に、モデルの次元数（`projection_dim`）が設定値と異なれば `RuntimeError` となり、FastAPI 既定の 500 応答になる。この場合モデルは保持されず、次の要求で再度読込みを試みる<br>・torch・transformers が無い場合（extras `clap` 未導入）も、初回の埋め込み要求で 500 となる（④ `encoder.py` を参照）<br>・`CLAP_SERVICE_DIMENSIONS`・`CLAP_SERVICE_MAX_BATCH_SIZE` が整数でない場合は、アプリ生成時（起動時）に `ValueError` で失敗する |
| 認証・認可 | API キー（`CLAP_SERVICE_API_KEY`、未設定時 `AUDIO_EMBEDDING_API_KEY`）が設定されている場合のみ、`/v1/embeddings` で Bearer トークンを照合する（単純な文字列比較）。未設定時、および `/healthz` は認証なし |
| 備考 | モジュールの docstring に、TAN_audio_VDBBuilder@8237e1d の `service/clap_embeddings_api.py` から複製した旨の記載がある。本パッケージ自身はログを出力しない（uvicorn のアクセスログは既定のまま出力される） |

##### ② `encoder.py`（72 行）

| 項目 | 内容 |
|---|---|
| 役割 | LAION-CLAP のテキスト側モデル（transformers の `ClapModel`）で文をベクトルに変換する |
| 主要な公開要素 | `ClapTextEncoder`（`encode_text()`、`device`、`dimensions`）、`l2_normalize()` |
| 入力 | 文のリスト |
| 出力 | 行ごとに L2 正規化した `numpy` 配列（既定モデルで 512 次元） |
| 処理概要 | ・生成時に torch と transformers を import し、`ClapProcessor.from_pretrained(model_id)` と `ClapModel.from_pretrained(model_id)` を読み込み、指定デバイス（未指定時は `cuda` が使えれば `cuda`、無ければ `cpu`）に配置して推論モードにする。次元数はモデル設定の `projection_dim`（無ければ 512）とする<br>・`encode_text()` はバッチ単位（`max_batch_size`）でトークン化（パディング・切り詰めあり）し、`inference_mode` で `get_text_features()` を実行する。transformers の版による戻り値の違い（テンソル、`pooler_output` を持つ出力、タプル）を吸収した後、全バッチを連結して L2 正規化する。ノルム 0 の行は 0 のまま残す |
| 依存 | `numpy`、`torch`、`transformers`（extras `clap`） |
| 外部通信 | `from_pretrained()` によるモデルの取得（ローカルのキャッシュが無い場合、Hugging Face Hub から） |
| 障害時の挙動 | torch・transformers の import に失敗した場合は `RuntimeError("missing dependencies: uv sync --extra clap")` を送出する |
| 備考 | docstring に、TAN_audio_VDBBuilder@8237e1d の `embedding/audio_encoders.py` のテキスト処理部分を複製したものであり、検索文のベクトルが同ツールの書き込んだ音声ベクトルと同じ空間にあるよう、前処理と正規化を同ツールとそろえる必要がある旨の記載がある |

##### ③ `__init__.py`（0 行）

`clap_service` をパッケージとして宣言するための空ファイル。

---

#### (3) 本パッケージが取り扱うデータ

| データ | 区分 | 保存先 | 備考 |
|---|---|---|---|
| 検索文（埋め込み対象の文） | 一般情報 | 保存しない | 推薦サービスから送られるのは、目標効果（`calm_down`／`refresh_up`）ごとに固定された英語の検索文のみである（`application/recommendation_v2/audio_query_adapter.py`。4.3.1 を参照）。運転者 ID や生体由来データは含まない |
| 文のベクトル | 一般情報 | 保存しない | 応答として返すのみ |
| API キー（`CLAP_SERVICE_API_KEY`／`AUDIO_EMBEDDING_API_KEY`） | 認証情報・トークン | `.env`／環境変数（読込みのみ） | 要求ヘッダーとの照合に使う |
| CLAP モデルの重み | 一般情報 | プロセス内メモリ（取得したファイルは transformers のキャッシュ） | |

本パッケージは独自のログを出力しない（uvicorn の既定のアクセスログには接続元アドレス、メソッド・パス、ステータスが出力され、要求本文は含まない）。認証情報は API キーのみで、ログや応答には含めない。

#### (4) 関連テスト・検証ツール
- `tests/unit/test_clap_embeddings_api.py`（4 件）：模擬ランタイムを使い、`/v1/embeddings` の応答形式（OpenAI 互換）、API キー・モデル・次元数の検査（401／400）、`/healthz` の応答、`load_config()` の `AUDIO_EMBEDDING_*` へのフォールバックと `CLAP_SERVICE_API_KEY` の優先を検証する
- `encoder.py`（実モデルの読込みと推論）と `scripts/serve_clap_embeddings.py` を対象とするテストはない
- 検証ツール：`scripts/smoke_audio_retrieval.py`（CLAP サービスと Chroma への実接続による確認）、`tool/settings_ui/checks.py`（設定エディタからの接続確認）（4.12、4.14 を参照）
- 備考：`scripts/serve_clap_embeddings.py` は `os.getenv(名前, 既定値)` で `CLAP_SERVICE_HOST`・`CLAP_SERVICE_PORT` を読むため、既定値は変数が未定義の場合にのみ適用される。`.env` に `CLAP_SERVICE_PORT=` のように空の値で書くと、python-dotenv が空文字列を設定するため、ホストは空文字列のまま uvicorn に渡り、ポートは `int("")` で起動時に失敗する。`settings_meta.EXTERNAL_ENV_KEYS` の説明（「空欄なら 127.0.0.1／8091」）とは異なる。`.env*.example` ではこれらの行はコメントアウトされている

---

### 4.11 DB マイグレーションと SQL：`alembic/`、`alembic.ini`、`sql/`

#### (1) パッケージ概要

| 項目 | 内容 |
|---|---|
| 目的 | Alembic により、本サービスが所有する PostgreSQL のテーブル（`public` スキーマの `music_*` 10 テーブル）を作成する。あわせて、Alembic を使わない場合の一括作成用 SQL、既存 DB の旧テーブル削除用 SQL、トークンテーブルの個別作成用 SQL、分析用の参照 SQL を `sql/` に置く |
| ファイル数／行数 | 10 ファイル／1,056 行（`alembic.ini` と `alembic/` の 6 ファイル 637 行、`sql/` の 4 ファイル 419 行） |
| 最終変更コミット | `9131c24`（2026-09-30）。`sql/` は `565836c`（2026-09-22） |
| 呼び出し元 | `alembic` コマンド（リポジトリ直下で `uv run alembic upgrade head` 等を実行。README の手順）。設定エディタの事前確認（`tool/settings_ui/checks.py`）は `alembic.ini` と `alembic/` のスクリプトから head を読み、DB の `alembic_version_recommender` と比較する。`sql/` のファイルは運用者が `psql` で手動実行する（スクリプトや `*.bat` から実行する箇所はない） |
| 永続化先 | PostgreSQL（`DATABASE_URL` の接続先）の `public` スキーマ。Alembic 自身はバージョン管理テーブル `public.alembic_version_recommender` を管理する |
| 外部通信 | PostgreSQL（オンラインモードのみ） |
| 主な設定 | `DATABASE_URL`（別名 `PG_DSN`。既定 `postgresql+asyncpg://postgres:****@localhost:5432/eos_music`）。`alembic.ini` の `sqlalchemy.url` は空で、`env.py` が設定値で上書きする |

##### リビジョンチェーン

```
20260812_0001（初期スキーマ。7 テーブル）
  └─► 20260920_0002（music_recommendation_retrieval_snapshot）
        └─► 20260922_0003（music_recommendation_query_snapshot）（head）
```

分岐・マージはなく、直列の 3 リビジョンである。リビジョン ID とファイル名の接頭辞は一致する（`20260812_0001_initial_schema.py` 等）。

##### lyric_vdb_builder のチェーンとの関係

| 項目 | 本サービスのチェーン（`alembic/`） | DB 構築ツールのチェーン（`tool/lyric_vdb_builder/backend/db/postgres/alembic/`、4.15） |
|---|---|---|
| 所有するテーブル | `public.music_*`（10 テーブル） | `music` スキーマ（`tracks`、`songs`、`albums`、`lyrics`、`embeddings` 等） |
| リビジョン | `20260812_0001` → `20260920_0002` → `20260922_0003` | `20260824_0001` のみ（`init/001_schema.sql` を文単位に分割して実行する） |
| バージョン管理テーブル | `public.alembic_version_recommender`（`env.py` の `VERSION_TABLE`） | `public.alembic_version`（Alembic の既定） |
| 接続先の決定 | `tan_recommender.infrastructure.settings` の `database_url`（`DATABASE_URL`／`PG_DSN`） | 環境変数 `ALEMBIC_DATABASE_URL`、`PG_DSN`、`DATABASE_URL` の順、無ければ同ディレクトリの `alembic.ini` の `sqlalchemy.url` |
| `downgrade()` | 作成したテーブルを削除する | `DROP SCHEMA IF EXISTS music CASCADE` |

2 つのチェーンは同じデータベースを使うが、共通のリビジョンを持たず、所有するテーブルも重ならない。バージョン管理テーブルを分けているのは、一方のチェーンが他方の記録を上書きしないためである（`env.py` のコメントによる）。本サービスのリビジョンは `music` スキーマのオブジェクトを作成・削除しない。本サービスは `music.tracks`・`songs`・`albums` を参照する（4.9）ため、lyric_vdb_builder のチェーン適用後でなければ楽曲メタデータの補完は空になる（参照失敗は警告ログのみで続行する）。

---

#### (2) ファイル別説明

##### ① `alembic.ini`（36 行、リポジトリ直下）

| 項目 | 内容 |
|---|---|
| 役割 | Alembic の設定ファイル |
| 主な設定 | `script_location = alembic`、`prepend_sys_path = .`、`sqlalchemy.url =`（空）、ロガー設定（root：WARN、`sqlalchemy.engine`：WARN、`alembic`：INFO、標準エラー出力へ `%(levelname)-5.5s [%(name)s] %(message)s` 形式で出力） |
| 備考 | 接続情報（ユーザー名・パスワード）は記載していない |

##### ② `alembic/env.py`（74 行）

| 項目 | 内容 |
|---|---|
| 役割 | Alembic の実行環境。接続先の決定とマイグレーションの実行を行う |
| 処理概要 | ・`alembic.ini` のロガー設定を `fileConfig()` で適用する<br>・`tan_recommender.infrastructure.settings.get_settings().database_url` を `sqlalchemy.url` に設定する<br>・バージョン管理テーブルを `alembic_version_recommender` とする（`VERSION_TABLE`）<br>・オフラインモード：SQL を出力する（`literal_binds=True`）<br>・オンラインモード：`async_engine_from_config(…, poolclass=NullPool)` で接続し、`run_sync()` 経由で同期 API としてマイグレーションを実行する<br>・`target_metadata=None`（ORM モデルとの自動比較は行わない）、`compare_type=True` |
| 依存 | `alembic`、`sqlalchemy`（asyncio 拡張）、`tan_recommender.infrastructure.settings` |
| 外部通信 | PostgreSQL（オンラインモード） |
| タイムアウト／リトライ | 明示的な設定なし。リトライなし |
| 障害時の挙動 | 接続・実行エラーは捕捉せず、`alembic` コマンドが異常終了する |

##### ③ `alembic/script.py.mako`（26 行）

| 項目 | 内容 |
|---|---|
| 役割 | `alembic revision` で新規リビジョンファイルを生成する際のテンプレート |
| 内容 | docstring（メッセージ、Revision ID、Revises、Create Date）、`alembic.op` と `sqlalchemy` の import、リビジョン識別子、`upgrade()`／`downgrade()` の雛形 |

##### ④ リビジョンファイル（`alembic/versions/`、3 ファイル）

| リビジョン ID | ファイル | 前リビジョン | 内容（作成するテーブル／列／インデックス） |
|---|---|---|---|
| `20260812_0001` | `20260812_0001_initial_schema.py`（332 行） | なし | 7 テーブルを作成する。<br>・`music_track_catalog`：楽曲カタログ（主キー `track_id`、`title`、`artist`、`artist_ids_json`、`album`、`external_url`、`image_url`、`source`（既定 `spotify`）、作成・更新時刻）。索引 `idx_music_track_catalog_artist`<br>・`music_track_feature`：楽曲特徴量（主キー兼外部キー `track_id`（`music_track_catalog`、CASCADE）、`title`、`artist`、`album`、`source`、`genres_json`、`tags_json`、`lyrics_text`、`lyrics_language`、`metadata_json`、`embedding_vector_json`、`embedding_model`、`feature_status`（既定 `pending`）、`last_error`、`built_at`、作成・更新時刻）。索引 `idx_music_track_feature_status`（`feature_status`, `updated_at`）<br>・`music_user_track_event`：行動イベント（`id`、`event_key` 一意、`driver_id`、`track_id`、`event_type`、`event_weight`、`event_source`、`event_at`、`metadata_json`、`created_at`）。索引 `…_driver`（`driver_id`, `event_at`）、`…_track`（`track_id`）<br>・`music_user_track_score`：嗜好スコア（主キー（`driver_id`, `track_id`）、`score`、`positive_count`、`negative_count`、`last_event_at`、`updated_at`）。索引 `…_driver`（`driver_id`, `score`）<br>・`music_spotify_token`：Spotify トークン（主キー `driver_id`、`access_token`、`token_type`（既定 `Bearer`）、`scope`、`expires_at`、`refresh_token`、作成・更新時刻）。索引 `idx_music_spotify_token_expires_at`<br>・`music_recommendation_feedback`：フィードバック明細（`id`、`recommendation_id`、`context_id`、`driver_id`、`track_id`、`user_action`、`mapped_action`、`observe_at_sec`、心拍数・ストレス・感情スコアの変化量、再生状態 3 列、`client_created_at_utc`、`received_at`）。一意制約（`context_id`, `track_id`, `observe_at_sec`）、索引 `…_driver`（`driver_id`, `received_at`）<br>・`music_track_effect_event`：効果イベント（`id`、`event_key` 一意、`play_session_id`、`context_id`、`driver_id`、`track_id`、`target_effect`、`baseline_band`、ベースライン・効果窓の平均と件数、`coverage_ratio`、`oriented_gain`、`provisional_grade`、`unknown_reason`、`end_reason`、`completion_ratio`、`skip_at_ms`、`rule_version`、`occurred_at_utc`、`metadata_json`、`received_at`）。索引 `…_driver`（`driver_id`, `occurred_at_utc`）、`…_track`（`track_id`, `occurred_at_utc`）、`…_band`（`target_effect`, `baseline_band`） |
| `20260920_0002` | `20260920_0002_retrieval_snapshot.py`（98 行） | `20260812_0001` | `music_recommendation_retrieval_snapshot` を作成する（`id`、`context_id`、`recommendation_id`、`driver_id`、`track_id`、`target_effect`、`rank`、`candidate_source`、`strategy`、`audio_enabled`（既定 FALSE）、`audio_arm`、`effect_arm`、歌詞・音声の類似度、融合の重み 2 列、`fused_score`、`final_score`、`why`、`lyrics_collection`、`audio_collection`、`audio_embedding_model`、`audio_prompt_version`、`created_at`）。一意制約（`context_id`, `track_id`）、索引 `…_created`（`created_at`）、`…_arm`（`audio_enabled`, `target_effect`, `created_at`） |
| `20260922_0003` | `20260922_0003_query_snapshot.py`（71 行） | `20260920_0002` | `music_recommendation_query_snapshot` を作成する（主キー `context_id`、`recommendation_id`、`driver_id`、`target_effect`、`audio_arm`、`audio_retrieval_used`（既定 FALSE）、`lyrics_query_text`、`audio_query_text`、`lyrics_query_embedding`・`audio_query_embedding`（浮動小数の配列）、`vector_namespace`、歌詞・音声それぞれのコレクション名・埋め込みの提供元・モデル・モデル版・プロンプト版・次元数、`created_at`）。索引 `…_created`（`created_at`）、`…_effect`（`target_effect`, `created_at`） |

- すべてのリビジョンに `downgrade()` があり、`upgrade()` で作成したテーブルを削除する（索引はテーブルとともに削除される）。
- 各リビジョンはアプリケーションコードを import しない。
- `20260812_0001` は、それ以前のリビジョン（`20260531_0001`、`20260608_01`、`20260721_01`、`20260803_01`）を、空の DB から作成する形に圧縮したものである（docstring による）。テーブルを `IF NOT EXISTS` なしで作成するため、既にテーブルがある DB には適用できない。README は、既存の DB では `alembic stamp 20260812_0001` で記録だけを合わせ、`sql/drop_deprecated_tables.sql` を実行する手順を示している。
- 旧仕様の 3 テーブル（`music_item_similarity`、`music_recommendation_model_run`、`music_user_tag_profile`）は初期スキーマに含めていない。
- `20260812_0001` の docstring は lyric_vdb_builder の場所を `tool/backend/db/postgres` と記載しているが、現在のパスは `tool/lyric_vdb_builder/backend/db/postgres` である（`env.py` のコメントは正しいパスを記載している）。
- README の「Database And Migrations」節は `20260812_0001` のみを挙げており、`20260920_0002`、`20260922_0003` に触れていない。

##### ⑤ `sql/schema.sql`（241 行）

| 項目 | 内容 |
|---|---|
| 役割 | 本サービスの `public.music_*` テーブル一式を、`CREATE TABLE IF NOT EXISTS`／`CREATE INDEX IF NOT EXISTS` で作成する SQL。Alembic を使わずに新規 DB を構築する場合の代替手段 |
| 位置付け | 現役。3 リビジョンで作成する 10 テーブルすべてを含む。`tests/unit/test_query_snapshot_schema_consistency.py`、`tests/unit/test_retrieval_snapshot_schema_consistency.py` が、検索記録 2 テーブルの列がマイグレーションと一致することを検証する |
| 備考 | ・冒頭のコメントは「`20260812_0001` と同期」と記載しているが、実際には `20260920_0002`、`20260922_0003` のテーブルも含む<br>・`music_spotify_token` の索引 `idx_music_spotify_token_expires_at` は含まない（マイグレーションとの差異）<br>・`alembic_version_recommender` は作成しないため、本ファイルで構築した DB に `alembic upgrade head` を実行すると、`20260812_0001` のテーブル作成が既存テーブルと衝突する。README・スクリプトから本ファイルを実行する手順の記載はない<br>・テーブル名にスキーマを付けていないため、接続時の `search_path` の先頭スキーマ（通常は `public`）に作成される<br>・冒頭のコメントの lyric_vdb_builder のパスは `tool/backend/db/postgres`（現在のパスは `tool/lyric_vdb_builder/backend/db/postgres`） |

##### ⑥ `sql/audio_branch_attribution.sql`（135 行）

| 項目 | 内容 |
|---|---|
| 役割 | 歌詞×音声のハイブリッド検索（音声経路）が効果に影響したかを分析するための、参照のみの SQL 5 本 |
| 位置付け | 現役（分析用、手動実行）。`.env.local.example`、`.env.openai.example` のコメントから参照される |
| 内容 | ①割当て（`audio_arm`）・目標効果別の効果分布（`music_recommendation_retrieval_snapshot` と `music_track_effect_event` を `context_id`・`track_id`・`driver_id`・`target_effect` で結合し、件数、`oriented_gain` の平均・標準偏差、完了率の平均、スキップ件数を集計）<br>②目標効果別の歌詞・音声類似度の分布<br>③音声経路でヒットしなかった候補の割合<br>④音声の割当てと再ランキングの割当て（`effect_arm`）の組み合わせ別の件数<br>⑤割当て別の要求数・運転者数・期間 |
| 備考 | 期間は各 SQL に `INTERVAL '14 days'` と固定で記載されており、実行前に書き換える前提である（コメントによる）。コメントが参照する `docs/feature/music-tags-audio-embeddings-and-spotify-feasibility.md` は存在せず、同名のファイルは `docs/archive/research/` にある |

##### ⑦ `sql/drop_deprecated_tables.sql`（25 行）

| 項目 | 内容 |
|---|---|
| 役割 | `20260812_0001` より前に構築された DB から、旧仕様の 3 テーブル（`public.music_item_similarity`、`public.music_recommendation_model_run`、`public.music_user_tag_profile`）を `DROP TABLE IF EXISTS` で削除する |
| 位置付け | 既存 DB の移行時に 1 回だけ手動で実行するもの。README と `20260812_0001` の docstring から参照される。新規構築の DB では不要 |
| 備考 | 実行前の件数確認用の SELECT をコメントで示している。コメント中の実行例は `psql "$env:DATABASE_URL"` だが、README は「`DATABASE_URL` は `+asyncpg` を含むため `psql` では解釈できない」として、Docker コンテナ経由の実行例を示している |

##### ⑧ `sql/add_music_spotify_token_public.sql`（18 行）

| 項目 | 内容 |
|---|---|
| 役割 | `public.music_spotify_token` テーブルとその索引のみを `IF NOT EXISTS` で作成する |
| 位置付け | 補助（Alembic を使えない場合の代替手段）。README が「direct SQL fallback」として Docker コンテナ経由の実行例を示している。内容は `20260812_0001` で作成するものと同じ |
| 備考 | コメントは、DB が「upstream API_Test schema」（`music` スキーマ）で初期化された場合を想定している |

---

#### (3) 本パッケージが取り扱うデータ

本パッケージはテーブル構造のみを定義し、データ行を投入しない（`sql/audio_branch_attribution.sql` は参照のみ）。定義するテーブルのうち、次の列が個人データ等を保持する。

| データ | 区分 | 保存先（テーブル.列） | 備考 |
|---|---|---|---|
| 運転者 ID | 個人を識別し得る情報 | `music_user_track_event`、`music_user_track_score`、`music_spotify_token`、`music_recommendation_feedback`、`music_track_effect_event`、`music_recommendation_retrieval_snapshot`、`music_recommendation_query_snapshot` の各 `driver_id` | 多くのテーブルで索引の先頭列となる |
| Spotify のアクセストークン、リフレッシュトークン | 認証情報・トークン | `music_spotify_token.access_token`、`refresh_token` | TEXT 列（暗号化なし） |
| 心拍数・ストレス・感情スコアの変化量 | 生体由来データ | `music_recommendation_feedback` の `heart_rate_bpm_delta`、`stress_score_delta`、`emotion_score_delta` | |
| Fusion の統計値（ベースライン・効果窓の平均と件数、`oriented_gain`） | 生体由来データ（集計値） | `music_track_effect_event` | |
| 視聴行動（イベント種別、操作、再生状態・位置、終了理由、完了率、スキップ位置） | 利用履歴 | `music_user_track_event`、`music_recommendation_feedback`、`music_track_effect_event` | |
| 嗜好スコア | 個人の嗜好 | `music_user_track_score` | |
| 検索クエリ文とクエリ埋め込み | 個人に関する情報（推薦要求から生成） | `music_recommendation_query_snapshot` | |
| 歌詞本文 | 一般情報（第三者の著作物） | `music_track_feature.lyrics_text` | 書込みは 4.6 |
| 自由形式の JSON | — | `music_track_feature.metadata_json`、`music_user_track_event.metadata_json`、`music_track_effect_event.metadata_json` | JSONB |

- どのテーブルにも、行の削除や保持期間を定める仕組み（TTL、パーティション等）は定義していない。
- `alembic.ini` には接続情報を記載していない。
- ログ出力：`alembic` ロガー（INFO）が実行したリビジョンを標準エラー出力に出す。データ値は出力しない。

#### (4) 関連テスト・検証ツール
- `tests/unit/test_retrieval_snapshot_schema_consistency.py`（3 件）：`sql/schema.sql`、`20260920_0002_retrieval_snapshot.py`、リポジトリの INSERT 文、`RetrievalSnapshotRow` の列の一致をファイルの文字列解析で検証する
- `tests/unit/test_query_snapshot_schema_consistency.py`（1 件）：同様に `music_recommendation_query_snapshot` について、`sql/schema.sql`、`20260922_0003_query_snapshot.py`、INSERT 文、`QuerySnapshotRow` の列の一致を検証する
- 設定エディタの事前確認（`tool/settings_ui/checks.py`、4.14）：DB の `alembic_version_recommender` とスクリプトの head を比較し、テーブルが無い場合・遅れている場合に警告を表示する
- 各リビジョンの `upgrade()`／`downgrade()` を実 DB に適用するテスト、`sql/` の SQL を実行するテストはない。`20260812_0001` のテーブル群について `sql/schema.sql` との一致を検証するテストもない

---

### 4.12 運用・検証スクリプト：`scripts/`、`*.bat`、`docker-compose.llm.yml`

#### (1) パッケージ概要

| 項目 | 内容 |
|---|---|
| 目的 | 推薦サービス本体（FastAPI）とは別のプロセスとして動作する、運用補助・検証用のスクリプト群と、Windows 用の起動スクリプト、およびローカル LLM（Ollama）用の Docker Compose 定義 |
| ファイル数／行数 | 15 ファイル／2,428 行（`scripts/` 11 ファイル 2,349 行、`*.bat` 3 ファイル 55 行、`docker-compose.llm.yml` 24 行）。`tool/settings_ui/settings_ui_start.bat` は 4.14 を参照 |
| 最終変更コミット | `bf6815e`（2026-10-13） |
| 呼び出し元 | 運用者が bat ファイルのダブルクリック、または `uv run python scripts/...` で手動起動する。`src/tan_recommender/` 配下からは import されない。テストからは `scripts/evaluate_audio_retrieval.py`、`scripts/export_audio_evaluation_samples.py`、`scripts/gen_env_example.py` がファイルパス指定で読み込まれる（(4) を参照）。`clap_start.bat` は `scripts/serve_clap_embeddings.py` を起動する |
| 永続化先 | DB 書込み：`rebuild_vector_index.py`（`music.embeddings`）、`feature_builder_runner.py`（`music_track_catalog`、`music_user_track_event`、`music_user_track_score`、`music_track_feature`）。Chroma 書込み：`rebuild_vector_index.py`、`feature_builder_runner.py`。ファイル出力：`.env.example`（`gen_env_example.py`）、`--output`／`--capture` で指定した JSON（評価系 2 本）。HTTP 経由で推薦サービスを呼ぶスクリプトは、サーバー側で DB への記録が発生する（下表を参照） |
| 外部通信 | 推薦サービス本体（`http://127.0.0.1:18090`）、PostgreSQL、Chroma（HTTP）、embedding API（OpenAI 互換。設定により Ollama／OpenAI）、CLAP 埋め込みサービス（`http://127.0.0.1:8091/v1`）、Spotify Web API、LRCLIB（`feature_builder_runner.py` のみ）。Docker Hub（Ollama イメージ）、Ollama のモデル配布元（`ollama pull`）、Hugging Face Hub（CLAP モデルの初回取得）は運用者の操作・初回起動時に発生する |
| 主な設定 | 各スクリプトは `RecommenderCoreSettings`（`.env`）を読む。`DATABASE_URL`、`CHROMA_HOST`／`CHROMA_PORT`／`CHROMA_COLLECTION`／`CHROMA_NAMESPACE`、`EMBEDDING_*`、`AUDIO_*`、`VECTOR_COLLECTION_STRICT_VALIDATION`、`AUDIO_RETRIEVAL_ENABLED`。CLAP サービスは `CLAP_SERVICE_HOST`（既定 127.0.0.1）、`CLAP_SERVICE_PORT`（既定 8091）ほか。Compose は `OLLAMA_IMAGE`（既定 `ollama/ollama:0.13.3`）。詳細は第 6 章を参照 |

#### ツール一覧と運用上の位置付け

| ツール | 起動方法 | 待受ポート | DB | Chroma | ファイル出力 | 外部への接続 | 位置付け |
|---|---|---|---|---|---|---|---|
| 推薦サービス本体（`tan_recommender.app.main:app`） | `recommender_start.bat` | 18090（127.0.0.1） | 読み書き | 読取り | なし | 4.1 を参照 | 本番運用で必要（サービス本体） |
| `serve_clap_embeddings.py` | `clap_start.bat`、または `uv run --extra clap python scripts/serve_clap_embeddings.py` | 8091（既定 127.0.0.1） | なし | なし | なし | Hugging Face Hub（モデル未取得時のみ） | 音声検索（M5）を有効にする場合に必要（4.10 を参照） |
| Ollama（`docker-compose.llm.yml`） | `docker compose -f .\docker-compose.llm.yml up -d` | 11434（127.0.0.1） | なし | なし | Docker ボリューム `ollama_models` | Docker Hub、Ollama のモデル配布元 | 完全ローカル構成（`.env.local.example`）で必要 |
| llama.cpp（`start_llama_server_vulkan.bat`） | bat を llama.cpp の展開先に置いて実行 | 8080（127.0.0.1） | なし | なし | なし | なし | LLM を llama.cpp で提供する場合の代替構成（任意） |
| `rebuild_vector_index.py` | `uv run python scripts/rebuild_vector_index.py [オプション]` | なし | 読取り（`music.lyrics_chunks`、`music.lyrics`、`music.tracks`）／書込み（`music.embeddings`） | 書込み（歌詞コレクションの新規構築） | なし | embedding API | 運用補助。embedding モデルを変更した場合に歌詞コレクションを再構築する |
| `feature_builder_runner.py` | `uv run python scripts/feature_builder_runner.py --mode ...` | なし | 読み書き | 書込み | なし | Spotify Web API（`sync`）、LRCLIB、embedding API | 旧方式の特徴量構築（取込み処理は外部パイプラインへ移行済み。備考を参照） |
| `gen_env_example.py` | `uv run python scripts/gen_env_example.py [--check]` | なし | なし | なし | `.env.example` | なし | 開発用。`.env.example` の生成・鮮度確認 |
| `contract_smoke.py` | `uv run python scripts/contract_smoke.py [オプション]` | なし | （サーバー側で書込み） | （サーバー側で読取り） | なし | 推薦サービス本体 | 検証用。API 契約の最小スモークテスト |
| `contract_smoke_strict.py` | `uv run python scripts/contract_smoke_strict.py [オプション]` | なし | （同上） | （同上） | なし | 推薦サービス本体 | 検証用。推薦結果が空の場合も失敗とする厳格版 |
| `decide_latency_probe.py` | `uv run python scripts/decide_latency_probe.py [オプション]` | なし | （サーバー側で書込み） | （サーバー側で読取り） | なし | 推薦サービス本体 | 検証用。`/decide` の段階別レイテンシ計測 |
| `effect_score_replay.py` | `uv run python scripts/effect_score_replay.py [オプション]` | なし | 読取りのみ | なし | なし（標準出力のみ） | なし | 検証用。効果スコアの採点パラメータを変えた再採点 |
| `smoke_audio_retrieval.py` | `uv run python scripts/smoke_audio_retrieval.py [オプション]` | なし | なし（メタデータ補完を 0 件に設定） | 読取り | なし（標準出力のみ） | CLAP サービス、embedding API（`--lyrics-query` 指定時） | 検証用。音声ベクトル検索経路のスモーク |
| `export_audio_evaluation_samples.py` | `uv run python scripts/export_audio_evaluation_samples.py --output <パス> [オプション]` | なし | 読取りのみ | なし | `--output` の JSON | なし | 検証用。評価データセットの書出し |
| `evaluate_audio_retrieval.py` | `uv run python scripts/evaluate_audio_retrieval.py --input <パス> --output <パス> [オプション]` | なし | なし | 読取りのみ（`--query-vectors` 指定時） | `--output`、`--capture` の JSON | なし | 検証用。歌詞のみ検索と融合検索の再現率比較 |

README（`README.md`）の起動手順では、推薦サービスは `recommender_start.bat`（またはコマンド）、CLAP サービスは `clap_start.bat`、Ollama は `docker-compose.llm.yml` で起動する。ポートの割当ては、推薦サービス 18090、CLAP 8091、Ollama 11434、llama.cpp 8080 である。`.env.local.example` のコメントには、llama.cpp の 8080 は DB 構築ツールのコンソール（4.15）も既定で使用するため、どちらか一方のみを起動するよう記載されている。

---

#### (2) ファイル別説明

##### ① `scripts/contract_smoke.py`（184 行）

| 項目 | 内容 |
|---|---|
| 役割 | 起動中の推薦サービスに対し、主要 API の応答形式を確認する最小スモークテスト |
| 起動方法 | `uv run python scripts/contract_smoke.py [--base-url <URL>] [--driver-id <ID>] [--timeout <秒>]`。既定は `--base-url http://127.0.0.1:18090`、`--driver-id driver_001`、`--timeout 20.0` |
| 処理概要 | ①`GET /healthz` が 200 であること ②`POST /v1/recommendations/decide` に固定の依頼（`request_id=smoke-req-001`、`context_id=smoke-ctx-001`、`target_effect=calm_down`、`event_type=stress_high`、嗜好・状態・運転状況の固定値、候補数 3）を送り、200 で `recommendations` と `candidate_source` を含むこと ③推薦の先頭曲（空の場合は `spotify:track:smoke_dummy`）について `POST /v1/recommendations/feedback`（`user_action=accept`）を送り、`mapped_action` が `LIKE`／`DISLIKE`／`SKIP` のいずれかであること ④廃止済みの 3 エンドポイント（`POST /v1/users/{driver_id}/spotify/sync`、`POST /v1/debug/users/{driver_id}/spotify/sync`、`POST /v1/track-features/build`）が 410 と `detail.code=INGEST_MOVED_TO_EXTERNAL_PIPELINE` を返すこと |
| 出力 | 各段階の応答 JSON を標準出力に表示する。成功時は終了コード 0、いずれかの確認に失敗した場合はメッセージを標準エラー出力に出して終了コード 1 |
| 依存 | `httpx` のみ（`tan_recommender` は import しない） |
| 永続化 | 本スクリプト自体は行わない。ただし推薦サービス側で、`/decide` により曲カタログ（`music_track_catalog`）や検索スナップショット（`music_recommendation_query_snapshot`、`music_recommendation_retrieval_snapshot`。設定で有効な場合）、`/feedback` によりフィードバック（`music_recommendation_feedback`、`music_user_track_event` ほか）が記録される（4.3 を参照） |
| 外部通信 | 推薦サービス本体のみ。サーバー側では設定に応じて LLM、embedding API、Chroma、Spotify Web API への通信が発生する |
| 備考 | 本番の DB に接続した推薦サービスに対して実行すると、`driver_001`／`smoke-ctx-001` の試験データが残る |

##### ② `scripts/contract_smoke_strict.py`（261 行）

| 項目 | 内容 |
|---|---|
| 役割 | ① の厳格版。推薦結果が空の場合も失敗とし、原因調査用の診断情報を表示する |
| 起動方法 | `uv run python scripts/contract_smoke_strict.py [--base-url <URL>] [--driver-id <ID>] [--timeout <秒>] [--allow-empty]`。既定値は ① と同じ |
| 処理概要 | ① と同じ手順・同じ固定値で確認する。`--allow-empty` を指定しない場合、`/decide` の `recommendations` が空であれば次の診断情報を表示して失敗とする：`candidate_source`、`degraded`、`trace.fallback_reason`、`trace.tool_calls`、`GET /v1/debug/chroma/rows`（5 件、埋め込みなし）の応答、`GET /v1/debug/dashboard/summary?driver_id=…` の応答 |
| 出力 | ① と同じ。診断情報の取得に失敗した場合は、ステータスコードと応答本文の先頭 400 文字、または例外文字列を表示する |
| 依存 | `httpx` のみ |
| 永続化／外部通信 | ① と同じ |
| 備考 | README（`README.md` の「Smoke Test」）で、厳格版を先に、最小版を次に記載している |

##### ③ `scripts/decide_latency_probe.py`（217 行）

| 項目 | 内容 |
|---|---|
| 役割 | `POST /v1/recommendations/decide` を N 回呼び、応答の `trace.tool_calls` から段階別の処理時間を集計して p50／p95／最大／平均を表示する |
| 起動方法 | `uv run python scripts/decide_latency_probe.py [--base-url <URL>] [--driver-id <ID>] [--runs <回数>] [--limit <候補数>] [--target-effect <値>] [--event-type <値>] [--context-prefix <接頭辞>] [--fixed-context] [--timeout <秒>] [--budget-ms <ミリ秒>]`。既定は `--runs 5`、`--limit 3`、`--target-effect calm_down`、`--event-type stress_high`、`--context-prefix latency-probe`、`--timeout 300.0`、`--budget-ms 10000` |
| 処理概要 | ・`context_id` は既定で `<接頭辞>-001`、`-002`…と実行ごとに変える（A/B の振分けキーであるため）。`--fixed-context` では全回同じ値にする<br>・集計する段階と取得元は次のとおり：`llm_rewrite`・`embedding`（`context_builder.compose_and_embed`）、`vector_query`・`metadata_enrichment`（`candidate_provider.chroma_rag_retrieval`）、`rerank`（`reranker.personalize`）、`catalog_persist`・`server_total`（`decide.total`）。あわせてクライアント側で計測した往復時間（`client_end_to_end`）を集計する<br>・百分位数は最近傍順位法で求める<br>・応答の `trace.strategy` と `reranker.effect_arm` の値（A/B の群）を一覧表示する |
| 出力 | 実行ごとの往復時間・推薦件数・`degraded`、段階別の集計表、判定行（`budget_ms`、`client_p95_ms`、`PASS`／`FAIL`） |
| 終了コード | 往復時間の p95 が `--budget-ms` 以下なら 0、超えれば 1。いずれかの要求が失敗した場合は 2 |
| 依存 | `httpx` のみ |
| 永続化／外部通信 | ① と同じ（推薦依頼の回数分、サーバー側で記録が発生する） |
| 備考 | 段階名は `application/recommendation_v2/orchestrator.py` が `trace.tool_calls` に書き込む名前と一致している（確認済み）。依頼の嗜好・状態・運転状況は固定値である |

##### ④ `scripts/effect_score_replay.py`（223 行）

| 項目 | 内容 |
|---|---|
| 役割 | 蓄積済みの再生効果（`music_track_effect_event`）を、採点パラメータを変えて再採点し、評価分布の変化を表示する。DB への書込みは行わない |
| 起動方法 | `uv run python scripts/effect_score_replay.py [--window-only] [--json] [--window-days N] [--half-life-days X] [--shrinkage-k X] [--grade-threshold X] [--residualize-min-n X] [--layer-prior-track X] [--layer-prior-artist X] [--layer-prior-genre X] [--layer-credibility-k X] [--personal-k X] [--explore-c X]` |
| 処理概要 | ①現在の設定から `build_params()` で採点パラメータを作り、`EffectScoreService.replay()` で再採点する（ベースライン） ②パラメータ上書きの引数が 1 つでもあれば、`dataclasses.replace()` で上書きしたパラメータで再度採点する（候補） ③両者の評価分布、残差化による評価の移動件数、ベースライン帯の統計（目標効果・帯ごとの件数、平均利得、残差化の有無）、差分を表示する。既定は全履歴を対象とし、`--window-only` で設定の観測窓に限定する |
| 出力 | 標準出力（テキスト、または `--json` で JSON）。終了コードは常に 0 |
| 依存 | `application/recommendation_v2/effect_score_service.py`、`effect_scoring.py`（4.3.2 を参照） |
| 永続化 | なし。読取り先は `music_track_effect_event`（全件または窓内）と、曲属性（`music_track_catalog`、`music_track_feature`） |
| 外部通信 | PostgreSQL のみ |
| 備考 | 表示は集計値のみで、運転者 ID・曲 ID は出力しない。`src/` を `sys.path` に追加してから import する |

##### ⑤ `scripts/evaluate_audio_retrieval.py`（129 行）

| 項目 | 内容 |
|---|---|
| 役割 | 歌詞のみの検索と、歌詞＋音声の融合検索の再現率を比較する評価ツール。保存済みの検索結果（オフライン）、または保存済みのクエリベクトルで既存コレクションを検索した結果を用いる |
| 起動方法 | `uv run python scripts/evaluate_audio_retrieval.py --input <データセット.json> --output <レポート.json> [--limit N] [--audio-weight X] [--query-vectors] [--capture <保存先.json>]`。既定は `--limit 10`、`--audio-weight 0.5` |
| 入力 | JSON データセット（`samples`、`collections`、`dataset_label`）。各サンプルは `EvaluationSample`（4.3.1 の `audio_evaluation.py`）で検証する |
| 処理概要 | ・引数検査：`--limit` は 1 以上、`--audio-weight` は 0〜1、`--capture` は `--query-vectors` と併用必須、入力・出力・保存先は互いに別ファイル<br>・ネットワークに接続する前に、サンプルの空・重複を `evaluate()` で検証する<br>・`--query-vectors` 指定時は、`VECTOR_COLLECTION_STRICT_VALIDATION=true` と `CHROMA_HOST` の設定を必須とし、入力の `collections`（コレクション名・モデル・版・次元）が現在の設定と完全一致することを要求する。歌詞・音声の各コレクションを読取り専用（`read_only=True`）で開き、`max(40, max(30, limit×10)×6)` 件を検索する（`/decide` と同じ件数）<br>・`evaluate()` の結果に `collections`、`source`（`chroma_query_vectors`／`saved_hits`）、`dataset_label` を付けて出力する |
| 出力 | `--output` のレポート JSON。`--capture` 指定時は、検索結果を含めクエリベクトルを除いたデータセットを保存する（後のオフライン再評価用） |
| 障害時の挙動 | 入出力・検証・接続のエラーは `evaluation failed: …` を表示して終了コード 2 |
| 依存 | `application/recommendation_v2/audio_evaluation.py`、`infrastructure/settings.py`、`infrastructure/vector_store/chroma_store.py` |
| 永続化 | 指定した出力ファイルのみ |
| 外部通信 | `--query-vectors` 指定時のみ Chroma（読取り）。LLM・embedding API・Spotify・PostgreSQL には接続しない |
| 備考 | 入力のサンプルは `docs/evaluation/audio-retrieval-example.json` を参照する旨が docstring に記載されている |

##### ⑥ `scripts/export_audio_evaluation_samples.py`（214 行）

| 項目 | 内容 |
|---|---|
| 役割 | 推薦時に保存したクエリベクトル（`music_recommendation_query_snapshot`）を、⑤ の入力形式の JSON に書き出す |
| 起動方法 | `uv run python scripts/export_audio_evaluation_samples.py --output <パス> [--limit N] [--dataset-label <ラベル>] [--include-historical-gains]`。既定は `--limit 200`、`--dataset-label saved-query-snapshots` |
| 処理概要 | ①`VECTOR_COLLECTION_STRICT_VALIDATION=true` と `EMBEDDING_DIMENSIONS` の設定を必須とする ②`music_recommendation_query_snapshot` から、目標効果と歌詞・音声の両クエリベクトルがそろい、かつ名前空間・コレクション名・提供元・モデル・版・プロンプト版・次元が現在の設定と一致する行を、作成日時の新しい順に `--limit` 件取得する ③`--include-historical-gains` 指定時は、対象の目標効果について `music_track_effect_event` の `oriented_gain` を曲ごとに集め、`historical_gains` として付ける ④ベクトルの次元が設定と異なる行があればエラーとする |
| 出力 | `--output` の JSON（`dataset_label`、`collections`、`samples`。各サンプルは `context_id`、`target_effect`、歌詞・音声のクエリベクトル、`historical_gains`） |
| 障害時の挙動 | 該当行がない場合や検証エラーは `export failed: …` を表示して終了コード 2 |
| 依存 | `audio_evaluation.EvaluationSample`、`infrastructure/db.py`、`infrastructure/settings.py`、`chroma_store.VectorCollectionConfig` |
| 永続化 | 指定した出力ファイルのみ。DB は読取りのみ |
| 外部通信 | PostgreSQL のみ |

##### ⑦ `scripts/feature_builder_runner.py`（329 行）

| 項目 | 内容 |
|---|---|
| 役割 | 旧方式の楽曲特徴量パイプライン（Spotify 同期 → 既知メタデータの投入 → ベクトル索引 → 特徴量構築）を、IDE のデバッグ実行などから個別に呼び出すランナー |
| 起動方法 | `uv run python scripts/feature_builder_runner.py [--mode pipeline｜sync｜seed｜index｜build｜status] [--driver-id <ID>] [--driver-scoped｜--no-driver-scoped] [--with-sync] [--sync-sources <カンマ区切り>] [--sync-limit N] [--seed-limit N] [--index-limit N] [--build-limit N] [--build-rounds N] [--json] [--fail-fast]`。既定は `--mode pipeline`、`--driver-id driver_001`、運転者単位、同期元 4 種すべて（`recently_played`、`saved_tracks`、`playlists`、`top_tracks`）、`--sync-limit 50`（1〜200）、`--seed-limit 400`、`--index-limit 800`、`--build-limit 200`、`--build-rounds 1` |
| 処理概要 | ・`sync`：`SpotifyUserDataSyncService.sync()`（4.4）で運転者の視聴履歴・保存曲・プレイリスト・上位曲を取得し、曲カタログと視聴イベントを保存し、運転者の曲スコアを再計算する<br>・`seed`：既知のメタデータを `music_track_feature` に投入する<br>・`index`：埋め込み済みの特徴量を Chroma に登録する<br>・`build`：未構築の曲について LRCLIB から歌詞を取得し、埋め込みを作成して Chroma と `music_track_feature` に保存する。処理件数が上限未満になれば打ち切る<br>・`status`：未構築件数のみ数える<br>・`pipeline`：`--with-sync` 指定時は同期を行い、続けて seed → index → build を実行する<br>・最後に未構築件数と `music_track_feature` の状態別件数を集計する（4.6 を参照） |
| 出力 | 標準出力（要約と JSON、`--json` では JSON のみ）。`--fail-fast` 指定時、同期の失敗または構築失敗があれば終了コード 1。例外時は 1、中断時は 130 |
| 依存 | `application/core/spotify_user_data_sync_service.py`、`application/track_features/builder.py`、`schemas/sync_models.py`、`infrastructure/db.py` |
| 永続化 | `music_track_catalog`、`music_user_track_event`、`music_user_track_score`（`sync`）、`music_track_feature`（`seed`、`build`）。Chroma は `CHROMA_COLLECTION` で指定した歌詞コレクション（`index`、`build`） |
| 外部通信 | Spotify Web API（`sync`。運転者の OAuth トークン（`music_spotify_token`）または `SPOTIFY_TOKEN` を使用）、LRCLIB（`build`。曲名・アーティスト名を送信）、embedding API（`build`。曲名・アーティスト名・アルバム名・プレイリスト名から抽出した語・歌詞を送信）、Chroma |
| 備考 | 推薦サービスの同期・構築エンドポイント（`/v1/users/{driver_id}/spotify/sync`、`/v1/track-features/build` ほか）は 410（`INGEST_MOVED_TO_EXTERNAL_PIPELINE`）を返すよう無効化されているが、本スクリプトは同じサービスを直接呼び出すため実行できる。最終変更は `ba2da11`（2026-06-08）で、他のスクリプトより古い。`index`／`build` は曲単位の文書を、推薦時に検索する歌詞チャンクのコレクションと同じ設定のコレクションへ登録する |

##### ⑧ `scripts/gen_env_example.py`（115 行）

| 項目 | 内容 |
|---|---|
| 役割 | 設定クラス `RecommenderCoreSettings` と画面用メタデータ（`settings_meta.py`）から `.env.example` を生成する。`--check` では生成結果と既存ファイルの一致のみを確認する |
| 起動方法 | `uv run python scripts/gen_env_example.py`（書換え）、`uv run python scripts/gen_env_example.py --check`（不一致なら終了コード 1） |
| 処理概要 | ・先頭に生成元と編集禁止の注記を置く<br>・`GROUPS`（12 群）の順に、群名・説明の見出しを出し、各設定項目について表示名（別名、空欄時の代替項目を付記）、説明、「常用值」（例示値と注記）、`# 環境変数名=既定値` を出力する。既定値は `None` を空、真偽値を `true`／`false` とし、記号を含む値は引用符で囲む<br>・最後に「其他组件使用的键」として `EXTERNAL_ENV_KEYS`（推薦サービス自体は読まないキー 8 件）を値なしで出力する<br>・すべての行がコメントであるため、複製しても設定は変わらない<br>・コメントは 88 桁で折り返し、改行は LF で書き出す |
| 出力 | リポジトリ直下の `.env.example`（書換え時） |
| 依存 | `infrastructure/settings.py`（`RecommenderCoreSettings`、`get_project_root()`）、`infrastructure/settings_meta.py`（`EXTERNAL_ENV_KEYS`、`GROUPS`、`UI_META_KEY`） |
| 永続化 | `.env.example` |
| 外部通信 | なし |
| 備考 | 説明文・見出しは `settings_meta.py` 等の記述をそのまま用いるため、生成される `.env.example` のコメントは中国語（簡体字）である。基準コミットで `--check` を実行し、`.env.example` と一致する（終了コード 0）ことを確認した。`.env.local.example`、`.env.openai.example` は生成対象外（手書き）である（4.16 を参照） |

##### ⑨ `scripts/rebuild_vector_index.py`（499 行）

| 項目 | 内容 |
|---|---|
| 役割 | DB 構築ツール（4.15）が作成した歌詞チャンクから、現在の embedding 設定に対応する歌詞コレクションを Chroma に新規構築（または再開）する |
| 起動方法 | `uv run python scripts/rebuild_vector_index.py [--batch-size N] [--max-batches N] [--resume] [--log-level <レベル>]`。`--batch-size` の既定は `EMBEDDING_BATCH_SIZE`、`--max-batches 0` は全件 |
| 処理概要 | ①`CHROMA_HOST` と `CHROMA_COLLECTION`（または `CHROMA_COLLECTION_NAME`）を必須とする ②固定文字列を埋め込んで次元を確認し、`EMBEDDING_DIMENSIONS` が設定されていれば一致を要求する ③コレクションを `get_or_create_collection` で開き、メタデータ（`hnsw:space=cosine`、提供元、モデル、版、次元、プロンプト版）が期待値と異なればエラーとする ④既にベクトルがある場合は `--resume` がなければエラーとする。`--resume` では `music.embeddings` の成功記録から再開位置（最大チャンク ID）を求める ⑤`music.lyrics_chunks` を `music.lyrics`（と最新の `music.tracks` の Spotify 曲 ID）と結合し、空でないチャンクを ID 順にバッチ取得する ⑥バッチごとに埋め込みを作成して Chroma に upsert し、`music.embeddings` に `status='upserted'`（用途 `lyrics_semantic`）を記録する ⑦バッチが失敗した場合は `status='failed'` とエラー文（先頭 2,000 文字）を記録して停止する |
| ベクトル ID | `chroma|コレクション名|名前空間|チャンク ID|モデル|版|プロンプト版` の SHA-256 |
| 出力 | 結果（コレクション名、モデル、版、次元、処理件数、失敗件数、バッチ数、コレクション件数、停止理由）の JSON を標準出力に表示する。失敗があれば終了コード 1、例外時 1、中断時 130 |
| 依存 | `infrastructure/ai/factory.py`（`create_embedding_model`）、`infrastructure/db.py`、`infrastructure/settings.py`、`chromadb` |
| 永続化 | Chroma（指定コレクション）、`music.embeddings`（`ON CONFLICT (chunk_id, model_name, model_version, prompt_version)` で更新） |
| 外部通信 | PostgreSQL、Chroma（HTTP）、embedding API（歌詞チャンクの本文を送信。OpenAI 構成では OpenAI に送信される） |
| ログ出力 | バッチごとの件数と再開位置（チャンク ID）。歌詞本文は出力しない |
| 備考 | README（「Local Models With Ollama」）は、embedding モデルを変えた場合に本スクリプトで新しいコレクションを作り、スモークテストに合格するまで旧コレクションを残すよう記載している |

##### ⑩ `scripts/serve_clap_embeddings.py`（38 行）

| 項目 | 内容 |
|---|---|
| 役割 | CLAP 埋め込みサービス（`tan_recommender.clap_service.api:create_app`、4.10）を uvicorn で起動する |
| 起動方法 | `uv sync --extra clap` の後、`uv run --extra clap python scripts/serve_clap_embeddings.py`、または `clap_start.bat` |
| 処理概要 | リポジトリ直下の `.env` を `python-dotenv` で読み込み（プロセスの環境変数が優先）、`CLAP_SERVICE_HOST`（既定 `127.0.0.1`）、`CLAP_SERVICE_PORT`（既定 8091）で、ワーカー 1 として起動する |
| 依存 | `uvicorn`、`python-dotenv`、追加依存 `clap`（`torch`、`transformers`、`numpy`） |
| 外部通信 | モデル（既定 `laion/larger_clap_general`）がローカルにない場合、初回読込み時に `transformers` の `from_pretrained()` が Hugging Face Hub から取得する |
| 備考 | README によれば、初回要求時のモデル読込みに約 60 秒かかる |

##### ⑪ `scripts/smoke_audio_retrieval.py`（140 行）

| 項目 | 内容 |
|---|---|
| 役割 | LLM を呼ばずに、音声（CLAP）埋め込みと Chroma の検索経路（`SemanticRetriever`）が動作するかを確認する |
| 起動方法 | `uv run python scripts/smoke_audio_retrieval.py [--target-effect <値>] [--limit N] [--lyrics-query <文字列>｜--use-indexed-lyrics-vector]`。`--target-effect` の既定は `refresh_up`（選択肢は `AUDIO_EFFECT_QUERIES` のキー）、`--limit` 既定 5 |
| 処理概要 | ・`AUDIO_RETRIEVAL_ENABLED=true` でなければエラーとする<br>・目標効果に対応する固定の音声クエリ文を CLAP サービスで埋め込む<br>・`--lyrics-query` 指定時は歌詞側も embedding API で埋め込み、融合検索を行う。`--use-indexed-lyrics-vector` 指定時は、歌詞コレクションの先頭 1 件のベクトルをクエリとして用いる<br>・メタデータ補完の上限を 0 にして（DB・Spotify を参照しないため）`retrieve()` を呼ぶ |
| 出力 | 目標効果、クエリ、次元、結果（曲 ID、曲名、アーティスト、スコア、スコア内訳、理由）の JSON |
| 依存 | `application/recommendation_v2/`（`audio_query_adapter`、`models`、`retrieval`）、`infrastructure/ai/factory.py`、`chromadb` |
| 永続化 | なし |
| 外部通信 | CLAP サービス、embedding API（`--lyrics-query` 指定時）、Chroma（読取り） |
| 備考 | 他のスクリプトと異なり `src/` を `sys.path` に追加しないため、パッケージがインストールされた環境（`uv run`）で実行する必要がある。`SemanticRetriever` の非公開属性 `_metadata_enrichment_limit` を直接書き換えている。対応するテストはない |

##### ⑫ `recommender_start.bat`（6 行）

| 項目 | 内容 |
|---|---|
| 役割 | 推薦サービス本体を起動する |
| 処理内容 | bat のあるディレクトリ（リポジトリ直下）に移動し、`uv run python -m uvicorn tan_recommender.app.main:app --host 127.0.0.1 --port 18090 --reload --reload-include .env` を実行する。終了後は `pause` で待機する |
| 備考 | 開発用の自動再読込み（`--reload`）付きで起動し、ソースと `.env` の変更で自動的に再起動する。README の起動コマンドには `--reload-include .env` がない |

##### ⑬ `clap_start.bat`（6 行）

| 項目 | 内容 |
|---|---|
| 役割 | CLAP 埋め込みサービスを起動する |
| 処理内容 | リポジトリ直下に移動し、`uv run --extra clap python scripts\serve_clap_embeddings.py` を実行する。終了後は `pause` で待機する |

##### ⑭ `start_llama_server_vulkan.bat`（43 行）

| 項目 | 内容 |
|---|---|
| 役割 | llama.cpp の `llama-server.exe`（Vulkan 版）で、OpenAI 互換の LLM サーバーを起動する |
| 処理内容 | ①bat と同じディレクトリの `llama-server.exe` と、bat 内に固定したモデルファイル（`Qwen3-4B-Instruct-2507-Q4_K_M.gguf`）の存在を確認し、なければエラー表示して終了コード 1 ②`--host 127.0.0.1 --port 8080 --alias qwen3-4b-instruct-2507 --n-gpu-layers 99 --ctx-size 4096` で起動する ③終了コードを表示して `pause` する |
| 備考 | リポジトリ内では動作せず、llama.cpp の展開先に複製して使う。モデルのパスは特定の開発端末の利用者フォルダ（`C:\Users\TAN Develop 03\...`）を指す絶対パスで固定されており、環境ごとに書き換える必要がある。`.env.local.example` のコメントアウトされた代替設定（`LLM_PROVIDER=openai_compatible`、`LLM_BASE_URL=http://127.0.0.1:8080/v1`、`LLM_MODEL=qwen3-4b-instruct-2507`）と対応する |

##### ⑮ `docker-compose.llm.yml`（24 行）

| 項目 | 内容 |
|---|---|
| 役割 | 完全ローカル構成で LLM（クエリ改写）と embedding を提供する Ollama コンテナの定義 |
| 内容 | サービス `ollama`：イメージ `${OLLAMA_IMAGE:-ollama/ollama:0.13.3}`、コンテナ名 `tan-ollama`、`restart: unless-stopped`、ポート `127.0.0.1:11434:11434`、環境変数 `OLLAMA_CONTEXT_LENGTH=4096`、`OLLAMA_KEEP_ALIVE=30m`、`OLLAMA_MAX_LOADED_MODELS=2`、`OLLAMA_NUM_PARALLEL=1`、`OLLAMA_NO_CLOUD=1`、名前付きボリューム `ollama_models`（`/root/.ollama`、モデルの保存先）、ヘルスチェック `ollama list`（15 秒間隔） |
| 起動方法 | `docker compose -f .\docker-compose.llm.yml up -d`。モデルは `docker compose -f .\docker-compose.llm.yml exec ollama ollama pull qwen3:4b-instruct`、`… ollama pull qwen3-embedding:4b` で取得する（README、`.env.local.example`） |
| 外部通信 | イメージ取得時の Docker Hub、モデル取得時の Ollama のモデル配布元。`OLLAMA_NO_CLOUD=1` によりクラウドモデルは無効化される |
| 備考 | GPU の割当て指定はなく、README も「CPU-only Ollama container」と記載している。`OLLAMA_IMAGE` は Compose が実行ディレクトリの `.env` から読み、推薦サービス自体は読まない（`.env.example` の「其他组件使用的键」） |

---

#### (3) 本パッケージが取り扱うデータ

| データ | 区分 | 取扱いスクリプト | 保存先・出力先 | 備考 |
|---|---|---|---|---|
| 運転者 ID（既定 `driver_001`）、状態・嗜好・運転状況の固定値 | 試験用の固定値 | `contract_smoke.py`、`contract_smoke_strict.py`、`decide_latency_probe.py`、`feature_builder_runner.py` | 標準出力。推薦サービス側の DB（推薦・フィードバックの記録） | スクリプト内の固定値または引数。実在の個人のデータではないが、本番 DB に記録される |
| 推薦応答・診断情報（推薦曲、`trace`、ダッシュボード要約、Chroma の行） | 運用情報／利用履歴 | `contract_smoke*.py`、`decide_latency_probe.py` | 標準出力 | 厳格版の診断では `GET /v1/debug/dashboard/summary?driver_id=…` の応答をそのまま表示する |
| 再生効果（`oriented_gain`、評価、ベースライン帯） | 生体由来データ（集計値） | `effect_score_replay.py`、`export_audio_evaluation_samples.py` | 標準出力（集計値のみ）／`--output` の JSON（曲ごとの利得） | 運転者 ID は出力しない |
| 推薦時のクエリベクトル（歌詞・音声）と `context_id` | 運転状況（派生データ） | `export_audio_evaluation_samples.py`、`evaluate_audio_retrieval.py` | `--output`／`--capture` の JSON | 運転者の状態・運転状況から生成した検索文のベクトル。`--capture` ではベクトルを除いて保存する |
| 運転者の視聴履歴・保存曲・プレイリスト・上位曲 | 個人の嗜好／利用履歴 | `feature_builder_runner.py`（`sync`） | `music_track_catalog`、`music_user_track_event`、`music_user_track_score` | Spotify Web API から取得する |
| Spotify アクセストークン | 認証情報・トークン | `feature_builder_runner.py`（`sync`） | 保存しない（`music_spotify_token` または `SPOTIFY_TOKEN` から読む） | |
| 歌詞チャンク本文、曲名・アーティスト名、プレイリスト名から抽出した語 | 一般情報（第三者の著作物を含む）／個人の嗜好（プレイリスト名） | `rebuild_vector_index.py`、`feature_builder_runner.py` | Chroma、`music.embeddings`、`music_track_feature` | embedding API に送信する。OpenAI 構成では社外（OpenAI）に送信される |
| CLAP の音声クエリ文 | 一般情報 | `smoke_audio_retrieval.py` | 保存しない | 目標効果ごとの固定文 |
| `.env` の設定値 | 運用情報 | `gen_env_example.py`、`serve_clap_embeddings.py` | `.env.example`（既定値と説明のみ） | `gen_env_example.py` は設定クラスの既定値のみを出力し、`.env` の値は読まない |
| 開発端末の利用者フォルダ名 | 実行環境の識別子 | `start_llama_server_vulkan.bat` | bat ファイル内 | モデルの絶対パスに含まれる |

- 認証情報：スクリプトは `.env` の設定（DB 接続文字列、API キー）を `RecommenderCoreSettings` 経由で使用するが、表示・ファイル出力はしない。
- ログ出力：`rebuild_vector_index.py` のみ標準ロギングでバッチ件数・再開位置・例外を出力する。他は標準出力への結果表示のみである。

#### (4) 関連テスト・検証ツール
- `tests/unit/test_audio_evaluation_cli.py`（5 件）：`evaluate_audio_retrieval.py` を読み込み、読取り専用ストアの使用と検索件数、接続前の入力検証、コレクション利用不可時の失敗、モデル・DB なしでの再評価、入力ファイルの上書き拒否を検証する
- `tests/unit/test_audio_evaluation_export.py`（2 件）：`export_audio_evaluation_samples.py` の出力が評価器の入力として受理されること、次元の異なるベクトルを拒否することを検証する
- `tests/unit/test_env_examples.py`（4 件。うち 2 件は `.env.*.example` ごとにパラメータ化）：`gen_env_example.py` の生成結果と `.env.example` の一致を検証する（4.16 を参照）
- `tests/integration/test_disabled_endpoints.py`（3 件）：スモークテストが確認する 3 つの無効化エンドポイント（410）をサーバー内で検証する
- `tests/unit/test_effect_score_service.py`（16 件）：`effect_score_replay.py` が呼ぶ `EffectScoreService.replay()` を検証する（スクリプト自体のテストはない）
- `tests/unit/test_clap_embeddings_api.py`（4 件）：`serve_clap_embeddings.py` が起動する CLAP サービスの API を検証する（4.10 を参照）
- `contract_smoke.py`、`contract_smoke_strict.py`、`decide_latency_probe.py`、`smoke_audio_retrieval.py`、`rebuild_vector_index.py`、`feature_builder_runner.py`、bat ファイル、`docker-compose.llm.yml` を対象とするテストはない

---

### 4.13 テストコード：`tests/`

#### (1) パッケージ概要

| 項目 | 内容 |
|---|---|
| 目的 | 推薦サービス（`src/tan_recommender/`）の関数・API・スキーマ・設定について、pytest による単体テスト、結合テスト、契約テスト、スモークテストを提供する |
| ファイル数／行数 | 44 ファイル／6,581 行（テストファイル 39、補助ファイル 3、README 2）。テスト関数 348 件、パラメータ化による展開後の実行ケース 868 件 |
| 最終変更コミット | `0bf75d3`（2026-10-13） |
| 呼び出し元 | pytest（リポジトリルートで `.venv\Scripts\python.exe -m pytest tests`）。`tests/pytest.ini` が設定ファイルとなり、`tests/conftest.py` が `src/` を import パスに加える。`tests/` 以下に `__init__.py` はない |
| 永続化先 | 原則なし（DB・Chroma への書込みは模擬オブジェクトに置き換える）。例外として、`integration/test_recommendations_api.py` のフィードバックのテスト 2 件は書込みを模擬せず、`.env` の `DATABASE_URL` の DB へ書込みを試みる。`unit/test_audio_evaluation_cli.py` は pytest の一時ディレクトリにレポートを書き出す |
| 外部通信 | テスト自体は外部サービスの稼働を前提としない。ただし、被試験コードがオブジェクトの生成時やフィードバック記録時に、`.env` の接続先（Chroma、PostgreSQL、LLM）への接続を試みる箇所がある（第 9 章 9.6 を参照） |
| 主な設定 | `tests/pytest.ini`（`asyncio_mode = auto` ほか）。`get_settings()` と `RecommenderCoreSettings` はリポジトリルートの `.env` を実行ディレクトリにかかわらず読み込むため、一部のテストの結果は `.env` の内容に依存する |

テストの構成は次のとおりである。

| ディレクトリ | ファイル数 | テスト関数 | 実行ケース数 | 内容 |
|---|---|---|---|---|
| `contract/` | 1 | 11 | 19 | `/v1/recommendations/decide` の要求・応答の契約（TAN_mimamori との互換性） |
| `integration/` | 5 | 23 | 31 | FastAPI の `TestClient` による API の結合テスト |
| `smoke/` | 1 | 1 | 1 | アプリケーションの import 可否 |
| `unit/` | 32 | 313 | 817 | モジュール単位のテスト |
| 合計 | 39 | 348 | 868 | |

---

#### (2) ファイル別説明

##### ① `README.md`（65 行）

テストスイートの説明（中国語）である。前提条件（`pip install -e ".[dev]"`）、実行方法（リポジトリルートで `pytest tests/`）、ディレクトリ構成、11 ファイルとテスト計画（`TAN_mimamori/docs/test_plan_zh.md`）の番号（B-U-01〜B-C-01）の対応表、模擬化の方針、備考（検証エラーは HTTP 422、`candidate_source` は `Literal` の列挙型）を記載し、過去の実行報告 `docs/archive/validation/test-report-2026-06-16.md` へリンクしている。

- 対応表には 39 テストファイルのうち 11 ファイルのみが掲載されている。
- 「外部依存（Chroma / OpenAI / Spotify / PostgreSQL）はすべて mock 化されている」と記載しているが、`integration/test_recommendations_api.py` のフィードバックのテスト 2 件は記録処理を模擬していない（⑪を参照）。

##### ② `README.ja.md`（65 行）

①の日本語訳である。構成と内容は①と同じである。

##### ③ `conftest.py`（17 行）

リポジトリルートの `src/` が `sys.path` になければ先頭に追加する。editable インストールをしていない状態でもテストを実行できるようにするためである。fixture の定義はない。

##### ④ `builders.py`（148 行）

| 項目 | 内容 |
|---|---|
| 役割 | テストデータの生成関数をまとめる。各テストファイルから `from builders import ...` で読み込まれる |
| 主要な公開要素 | ・`make_decide_request()`：`RecommendationDecideRequest`（運転者 `driver_001`、目標効果 `calm_down`、イベント `stress_high`、件数 3、許可ソース 3 種、嗜好ジャンル `jazz`／`lofi` などの既定値。キーワード引数で一部を変更できる）<br>・`make_retrieved_candidate()`：`RetrievedCandidate`（曲 `spotify:track:001`、タイトル `Evening Drive` など）<br>・`make_rerank_result()`：`RerankResult`<br>・`make_feedback_request()`：`RecommendationFeedbackRequest`（操作 `accept`、観測時刻 30 秒、状態変化量）<br>・`make_vector_match()`：`VectorMatch`（類似度は `1 - distance` を 0〜1 に丸めた値） |
| 依存 | `application/recommendation_v2/models.py`、`reranker.py`、`infrastructure/vector_store/chroma_store.py`、`schemas/recommender_service_models.py` |

##### ⑤ `pytest.ini`（8 行）

pytest の設定である。`asyncio_mode = auto`（非同期テストに印がなくても実行する）、`testpaths = .`、`python_files = test_*.py`、`python_functions = test_*`、`addopts = -ra`（成功以外の結果の要約を表示）を指定する。各非同期テストにも `@pytest.mark.asyncio` が付いており、この設定が読まれなくても動作するようにしてある（コメントによる）。

##### ⑥ `contract/test_decide_contract.py`（191 行）

| 項目 | 内容 |
|---|---|
| 被検証対象 | `schemas/recommender_service_models.py` の `RecommendationDecideRequest`、`RecommendationDecideResponse`、`InterventionContext` |
| テスト数 | 11（実行ケース 19） |
| 確認内容 | ・要求が旧来の許可ソース `item_cf` を受け付けること<br>・`candidate_policy` 省略時に件数 3、`event_type` 省略時に `manual_request` となること<br>・応答の `candidate_source` は既知の 4 値（`item_cf`、`cf_seed_fallback`、`spotify_search_fallback`、`none`）のみ受け付け、未知の値（`graph_rag_v2`）は検証エラーとすること<br>・介入文脈（`intervention_context`）は任意項目で、省略時は `None`、除外曲は空リストとなること。完全な介入文脈を受け付けること<br>・`InterventionContext` の既定値（空リスト、0、`None`）と、範囲外の値（試行番号 0、Fusion 平均 5.5／0.5、目標までの距離 −0.1／4.1、残り試行 −1）の拒否<br>・前回結果の語彙（`achieved`、`improving`、`plateau`、`worsening`、`unknown`）を受け付け、それ以外（`regressing`）を拒否すること |
| 外部依存 | なし |

##### ⑦ `integration/test_disabled_endpoints.py`（37 行）

| 項目 | 内容 |
|---|---|
| 被検証対象 | `app/main.py` の `POST /v1/users/{driver_id}/spotify/sync`、`POST /v1/debug/users/{driver_id}/spotify/sync`、`POST /v1/track-features/build` |
| テスト数 | 3 |
| 確認内容 | 3 つのエンドポイントがいずれも 410 を返し、`detail.code` が `INGEST_MOVED_TO_EXTERNAL_PIPELINE` であること |
| 外部依存 | `app/main.py` の import 時に、モジュール変数として推薦サービス等が生成される（9.6 を参照） |

##### ⑧ `integration/test_effect_outcome_api.py`（199 行）

| 項目 | 内容 |
|---|---|
| 被検証対象 | `app/main.py` の `POST /v1/recommendations/effect-outcome` と `GET /v1/debug/effect-outcomes`、`schemas/recommender_service_models.py` の `RecommendationEffectOutcomeRequest` |
| テスト数 | 7（実行ケース 15） |
| 確認内容 | ・正常な効果結果を受け付け、記録処理へ `metadata` を含めて引き渡すこと<br>・再送時に `duplicate` を返すこと<br>・記録処理が `OperationalError` を送出した場合に 503（`EFFECT_OUTCOME_STORAGE_UNAVAILABLE`、メッセージに `idempotent` を含む）を返すこと<br>・契約違反の 9 パターン（未知の評価、Fusion 範囲外の平均、範囲外の `oriented_gain`・`coverage_ratio`、未知の目標効果、空の ID・ルール版、負の `skip_at_ms`）を 422 とし、記録処理を呼ばないこと<br>・Fusion が得られない最小限の `unknown` の結果を受け付けること<br>・デバッグ一覧が総件数、評価の分布、ベースライン帯の統計を返すこと。`limit` の範囲外（0、9999）を 422 とすること |
| 外部依存 | なし（記録処理とリポジトリの各メソッドを `AsyncMock` に置き換える） |
| 備考 | 模擬オブジェクトは `monkeypatch` を使わず `app/main.py` のモジュール変数の属性を直接置き換えており、テスト終了後も元に戻さない |

##### ⑨ `integration/test_effect_scores_api.py`（148 行）

| 項目 | 内容 |
|---|---|
| 被検証対象 | `app/main.py` の `GET /v1/debug/effect-scores`（間接的に `application/recommendation_v2/effect_scoring.py` の `build_statistics()`、`score_candidates()`） |
| テスト数 | 6 |
| 確認内容 | ・指定した曲ごとに、曲・アーティスト・ジャンルの 3 層の内訳を含むスコアを返すこと<br>・適用中のパラメータ（期間、半減期、縮小係数、評価閾値、層ごとの事前重み、探索係数など 11 項目）を応答に含めること<br>・トレースに期間内の件数、採点件数、評価の分布、残差化による評価の変化、ベースライン帯を含めること<br>・曲の指定がない場合に空のリストを返すこと<br>・`driver_id` を省略できること<br>・推薦の判定処理（`decide`）を呼ばないこと |
| 外部依存 | なし（`EffectScoreService.score()` を `AsyncMock` に置き換える） |
| 備考 | ⑧と同様に、モジュール変数の属性を直接置き換えて元に戻さない（`recommendation_service.decide` も置き換える） |

##### ⑩ `integration/test_healthz.py`（18 行）

| 項目 | 内容 |
|---|---|
| 被検証対象 | `app/main.py` の `GET /healthz` と `FastAPI` のタイトル |
| テスト数 | 2 |
| 確認内容 | ステータス 200 と `{"status": "ok"}` を返すこと。アプリケーションのタイトルが `EOS Music Recommender Service` であること |
| 外部依存 | なし（`app/main.py` の import 時の処理は 9.6 を参照） |

##### ⑪ `integration/test_recommendations_api.py`（123 行）

| 項目 | 内容 |
|---|---|
| 被検証対象 | `app/main.py` の `POST /v1/recommendations/decide` と `POST /v1/recommendations/feedback`、`compatibility/api_compat/recommendation_service.py`、`application/recommendation_v2/feedback_recorder.py` |
| テスト数 | 5 |
| 確認内容 | ・`decide`：模擬の応答がそのまま返ること。必須項目（`state_summary`）の欠落と未知の目標効果を 422 とすること<br>・`feedback`：`accept` を `LIKE`、`manual_change` を `DISLIKE` に変換して返すこと |
| 外部依存 | `decide` の 3 件は `recommendation_service.decide` を `monkeypatch` で置き換える。`feedback` の 2 件は置き換えを行わず、`FeedbackRecorder` が `.env` の `DATABASE_URL` の DB に `music_user_track_event` と `music_recommendation_feedback` への書込みを試みる。接続に失敗しても例外は記録処理の内部で握りつぶされ（結果は `duplicate`）、テストは `mapped_action` のみを確認するため期待結果は変わらない。DB に接続できた場合は実際に行が書き込まれる |

##### ⑫ `smoke/test_imports.py`（5 行）

| 項目 | 内容 |
|---|---|
| 被検証対象 | `app/main.py` |
| テスト数 | 1 |
| 確認内容 | `app` を import でき、タイトルが `EOS Music Recommender Service` であること |
| 外部依存 | なし（import 時の処理は 9.6 を参照） |

##### ⑬ `unit/test_ab_bucketing.py`（242 行）

| 項目 | 内容 |
|---|---|
| 被検証対象 | `application/recommendation_v2/ab_bucketing.py`、`orchestrator.py`（音声検索の A/B 割当ての配線） |
| テスト数 | 16 |
| 確認内容 | ・同じキーは常に同じ群になること。キーがない場合は `control`<br>・比率 1.0／0.0 は全件が `treatment`／`control`。範囲外の比率は丸めること<br>・名前空間が空の場合の割当てが、切り出し前の計算（SHA-256 の先頭 4 バイト）と一致すること<br>・名前空間の異なる 2 つの実験の割当てが独立であること（一致率 0.3〜0.7）、比率 0.25 でおおむね 20〜30% が `treatment` となること<br>・キーの選択順位（介入 ID → `context_id` → 運転者 ID）と、同じ介入の各試行が同じ群になること<br>・推薦の判定で、音声検索の全体スイッチがオフ、または音声の重みが 0 の場合は `control` となり音声の埋め込みを要求しないこと。A/B なしで全体スイッチがオンなら全件 `treatment` となること<br>・検索スナップショットに要求ごとの群と音声設定が記録されること |
| 外部依存 | `RecommendationOrchestrator` を生成する（9.6 を参照）。検索・再ランキング・スナップショット記録は `AsyncMock` に置き換える |

##### ⑭ `unit/test_ai_providers.py`（116 行）

| 項目 | 内容 |
|---|---|
| 被検証対象 | `infrastructure/ai/openai_compatible_chat.py`、`openai_compatible_embedding.py` |
| テスト数 | 4 |
| 確認内容 | ・チャットが `/v1/chat/completions` に送られ、API キーがない場合は `Authorization` ヘッダーを付けないこと。キーがある場合は `Bearer` を付けること<br>・埋め込みの応答を `index` の順に並べ直すこと<br>・次元数が設定と異なる場合に `dimension mismatch` の例外とすること |
| 外部依存 | なし（`httpx.MockTransport` で応答を返す） |

##### ⑮ `unit/test_audio_evaluation.py`（89 行）

| 項目 | 内容 |
|---|---|
| 被検証対象 | `application/recommendation_v2/audio_evaluation.py` の `evaluate()`、`EvaluationSample`、`RecallHit` |
| テスト数 | 8（実行ケース 11） |
| 確認内容 | ・歌詞のみ（ベースライン）と融合（ハイブリッド）の順位、順位変化、歌詞スコアの分散（チャンクの重複除去後）、過去の効果の網羅率を算出すること<br>・音声の結果がない標本を比較成功として扱わないこと<br>・融合で片方にない曲の 0 点と、実際の類似度 0 を区別すること<br>・音声の重み 0 で結果がベースラインと一致すること<br>・件数が上位 k 件に満たない標本を集計から除くこと<br>・不正なスコア（NaN、無限大、−0.1、1.1）、重複した標本、空のデータセットを拒否すること |
| 外部依存 | なし |

##### ⑯ `unit/test_audio_evaluation_cli.py`（122 行）

| 項目 | 内容 |
|---|---|
| 被検証対象 | `scripts/evaluate_audio_retrieval.py`（`importlib` でファイルから読み込む） |
| テスト数 | 5（実行ケース 7） |
| 確認内容 | ・ベクトル検索が読取り専用のストアを使い、推薦の判定と同じ算出式による候補数（`max(40, max(30, 件数 × 10) × 6)`。件数 10 で 600）で歌詞と音声の両方を検索すること<br>・モデル名・次元数の不一致、または厳格検証が無効の場合に、接続前に `ValueError` とすること<br>・コレクションが利用できない場合に評価を失敗させること<br>・保存済みの検索結果からの再評価が、設定・モデル・DB なしで動作すること（`docs/evaluation/audio-retrieval-example.json` を入力とする）<br>・入力ファイルを上書きする指定を終了コード 2 で拒否すること |
| 外部依存 | なし（`ChromaTrackVectorStore` と `get_settings` を `monkeypatch` で置き換える）。`docs/evaluation/audio-retrieval-example.json` を読み、pytest の一時ディレクトリにレポートを書く |

##### ⑰ `unit/test_audio_evaluation_export.py`（71 行）

| 項目 | 内容 |
|---|---|
| 被検証対象 | `scripts/export_audio_evaluation_samples.py` の `build_payload()`（`importlib` でファイルから読み込む） |
| テスト数 | 2 |
| 確認内容 | 出力したデータが評価用モデル（`EvaluationSample`）として読み込めること、コレクション設定と過去の効果が含まれること。ベクトルの次元数が設定と異なる行を拒否すること |
| 外部依存 | なし（DB を読む関数は呼ばない） |

##### ⑱ `unit/test_audio_query_adapter.py`（21 行）

| 項目 | 内容 |
|---|---|
| 被検証対象 | `application/recommendation_v2/audio_query_adapter.py` |
| テスト数 | 2 |
| 確認内容 | 目標効果 `calm_down`／`refresh_up` に対して、定義済みの音声検索文（`calm`・`slow tempo`／`energetic`・`driving percussion` を含む）を返すこと |
| 外部依存 | なし |

##### ⑲ `unit/test_candidate_filter.py`（150 行）

| 項目 | 内容 |
|---|---|
| 被検証対象 | `application/recommendation_v2/filters.py` の `CandidateFilter` |
| テスト数 | 15 |
| 確認内容 | ・同一アーティストを上限 2 件に絞ること。アーティスト名は先頭のアーティストを小文字で比較し、空の場合は `unknown` として扱うこと<br>・除外指定した曲（再生済みの曲）を除くこと。除外指定がない場合は入力をそのまま返すこと<br>・介入中の多様性制約（アーティストごとに 1 件、ジャンルごとに 2 件。ジャンル情報のない曲や新しいジャンルを含む曲は制限しない）<br>・介入中の制約で件数が不足する場合は通常の上限まで緩和し、足りている場合は緩和しないこと。介入でない場合はジャンルを制限しないこと |
| 外部依存 | なし。ただし上限値は `get_settings()` から読むため、`.env` の `RECOMMENDER_MAX_PER_ARTIST` と `RECOMMENDER_INTERVENTION_MAX_PER_GENRE` が既定値（2）であることを前提とする |

##### ⑳ `unit/test_chroma_collection_config.py`（68 行）

| 項目 | 内容 |
|---|---|
| 被検証対象 | `infrastructure/vector_store/chroma_store.py` の `lyrics_collection_config()`、`audio_collection_config()`、`expected_collection_metadata()`、`collection_metadata_mismatches()` |
| テスト数 | 5 |
| 確認内容 | ・歌詞コレクション名の決定順（`CHROMA_COLLECTION` → `CHROMA_COLLECTION_NAME` → 既定値 `track_features_v1`）<br>・埋め込みモデル名に旧設定（`OPENAI_EMBEDDING_MODEL`）を代替として使うこと<br>・音声コレクションの設定値（既定のモデル `laion/larger_clap_general`）<br>・期待するコレクションのメタデータ（6 項目）と、不一致項目の列挙 |
| 外部依存 | なし（設定は引数のみから作り、`.env` を読まない） |

##### ㉑ `unit/test_chroma_model_consistency.py`（147 行）

| 項目 | 内容 |
|---|---|
| 被検証対象 | `infrastructure/vector_store/chroma_store.py` の `ChromaTrackVectorStore` |
| テスト数 | 5 |
| 確認内容 | ・厳格検証時は名前空間で絞り込んだ検索が空でも、絞り込みなしの検索に切り替えないこと。旧来の動作（厳格検証なし）では切り替えること<br>・問合せベクトルの次元数の不一致を拒否すること<br>・厳格検証時に既存コレクションのメタデータが異なる場合、ストアを無効にしてエラーログを出すこと<br>・読取り専用のストアは存在しないコレクションを作成しないこと |
| 外部依存 | なし（`chromadb.HttpClient` と `get_settings` を置き換える） |

##### ㉒ `unit/test_clap_embeddings_api.py`（80 行）

| 項目 | 内容 |
|---|---|
| 被検証対象 | `clap_service/api.py` の `create_app()`、`load_config()` |
| テスト数 | 4 |
| 確認内容 | ・`POST /v1/embeddings` が OpenAI 互換の形式で応答すること<br>・API キー設定時の認証（401）、モデル名・次元数の不一致（400）<br>・`GET /healthz` がモデルを読み込まずにモデル名・次元数・読込み状態を返すこと<br>・`CLAP_SERVICE_*` が未設定の場合に `AUDIO_EMBEDDING_*` の値を使い、`CLAP_SERVICE_API_KEY` があればそれを優先すること |
| 外部依存 | なし（CLAP モデルは読み込まず、模擬のランタイムを使う） |

##### ㉓ `unit/test_db_viewer_redaction.py`（102 行）

| 項目 | 内容 |
|---|---|
| 被検証対象 | `application/dashboard/db_viewer_service.py` の `DbViewerService.list_table_rows()` |
| テスト数 | 2 |
| 確認内容 | `music_spotify_token` テーブルの行では `access_token` と `refresh_token` を伏字に置き換え（リフレッシュトークンが空の場合は空のまま）、他の列はそのまま返すこと。他のテーブルの行は変更しないこと |
| 外部依存 | なし（`get_engine` を置き換え、`__init__` を経由せずに生成して Chroma に接続しない） |

##### ㉔ `unit/test_effect_outcome_recorder.py`（229 行）

| 項目 | 内容 |
|---|---|
| 被検証対象 | `application/recommendation_v2/effect_outcome_recorder.py`、`infrastructure/repositories/track_effect_event_repository.py` の `event_key_for()`・`baseline_band_of()`、`schemas/recommender_service_models.py` の `RecommendationEffectOutcomeRequest` |
| テスト数 | 17（実行ケース 24） |
| 確認内容 | ・イベントキーが再生セッション ID から `outcome:<ID>` として作られること<br>・ベースライン帯がベースライン平均の丸め（銀行型丸め）で 1〜5 に収まること。平均がない場合は `None`<br>・新規は `accepted`、再送は `duplicate` を返すこと。応答メッセージが「まだ順位付けに使わない」旨を示すこと。`unknown`／`discarded` は保存するが学習信号にならない旨を示すこと<br>・保存の失敗を例外として呼出し元へ伝えること<br>・契約（評価の語彙、Fusion 範囲、`oriented_gain`・`coverage_ratio` の範囲、空の ID、未知の目標効果）の検証と、任意項目の既定値 |
| 外部依存 | なし（リポジトリは模擬クラス） |

##### ㉕ `unit/test_effect_score_service.py`（321 行）

| 項目 | 内容 |
|---|---|
| 被検証対象 | `application/recommendation_v2/effect_score_service.py` の `EffectScoreService`、`build_params()`、`infrastructure/repositories/effect_score_repository.py` の `_as_list()` |
| テスト数 | 16（実行ケース 22） |
| 確認内容 | ・ジャンルの JSON 値の正規化（`None`、リスト、JSON 文字列、不正値）<br>・設定した集計期間で効果イベントを取得すること。効果の根拠となった曲の属性も取得すること<br>・候補ごとに 1 件のスコアとトレースを返すこと。トレースのベースライン帯の残差化の有無、採点対象外の件数<br>・履歴がない場合に効果・探索ボーナスとも 0 となること<br>・再評価（replay）が既定で全期間を読み、期間外のイベントも評価に含めること。閾値の変更で評価が変わること<br>・設定値から `EffectScoringParams` への変換と、既定値（期間 30 日、半減期 10 日など） |
| 外部依存 | なし（リポジトリは模擬クラス）。`build_params()` のテストは `RecommenderCoreSettings` を生成するため、リポジトリルートの `.env` を読み込む |

##### ㉖ `unit/test_effect_scoring.py`（619 行）

| 項目 | 内容 |
|---|---|
| 被検証対象 | `application/recommendation_v2/effect_scoring.py` |
| テスト数 | 45（実行ケース 56） |
| 確認内容 | ・アーティストのキーが再ランキングの分類と一致すること<br>・ベースライン帯の統計（目標効果・帯ごとの集計、スキップ・`unknown` の除外）と残差化（帯の平均の差引き、件数の下限、帯がない場合・目標効果をまたぐ場合の扱い）<br>・残差による評価（閾値、残差化による評価の変化、スキップの扱い、採点対象外の評価）<br>・時間減衰（半減期で半分、期間外で 0、未来の時刻で 1 を超えないこと）<br>・縮小推定、曲 → アーティスト → ジャンルの層の代替、個人の根拠と全体の事前分布の切替え、新しい根拠の優先<br>・探索ボーナス（未観測の曲が最大、根拠の増加で縮小、履歴がない場合は 0、係数への比例）<br>・一括採点、層ごとのトレース、評価の分布と評価の変化の集計 |
| 外部依存 | なし |

##### ㉗ `unit/test_env_examples.py`（73 行）

| 項目 | 内容 |
|---|---|
| 被検証対象 | `.env.example`、`.env.*.example`、`scripts/gen_env_example.py`（`importlib` でファイルから読み込む）、`infrastructure/settings.py`、`infrastructure/settings_meta.py` |
| テスト数 | 4（実行ケース 6） |
| 確認内容 | ・`.env.example` が `scripts/gen_env_example.py` の生成結果と一致すること<br>・`.env.example` がすべての設定項目をコメントとして列挙し、値を 1 つも設定していないこと<br>・`.env.local.example`、`.env.openai.example` が既知のキー（設定項目と外部キー）のみを使い、その値で設定の検証に通ること |
| 外部依存 | なし（リポジトリのファイルを読むのみ） |

##### ㉘ `unit/test_feedback_compat.py`（66 行）

| 項目 | 内容 |
|---|---|
| 被検証対象 | `compatibility/api_compat/recommendation_service.py` の `RecommendationServiceCompat` |
| テスト数 | 3（実行ケース 5） |
| 確認内容 | 操作種別の変換（`accept`→`LIKE`、`manual_change`→`DISLIKE`、`skip`→`SKIP`）と、記録結果（`duplicate`）の引継ぎ。`decide()` が推薦の統括処理へ委譲すること |
| 外部依存 | `RecommendationServiceCompat` の生成時に `RecommendationOrchestrator` を生成する（9.6 を参照）。記録処理と判定処理は `AsyncMock` に置き換える |

##### ㉙ `unit/test_feedback_recorder.py`（58 行）

| 項目 | 内容 |
|---|---|
| 被検証対象 | `application/recommendation_v2/feedback_recorder.py` の `FeedbackRecorder` |
| テスト数 | 3 |
| 確認内容 | 新規のフィードバックでは操作履歴を追加して嗜好スコアを再計算し、`accepted` を返すこと。重複時は再計算せず `duplicate` を返すこと。重複時もフィードバックの明細は記録すること |
| 外部依存 | なし（リポジトリの各メソッドを `AsyncMock` に置き換える） |

##### ㉚ `unit/test_local_model_settings.py`（51 行）

| 項目 | 内容 |
|---|---|
| 被検証対象 | `infrastructure/settings.py` の `RecommenderCoreSettings` |
| テスト数 | 2 |
| 確認内容 | `LLM_*`・`EMBEDDING_*` の設定が旧来の `OPENAI_*` より優先されること。新しい設定がない場合は `OPENAI_*` が代替として使われること |
| 外部依存 | なし（`_env_file=None` で `.env` を読まない。環境変数の一部は `monkeypatch` で消す） |

##### ㉛ `unit/test_orchestrator.py`（362 行）

| 項目 | 内容 |
|---|---|
| 被検証対象 | `application/recommendation_v2/orchestrator.py` の `RecommendationOrchestrator`、`_confidence_from_score()` |
| テスト数 | 25 |
| 確認内容 | ・信頼度の算出（件数 0 またはスコアなしで 0.55、`0.55 + スコア × 0.4`、上限 0.95）<br>・候補取得元の選択（`item_cf`、`cf_seed_fallback`）、意味検索が許可されない場合・検索結果が空の場合の縮退応答（`none`、`degraded`、`fallback_reason`）<br>・検索件数（`max(30, 件数 × 10)`）、件数への切詰め、応答項目の対応付け<br>・再ランキング適用時の戦略名（`CHROMA_RAG_RERANKED`／`CHROMA_RAG_TOP_N`）、再ランキングへの引数（運転者 ID、`context_id`、介入文脈）<br>・曲カタログへの登録が切詰め後の候補のみで、`Unknown` の候補は登録しないこと<br>・段階ごとの所要時間がトレースに記録され、ログ（`decide latency`）が 1 行出力されること<br>・介入時の再生済み曲の除外（再ランキング前）、多様性制約の強化と緩和、トレースへの再推薦情報の記録。通常の判定ではこれらが発生しないこと |
| 外部依存 | `RecommendationOrchestrator` を生成する（9.6 を参照）。文脈構築、検索、再ランキング、カタログ登録、スナップショット記録は `AsyncMock` に置き換える |

##### ㉜ `unit/test_query_snapshot.py`（144 行）

| 項目 | 内容 |
|---|---|
| 被検証対象 | `application/recommendation_v2/orchestrator.py`（問合せスナップショットの記録）、`infrastructure/repositories/recommendation_query_snapshot_repository.py` |
| テスト数 | 5 |
| 確認内容 | ・`treatment` の問合せで、歌詞・音声の問合せ文とベクトル、名前空間、コレクション名を記録し、構造化した元の文脈（`raw_context_text`）は記録しないこと<br>・検索結果が空でも問合せを記録すること<br>・`control` では音声の項目を空にすること<br>・スナップショットの設定がオフの場合は記録しないこと<br>・リポジトリが DB の障害を握りつぶして `False` を返すこと |
| 外部依存 | `RecommendationOrchestrator` を生成する（9.6 を参照）。リポジトリのテストは `get_engine` を例外を送出する関数に置き換える |

##### ㉝ `unit/test_query_snapshot_schema_consistency.py`（61 行）

| 項目 | 内容 |
|---|---|
| 被検証対象 | `sql/schema.sql`、`alembic/versions/20260922_0003_query_snapshot.py`、`infrastructure/repositories/recommendation_query_snapshot_repository.py` |
| テスト数 | 1 |
| 確認内容 | `music_recommendation_query_snapshot` テーブルの列が、`sql/schema.sql`、マイグレーション、リポジトリの INSERT 文（`created_at` を除く）、`QuerySnapshotRow` の項目の間で一致すること |
| 外部依存 | なし（ファイルを正規表現で解析する） |

##### ㉞ `unit/test_rag_query_builder.py`（57 行）

| 項目 | 内容 |
|---|---|
| 被検証対象 | `application/recommendation_v2/rag_query_builder.py` の `RagQueryBuilder`（別名 `OpenAIRagQueryBuilder`） |
| テスト数 | 5 |
| 確認内容 | ・構造化した文脈に目標効果、イベント種別、嗜好ジャンル、ストレス値、道路種別が含まれること<br>・LLM が無効の場合に構造化した文脈をそのまま検索文とすること<br>・API キーが空の場合に構造化した文脈をそのまま検索文とすること<br>・空の入力では空文字を返すこと。無効時は入力をそのまま返すこと |
| 外部依存 | 「API キーが空の場合」のテストは、`.env` の LLM の接続先によって動作が異なる（9.6 を参照） |

##### ㉟ `unit/test_reranker.py`（1,001 行）

| 項目 | 内容 |
|---|---|
| 被検証対象 | `application/recommendation_v2/reranker.py` の `PersonalizationReranker`（間接的に `effect_scoring.py`、`ab_bucketing.py`） |
| テスト数 | 41 |
| 確認内容 | ・無効時・フィードバック件数が閾値未満・信号なしの場合に元の順序を保つこと<br>・曲・アーティストの嗜好による順位の引上げ、強く嫌われたアーティストの除外（負のイベント件数の下限、全件除外時の元の順序への復帰）<br>・強い候補の順序づけ、応答のスコアが契約の範囲に収まり他の候補に依存しないこと<br>・効果項（フラグ無効時は参照しない、効果のある曲の引上げ・悪化した曲の引下げ、小さい重みでは意味類似度を覆さない、効果スコアの取得失敗時の縮退、アーティスト除外との併用）<br>・探索項（根拠の少ない曲の浮上、重み 0 で無効）と、説明文（曲単位の効果か一般化した効果か）<br>・A/B 割当て（フラグ無効時は `control`、分割なしで全員 `treatment`、同じ文脈で決定的、比率 0 で全員 `control`、`control` では効果スコアを参照しない、文脈がない場合は運転者 ID で割当て）<br>・介入文脈（同じ介入の試行は同じ群、改善しなかったアーティストの引下げ、ジャンルの重複への軽い罰則、目標までの距離による探索の抑制、介入文脈がない場合に結果が変わらないこと） |
| 外部依存 | なし（設定は模擬クラス、DB を読むリポジトリの各メソッドと効果スコアの取得は模擬に置き換える） |

##### ㊱ `unit/test_retrieval.py`（313 行）

| 項目 | 内容 |
|---|---|
| 被検証対象 | `application/recommendation_v2/retrieval.py` の `SemanticRetriever`、`_pick()`、`_line_value()`、`_normalize_track_id()`、`_genres()` |
| テスト数 | 22（実行ケース 23） |
| 確認内容 | ・補助関数（メタデータからの値の取出し、文書の行からの値の取出し、曲 ID の `spotify:track:` 形式への正規化）<br>・埋め込みがない・検索結果がない場合に空を返すこと。重複の除去（高いスコアを残す）、並べ替え、件数の切詰め<br>・歌詞と音声のスコアの重み付き融合、音声検索の失敗時に歌詞のみの重み 1.0 で採点すること、音声の重み 0 で音声を検索しないこと、類似度 0 のみの系統を無視すること、同点時の順序の安定性<br>・タイトル・アーティストが不明な候補を主 DB の情報で補完すること<br>・ジャンル（メタデータ優先、文書の `genres:` 行からの取得、重複除去と小文字化） |
| 外部依存 | `SemanticRetriever` を生成する（9.6 を参照）。ベクトルストア、主カタログ、Spotify クライアントは `AsyncMock` に置き換える |

##### ㊲ `unit/test_retrieval_context_builder_audio.py`（198 行）

| 項目 | 内容 |
|---|---|
| 被検証対象 | `application/recommendation_v2/profile.py` の `RetrievalContextBuilder` |
| テスト数 | 8 |
| 確認内容 | ・歌詞と音声の両方の埋め込みを作ること。音声の埋め込みに失敗しても歌詞の埋め込みを保つこと<br>・音声の重み 0 では音声の埋め込みを作らないこと<br>・目標効果ごとの音声の埋め込みをキャッシュし、繰返し・同時の要求でも 1 回しか計算しないこと。失敗した結果はキャッシュしないこと<br>・事前のキャッシュ作成がすべての目標効果を対象とすること |
| 外部依存 | なし（埋め込みと RAG 問合せの構築は模擬クラス、設定は `monkeypatch` で置き換える） |

##### ㊳ `unit/test_retrieval_snapshot.py`（260 行）

| 項目 | 内容 |
|---|---|
| 被検証対象 | `application/recommendation_v2/orchestrator.py`（検索スナップショットの記録）、`infrastructure/repositories/recommendation_retrieval_snapshot_repository.py` |
| テスト数 | 10 |
| 確認内容 | ・融合スコアの内訳（歌詞・音声の類似度、重み、融合スコア、最終スコア、コレクション名、音声モデル）が記録されること<br>・音声検索を実行しなかった場合は音声の類似度を 0 ではなく NULL とすること。音声の結果がない曲は NULL、実際の 0 は 0 とすること。`treatment` でも音声検索が失敗した場合は音声に触れたものとして扱わないこと<br>・順位が返却順に従うこと<br>・設定がオフ、または候補がない場合は記録しないこと。記録の所要時間がトレースに含まれること<br>・リポジトリは空の入力で何もせず、DB の障害を握りつぶして 0 を返すこと |
| 外部依存 | `RecommendationOrchestrator` を生成する（9.6 を参照）。リポジトリのテストは `get_engine` を置き換える。「空の入力」のテストは DB に接続しない |

##### ㊴ `unit/test_retrieval_snapshot_schema_consistency.py`（83 行）

| 項目 | 内容 |
|---|---|
| 被検証対象 | `sql/schema.sql`、`alembic/versions/20260920_0002_retrieval_snapshot.py`、`infrastructure/repositories/recommendation_retrieval_snapshot_repository.py` |
| テスト数 | 3 |
| 確認内容 | `music_recommendation_retrieval_snapshot` テーブルの列が、`sql/schema.sql` とマイグレーションで一致すること、INSERT 文が DB 生成の列（`id`、`created_at`）以外のすべての列を含むこと、`RetrievalSnapshotRow` の項目が INSERT 文と一致すること |
| 外部依存 | なし（ファイルを正規表現で解析する） |

##### ㊵ `unit/test_settings_metadata.py`（151 行）

| 項目 | 内容 |
|---|---|
| 被検証対象 | `infrastructure/settings.py`、`infrastructure/settings_meta.py`、`infrastructure/ai/factory.py`（`_OPENAI_COMPATIBLE_PROVIDERS`） |
| テスト数 | 15（実行ケース 485） |
| 確認内容 | ・全設定項目（88 項目）について、画面表示用のメタデータ（グループ、ウィジェット、リスク、ラベル）と説明文があること、`depends_on`／`fallback` が存在する別の項目を指すこと、秘密情報のウィジェットに `secret` が付くこと、選択式のウィジェットが既定値を含む選択肢を持つこと<br>・例示値（33 項目）が設定として有効で、注記を持つこと<br>・すべての項目に環境変数名があり、重複しないこと。すべてのグループが使われていること。外部キーが設定項目と重ならないこと<br>・`ui()` が未知のグループ・ウィジェットを拒否すること。メタデータが環境変数の解釈に影響しないこと<br>・A/B の比率（2 項目）が 0〜1 の範囲外を拒否すること。`LRCLIB_BASE_URL` が設定項目であること。プロバイダーの選択肢がファクトリーの受付値と一致すること |
| 外部依存 | なし（設定は引数のみ、または `_env_file=None` で生成する） |

##### ㊶ `unit/test_spotify_oauth.py`（94 行）

| 項目 | 内容 |
|---|---|
| 被検証対象 | `application/spotify_oauth.py` の `InMemoryOAuthStateStore`、`SpotifyOAuthService` |
| テスト数 | 7 |
| 確認内容 | ・`state` の作成と 1 回限りの消費、未知・`None` の `state` の扱い<br>・認可 URL が `https://accounts.spotify.com/authorize?` で始まり、クライアント ID と `state` を含むこと。クライアント ID が未設定の場合に `SpotifyOAuthConfigError` とすること<br>・再生用トークンが OAuth で得られない場合に静的トークン（`static_env`）を使い、それもない場合は利用不可（`none`）とすること |
| 外部依存 | なし（設定は模擬値、トークンの更新処理は `AsyncMock` に置き換える） |

##### ㊷ `unit/test_stage_timing.py`（60 行）

| 項目 | 内容 |
|---|---|
| 被検証対象 | `application/recommendation_v2/stage_timing.py` の `StageTimings` |
| テスト数 | 6 |
| 確認内容 | 段階の所要時間を記録すること（例外が発生した場合も記録する）、同じ段階を累積すること、複数段階の合計（未記録の段階は 0）、ログ用の文字列（段階名の昇順、`_ms` 付き）、インスタンス間で共有しないこと |
| 外部依存 | なし |

##### ㊸ `unit/test_token_repository.py`（78 行）

| 項目 | 内容 |
|---|---|
| 被検証対象 | `infrastructure/repositories/spotify_token_repository.py` の `SpotifyTokenSnapshot`、`SpotifyTokenRepository` |
| テスト数 | 6 |
| 確認内容 | ・有効期限なしは期限切れでないこと、未来・過去の期限、30 秒の猶予（残り 10 秒は期限切れ扱い）<br>・DB が利用できない場合にトークンをメモリに保存・取得できること。期限切れのトークンでは `get_access_token()` が `None` を返すこと |
| 外部依存 | なし（`get_engine` を `OperationalError` を送出する関数に置き換える） |

##### ㊹ `unit/test_track_effect_event_repository_queries.py`（70 行）

| 項目 | 内容 |
|---|---|
| 被検証対象 | `infrastructure/repositories/track_effect_event_repository.py` の `TrackEffectEventRepository` |
| テスト数 | 1 |
| 確認内容 | 運転者 ID・期間を指定しないデバッグ用の集計 SQL で、NULL になり得るパラメータに明示的な型変換（`CAST(:driver_id AS TEXT)` を 3 か所以上、`CAST(:since AS TIMESTAMPTZ)` を 2 か所以上）を付けていること |
| 外部依存 | なし（`get_engine` を SQL 文を記録する模擬クラスに置き換える） |

---

#### (3) 本パッケージが取り扱うデータ

| データ | 区分 | 保存先 | 備考 |
|---|---|---|---|
| 運転者 ID（`driver_001`、`driver_042` など）、感情・ストレス・疲労スコア、心拍数、走行状況、嗜好ジャンル・アーティスト | 試験用の固定値 | なし | 実在の個人のデータではない |
| 曲 ID（`spotify:track:001` など）、効果測定の結果（Fusion 平均、`oriented_gain` など）、問合せベクトル（2 次元程度） | 試験用の固定値 | なし | |
| Spotify のトークン（`BQD-real-access-token`、`tok`、`static-token-xyz` など）、クライアント ID・シークレット（`client123`、`secret456`）、API キー（`sk-test`、`ollama`、`secret`、`shared`） | 試験用の固定値 | なし（`test_token_repository.py` ではプロセスのメモリ） | 名前に `real` を含むものもダミー値である |
| フィードバック（運転者 `driver_001`、曲 `spotify:track:001`、`context_id` `ctx-api-1`） | 試験用の固定値 | `.env` の `DATABASE_URL` の DB（接続できた場合のみ） | `integration/test_recommendations_api.py` のフィードバックのテスト 2 件 |
| 音声検索の評価レポート | 試験用の固定値 | pytest の一時ディレクトリ | `test_audio_evaluation_cli.py` |

テストは `caplog` でログの内容を確認する（推薦の所要時間のログ、Chroma のメタデータ不一致のエラーログ）が、ログを独自に出力する処理はない。実在の個人データは扱わない。認証情報については、`get_settings()` を経由する被試験コードがリポジトリルートの `.env` の値（API キー、Spotify トークン、DB 接続文字列）を読み込む点に注意を要する（9.6 を参照）。

#### (4) 関連テスト・検証ツール
- 各テストと被検証モジュールの対応、テストから直接参照されていないモジュール、実行方法と実行結果は第 9 章を参照
- 推薦 API を実際に呼び出す検証スクリプト（`scripts/contract_smoke.py`、`scripts/contract_smoke_strict.py`、`scripts/smoke_audio_retrieval.py` など）は 4.12 を参照

---

### 4.14 設定エディタ：`tool/settings_ui/`

#### (1) パッケージ概要

| 項目 | 内容 |
|---|---|
| 目的 | 推薦サービスが読む `.env` を、ブラウザの画面から安全に参照・編集するための管理ツール（Gradio）。各設定の実際の有効値と取得元の表示、値の検証と項目間の整合チェック、変更差分の事前表示、バックアップと原子的な置換による保存、監査記録、接続チェック、プリセットの適用、バックアップからの復元を行う |
| ファイル数／行数 | 21 ファイル／10,810 行（Python ソース 8 ファイル 5,168 行、テスト 8 ファイル 1,761 行、README 2 ファイル 154 行、`pyproject.toml` 27 行、`settings_ui_start.bat` 6 行、`uv.lock` 3,694 行） |
| 最終変更コミット | `43752b1`（2026-10-13）。Python ソースとテストも同じ |
| 呼び出し元 | 運用者が手動で起動する（`settings_ui_start.bat`、または `tool/settings_ui` で `uv run python app.py`）。推薦サービス本体（`app/main.py`）や他のモジュールからは呼び出されない |
| 独立したプロジェクトとしての構成 | 本リポジトリ直下とは別の uv プロジェクト（`pyproject.toml`、`uv.lock`、仮想環境 `tool/settings_ui/.venv`）である。本体パッケージ `tan-recommender` をリポジトリルートからの editable なパス依存として取り込み、Gradio はこのプロジェクトの環境にのみ入れる。`tool/lyric_vdb_builder/` には依存しない |
| 本体の設定定義との関係 | 独自の設定スキーマは持たない。本体の `infrastructure/settings.py` の `RecommenderCoreSettings` と `get_project_root()`、`infrastructure/settings_meta.py` の `GROUPS`・`UI_META_KEY`・`EXTERNAL_ENV_KEYS` を import し、各フィールドの型・既定値・`ge`/`le` 等の制約・`AliasChoices`（環境変数名と別名）・`ui(...)` メタデータ（グループ、ラベル、部品、説明、例、機密、リスク、依存スイッチ、フォールバック先）から画面と検証規則を組み立てる（4.8 を参照）。値の検証は `RecommenderCoreSettings` を継承し入力源をキーワード引数のみに絞ったクラス（`_IsolatedSettings`）で行う。接続チェックでは本体の `infrastructure/ai/factory.py`（埋め込みクライアント）と `infrastructure/vector_store/chroma_store.py`（コレクション設定とメタデータ比較）も使う |
| 待受アドレス・ポート | `127.0.0.1`（コードに固定、変更不可）、ポート既定 7860（`--port`、または環境変数 `SETTINGS_UI_PORT`）。画面は `/`（日本語）、`/zh`（中国語）、`/en`（英語）の 3 ページ |
| 永続化先 | 編集対象の `.env`（既定はリポジトリルートの `.env`。`--env-file` で変更可）、同じディレクトリの `.env.bak/`（バックアップ `.env.YYYYMMDD-HHMMSS` を最大 20 世代、監査記録 `settings-audit.log`）。DB には書き込まない |
| 外部通信 | ・推薦サービスの `GET {推薦サービスURL}/healthz`（画面の読込み・再読込み・保存・復元のたび。タイムアウト 1 秒）<br>・接続チェック（運用者がボタンを押した場合のみ）：PostgreSQL、Chroma、LLM の `GET {base}/models`、歌詞用埋め込み API と CLAP サービスの `POST {base}/embeddings`、推薦サービスの `/healthz`。詳細は (2) ③ |
| 主な設定 | 本ツール自身の設定は、コマンドライン引数 `--env-file`、`--port`、`--no-browser`、`--recommender-url` と、環境変数 `SETTINGS_UI_PORT`（既定 7860）、`SETTINGS_UI_RECOMMENDER_URL`（既定 `http://127.0.0.1:18090`）、`SETTINGS_UI_PASSWORD`（設定時のみログインを有効化）、`SETTINGS_UI_USER`（既定 `admin`）。編集対象は `RecommenderCoreSettings` の全 88 項目（12 グループ。第 6 章を参照） |

##### 保存処理の流れ

```
画面の入力 ─► app.changes_from()       画面の初期値と比べ、変更された項目だけを ChangeSet にする
                  │                     （機密項目は空欄なら変更なし、「空にする」指定で空値）
              service.plan()           入力のたびに実行し、差分と保存後の検証結果を画面下部に表示する
                  ├─ .env を再読込みし、変更を env_file.apply_changes() で反映した全文を作る
                  ├─ DSN の *** を現在のパスワードに戻す（戻せなければエラー）
                  ├─ ${ を含む値は書けないためエラー
                  └─ 保存後の全文を再評価（項目ごとの型検証＋rules.evaluate()）
                  │
              service.save()           保存ボタン。スレッドロック内で次を順に判定する
                  ├─ 読込み時の SHA-256 と現在のファイルが異なる      SaveConflict
                  ├─ 差分がない                                       SaveRefused
                  ├─ 新たなエラー、または変更した項目にエラーがある   SaveRefused
                  ├─ 高リスク項目の変更で確認チェックがない           SaveRefused
                  ├─ バックアップ（.env.bak/.env.YYYYMMDD-HHMMSS、20 世代）
                  ├─ 一時ファイル .env.tmp-<PID> に書き込み → os.replace で置換
                  └─ 監査記録（.env.bak/settings-audit.log に 1 行、機密値はマスク）
```

保存した値は推薦サービスの再起動で反映される。`recommender_start.bat` で起動した推薦サービスは `--reload --reload-include .env` 指定により `.env` の変更で自動的に再起動する（4.12 を参照）。

##### 項目の扱い区分（`settings_meta` の `ui(...)` による）

| 区分 | 対象 | エディタでの扱い |
|---|---|---|
| `secret=True`（7 項目） | `DATABASE_URL`、`LLM_API_KEY`、`EMBEDDING_API_KEY`、`AUDIO_EMBEDDING_API_KEY`、`SPOTIFY_TOKEN`、`SPOTIFY_CLIENT_SECRET`、`OPENAI_API_KEY` | 値を画面に送らない。表示は「未設定」「設定済み」、または 12 文字以上なら「設定済み（末尾 4 文字 xxxx）」とする。入力欄は常に空で始まり、空のままなら変更しない。`DATABASE_URL` のみ部品が `dsn` で、パスワード部分を `***` に置き換えた接続文字列を表示し、`***` のまま保存すると元のパスワードを引き継ぐ |
| `risk="high"`（11 項目） | `DATABASE_URL`、`CHROMA_COLLECTION`、`EMBEDDING_MODEL`、`EMBEDDING_MODEL_VERSION`、`EMBEDDING_DIMENSIONS`、`EMBEDDING_PROMPT_VERSION`、`AUDIO_EMBEDDING_MODEL`、`AUDIO_EMBEDDING_MODEL_VERSION`、`AUDIO_EMBEDDING_DIMENSIONS`、`AUDIO_COLLECTION`、`OPENAI_EMBEDDING_MODEL` | 変更（既定値へ戻す場合も含む）には確認チェックが必要 |
| 別名あり（8 項目） | `DATABASE_URL`／`PG_DSN`、`EMBEDDING_MODEL_VERSION`／`OPENAI_EMBED_MODEL_VERSION` など | 先頭の名前を正式名とする。ファイルに別名だけがあれば info、正式名と別名の両方があれば warning とし、「別名を正式名に書き換える」指定で一括移行できる |
| `depends_on`（31 項目） | LLM、音声検索、個人化再ランキング、Effect 再ランキングの各項目 | 依存先のスイッチがオフの間、入力欄を操作不可にし、よく使う値のボタンを隠す |
| `EXTERNAL_ENV_KEYS`（8 キー） | `OLLAMA_IMAGE`、`CLAP_SERVICE_*`（7 キー） | 推薦サービスは読まないが同じ `.env` に置くキーとして、「その他のキー」タブに別枠で表示し、不明キーとはしない |

---

#### (2) ファイル別説明

##### ① `app.py`（886 行）

| 項目 | 内容 |
|---|---|
| 役割 | Gradio による画面の構築と起動。表示の組立てとイベントの結び付けのみを行い、判定・保存は `service.SettingsAdmin` に委ねる |
| 主要な公開要素 | `PROCESS_ENV`（起動時の環境変数の写し）、`HOST="127.0.0.1"`、`DEFAULT_PORT=7860`、`DEFAULT_RECOMMENDER_URL="http://127.0.0.1:18090"`、`CSS`、`build_app()`、`main()` |
| 入力 | コマンドライン引数（`--env-file`、`--port`、`--no-browser`、`--recommender-url`）、環境変数 `SETTINGS_UI_*`、画面の入力値 |
| 出力 | ブラウザ画面（日本語 `/`、中国語 `/zh`、英語 `/en`） |
| 処理概要 | ・モジュール冒頭で、他の import より前に `os.environ` を `PROCESS_ENV` に複製し、取得元（プロセスの環境変数か `.env` か既定値か）の判定にはこの写しだけを使う。あわせて `GRADIO_ANALYTICS_ENABLED=False` を設定する<br>・画面構成：クイックスタート（使い方とプリセット。`.env` が無い場合は展開して表示）、実験の概要、検証結果、タブ（設定項目〈12 グループ、詳細項目は折りたたみ〉、パラメータ説明〈全項目の検索可能な一覧〉、接続チェック、バックアップと復元、その他のキー）、ページ下部の保存予定の差分と保存ボタン<br>・各項目に説明、環境変数名、既定値、取得元（`.env` の行番号を含む）、フォールバック先の有効値を表示する。よく使う値（既定値と `examples`）をボタンで入力できる。歌詞と音声の融合重みは連動指定時に合計 1 となるよう相方を自動で更新する<br>・入力のたびに `plan()` を呼び、差分と保存後の検証結果を表示する。保存ボタンは保存可能な場合だけ有効にする<br>・`launch()` は `server_name="127.0.0.1"`、`share=False`、`mcp_server=False`、`enable_monitoring=False` で起動する。全イベントは `api_visibility="private"` とし、API として公開しない。`SETTINGS_UI_PASSWORD` が設定されていれば Gradio のログイン（利用者名 `SETTINGS_UI_USER`、既定 `admin`）を有効にする |
| 依存 | `gradio`、`tan_recommender.infrastructure.settings`、本ツールの `checks`、`i18n`、`rules`、`schema`、`service` |
| 永続化 | なし（`service` に委譲） |
| 外部通信 | 推薦サービスの `/healthz`（`checks.recommender_running()` 経由。読込み・再読込み・保存・復元のたび） |
| 障害時の挙動 | 保存・復元の拒否（`SaveConflict`、`SaveRefused`）は `gr.Error` として画面に表示する |
| 備考 | 待受アドレスは引数で変更できない。ログイン機能は `SETTINGS_UI_PASSWORD` を設定しない限り無効で、既定では `127.0.0.1` に到達できる者は誰でも操作できる |

##### ② `service.py`（867 行）

| 項目 | 内容 |
|---|---|
| 役割 | 本ツールのモデル層。有効値と取得元の判定、検証、差分作成、保存、バックアップ、監査記録、接続チェックの呼出し、プリセット、復元を行う |
| 主要な公開要素 | `Source`（`process_env`／`env_file`／`env_file_alias`／`default`）、`FieldState`、`LoadedSettings`、`ChangeSet`、`DiffLine`、`Plan`、`SaveResult`、`Profile`、`BackupInfo`、`RestorePreview`、`SaveConflict`、`SaveRefused`、`SettingsAdmin`（`load()`、`plan()`、`save()`、`check()`、`typed_value()`、`profiles()`、`profile_plan()`、`backups()`、`restore_preview()`、`restore()`、`with_lang()`）、`mask_secret()`、`mask_dsn()`、`unmask_dsn()`、`RETRIEVAL_PRESETS`、定数 `BACKUP_DIR_NAME=".env.bak"`、`AUDIT_LOG_NAME="settings-audit.log"`、`BACKUPS_KEPT=20`、`PROFILE_GLOB=".env.*.example"` |
| 入力 | 編集対象の `.env`、起動時の環境変数の写し、画面からの `ChangeSet`、リポジトリルートの `.env.*.example` |
| 出力 | `LoadedSettings`（項目ごとの状態、不明キー、外部キー、指摘事項、実験の概要）、`Plan`（差分、保存後の状態、保存を妨げる指摘、高リスク項目、書き込む全文）、`SaveResult` |
| 処理概要 | ・取得元の判定は pydantic-settings と同じ順（プロセスの環境変数 ＞ `.env` ＞ 既定値、別名は先頭優先、名前の大文字小文字は区別しない）で行う。`.env` の値がプロセスの環境変数で上書きされている場合は info を出す<br>・項目ごとに `_IsolatedSettings(**{キー: 値})` で型と範囲を検証し、エラーは当該項目のエラーとして他の項目の評価を続ける。最後に全項目で設定オブジェクトを作り、`rules.evaluate()` の項目間チェックを加える<br>・ファイル自体の指摘：ファイルが無い、BOM 付き、キーの重複、解析不能行、`=` の無い行。推薦サービスが読まないキーは、近い名前があれば綴り誤りの候補を添えて warning とする<br>・`plan()`：変更キーは既存行を書き換え、新規キーはグループ名の管理セクションに追加し、値 `None` は行を削除する。保存後の全文を再評価し、保存前に無かったエラー、または変更した項目に係るエラーを「保存を妨げる指摘」とする<br>・`save()`：(1) の「保存処理の流れ」のとおり<br>・`check()`：未保存の画面値を反映した全文から設定オブジェクトを作り、`checks.run_check()` を対象ごとに順に実行する<br>・プリセット：リポジトリルートの `.env.*.example`（基準コミット時点では `.env.local.example`、`.env.openai.example`。名前は `local`、`openai`）と、組込みの検索モード 3 種（`rag-lyrics`、`rag-audio`、`rag-hybrid`）。組込みは音声検索の全体スイッチ、融合重み、音声 A/B のみを変え、`AUDIO_COLLECTION=audio_v1` と `AUDIO_EMBEDDING_BASE_URL=http://127.0.0.1:8091/v1` は空欄の場合だけ埋める。プリセット内の空の機密値は採用しない。プリセットは画面の入力欄に値を入れるだけで、直接は保存しない<br>・復元：`.env.bak/` の一覧にある名前だけを受け付け、差分と復元後の検証結果を示したうえで、保存と同じ書込み処理（監査記録に `restored_from` を付ける）で置き換える |
| マスキング | ・機密項目：`mask_secret()`（未設定／設定済み／12 文字以上なら末尾 4 文字を表示）<br>・`DATABASE_URL`：`://ユーザー:パスワード@` のパスワードを `***` に置換<br>・機密項目でないキーでも、名前に `KEY`、`SECRET`、`TOKEN`、`PASSWORD`、`PASSWD`、`PWD`、`DSN`、`CREDENTIAL` を含む不明キーは `mask_secret()` で表示する<br>・差分、監査記録、画面表示はいずれもマスク済みの文字列を使う。書き込む全文（`Plan.text`）は機密値を含むが、`repr` から除外し画面には出さない |
| 永続化 | ・`.env`：`.env.tmp-<PID>` に書き込み、`os.replace` で置換する（`fsync` は行わない）<br>・バックアップ：保存・復元の前に、置換前のファイル全体を `.env.bak/.env.YYYYMMDD-HHMMSS`（同一秒は `-1`、`-2`…を付加）に複製する。更新時刻の古い順に 21 世代目以降を削除する<br>・監査記録：`.env.bak/settings-audit.log` に JSON を 1 行追記する。項目は `time`、`file`（`.env` の絶対パス）、`backup`（バックアップ名）、`restored_from`（復元時のみ）、`changes`（キー、種別 `add`／`change`／`remove`、旧値・新値のマスク済み表示） |
| 外部通信 | なし（`check()` は `checks.py` に委譲） |
| 障害時の挙動 | `.env` が読めない（`OSError`、UTF-8 として不正）場合は既定値で表示し、`load_error` として画面上部に示す。保存は拒否条件に当たれば例外を送出し、ファイルには何も書き込まない |
| 備考 | ・既定の表示言語はサービス層では中国語（`SOURCE_LANG="zh"`）、画面は日本語。`with_lang()` で言語ごとのインスタンスを作り、保存用のロックは共有する<br>・機密値でも 12 文字以上なら末尾 4 文字が画面、差分、監査記録に現れる<br>・バックアップはマスクせずに `.env` 全体を複製するため、機密値は平文のまま `.env.bak/` に残る |

##### ③ `checks.py`（275 行）

| 項目 | 内容 |
|---|---|
| 役割 | 画面の値（未保存を含む）で、推薦サービスが使う接続先へ実際に到達できるかを確認する（接続チェック） |
| 主要な公開要素 | `CheckResult`（対象、状態 `ok`／`warning`／`error`／`skipped`、メッセージ）、`TARGETS`（7 対象）、`STATUS_ICONS`、`target_label()`、`redact()`、`recommender_running()`、`run_check()` |
| チェック内容 | ・`db`：`DATABASE_URL` で SQLAlchemy の非同期エンジン（asyncpg、接続タイムアウト 5 秒）を作り、`SELECT 1` と `SELECT version_num FROM alembic_version_recommender` を実行し、リポジトリの `alembic.ini`・`alembic/` の head と比べる。表が無ければ warning、head と異なれば warning<br>・`chroma`：`CHROMA_HOST` があれば `chromadb.HttpClient`（`CHROMA_PORT`、未設定時 8000）で `heartbeat()`、無ければ `CHROMA_PERSIST_PATH` の `PersistentClient`（ディレクトリが無ければ作らずに error）。歌詞コレクションと、音声検索が有効なら音声コレクションを `get_collection()` で取得し、件数と本体の `collection_metadata_mismatches()` によるメタデータの不一致を確認する。不一致は厳格検証が有効なら error、無効なら warning<br>・`llm`：LLM が無効なら skipped。有効なら `GET {有効な LLM_BASE_URL}/models`（API キーがあれば `Authorization: Bearer`、タイムアウトは `LLM_TIMEOUT_SECONDS` と 10 秒の小さい方）で、設定したモデル名が一覧にあるかを確認する。401／403 は error<br>・`embedding`：本体の `create_embedding_model()` で固定文 `connection check` を埋め込み、次元数を `EMBEDDING_DIMENSIONS` と比べる<br>・`audio`：音声検索が無効なら skipped。有効なら `create_audio_embedding_model()` で同様に確認する<br>・`spotify`：通信はせず、クライアント ID・シークレットの有無、`SPOTIFY_REDIRECT_URI` のパスが `/v1/spotify/callback` で終わるか、ホストとポートが推薦サービスの URL と一致するかを確認する<br>・`recommender`：`GET {推薦サービスURL}/healthz`（タイムアウト 1 秒）が 200 なら ok、それ以外は warning |
| 外部通信 | PostgreSQL（TCP 接続と読取りの問合せ）、Chroma（HTTP または ローカルファイル）、LLM の `/models`、埋め込み API・CLAP サービスの `/embeddings`、推薦サービスの `/healthz` |
| 障害時の挙動 | 各チェックの例外は `error` の結果に変換し、画面を落とさない。結果のメッセージは `redact()` で、6 つの機密項目の値（4 文字以上）と DB パスワードを `***` に置き換える |
| 備考 | ・コレクションの作成、DB・ファイルへの書込みは行わない<br>・`embedding` チェックは設定先（OpenAI の場合は OpenAI）へ実際に埋め込み要求を 1 件送る<br>・7 対象は 1 件ずつ順に実行する（並列ではない） |

##### ④ `rules.py`（222 行）

| 項目 | 内容 |
|---|---|
| 役割 | 項目間の整合チェックと、実験の概要（検索モード、音声 A/B、Effect 再ランキング）の文章化 |
| 主要な公開要素 | `Issue`（`level`、`message`、`fields`）、`LEVEL_ORDER`、`evaluate()`、`experiment_summary()`、`retrieval_mode()` |
| 主な判定規則 | ・error：音声検索が実際に働く条件（`AUDIO_RETRIEVAL_ENABLED` かつ音声重み＞0）で音声コレクションが空、歌詞・音声の重みの和が 1 でない、`AUDIO_EMBEDDING_BASE_URL` が空。`AUDIO_EMBEDDING_MODEL` が `laion/larger_clap_music`（音声検索の有無にかかわらず）。除数として使う 4 項目（`RECOMMENDER_RERANKER_TRACK_SIGNAL_SCALE`、`RECOMMENDER_RERANKER_ARTIST_SIGNAL_SCALE`、`RECOMMENDER_EFFECT_SCALE`、`RECOMMENDER_EFFECT_HALF_LIFE_DAYS`）が 0<br>・warning：音声検索を有効にしたが音声重みが 0 以下、音声 A/B が有効で全体スイッチが無効、Effect A/B が有効で Effect 再ランキングが無効、個人化再ランキング有効時に 3 つの重みの和が 1 でない、除数 4 項目が負、LLM が有効で API キーが無くループバック以外の URL を指す<br>・info：音声のみの検索（歌詞重み 0）、LLM・埋め込みの API キーが `OPENAI_API_KEY` へのフォールバックで決まる |
| 依存 | `tan_recommender.infrastructure.settings`、`i18n` |
| 永続化／外部通信 | なし |
| 備考 | error は保存を妨げる（(1) の保存条件による）。warning、info は保存を妨げない |

##### ⑤ `schema.py`（168 行）

| 項目 | 内容 |
|---|---|
| 役割 | `RecommenderCoreSettings` の各フィールドから、画面用のグループと項目の定義を組み立てる |
| 主要な公開要素 | `FieldSpec`（名前、型、Optional の有無、環境変数名の並び、グループ、ラベル、部品、説明、既定値、選択肢、例、最小・最大・刻み、機密、リスク、詳細項目か、依存スイッチ、フォールバック先。`env_name`、`alias_env_names`）、`GroupSpec`、`build_schema()`、`fields_by_name()`、`localize()` |
| 処理概要 | 型は bool／int／float／str のみ対応し、それ以外は `ValueError`。`ui` メタデータの無いフィールドも `ValueError`。表示用の最小・最大はメタデータの `min`／`max` を優先し、無ければ `ge`／`gt`／`le`／`lt` を使う。グループの並びは `settings_meta.GROUPS` の順。`localize()` は中国語以外のとき、`field_text.py` の訳でラベル・説明・例の注記を置き換える |
| 依存 | `pydantic`、`annotated_types`、`tan_recommender.infrastructure.settings`、`tan_recommender.infrastructure.settings_meta`、`field_text` |
| 永続化／外部通信 | なし |

##### ⑥ `env_file.py`（214 行）

| 項目 | 内容 |
|---|---|
| 役割 | `.env` の無損失な読込みと、記述を崩さない書換え |
| 主要な公開要素 | `EnvEntry`、`EnvDocument`（`render()`、`values()`、`assignments()`、`errors()`、`duplicates()`、`line_of()`）、`UnwritableValue`、`encode_value()`、`managed_header()`、`apply_changes()`、`parse_env_text()`、`read_env_file()` |
| 処理概要 | ・解析は pydantic-settings と同じ python-dotenv の `parse_stream` で行い、各行の元の文字列を保持する（連結すると元ファイルとバイト単位で一致する）。読込み時にファイル全体の SHA-256 を計算する<br>・書換えは、同じキーが複数あれば有効な最後の行だけを置き換え、`export` 接頭辞、空白、行末コメント、改行コードを保つ。削除指定のキーはすべての行を消す<br>・新規キーは `# --- managed by settings UI: <グループ名> ---` の見出しの下に追加する（見出しが無ければファイル末尾に作る）。改行コードはファイルの既存の行に合わせ、BOM は保持する<br>・値は、引用符なしで同じ値に読み戻せる文字だけなら素のまま、それ以外は単引用符で囲む。`${` を含む値は python-dotenv が変数展開するため `UnwritableValue` とする |
| 永続化／外部通信 | なし（ファイルの書込みは `service.py` が行う） |

##### ⑦ `i18n.py`（814 行）

| 項目 | 内容 |
|---|---|
| 役割 | 画面とサーバー側メッセージの日本語・中国語・英語の文言 |
| 主要な公開要素 | `LANGS=("ja","zh","en")`、`DEFAULT_LANG="ja"`（画面の既定）、`SOURCE_LANG="zh"`（サービス層の既定）、`LANG_NAMES`、`MESSAGES`（207 件。各件に 3 言語を並記した `str.format` 形式の雛形）、`t()`、`join()` |
| 処理概要 | 指定言語の文言が無ければ中国語を使う。`join()` は言語ごとの区切り（`、`／`；`／`, `）で連結する |
| 備考 | プログラムの判定に使う値は含まない。`EXTERNAL_ENV_KEYS` のうち `OLLAMA_IMAGE` のみ訳文（`external.OLLAMA_IMAGE`）を持ち、他の 7 キーは `settings_meta.py` の中国語の説明を表示する |

##### ⑧ `field_text.py`（1,722 行）

| 項目 | 内容 |
|---|---|
| 役割 | 設定グループと各項目の日本語・英語の表示文言 |
| 主要な公開要素 | `GROUPS`（12 グループの名称と説明）、`FIELDS`（88 項目のラベル、説明、例ごとの注記） |
| 利用 | `schema.localize()` が日本語・英語の画面で使う。中国語の原文は本体の `settings.py` の `ui(...)` にある |
| 備考 | データのみで処理は持たない |

##### ⑨ `pyproject.toml`（27 行）

| 項目 | 内容 |
|---|---|
| 役割 | 本ツール用 uv プロジェクトの定義 |
| プロジェクト | 名前 `tan-settings-ui`、バージョン `0.1.0`、Python 3.11 以上。`[tool.uv] package = false`（環境のみを管理し、本ツール自体はインストールしない） |
| 実行時依存 | `tan-recommender`（`[tool.uv.sources]` で `../..` を editable 指定）、`gradio>=6.29,<7` |
| 追加依存（extras） | `dev`：`pytest>=8.0.0` |
| ツール設定 | pytest：`pythonpath=["."]`、`testpaths=["tests"]` |
| 備考 | editable が必須である理由として、本体の `settings.py` が自ファイルの位置からリポジトリの `.env` を求めることがコメントに記されている |

##### ⑩ `uv.lock`（3,694 行）

| 項目 | 内容 |
|---|---|
| 役割 | 本ツール用の依存関係ロックファイル |
| 内容 | 形式 version 1（revision 3）、Python 3.11 以上。パッケージ 111 件（本ツール自身〈`virtual`〉と editable の `tan-recommender` を含む）。取得元は PyPI（`https://pypi.org/simple`）。Gradio は 6.29.0 に固定 |
| 備考 | 手作業では編集しない。リポジトリルートの `uv.lock`（4.16）とは別に管理される |

##### ⑪ `settings_ui_start.bat`（6 行）

本ファイルのあるディレクトリへ移動し（`cd /d %~dp0`）、`uv run python app.py %*` で設定エディタを起動する。引数はそのまま `app.py` に渡す。終了後は `pause` で待機する。初回は uv が `tool/settings_ui/.venv` を作成する。

##### ⑫ `README.md`、`README.ja.md`（各 77 行）

| 項目 | 内容 |
|---|---|
| 役割 | 設定エディタの説明。`README.md` は中国語、`README.ja.md` はその日本語版で、構成は同じ |
| 内容 | 画面の構成と言語、保存時の動作（書換え範囲、保存できない条件、バックアップ 20 件、監査記録、再起動）、プリセット・接続チェック・バックアップと復元・その他のキーの各機能、起動方法と引数、`127.0.0.1` 固定とログイン（`SETTINGS_UI_PASSWORD`）、ファイル構成、依存関係、テストの実行方法（`uv run --extra dev pytest`） |
| 備考 | 設計文書として `docs/plans/done/settings-gui-design.md` を参照している。ファイル名に反して `README.md` は英語ではなく中国語である。接続チェックについて「生成の費用も発生しない」と記すが、`embedding` チェックは埋め込み API へ 1 件の要求を送る（③を参照） |

##### ⑬ `tests/`（8 ファイル、1,761 行、テスト関数 152 件）

| ファイル | 行数 | テスト数 | 被検証対象と確認内容 |
|---|---|---|---|
| `test_env_file.py` | 85 | 8 | `env_file.py` の読込み：元ファイルの完全な再現、python-dotenv と同じ値、SHA-256、ファイルが無い場合、重複キー、解析不能行、BOM、`=` の無い行 |
| `test_env_writer.py` | 155 | 17 | `env_file.py` の書込み：特殊文字の値が読み戻せること、`${` の拒否、対象行のみの書換え、`export`・空白・行末コメントの保持、引用符内の `#`、複数行値、重複キー、大文字小文字、削除、管理セクションへの追加、改行コード、空ファイル、BOM |
| `test_i18n.py` | 132 | 10 | `i18n.py`、`field_text.py`、`schema.localize()`：3 言語とプレースホルダの一致、全グループ・全項目の訳、言語ごとの指摘・エラー文、言語間の保存ロック共有、言語別ページ |
| `test_p3.py` | 280 | 21 | `checks.py` とプリセット・復元：失敗の結果化と秘匿、無効機能の skipped、LLM モデルの有無、次元数の不一致、Spotify のリダイレクト先、Chroma のディレクトリ・メタデータ・コレクション非作成、未保存値によるチェック、プリセット一覧と差分、バックアップ一覧、復元 |
| `test_rules.py` | 207 | 20 | `rules.py`：各規則の発火条件と水準、実験の概要、検索モード |
| `test_save.py` | 251 | 23 | `service.plan()`／`save()`：行単位の書換え、管理セクション、削除、別名の移行、機密値が差分と `repr` に出ないこと、DSN のパスワード引継ぎ、保存の拒否条件、高リスクの確認、バックアップ・監査記録、外部変更の検出、世代削除、新規作成 |
| `test_schema_and_app.py` | 413 | 27 | `schema.py` と `app.py`：全項目の網羅、境界値・型・正式名、画面値から `.env` 文字列への変換、全イベントの非公開、機密値を画面へ送らないこと、編集から保存まで、依存スイッチ、重みの連動、接続チェック・プリセット・復元タブ、よく使う値、プレースホルダ |
| `test_service.py` | 238 | 26 | `service.load()`：取得元の判定と優先順位、別名、プロセス環境変数を暗黙に読まないこと、フォールバック、検証エラー、指摘の並び、機密値・DSN・不明な機密キーのマスク、綴り誤りの候補、外部キー、ファイルの欠落・重複・BOM・文字コード不正 |

ファイルを扱うテストは pytest の一時ディレクトリ上の `.env` を使い、リポジトリの `.env` には書き込まない。接続チェックのテストは、閉じたポート（`127.0.0.1:1`）またはテスト内で差し替えた処理を相手にする。

---

#### (3) 本パッケージが取り扱うデータ

| データ | 区分 | 保存先 | 備考 |
|---|---|---|---|
| API キー・トークン・クライアントシークレット（`LLM_API_KEY`、`EMBEDDING_API_KEY`、`AUDIO_EMBEDDING_API_KEY`、`OPENAI_API_KEY`、`SPOTIFY_TOKEN`、`SPOTIFY_CLIENT_SECRET`） | 認証情報・トークン | `.env`、`.env.bak/.env.*`（平文のまま複製される） | 画面・差分・監査記録には「設定済み」等のみを示す。12 文字以上の値は末尾 4 文字が現れる |
| DB 接続文字列（`DATABASE_URL`） | 認証情報・トークン（パスワードを含み得る） | `.env`、`.env.bak/.env.*` | 画面・差分・監査記録ではパスワード部分を `***` に置き換える。接続チェックで PostgreSQL への接続に使う |
| その他の設定値（URL、モデル名、重み、スイッチ等） | 運用情報 | `.env`、`.env.bak/`、監査記録 | 監査記録にはマスクなしで旧値・新値を記録する |
| 変更の監査記録 | 運用情報 | `.env.bak/settings-audit.log` | 日時、ファイルの絶対パス、バックアップ名、変更キー、マスク済みの旧値・新値。操作者の情報は記録しない |

本ツールはロガーを使用せず、ログ出力は行わない。個人を識別し得る情報・生体由来データは扱わない。認証情報は `.env` から読み、接続チェックでのみ各接続先へ送る（Spotify の値は送信しない）。

#### (4) 関連テスト・検証ツール
- `tool/settings_ui/tests/`（`tool/settings_ui` で `uv run --extra dev pytest`）：`test_env_file.py`（8 件）、`test_env_writer.py`（17 件）、`test_i18n.py`（10 件）、`test_p3.py`（21 件）、`test_rules.py`（20 件）、`test_save.py`（23 件）、`test_schema_and_app.py`（27 件）、`test_service.py`（26 件）。計 152 件（第 9 章を参照）
- リポジトリ直下の `tests/` に本ツールを対象とするテストはない
- 本ツールが読み書きする設定項目の定義は 4.8（`settings.py`、`settings_meta.py`）、項目の一覧は第 6 章を参照

---

### 4.15 DB 構築ツール：`tool/lyric_vdb_builder/`

#### (1) パッケージ概要

| 項目 | 内容 |
|---|---|
| 目的 | 推薦サービスが検索に使う楽曲・歌詞データを準備するための、ローカル実行の Web コンソール（FastAPI＋素の HTML/JS）と単体スクリプト。Spotify から利用者のプレイリストと保存済み楽曲を取り込み、LRCLIB から歌詞を補完し、歌詞をチャンクに分割し、埋め込みを計算して Chroma に登録し、その対応を PostgreSQL に書き戻す。あわせて、PostgreSQL（`music` スキーマ）の初期化用マイグレーションと、PostgreSQL・Chroma の Docker Compose 定義を含む |
| ファイル数／行数 | 31 ファイル／8,075 行（`docs/` を除く。Python 12 ファイル 3,059 行〈うちテスト 2 ファイル 133 行〉、Alembic 雛形 26 行・`alembic.ini` 37 行、SQL 339 行、フロントエンド 7 ファイル 891 行、Docker Compose 3 ファイル 66 行、`.env` 雛形 3 ファイル 137 行、`pyproject.toml` 18 行、`uv.lock` 2,608 行、README 2 ファイル 894 行） |
| 最終変更コミット | `43752b1`（2026-10-13、`.env` 雛形と Compose の調整）。`backend/`、`frontend/`、`tests/` は `0c4125a`（2026-10-06） |
| 呼び出し元 | 運用者が手動で起動する。Web 画面は `tool/lyric_vdb_builder` で `uv run uvicorn backend.app.main:app --host 127.0.0.1 --port 8080 --reload`（README の手順。起動用 `.bat` は無い）。スクリプトは `uv run python backend/scripts/build_lyrics_chunks.py`、`uv run python backend/scripts/sync_chroma_embeddings.py`。マイグレーションは `uv run alembic -c backend/db/postgres/alembic.ini upgrade head`。推薦サービス本体からは import も呼出しもされない |
| 独立したプロジェクトとしての構成 | 本リポジトリ直下とは別の uv プロジェクト（`pyproject.toml`、`uv.lock`。プロジェクト名 `api-test`）。本体パッケージ `tan-recommender` にも `tool/settings_ui/` にも依存しない |
| 本体との関係 | 同じ PostgreSQL データベース（既定 `music_reco`）を共有するが、本ツールは `music` スキーマ、本体は `public.music_*` のテーブルを使う。Alembic の版管理表も別で、本ツールは既定の `alembic_version`、本体は `alembic_version_recommender` を使う（本体 `alembic/env.py` のコメントによる）。本ツールが作る Chroma の歌詞コレクションを、本体が `CHROMA_COLLECTION` 等の設定で参照する |
| 待受アドレス・ポート | Web 画面：README の起動手順では `127.0.0.1:8080`（uvicorn の引数で決まる。`.env` の `APP_HOST`・`APP_PORT` はコード中で使われていない）。Docker Compose：PostgreSQL `5431`（コンテナ内も 5431）、Chroma `8000`（OpenAI 用）と `8100`（ローカル LLM 用、コンテナ内 8000）。Compose の `ports` はホスト側アドレスを指定していない |
| 永続化先 | PostgreSQL `music` スキーマ（14 表）、Chroma の歌詞コレクション、ブラウザの Cookie（Spotify のトークンを含むセッション）。Docker ボリューム `tool_pgdata`、`tool_chroma_data`、`tool_chroma_local_data` |
| 外部通信 | Spotify（`accounts.spotify.com` の認可・トークン、`api.spotify.com/v1` の Web API）、LRCLIB（`https://lrclib.net/api/search`）、埋め込み API（OpenAI 互換の `/embeddings`。既定はローカルの Ollama `http://127.0.0.1:11434/v1`、OpenAI 構成では `https://api.openai.com/v1`）、Chroma（HTTP）、PostgreSQL |
| 主な設定 | `tool/lyric_vdb_builder/.env` から読む。Web：`SESSION_SECRET`、`APP_NAME`、`PG_DSN`、`SPOTIFY_CLIENT_ID`、`SPOTIFY_CLIENT_SECRET`、`SPOTIFY_REDIRECT_URI`（既定 `http://127.0.0.1:8080/auth/spotify/callback`）、`SPOTIFY_SCOPES`、`LRCLIB_USER_AGENT`、`LRCLIB_APP_ID`。埋め込み同期：`EMBEDDING_PROVIDER`、`EMBEDDING_BASE_URL`、`EMBEDDING_API_KEY`、`EMBEDDING_MODEL`、`EMBEDDING_MODEL_VERSION`、`EMBEDDING_PROMPT_VERSION`、`EMBEDDING_DIMENSIONS`、`EMBEDDING_TIMEOUT_SECONDS`、`CHROMA_HOST`、`CHROMA_PORT`、`CHROMA_COLLECTION`、`CHROMA_NAMESPACE`、`VECTOR_STORE`、`VECTOR_COLLECTION_STRICT_VALIDATION`、`EMBED_PURPOSE`、`EMBEDDING_BATCH_SIZE`、`EMBED_MAX_BATCHES`、`LOG_LEVEL`（`OPENAI_*` の旧名も受け付ける）。チャンク分割：`LYRICS_CHUNK_BATCH_SIZE`、`LYRICS_CHUNK_MAX_LYRICS`、`LYRICS_CHUNK_TARGET_CHARS`、`LYRICS_CHUNK_MAX_CHARS`。共通：`DOTENV_FILE`。マイグレーション：`ALEMBIC_DATABASE_URL`／`PG_DSN`／`DATABASE_URL`。詳細は (2) 各項と第 6 章を参照 |

##### データ構築の流れ

```
[Dashboard /]  Spotify ログイン（Authorization Code + PKCE）→ トークンをセッション Cookie に保持
      │
[DB Console /db]
  ① Write Playlists ─► Spotify /me/playlists（先頭 10 件）＋ /playlists/{id}/items（全件）
  │                    → ingest_runs, spotify_users, playlists, songs, albums, artists,
  │                      tracks, track_artists, playlist_items
  ② Write Saved Tracks ─► Spotify /me ＋ /me/tracks（全件）→ … , saved_tracks
  ③ Write Lyrics ─► 歌詞の無い songs を選択 → LRCLIB /api/search（300 ms 間隔）
  │                 → lyrics（fetched／not_found）
  ④ Build Lyrics Chunks ─► lyrics → lyrics_chunks（同期歌詞を優先、目安 1,200 字・上限 1,600 字）
      │
[Vector DB Console /vector-db]
  ⑤ build embeddings ─► 未登録の lyrics_chunks → 埋め込み API /embeddings
                        → Chroma コレクションへ upsert → embeddings（upserted／failed）
```

##### エンドポイントの構成（`backend/app/main.py`）

| 分類 | パス | 処理 |
|---|---|---|
| 画面 | `GET /`、`GET /db`、`GET /vector-db`、`/static/*` | `frontend/` の HTML を `FileResponse` で返す。`/static` は `frontend/` を `StaticFiles` でマウントする |
| 稼働確認 | `GET /healthz` | 常に `{"status": "ok"}` |
| Spotify 認証 | `GET /auth/spotify/status`、`GET /auth/spotify/login`、`GET /auth/spotify/callback`、`POST /auth/spotify/refresh` | 認可状態の参照、PKCE による認可開始、コード交換、トークン更新 |
| Spotify データ | `GET /api/spotify/recently-played`、`/saved-tracks`、`/me`、`/playlists`、`/top-tracks`、`/playlists/{playlist_id}/items` | Spotify Web API の応答をそのまま返す（`/me` はセッションのスコープ一覧を付けて返す） |
| メイン DB | `POST /api/db/write-playlists`、`POST /api/db/write-saved-tracks`、`GET /api/db/preview`、`GET /api/db/lyrics-chunks-preview`、`GET /api/db/songs-without-lyrics`、`POST /api/db/write-lyrics`、`POST /api/db/build-lyrics-chunks` | 取込み、参照、歌詞の補完、チャンク分割 |
| LRCLIB | `POST /api/lrclib/search-missing-lyrics` | 本文で渡した曲（先頭 5 曲）を LRCLIB で検索し、結果を返すのみ（DB には書かない） |
| ベクトル DB | `POST /api/vector-db/build-embeddings`、`GET /api/vector-db/preview`、`GET /api/vector-db/main-db-preview` | 埋め込み同期、Chroma の参照、`music.embeddings` の参照 |

計 25 ルート（静的ファイルのマウントを除く）。いずれにも認証・認可の仕組みはない（Spotify 連携の API は、セッションに Spotify トークンが無ければ 401 を返す）。

---

#### (2) ファイル別説明

##### ① `backend/app/main.py`（486 行）

| 項目 | 内容 |
|---|---|
| 役割 | Web コンソールの FastAPI アプリケーション。上表のエンドポイントを定義し、DB 書込み・チャンク分割・埋め込み同期をスレッドプール（`run_in_threadpool`）で実行する |
| 主要な公開要素 | `app`、`settings`、`db_store`（`SpotifyDbStore`）、`LRCLIB_BASE_URL="https://lrclib.net"`、`LRCLIB_RETRY_STATUSES`（429、500、502、503、504）、`LRCLIB_MAX_ATTEMPTS=4`、`LRCLIB_MAX_RETRY_WAIT_SECONDS=30.0`、`LRCLIB_REQUEST_INTERVAL_SECONDS=0.3`、各エンドポイント関数 |
| 処理概要 | ・Starlette の `SessionMiddleware`（鍵 `SESSION_SECRET`、`same_site="lax"`、`https_only=False`）を登録する。OAuth の `state`、PKCE の `code_verifier`、Spotify のトークン（`access_token`、`refresh_token`、`expires_at`、`scope` 等）をセッションに保持する<br>・Spotify 連携の各 API は、`expires_at` を過ぎていれば `refresh_token` で更新してから呼ぶ<br>・`write-playlists`：`/me/playlists`（limit 50）の先頭 10 件について、`/playlists/{id}/items` を 50 件ずつ（市場 `JP`、最大 200 ページ）取得し、`db_store.write_playlists_snapshot()` に渡す<br>・`write-saved-tracks`：`/me` と、`/me/tracks` の全件（50 件ずつ、最大 200 ページ）を取得し、`db_store.write_saved_tracks_snapshot()` に渡す<br>・`write-lyrics`：入力 `limit`（1〜50、既定 5）。歌詞の無い曲を `limit` 件選び、LRCLIB の `/api/search` に `track_name`（必須）、`artist_name`、`album_name` を付けて 1 曲ずつ 300 ms 間隔で検索し、`db_store.write_lyrics_from_lrclib_results()` で書き込む<br>・`build-lyrics-chunks`：`build_lyrics_chunks_in_db()` を `batch_size=50`、`max_lyrics=500`、`target_chars=1200`、`max_chars=1600`、`force=False` で呼ぶ<br>・`build-embeddings`：入力 `batch_size`（1〜128、既定 4）、`max_batches`（1〜100、既定 50）で `sync_embeddings()` を呼ぶ<br>・`preview` 系の `limit` は既定 25（`songs-without-lyrics` は 50） |
| LRCLIB への要求 | ヘッダ `User-Agent`（既定 `TAN_recommender-lyric_vdb_builder v0.1.0 (https://github.com/jsshinji/TAN_recommender)`、`LRCLIB_USER_AGENT` で変更可）、`Accept: application/json`、`LRCLIB_APP_ID` 設定時のみ `Lrclib-App-Id`。429・5xx・通信エラーは `Retry-After`（無ければ 1、2、4 秒、上限 30 秒）待って最大 4 回まで試行する。タイムアウト 20 秒 |
| 依存 | `fastapi`、`starlette`、`httpx`、`config`、`db_store`、`spotify`、`backend.scripts.build_lyrics_chunks`、`backend.scripts.sync_chroma_embeddings` |
| 永続化 | `db_store` とスクリプトに委譲。トークンはサーバー側に保存せず、セッション Cookie に入れる |
| 外部通信 | Spotify（`spotify.py` 経由）、LRCLIB `GET https://lrclib.net/api/search` |
| 障害時の挙動 | Spotify・LRCLIB の失敗は `HTTPException`（LRCLIB は 502）とし、相手先の状態コードと応答本文を `detail` に含めて返す。Spotify 未設定時の `login` は 500。OAuth の `state` 不一致・セッション欠落は 400 |
| 備考 | ・セッション Cookie は署名付きだが暗号化されないため、Spotify のアクセストークンと更新トークンは Cookie の中に読める形で入る。`SESSION_SECRET` が未設定なら既定値 `change-me-in-env` で署名する<br>・`/api/spotify/me`、`/api/spotify/top-tracks`、`/api/lrclib/search-missing-lyrics`、`/healthz` は `frontend/` から呼ばれていない<br>・FastAPI の既定設定のまま生成しているため `/docs`、`/redoc`、`/openapi.json` も公開される |

##### ② `backend/app/db_store.py`（995 行）

| 項目 | 内容 |
|---|---|
| 役割 | PostgreSQL `music` スキーマへの書込みと参照（psycopg 3 による素の SQL） |
| 主要な公開要素 | `MAX_PLAYLISTS_FOR_DB=10`、`DbWriteResult`、`LyricsWriteResult`、`SavedTracksWriteResult`、`SpotifyDbStore`（`write_playlists_snapshot()`、`write_saved_tracks_snapshot()`、`preview()`、`preview_lyrics_chunks()`、`preview_embeddings()`、`list_songs_without_lyrics()`、`write_lyrics_from_lrclib_results()`） |
| 処理概要 | ・取込み 1 回ごとに `ingest_runs` に `status='running'`、`source='spotify'`、`market='JP'` の行を作り、終了時に `success` と処理件数で更新する<br>・楽曲は `songs`（同一曲の束ね）と `tracks`（Spotify の曲）に分ける。`songs.canonical_key` は ISRC があれば `isrc:<ISRC>`、無ければ `fallback:<正規化した曲名>\|<正規化したアーティスト名の連結>\|<再生時間 ms>`。正規化は小文字化と空白の圧縮<br>・`albums`、`artists`、`spotify_users`、`playlists`、`tracks`、`saved_tracks` は Spotify ID をキーに upsert し、`raw_json` に Spotify の応答をそのまま保存する。`track_artists` は曲ごとに削除して入れ直す（先頭を主アーティストとする）<br>・`playlist_items` は取込み回（`run_id`）ごとに行を作る（`run_id`、プレイリスト、位置で一意）。エピソードは `item_type='episode'` として ID のみ保存する<br>・歌詞の無い曲の選択：`plain_text`・`synced_text` のいずれも空の曲を、LRCLIB 未検索の曲を先に、次に最終検索日時の古い順に選ぶ<br>・LRCLIB の結果は `plainLyrics` が空でない最初の候補を採用し、`lyrics` に `status='fetched'`（`lyrics_hash` は本文と同期歌詞の SHA-256、`provider_metadata` に LRCLIB のレコードと検索条件）で upsert する。候補が無ければ `status='not_found'` の行を upsert する<br>・`preview()`：14 表の件数、LRCLIB の状態別件数（`fetched`／`not_found`／`unsearched`）、直近の `ingest_runs`（10 件）、`playlists`・`tracks`（各 20 件）、`playlist_items`・`saved_tracks`（各 50 件）を返す |
| 依存 | `psycopg`、`config.Settings` |
| 永続化 | `music.ingest_runs`、`spotify_users`、`playlists`、`songs`、`albums`、`artists`、`tracks`、`track_artists`、`playlist_items`、`saved_tracks`、`lyrics`（書込み）。`lyrics_chunks`、`embeddings`、`enrichment_jobs` は参照のみ |
| 外部通信 | PostgreSQL（`PG_DSN`） |
| 障害時の挙動 | 各メソッドは 1 つの接続・トランザクションで処理し、例外時は psycopg の接続コンテキストによりロールバックされる（`ingest_runs` の行も残らない） |
| 備考 | `ingest_runs.status='failed'` と `error_message` を書き込む処理はない。`enrichment_jobs` に書き込む処理はない |

##### ③ `backend/app/spotify.py`（114 行）

| 項目 | 内容 |
|---|---|
| 役割 | Spotify の OAuth（Authorization Code + PKCE）と Web API 呼出し |
| 主要な公開要素 | `SPOTIFY_AUTH_URL`、`SPOTIFY_TOKEN_URL`、`SPOTIFY_API_BASE`、`build_pkce_pair()`、`build_authorize_url()`、`exchange_code_for_token()`、`refresh_access_token()`、`spotify_get()` |
| 処理概要 | ・PKCE：48 バイトの乱数から `code_verifier` を作り、SHA-256 の `code_challenge`（`S256`）を付けて `https://accounts.spotify.com/authorize` へ誘導する<br>・トークン交換・更新：`POST https://accounts.spotify.com/api/token`。`SPOTIFY_CLIENT_SECRET` が設定されていれば送信本文に含める。`expires_at` は「現在時刻＋`expires_in`−30 秒」。更新応答に `refresh_token` が無ければ元の値を引き継ぐ<br>・`spotify_get()`：`GET https://api.spotify.com/v1{path}` に `Authorization: Bearer` を付ける |
| 外部通信 | `accounts.spotify.com`、`api.spotify.com`（いずれもタイムアウト 20 秒） |
| 障害時の挙動 | 交換失敗は 400、更新失敗は 401、API 失敗は相手の状態コードで `HTTPException` とし、Spotify の応答本文を `detail` に含める |
| 備考 | 要求するスコープは既定で `user-read-recently-played`、`user-library-read`、`playlist-read-private`、`playlist-read-collaborative`、`user-top-read`（いずれも読取り） |

##### ④ `backend/app/config.py`（69 行）

| 項目 | 内容 |
|---|---|
| 役割 | Web コンソールの設定 |
| 主要な公開要素 | `Settings`（pydantic `BaseModel`）、`get_settings()`（キャッシュ付き） |
| 処理概要 | モジュール読込み時に引数なしの `load_dotenv()` を呼ぶ（python-dotenv の既定動作により、呼出し元ファイルのディレクトリから上位へ `.env` を探す）。その後、`os.getenv` で各値を読む |
| 主な設定と既定値 | `APP_NAME`（`API Test`）、`APP_HOST`（`127.0.0.1`）、`APP_PORT`（8080）、`SESSION_SECRET`（`change-me-in-env`）、`SPOTIFY_CLIENT_ID`・`SPOTIFY_CLIENT_SECRET`（空）、`SPOTIFY_REDIRECT_URI`、`SPOTIFY_SCOPES`、`PG_DSN`（`postgresql://music_app:****@127.0.0.1:5431/music_reco`）、`LRCLIB_USER_AGENT`、`LRCLIB_APP_ID` |
| 備考 | `APP_HOST`、`APP_PORT` は読み込むがどこからも使われていない（待受は uvicorn の引数で決まる） |

##### ⑤ `backend/app/__init__.py`、`backend/scripts/__init__.py`（各 1 行）

パッケージ宣言用のファイル。内容はコメント 1 行のみで、処理は持たない。

##### ⑥ `backend/scripts/build_lyrics_chunks.py`（342 行）

| 項目 | 内容 |
|---|---|
| 役割 | `music.lyrics` の歌詞を分割し、`music.lyrics_chunks` に書き込む。Web の `/api/db/build-lyrics-chunks` からも、コマンドラインからも使う |
| 主要な公開要素 | `Chunk`、`ChunkBuildResult`、`parse_args()`、`load_settings()`、`split_plain_text_into_units()`、`build_plain_text_chunks()`、`parse_lrc_lines()`、`build_synced_text_chunks()`、`build_chunks_for_lyrics()`、`fetch_candidate_lyrics()`、`replace_chunks_for_lyrics()`、`build_lyrics_chunks_in_db()`、`main()` |
| 入力 | コマンドライン引数 `--batch-size`（既定 50）、`--max-lyrics`（500）、`--target-chars`（1,200）、`--max-chars`（1,600）、`--force`。既定値は `LYRICS_CHUNK_*` 環境変数で変更可。`PG_DSN`（`DOTENV_FILE`、既定 `.env` から読む） |
| 主な判定規則 | ・`synced_text` があれば LRC 形式（`[mm:ss.xx]`）の各行を時刻付きで読み、行を順に足して `target_chars` 以上で区切る。足すと `max_chars` を超える場合はその前で区切る。チャンクに開始・終了時刻（ms）を付ける<br>・同期歌詞から 1 件も作れなければ `plain_text` を使う。空行で節に分け、600 字を超える節は行単位、1 行なら文末記号（`.!?`）で分けたうえで、同じ規則でまとめる<br>・`token_count` は空白区切りの語数による概算<br>・対象は本文のある `lyrics` のうち、`--force` なしならチャンクが未作成のもの |
| 永続化 | 歌詞 1 件ごとに既存の `lyrics_chunks` を削除してから挿入する（`chunk_hash` は本文の SHA-256、`metadata` に分割方式）。バッチごとにコミットする |
| 外部通信 | PostgreSQL |
| 出力 | 処理件数を JSON で標準出力に出す（コマンドライン実行時） |
| 備考 | `embeddings.chunk_id` は `ON DELETE CASCADE` のため、`--force` で再分割すると対応する `music.embeddings` の行も削除される。Chroma 側のベクトルは削除されない |

##### ⑦ `backend/scripts/sync_chroma_embeddings.py`（705 行）

| 項目 | 内容 |
|---|---|
| 役割 | 未登録の歌詞チャンクを OpenAI 互換の埋め込み API で埋め込み、Chroma に upsert し、対応を `music.embeddings` に記録する。Web の `/api/vector-db/*` からも、コマンドラインからも使う |
| 主要な公開要素 | `Settings`、`SyncResult`、`ChromaPreviewResult`、`load_settings()`、`load_settings_for_runtime()`、`FETCH_SQL`、`UPSERT_SUCCESS_SQL`、`UPSERT_FAILED_SQL`、`build_vector_id()`、`fetch_candidates()`、`create_embedding_client()`、`embed_texts()`、`probe_embedding_dimensions()`、`build_row_metadata()`、`run_once()`、`expected_collection_metadata()`、`validate_collection_metadata()`、`sync_embeddings()`、`preview_chroma()`、`main()` |
| 入力 | `DOTENV_FILE`（既定 `.env`、カレントディレクトリ基準）の環境変数、コマンドライン引数 `--batch-size`、`--max-batches`、`--log-level` |
| 主な設定と既定値 | `EMBEDDING_PROVIDER`（`openai`／`openai_compatible`／`ollama`。未設定時は `OPENAI_API_KEY` があれば `openai`、無ければ `openai_compatible`）、`EMBEDDING_BASE_URL`／`OPENAI_BASE_URL`（`openai` は `https://api.openai.com/v1`、他は `http://127.0.0.1:11434/v1`）、`EMBEDDING_API_KEY`／`OPENAI_API_KEY`（`openai` で未設定ならエラー。他は `ollama` を補う）、`EMBEDDING_MODEL`（`qwen3-embedding:4b`）、`EMBEDDING_MODEL_VERSION`（`local-v1`）、`EMBEDDING_PROMPT_VERSION`（`lyrics-v1`）、`EMBEDDING_DIMENSIONS`（任意）、`EMBEDDING_TIMEOUT_SECONDS`（120）、`CHROMA_HOST`（`127.0.0.1`）、`CHROMA_PORT`（8000）、`CHROMA_COLLECTION`（`music_lyrics_qwen3_embedding_4b_local_v1_lyrics_v1`）、`CHROMA_NAMESPACE`（`default`）、`VECTOR_STORE`（`chroma`）、`VECTOR_COLLECTION_STRICT_VALIDATION`（true）、`EMBED_PURPOSE`（`lyrics_semantic`）、`EMBEDDING_BATCH_SIZE`（4）、`EMBED_MAX_BATCHES`（50） |
| 処理概要 | ・開始時に固定文 `dimension probe for semantic music retrieval` を埋め込んで次元数を確かめる<br>・Chroma に `HttpClient` で接続し、コレクションを `get_or_create_collection()` で用意する。新規作成時のメタデータは `hnsw:space=cosine`、プロバイダ、モデル、モデル版、プロンプト版、次元数。厳格検証が有効なら既存コレクションのメタデータと照合し、不一致はエラーとする<br>・候補は、本文が空でないチャンクのうち、同じ格納先・名前空間・モデル・モデル版・プロンプト版・コレクション名の `embeddings` 行が無いか、`status` が `created`／`failed` のもの（ID 順、`batch_size` 件）<br>・ベクトル ID は「格納先\|コレクション\|名前空間\|チャンク ID\|モデル\|モデル版\|プロンプト版」の SHA-256<br>・Chroma には ID、ベクトル、チャンク本文（`documents`）、メタデータ（曲 ID、歌詞 ID、チャンク ID、Spotify 曲 ID、プロバイダ、モデル、版、名前空間、コレクション名）を upsert し、成功後に `embeddings` を `status='upserted'` で upsert する<br>・`max_batches` 回、または候補が無くなるまで繰り返す<br>・`preview_chroma()`：既存コレクションを `get_collection()` で開き（作成しない）、先頭の件を ID・本文・メタデータで返す |
| 永続化 | Chroma コレクション、`music.embeddings`（一意キーはチャンク ID・モデル・モデル版・プロンプト版） |
| 外部通信 | 埋め込み API `POST {EMBEDDING_BASE_URL}/embeddings`（openai SDK 経由。歌詞チャンクの本文を送る）、Chroma（HTTP）、PostgreSQL |
| 障害時の挙動 | バッチ内で失敗した場合はロールバックし、対象チャンクを `status='failed'`（`metadata.error` に例外文の先頭 2,000 字）で記録してから、その回の同期を `stopped_reason="failed:<例外名>"` で打ち切る。失敗したチャンクは次回の候補に含まれる。次元数の確認や Chroma への接続での失敗はそのまま例外となる（Web では 500） |
| ログ出力 | ロガー `sync_chroma_embeddings` でバッチごとの件数と失敗時の例外（スタックトレース）を出す。コマンドライン実行時のみ `logging.basicConfig` を設定する |
| 備考 | 既定値どうしの組合せ（ポート 8000 とローカルモデル用のコレクション名）は、README・`.env` 雛形の対応（ローカルモデルは 8100）と一致しない。実運用は `.env` 雛形の値を使う前提である |

##### ⑧ `backend/db/postgres/alembic.ini`（37 行）、`alembic/env.py`（66 行）、`alembic/script.py.mako`（26 行）

| 項目 | 内容 |
|---|---|
| 役割 | 本ツール用の Alembic 設定、実行環境、リビジョン雛形 |
| 内容 | `alembic.ini`：`script_location=%(here)s/alembic`、`sqlalchemy.url=postgresql+psycopg://music_app:****@127.0.0.1:5431/music_reco`、ログ設定（root WARN、alembic INFO）。`env.py`：接続先を `ALEMBIC_DATABASE_URL`、`PG_DSN`、`DATABASE_URL`、`alembic.ini` の順に採用する。`target_metadata=None`（自動生成は使わない）、`compare_type=True`、オフライン・オンライン両対応。版管理表は既定の `alembic_version` |
| 備考 | 本体の Alembic（4.11）とは別系統で、共通のリビジョンを持たない |

##### ⑨ `backend/db/postgres/alembic/versions/20260824_0001_init_main_db.py`（147 行）

| 項目 | 内容 |
|---|---|
| 役割 | `music` スキーマ全体を作る初期リビジョン（リビジョン ID `20260824_0001`、親なし。本ツールの唯一のリビジョン） |
| 処理概要 | `upgrade()`：`init/001_schema.sql` を読み、引用符・コメント・ドル引用（`$$`）を考慮して `;` で文に分け、1 文ずつ実行する。`downgrade()`：`DROP SCHEMA IF EXISTS music CASCADE` |
| 備考 | 旧リビジョンからの移行には対応しない（README による） |

##### ⑩ `backend/db/postgres/init/001_schema.sql`（339 行）

| 項目 | 内容 |
|---|---|
| 役割 | `music` スキーマの DDL |
| 列挙型（6） | `run_status`（running／success／failed）、`media_item_type`（track／episode／unknown）、`lyrics_status`（fetched／not_found／failed／blocked）、`embedding_status`（created／upserted／failed／deleted）、`job_type`（lyrics_fetch／lyrics_nlp／lyrics_embed）、`job_status`（pending／running／done／failed／cancelled） |
| 表（14） | `ingest_runs`（取込み回）、`spotify_users`（Spotify 利用者 ID、表示名、URL、生 JSON）、`songs`（`canonical_key` 一意、ISRC は非 NULL のとき一意）、`playlists`（名前、説明、公開・共同編集、所有者、曲数、スナップショット ID、画像、生 JSON）、`albums`、`artists`、`tracks`（曲名、アルバム、再生時間、人気度、ISRC、販売市場、生 JSON ほか）、`track_artists`、`playlist_items`（取込み回ごとの位置、追加日時、追加した利用者）、`saved_tracks`（利用者 × 曲、保存日時）、`lyrics`（出典、本文、同期歌詞、ハッシュ、ライセンス文、出典メタデータ、状態）、`lyrics_chunks`（本文、語数、開始・終了 ms、ハッシュ）、`embeddings`（格納先、名前空間、ベクトル ID、モデル、版、次元数、用途、状態、メタデータ）、`enrichment_jobs`（非同期処理の待ち行列。いずれかの対象 ID が必須） |
| その他 | 関数 `music.touch_updated_at()` と、`updated_at` を持つ 10 表の更新トリガー。外部キーは `lyrics`→`songs`、`lyrics_chunks`→`lyrics`、`embeddings`→`lyrics_chunks` 等が `ON DELETE CASCADE` |
| 備考 | `CREATE TRIGGER` に `IF NOT EXISTS` が無いため、同じデータベースに再実行すると失敗する。`lyrics.license_text`・`language_code`、`songs.language_hint`、`enrichment_jobs` と `job_type`／`job_status` は、本ツールのコードから値を書き込まれない |

##### ⑪ `frontend/`（7 ファイル）

| ファイル | 行数 | 内容 |
|---|---|---|
| `index.html`、`app.js` | 75、312 | Dashboard。Spotify の認可状態表示、ログイン（`/auth/spotify/login` へ遷移）、トークン更新、`recently_played`・`saved_tracks`・`playlists` の取得と生応答の表示、先頭 10 プレイリストの全曲一覧、LRCLIB 欄（件数スライダー 1〜50、既定 10 で `POST /api/db/write-lyrics?limit=N` を実行し、結果と未取得曲一覧を表示） |
| `db.html`、`db.js` | 51、110 | DB Console。`Write Playlists Into Main DB`、`Write Saved Tracks Into Main DB`、`Write Lyrics Into Main DB`（`limit` 指定なし＝5 曲）、`Build Lyrics Chunks`、`Preview Current Main DB`、`lyrics chunks check`（25 件） |
| `vector_db.html`、`vector_db.js` | 56、97 | Vector DB Console。`build embeddings`（batch-size 1〜128、既定 4、max-batches 1〜100、画面の既定 2）、`peak DB`（Chroma の 25 件）、`main DB check`（`music.embeddings` の 25 件） |
| `styles.css` | 190 | 3 画面共通のスタイル |

画面はすべて同一オリジンの API を `fetch`（`credentials: "include"`）で呼び、応答の JSON をそのまま画面に表示する。外部のスクリプト・フォントは読み込まない。Spotify のトークン値は画面に表示しない（`/auth/spotify/status` の有効期限とスコープのみ）。

##### ⑫ `docker-compose.postgres.yml`（27 行）、`docker-compose.chroma.yml`（19 行）、`docker-compose.chroma.local.yml`（20 行）

| ファイル | サービス／コンテナ名 | イメージ | ポート | ボリューム | 備考 |
|---|---|---|---|---|---|
| `docker-compose.postgres.yml` | `postgres`／`MainDB_postgres16` | `postgres:16` | `5431:5431`（`postgres -p 5431 -c listen_addresses=*`） | `pgdata`（`tool_pgdata`） | DB `music_reco`、利用者 `music_app`、パスワード `****`（ファイルに平文で記載）、`TZ=Asia/Tokyo`、`pg_isready` による 10 秒間隔のヘルスチェック |
| `docker-compose.chroma.yml` | `chroma`／`VectorDB_chroma` | `chromadb/chroma`（タグ指定なし） | `8000:8000` | `chroma_data`（`tool_chroma_data`） | OpenAI 埋め込み（`text-embedding-3-small`、1,536 次元）用 |
| `docker-compose.chroma.local.yml` | `chroma_local`／`VectorDB_chroma_local` | `chromadb/chroma`（タグ指定なし） | `8100:8000` | `chroma_local_data`（`tool_chroma_local_data`） | ローカル LLM 埋め込み（`qwen3-embedding:4b`、2,560 次元）用 |

3 ファイルとも `name: tool`（移動前のディレクトリ名）を固定し、既存のボリュームを引き継ぐ。いずれも `restart: unless-stopped`。`init/001_schema.sql` はコンテナの初期化には使わず、スキーマは Alembic で作る。

##### ⑬ `.env.example`（37 行）、`.env.local.example`（46 行）、`.env.openai.example`（54 行）

| ファイル | 埋め込み | Chroma | 備考 |
|---|---|---|---|
| `.env.example` | `openai_compatible`、`http://127.0.0.1:11434/v1`、`qwen3-embedding:4b`、2,560 次元 | `127.0.0.1:8100`、`music_lyrics_qwen3_embedding_4b_local_v1_lyrics_v1` | 汎用の雛形。`SPOTIFY_CLIENT_ID`／`SECRET` は `your_spotify_client_*` の仮値。`LRCLIB_*` はコメントで例示 |
| `.env.local.example` | `ollama`、同上 | 同上 | Ollama による完全ローカル構成。API キーは仮値 `ollama` |
| `.env.openai.example` | `openai`、`https://api.openai.com/v1`、`text-embedding-3-small`、1,536 次元、タイムアウト 30 秒、バッチ 32 | `127.0.0.1:8000`、`music_lyrics_openai_v1_lyrics_v1_cosine` | `EMBEDDING_API_KEY` は仮値。音声検索を併用する場合は `TAN_audio_VDBBuilder` の 8001 インスタンスに切り替える旨をコメントで記す |

3 ファイルとも `PG_DSN=postgresql://music_app:****@127.0.0.1:5431/music_reco`、`SESSION_SECRET=replace-with-a-random-secret`（仮値）、`SPOTIFY_REDIRECT_URI=http://127.0.0.1:8080/auth/spotify/callback` を含む。運用時は `tool/lyric_vdb_builder/.env` に複製する（`.env` は Git の管理対象外）。

##### ⑭ `pyproject.toml`（18 行）、`uv.lock`（2,608 行）

| 項目 | 内容 |
|---|---|
| プロジェクト | 名前 `api-test`、バージョン `0.1.0`、説明 `API test dashboard with FastAPI and Spotify OAuth`、Python 3.12 以上（本体・設定エディタは 3.11 以上） |
| 実行時依存 | `fastapi>=0.115.0`、`uvicorn[standard]>=0.30.0`、`httpx>=0.27.0`、`python-dotenv>=1.0.1`、`pydantic>=2.7.0`、`itsdangerous>=2.2.0`、`sqlalchemy>=2.0.0`、`alembic>=1.13.0`、`openai>=1.0.0`、`psycopg[binary]>=3.2.0`、`chromadb>=1.0.0` |
| ロックファイル | 形式 version 1（revision 3）、Python 3.12 以上、パッケージ 96 件（本プロジェクト自身〈`virtual`〉を含む）。取得元は PyPI |
| 備考 | 追加依存（extras）、テストランナー、ツール設定は無い |

##### ⑮ `README.md`、`README.ja.md`（各 447 行）

| 項目 | 内容 |
|---|---|
| 役割 | 本ツールの説明。`README.md` は中国語、`README.ja.md` はその日本語版 |
| 内容 | 処理の全体像、3 画面のボタンと処理、エンドポイント一覧、`music` スキーマの主な表、ディレクトリ構成、環境変数と `.env` 雛形の選び方、起動手順（`uv sync`、PostgreSQL・Chroma の起動、Alembic による初期化、uvicorn の起動）、単体スクリプトの実行方法、既知の制限、関連文書（`docs/` 配下） |
| 備考 | 実装との相違：・Dashboard のボタンとして `top_tracks`、`debug_scope_via_me`、`debug_access_token`、`list up songs`、`search lyrics records` を挙げるが、`index.html` には無く、実際は `search and write lyrics`（件数スライダー付き）である<br>・`POST /api/db/write-saved-tracks`、DB Console の `Write Saved Tracks Into Main DB`、表 `saved_tracks` の記載がない<br>・LRCLIB の再試行を「429／503 で最大 3 回」とするが、実装は 429・500・502・503・504 と通信エラーで最大 4 回試行（再試行 3 回）<br>・テストの実行方法の記載がない<br>・ファイル名に反して `README.md` は中国語である |

##### ⑯ `tests/`（2 ファイル、133 行、テスト関数 5 件）

| 項目 | 内容 |
|---|---|
| ファイル | `tests/__init__.py`（1 行、docstring のみ）、`tests/local_embedding_contract.py`（132 行） |
| 被検証対象 | `backend/scripts/sync_chroma_embeddings.py` の `load_settings()`、`embed_texts()`、`build_vector_id()`、`expected_collection_metadata()`、`validate_collection_metadata()` |
| テスト数 | 5（unittest 形式。`LocalEmbeddingSettingsTests` 2 件、`EmbeddingContractTests` 3 件） |
| 確認内容 | ・Ollama 構成では OpenAI のキーを要求せず、モデル・次元数・バッチ件数・仮キー `ollama` が設定どおりになる<br>・旧名の `OPENAI_*` だけを設定した場合に `openai` プロバイダと `https://api.openai.com/v1` が選ばれる<br>・`embed_texts()` が `dimensions` を渡し、応答を `index` 順に並べ直す（偽のクライアントを使用）<br>・コレクション名が異なればベクトル ID が変わる<br>・厳格検証でモデル名が異なるコレクションを拒否する |
| 外部依存 | なし（環境変数を `patch.dict` で差し替え、存在しない `.env` を指定する。DB・Chroma・埋め込み API には接続しない） |
| 備考 | ファイル名が `test*.py` ではないため、pytest や `python -m unittest discover` の既定では収集されない。`tool/lyric_vdb_builder` で `uv run python -m unittest tests.local_embedding_contract` のように明示して実行する必要がある。`pyproject.toml` に pytest は含まれない |

---

#### (3) 本パッケージが取り扱うデータ

| データ | 区分 | 保存先 | 備考 |
|---|---|---|---|
| Spotify 利用者 ID、表示名、プロフィールの生 JSON（`/me`、プレイリスト所有者、プレイリストに曲を追加した利用者） | 個人を識別し得る情報 | `music.spotify_users`、`playlists.owner_user_id`、`playlist_items.added_by_user_id` | 共同編集プレイリストでは、ログインした本人以外の利用者 ID・表示名も保存される |
| 保存済み楽曲と保存日時、プレイリストの名前・説明・収録曲・追加日時 | 個人の嗜好 | `music.saved_tracks`、`playlists`、`playlist_items`（`raw_json` を含む） | プレイリストは取込みのたびに `playlist_items` の行が追加される（削除処理はない） |
| 最近再生した曲、よく聴く曲 | 利用履歴・個人の嗜好 | 保存しない | `/api/spotify/recently-played`、`/top-tracks` は応答を画面へそのまま返すのみ |
| 楽曲・アルバム・アーティストのメタデータ | 一般情報 | `music.songs`、`tracks`、`albums`、`artists`、`track_artists` | Spotify の応答を `raw_json` に保持する |
| 歌詞本文・同期歌詞と、その分割チャンク | 一般情報（第三者の著作物） | `music.lyrics`、`lyrics_chunks`、Chroma の `documents` | LRCLIB から取得する。`license_text` は記録しない。埋め込み時に本文を埋め込み API（OpenAI 構成では OpenAI）へ送る |
| 埋め込みベクトルと対応表 | 一般情報 | Chroma、`music.embeddings` | |
| Spotify のアクセストークン・更新トークン | 認証情報・トークン | ブラウザのセッション Cookie（署名のみ、暗号化なし） | サーバー側には保存しない。`SESSION_SECRET` で署名する |
| Spotify クライアント ID・シークレット、`SESSION_SECRET`、埋め込み API キー、DB 接続文字列 | 認証情報・トークン | `tool/lyric_vdb_builder/.env`（Git の管理対象外） | 雛形・コード・`alembic.ini`・Compose には、ローカル開発用の DB パスワードが平文で記載されている |
| 取込み・同期の記録 | 運用情報 | `music.ingest_runs`、`embeddings.metadata.error` | |

ログ出力は `sync_chroma_embeddings.py` のロガー（バッチ件数、失敗時の例外）のみで、個人データは出力しない。Web 画面は uvicorn の既定のアクセスログを用い、OAuth コールバックのクエリ（`code`、`state`）を含む要求行が記録され得る。エラー応答には Spotify・LRCLIB の応答本文をそのまま含める。

#### (4) 関連テスト・検証ツール
- `tool/lyric_vdb_builder/tests/`：`local_embedding_contract.py`（5 件）。`tests/__init__.py` はテストを含まない（第 9 章を参照）
- `db_store.py`、`main.py`、`spotify.py`、`build_lyrics_chunks.py`、Alembic リビジョンを対象とするテストはない
- 検証手段として、Web 画面の `Preview Current Main DB`、`lyrics chunks check`、`peak DB`、`main DB check` が DB と Chroma の内容を表示する
- リポジトリ直下の `tests/` に本ツールを対象とするテストはない

---

### 4.16 設定・ビルド関連：`pyproject.toml`、`uv.lock`、`.env*.example`、`.gitignore`、`README.md`、`CHANGELOG.md`、`tool/README*.md`

#### (1) パッケージ概要

| 項目 | 内容 |
|---|---|
| 目的 | Python プロジェクトの定義と依存関係の固定、環境変数のひな形（全項目版と、構成別の 2 種類）、Git の管理対象外の指定、および推薦サービスとツール群の概要説明・変更履歴 |
| ファイル数／行数 | 10 ファイル／4,840 行（本節の対象。`alembic.ini` は 4.11、`tool/settings_ui/`・`tool/lyric_vdb_builder/` 配下の設定ファイルは 4.14・4.15 を参照） |
| 最終変更コミット | `bf6815e`（2026-10-13） |
| 呼び出し元 | `uv`（`pyproject.toml`、`uv.lock`）、`RecommenderCoreSettings`（`.env`。`.env*.example` はそのひな形）、`scripts/gen_env_example.py`（`.env.example` の生成）、設定エディタ（4.14。`.env.example` 等を参照）、`tests/unit/test_env_examples.py`、Git（`.gitignore`） |
| 永続化先 | なし |
| 外部通信 | なし（`uv sync` 実行時に PyPI から取得する） |
| 主な設定 | 第 6 章を参照 |

#### 環境変数ひな形の違い

| ファイル | 想定する構成 | 作成方法 | 有効な行 | LLM（クエリ改写） | embedding（歌詞） | Chroma | DB |
|---|---|---|---|---|---|---|---|
| `.env.example` | 構成を問わない全項目の一覧（既定値と説明） | `scripts/gen_env_example.py` で生成（手編集禁止） | なし（全 96 キーがコメント行） | コード既定（`openai_compatible`。接続先・キー・モデルは空欄のため `OPENAI_BASE_URL`（既定 `https://api.openai.com/v1`）等の旧設定に代替） | 同左（`OPENAI_EMBEDDING_MODEL` 既定 `text-embedding-3-small` に代替） | 未設定（`CHROMA_PERSIST_PATH=./.chroma` のローカル永続化） | コード既定 `postgres:****@localhost:5432/eos_music` |
| `.env.local.example` | 完全ローカル構成（外部 AI の API キー不要） | 手書き | 49 キー | Ollama `qwen3:4b-instruct`（`http://127.0.0.1:11434/v1`）。llama.cpp（`start_llama_server_vulkan.bat`）用の代替値をコメントで併記 | Ollama `qwen3-embedding:4b`、2,560 次元、バッチ 4、タイムアウト 120 秒 | `127.0.0.1:8100`、`music_lyrics_qwen3_embedding_4b_local_v1_lyrics_v1` | `music_app:****@127.0.0.1:5431/music_reco` |
| `.env.openai.example` | OpenAI API 利用構成 | 手書き | 48 キー（`OLLAMA_IMAGE` を除き `.env.local.example` と同じキー） | OpenAI `gpt-4.1`（`https://api.openai.com/v1`） | OpenAI `text-embedding-3-small`、1,536 次元、バッチ 32、タイムアウト 30 秒 | `127.0.0.1:8000`、`music_lyrics_openai_v1_lyrics_v1_cosine` | 同上 |

構成別の 2 ファイルに共通する値：Spotify の接続先・リダイレクト URI（`http://127.0.0.1:18090/v1/spotify/callback`）・スコープ・市場 `JP`、`LRCLIB_BASE_URL`、音声検索は無効（`AUDIO_RETRIEVAL_ENABLED=false`、CLAP `http://127.0.0.1:8091/v1`、`laion/larger_clap_general`、512 次元、`audio_v1`、融合重み 0.5／0.5、A/B 無効）、`VECTOR_COLLECTION_STRICT_VALIDATION=true`、`RETRIEVAL_SNAPSHOT_ENABLED=true`、`RECOMMENDER_MAX_PER_ARTIST=2`。

---

#### (2) ファイル別説明

##### ① `pyproject.toml`（44 行）

| 項目 | 内容 |
|---|---|
| 役割 | Python プロジェクトの定義 |
| プロジェクト | 名前 `tan-recommender`、バージョン `0.1.0`、説明「Standalone TAN music recommender service」、Python 3.11 以上、README は `README.md` |
| ビルド | `setuptools>=68`（`setuptools.build_meta`）。パッケージは `src/` 配下を探索する（`tool.setuptools.packages.find`）。`uv` は本プロジェクトを編集可能モード（editable）でインストールする |
| 実行時依存 | `alembic>=1.13.0`、`asyncpg>=0.29.0`、`chromadb>=0.5.23`、`fastapi>=0.115.0`、`httpx>=0.27.0`、`pydantic>=2.8.0`、`pydantic-settings>=2.3.0`、`python-dotenv>=1.0.0`、`sqlalchemy[asyncio]>=2.0.0`、`uvicorn[standard]>=0.30.0` |
| 追加依存（extras） | `clap`：`torch>=2.0`、`transformers>=4.40,<4.58`、`numpy>=1.26`（`scripts/serve_clap_embeddings.py` 用。`transformers` の上限は音声コレクション構築側（TAN_audio_VDBBuilder）の版に合わせる旨のコメントあり）。`dev`：`pytest>=8.0.0`、`pytest-asyncio>=0.23.0`、`ruff>=0.5.0` |
| ツール設定 | ruff（行長 100、対象 Python 3.11）。pytest の設定は本ファイルになく、`tests/pytest.ini` にある（4.13 を参照） |
| 備考 | 設定エディタ（`tool/settings_ui/`）と DB 構築ツール（`tool/lyric_vdb_builder/`）はそれぞれ独自の `pyproject.toml` と `uv.lock` を持つ別プロジェクトであり、本ファイルには含まれない。Gradio も本ファイルの依存にはない。各ライブラリのライセンスは第 8 章を参照 |

##### ② `uv.lock`（3,457 行）

| 項目 | 内容 |
|---|---|
| 役割 | `uv` が生成する依存関係のロックファイル。直接依存と間接依存の正確なバージョンとハッシュを固定し、環境を再現可能にする |
| 内容 | 形式 version 1（revision 3）、Python 3.11 以上（3.11／3.12／3.13／3.14 以上の 4 区分で解決）。パッケージ 123 件（本プロジェクト自身を含む）。取得元は、本プロジェクト（`editable = "."`）を除く 122 件がすべて PyPI（`https://pypi.org/simple`）。配布ファイルは `files.pythonhosted.org` の URL と SHA-256 ハッシュで記録される |
| 主な固定版 | `fastapi` 0.136.3、`uvicorn` 0.49.0、`pydantic` 2.13.4、`pydantic-settings` 2.14.1、`sqlalchemy` 2.0.50、`asyncpg` 0.31.0、`alembic` 1.18.4、`httpx` 0.28.1、`chromadb` 1.5.9、`python-dotenv` 1.2.2、`torch` 2.14.1、`transformers` 4.57.6、`numpy` 2.4.6、`pytest` 9.1.1、`pytest-asyncio` 1.4.0、`ruff` 0.15.19 |
| 備考 | 追加依存（`clap`、`dev`）の依存も含めて固定している。手作業では編集しない。依存の一覧は第 8 章で本ファイルから作成する |

##### ③ `.env.example`（533 行）

| 項目 | 内容 |
|---|---|
| 役割 | 推薦サービスが読むすべての環境変数の一覧。既定値と説明を記載する |
| 作成方法 | `scripts/gen_env_example.py` が `RecommenderCoreSettings`（88 項目）と画面用メタデータ（`settings_meta.py`）から生成する（4.12 を参照）。先頭に「生成物のため手編集しない」旨の注記がある。基準コミットで `gen_env_example.py --check` が一致（終了コード 0）を返すこと、`tests/unit/test_env_examples.py` が成功することを確認した |
| 内容 | 12 の群（基础连接、LLM（查询改写）、歌词向量、音频检索与融合、推荐与个性化重排、Effect 打分、Effect 重排与实验、干预上下文、可观测性、Spotify、外部数据源、OpenAI（旧配置））ごとに、表示名・別名・空欄時の代替項目、説明、例示値（「常用值」）、`# キー=既定値` を記載する。末尾に、推薦サービス自体は読まないキー 8 件（`OLLAMA_IMAGE`、`CLAP_SERVICE_HOST`、`CLAP_SERVICE_PORT`、`CLAP_SERVICE_DEVICE`、`CLAP_SERVICE_MAX_BATCH_SIZE`、`CLAP_SERVICE_MODEL`、`CLAP_SERVICE_DIMENSIONS`、`CLAP_SERVICE_API_KEY`）を値なしで記載する |
| 機密項目 | すべてコメント行であり、値は設定されない。`SPOTIFY_TOKEN`、`SPOTIFY_CLIENT_ID`、`SPOTIFY_CLIENT_SECRET`、`OPENAI_API_KEY`、`LLM_API_KEY`、`EMBEDDING_API_KEY`、`AUDIO_EMBEDDING_API_KEY`、`CLAP_SERVICE_API_KEY` は既定値も空である。`DATABASE_URL` はコード既定値（`postgresql+asyncpg://postgres:****@localhost:5432/eos_music`）と、例示値（`music_app:****@127.0.0.1:5431/music_reco`）を記載している |
| 備考 | 説明コメントは中国語（簡体字）である。全行がコメントのため、README の手順どおり本ファイルを `.env` に複製しても設定は変わらず、コード既定値で動作する。設定項目の詳細は第 6 章を参照 |

##### ④ `.env.local.example`（113 行）

| 項目 | 内容 |
|---|---|
| 役割 | 完全ローカル構成のひな形。`.env` に複製して使う。LLM と embedding の両方を Ollama（`docker-compose.llm.yml`）で提供し、外部 AI の API キーを必要としない |
| 内容 | 上記「環境変数ひな形の違い」の表を参照。このほか `OLLAMA_IMAGE=ollama/ollama:0.13.3`。冒頭のコメントで、推薦サービスをホストで動かす場合の公開ポート（PostgreSQL 5431、Chroma 8100、Ollama 11434）と、Docker 内で動かす場合の接続先（`postgres`、`chroma_local:8000`、`host.docker.internal:11434`）を説明する |
| 機密項目 | Spotify のトークン・クライアント ID・シークレットと `AUDIO_EMBEDDING_API_KEY` は空欄。`LLM_API_KEY`／`EMBEDDING_API_KEY` は、`OPENAI_API_KEY` への代替を防ぐための非機密の固定値 `ollama` である。`DATABASE_URL` にはローカルの DB 構築ツール（4.15）と同じ接続文字列（ユーザー `music_app`、パスワードを含む）が記載されている |
| 備考 | 参照先として `docs/operations/deployment.md` を挙げている。llama.cpp の代替値のコメントに、ポート 8080 が DB 構築ツールのコンソールと重なる旨の注記がある |

##### ⑤ `.env.openai.example`（95 行）

| 項目 | 内容 |
|---|---|
| 役割 | OpenAI API を用いる構成のひな形。`.env` に複製し、API キーの仮値のみを置き換えて使う |
| 内容 | 上記「環境変数ひな形の違い」の表を参照。冒頭のコメントで、接続先の Chroma（DB 構築ツールの 8000 番、歌詞のみで `audio_v1` を持たない）と、音声検索を使う場合は TAN_audio_VDBBuilder の 8001 番に接続する旨を説明する。音声（CLAP）分支は OpenAI 構成でもローカルで動作する旨の注記がある |
| 機密項目 | `LLM_API_KEY`／`EMBEDDING_API_KEY` は仮値 `replace-with-your-openai-api-key`（実キーを記載しない旨の注記あり）。Spotify のトークン・クライアント ID・シークレットと `AUDIO_EMBEDDING_API_KEY` は空欄。`DATABASE_URL` は ④ と同じ |
| 備考 | ④ と同じく `docs/operations/deployment.md` に合わせた内容である旨を記載している |

##### ⑥ `.gitignore`（18 行）

| 項目 | 内容 |
|---|---|
| 役割 | Git の管理対象外とするファイルの指定 |
| 内容 | `.venv/`、`.idea/`、`.chroma/`（Chroma のローカル永続化先）、`__pycache__/`、`*.py[cod]`、`*.egg-info/`、`.pytest_cache/`、`.ruff_cache/`、`.uv-cache/`、`.env`、`.env.*`（ただし `.env.example`、`.env.openai.example`、`.env.local.example` は除外の対象外）、`.local/` |
| 備考 | `.local/` には「P1 tag audit output」のコメントがあるが、本リポジトリの対象ファイルに `.local/` へ書き出す処理はない。`.env.*` と除外指定のパターンは全階層に適用されるため、`tool/lyric_vdb_builder/` 配下の `.env*.example` も管理対象となる |

##### ⑦ `README.md`（376 行）

| 項目 | 内容 |
|---|---|
| 役割 | 推薦サービスの概要説明（英語） |
| 内容 | 現在の動作概要（Spotify OAuth、推薦、embedding＋Chroma による意味検索、ローカル DB の `music` スキーマ優先のメタデータ補完、取込み系エンドポイントの無効化）、ディレクトリ構成、セットアップと主な環境変数、Ollama によるローカルモデル、音声ベクトル検索（M5）と CLAP サービス、DB マイグレーション、起動方法、メタデータ補完の順序、OAuth トークンの保存、再生効果の受付（Phase 2）、効果スコアの集計とオフライン再採点（Phase 3）、効果による再ランキングと A/B（Phase 4）、スモークテスト、主要ファイル、関連文書へのリンク |
| 実装との不一致 | ・「Setup」は `Copy-Item .env.example .env` を指示するが、`.env.example` は全行コメントのため、複製してもコード既定値（`localhost:5432/eos_music` 等）で動作する。構成別のひな形（④⑤）は Setup では案内されていない<br>・「Database And Migrations」は 2026-08-12 に圧縮した単一のベースライン（`20260812_0001`、7 テーブル）のみを説明しているが、実際のリビジョンは `20260920_0002_retrieval_snapshot.py`、`20260922_0003_query_snapshot.py` を加えた 3 本である（4.11 を参照）<br>・Phase 2・Phase 3 の節は「ランキングにはまだ使われない」「`/decide` の経路にない」と記載しているが、Phase 4（`RECOMMENDER_EFFECT_RERANK_ENABLED`）が実装済みであり、有効時は効果スコアが `/decide` で使われる<br>・「Layout」は `scripts/` を「local start and smoke scripts」としているが、起動用 bat はリポジトリ直下にあり、`scripts/` にはベクトル再構築、CLAP サービス、評価用スクリプト等も含まれる。`tool/` は記載されていない<br>・「Start」のコマンドには `recommender_start.bat` にある `--reload-include .env` がない |
| 備考 | テストの実行方法は記載されていない。リンク先の文書（`docs/README.md`、`docs/operations/deployment.md` 等 9 件）はすべてリポジトリ内に存在する。OpenAI 構成の検証値として「歌詞 101 ベクトル、`audio_v1` 84 ベクトル」を記載しているが、これは外部の Chroma の内容であり、本リポジトリからは確認できない |

##### ⑧ `CHANGELOG.md`（184 行）

| 項目 | 内容 |
|---|---|
| 役割 | 変更履歴（英語、Keep a Changelog 形式）。2026-08-03 以降を記載し、それ以前は `git log` を参照する旨の注記がある |
| 内容 | `[Unreleased]` のみ。Changed（マイグレーションの単一ベースラインへの圧縮と、版管理テーブル `alembic_version_recommender` への変更）、Removed（旧仕様の 3 テーブルの削除）、Added（効果による再ランキング（Phase 4））、Fixed（再ランキング後の順序が不定となる不具合）。Fixed の見出しの下に、効果スコアの集計（Phase 3）と効果の受付（Phase 2）の項目も置かれている |
| 備考 | 最終変更は `6997d64`（2026-08-12）で、それ以降の変更（マイグレーション `0002`／`0003`、音声ベクトル検索（M5）、CLAP サービス、設定エディタ、`.env.example` の生成等）は記載されていない。DB 構築ツール側のマイグレーションの場所を `tool/backend/db/postgres` と記載しているが、実際のパスは `tool/lyric_vdb_builder/backend/db/postgres` である |

##### ⑨ `tool/README.md`（10 行）、⑩ `tool/README.ja.md`（10 行）

| 項目 | 内容 |
|---|---|
| 役割 | `tool/` 配下のツール群の索引。`README.md` は中国語（簡体字）、`README.ja.md` は日本語で、内容は同じ |
| 内容 | 各サブディレクトリが独立した uv プロジェクトであること、`lyric_vdb_builder/`（DB 構築ツール。PostgreSQL／Chroma のデプロイ、Spotify と LRCLIB のデータ取込み、歌詞のチャンク分割と embedding の同期）と `settings_ui/`（推薦サービスの `.env` を管理する Gradio GUI）の用途、実行時はサブディレクトリに移動してから `uv run` すること。リンク先は、中国語版が各ツールの `README.md`、日本語版が `README.ja.md` であり、いずれも存在する |
| 備考 | 「互いに参照し合わない」と記載しているが、`tool/settings_ui/` は本体パッケージ `tan-recommender` を編集可能モードの依存として参照し、`tan_recommender.infrastructure.settings` 等を import する（4.14 を参照）。記述はツール同士（`lyric_vdb_builder` と `settings_ui`）の関係としては実装と一致する |

---

#### (3) 本パッケージが取り扱うデータ

| データ | 区分 | 保存先 | 備考 |
|---|---|---|---|
| DB 接続文字列の例（ユーザー名・パスワードを含む） | 認証情報（ローカル開発用の例） | `.env.example`（コメント内）、`.env.local.example`、`.env.openai.example` | `postgres:****@localhost:5432/eos_music`（コード既定値）と `music_app:****@127.0.0.1:5431/music_reco`（DB 構築ツールのローカル環境と同じ値） |
| Spotify のトークン・クライアント ID・クライアントシークレット | 認証情報・トークン | `.env*.example`（すべて空欄） | 実際の値は `.env` に設定する（Git の管理対象外） |
| OpenAI・CLAP の API キー | 認証情報・トークン | `.env*.example`（空欄、または非機密の仮値 `ollama`／`replace-with-your-openai-api-key`） | 同上 |
| 接続先 URL、モデル名、コレクション名、ポート番号 | 運用情報 | `.env*.example`、`README.md` | |
| 依存パッケージの版・ハッシュ・取得元 URL | 一般情報 | `uv.lock` | |

個人データは扱わない。ログ出力を行うファイルはない。

#### (4) 関連テスト・検証ツール
- `tests/unit/test_env_examples.py`（4 件。基準コミットで 6 ケースすべて成功）：`.env.example` が `gen_env_example.py` の生成結果と一致すること、`.env.example` が値を 1 つも設定せず全項目を列挙していること、`.env.local.example`／`.env.openai.example` が推薦サービスの読むキー（別名と `EXTERNAL_ENV_KEYS` を含む）のみを使い、`RecommenderCoreSettings` の検証に通ること
- `tests/unit/test_settings_metadata.py`（15 件）、`tests/unit/test_local_model_settings.py`（2 件）：`.env.example` の元となる設定項目とメタデータを検証する（4.8 を参照）
- `scripts/gen_env_example.py --check`：`.env.example` の鮮度を確認する（4.12 を参照）
- 設定エディタ（`tool/settings_ui/`）は `.env` の編集時に本節のひな形と同じ説明文を用いる（4.14 を参照）
- `pyproject.toml` と `uv.lock` の整合を確認するテストはない

---

## 第 5 章　外部インターフェース一覧

### 5.1 公開 HTTP API 一覧

本アプリケーション（`src/tan_recommender/app/main.py` の `app`）が登録するすべてのルートを示す。ルートはすべて `app/main.py` でデコレーターにより直接定義しており、`APIRouter` による接頭辞はない。静的ファイルのマウント（`StaticFiles`）は登録していない。待受けは `recommender_start.bat` の指定により `127.0.0.1:18090` である。

いずれのルートにも認証・認可の仕組み（ミドルウェア、認証用の依存関数）はない。CORS 設定（`CORSMiddleware`）も行っていない。独自の例外ハンドラーは登録しておらず、検証エラーは FastAPI 既定の 422、未処理の例外は 500 となる（4.1 を参照）。

以下の一覧は、コードの読取りに加え、chromadb をスタブに置き換えて外部接続を発生させない状態で `app.routes` を列挙し、機械的に確認した（全 23 ルート。うち `include_in_schema=False` は FastAPI 既定の 4 ルートと `/dashboard`、`/db-viewer` の計 6 ルートで、実行時の `/openapi.json` に現れるのは残りの 17 ルート）。確認時の版は FastAPI 0.136.3、Starlette 1.2.1、Pydantic 2.13.4、uvicorn 0.49.0 である。

契約文書の列は、本リポジトリの `docs/product/api-guide.ja.md`（以下「API ガイド」）の該当箇所を示す。本リポジトリには JSON Schema や OpenAPI の契約ファイルはなく、API ガイドは正確な項目について `schemas/recommender_service_models.py` と実行時の `/docs`、`/openapi.json` を参照するよう記している。

| メソッド | パス | 実装ファイル | 概要 | OpenAPI 掲載 | 契約文書 |
|---|---|---|---|---|---|
| GET | `/healthz` | `app/main.py` | 稼働確認。常に `{"status": "ok"}` を返す（DB・Chroma・モデルの状態は確認しない） | あり | API ガイド「インターフェース一覧」 |
| GET | `/dashboard` | `app/main.py`（`app/static/dashboard.html`） | デバッグ用ダッシュボード画面を返す | なし（`include_in_schema=False`） | API ガイド「インターフェース一覧」（デバッグ用ページ） |
| GET | `/db-viewer` | `app/main.py`（`app/static/db_viewer.html`） | DB・ベクトルストアの閲覧画面を返す | なし（`include_in_schema=False`） | 同上 |
| POST | `/v1/recommendations/decide` | `app/main.py` → `compatibility/api_compat/recommendation_service.py` | 運転者の状態・運転状況・目標効果から推薦候補を返す | あり | API ガイド「インターフェース一覧」「推薦リクエスト」「レスポンスとフォールバック」 |
| POST | `/v1/recommendations/feedback` | 同上 | 行動フィードバック（`accept`／`skip`／`manual_change`）を記録し、`LIKE`／`DISLIKE`／`SKIP` に対応付けて返す | あり | API ガイド「ユーザーフィードバック」 |
| POST | `/v1/recommendations/effect-outcome` | 同上 | 再生ごとの効果観測結果を記録する（`play_session_id` について冪等。DB 書込み失敗時は 503） | あり | API ガイド「再生効果の観測」 |
| GET | `/v1/spotify/login` | `app/main.py` → `application/spotify_oauth.py` | 運転者 ID（既定 `driver_001`）を指定して Spotify の認可画面へ 302 でリダイレクトする（クライアント ID 等の未設定時は 503） | あり | API ガイド「インターフェース一覧」 |
| GET | `/v1/spotify/callback` | 同上 | Spotify からのコールバックを受け、認可コードをトークンに交換して保存する。`return_url` があればそこへ 302、無ければ完了画面を返す（不正な要求は 400、交換・保存の失敗は 503） | あり | API ガイド「インターフェース一覧」「エラーと無効化されたルート」 |
| GET | `/v1/spotify/player-token` | 同上 | 運転者の Spotify アクセストークンを返す（期限切れ時は更新を試み、無ければ `SPOTIFY_TOKEN`、それも無ければ `available=false`） | あり | API ガイド「インターフェース一覧」 |
| GET | `/v1/spotify/status` | 同上 | 運転者の Spotify 認可状態（トークン値を除く）を返す | あり | 同上 |
| GET | `/v1/debug/dashboard/summary` | `app/main.py` → `application/dashboard/summary_service.py` | DB・特徴量・ベクトルストアの件数、運転者の認可状態とイベント件数、使用モデル名を返す | あり | 同上 |
| GET | `/v1/debug/db/tables` | `app/main.py` → `application/dashboard/db_viewer_service.py` | 許可リスト内の 6 テーブルとその件数を返す | あり | 同上 |
| GET | `/v1/debug/db/table/{table_name}` | 同上 | 許可リスト内のテーブルの行を返す（`limit` 1〜500、既定 100。トークン列は伏せ字。許可リスト外は 400） | あり | 同上 |
| GET | `/v1/debug/chroma/rows` | 同上 | Chroma コレクションのレコードを返す（`limit` 1〜200、既定 50。埋め込みのプレビューは任意） | あり | 同上 |
| GET | `/v1/debug/effect-outcomes` | `app/main.py` → `infrastructure/repositories/track_effect_event_repository.py` | 効果観測イベント、評価区分の分布、baseline band の統計を返す（`limit` 1〜500、既定 50） | あり | 同上 |
| GET | `/v1/debug/effect-scores` | `app/main.py` → `application/recommendation_v2/effect_score_service.py` | 指定楽曲の効果スコアと、その根拠（層別の内訳、パラメーター、トレース）を返す | あり | 同上 |
| POST | `/v1/users/{driver_id}/spotify/sync` | `app/main.py` | 無効化済み。要求の検証後、常に 410（`INGEST_MOVED_TO_EXTERNAL_PIPELINE`）を返す | あり | API ガイド「エラーと無効化されたルート」 |
| POST | `/v1/debug/users/{driver_id}/spotify/sync` | `app/main.py` | 同上 | あり | 同上 |
| POST | `/v1/track-features/build` | `app/main.py` | 同上 | あり | 同上 |
| GET | `/openapi.json` | FastAPI 既定（`app/main.py` で無効化していない） | 実行時の OpenAPI 定義を返す | なし | API ガイド冒頭（参照先として記載） |
| GET | `/docs` | FastAPI 既定（同上） | Swagger UI | なし | 同上 |
| GET | `/docs/oauth2-redirect` | FastAPI 既定（同上） | Swagger UI 用の OAuth2 リダイレクト画面 | なし | ― |
| GET | `/redoc` | FastAPI 既定（同上） | ReDoc | なし | ― |

注：
- FastAPI 既定の 4 ルートは HEAD メソッドにも応答する。
- `include_in_schema=False` はルートを OpenAPI 定義（`/openapi.json`、`/docs`）に載せないだけであり、アクセス制御ではない。`/dashboard`、`/db-viewer` も他のルートと同様に認証なしで取得できる。
- 認証がないため、到達できる呼び出し元であれば、`/v1/spotify/player-token` で任意の運転者 ID の Spotify アクセストークンを、`/v1/debug/*` で DB の行（運転者 ID、フィードバック時の状態の変化量等）と Chroma のレコードを取得できる。API ガイドは「本番環境でのデバッグ用インターフェースの公開方針は、デプロイ担当者が決定する必要があります」と記しており、コード上の公開制限はない。
- API ガイドは「確認日：2026-09-27、コードの基準コミット：`565836c`」と記している。本書の基準コミット（`b3e4b37`）時点で、API ガイドの一覧と実装のルートは一致する（無効化済み 3 ルートは同ガイドの「エラーと無効化されたルート」に記載）。同ガイドの「不正なリクエストには、FastAPI/Pydantic の 422 を返します」も実装と一致する。
- API の呼び出し元は、TAN_mimamori（`/v1/recommendations/*`、`/v1/spotify/player-token`、`/v1/spotify/login`）、本アプリの 2 画面（4.1 を参照）、`scripts/contract_smoke.py`・`scripts/contract_smoke_strict.py`・`scripts/decide_latency_probe.py`（4.12）、`tool/settings_ui/checks.py`（`/healthz`。4.14）である。

### 5.2 外部呼び出し先一覧

本リポジトリのプロセスから発生するすべての外向き通信を示す。表中の環境変数の既定値は `infrastructure/settings.py`（`RecommenderCoreSettings`）による（tool/ 配下は各ツールの設定による）。`src/tan_recommender/` のいずれの通信にも、明示的なリトライ処理（同一要求の即時再送）は実装されていない。

#### (1) API サーバー（`src/`）

API サーバーは `app/main.py` のモジュール読込み時に `RecommendationServiceCompat`、`DashboardSummaryService`、`DbViewerService` 等を生成する。このとき Chroma クライアント（歌詞コレクション 3 個、音声検索が有効なら音声コレクション 1 個）と、埋め込み・LLM のクライアントオブジェクトが作られる。Chroma への接続はこの時点で発生し、埋め込み・LLM・Spotify への通信は要求の処理中に発生する。

| 接続先 | 用途 | 実装ファイル | 通信方式・エンドポイント | タイムアウト | リトライ | 障害時の挙動 |
|---|---|---|---|---|---|---|
| PostgreSQL（推薦サービスのテーブル） | 推薦スナップショット、フィードバック、利用履歴、効果データ、Spotify トークンの読み書き | `infrastructure/db.py`（`get_engine()`）、`infrastructure/repositories/*.py`、`application/dashboard/*.py`、`application/spotify_oauth.py`（トークンリポジトリ経由） | SQLAlchemy `AsyncEngine`＋asyncpg。接続先 `DATABASE_URL`（別名 `PG_DSN`。既定 `postgresql+asyncpg://postgres:****@localhost:5432/eos_music`）。`pool_pre_ping=True` | 明示的な設定なし（asyncpg 既定：接続確立 60 秒、SQL 実行は無制限） | なし | 各リポジトリはほとんどの読み書きで例外を捕捉し、WARNING ログを出力して空結果・0 件として処理を継続する（推薦応答は止めない）。例外：①効果データの保存失敗は `POST /v1/recommendations/effect-outcome` が HTTP 503（`EFFECT_OUTCOME_STORAGE_UNAVAILABLE`）を返す。②Spotify トークンの保存失敗はプロセスのメモリに保存して継続する（7.2(3)）。③DB ビューアの行取得失敗は HTTP 503 で例外の文字列を `detail` に返す。④OAuth コールバックでの DB 例外は HTTP 503 |
| PostgreSQL（`music` スキーマ） | 楽曲情報（曲名・アーティスト・アルバム・画像 URL）の補完 | `infrastructure/repositories/main_music_catalog_repository.py`。呼び出し元 `application/recommendation_v2/retrieval.py` | 上と同じ接続で `music.tracks`、`music.songs`、`music.albums`（DB 構築ツールが作成するテーブル）を参照する | 同上 | なし | WARNING ログを出力して空結果を返し、Spotify による補完に進む |
| Chroma：歌詞コレクション | 意味検索（ベクトル類似検索） | `infrastructure/vector_store/chroma_store.py`（`ChromaTrackVectorStore`）。呼び出し元 `application/recommendation_v2/retrieval.py`、`application/dashboard/*.py` | `CHROMA_HOST` があれば `chromadb.HttpClient`（HTTP、ポート `CHROMA_PORT`、既定 8000、Chroma API v2）。なければ `chromadb.PersistentClient(CHROMA_PERSIST_PATH)`（既定 `./.chroma`。ローカルファイルで通信は発生しない）。生成時に `get_or_create_collection()`（コレクションがなければ作成する）、検索時に `collection.query()`、DB ビューアでは `count()`／`get()` | なし（chromadb の HTTP クライアントは `timeout=None`） | なし | 生成時の失敗は ERROR ログを出力してストアを無効化し、プロセスの終了まで再接続しない（以後の検索は空結果）。検索時の例外は WARNING ログを出力してその分岐を空結果とする。両分岐とも空なら推薦は `degraded=true`、`fallback_reason=semantic_empty` となる。`VECTOR_COLLECTION_STRICT_VALIDATION=true` でコレクションのメタデータが設定と一致しない場合も生成時の失敗として扱う |
| Chroma：音声コレクション | 音声（CLAP）ベクトルの類似検索 | `chroma_store.py`。呼び出し元 `retrieval.py` | 歌詞と同じ接続方式で `AUDIO_COLLECTION` を開く。`AUDIO_RETRIEVAL_ENABLED=true` かつ `FUSION_WEIGHT_AUDIO`>0 のときのみ | なし | なし | 歌詞コレクションと同じ。なお有効時に `AUDIO_COLLECTION` が空、または重みの和が 1 でない場合は `SemanticRetriever` の生成時に `RuntimeError` となり、API サーバーが起動しない |
| LLM（OpenAI 互換） | 推薦文脈の情景文への書換え（クエリ書換え） | `application/recommendation_v2/rag_query_builder.py` → `infrastructure/ai/openai_compatible_chat.py` | HTTP(S) `POST {LLM_BASE_URL、未設定なら OPENAI_BASE_URL}/chat/completions`（既定 `https://api.openai.com/v1`）。API キーがあれば `Authorization: Bearer`。モデル `LLM_MODEL`（未設定なら `OPENAI_RAG_QUERY_MODEL`、既定 `gpt-4.1`）。`LLM_ENABLED`（未設定なら `OPENAI_RAG_QUERY_ENABLED`、既定 true）が偽、モデル名が空、または接続先に `api.openai.com` を含みキーがない場合は呼び出さない | `LLM_TIMEOUT_SECONDS`（既定 20.0 秒） | なし | WARNING ログ（プロバイダ、モデル、例外の型）を出力し、書換え前の構造化テキストをそのまま検索クエリに用いる |
| 埋め込み API（OpenAI 互換） | 検索クエリのベクトル化（歌詞分岐） | `application/recommendation_v2/profile.py` → `infrastructure/ai/openai_compatible_embedding.py` | HTTP(S) `POST {EMBEDDING_BASE_URL、未設定なら OPENAI_BASE_URL}/embeddings`。本文は `model`（`EMBEDDING_MODEL`、未設定なら `OPENAI_EMBEDDING_MODEL`、既定 `text-embedding-3-small`）、`input`（各 8,000 文字まで）、`EMBEDDING_DIMENSIONS` 設定時は `dimensions`。キーの有無にかかわらず呼び出す | `EMBEDDING_TIMEOUT_SECONDS`（既定 30.0 秒） | なし | WARNING ログ（モデル、例外の型）を出力し、歌詞分岐を行わない（音声分岐もなければ候補なし・`degraded`） |
| CLAP 埋め込み API（(3) の別プロセス） | 音声検索クエリのベクトル化 | `profile.py` → `openai_compatible_embedding.py`（`infrastructure/ai/factory.py` の `create_audio_embedding_model()`） | HTTP `POST {AUDIO_EMBEDDING_BASE_URL}/embeddings`（既定なし。例 `http://127.0.0.1:8091/v1`）。`AUDIO_EMBEDDING_API_KEY` があれば `Authorization: Bearer`。音声検索が有効なときのみ。クエリは目標効果ごとの固定文 2 種で、成功した結果をプロセスのメモリにキャッシュするため、通常はプロセスあたり最大 2 回 | `AUDIO_EMBEDDING_TIMEOUT_SECONDS`（既定 30.0 秒） | なし（失敗した文は次の要求で再度呼び出す） | WARNING ログ（モデル、例外の型）を出力し、歌詞分岐のみで検索する。`AUDIO_EMBEDDING_BASE_URL` が空のまま有効にすると、起動時に `ValueError` となり API サーバーが起動しない |
| Spotify Accounts：認可画面 | 運転者の Spotify ログイン | `app/main.py`（`GET /v1/spotify/login`）、`application/spotify_oauth.py`（`build_authorization_url()`） | ブラウザを `{SPOTIFY_ACCOUNTS_BASE_URL}/authorize?client_id=…&response_type=code&redirect_uri=…&scope=…&state=…&show_dialog=true`（既定 `https://accounts.spotify.com`）へ HTTP 302 でリダイレクトする（サーバーからの通信は発生しない） | ― | ― | `SPOTIFY_CLIENT_ID`／`SPOTIFY_CLIENT_SECRET` が未設定なら HTTP 503 |
| Spotify Accounts：トークン取得 | 認可コードとアクセストークン・リフレッシュトークンの交換 | `spotify_oauth.py`（`exchange_code()`）。呼び出し元 `GET /v1/spotify/callback` | HTTPS `POST {SPOTIFY_ACCOUNTS_BASE_URL}/api/token`（`grant_type=authorization_code`）。`Authorization: Basic`（クライアント ID とシークレット） | 8.0 秒 | なし | HTTP 503（`Spotify token exchange failed: …`）。取得したトークンは DB に保存する |
| Spotify Accounts：トークン更新 | 期限切れアクセストークンの更新 | `spotify_oauth.py`（`refresh_if_needed()`）。呼び出し元 `GET /v1/spotify/player-token`、`GET /v1/spotify/status` | HTTPS `POST {SPOTIFY_ACCOUNTS_BASE_URL}/api/token`（`grant_type=refresh_token`）。期限の 30 秒前を過ぎ、かつリフレッシュトークンがある場合のみ | 8.0 秒 | なし | 例外を捕捉しないため、API は HTTP 500 となる |
| Spotify Web API：楽曲情報 | 曲名・アーティスト等が不明な候補の補完 | `infrastructure/adapters/spotify_client.py`（`get_tracks_by_ids()`）。呼び出し元 `retrieval.py`（`_enrich_missing_metadata()`） | HTTPS `GET {SPOTIFY_BASE_URL}/tracks/{id}?market={SPOTIFY_MARKET}`（既定 `https://api.spotify.com/v1`、`JP`）。`Authorization: Bearer`。上位 6 件のうち `music` スキーマでも解決できなかった楽曲のみ、同時 4 件まで。トークンは運転者の DB 上のトークン（期限内のもの。更新はしない）、なければ `SPOTIFY_TOKEN` | 1.2 秒 | なし | 楽曲ごとに WARNING ログ（運転者 ID、楽曲 ID、市場、ステータス、トークンの種別、応答本文の先頭 200 文字）を出力し、その楽曲は `Unknown Title`／`Unknown Artist` のまま返す。トークンがなければ呼び出さない（INFO ログ） |
| Spotify Web API：その他 | 視聴履歴、保存済み楽曲、プレイリスト、よく聴く楽曲 | `spotify_client.py`（`get_recently_played_tracks()`、`get_saved_tracks()`、`get_current_user_playlists()`、`get_playlist_tracks()`、`get_top_tracks()`） | `GET /me/player/recently-played`、`/me/tracks`、`/me/playlists`、`/playlists/{id}/items`、`/me/top/tracks` | 5.0 秒 | なし | API サーバーからは呼び出されない（同期 API `POST /v1/users/{driver_id}/spotify/sync` 等は HTTP 410 を返す）。`scripts/feature_builder_runner.py` からのみ使用される（(2)） |

#### (2) スクリプト（`scripts/`）

| 接続先 | 用途 | 実装ファイル | 通信方式・エンドポイント | タイムアウト | リトライ | 障害時の挙動 |
|---|---|---|---|---|---|---|
| 本サービス（API サーバー） | API 契約の確認 | `scripts/contract_smoke.py`、`scripts/contract_smoke_strict.py` | HTTP `GET {--base-url}/healthz`、`POST …/v1/recommendations/decide`、`…/feedback`、HTTP 410 を返す 3 エンドポイント（既定 `http://127.0.0.1:18090`） | `--timeout`（既定 20.0 秒） | なし | 例外を標準エラー出力に表示し、終了コード 1 |
| 本サービス（API サーバー） | 推薦の段階別所要時間の計測 | `scripts/decide_latency_probe.py` | HTTP `POST {--base-url}/v1/recommendations/decide` を `--runs`（既定 5）回 | `--timeout`（既定 300.0 秒） | なし | 失敗した回を標準エラー出力に表示して次の回に進む |
| PostgreSQL（`music` スキーマ） | 歌詞チャンクの読取りと、ベクトル化の結果（成功・失敗）の記録 | `scripts/rebuild_vector_index.py` | `infrastructure/db.py` の接続。`music.lyrics_chunks`、`music.lyrics`、`music.tracks` を読み、`music.embeddings` に書く | (1) と同じ | なし | バッチ単位で失敗を `music.embeddings` に記録して処理を停止し、終了コード 1 |
| 埋め込み API（OpenAI 互換） | 歌詞チャンクのベクトル化 | `scripts/rebuild_vector_index.py`、`scripts/feature_builder_runner.py`（`TrackFeatureBuilderService`）、`scripts/smoke_audio_retrieval.py` | (1) と同じ `POST …/embeddings`。`rebuild_vector_index.py` は `EMBEDDING_BATCH_SIZE`（既定 32）件ずつ送る | `EMBEDDING_TIMEOUT_SECONDS` | なし | `rebuild_vector_index.py` はバッチを失敗として停止する。`feature_builder_runner.py` は楽曲ごとに失敗を `music_track_feature` に記録して次の楽曲に進む |
| Chroma | コレクションの作成・登録（upsert）・検索 | `scripts/rebuild_vector_index.py`（`chromadb.HttpClient`）、`scripts/feature_builder_runner.py`（`ChromaTrackVectorStore`）、`scripts/smoke_audio_retrieval.py`、`scripts/evaluate_audio_retrieval.py`（`--query-vectors` 指定時のみ。読取り専用） | `CHROMA_HOST`／`CHROMA_PORT`（`rebuild_vector_index.py`、`smoke_audio_retrieval.py`、`evaluate_audio_retrieval.py` は HTTP 接続のみ） | なし | なし | `rebuild_vector_index.py` はコレクションのメタデータ不一致・既存件数ありで停止する。その他は例外で終了する |
| CLAP 埋め込み API | 音声クエリのベクトル化 | `scripts/smoke_audio_retrieval.py` | (1) と同じ | `AUDIO_EMBEDDING_TIMEOUT_SECONDS` | なし | 例外で終了する |
| Spotify Web API | 運転者の視聴履歴・保存済み楽曲・プレイリスト・よく聴く楽曲の取得 | `scripts/feature_builder_runner.py`（`--mode sync`、または `pipeline` で `--with-sync` 指定時）→ `application/core/spotify_user_data_sync_service.py` → `spotify_client.py` | (1) の「その他」の各エンドポイント。トークンは運転者の DB 上のトークン（期限内のもの）、なければ `SPOTIFY_TOKEN` | 5.0 秒 | なし | WARNING ログを出力し、同期結果を `failed` とする。トークンがない場合は Spotify を呼び出さずモック楽曲（`spotify:track:001` 等）を返し、それが DB に保存される |
| LRCLIB | 歌詞の取得 | `scripts/feature_builder_runner.py` → `application/track_features/providers.py`（`LrclibMetadataClient`） | HTTPS `GET {LRCLIB_BASE_URL}/get?track_name=…&artist_name=…`（既定 `https://lrclib.net/api`） | 8.0 秒 | なし | すべての例外を捕捉し、歌詞なしとして処理を続ける（ログなし） |
| PostgreSQL（推薦サービスのテーブル） | 効果データの再採点、評価用データの書出し、特徴量の構築 | `scripts/effect_score_replay.py`（読取りのみ）、`scripts/export_audio_evaluation_samples.py`（読取りのみ）、`scripts/feature_builder_runner.py` | (1) と同じ接続 | (1) と同じ | なし | 例外で終了する（リポジトリが捕捉するものを除く） |

`scripts/gen_env_example.py` は通信を行わない。`scripts/serve_clap_embeddings.py` は (3) の CLAP サービスを起動する。

#### (3) 別プロセスの CLAP サービス（`clap_service/`）

| 接続先 | 用途 | 実装ファイル | 通信方式・エンドポイント | タイムアウト | リトライ | 障害時の挙動 |
|---|---|---|---|---|---|---|
| Hugging Face Hub | CLAP モデル（`CLAP_SERVICE_MODEL`、未設定なら `AUDIO_EMBEDDING_MODEL`、既定 `laion/larger_clap_general`）の取得 | `clap_service/encoder.py`（`ClapProcessor.from_pretrained()`、`ClapModel.from_pretrained()`） | transformers ライブラリによる HTTPS ダウンロード。最初の埋め込み要求時に読み込み、ローカルのキャッシュにあれば再取得しない（キャッシュ・オフライン動作の設定は本リポジトリにはない） | ライブラリ既定 | ライブラリ既定 | 読込みの例外は捕捉されず、その要求は HTTP 500 となる。次の要求で再度読込みを試みる |

CLAP サービス自体は受信側（`POST /v1/embeddings`、`GET /healthz`。既定 `127.0.0.1:8091`）であり、上記以外の外向き通信は行わない。

#### (4) tool/ 配下（設定エディタ、DB 構築ツール）

設定エディタ（`tool/settings_ui/`）は `src/tan_recommender/` の設定クラスと埋め込みクライアントを読み込んで使う。DB 構築ツール（`tool/lyric_vdb_builder/`）は独立したプロジェクトであり、`src/tan_recommender/` を import しない。

| 接続先 | 用途 | 実装ファイル | 通信方式・エンドポイント | タイムアウト | リトライ | 障害時の挙動 |
|---|---|---|---|---|---|---|
| PostgreSQL | 設定エディタの事前確認（到達確認と適用済みリビジョンの読取り） | `tool/settings_ui/checks.py`（`_check_db()`） | SQLAlchemy `create_async_engine(DATABASE_URL)`＋asyncpg で `SELECT 1`、`SELECT version_num FROM alembic_version_recommender` | 接続 5 秒（`connect_args={"timeout": 5}`）。SQL 実行は無制限 | なし | すべての確認は `run_check()` が例外を捕捉し、「例外の型：メッセージ」を error として画面に表示する。メッセージ中の機密値（6 項目）と DSN のパスワードは `***` に置き換える（4 文字以上の値のみ）。バージョン表がない場合は warning |
| Chroma | 設定エディタの事前確認 | `checks.py`（`_check_chroma()`） | `CHROMA_HOST` があれば `chromadb.HttpClient` で生成時の確認、`heartbeat()`、`get_collection()`、`count()`。なければ `chromadb.PersistentClient(CHROMA_PERSIST_PATH)` | なし（chromadb 既定） | なし | 同上 |
| LLM（OpenAI 互換） | 設定エディタの事前確認 | `checks.py`（`_check_llm()`） | HTTP(S) `GET {LLM_BASE_URL、未設定なら OPENAI_BASE_URL}/models`。キーがあれば `Authorization: Bearer`。LLM が無効なら行わない | `min(LLM_TIMEOUT_SECONDS, 10)`（既定 10 秒）。リダイレクトは追跡しない | なし | 401／403 とその他の非 2xx を error として表示する |
| 埋め込み API（OpenAI 互換） | 設定エディタの事前確認 | `checks.py`（`_check_embedding()`）→ `src/` の `create_embedding_model()` | (1) と同じ `POST …/embeddings`（入力は固定文 `connection check`） | `EMBEDDING_TIMEOUT_SECONDS`（既定 30.0 秒） | なし | error として表示する |
| CLAP 埋め込み API | 設定エディタの事前確認 | `checks.py`（`_check_audio()`） | (1) と同じ `POST {AUDIO_EMBEDDING_BASE_URL}/embeddings`。音声検索が無効なら行わない | `AUDIO_EMBEDDING_TIMEOUT_SECONDS`（既定 30.0 秒） | なし | error として表示する |
| 本サービス（API サーバー） | 稼働確認（画面の読込み・再読込み・保存・復元のたび） | `tool/settings_ui/checks.py`（`recommender_running()`） | HTTP `GET {推薦サービスの URL}/healthz`（既定 `http://127.0.0.1:18090`。`SETTINGS_UI_RECOMMENDER_URL` または `--recommender-url` で変更） | 1.0 秒 | なし | 未起動として扱う（例外は送出しない） |
| Spotify Accounts：認可画面 | DB 構築ツールでの Spotify ログイン | `tool/lyric_vdb_builder/backend/app/spotify.py`（`build_authorize_url()`）、`main.py`（`GET /auth/spotify/login`） | ブラウザを `https://accounts.spotify.com/authorize?…&code_challenge_method=S256&code_challenge=…`（PKCE）へ HTTP 302 でリダイレクトする（サーバーからの通信は発生しない） | ― | ― | ― |
| Spotify Accounts：トークン取得・更新 | 認可コードの交換、トークンの更新 | `spotify.py`（`exchange_code_for_token()`、`refresh_access_token()`）。更新は `main.py` の `_ensure_access_token()` が各 API の前に期限切れを判定して行う | HTTPS `POST https://accounts.spotify.com/api/token`（URL は定数で設定不可） | 20.0 秒 | なし | 400 以上の応答は HTTP 400（交換）／401（更新）とし、Spotify の応答本文を `detail` に含めてブラウザに返す。通信例外は捕捉せず HTTP 500 |
| Spotify Web API | 運転者の視聴履歴、保存済み楽曲、プロフィール、プレイリストとその楽曲、よく聴く楽曲の取得 | `spotify.py`（`spotify_get()`）。呼び出し元 `main.py` の各 API | HTTPS `GET https://api.spotify.com/v1{path}`（`/me/player/recently-played`、`/me/tracks`、`/me`、`/me/playlists`、`/me/top/tracks`、`/playlists/{id}/items`）。保存済み楽曲・プレイリストの取得は最大 200 ページまで待ち時間なしで連続して要求する | 20.0 秒 | なし（429 の特別な扱いもない） | エラー応答をそのステータスと本文でブラウザに返す。1 件の失敗で操作全体を中断し、DB への書込みは全件の取得後にのみ行う |
| LRCLIB | 歌詞の検索 | `tool/lyric_vdb_builder/backend/app/main.py`（`_lrclib_get()`） | HTTPS `GET https://lrclib.net/api/search?track_name=…&artist_name=…&album_name=…`。`User-Agent`（既定 `TAN_recommender-lyric_vdb_builder v0.1.0 (…)`、`LRCLIB_USER_AGENT` で変更）、`LRCLIB_APP_ID` 設定時は `Lrclib-App-Id`。要求の間隔 0.3 秒 | 20.0 秒 | 最大 4 回（再試行 3 回）。通信例外と 429／500／502／503／504 が対象。待ち時間は `Retry-After`（なければ 1、2、4 秒）、上限 30 秒 | HTTP 502（試行回数、LRCLIB のステータスと本文、または例外）をブラウザに返す |
| PostgreSQL（`music` スキーマ） | Spotify 由来データ・歌詞・チャンク・埋め込み状態の読み書き | `tool/lyric_vdb_builder/backend/app/db_store.py`（`SpotifyDbStore`）、`backend/scripts/build_lyrics_chunks.py`、`backend/scripts/sync_chroma_embeddings.py`、`backend/db/postgres/alembic/env.py` | psycopg（同期）で `PG_DSN`（既定 `postgresql://music_app:****@127.0.0.1:5431/music_reco`）。呼出しごとに新しい接続を開く。Alembic は `ALEMBIC_DATABASE_URL`→`PG_DSN`→`DATABASE_URL`→`alembic.ini` の順 | 指定なし（libpq 既定） | なし | 例外を捕捉せず HTTP 500 となる |
| 埋め込み API（OpenAI 互換） | 歌詞チャンクのベクトル化 | `tool/lyric_vdb_builder/backend/scripts/sync_chroma_embeddings.py`（`create_embedding_client()`、`embed_texts()`） | OpenAI Python SDK で `POST {EMBEDDING_BASE_URL、未設定なら OPENAI_BASE_URL}/embeddings`（未設定時はプロバイダが openai なら `https://api.openai.com/v1`、それ以外は `http://127.0.0.1:11434/v1`）。歌詞チャンクの本文を送る | `EMBEDDING_TIMEOUT_SECONDS`（既定 120 秒） | `max_retries` 未指定のため SDK 既定の 2 回（408／409／429／5xx・接続エラー、指数的な待ち時間） | バッチの失敗は例外ログを出力し、`music.embeddings` に `failed`（エラー文字列 2,000 文字まで）として記録して停止する。次元の確認と Chroma の接続の失敗は捕捉せず HTTP 500 |
| Chroma | 歌詞チャンクのベクトルの登録と閲覧 | `sync_chroma_embeddings.py`（`_open_chroma_collection()`、`preview_chroma()`） | `chromadb.HttpClient(CHROMA_HOST 既定 127.0.0.1, CHROMA_PORT 既定 8000)`。`get_or_create_collection()`、`upsert()`、`get()`。呼出しごとにクライアントを生成する | なし | なし | 上記のとおり |

- 設定エディタは Gradio の利用統計の送信を無効にしている（`GRADIO_ANALYTICS_ENABLED=False`、`analytics_enabled=False`）。`share=False`、`mcp_server=False` で起動し、外部への公開リンクは作らない。
- DB 構築ツールの `docker-compose.postgres.yml` と `docker-compose.chroma*.yml` は、PostgreSQL（5431）と Chroma（8000、8100）をホストの全インターフェースに公開する。Chroma には認証の設定がない。

#### (5) 参考：ブラウザ側の通信

| 接続先 | 用途 | 実装ファイル | 通信方式 | 備考 |
|---|---|---|---|---|
| 本サービス（画面で指定した API Base URL。空欄なら表示中のオリジン） | 集計表示、推薦・フィードバックの試行、Spotify ログイン画面の起動 | `app/static/dashboard.html` | `fetch()` で `GET /v1/debug/dashboard/summary?driver_id=…`、`POST /v1/recommendations/decide`、`/feedback`、`/v1/debug/users/{driver_id}/spotify/sync`、`/v1/track-features/build`。ログインは `{API Base URL}/v1/spotify/login?driver_id=…` を開く | 外部の CDN・スクリプトは読み込まない。API サーバーには CORS の設定がないため、別オリジンを指定した場合はブラウザが応答の読取りを拒否する |
| 本サービス | DB とベクトル DB の閲覧 | `app/static/db_viewer.html` | `fetch()` で `GET /v1/debug/db/tables`、`/v1/debug/db/table/{table}?limit=…&offset=…`、`/v1/debug/chroma/rows?…` | 同上 |
| DB 構築ツールのサーバー（同一オリジン） | Spotify データ・歌詞・ベクトル DB の操作 | `tool/lyric_vdb_builder/frontend/app.js`、`db.js`、`vector_db.js` | `fetch()`（`credentials: "include"`）で相対パス `/auth/spotify/*`、`/api/spotify/*`、`/api/db/*`、`/api/vector-db/*`。ログインは `location.href = "/auth/spotify/login"` | 外部の CDN・フォント・画像は読み込まない。Spotify の楽曲リンクは利用者がクリックした場合のみ開く |
| Gradio の画面（同一オリジン） | 設定エディタの操作 | `tool/settings_ui/app.py`（Gradio が生成） | Gradio 内部の通信のみ | テーマのフォントは `LocalFont` を用い、外部のフォントは読み込まない |

- `httpx` は要求ごとに INFO レベルで「メソッド・URL（クエリを含む）・ステータス」を出力する（ロガー名 `httpx`）。API サーバーはログの設定を行わず、uvicorn の既定設定もルートロガーを設定しないため、API サーバーではこの INFO ログは出力されない（7.3）。一方、`scripts/rebuild_vector_index.py` と `tool/lyric_vdb_builder/backend/scripts/sync_chroma_embeddings.py`（`main()` から実行した場合）は `logging.basicConfig(level=INFO)` を設定するため、埋め込み API と Chroma への要求 URL がログに出る。設定エディタと DB 構築ツールのサーバーもログの設定を行わないため、httpx の INFO ログは出力されない。要求ヘッダー（`Authorization`）と本文はいずれの場合も出力されない。
- chromadb の利用状況の送信（テレメトリ）について、本リポジトリは `chromadb.Settings` を渡さないため `anonymized_telemetry` は既定値（True）のままである。ただし基準コミットの `uv.lock` が固定する chromadb 1.5.9 では、送信を担う `chromadb.telemetry.product.posthog.Posthog.capture()` の中身が空（何もしない）であり、`posthog` パッケージも依存関係に含まれないため、テレメトリの通信は発生しない。OpenTelemetry の送信先（`chroma_otel_collection_endpoint`）も既定で空である。
- chromadb のクライアントは同期 API であり、`ChromaTrackVectorStore` は `async` 関数の中からそのまま呼び出す（スレッドへの退避はしない）。このため Chroma の応答待ちの間、API サーバーのイベントループは他の要求を処理しない。
- `OPENAI_BASE_URL` の既定値が `https://api.openai.com/v1` であるため、LLM・埋め込みの接続先を設定しない場合、推薦要求のたびに OpenAI へ埋め込み要求が送られる（API キーがなければ認証エラーとなり、推薦は `degraded` となる）。
- `docker-compose.llm.yml` の Ollama コンテナは `OLLAMA_NO_CLOUD=1` を設定し、ポートを 127.0.0.1 にのみ公開する。

---

---

## 第 6 章　設定項目一覧

本章は `infrastructure/settings.py` の `RecommenderCoreSettings` が定義する全 88 項目を記載する（項目数は `RecommenderCoreSettings.model_fields` の件数。`settings.py` の import は `pydantic`、`pydantic_settings`、`settings_meta.py` のみを読み込み、外部へ接続しないことを確認したうえで `.venv\Scripts\python.exe` で数えた）。節の分け方と順序は `infrastructure/settings_meta.py` の `GROUPS`（12 グループ）に従う。同じ `.env` に記載されるが `Settings` を通さずに読まれる 8 キー（`settings_meta.EXTERNAL_ENV_KEYS`）は 6.14 に一覧のみを示す。

**読込みの仕組み**

| 項目 | 内容 |
|---|---|
| 読込み元 | プロセスの環境変数と、プロジェクトルート（`settings.py` の 3 階層上＝リポジトリルート）の `.env`（UTF-8）。`.env` の位置はカレントディレクトリによらない。環境変数の値が `.env` の値より優先され、どちらにも無い項目はコード上の既定値を使う |
| 環境変数名 | 各項目の `validation_alias`（`AliasChoices`）に列挙された名前。複数ある項目は先頭が正式名、2 番目以降が別名である。同じ読込み元に正式名と別名が両方ある場合は正式名が優先され（例：`.env` に `DATABASE_URL` と `PG_DSN` があれば `DATABASE_URL`）、読込み元が異なる場合は読込み元の優先順位が優先される（例：環境変数 `PG_DSN` は `.env` の `DATABASE_URL` より優先）。大文字・小文字は区別しない |
| 旧 `OPENAI_*` へのフォールバック | 次の 8 個の `effective_*` プロパティが、新しい項目が空のときに旧項目を使う。`effective_llm_enabled`（`LLM_ENABLED` が未設定＝`None` のとき `OPENAI_RAG_QUERY_ENABLED`）、`effective_llm_temperature`（`LLM_TEMPERATURE` が `None` のとき `OPENAI_RAG_QUERY_TEMPERATURE`）、`effective_llm_base_url`／`effective_embedding_base_url`（`OPENAI_BASE_URL`）、`effective_llm_api_key`／`effective_embedding_api_key`（`OPENAI_API_KEY`）、`effective_llm_model`（`OPENAI_RAG_QUERY_MODEL`）、`effective_embedding_model`（`OPENAI_EMBEDDING_MODEL`）。`LLM_ENABLED` と `LLM_TEMPERATURE` 以外は `or` で判定するため、空文字もフォールバックの対象になる |
| 未定義のキー | `.env` に `Settings` が定義しないキーがあっても無視する（`extra="ignore"`） |
| 空の値 | `KEY=` と書いた行は空文字として読まれる。`str` 型の項目は空文字になり、`int \| None`／`bool \| None`／`float \| None` 型の 4 項目（`CHROMA_PORT`、`LLM_ENABLED`、`LLM_TEMPERATURE`、`EMBEDDING_DIMENSIONS`）は型変換に失敗して起動できない（実測）。未設定に戻すにはキーを削除するかコメントアウトする |
| 反映のタイミング | `get_settings()` は `functools.lru_cache` で初回に生成したインスタンスをプロセス内で共有し、キャッシュを消去するコードはない。値の変更はプロセスの再起動で反映される。`recommender_start.bat` は `uvicorn --reload --reload-include .env` で起動するため `.env` の保存で自動的に再起動する。`README.md` に記載の起動コマンド（`--reload` のみ）は `.env` の変更を監視しない。パッケージの `__init__.py` は、リローダー経由で `.env` の値が環境変数として固定されるのを避けるため `load_dotenv` を呼ばない |
| 起動時の検査 | `Settings` 自体に項目間の検査（モデル検証関数）はない。型変換と各項目の範囲制約（`ge`／`le`／`gt`）に違反すると `ValidationError` となる。初回の `get_settings()` と推薦処理の各部品の生成は `app/main.py` の import 時（モジュール直下の `RecommendationServiceCompat()`）に行われるため、これらの違反と 6.13 の規則に違反した場合は例外により起動を中止する |
| 雛形 | `.env.example`（`scripts/gen_env_example.py` が生成。全 88 項目と外部 8 キーを全行コメントアウトで記載）、`.env.local.example`（全ローカル構成）、`.env.openai.example`（OpenAI 構成）。6.14 参照 |
| 他のプロセス | CLAP 埋め込みサービス（`scripts/serve_clap_embeddings.py`）は `load_dotenv` で同じ `.env` を読み（環境変数が優先）、`AUDIO_EMBEDDING_MODEL`、`AUDIO_EMBEDDING_DIMENSIONS`、`AUDIO_EMBEDDING_API_KEY` を `os.getenv` で直接参照する。設定エディタ（4.14）は同じ `.env` を編集する |

**凡例**

- 節の見出しは `settings_meta.GROUPS` の表示名（中国語）を和訳し、括弧内にグループのキーを示す。
- 型：`str | None` は未設定（`None`）を許す項目である。括弧内の範囲（例：1〜4,096、> 0）は `Field` の `ge`／`le`／`gt` による制約で、違反は起動時エラーとなる。エディタ用メタデータの `min`／`max` は画面上の範囲であり、本表には含めない。
- 環境変数名の（別名：…）は、正式名の代わりに使える名前である。
- 機密区分：「機密」は API キー・トークン・シークレット・パスワードを含む接続文字列、「注意」は接続先の URL・ホスト・ポート・コレクション名および契約を識別し得る値、「一般」はそれ以外とする。
- 変更時の影響の「エディタ：」以降は、`settings_meta.ui()` のメタデータに基づく設定エディタ（4.14）での扱いを示す。高リスク＝`risk="high"`（変更の保存時に確認が必要）、機密＝`secret=True`（値を表示しない）、詳細＝`advanced=True`（詳細設定欄に表示）、前提＝`depends_on`、回退＝`fallback`。`risk="medium"` はメタデータとして付与されているが、エディタの動作は `low` と同じである。
- 参照箇所は、基準コミットの `src/`、`scripts/`、`alembic/` のうち `settings.py`、`settings_meta.py` 以外のコードを対象に、属性参照（`.項目名`）と `effective_*` プロパティ経由の参照を grep で確認した。設定エディタ（`tool/settings_ui/`）とテストは含めない。88 項目のすべてに参照箇所があり、「参照箇所なし」の項目はない。ただし `LLM_ENABLED`、`LLM_BASE_URL`、`LLM_API_KEY`、`LLM_MODEL`、`LLM_TEMPERATURE`、`EMBEDDING_BASE_URL`、`EMBEDDING_API_KEY` と 6.12 の 6 項目の計 13 項目は、`effective_*` プロパティ経由でのみ参照される。

### 6.1 基本接続（`connection`）

| 環境変数名 | 型 | 既定値 | 用途 | 機密区分 | 変更時の影響 |
|---|---|---|---|---|---|
| `DATABASE_URL`（別名：`PG_DSN`） | str | `postgresql+asyncpg://postgres:****@localhost:5432/eos_music`（パスワード部分は本書では伏せる） | PostgreSQL の接続文字列（asyncpg 形式）。アプリケーション（`infrastructure/db.py` のエンジン生成）と Alembic マイグレーション（`alembic/env.py`）の両方が使う | 機密 | 接続先 DB とマイグレーションの適用先が変わる。ユーザー名・パスワードを含むため取扱いに注意する。エディタ：高リスク、機密 |
| `CHROMA_HOST` | str \| None | なし（`None`） | 設定時は Chroma に HTTP で接続し、未設定時は `CHROMA_PERSIST_PATH` のローカル永続化ディレクトリを使う。`scripts/rebuild_vector_index.py`、`scripts/smoke_audio_retrieval.py`、`scripts/evaluate_audio_retrieval.py` も参照する | 注意 | ベクトル検索の接続方式と接続先が変わる |
| `CHROMA_PORT` | int \| None | なし（HTTP 接続時は 8000 を使う） | Chroma の HTTP ポート。`CHROMA_HOST` 設定時のみ使う | 注意 | 接続先の Chroma インスタンスが変わる。歌詞と音声の collection は同じインスタンスから読む。`CHROMA_PORT=`（空）は起動時エラー |
| `CHROMA_COLLECTION` | str \| None | なし（`None`） | 歌詞ベクトルの collection 名。空のときは `CHROMA_COLLECTION_NAME`、両方空のときは `track_features_v1` を使う。推薦応答の `tool_calls` と検索スナップショットにも記録する | 注意 | 検索対象の歌詞ベクトルが変わる。厳格検証が有効な場合は collection の metadata が 6.3 の設定と一致する必要がある。エディタ：高リスク、回退 `CHROMA_COLLECTION_NAME` |
| `CHROMA_COLLECTION_NAME` | str \| None | なし（`None`） | 歌詞ベクトル collection 名の旧項目 | 注意 | `CHROMA_COLLECTION` が空のときだけ効く。エディタ：詳細 |
| `CHROMA_NAMESPACE` | str \| None | なし（`None`） | 空でない場合、metadata の `vector_namespace` がこの値のベクトルだけを検索し、書込み時にも付与する。歌詞と音声の collection で共用する。検索スナップショットにも記録する | 一般 | 構築時の値と異なると、該当するベクトルが検索されなくなる |
| `CHROMA_PERSIST_PATH` | str | `./.chroma` | `CHROMA_HOST` が未設定のときに使うローカル Chroma のディレクトリ。相対パスはプロジェクトルートを基準に解決する | 一般 | ローカル Chroma の読込み・書込み先が変わる。エディタ：詳細 |
| `VECTOR_COLLECTION_STRICT_VALIDATION` | bool | `false` | collection の metadata（`hnsw:space`、`embedding_provider`、`embedding_model`、`embedding_model_version`、`prompt_version`、`embedding_dimensions`）が設定と一致するかを接続時に検査する | 一般 | true の場合、不一致の collection はその系統の検索を無効にし、ERROR ログを出す（起動は止まらない）。雛形 2 種（`.env.local.example`、`.env.openai.example`）は true |

### 6.2 LLM（クエリ書換え）（`llm`）

| 環境変数名 | 型 | 既定値 | 用途 | 機密区分 | 変更時の影響 |
|---|---|---|---|---|---|
| `LLM_ENABLED` | bool \| None | なし（`None`） | 運転・感情のコンテキストを LLM で場面描写に書き換えてから歌詞を検索するかどうか（`application/recommendation_v2/rag_query_builder.py`）。未設定のときは `OPENAI_RAG_QUERY_ENABLED`（既定 true）に従う | 一般 | false にすると構造化したコンテキスト文をそのまま埋め込んで検索する。既定値のままでは書換えは有効の扱いになる。`LLM_ENABLED=`（空）は起動時エラー。エディタ：回退 `OPENAI_RAG_QUERY_ENABLED` |
| `LLM_PROVIDER` | str | `openai_compatible` | LLM の提供方。`openai_compatible`、`openai`、`ollama` のいずれも OpenAI 互換クライアントで呼び出し、値は検査とログ・推薦応答の `tool_calls` への記録に使う | 一般 | 3 値以外（小文字化と `-`→`_` の正規化後）は起動時エラー。LLM が無効でも検査される（6.13）。エディタ：前提 `LLM_ENABLED` |
| `LLM_BASE_URL` | str \| None | なし（`None`。空のときは `OPENAI_BASE_URL`） | OpenAI 互換 API のベース URL | 注意 | 書換え要求の送信先が変わる。URL に `api.openai.com` を含み、有効な API キーが無い場合は書換えを行わない。エディタ：前提 `LLM_ENABLED`、回退 `OPENAI_BASE_URL` |
| `LLM_API_KEY` | str \| None | なし（`None`。空のときは `OPENAI_API_KEY`） | 書換え要求の API キー | 機密 | 空にすると `OPENAI_API_KEY` が使われる。ローカル LLM では非秘密のダミー値を設定する運用が help 文に記載されている。エディタ：機密、前提 `LLM_ENABLED`、回退 `OPENAI_API_KEY` |
| `LLM_MODEL` | str \| None | なし（`None`。空のときは `OPENAI_RAG_QUERY_MODEL`） | 書換えに使うモデル名。推薦応答の `tool_calls` とダッシュボードにも表示する | 一般 | モデル名が空になると書換えを行わない。エディタ：前提 `LLM_ENABLED`、回退 `OPENAI_RAG_QUERY_MODEL` |
| `LLM_TEMPERATURE` | float \| None | なし（`None`。未設定のときは `OPENAI_RAG_QUERY_TEMPERATURE`） | 書換えの temperature | 一般 | 書換え結果のばらつきが変わる。`LLM_TEMPERATURE=`（空）は起動時エラー。エディタ：前提 `LLM_ENABLED`、回退 `OPENAI_RAG_QUERY_TEMPERATURE` |
| `LLM_TIMEOUT_SECONDS` | float（> 0） | `20.0` | 書換え要求 1 回のタイムアウト（秒） | 一般 | 失敗時は WARNING ログを出し、構造化したコンテキスト文で検索を続ける。エディタ：前提 `LLM_ENABLED` |
| `LLM_MAX_OUTPUT_TOKENS` | int（1〜4,096） | `200` | 書換え結果の最大出力トークン数 | 一般 | 小さくすると場面描写が途中で切れる。エディタ：詳細、前提 `LLM_ENABLED` |

### 6.3 歌詞ベクトル（`embedding`）

| 環境変数名 | 型 | 既定値 | 用途 | 機密区分 | 変更時の影響 |
|---|---|---|---|---|---|
| `EMBEDDING_PROVIDER` | str | `openai_compatible` | 歌詞用埋め込みの提供方。3 値とも OpenAI 互換クライアントで呼び出す。collection metadata の `embedding_provider` として比較・書込みし、推薦応答の `tool_calls` と検索スナップショットにも記録する | 一般 | 3 値以外は起動時エラー（6.13）。厳格検証が有効な場合は collection 構築時の値と一致する必要がある |
| `EMBEDDING_BASE_URL` | str \| None | なし（`None`。空のときは `OPENAI_BASE_URL`） | 埋め込み API のベース URL。推薦時のクエリ埋め込み、楽曲特徴量の構築、索引の再構築で使う | 注意 | 埋め込み要求（歌詞・コンテキスト文）の送信先が変わる。エディタ：回退 `OPENAI_BASE_URL` |
| `EMBEDDING_API_KEY` | str \| None | なし（`None`。空のときは `OPENAI_API_KEY`） | 埋め込み API の API キー | 機密 | 空にすると `OPENAI_API_KEY` が使われる。エディタ：機密、回退 `OPENAI_API_KEY` |
| `EMBEDDING_MODEL` | str \| None | なし（`None`。空のときは `OPENAI_EMBEDDING_MODEL`） | 埋め込みモデル名。collection metadata の比較、検索スナップショット、ダッシュボード表示にも使う | 一般 | collection 構築時のモデルと異なると、異なるベクトル空間で検索することになる。エディタ：高リスク、回退 `OPENAI_EMBEDDING_MODEL` |
| `EMBEDDING_MODEL_VERSION`（別名：`OPENAI_EMBED_MODEL_VERSION`） | str | `default` | collection metadata に書き込み・比較する版ラベル | 一般 | 厳格検証時の判定が変わる。help 文によれば既定値 `default` は既存の collection（`local-v1`／`openai-v1`）と一致しない。エディタ：高リスク |
| `EMBEDDING_DIMENSIONS`（別名：`OPENAI_EMBED_DIMENSIONS`） | int \| None（≥ 1） | なし（`None`） | 埋め込みの次元数。埋め込みクライアントに渡し、collection metadata の比較とベクトル長の検査に使う | 一般 | collection の次元と異なると検索・書込みでエラーになる。`EMBEDDING_DIMENSIONS=`（空）は起動時エラー。エディタ：高リスク |
| `EMBEDDING_TIMEOUT_SECONDS` | float（> 0） | `30.0` | 埋め込み要求 1 回のタイムアウト（秒）。推薦時と索引再構築時の両方で使う | 一般 | エディタ：詳細 |
| `EMBEDDING_BATCH_SIZE`（別名：`EMBED_BATCH_SIZE`） | int（1〜1,024） | `32` | 歌詞索引の再構築（`scripts/rebuild_vector_index.py`、`--batch-size` で上書き可）で 1 バッチに埋め込む件数 | 一般 | 推薦サービスの動作は変わらない（参照はスクリプトのみ）。エディタ：詳細 |
| `EMBEDDING_PROMPT_VERSION`（別名：`OPENAI_EMBED_PROMPT_VERSION`） | str | `lyrics-v1` | collection metadata の `prompt_version` として書込み・比較する版ラベル。検索スナップショットにも記録する | 一般 | 厳格検証時の判定が変わる。エディタ：高リスク |

### 6.4 音声検索と融合（`audio`）

| 環境変数名 | 型 | 既定値 | 用途 | 機密区分 | 変更時の影響 |
|---|---|---|---|---|---|
| `AUDIO_RETRIEVAL_ENABLED` | bool | `false` | CLAP 音声ベクトル検索の総スイッチ | 一般 | true かつ `FUSION_WEIGHT_AUDIO` > 0 の場合、起動時に CLAP クライアントと音声 collection を準備し、6.13 の規則 4〜6 が適用される。ローカル CLAP サービスへの通信が発生する。false の間は全リクエストが control となる |
| `AUDIO_EMBEDDING_PROVIDER` | str | `laion-clap` | 音声 collection metadata に書込み・比較するラベル。クエリスナップショットにも記録する。呼出し方式には影響しない | 一般 | 厳格検証時の判定が変わる。エディタ：詳細、前提 `AUDIO_RETRIEVAL_ENABLED` |
| `AUDIO_EMBEDDING_BASE_URL` | str \| None | なし（`None`） | CLAP サービス（OpenAI 互換）のベース URL | 注意 | 音声検索が有効で空の場合は起動時エラー（6.13）。エディタ：前提 `AUDIO_RETRIEVAL_ENABLED` |
| `AUDIO_EMBEDDING_API_KEY` | str \| None | なし（`None`） | CLAP サービスの API キー。CLAP サービス側も `CLAP_SERVICE_API_KEY` が未設定のときこの値を要求キーとして使う | 機密 | 両者の値が一致しないと音声埋め込みが失敗する。エディタ：機密、前提 `AUDIO_RETRIEVAL_ENABLED` |
| `AUDIO_EMBEDDING_MODEL` | str | `laion/larger_clap_general` | CLAP モデル名。要求のモデル名、collection metadata の比較、検索・クエリスナップショットに使う。CLAP サービスも `CLAP_SERVICE_MODEL` が未設定のときに読み込むモデルとして使う | 一般 | 音声 collection の構築時と異なると検索結果が意味を持たなくなる。`laion/larger_clap_music` はエディタがエラーとして扱う。エディタ：高リスク、前提 `AUDIO_RETRIEVAL_ENABLED` |
| `AUDIO_EMBEDDING_MODEL_VERSION` | str | 空文字（`""`） | 音声 collection metadata に書込み・比較する版ラベル。クエリスナップショットにも記録する | 一般 | 厳格検証時の判定が変わる。エディタ：高リスク、詳細、前提 `AUDIO_RETRIEVAL_ENABLED` |
| `AUDIO_EMBEDDING_DIMENSIONS` | int（≥ 1） | `512` | 音声埋め込みの次元数。要求、collection metadata の比較、クエリスナップショットに使う。CLAP サービスも `CLAP_SERVICE_DIMENSIONS` が未設定のときに使う | 一般 | 音声 collection の次元と異なるとエラーになる。エディタ：高リスク、前提 `AUDIO_RETRIEVAL_ENABLED` |
| `AUDIO_EMBEDDING_TIMEOUT_SECONDS` | float（> 0） | `30.0` | CLAP 要求 1 回のタイムアウト（秒） | 一般 | エディタ：詳細、前提 `AUDIO_RETRIEVAL_ENABLED` |
| `AUDIO_PROMPT_VERSION` | str | `v1` | 音声クエリの prompt 版ラベル（フィールド名は `audio_embedding_prompt_version`）。collection metadata の比較と検索・クエリスナップショットに使う。実際のクエリ文は変わらない | 一般 | 厳格検証時の判定が変わる。エディタ：詳細、前提 `AUDIO_RETRIEVAL_ENABLED` |
| `AUDIO_COLLECTION`（別名：`AUDIO_CHROMA_COLLECTION`） | str \| None | なし（`None`） | 音声ベクトルの collection 名。歌詞 collection と同じ Chroma から読む | 注意 | 音声検索が有効で空の場合は起動時エラー（6.13）。エディタ：高リスク、前提 `AUDIO_RETRIEVAL_ENABLED` |
| `FUSION_WEIGHT_LYRICS` | float（0〜1） | `0.5` | 歌詞検索と音声検索の融合における歌詞側の重み。検索スナップショットに記録する | 一般 | 音声検索が有効な場合、`FUSION_WEIGHT_AUDIO` との合計が 1 でないと起動時エラー（6.13）。0 にすると音声類似度のみで順位付けする。エディタ：前提 `AUDIO_RETRIEVAL_ENABLED` |
| `FUSION_WEIGHT_AUDIO` | float（0〜1） | `0.5` | 融合における音声側の重み | 一般 | 0 にすると音声分岐は動かず、全リクエストが control となる。エディタ：前提 `AUDIO_RETRIEVAL_ENABLED` |
| `AUDIO_RETRIEVAL_AB_ENABLED` | bool | `false` | 音声検索の A/B 分流 | 一般 | 総スイッチが有効でこの項目が false のときは全リクエストが treatment、true のときは次項の割合で分流する。エディタ：前提 `AUDIO_RETRIEVAL_ENABLED` |
| `AUDIO_RETRIEVAL_AB_TREATMENT_RATIO` | float（0〜1） | `0.5` | A/B 有効時に treatment（音声分岐を使う）とする割合。介入 ID・`context_id`・`driver_id` から作るキーのハッシュで決定的に割り当てる（名前空間 `audio_retrieval`） | 一般 | 音声分岐を使うリクエストの割合が変わる。エディタ：前提 `AUDIO_RETRIEVAL_AB_ENABLED` |

### 6.5 推薦と個人化リランキング（`recommender`）

| 環境変数名 | 型 | 既定値 | 用途 | 機密区分 | 変更時の影響 |
|---|---|---|---|---|---|
| `RECOMMENDER_MAX_PER_ARTIST` | int | `2` | 再ランキング後、1 アーティスト（先頭アーティストで判定）あたり残す曲数の上限（`application/recommendation_v2/filters.py`）。ダッシュボードにも表示する | 一般 | 大きくすると結果が少数のアーティストに偏る。1 未満は 1 として扱う |
| `RECOMMENDER_RERANKER_ENABLED` | bool | `true` | 運転者のフィードバックに基づく個人化リランキングとアーティスト除外 | 一般 | false にすると `PersonalizationReranker` が冒頭で処理を終えるため、Effect リランキング（6.7）と介入時のペナルティ（6.8）も適用されない |
| `RECOMMENDER_RERANKER_MIN_FEEDBACK_EVENTS` | int | `20` | フィードバック件数がこれ未満の運転者には個人化シグナルとアーティスト除外を使わない | 一般 | 0 にすると常に個人化を行う。エディタ：前提 `RECOMMENDER_RERANKER_ENABLED` |
| `RECOMMENDER_RERANKER_WEIGHT_SEMANTIC` | float | `0.7` | 順位スコアにおける意味類似度の重み | 一般 | 順位が変わる。3 つの重みの合計が 1 でない場合、エディタが警告する（起動は可能）。エディタ：前提 `RECOMMENDER_RERANKER_ENABLED` |
| `RECOMMENDER_RERANKER_WEIGHT_TRACK` | float | `0.2` | 曲単位のフィードバックシグナルの重み | 一般 | 同上 |
| `RECOMMENDER_RERANKER_WEIGHT_ARTIST` | float | `0.1` | アーティスト単位のフィードバックシグナルの重み | 一般 | 同上 |
| `RECOMMENDER_RERANKER_TRACK_SIGNAL_SCALE` | float | `8.0` | 曲シグナル＝tanh（曲の累計スコア ÷ この値） | 一般 | 大きくするとシグナルが飽和しにくくなる。0 では計算時に 0 で除算する（起動時には検査しない。エディタはエラーとして扱う）。エディタ：詳細、前提 `RECOMMENDER_RERANKER_ENABLED` |
| `RECOMMENDER_RERANKER_ARTIST_SIGNAL_SCALE` | float | `12.0` | アーティストシグナル＝tanh（累計スコア ÷ この値） | 一般 | 同上 |
| `RECOMMENDER_ARTIST_EXCLUDE_THRESHOLD` | float | `-6.0` | アーティストの累計スコアがこの値以下で、かつ否定的フィードバック数が次項以上のとき、そのアーティストを推薦しない | 一般 | 小さくすると除外されにくくなる |
| `RECOMMENDER_ARTIST_EXCLUDE_MIN_EVENTS` | int | `2` | アーティスト除外に必要な否定的フィードバック（重みが負のイベント）の最小件数 | 一般 | 0 にすると累計スコアのみで判定する |

### 6.6 Effect スコア算出（`effect_scoring`）

本節の 11 項目は `application/recommendation_v2/effect_score_service.py` が効果スコアの算出パラメーターとして読み、Effect リランキングの treatment と確認用 API（`GET /v1/debug/effect-scores`）で使われる。

| 環境変数名 | 型 | 既定値 | 用途 | 機密区分 | 変更時の影響 |
|---|---|---|---|---|---|
| `RECOMMENDER_EFFECT_WINDOW_DAYS` | int | `30` | これより古い観測結果は集計に含めない（日） | 一般 | 集計対象の期間が変わる |
| `RECOMMENDER_EFFECT_HALF_LIFE_DAYS` | float | `10.0` | 観測結果の重み＝exp（−経過日数 × ln2 ÷ 半減期） | 一般 | 短くすると最近の結果を重視する。0 では計算時に 0 で除算する（エディタはエラーとして扱う） |
| `RECOMMENDER_EFFECT_SHRINKAGE_K` | float | `3.0` | 層平均＝加重合計 ÷（証拠量 + k）で 0 へ縮小する係数 | 一般 | 大きくすると保守的になる。エディタ：詳細 |
| `RECOMMENDER_EFFECT_GRADE_THRESHOLD` | float | `0.5` | 目標方向の変化量（Fusion 等級、基線補正後）がこの値以上で good、−この値以下で bad、その間を neutral とする | 一般 | 等級の分布が変わる。エディタ：詳細 |
| `RECOMMENDER_EFFECT_RESIDUALIZE_MIN_N` | float | `20.0` | 基線区間内の観測数がこれ未満なら残差化を行わず生の増分を使う | 一般 | エディタ：詳細 |
| `RECOMMENDER_EFFECT_LAYER_PRIOR_TRACK` | float | `1.0` | 曲・アーティスト・ジャンルの 3 層の加重平均における曲層の事前重み | 一般 | 3 層の比率が変わる。0 でその層を無視する。エディタ：詳細 |
| `RECOMMENDER_EFFECT_LAYER_PRIOR_ARTIST` | float | `0.6` | アーティスト層の事前重み | 一般 | 同上 |
| `RECOMMENDER_EFFECT_LAYER_PRIOR_GENRE` | float | `0.3` | ジャンル層の事前重み | 一般 | 同上 |
| `RECOMMENDER_EFFECT_LAYER_CREDIBILITY_K` | float | `4.0` | 層の信頼度＝証拠量 ÷（証拠量 + k） | 一般 | 大きくすると証拠の少ない層を信頼しなくなる。エディタ：詳細 |
| `RECOMMENDER_EFFECT_PERSONAL_K` | float | `5.0` | 個人の比率＝個人の証拠 ÷（個人の証拠 + k）。残りは全運転者の平均を使う | 一般 | 大きくすると全体データへの依存が増す。エディタ：詳細 |
| `RECOMMENDER_EXPLORE_C` | float | `1.0` | UCB 探索加点＝c × √（ln（1 + 総証拠）÷（1 + 当該曲の証拠）） | 一般 | 0 で探索加点を無効にする |

### 6.7 Effect リランキングと実験（`effect_rerank`）

| 環境変数名 | 型 | 既定値 | 用途 | 機密区分 | 変更時の影響 |
|---|---|---|---|---|---|
| `RECOMMENDER_EFFECT_RERANK_ENABLED` | bool | `false` | 効果スコアを順位付けに使う（Phase 4）総スイッチ | 一般 | true にすると treatment のリクエストで効果項と探索項が順位スコアに加わり、推薦結果が変わる。`RECOMMENDER_RERANKER_ENABLED=false` の場合は適用されない |
| `RECOMMENDER_EFFECT_WEIGHT` | float | `0.35` | 効果項＝この値 × tanh（効果平均 ÷ `RECOMMENDER_EFFECT_SCALE`） | 一般 | 0 で効果スコアを使わない。エディタ：前提 `RECOMMENDER_EFFECT_RERANK_ENABLED` |
| `RECOMMENDER_EFFECT_SCALE` | float | `1.0` | 効果平均を順位付けに入れる前に割る値 | 一般 | 0 では計算時に 0 で除算する（エディタはエラーとして扱う）。エディタ：詳細、前提 `RECOMMENDER_EFFECT_RERANK_ENABLED` |
| `RECOMMENDER_EXPLORE_WEIGHT` | float | `0.15` | 探索加点（6.6 の `RECOMMENDER_EXPLORE_C`）の重み | 一般 | 0 で探索を無効にする。エディタ：前提 `RECOMMENDER_EFFECT_RERANK_ENABLED` |
| `RECOMMENDER_EFFECT_AB_ENABLED` | bool | `false` | Effect リランキングの A/B 分流 | 一般 | false の間、総スイッチが有効なら全リクエストが treatment。エディタ：前提 `RECOMMENDER_EFFECT_RERANK_ENABLED` |
| `RECOMMENDER_EFFECT_AB_TREATMENT_RATIO` | float（0〜1） | `0.5` | A/B 有効時に treatment とする割合（`context_id` 等のハッシュで決定的に割り当てる。音声検索の A/B とは名前空間が異なる） | 一般 | Effect リランキングの適用割合が変わる。エディタ：前提 `RECOMMENDER_EFFECT_AB_ENABLED` |

### 6.8 介入コンテキスト（`intervention`）

本節の 6 項目は、推薦要求に `intervention_context` が含まれる場合にのみ効く。

| 環境変数名 | 型 | 既定値 | 用途 | 機密区分 | 変更時の影響 |
|---|---|---|---|---|---|
| `RECOMMENDER_INTERVENTION_REPEAT_PENALTY_WEIGHT` | float | `0.35` | 今回の介入で効果がなかった（plateau／worsening）試行と同じアーティストの候補から引く点数。同じジャンルの候補は重なりの割合 × 次項の比率で減点する | 一般 | 0 で無効になる。`RECOMMENDER_RERANKER_ENABLED=false` の場合は適用されない |
| `RECOMMENDER_INTERVENTION_GENRE_PENALTY_RATIO` | float | `0.5` | ジャンル一致時の減点比率 | 一般 | 同上 |
| `RECOMMENDER_INTERVENTION_CONSERVATIVE_DISTANCE` | float | `1.5` | 目標帯までの距離（Fusion 等級）がこの値以上のとき、低リスク側の順位付けに切り替える | 一般 | 保守的な順位付けに入る条件が変わる |
| `RECOMMENDER_INTERVENTION_CONSERVATIVE_EXPLORE_FACTOR` | float | `0.0` | 保守的な順位付けのときに残す探索加点の割合 | 一般 | 0 で探索加点を完全に無効にする |
| `RECOMMENDER_INTERVENTION_MAX_PER_ARTIST` | int | `1` | 1 回の介入内で 1 アーティストあたりの上限（`RECOMMENDER_MAX_PER_ARTIST` を超えない） | 一般 | 候補が不足する場合は通常の上限に戻して再計算し、INFO ログを出す |
| `RECOMMENDER_INTERVENTION_MAX_PER_GENRE` | int | `2` | 1 回の介入内で 1 ジャンルあたりの上限。曲のすべてのジャンルが上限に達した場合にのみ除き、ジャンル情報のない曲は制限しない | 一般 | 同上（不足時はジャンル上限を外す） |

### 6.9 可観測性（`observability`）

| 環境変数名 | 型 | 既定値 | 用途 | 機密区分 | 変更時の影響 |
|---|---|---|---|---|---|
| `RETRIEVAL_SNAPSHOT_ENABLED` | bool | `true` | 推薦ごとのクエリスナップショット（`music_recommendation_query_snapshot`：クエリ文、クエリ埋め込み、`driver_id`、A/B の群等）と、返却候補ごとの検索スナップショット（`music_recommendation_retrieval_snapshot`）を DB に記録する | 一般 | false にすると記録されず、効果結果を検索構成に帰属させられなくなる |

### 6.10 Spotify（`spotify`）

| 環境変数名 | 型 | 既定値 | 用途 | 機密区分 | 変更時の影響 |
|---|---|---|---|---|---|
| `SPOTIFY_BASE_URL` | str | `https://api.spotify.com/v1` | Spotify Web API のベース URL（`infrastructure/adapters/spotify_client.py` が検索、曲詳細、再生履歴、お気に入り、プレイリスト、トップトラックの取得に使う） | 注意 | Spotify API の呼出し先が変わる。エディタ：詳細 |
| `SPOTIFY_ACCOUNTS_BASE_URL` | str | `https://accounts.spotify.com` | Spotify アカウントサービスのベース URL（`application/spotify_oauth.py` が認可 URL `/authorize` とトークン取得・更新 `/api/token` に使う） | 注意 | OAuth の通信先が変わる。エディタ：詳細 |
| `SPOTIFY_TOKEN` | str \| None | なし（`None`） | 固定の Spotify アクセストークン。運転者の OAuth トークンが無い場合に、Spotify API の呼出しと `GET /v1/spotify/player-token` の応答に使う | 機密 | 設定すると、OAuth トークンの無い運転者についてもこのトークンで Spotify にアクセスする。トークンが一つも無い場合、曲検索は模擬データを返す。エディタ：機密 |
| `SPOTIFY_CLIENT_ID` | str \| None | なし（`None`） | Spotify アプリケーションのクライアント ID | 注意 | `SPOTIFY_CLIENT_SECRET` とのどちらかが未設定（空）の場合、OAuth の処理は `SpotifyOAuthConfigError` となり、ログイン・トークン交換を行えない |
| `SPOTIFY_CLIENT_SECRET` | str \| None | なし（`None`） | Spotify アプリケーションのクライアントシークレット。トークン交換・更新時の Basic 認証に使う | 機密 | 同上。エディタ：機密 |
| `SPOTIFY_REDIRECT_URI` | str | `http://127.0.0.1:18090/v1/spotify/callback` | OAuth のリダイレクト URI（認可 URL とトークン交換に付与） | 注意 | Spotify 側に登録した URI と推薦サービスのポートに一致させる必要がある |
| `SPOTIFY_SCOPE`（別名：`SPOTIFY_SCOPES`） | str | 下記の注を参照 | 認可要求に付与する OAuth スコープ（空白区切り） | 一般 | 追加した権限は運転者の再認可後に有効になる。エディタ：詳細 |
| `SPOTIFY_MARKET` | str | `JP` | 曲詳細取得（`/tracks/{id}`）の `market` パラメーター | 一般 | 空の場合も `JP` を使う |

注：`SPOTIFY_SCOPE` の既定値は `streaming user-read-playback-state user-modify-playback-state user-read-recently-played user-library-read playlist-read-private playlist-read-collaborative user-top-read` である。

### 6.11 外部データソース（`external`）

| 環境変数名 | 型 | 既定値 | 用途 | 機密区分 | 変更時の影響 |
|---|---|---|---|---|---|
| `LRCLIB_BASE_URL` | str | `https://lrclib.net/api` | 歌詞と言語の取得元（`application/track_features/providers.py`。楽曲特徴量の構築 `POST /v1/track-features/build` と `scripts/feature_builder_runner.py` で使う）。API キーは不要 | 注意 | 歌詞の取得先が変わる。エディタ：詳細 |

### 6.12 OpenAI（旧設定）（`openai_legacy`）

本節の 6 項目は `LLM_*`／`EMBEDDING_*` が空のときのフォールバックとしてのみ、`effective_*` プロパティ経由で使われる。

| 環境変数名 | 型 | 既定値 | 用途 | 機密区分 | 変更時の影響 |
|---|---|---|---|---|---|
| `OPENAI_API_KEY` | str \| None | なし（`None`） | `LLM_API_KEY`／`EMBEDDING_API_KEY` が空のときに使う API キー | 機密 | 設定すると、新項目が空の側でこのキーを使う。エディタ：機密 |
| `OPENAI_BASE_URL` | str | `https://api.openai.com/v1` | `LLM_BASE_URL`／`EMBEDDING_BASE_URL` が空のときの接続先 | 注意 | 新項目が空の側の送信先が変わる |
| `OPENAI_EMBEDDING_MODEL`（別名：`OPENAI_EMBED_MODEL`） | str | `text-embedding-3-small` | `EMBEDDING_MODEL` が空のときの埋め込みモデル | 一般 | 歌詞 collection とモデルが一致しなくなるおそれがある。エディタ：高リスク |
| `OPENAI_RAG_QUERY_ENABLED` | bool | `true` | `LLM_ENABLED` が未設定のときのクエリ書換えの有無 | 一般 | `LLM_ENABLED` 未設定時の書換えの有無が変わる |
| `OPENAI_RAG_QUERY_MODEL` | str | `gpt-4.1` | `LLM_MODEL` が空のときの書換えモデル | 一般 | 同上のモデルが変わる |
| `OPENAI_RAG_QUERY_TEMPERATURE` | float | `0.3` | `LLM_TEMPERATURE` が未設定のときの temperature | 一般 | 同上の temperature が変わる |

注：すべての項目が既定値のままの場合、クエリ書換えは有効（`gpt-4.1`、`https://api.openai.com/v1`）、歌詞の埋め込みは `text-embedding-3-small`（同 URL）の扱いとなる。API キーが無い場合、書換えは行われない（`api.openai.com` 宛てはキー必須の判定）が、埋め込み要求はキー無しで送信を試みる。

### 6.13 設定値の整合性チェック

`Settings` には項目間の検査（`model_validator` 等）は定義されていない。起動時の整合性チェックは、`Settings` 生成時の型・範囲の検査と、推薦処理の部品（`RetrievalContextBuilder`、`RagQueryBuilder`、`SemanticRetriever`）のコンストラクターが行う検査からなる。これらの部品は `app/main.py` の import 時に `RecommendationServiceCompat()` → `RecommendationOrchestrator()` の中で生成されるため、違反があれば例外により起動を中止する。

| No. | 規則 | 検査箇所 | 既定値での値 |
|---|---|---|---|
| 1 | すべての項目が宣言された型に変換できること。`CHROMA_PORT`、`LLM_ENABLED`、`LLM_TEMPERATURE`、`EMBEDDING_DIMENSIONS` は空文字も不可 | `Settings` 生成時（pydantic） | 該当なし（既定値は型に合致） |
| 2 | 範囲制約：`LLM_TIMEOUT_SECONDS`、`EMBEDDING_TIMEOUT_SECONDS`、`AUDIO_EMBEDDING_TIMEOUT_SECONDS` > 0／`LLM_MAX_OUTPUT_TOKENS` が 1〜4,096／`EMBEDDING_BATCH_SIZE` が 1〜1,024／`EMBEDDING_DIMENSIONS`、`AUDIO_EMBEDDING_DIMENSIONS` ≥ 1／`FUSION_WEIGHT_LYRICS`、`FUSION_WEIGHT_AUDIO`、`AUDIO_RETRIEVAL_AB_TREATMENT_RATIO`、`RECOMMENDER_EFFECT_AB_TREATMENT_RATIO` が 0〜1 | `Settings` 生成時（pydantic） | 20.0、30.0、30.0／200／32／`None`（未設定は検査対象外）、512／0.5、0.5、0.5、0.5 |
| 3 | `LLM_PROVIDER` と `EMBEDDING_PROVIDER` が `openai_compatible`、`openai`、`ollama` のいずれか（小文字化と `-`→`_` の置換後）。LLM が無効でも検査される | `infrastructure/ai/factory.py` の `create_chat_model`／`create_embedding_model`（`RetrievalContextBuilder`、`RagQueryBuilder` の生成時） | `openai_compatible`、`openai_compatible` |
| 4 | 音声検索が有効（`AUDIO_RETRIEVAL_ENABLED=true` かつ `FUSION_WEIGHT_AUDIO` > 0）の場合、`AUDIO_EMBEDDING_BASE_URL` が空でないこと | `factory.create_audio_embedding_model`（`RetrievalContextBuilder` の生成時） | 音声検索が無効のため検査されない |
| 5 | 音声検索が有効の場合、`AUDIO_COLLECTION` が空でないこと | `SemanticRetriever.__init__` | 同上 |
| 6 | 音声検索が有効の場合、\|`FUSION_WEIGHT_LYRICS` + `FUSION_WEIGHT_AUDIO` − 1.0\| ≤ 1e-6 | `SemanticRetriever.__init__` | 0.5 + 0.5 = 1.0（ただし音声検索が無効のため検査されない） |

上記以外に、`Settings` の項目には値の範囲制約はない。Chroma への接続失敗と、厳格検証（`VECTOR_COLLECTION_STRICT_VALIDATION=true`）での metadata 不一致は起動を止めず、ERROR ログを出して該当系統の検索を無効にする。

次の組合せは起動時には拒否されない（6.13 の規則 4〜6 を除く）。設定エディタ（4.14 の `tool/settings_ui/rules.py`）が保存前に検査し、「エラー」の項目が新たに生じる変更は保存できない。

| 組合せ | エディタの扱い | 実行時の挙動 |
|---|---|---|
| `AUDIO_RETRIEVAL_ENABLED=true` かつ `FUSION_WEIGHT_AUDIO` ≤ 0 | 警告 | 音声分岐は動かず、全リクエストが control となる |
| 音声検索が有効かつ `FUSION_WEIGHT_LYRICS` ≤ 0 | 情報 | 音声類似度のみで順位付けする（歌詞検索は実行され、音声の結果が無い場合の代替に使う） |
| 音声検索が有効かつ `AUDIO_COLLECTION` が空、重みの合計が 1 でない、または `AUDIO_EMBEDDING_BASE_URL` が空 | エラー | 起動時エラー（規則 4〜6） |
| `AUDIO_EMBEDDING_MODEL=laion/larger_clap_music` | エラー | サービスは検査しないため、そのまま起動する |
| `AUDIO_RETRIEVAL_AB_ENABLED=true` かつ `AUDIO_RETRIEVAL_ENABLED=false` | 警告 | 全リクエストが control となる |
| `RECOMMENDER_EFFECT_AB_ENABLED=true` かつ `RECOMMENDER_EFFECT_RERANK_ENABLED=false` | 警告 | 効果項は使われない |
| `RECOMMENDER_RERANKER_ENABLED=true` で `RECOMMENDER_RERANKER_WEIGHT_SEMANTIC`、`_TRACK`、`_ARTIST` の合計が 1 でない | 警告 | そのまま動作する（重みは相対値として使われる） |
| `RECOMMENDER_RERANKER_TRACK_SIGNAL_SCALE`、`RECOMMENDER_RERANKER_ARTIST_SIGNAL_SCALE`、`RECOMMENDER_EFFECT_SCALE`、`RECOMMENDER_EFFECT_HALF_LIFE_DAYS` が 0（負値） | エラー（負値は警告） | 起動は可能で、該当する計算で 0 で除算する（負値の場合も検査されずにそのまま計算に使われる） |
| 書換えが有効で `LLM_API_KEY` が空かつ `OPENAI_API_KEY` が設定済み | 情報 | `OPENAI_API_KEY` が使われる |
| 書換えが有効で有効な API キーが無く、接続先がループバック以外 | 警告 | 接続先が `api.openai.com` なら書換えを行わず、それ以外ならキー無しで要求する |
| `EMBEDDING_API_KEY` が空かつ `OPENAI_API_KEY` が設定済み | 情報 | 埋め込みに `OPENAI_API_KEY` が使われる |

### 6.14 `.env` 雛形との対応

| 確認項目 | `.env.example` | `.env.local.example` | `.env.openai.example` |
|---|---|---|---|
| 作成方法 | `scripts/gen_env_example.py` が `RecommenderCoreSettings` とエディタ用メタデータから生成する（手編集しない旨を冒頭に記載）。`--check` で差分を検査でき、基準コミットでは差分なし。`tests/unit/test_env_examples.py` も生成結果との一致を検査する | 手書き（全ローカル構成：Ollama、ローカル Chroma 8100） | 手書き（OpenAI 構成：OpenAI API、Chroma 8000） |
| 記載キー数 | 96（`Settings` の 88 項目＋外部 8 キー）。全行コメントアウトのため、そのまま `.env` に複写しても値は設定されない | 有効な行 49（`Settings` の 48 項目＋`OLLAMA_IMAGE`） | 有効な行 48（`Settings` の 48 項目） |
| `Settings` にあり雛形にないキー | なし | 40 項目（`CHROMA_COLLECTION_NAME`、`CHROMA_PERSIST_PATH`、6.5 のうち `RECOMMENDER_MAX_PER_ARTIST` 以外の 9 項目、6.6〜6.8 の 23 項目、6.12 の 6 項目）。既定値が使われる | 同左の 40 項目 |
| 雛形にあり `Settings` にないキー | 外部 8 キー（下表） | `OLLAMA_IMAGE` | なし |
| 別名での記載 | なし（すべて正式名） | なし | なし |
| 重複キー | なし | なし | なし |
| 既定値との差異 | なし（`None` の項目は `# KEY=` と値なしで記載）。ただし `CHROMA_PORT`、`LLM_ENABLED`、`LLM_TEMPERATURE`、`EMBEDDING_DIMENSIONS` の行を値なしのままコメント解除すると起動時エラーになる | 下表 | 下表 |
| 自動検査 | — | `tests/unit/test_env_examples.py` が、未知のキーが無いこと（外部 8 キーは既知扱い）と、記載値で `Settings` の検証が通ることを検査する | 同左 |

手書きの雛形 2 種で既定値と異なる値（パスワードは伏せる）：

| 環境変数名 | 既定値 | `.env.local.example` | `.env.openai.example` |
|---|---|---|---|
| `DATABASE_URL` | `postgresql+asyncpg://postgres:****@localhost:5432/eos_music` | `postgresql+asyncpg://music_app:****@127.0.0.1:5431/music_reco` | 同左 |
| `SPOTIFY_SCOPE` | 6.10 の注 | 既定値に `user-read-email user-read-private` を加えたもの | 同左 |
| `LLM_ENABLED` | なし（`None`） | `true` | `true` |
| `LLM_PROVIDER` | `openai_compatible` | `ollama` | `openai` |
| `LLM_BASE_URL` | なし | `http://127.0.0.1:11434/v1` | `https://api.openai.com/v1` |
| `LLM_API_KEY` | なし | `ollama`（非秘密のダミー値） | `replace-with-your-openai-api-key`（差替え用のダミー値） |
| `LLM_MODEL` | なし | `qwen3:4b-instruct` | `gpt-4.1` |
| `LLM_TIMEOUT_SECONDS` | `20.0` | `30` | `30` |
| `LLM_TEMPERATURE` | なし | `0.2` | `0.2` |
| `EMBEDDING_PROVIDER` | `openai_compatible` | `ollama` | `openai` |
| `EMBEDDING_BASE_URL` | なし | `http://127.0.0.1:11434/v1` | `https://api.openai.com/v1` |
| `EMBEDDING_API_KEY` | なし | `ollama`（非秘密のダミー値） | `replace-with-your-openai-api-key`（差替え用のダミー値） |
| `EMBEDDING_MODEL` | なし | `qwen3-embedding:4b` | `text-embedding-3-small` |
| `EMBEDDING_MODEL_VERSION` | `default` | `local-v1` | `openai-v1` |
| `EMBEDDING_DIMENSIONS` | なし | `2560` | `1536` |
| `EMBEDDING_TIMEOUT_SECONDS` | `30.0` | `120` | 既定値と同じ（`30`） |
| `EMBEDDING_BATCH_SIZE` | `32` | `4` | 既定値と同じ（`32`） |
| `AUDIO_EMBEDDING_BASE_URL` | なし | `http://127.0.0.1:8091/v1` | 同左 |
| `AUDIO_COLLECTION` | なし | `audio_v1` | `audio_v1` |
| `CHROMA_HOST` | なし | `127.0.0.1` | `127.0.0.1` |
| `CHROMA_PORT` | なし | `8100` | `8000` |
| `CHROMA_COLLECTION` | なし | `music_lyrics_qwen3_embedding_4b_local_v1_lyrics_v1` | `music_lyrics_openai_v1_lyrics_v1_cosine` |
| `CHROMA_NAMESPACE` | なし | `default` | `default` |
| `VECTOR_COLLECTION_STRICT_VALIDATION` | `false` | `true` | `true` |

- 両雛形とも `SPOTIFY_TOKEN`、`SPOTIFY_CLIENT_ID`、`SPOTIFY_CLIENT_SECRET`、`AUDIO_EMBEDDING_API_KEY` を値なし（`KEY=`）で記載しており、読み込むと `None` ではなく空文字になる。Spotify の参照側は真偽値で判定し、埋め込みクライアントは空のキーでは `Authorization` ヘッダーを付けないため、いずれも空文字は未設定と同じに扱われる。
- 両雛形とも `AUDIO_RETRIEVAL_ENABLED=false` である。`settings.py` の help 文は、`audio_v1` は 8001 番の Chroma インスタンスにのみ存在し、歌詞と音声の collection は同じインスタンスに置く必要があると記載している。雛形のポート（8100／8000）のまま音声検索を有効にすると、音声 collection が見つからない構成になる。
- `.env.local.example` の冒頭コメントは `docs/operations/deployment.md` と一致する旨を記載している。

`.env.example` に記載され、`Settings` を通さずに読まれる外部キー（`settings_meta.EXTERNAL_ENV_KEYS`）：

| 環境変数名 | 読込み元 | 既定値 | 機密区分 |
|---|---|---|---|
| `OLLAMA_IMAGE` | `docker-compose.llm.yml`（`${OLLAMA_IMAGE:-…}`） | `ollama/ollama:0.13.3` | 一般 |
| `CLAP_SERVICE_HOST` | `scripts/serve_clap_embeddings.py` | `127.0.0.1` | 注意 |
| `CLAP_SERVICE_PORT` | `scripts/serve_clap_embeddings.py` | `8091` | 注意 |
| `CLAP_SERVICE_DEVICE` | `clap_service/api.py` | なし（`None`。デバイスを指定せずにモデルを読み込む） | 一般 |
| `CLAP_SERVICE_MAX_BATCH_SIZE` | `clap_service/api.py` | `64` | 一般 |
| `CLAP_SERVICE_MODEL` | `clap_service/api.py` | `AUDIO_EMBEDDING_MODEL`、それも無ければ `laion/larger_clap_general` | 一般 |
| `CLAP_SERVICE_DIMENSIONS` | `clap_service/api.py` | `AUDIO_EMBEDDING_DIMENSIONS`、それも無ければ `512` | 一般 |
| `CLAP_SERVICE_API_KEY` | `clap_service/api.py` | `AUDIO_EMBEDDING_API_KEY`、それも無ければ空（認証なし） | 機密 |

---

## 第 7 章　データの取扱い

本章では、本リポジトリのプログラムが取り扱うデータのうち、個人を識別し得る情報、生体由来データ、運転状況、嗜好、利用履歴、認証情報について、受取り元、保存先、送信先、ログへの出力を示す。テーブルの列定義は第 4.11 節を、外部への通信の詳細は 5.2 を参照する。

### 7.1 取り扱うデータの種類

| データ | 区分 | 受取り元 | 送信先 |
|---|---|---|---|
| 運転者 ID（`driver_id`） | 個人を識別し得る情報 | `POST /v1/recommendations/decide`・`/feedback`・`/effect-outcome` の本文、`/v1/spotify/*` と `/v1/debug/*` のクエリ（`/v1/spotify/*` の既定値は `driver_001`）、スクリプトの引数（既定 `driver_001`） | 外部サービスへは送信しない（LLM・埋め込み API・Spotify のいずれにも含めない）。DB に保存する |
| 推薦文脈の識別子（`request_id`、`context_id`、`recommendation_id`、`play_session_id`、`intervention_id`） | 利用履歴の識別子 | TAN_mimamori からの要求 | 外部サービスへは送信しない。`intervention_id`（介入中）または `context_id` は A/B 割当てのハッシュの入力に使う |
| 生体由来の状態値（感情ラベル・感情スコア、疲労スコア、ストレススコア、心拍数） | 生体由来データ | `POST /v1/recommendations/decide` の `state_summary` | LLM（クエリ書換えの入力）、埋め込み API（書換え後の文、または書換えをしない場合は構造化テキストそのもの）。DB には検索クエリ文として保存する（7.2(1)） |
| 状態の変化量（心拍数・ストレス・感情スコアの変化） | 生体由来データ | `POST /v1/recommendations/feedback` の `state_delta` | なし（DB に保存） |
| 効果データ（Fusion レベルのベースライン平均・効果窓平均とサンプル数、カバレッジ率、`oriented_gain`、暫定評価、終了理由、完了率、スキップ位置、任意の `metadata`） | 生体由来データから算出した値 | `POST /v1/recommendations/effect-outcome`（TAN_mimamori） | なし（DB に保存。効果スコアの算出に使う） |
| 介入文脈（Fusion レベルのベースライン平均・現在平均、目標帯との距離、試行回数、既に再生した楽曲と各回の判定） | 生体由来データから算出した値 | `POST /v1/recommendations/decide` の `intervention_context` | なし（再ランキングにのみ使い、DB には保存しない） |
| 運転状況（道路種別、交通量、速度、連続運転時間、天候、車室モード、現地時刻）、安全条件 | 運転状況 | `POST /v1/recommendations/decide` の `driving_summary`、`safety_context` | LLM、埋め込み API（生体由来の状態値と同じ経路） |
| 音楽の嗜好（好きなジャンル、苦手なジャンル、よく聴くアーティスト。各 6 件まで使用） | 個人の嗜好 | `POST /v1/recommendations/decide` の `music_preferences` | LLM、埋め込み API（同上） |
| 行動フィードバック（操作種別、観測時点、再生状態・位置） | 利用履歴 | `POST /v1/recommendations/feedback` | なし（DB に保存し、嗜好スコアを再計算する） |
| Spotify の利用履歴（再生履歴と再生時刻、保存済み楽曲と保存時刻、プレイリストの ID・名称と追加時刻、よく聴く楽曲の順位） | 利用履歴 | Spotify Web API（`scripts/feature_builder_runner.py` の同期処理のみ） | なし（DB に保存） |
| 推薦結果（楽曲 ID、曲名、アーティスト、スコア、推薦理由） | 一般情報（運転者 ID と紐付けて保存される） | 本サービスの処理結果 | TAN_mimamori（応答）。DB に保存 |
| 検索クエリ文とクエリ埋め込みベクトル | 生体由来データ・運転状況・嗜好から生成した値 | 本サービスの処理結果（LLM・埋め込み API の応答） | Chroma（検索要求のベクトルのみ）。DB に保存 |
| 楽曲の歌詞 | 一般情報 | LRCLIB（`scripts/feature_builder_runner.py`）、DB 構築ツール | 埋め込み API（歌詞の先頭 1,800 文字を含む文。DB 構築ツールはチャンク全文）。DB・Chroma に保存 |
| Spotify のユーザー情報（ユーザー ID、表示名、`/me` の応答全体） | 個人を識別し得る情報 | Spotify `GET /me`（DB 構築ツールのみ。`src/` と `scripts/` は `/me` を呼び出さない） | なし（DB 構築ツールが `music.spotify_users` に保存） |
| Spotify アクセストークン | 認証情報・トークン | Spotify Accounts（認可コードの交換、更新）、設定 `SPOTIFY_TOKEN` | Spotify Web API（`Authorization` ヘッダー）、`GET /v1/spotify/player-token` の応答（呼出し元＝TAN_mimamori 等） |
| Spotify リフレッシュトークン | 認証情報・トークン | Spotify Accounts | Spotify Accounts（更新要求の本文）。API の応答には含めない |
| Spotify の認可コード、OAuth の `state` | 認証情報・トークン | Spotify の認可画面からのリダイレクト（`/v1/spotify/callback` のクエリ） | Spotify Accounts（認可コード）。7.3 のアクセスログに出る |
| Spotify クライアント ID・クライアントシークレット | 認証情報・トークン | 設定 `SPOTIFY_CLIENT_ID`、`SPOTIFY_CLIENT_SECRET` | Spotify Accounts（`Authorization: Basic`）。クライアント ID は認可画面の URL にも含まれる |
| LLM・埋め込み API のキー（`LLM_API_KEY`、`EMBEDDING_API_KEY`、`OPENAI_API_KEY`、`AUDIO_EMBEDDING_API_KEY`） | 認証情報・トークン | 設定 | 各 API（`Authorization: Bearer`）。`LLM_API_KEY`／`EMBEDDING_API_KEY` が空の場合は `OPENAI_API_KEY` を、接続先 URL に関係なく送る |
| DB 接続情報（`DATABASE_URL`） | 認証情報・トークン | 設定 | PostgreSQL |
| 接続元の IP アドレス・ポート | 運用情報 | uvicorn | なし（アクセスログに出力） |

- Spotify のユーザープロフィール（`GET /me`）は API サーバーとスクリプトから呼び出さないため、Spotify アカウントのメールアドレスや氏名を本サービスが取得することはない。ただし `.env.local.example` と `.env.openai.example` の `SPOTIFY_SCOPE` には `user-read-email user-read-private` が含まれ、この値を使うと運転者は当該権限への同意を求められる（コード上の既定値には含まれない）。
- CLAP 埋め込み API へ送るのは目標効果ごとの固定文 2 種のみであり、運転者に関するデータは含まれない。

### 7.2 保存先と保存項目

#### (1) データベース

本サービス（`alembic/` のチェーン）が所有する `public` スキーマのテーブルを次に示す。列定義は第 4.11 節、読み書きするモジュールは第 4.9 節（リポジトリ）と第 4.6 節（楽曲特徴量）を参照する。

| テーブル | 運転者 ID | 保存される主なデータ | 削除・保持期間 |
|---|---|---|---|
| `music_track_catalog` | なし | 楽曲 ID、曲名、アーティスト、アーティスト ID、アルバム、URL、画像 URL、取得元 | 削除処理なし（同じ楽曲 ID は上書き） |
| `music_track_feature` | なし | 楽曲ごとのジャンル・タグ、歌詞本文（`lyrics_text`）と言語、埋め込みベクトル（`embedding_vector_json`）、構築状態・エラー | 削除処理なし（`music_track_catalog` の行が削除された場合は CASCADE で削除されるが、その削除を行うコードはない） |
| `music_user_track_event` | あり | 行動イベント（Spotify の再生履歴・保存曲・プレイリスト追加・上位曲、推薦へのフィードバック）、重み、発生時刻、`metadata_json`（プレイリスト ID・名称、順位、`context_id` 等） | 削除処理なし |
| `music_user_track_score` | あり | 運転者・楽曲ごとの嗜好スコア、正負の件数、最終イベント時刻 | 行動イベントの記録時・Spotify 同期時に、その運転者の行を全件削除して再計算する（`music_user_track_event` から再生成される集計値） |
| `music_spotify_token` | あり | Spotify のアクセストークン、リフレッシュトークン（いずれも平文）、スコープ、有効期限 | 削除処理なし。期限切れの行も残る（再認可・更新時に上書き）。DB 障害時はプロセスのメモリに保持する |
| `music_recommendation_feedback` | あり | フィードバックの明細（ユーザー操作、観測時点、心拍数・ストレス・感情スコアの変化量、再生状態・位置、クライアントの作成時刻） | 削除処理なし（同じ `context_id`・楽曲・観測時点は上書き） |
| `music_track_effect_event` | あり | TAN_mimamori から受信した再生ごとの効果測定結果（Fusion のベースライン・効果窓の平均と件数、カバレッジ率、`oriented_gain`、暫定評価、終了理由、完了率、スキップ位置、`metadata_json`） | 削除処理なし（同じ `play_session_id` は上書き）。効果スコアの集計は直近 `RECOMMENDER_EFFECT_WINDOW_DAYS`（既定 30 日）の行のみを使うが、行は削除しない |
| `music_recommendation_retrieval_snapshot` | あり | 推薦候補ごとの検索構成（順位、取得元、A/B の割当て、歌詞・音声の類似度、融合の重み、スコア、推薦理由、コレクション名） | 削除処理なし（同じ `context_id`・楽曲は上書き）。`RETRIEVAL_SNAPSHOT_ENABLED=false` で記録を止められる |
| `music_recommendation_query_snapshot` | あり | 推薦要求ごとの検索クエリ文（歌詞・音声）とクエリ埋め込みベクトル、埋め込みの構成 | 削除処理なし（同じ `context_id` は上書き）。`RETRIEVAL_SNAPSHOT_ENABLED=false` で記録を止められる |
| `alembic_version_recommender` | なし | 適用済みのリビジョン ID | Alembic が更新する |

- 本サービスのコードが行う DELETE は `music_user_track_score` の再計算のみであり、その他のテーブルには削除や保持期間の仕組みがない。運転者単位でデータを削除する機能もない。
- `music_recommendation_query_snapshot.lyrics_query_text` には検索クエリ文を 3,000 文字まで保存する。LLM による書換えが行われた場合は LLM が生成した情景文、書換えを行わない場合（LLM 無効、API キーなし、失敗時）は 7.3(2) の構造化テキストそのもの（心拍数、ストレス・疲労・感情のスコア、運転状況、嗜好を `key=value` 形式で含む）となる。いずれの場合も、運転者 ID と紐付いた生体由来の値（またはそれを言い換えた文）が保存される。
- 同じデータベースには、DB 構築ツール（`tool/lyric_vdb_builder/`、第 4.15 節）が所有する `music` スキーマ（`tracks`、`songs`、`albums`、`artists`、`lyrics`、`lyrics_chunks`、`embeddings`、`playlists`、`playlist_items`、`saved_tracks`、`spotify_users` ほか）と、そのバージョン管理テーブル `public.alembic_version` がある。`music` スキーマに運転者 ID の列はないが、`spotify_users`（Spotify のユーザー ID、表示名、`/me` の応答全体を `raw_json` に保存）、`playlists`、`playlist_items`、`saved_tracks` は Spotify のユーザー ID を持つ。API サーバー（`src/`）は `music.tracks`・`songs`・`albums` を参照するのみで、`music` スキーマへ書き込まない。`scripts/rebuild_vector_index.py` は `music.embeddings` にベクトル化の状態（失敗時はエラー文字列）を書き込む。
- 旧仕様の `music_item_similarity`、`music_recommendation_model_run`、`music_user_tag_profile` は、2026-08-12 より前に構築された DB にのみ残り得る。`sql/drop_deprecated_tables.sql` を手動で実行して削除する（第 4.11 節）。
- ベクトル DB（Chroma）には楽曲単位の文書（曲名・アーティスト・アルバム、または歌詞チャンク）、メタデータ、埋め込みベクトルを保存する。運転者に関するデータは保存しない（`scripts/feature_builder_runner.py` の索引登録はプレイリスト名から抽出した語を文書に含めるが、運転者 ID は含めない）。

#### (2) ファイル

| ファイル | 作成元 | 内容 | 備考 |
|---|---|---|---|
| `.env`（リポジトリのルート） | 設定エディタ、または手作業 | 全設定値（Spotify のトークン・クライアントシークレット、API キー、DB 接続情報を含む） | 平文。Git の管理対象外（`.gitignore` の `.env`）。API サーバー（pydantic-settings）と CLAP サービス（`load_dotenv`）が読み込む |
| `.env.bak/.env.<日時>[-n]` | 設定エディタ（保存・復元のたびに作成） | 保存前の `.env` 全体の写し。**機密値を平文で含む** | 更新日時の新しい 20 件を保持し、古いものを削除する。ファイルのアクセス権は設定しない。Git の管理対象外（`.env.*`） |
| `.env.bak/settings-audit.log` | 設定エディタ | 変更履歴（JSON Lines：時刻、ファイルの絶対パス、バックアップ名、復元元、変更内容の旧値・新値） | 機密項目は「設定済み」等の表示に置き換えるが、12 文字以上の値は**末尾 4 文字を記録する**。`DATABASE_URL` のパスワードは `***` に置き換える。設定クラスにない項目は、名前が `KEY`、`SECRET`、`TOKEN`、`PASSWORD`、`DSN`、`CREDENTIAL` 等を含む場合のみマスクする。変更者は記録しない |
| `.env.tmp-<プロセス ID>` | 設定エディタ | 書込み途中の `.env` | 置換え（`os.replace`）で消える。書込みに失敗した場合は残る |
| `.chroma/`（`CHROMA_PERSIST_PATH`） | Chroma（`CHROMA_HOST` が空のとき） | ローカルのベクトル DB | Git の管理対象外 |
| `scripts/evaluate_audio_retrieval.py` の `--output`、`--capture` で指定した JSON | 同スクリプト | 比較結果、検索の当たり（`context_id`、楽曲 ID、類似度） | 運転者 ID は含まない |
| `scripts/export_audio_evaluation_samples.py` の `--output` で指定した JSON | 同スクリプト | `context_id`、目標効果、歌詞・音声のクエリ埋め込みベクトル、（指定時）目標効果・楽曲ごとの過去の `oriented_gain` | 運転者 ID は含まないが、クエリ埋め込みは生体由来の状態値等から生成したもの |
| `.env.example` | `scripts/gen_env_example.py` | 全設定項目の既定値と説明（すべてコメント行） | 機密値は含まない |
| Hugging Face のキャッシュ（利用者のホームディレクトリ） | CLAP サービス（transformers） | CLAP モデル | リポジトリ外 |

- ログはファイルに出力しない（7.3）。`scripts/` の他のスクリプトは結果を標準出力に表示するのみである（`feature_builder_runner.py` は運転者 ID を表示する）。
- `.gitignore` は `.local/`（コメント「P1 tag audit output」）を除外しているが、基準コミットにはこのディレクトリへ書き込むコードはない。
- DB 構築ツールはファイルを書き込まない。

#### (3) プロセスのメモリ

| データ | 内容 |
|---|---|
| OAuth の `state`（`application/spotify_oauth.py` の `oauth_state_store`） | `state`（24 バイトの乱数）ごとに運転者 ID と `return_url` を保持する。コールバックで 1 回使うと削除する。有効期限はなく、コールバックに戻らなかった `state` はプロセスの終了まで残る。プロセスの再起動（`--reload` による再起動を含む）で失われ、その前に発行した認可は `invalid OAuth state` となる |
| Spotify トークンの退避（`spotify_token_repository.py` の `_memory_tokens`） | DB への保存に失敗した場合に、運転者ごとのアクセストークン・リフレッシュトークンを保持する。DB の読取りで行がない、または読取りに失敗した場合に参照する。プロセスの終了で失われる |
| 音声クエリの埋め込み（`profile.py`） | 固定文 2 種の CLAP ベクトルを保持する（運転者に関するデータは含まない） |
| 設定値（`get_settings()` の `lru_cache`） | `.env` から読み込んだ全設定（機密値を含む）をプロセスの終了まで保持する。`.env` の変更は再起動で反映される（`recommender_start.bat` は `--reload-include .env` により `.env` の変更で再起動する） |
| DB 接続プール、Chroma クライアント | プロセスの終了まで保持する |
| 推薦結果・LLM の応答 | キャッシュしない（要求ごとに生成し、DB に保存する） |

- DB 構築ツールは Spotify のトークン（アクセストークン、リフレッシュトークン）、OAuth の `state`、PKCE の検証値を、サーバーではなくブラウザのセッション Cookie（Starlette `SessionMiddleware`）に保持する。Cookie は署名されるが暗号化されないため、Cookie を持つ者は内容を読み取れる（7.4）。

### 7.3 ログ出力

API サーバーはログの設定を行わない。uvicorn の既定のログ設定は `uvicorn`、`uvicorn.error`、`uvicorn.access` の各ロガーのみを構成し、ルートロガーは設定しない。このため、既定の起動方法（`recommender_start.bat`、README の `uvicorn` コマンド）では次のとおりとなる。

- uvicorn のアクセスログ（標準出力）と起動・エラーのログ（標準エラー出力）は INFO 以上が出力される。
- 本サービスのロガー（`tan_recommender.*`）と `httpx` のログは、WARNING 以上のみが Python の既定の出力先（標準エラー出力、メッセージ本文のみで時刻・レベルなし）に出る。INFO 以下は出力されない。

ファイルへの出力、ローテーション、マスキングの仕組みはない。保存と保持期間は、プロセスを起動する側で決める必要がある。

#### (1) 出力される項目

| 出力元 | レベル | 出力される主な項目 |
|---|---|---|
| uvicorn のアクセスログ（`uvicorn.access`） | INFO（出力される） | 接続元の IP アドレス・ポート、メソッド、パスとクエリ文字列、ステータス。このため、運転者 ID（`/v1/spotify/player-token?driver_id=…`、`/v1/spotify/status`、`/v1/spotify/login`、`/v1/debug/*?driver_id=…`）、ログイン後の戻り先 URL（`return_url`）、**Spotify の認可コードと `state`**（`/v1/spotify/callback?code=…&state=…`）がログに出る。要求本文（生体由来の状態値等）とヘッダーは出ない |
| uvicorn のエラーログ（`uvicorn.error`） | ERROR（出力される） | 捕捉されなかった例外のトレースバック（例：トークン更新の失敗時の `httpx.HTTPStatusError`。Spotify Accounts の URL を含むが、トークンは含まない） |
| Spotify トークンリポジトリ（`spotify_token_repository.py`） | WARNING（出力される） | DB への保存・読取りの失敗時に、運転者 ID と例外の文字列。SQLAlchemy の例外文字列には SQL とバインドパラメータが含まれる（`hide_parameters` は設定していない）ため、保存の失敗（テーブルがない場合等）では**アクセストークンとリフレッシュトークンがログに出る**（パラメータの表記全体が約 300 文字を超えると中間が省略されるが、先頭と末尾は出力される） |
| リポジトリ（`infrastructure/repositories/`） | WARNING（失敗時のみ。出力される） | 運転者 ID、`context_id`、例外の文字列。上と同じ理由で、SQL 実行時の失敗ではバインドパラメータ（フィードバックの心拍数等の変化量、検索クエリ文、行動イベントの `metadata` 等）が例外の文字列に含まれ得る |
| Spotify クライアント（`spotify_client.py`） | WARNING（出力される）／INFO（出力されない） | WARNING：楽曲情報の取得失敗時の運転者 ID、楽曲 ID、市場、ステータス、トークンの種別、応答本文の先頭 200 文字。INFO：トークンなし・`SPOTIFY_TOKEN` 使用時の運転者 ID と件数 |
| 推薦処理（`profile.py`、`rag_query_builder.py`、`retrieval.py`、`chroma_store.py`、`reranker.py`） | WARNING／ERROR（出力される） | モデル名、例外の型、Chroma のコレクション名と例外の文字列。クエリ文や状態値は出力しない |
| 推薦処理（`orchestrator.py`、`retrieval.py`、`filters.py`） | INFO（出力されない） | 推薦ごとの `context_id`、運転者 ID、`intervention_id`、試行回数、段階別の所要時間。楽曲情報の補完の件数と運転者 ID |
| 効果データの受信（`effect_outcome_recorder.py`） | INFO（出力されない） | `play_session_id`、運転者 ID、楽曲 ID、評価、`unknown_reason`、ベースライン帯、`oriented_gain` |
| httpx（外部への HTTP 要求） | INFO（API サーバーでは出力されない） | メソッド、URL（クエリを含む）、ステータス。`scripts/rebuild_vector_index.py` と DB 構築ツールの `sync_chroma_embeddings.py` を単体で実行した場合は出力される（埋め込み API と Chroma の URL。ヘッダーと本文は出ない） |
| CLAP サービス | INFO（出力される） | uvicorn のアクセスログ（`POST /v1/embeddings` 等）のみ。入力文は出力しない |
| 設定エディタ | ― | ログの設定なし。Gradio が標準出力に起動メッセージを表示する |
| DB 構築ツールのサーバー | INFO（出力される） | uvicorn のアクセスログ。`GET /auth/spotify/callback?code=…&state=…` により認可コードと `state` が出る。プレイリスト ID もパスに含まれる |

- 本サービスのアプリケーションコードは、アクセストークン、API キー、生体由来の状態値をログメッセージとして直接出力しない。上記の例外の文字列（SQLAlchemy のバインドパラメータ）が唯一の経路である。
- 運用者がログ設定（`--log-config` 等）でルートロガーを INFO にした場合は、上記の「出力されない」INFO ログ（運転者 ID、楽曲 ID、効果データの評価値）と httpx の要求 URL（Spotify 楽曲 ID、`market`）も出力される。

#### (2) LLM へ送るプロンプトに含まれる情報

`rag_query_builder.py` は、次の system プロンプトと user プロンプトを LLM（`/chat/completions`）へ送る。

| 区分 | 内容 |
|---|---|
| system プロンプト | `rag_query_prompt.py` の固定文（車内音楽の検索クエリを作る役割、具体的な情景を英語の 1 段落 60〜140 語で書くこと、安全条件を反映すること、項目名をそのまま書かないこと等）。運転者に関する情報は含まない |
| user プロンプト | 「Structured context:」に続けて、次の 20 行の `key=value` 形式のテキストと、「Return one concrete scene paragraph for lyric-semantic retrieval.」<br>`target_effect`、`event_type`、`unsafe_scene`、`avoid_high_arousal`、`autoplay_allowed`、`emotion`、`emotion_score`、`fatigue_score`、`stress_score`、`heart_rate_bpm`、`road_type`、`traffic_density`、`speed_kmh`、`continuous_drive_min`、`weather`、`cabin_mode`、`local_time`、`preferred_genres`、`disliked_genres`、`familiar_artists`（嗜好は各 6 件まで） |

- 運転者 ID、`context_id`、介入文脈（Fusion レベル等）、再生履歴は LLM へ送らない。
- LLM の応答（情景文）は埋め込み API へ送られ、DB の `music_recommendation_query_snapshot.lyrics_query_text` に保存される。LLM が呼び出されない場合は、上記の構造化テキストがそのまま埋め込み API へ送られ、保存される。
- `LLM_BASE_URL` 等が既定値（`https://api.openai.com/v1`）の場合、これらの情報は外部の OpenAI へ送信される。ローカルの Ollama 等を指定した場合（`.env.local.example`）は、ローカルの LLM へ送られる。

### 7.4 認証情報とアクセス制御

| 項目 | 内容 |
|---|---|
| API の認証 | 公開するすべてのエンドポイント（5.1）に、認証・認可の仕組みはない。CORS の設定もない。待受けアドレスは起動コマンドで決まり、`recommender_start.bat` と README の手順は 127.0.0.1:18090 で待ち受ける |
| Spotify の認可方式 | 認可コードフロー（PKCE なし）。クライアントシークレットを `Authorization: Basic` で Spotify Accounts へ送る。`state` は `secrets.token_urlsafe(24)` で生成し、プロセスのメモリで 1 回限り照合する（7.2(3)） |
| ログイン後の戻り先 | `GET /v1/spotify/login` の `return_url` は検証せずに保持し、コールバック後にその URL へ HTTP 302 でリダイレクトする（任意の URL への転送が可能） |
| Spotify トークンの保存 | `music_spotify_token` にアクセストークンとリフレッシュトークンを**平文**で保存する（暗号化・ハッシュ化はしない）。DB 障害時はプロセスのメモリに保持する |
| Spotify トークンの更新 | `GET /v1/spotify/player-token` と `GET /v1/spotify/status` の処理中に、期限の 30 秒前を過ぎていれば更新する。楽曲情報の補完とスクリプトの同期処理は更新せず、期限切れなら `SPOTIFY_TOKEN` を使う |
| `GET /v1/spotify/player-token` の応答 | `available`、`access_token`、`token_type`、`scope`、`expires_in`、`source`（`oauth`／`static_env`／`none`）。リフレッシュトークンは返さない。認証がないため、到達できる者は任意の `driver_id`（省略時 `driver_001`）のアクセストークンを取得できる。運転者のトークンがない場合は設定 `SPOTIFY_TOKEN` をそのまま返す |
| `GET /v1/spotify/status` の応答 | 運転者 ID、認可の有無、スコープ、残り秒数（トークンは返さない） |
| Spotify の権限範囲（scope） | 設定 `SPOTIFY_SCOPE` の既定値は `streaming user-read-playback-state user-modify-playback-state user-read-recently-played user-library-read playlist-read-private playlist-read-collaborative user-top-read`。API サーバーが実際に呼び出すのは楽曲情報の取得（`GET /tracks/{id}`）のみであり、再生の取得・操作は TAN_mimamori 側がこのトークンで行う。`.env.*.example` の値には `user-read-email user-read-private` が追加されている（7.1） |
| debug エンドポイントの露出 | 次の画面・API は認証なしで、無効にする設定もない。<br>①`GET /dashboard`、`GET /db-viewer`（静的 HTML）<br>②`GET /v1/debug/dashboard/summary`（件数、運転者ごとのイベント数・トークンの有無・期限・スコープ、Chroma の接続先・初期化エラー、埋め込み・LLM のモデル名。トークンと API キーは返さない）<br>③`GET /v1/debug/db/tables`、`GET /v1/debug/db/table/{table}`（許可した 6 テーブルの全列を 500 行まで。`music_user_track_event`、`music_user_track_score`、`music_recommendation_feedback`（心拍数等の変化量を含む）はそのまま返し、`music_spotify_token` の `access_token`・`refresh_token` のみ `***redacted***` に置き換える。失敗時は DB の例外文字列を返す）<br>④`GET /v1/debug/chroma/rows`（文書、メタデータ、指定時は埋め込みベクトルの先頭 8 要素、Chroma の接続先・初期化エラー）<br>⑤`GET /v1/debug/effect-outcomes`（運転者ごとの効果データ）<br>⑥`GET /v1/debug/effect-scores`（効果スコアと算出根拠） |
| LLM・埋め込み API のキー | 設定値を `Authorization: Bearer` で送る。`LLM_API_KEY`／`EMBEDDING_API_KEY` が空の場合は `OPENAI_API_KEY` に代替され、`LLM_BASE_URL`／`EMBEDDING_BASE_URL` が OpenAI 以外を指していても送信される。埋め込み API はキーがなくても要求を送る |
| CLAP サービスの認証 | `CLAP_SERVICE_API_KEY`（未設定なら `AUDIO_EMBEDDING_API_KEY`）が設定されている場合のみ、`Authorization: Bearer <キー>` との一致を確認する（不一致は HTTP 401）。未設定なら認証なし。既定で 127.0.0.1:8091 で待ち受ける |
| DB 接続情報 | `DATABASE_URL` で指定する。コード上の既定値（`postgres:****@localhost:5432`）、`.env.local.example`・`.env.openai.example`、`alembic.ini`、DB 構築ツールの既定値と Docker Compose には、ローカル開発用の資格情報が含まれる |
| `.env.example` 類 | 実際の機密値は含まない（トークン・シークレットの欄は空、API キーは `ollama` または `replace-with-…` のプレースホルダー） |
| 設定エディタ | 127.0.0.1 でのみ待ち受ける（既定ポート 7860）。`SETTINGS_UI_PASSWORD` を設定した場合のみログイン（利用者名 `SETTINGS_UI_USER`、既定 `admin`）を求め、未設定なら認証なし。機密項目（`DATABASE_URL`、各 API キー、`SPOTIFY_TOKEN`、`SPOTIFY_CLIENT_SECRET`）の入力欄は常に空で表示し、差分と監査記録ではマスクする（12 文字以上は末尾 4 文字を表示）。`DATABASE_URL` はパスワード部分のみ `***` に置き換えて表示する。事前確認のエラーメッセージ中の機密値も `***` に置き換える |
| DB 構築ツール | すべてのエンドポイントに認証・CSRF 対策がない。待受けアドレスは起動コマンドで決まる（README は 127.0.0.1:8080。`APP_HOST`／`APP_PORT` は読み込まれるが使われない）。Spotify のトークンはセッション Cookie（有効期間 14 日、`HttpOnly`、`SameSite=Lax`、`https_only=False`）に保存し、署名鍵 `SESSION_SECRET` の既定値は `change-me-in-env` である |

### 7.5 データの取扱いに関わる設定

| 設定 | 既定値 | 内容 |
|---|---|---|
| `RETRIEVAL_SNAPSHOT_ENABLED` | true | true の場合、推薦要求ごとに検索クエリ文（生体由来の状態値等を含む）とクエリ埋め込み、推薦候補ごとの検索構成を運転者 ID と紐付けて DB に保存する |
| `LLM_ENABLED`（未設定なら `OPENAI_RAG_QUERY_ENABLED`） | 未設定（`OPENAI_RAG_QUERY_ENABLED` の既定 true） | true の場合、生体由来の状態値・運転状況・嗜好を LLM へ送る（7.3(2)） |
| `LLM_BASE_URL`、`EMBEDDING_BASE_URL`（未設定なら `OPENAI_BASE_URL`） | 未設定（`OPENAI_BASE_URL` の既定 `https://api.openai.com/v1`） | 上記のデータの送信先。ローカルの LLM・埋め込みサーバーを指定すれば外部へは送信されない |
| `AUDIO_RETRIEVAL_ENABLED` | false | true にすると CLAP サービスへ固定文を送る（運転者に関するデータは含まない） |
| `SPOTIFY_TOKEN` | なし | 設定すると、運転者のトークンがない場合に `GET /v1/spotify/player-token` がこの値を誰にでも返す。楽曲情報の補完にも使われる |
| `SPOTIFY_SCOPE`（別名 `SPOTIFY_SCOPES`） | 7.4 のとおり | 運転者に求める Spotify の権限 |
| `SPOTIFY_REDIRECT_URI` | `http://127.0.0.1:18090/v1/spotify/callback` | 認可コードの受取り先 |
| `RECOMMENDER_EFFECT_WINDOW_DAYS` | 30 | 効果スコアの集計に使う期間。期間外の行は削除しない |
| `CHROMA_HOST`、`CHROMA_PERSIST_PATH` | なし、`./.chroma` | ベクトル DB を HTTP 接続にするか、ローカルファイル（`.chroma/`）に置くか |
| `CLAP_SERVICE_API_KEY`（未設定なら `AUDIO_EMBEDDING_API_KEY`） | なし | CLAP サービスの認証キー。未設定なら認証なし |
| `SETTINGS_UI_PASSWORD`、`SETTINGS_UI_USER` | なし、`admin` | 設定エディタのログイン |
| `SESSION_SECRET`（DB 構築ツール） | `change-me-in-env` | Spotify のトークンを保持するセッション Cookie の署名鍵 |

- 運転者単位のデータ削除、保持期間による自動削除、ログのマスキングを有効にする設定はない。

---

## 第 8 章　OSS・サードパーティ利用一覧

本章は、本リポジトリが利用する OSS（Python パッケージ）と外部サービスを一覧化するものである。対象は基準コミット `b3e4b37` 時点の次の 3 つの uv プロジェクトの `pyproject.toml` および `uv.lock` であり、主対象は本体（リポジトリ直下）である。`tool/settings_ui/` と `tool/lyric_vdb_builder/` は本体とは別の `uv.lock` を持つ独立したプロジェクトであるため、8.6・8.7 に別表として掲げる。

| プロジェクト | 定義ファイル | プロジェクト名 | requires-python | 一覧 |
|---|---|---|---|---|
| 本体 | `pyproject.toml`、`uv.lock` | `tan-recommender` | `>=3.11` | 8.1、8.2 |
| 設定エディタ | `tool/settings_ui/pyproject.toml`、`tool/settings_ui/uv.lock` | `tan-settings-ui` | `>=3.11` | 8.6 |
| DB 構築ツール | `tool/lyric_vdb_builder/pyproject.toml`、`tool/lyric_vdb_builder/uv.lock` | `api-test` | `>=3.12` | 8.7 |

TAN_mimamori・TAN_audio_VDBBuilder などの他リポジトリ、ならびに PostgreSQL・Chroma サーバ・Ollama・llama.cpp 等のサーバソフトウェア本体と、LLM・埋め込み・CLAP の各モデルの重みは本章の一覧の対象外である（Python クライアントライブラリ `asyncpg`・`psycopg`・`chromadb` は一覧に含める）。これらのうち本リポジトリから参照されるものは 8.3 (3) と 8.4 に記載する。

ライセンス欄は SPDX ライセンス式で記載する。「根拠」欄は判定に用いた情報源を示し、記号の意味は次のとおりである。

| 記号 | 情報源 |
|:-:|---|
| E | `METADATA` の `License-Expression` 欄（SPDX 式がそのまま記載されているもの） |
| L | `METADATA` の `License` 欄（SPDX 識別子相当の短い記載） |
| C | `METADATA` の `Classifier: License :: ...`（単一の分類子から一意に定まるもの） |
| F | `dist-info` 同梱の LICENSE ファイル本文（メタデータが「BSD」「Apache Software License」等で版や条項数が特定できないもの） |
| — | 判定不能。ライセンス欄に「要確認」と原文を記載 |

メタデータは各プロジェクトの `.venv` から取得した。`.venv` に `uv.lock` と同一版の dist-info がないパッケージのうち、uv のキャッシュ（`%LOCALAPPDATA%\uv\cache\archive-v0`）に同一版の展開済み dist-info があるものはそれを用い、備考に「uv キャッシュ内の同一版 dist-info で判定」と記載した。いずれにもないものは「要確認（メタデータなし）」とした。

「区分」は、各表の起点（8.1 は `[project].dependencies`、8.2 は `[project.optional-dependencies]` の `clap`／`dev`、8.6・8.7 は各プロジェクトの `[project].dependencies` 等）から見た直接依存／間接依存の別である。「導入元」は、当該パッケージを依存グラフ上で最短経路で導入する直接依存を代表 1 つ記載したものであり、複数の直接依存から導入されるパッケージもある。表は名称の英字順である。

### 8.1 実行時依存

`[project].dependencies` に記載された直接依存 10 件と、その推移的依存を合わせた **88 パッケージ**（直接依存 10、間接依存 78）である。件数は `uv export --offline --frozen --no-hashes --no-emit-project`（extras なし）の出力件数 88 と一致する。`sqlalchemy[asyncio]`、`uvicorn[standard]` は extras の依存も含めて数えている。

- `uvloop` は環境マーカーにより Windows には導入されないため、`.venv` にメタデータがなく、ライセンスは「要確認」としている。マーカー付きのパッケージは表に含め、備考欄にマーカーを記載した。
- `huggingface-hub` と `tokenizers` は、`.venv` に導入されている版（1.16.1、0.23.1）が `uv.lock` の版（0.36.2、0.22.2）と一致しない。`uv.lock` の両パッケージは、extras `clap`（`transformers>=4.40,<4.58`）を追加したコミット `bf6815e` で 1.16.1→0.36.2、0.23.1→0.22.2 に変更されており、`.venv` はそれ以前の解決結果のままである。このため両パッケージは uv キャッシュの同一版で判定した。`uv.lock` は extras を含めて 1 パッケージ 1 版に解決されるため、`clap` を使わない実行時環境でも、`uv sync --frozen` 後はこの版が導入される。

**chromadb の位置付けについて**：`chromadb` は直接依存であり、本体での import は `infrastructure/vector_store/chroma_store.py`（関数内での遅延 import。`CHROMA_HOST` 設定時は `chromadb.HttpClient`、未設定時は `chromadb.PersistentClient`）、`scripts/rebuild_vector_index.py`、`scripts/smoke_audio_retrieval.py`、`tests/unit/test_chroma_model_consistency.py` にある。`chromadb` は Chroma サーバと同じパッケージであり、Rust 拡張（`chromadb_rust_bindings`）、`onnxruntime`、`kubernetes`、`opentelemetry-*`、`grpcio` 等を推移的に導入する。下表の備考「chromadb 経由のみ」は、`chromadb` 以外の直接依存からは到達しないパッケージであり、`chromadb` 自身を除いて 57 件ある。なお、本体はコレクションへの追加・検索で常に埋め込みベクトルを明示的に渡しており（`embeddings=`／`query_embeddings=`）、`chromadb` 既定の埋め込み関数（ONNX モデル）は使用しない。また、導入済みの `chromadb` 1.5.9 の製品テレメトリ実装（`chromadb/telemetry/product/posthog.py`）は送信処理を持たない（`capture` が空実装）。

| No. | 名称 | バージョン（uv.lock） | ライセンス | 根拠 | 区分 | 導入元 | 備考 |
|---:|---|---|---|:-:|---|---|---|
| 1 | `aiohappyeyeballs` | 2.6.2 | PSF-2.0 | L | 間接依存 | chromadb | chromadb 経由のみ |
| 2 | `aiohttp` | 3.14.0 | Apache-2.0 AND MIT | L | 間接依存 | chromadb | chromadb 経由のみ |
| 3 | `aiosignal` | 1.4.0 | Apache-2.0 | L | 間接依存 | chromadb | chromadb 経由のみ |
| 4 | `alembic` | 1.18.4 | MIT | E | 直接依存 | （直接） | — |
| 5 | `annotated-doc` | 0.0.4 | MIT | E | 間接依存 | fastapi | — |
| 6 | `annotated-types` | 0.7.0 | MIT | C | 間接依存 | pydantic | — |
| 7 | `anyio` | 4.13.0 | MIT | E | 間接依存 | httpx | — |
| 8 | `asyncpg` | 0.31.0 | Apache-2.0 | E | 直接依存 | （直接） | — |
| 9 | `attrs` | 26.1.0 | MIT | E | 間接依存 | chromadb | chromadb 経由のみ |
| 10 | `bcrypt` | 5.0.0 | Apache-2.0 | L | 間接依存 | chromadb | chromadb 経由のみ |
| 11 | `build` | 1.5.0 | MIT | E | 間接依存 | chromadb | chromadb 経由のみ |
| 12 | `certifi` | 2026.5.20 | MPL-2.0 | L | 間接依存 | httpx | — |
| 13 | `charset-normalizer` | 3.4.7 | MIT | L | 間接依存 | chromadb | chromadb 経由のみ |
| 14 | `chromadb` | 1.5.9 | Apache-2.0 | F | 直接依存 | （直接） | メタデータは「分類子 Apache Software License」のみ。LICENSE 本文で版を判定 |
| 15 | `click` | 8.4.1 | BSD-3-Clause | E | 間接依存 | uvicorn | — |
| 16 | `colorama` | 0.4.6 | BSD-3-Clause | F | 間接依存 | uvicorn | マーカー `os_name == 'nt' or sys_platform == 'win32'`。メタデータは「分類子 BSD License」のみ。LICENSE 本文で条項数を判定 |
| 17 | `durationpy` | 0.10 | MIT | L | 間接依存 | chromadb | chromadb 経由のみ |
| 18 | `fastapi` | 0.136.3 | MIT | E | 直接依存 | （直接） | — |
| 19 | `filelock` | 3.29.1 | MIT | E | 間接依存 | chromadb | chromadb 経由のみ |
| 20 | `flatbuffers` | 25.12.19 | Apache-2.0 | L | 間接依存 | chromadb | chromadb 経由のみ。dist-info に LICENSE ファイル同梱なし |
| 21 | `frozenlist` | 1.8.0 | Apache-2.0 | L | 間接依存 | chromadb | chromadb 経由のみ |
| 22 | `fsspec` | 2026.4.0 | BSD-3-Clause | E | 間接依存 | chromadb | chromadb 経由のみ |
| 23 | `googleapis-common-protos` | 1.75.0 | Apache-2.0 | L | 間接依存 | chromadb | chromadb 経由のみ |
| 24 | `greenlet` | 3.5.1 | MIT AND PSF-2.0 | E | 間接依存 | sqlalchemy | — |
| 25 | `grpcio` | 1.81.0 | Apache-2.0 | E | 間接依存 | chromadb | chromadb 経由のみ |
| 26 | `h11` | 0.16.0 | MIT | L | 間接依存 | uvicorn | — |
| 27 | `hf-xet` | 1.5.0 | Apache-2.0 | E | 間接依存 | chromadb | chromadb 経由のみ。マーカー `platform_machine == 'aarch64' or platform_machine == 'amd64' or platform_machine == 'arm64' or platform_machine == 'x86_64'` |
| 28 | `httpcore` | 1.0.9 | BSD-3-Clause | E | 間接依存 | httpx | — |
| 29 | `httptools` | 0.8.0 | MIT | E | 間接依存 | uvicorn | — |
| 30 | `httpx` | 0.28.1 | BSD-3-Clause | L | 直接依存 | （直接） | — |
| 31 | `huggingface-hub` | 0.36.2 | Apache-2.0 | F | 間接依存 | chromadb | chromadb 経由のみ。.venv には別版 1.16.1 が導入（uv.lock と不一致）。uv キャッシュ内の同一版 dist-info で判定。メタデータは「Apache」のみ。LICENSE 本文で版を判定 |
| 32 | `idna` | 3.18 | BSD-3-Clause | E | 間接依存 | httpx | — |
| 33 | `importlib-resources` | 7.1.0 | Apache-2.0 | E | 間接依存 | chromadb | chromadb 経由のみ |
| 34 | `jsonschema` | 4.26.0 | MIT | E | 間接依存 | chromadb | chromadb 経由のみ |
| 35 | `jsonschema-specifications` | 2025.9.1 | MIT | E | 間接依存 | chromadb | chromadb 経由のみ |
| 36 | `kubernetes` | 36.0.2 | Apache-2.0 | L | 間接依存 | chromadb | chromadb 経由のみ |
| 37 | `mako` | 1.3.12 | MIT | L | 間接依存 | alembic | — |
| 38 | `markdown-it-py` | 4.2.0 | MIT | C | 間接依存 | chromadb | chromadb 経由のみ |
| 39 | `markupsafe` | 3.0.3 | BSD-3-Clause | E | 間接依存 | alembic | — |
| 40 | `mdurl` | 0.1.2 | MIT | C | 間接依存 | chromadb | chromadb 経由のみ |
| 41 | `mmh3` | 5.2.1 | MIT | F | 間接依存 | chromadb | chromadb 経由のみ。License 欄にライセンス全文（MIT License）が記載されており、LICENSE 本文で確認 |
| 42 | `multidict` | 6.7.1 | Apache-2.0 | L | 間接依存 | chromadb | chromadb 経由のみ |
| 43 | `numpy` | 2.4.6 | BSD-3-Clause AND 0BSD AND MIT AND Zlib AND CC0-1.0 | E | 間接依存 | chromadb | chromadb 経由のみ |
| 44 | `oauthlib` | 3.3.1 | BSD-3-Clause | L | 間接依存 | chromadb | chromadb 経由のみ |
| 45 | `onnxruntime` | 1.26.0 | MIT | L | 間接依存 | chromadb | chromadb 経由のみ。dist-info に LICENSE ファイル同梱なし |
| 46 | `opentelemetry-api` | 1.42.1 | Apache-2.0 | E | 間接依存 | chromadb | chromadb 経由のみ |
| 47 | `opentelemetry-exporter-otlp-proto-common` | 1.42.1 | Apache-2.0 | E | 間接依存 | chromadb | chromadb 経由のみ |
| 48 | `opentelemetry-exporter-otlp-proto-grpc` | 1.42.1 | Apache-2.0 | E | 間接依存 | chromadb | chromadb 経由のみ |
| 49 | `opentelemetry-proto` | 1.42.1 | Apache-2.0 | E | 間接依存 | chromadb | chromadb 経由のみ |
| 50 | `opentelemetry-sdk` | 1.42.1 | Apache-2.0 | E | 間接依存 | chromadb | chromadb 経由のみ |
| 51 | `opentelemetry-semantic-conventions` | 0.63b1 | Apache-2.0 | E | 間接依存 | chromadb | chromadb 経由のみ |
| 52 | `orjson` | 3.11.9 | MPL-2.0 AND (Apache-2.0 OR MIT) | E | 間接依存 | chromadb | chromadb 経由のみ |
| 53 | `overrides` | 7.7.0 | Apache-2.0 | L | 間接依存 | chromadb | chromadb 経由のみ |
| 54 | `packaging` | 26.2 | Apache-2.0 OR BSD-2-Clause | E | 間接依存 | chromadb | chromadb 経由のみ |
| 55 | `propcache` | 0.5.2 | Apache-2.0 | L | 間接依存 | chromadb | chromadb 経由のみ |
| 56 | `protobuf` | 6.33.6 | BSD-3-Clause | L | 間接依存 | chromadb | chromadb 経由のみ |
| 57 | `pybase64` | 1.4.3 | BSD-2-Clause | L | 間接依存 | chromadb | chromadb 経由のみ |
| 58 | `pydantic` | 2.13.4 | MIT | E | 直接依存 | （直接） | — |
| 59 | `pydantic-core` | 2.46.4 | MIT | E | 間接依存 | pydantic | — |
| 60 | `pydantic-settings` | 2.14.1 | MIT | E | 直接依存 | （直接） | — |
| 61 | `pygments` | 2.20.0 | BSD-2-Clause | E | 間接依存 | chromadb | chromadb 経由のみ |
| 62 | `pypika` | 0.51.1 | Apache-2.0 | L | 間接依存 | chromadb | chromadb 経由のみ |
| 63 | `pyproject-hooks` | 1.2.0 | MIT | C | 間接依存 | chromadb | chromadb 経由のみ |
| 64 | `python-dateutil` | 2.9.0.post0 | 要確認（Dual License） | — | 間接依存 | chromadb | chromadb 経由のみ。License 欄は「Dual License」、分類子は BSD と Apache の併記。LICENSE 本文は 2017 年 12 月以降の寄与を Apache-2.0／BSD-3-Clause の二重ライセンス、それ以前を BSD-3-Clause と記載 |
| 65 | `python-dotenv` | 1.2.2 | BSD-3-Clause | L | 直接依存 | （直接） | — |
| 66 | `pyyaml` | 6.0.3 | MIT | L | 間接依存 | chromadb | — |
| 67 | `referencing` | 0.37.0 | MIT | E | 間接依存 | chromadb | chromadb 経由のみ |
| 68 | `requests` | 2.34.2 | Apache-2.0 | L | 間接依存 | chromadb | chromadb 経由のみ |
| 69 | `requests-oauthlib` | 2.0.0 | ISC | L | 間接依存 | chromadb | chromadb 経由のみ。分類子は BSD License。License 欄と LICENSE 本文は ISC |
| 70 | `rich` | 15.0.0 | MIT | L | 間接依存 | chromadb | chromadb 経由のみ |
| 71 | `rpds-py` | 2026.5.1 | MIT | E | 間接依存 | chromadb | chromadb 経由のみ |
| 72 | `shellingham` | 1.5.4 | ISC | L | 間接依存 | chromadb | chromadb 経由のみ |
| 73 | `six` | 1.17.0 | MIT | L | 間接依存 | chromadb | chromadb 経由のみ |
| 74 | `sqlalchemy` | 2.0.50 | MIT | L | 直接依存 | （直接） | — |
| 75 | `starlette` | 1.2.1 | BSD-3-Clause | E | 間接依存 | fastapi | — |
| 76 | `tenacity` | 9.1.4 | Apache-2.0 | L | 間接依存 | chromadb | chromadb 経由のみ |
| 77 | `tokenizers` | 0.22.2 | 要確認（分類子 Apache Software License） | — | 間接依存 | chromadb | chromadb 経由のみ。.venv には別版 0.23.1 が導入（uv.lock と不一致）。uv キャッシュ内の同一版 dist-info で判定。分類子は Apache Software License のみで版の記載がなく、dist-info に LICENSE ファイル同梱なし |
| 78 | `tqdm` | 4.68.1 | MPL-2.0 AND MIT | L | 間接依存 | chromadb | chromadb 経由のみ |
| 79 | `typer` | 0.26.7 | MIT | E | 間接依存 | chromadb | chromadb 経由のみ |
| 80 | `typing-extensions` | 4.15.0 | PSF-2.0 | E | 間接依存 | alembic | — |
| 81 | `typing-inspection` | 0.4.2 | MIT | E | 間接依存 | fastapi | — |
| 82 | `urllib3` | 2.7.0 | MIT | E | 間接依存 | chromadb | chromadb 経由のみ |
| 83 | `uvicorn` | 0.49.0 | BSD-3-Clause | E | 直接依存 | （直接） | — |
| 84 | `uvloop` | 0.22.1 | 要確認（メタデータなし） | — | 間接依存 | uvicorn | マーカー `platform_python_implementation != 'PyPy' and sys_platform != 'cygwin' and sys_platform != 'win32'`。当環境（Windows／Python 3.12）ではマーカー不一致のため .venv 未導入 |
| 85 | `watchfiles` | 1.2.0 | MIT | L | 間接依存 | uvicorn | — |
| 86 | `websocket-client` | 1.9.0 | Apache-2.0 | L | 間接依存 | chromadb | chromadb 経由のみ |
| 87 | `websockets` | 16.0 | BSD-3-Clause | E | 間接依存 | uvicorn | — |
| 88 | `yarl` | 1.24.2 | Apache-2.0 | L | 間接依存 | chromadb | chromadb 経由のみ |

### 8.2 extras 専用の依存

extras `clap`（`torch`、`transformers`、`numpy`）または `dev`（`pytest`、`pytest-asyncio`、`ruff`）からのみ到達し、8.1 に含まれないパッケージである。**34 パッケージ**（直接依存 5、間接依存 29）で、`clap` 由来 29、`dev` 由来 5 である（両 extras に共通するものはない）。

- `clap` extra の推移的閉包は 46 パッケージであり、うち 17 パッケージ（`numpy`、`huggingface-hub`、`tokenizers`、`tqdm`、`requests` 等）は 8.1 と重複するため本表から除いた。`numpy` は `clap` の直接依存であるが、`chromadb` 経由で 8.1 に含まれる。
- `dev` extra の推移的閉包は 9 パッケージであり、うち 4 パッケージ（`colorama`、`packaging`、`pygments`、`typing-extensions`）は 8.1 と重複するため本表から除いた。
- 件数は `uv export --offline --frozen --no-hashes --no-emit-project` に `--extra clap` を付けた出力 117 件、`--extra dev` を付けた出力 93 件から、それぞれ 8.1 の 88 件を差し引いた値（29、5）と一致する。`--all-extras` では 122 件である。
- `clap` extra は CLAP テキスト埋め込みサービス（`clap_start.bat` が `uv run --extra clap python scripts\serve_clap_embeddings.py` を実行）でのみ使用される。`torch`・`transformers` の import は `clap_service/encoder.py` の関数内に限られる。
- 当環境の本体 `.venv` には `clap` extra が導入されていない（`dev` は導入済み）。`clap` 由来 29 件のうち 19 件（`cuda-*`、`nvidia-*`、`triton`）は `sys_platform == 'linux'` を含むマーカー付きで、Windows には導入されない。残る 10 件のうち 6 件は uv キャッシュの同一版で判定し、4 件（`torch`、`transformers`、`regex`、`networkx` 3.7）はメタデータを入手できなかった。

| No. | 名称 | バージョン（uv.lock） | ライセンス | 根拠 | 区分 | 導入元 | 備考 |
|---:|---|---|---|:-:|---|---|---|
| 1 | `cuda-bindings` | 13.4.3 | 要確認（メタデータなし） | — | 間接依存 | torch | clap 由来。マーカー `python_full_version < '3.15' and sys_platform == 'linux'`。当環境（Windows／Python 3.12）ではマーカー不一致のため .venv 未導入 |
| 2 | `cuda-pathfinder` | 1.8.3 | 要確認（メタデータなし） | — | 間接依存 | torch | clap 由来。マーカー `python_full_version < '3.15' and sys_platform == 'linux'`。当環境（Windows／Python 3.12）ではマーカー不一致のため .venv 未導入 |
| 3 | `cuda-toolkit` | 13.0.3.0 | 要確認（メタデータなし） | — | 間接依存 | torch | clap 由来。マーカー `sys_platform == 'linux'`。当環境（Windows／Python 3.12）ではマーカー不一致のため .venv 未導入 |
| 4 | `iniconfig` | 2.3.0 | MIT | E | 間接依存 | pytest | dev 由来 |
| 5 | `jinja2` | 3.1.6 | BSD-3-Clause | F | 間接依存 | torch | clap 由来。.venv 未導入（extras 未同期）。uv キャッシュ内の同一版 dist-info で判定。メタデータは「分類子 BSD License」のみ。LICENSE 本文で条項数を判定 |
| 6 | `mpmath` | 1.3.0 | BSD-3-Clause | F | 間接依存 | torch | clap 由来。.venv 未導入（extras 未同期）。uv キャッシュ内の同一版 dist-info で判定。メタデータは「BSD」のみ。LICENSE 本文で条項数を判定 |
| 7 | `networkx` | 3.6.1 | BSD-3-Clause | E | 間接依存 | torch | clap 由来。マーカー `python_full_version < '3.12'`。.venv 未導入（マーカー不一致）。uv キャッシュ内の同一版 dist-info で判定 |
| 8 | `networkx` | 3.7 | 要確認（メタデータなし） | — | 間接依存 | torch | clap 由来。マーカー `python_full_version >= '3.12'`。当環境（Windows／Python 3.12）ではマーカー不一致のため .venv 未導入 |
| 9 | `nvidia-cublas` | 13.1.1.3 | 要確認（メタデータなし） | — | 間接依存 | torch | clap 由来。マーカー `sys_platform == 'linux'`。当環境（Windows／Python 3.12）ではマーカー不一致のため .venv 未導入 |
| 10 | `nvidia-cuda-cupti` | 13.0.85 | 要確認（メタデータなし） | — | 間接依存 | torch | clap 由来。マーカー `(platform_machine == 'aarch64' and sys_platform == 'linux') or (platform_machine == 'x86_64' and sys_platform == 'linux')`。当環境（Windows／Python 3.12）ではマーカー不一致のため .venv 未導入 |
| 11 | `nvidia-cuda-nvrtc` | 13.0.88 | 要確認（メタデータなし） | — | 間接依存 | torch | clap 由来。マーカー `sys_platform == 'linux'`。当環境（Windows／Python 3.12）ではマーカー不一致のため .venv 未導入 |
| 12 | `nvidia-cuda-runtime` | 13.0.96 | 要確認（メタデータなし） | — | 間接依存 | torch | clap 由来。マーカー `(platform_machine == 'aarch64' and sys_platform == 'linux') or (platform_machine == 'x86_64' and sys_platform == 'linux')`。当環境（Windows／Python 3.12）ではマーカー不一致のため .venv 未導入 |
| 13 | `nvidia-cudnn-cu13` | 9.24.0.43 | 要確認（メタデータなし） | — | 間接依存 | torch | clap 由来。マーカー `sys_platform == 'linux'`。当環境（Windows／Python 3.12）ではマーカー不一致のため .venv 未導入 |
| 14 | `nvidia-cufft` | 12.0.0.61 | 要確認（メタデータなし） | — | 間接依存 | torch | clap 由来。マーカー `(platform_machine == 'aarch64' and sys_platform == 'linux') or (platform_machine == 'x86_64' and sys_platform == 'linux')`。当環境（Windows／Python 3.12）ではマーカー不一致のため .venv 未導入 |
| 15 | `nvidia-cufile` | 1.15.1.6 | 要確認（メタデータなし） | — | 間接依存 | torch | clap 由来。マーカー `(platform_machine == 'aarch64' and sys_platform == 'linux') or (platform_machine == 'x86_64' and sys_platform == 'linux')`。当環境（Windows／Python 3.12）ではマーカー不一致のため .venv 未導入 |
| 16 | `nvidia-curand` | 10.4.0.35 | 要確認（メタデータなし） | — | 間接依存 | torch | clap 由来。マーカー `(platform_machine == 'aarch64' and sys_platform == 'linux') or (platform_machine == 'x86_64' and sys_platform == 'linux')`。当環境（Windows／Python 3.12）ではマーカー不一致のため .venv 未導入 |
| 17 | `nvidia-cusolver` | 12.0.4.66 | 要確認（メタデータなし） | — | 間接依存 | torch | clap 由来。マーカー `(platform_machine == 'aarch64' and sys_platform == 'linux') or (platform_machine == 'x86_64' and sys_platform == 'linux')`。当環境（Windows／Python 3.12）ではマーカー不一致のため .venv 未導入 |
| 18 | `nvidia-cusparse` | 12.6.3.3 | 要確認（メタデータなし） | — | 間接依存 | torch | clap 由来。マーカー `(platform_machine == 'aarch64' and sys_platform == 'linux') or (platform_machine == 'x86_64' and sys_platform == 'linux')`。当環境（Windows／Python 3.12）ではマーカー不一致のため .venv 未導入 |
| 19 | `nvidia-cusparselt-cu13` | 0.8.1 | 要確認（メタデータなし） | — | 間接依存 | torch | clap 由来。マーカー `sys_platform == 'linux'`。当環境（Windows／Python 3.12）ではマーカー不一致のため .venv 未導入 |
| 20 | `nvidia-nccl-cu13` | 2.30.7 | 要確認（メタデータなし） | — | 間接依存 | torch | clap 由来。マーカー `sys_platform == 'linux'`。当環境（Windows／Python 3.12）ではマーカー不一致のため .venv 未導入 |
| 21 | `nvidia-nvjitlink` | 13.4.92 | 要確認（メタデータなし） | — | 間接依存 | torch | clap 由来。マーカー `(platform_machine == 'aarch64' and sys_platform == 'linux') or (platform_machine == 'x86_64' and sys_platform == 'linux')`。当環境（Windows／Python 3.12）ではマーカー不一致のため .venv 未導入 |
| 22 | `nvidia-nvshmem-cu13` | 3.4.5 | 要確認（メタデータなし） | — | 間接依存 | torch | clap 由来。マーカー `sys_platform == 'linux'`。当環境（Windows／Python 3.12）ではマーカー不一致のため .venv 未導入 |
| 23 | `nvidia-nvtx` | 13.0.85 | 要確認（メタデータなし） | — | 間接依存 | torch | clap 由来。マーカー `(platform_machine == 'aarch64' and sys_platform == 'linux') or (platform_machine == 'x86_64' and sys_platform == 'linux')`。当環境（Windows／Python 3.12）ではマーカー不一致のため .venv 未導入 |
| 24 | `pluggy` | 1.6.0 | MIT | L | 間接依存 | pytest | dev 由来 |
| 25 | `pytest` | 9.1.1 | MIT | E | 直接依存 | （直接） | dev 由来 |
| 26 | `pytest-asyncio` | 1.4.0 | Apache-2.0 | E | 直接依存 | （直接） | dev 由来 |
| 27 | `regex` | 2026.9.29 | 要確認（メタデータなし） | — | 間接依存 | transformers | clap 由来。.venv 未導入（当環境は extras 未同期）。uv キャッシュにも同一版なし |
| 28 | `ruff` | 0.15.19 | MIT | E | 直接依存 | （直接） | dev 由来 |
| 29 | `safetensors` | 0.8.0 | Apache-2.0 | F | 間接依存 | transformers | clap 由来。.venv 未導入（extras 未同期）。uv キャッシュ内の同一版 dist-info で判定。メタデータは「分類子 Apache Software License」のみ。LICENSE 本文で版を判定 |
| 30 | `setuptools` | 84.0.0 | MIT | E | 間接依存 | torch | clap 由来。.venv 未導入（extras 未同期）。uv キャッシュ内の同一版 dist-info で判定 |
| 31 | `sympy` | 1.14.0 | BSD-3-Clause | F | 間接依存 | torch | clap 由来。.venv 未導入（extras 未同期）。uv キャッシュ内の同一版 dist-info で判定。LICENSE 本文は BSD-3-Clause。latex2sympy 由来ファイルの MIT 条項等も併記 |
| 32 | `torch` | 2.14.1 | 要確認（メタデータなし） | — | 直接依存 | （直接） | clap 由来。.venv 未導入（当環境は extras 未同期）。uv キャッシュにも同一版なし |
| 33 | `transformers` | 4.57.6 | 要確認（メタデータなし） | — | 直接依存 | （直接） | clap 由来。.venv 未導入（当環境は extras 未同期）。uv キャッシュにも同一版なし |
| 34 | `triton` | 3.8.0 | 要確認（メタデータなし） | — | 間接依存 | torch | clap 由来。マーカー `python_full_version < '3.15' and sys_platform == 'linux'`。当環境（Windows／Python 3.12）ではマーカー不一致のため .venv 未導入 |

### 8.3 ライセンス種別の集計

8.1・8.2 と、8.6・8.7 のパッケージをライセンス式ごとに集計した結果を次に示す。複数ライセンスの組合せ（`AND`／`OR`）は、式全体を 1 区分として数えている。8.6・8.7 は本体と多くのパッケージを共有する（版は各 `uv.lock` で異なり得る）ため、プロジェクト間の合計は示さない。8.6 列は extras `dev` を含む 109 件である。

| ライセンス（SPDX 式） | 実行時依存（8.1） | extras 専用（8.2） | 本体計 | 設定エディタ（8.6） | DB 構築ツール（8.7） |
|---|---:|---:|---:|---:|---:|
| MIT | 33 | 5 | 38 | 41 | 34 |
| Apache-2.0 | 26 | 2 | 28 | 31 | 28 |
| BSD-3-Clause | 13 | 4 | 17 | 15 | 14 |
| BSD-2-Clause | 2 | 0 | 2 | 3 | 2 |
| PSF-2.0 | 2 | 0 | 2 | 3 | 2 |
| ISC | 2 | 0 | 2 | 2 | 2 |
| BSD-3-Clause AND 0BSD AND MIT AND Zlib AND CC0-1.0 | 1 | 0 | 1 | 2 | 1 |
| Apache-2.0 AND MIT | 1 | 0 | 1 | 1 | 1 |
| Apache-2.0 OR BSD-2-Clause | 1 | 0 | 1 | 1 | 1 |
| MIT AND PSF-2.0 | 1 | 0 | 1 | 1 | 1 |
| MPL-2.0 | 1 | 0 | 1 | 1 | 1 |
| MPL-2.0 AND (Apache-2.0 OR MIT) | 1 | 0 | 1 | 1 | 1 |
| MPL-2.0 AND MIT | 1 | 0 | 1 | 1 | 1 |
| MIT-CMU | 0 | 0 | 0 | 1 | 0 |
| MIT OR Apache-2.0 | 0 | 0 | 0 | 0 | 1 |
| LGPL-3.0-only | 0 | 0 | 0 | 0 | 2 |
| 要確認 | 3 | 23 | 26 | 5 | 3 |
| **合計** | **88** | **34** | **122** | **109** | **95** |

#### (1) コピーレフト型ライセンスを含むパッケージ

パッケージ自体のライセンス（各表のライセンス欄）に GPL／LGPL／AGPL／MPL／EPL を含むものを抽出した結果、該当は次のとおりである。本体（8.1・8.2）で該当するのは MPL-2.0（ファイル単位の弱いコピーレフト）を含む 3 件のみであり、GPL／LGPL／AGPL／EPL をパッケージ自体のライセンスとするものは、メタデータを確認できたパッケージには存在しなかった。LGPL を含むのは `tool/lyric_vdb_builder/` の `psycopg` 系 2 件である。

| パッケージ | バージョン | ライセンス式 | 位置付け | 備考 |
|---|---|---|---|---|
| `certifi` | 2026.5.20（8.6 は 2026.7.22） | MPL-2.0 | 本体実行時（httpx 経由。chromadb を除いても残る）、8.6、8.7 | パッケージ全体が MPL-2.0（Mozilla 由来の CA 証明書バンドル）。 |
| `orjson` | 3.11.9（8.6 は 3.12.0） | MPL-2.0 AND (Apache-2.0 OR MIT) | 本体実行時（chromadb 経由のみ）、8.6、8.7 | ライセンス式上、MPL-2.0 が適用される部分と、Apache-2.0 または MIT を選択できる部分を含む。 |
| `tqdm` | 4.68.1（8.6 は 4.70.1、8.7 は 4.67.3） | MPL-2.0 AND MIT | 本体実行時（chromadb 経由。`clap` では transformers 経由でも導入）、8.6、8.7 | ライセンス式上、MPL-2.0 が適用される部分と MIT が適用される部分を含む。 |
| `psycopg` | 3.3.4 | LGPL-3.0-only | 8.7 のみ（直接依存 `psycopg[binary]`） | `tool/lyric_vdb_builder/backend/app/db_store.py`、`backend/scripts/build_lyrics_chunks.py`、`backend/scripts/sync_chroma_embeddings.py` が import する。本体は PostgreSQL 接続に `asyncpg`（Apache-2.0）を使用し、`psycopg` を使用しない。 |
| `psycopg-binary` | 3.3.4 | LGPL-3.0-only | 8.7 のみ（psycopg の `binary` extra。マーカー `implementation_name != 'pypy'`） | Windows 向け wheel は `psycopg_binary.libs/` に `libpq`、`libssl`、`libcrypto` の DLL を同梱するが、`dist-info` には LGPL-3.0 の条文のみがあり、同梱 DLL のライセンス文は含まれない。 |

MPL-2.0 では一般に、対象ファイルを頒布する場合に当該ファイルのソースコード形式の入手方法を受領者に知らせること、MPL-2.0 の条文（またはその所在）を示すこと、対象ファイルを改変した場合は改変後の当該ファイルを MPL-2.0 で提供すること、が求められるとされる。義務の範囲はファイル単位である。LGPL-3.0 では一般に、ライブラリを改変した場合の改変版の提供、利用者がライブラリを差し替えられる形での結合、条文の添付等が求められるとされる。`tool/lyric_vdb_builder/` は開発・データ構築用のツールであるが、これを納品物に含めるか否か、および本システムにおける具体的な扱い（頒布形態に該当するか否かを含む）は、法務・知財部門の確認により決定するものとする。

`torch`・`transformers`（8.2、`clap` extra）は、当環境で同一版のメタデータを入手できず、コピーレフト型ライセンスを含むか否かを確認できていない（8.3 (2)）。

一方、バイナリ配布物（wheel）に同梱された第三者コンポーネントのライセンス文書および SBOM（`dist-info/sboms/*.json`）には、次のとおり GPL 系・MPL のライセンスの記載がある。いずれも例外条項付き、他のライセンスとの選択制、または任意機能として記載されているが、同梱範囲と適用条件は 8.3 (2) と同様に要確認とする。

| パッケージ | 該当プロジェクト | 記載箇所 | 記載内容 |
|---|---|---|---|
| `numpy` 2.4.6／2.5.3 | 本体、8.6、8.7 | `dist-info/licenses/LICENSE.txt` | Windows 向けバイナリに同梱される `numpy.libs/libscipy_openblas*.dll` に GCC runtime library を含み、そのライセンスを `GPL-3.0-or-later WITH GCC-exception-3.1`（GCC ランタイムライブラリ例外付き）と記載 |
| `chromadb` 1.5.9 | 本体、8.6、8.7 | `dist-info/sboms/chromadb_rust_bindings.cyclonedx.json` | 構成要素 771 件のうち、`colored` 3.1.1 と `option-ext` 0.2.0 を `MPL-2.0`、`htmlescape` 0.3.1 を `Apache-2.0 OR MIT OR MPL-2.0`（選択制）と記載 |
| `hf-xet` 1.5.0／1.6.0 | 本体、8.6、8.7 | `dist-info/sboms/hf_xet.cyclonedx.json` | `colored` 3.1.1 と `option-ext` 0.2.0 を `MPL-2.0` と記載 |
| `grpcio` 1.81.0／1.84.0／1.80.0 | 本体、8.6、8.7 | `dist-info/licenses/LICENSE` | Apache-2.0 本文に続き、BSD-3-Clause 部分と、`./etc/roots.pem`（CA 証明書）に適用される MPL-2.0 部分を収録 |
| `pydantic-core` 2.46.4／2.46.5 | 本体、8.6、8.7 | `dist-info/sboms/pydantic-core.cyclonedx.json` | 構成要素 `r-efi` 5.2.0 のライセンスを `MIT OR Apache-2.0 OR LGPL-2.1-or-later`（選択制）と記載 |
| `jiter` 0.15.0 | 8.7 | `dist-info/sboms/jiter-python.cyclonedx.json` | 構成要素 `r-efi` 5.3.0 のライセンスを `MIT OR Apache-2.0 OR LGPL-2.1-or-later`（選択制）と記載 |
| `ruff` 0.15.19 | 本体（8.2、`dev`） | `dist-info/sboms/ruff.cyclonedx.json` | `colored` 3.1.1、`option-ext` 0.2.0、`version-ranges` 0.1.1 を `MPL-2.0` と記載 |
| `pillow` 12.3.0 | 8.6 | `dist-info/licenses/LICENSE`、`dist-info/sboms/pillow-12.3.0.cdx.json` | LICENSE に同梱ライブラリのライセンス文として FreeType（FreeType License と GPL-2.0 の選択制）等を収録。SBOM は `libimagequant` 4.4.1 を `GPL-3.0-or-later`、`FriBiDi` 1.0.16 を `LGPL-2.1-or-later` と記載し、いずれも `scope: optional`（任意機能）。導入済み wheel で `PIL.features.check()` を実行した結果、`libimagequant`・`fribidi`・`raqm` は無効（False）であった |

#### (2) 要確認パッケージ

ライセンスを自動判定できなかった、またはメタデータと同梱 LICENSE 本文に不一致があったパッケージは次のとおりである。納品前に上流の配布物（PyPI の配布ファイルおよびリポジトリの LICENSE）で確認する必要がある。「参考」として記載した別版の情報は、uv キャッシュに残っていた `uv.lock` と異なる版のメタデータであり、`uv.lock` の版のライセンスを示すものではない。

| パッケージ | バージョン | 該当 | メタデータ上の記載（原文） | 確認が必要な理由 |
|---|---|---|---|---|
| `python-dateutil` | 2.9.0.post0 | 8.1、8.6、8.7 | Dual License | License 欄は「Dual License」、分類子は BSD と Apache の併記。LICENSE 本文は 2017 年 12 月以降の寄与を Apache-2.0／BSD-3-Clause の二重ライセンス、それ以前を BSD-3-Clause と記載 |
| `tokenizers` | 0.22.2（8.6 は 0.23.2、8.7 は 0.23.1） | 8.1、8.6、8.7 | 分類子 Apache Software License のみ | 版の記載がなく、dist-info に LICENSE ファイルの同梱がない |
| `uvloop` | 0.22.1 | 8.1、8.6、8.7 | メタデータなし | マーカー（`sys_platform != 'win32'` 等）により当環境（Windows）では .venv 未導入 |
| `groovy` | 0.1.2 | 8.6 | MIT License（分類子） | 分類子は MIT、同梱 LICENSE 本文は Apache License 2.0 で不一致 |
| `safehttpx` | 0.1.7 | 8.6 | MIT License（分類子） | 分類子は MIT、同梱 LICENSE 本文は Apache License 2.0 で不一致 |
| `torch` | 2.14.1 | 8.2（`clap`） | メタデータなし | 当環境は `clap` extra 未導入で、uv キャッシュにも同一版がない。参考：uv キャッシュ内の 2.13.0 は `License-Expression: Apache-2.0 AND Apache-2.0 WITH LLVM-exception AND BSD-2-Clause AND BSD-3-Clause AND BSL-1.0 AND MIT`、2.11.0 は `License: BSD-3-Clause`。2.13.0 の `dist-info/licenses/third_party/` には GPL の語を含むファイルが 5 件あり（`llvm-openmp`、`NVTX` 等）、内容は未精査 |
| `transformers` | 4.57.6 | 8.2（`clap`） | メタデータなし | 同上。参考：uv キャッシュ内の 4.56.2 は `License: Apache 2.0 License`、分類子 Apache Software License |
| `regex` | 2026.9.29 | 8.2（`clap`） | メタデータなし | 同上。参考：uv キャッシュ内の 2026.9.3 等は `License-Expression: Apache-2.0 AND CNRI-Python` |
| `networkx` | 3.7 | 8.2（`clap`） | メタデータなし | 同上（マーカー `python_full_version >= '3.12'`）。参考：同じ `uv.lock` の 3.6.1（Python 3.11 用）は `License-Expression: BSD-3-Clause` |
| `cuda-bindings`、`cuda-pathfinder`、`cuda-toolkit`、`nvidia-*`（15 件）、`triton` | 8.2 の表のとおり | 8.2（`clap`） | メタデータなし | Linux 向けのマーカー付きで当環境（Windows）には導入されない。NVIDIA 製ランタイムを含むため、Linux で `clap` を使用する場合は各パッケージのライセンスを個別に確認する必要がある |

#### (3) その他の留意事項

- Apache-2.0 のパッケージは、配布物に NOTICE ファイルが含まれる場合、再頒布時に NOTICE の内容を保持することが一般に求められる。`dist-info` 内に NOTICE ファイルを同梱するのは `requests`、`propcache`、`yarl`（3 プロジェクト共通）である。また、`gradio`（8.6）は `gradio/_vendor/` に `aiofiles`（NOTICE あり）と `ffmpy` を同梱しており、各ライセンス文は `gradio/_vendor/licenses/` にある。`gradio/templates/` にはビルド済みのフロントエンド資産（`frontend`、`node`）が含まれ、その構成ライブラリのライセンスは Python パッケージのメタデータには現れない。
- `flatbuffers`、`onnxruntime`（3 プロジェクト共通）、`gradio-client`（8.6）、`tokenizers` は、`dist-info` に LICENSE ファイルが同梱されていない。
- `numpy`（`BSD-3-Clause AND 0BSD AND MIT AND Zlib AND CC0-1.0`）、`greenlet`（`MIT AND PSF-2.0`）、`pillow`（`MIT-CMU`）、`typing-extensions`・`aiohappyeyeballs`・`audioop-lts`（`PSF-2.0`）はいずれも許諾型（パーミッシブ）であるが、著作権表示および許諾文の保持が一般に求められる。
- `tool/settings_ui/` は `tan-recommender` を editable（`path = "../.."`）で依存に含むため、その `.venv` には本体の実行時依存（`chromadb` 等）が一式導入される。ただし版は `tool/settings_ui/uv.lock` で独立に解決されており、本体の `uv.lock` と一致しないものがある（例：`huggingface-hub` は本体 0.36.2、設定エディタ 1.33.0）。
- Python パッケージ以外に、本リポジトリは次のサードパーティ製ソフトウェア・モデルを参照する。いずれも本リポジトリには同梱されておらず、ライセンスは本章では確認していない。

| 対象 | 参照箇所 | 内容 |
|---|---|---|
| Ollama（コンテナイメージ） | `docker-compose.llm.yml` | `ollama/ollama:0.13.3`（環境変数 `OLLAMA_IMAGE` で変更可）。`127.0.0.1:11434` で公開 |
| llama.cpp（`llama-server.exe`） | `start_llama_server_vulkan.bat` | 本 BAT を llama.cpp の展開先に置いて実行する前提。モデルファイルとして `Qwen3-4B-Instruct-2507-Q4_K_M.gguf` の絶対パスを記載 |
| Chroma（コンテナイメージ） | `tool/lyric_vdb_builder/docker-compose.chroma.yml`、`docker-compose.chroma.local.yml` | `chromadb/chroma`（タグ指定なし） |
| PostgreSQL（コンテナイメージ） | `tool/lyric_vdb_builder/docker-compose.postgres.yml` | `postgres:16` |
| CLAP モデル | `clap_service/encoder.py`、`clap_service/api.py`、設定 `AUDIO_EMBEDDING_MODEL` | 既定 `laion/larger_clap_general`（Hugging Face Hub。8.4 (4)） |

- `clap_service/api.py` と `clap_service/encoder.py` は、冒頭のコメントに TAN_audio_VDBBuilder（`@8237e1d`）からの複製である旨が記載されている。同一プロジェクト内のコードであり、第三者の OSS ではない。

### 8.4 外部サービス利用規約

#### (1) Spotify Web API（第三者サービス）

`infrastructure/adapters/spotify_client.py` は、`httpx` を用いて Spotify Web API（設定 `SPOTIFY_BASE_URL`、既定値 `https://api.spotify.com/v1`）を直接呼び出す。アクセストークンは、運転者ごとの OAuth トークン（DB 保存）、次いで設定 `SPOTIFY_TOKEN`（静的トークン）の順に解決し、どちらもない場合は外部通信を行わずに固定のモック曲を返す。呼び出すエンドポイントは次のとおりである。

| メソッド | パス | 用途 | 呼び出し元 |
|---|---|---|---|
| GET | `/tracks/{id}` | 楽曲メタデータの補完（`market` 付き。既定 `JP`） | `recommendation_v2/retrieval.py` |
| GET | `/me/player/recently-played` | 最近再生した曲の取得 | `application/core/spotify_user_data_sync_service.py` |
| GET | `/me/tracks` | 保存済みトラックの取得 | 同上 |
| GET | `/me/playlists`、`/playlists/{id}/items` | プレイリストと収録曲の取得 | 同上 |
| GET | `/me/top/tracks` | よく聴くトラックの取得（`time_range=medium_term`） | 同上 |

`application/spotify_oauth.py` は、Spotify Accounts サービス（設定 `SPOTIFY_ACCOUNTS_BASE_URL`、既定値 `https://accounts.spotify.com`）に対して認可コードフローを実行する。

| メソッド | パス | 用途 |
|---|---|---|
| GET（ブラウザのリダイレクト先） | `/authorize` | 認可画面（`response_type=code`、`show_dialog=true`、`scope` は設定 `SPOTIFY_SCOPE`） |
| POST | `/api/token` | 認可コードの交換（`grant_type=authorization_code`）、トークンの更新（`grant_type=refresh_token`）。クライアント ID／シークレットを Basic 認証ヘッダで送る |

- Spotify Web API の利用は、Spotify Developer Terms および Spotify Developer Policy に従う。納品時点で有効な版を確認する必要がある。本サービスは Spotify から取得した利用履歴・保存曲・プレイリスト等を DB に保存し推薦に用いるため、取得データの保存・加工・保持期間が同規約上許容される範囲かを確認する必要がある。
- 本体は再生制御エンドポイントを呼び出さない。ただし設定 `SPOTIFY_SCOPE` の既定値は `streaming user-read-playback-state user-modify-playback-state user-read-recently-played user-library-read playlist-read-private playlist-read-collaborative user-top-read` であり、再生制御用の権限を含む。取得したトークンは `/v1/spotify/player-token` で TAN_mimamori に提供され、再生制御は TAN_mimamori 側が行う。
- `tool/lyric_vdb_builder/backend/app/spotify.py` も Spotify を直接呼び出す（URL は `https://accounts.spotify.com/authorize`、`https://accounts.spotify.com/api/token`、`https://api.spotify.com/v1` を定数で記述）。`backend/app/main.py` から呼ぶパスは `/me`、`/me/player/recently-played`、`/me/tracks`、`/me/playlists`、`/playlists/{id}/items`、`/me/top/tracks` である。

#### (2) OpenAI 互換 API（OpenAI／Ollama／llama.cpp）

本体は OpenAI の SDK を使用せず、`httpx` で OpenAI 互換の HTTP API を直接呼び出す。提供者の種別（設定 `LLM_PROVIDER`、`EMBEDDING_PROVIDER`）は `openai_compatible`、`openai`、`ollama` のいずれかであり、いずれも同じ実装を用いる。

| 用途 | 実装 | 呼び出し先 | 接続先の設定（既定値） | 送信する内容 |
|---|---|---|---|---|
| 検索クエリ文の書換え（LLM） | `infrastructure/ai/openai_compatible_chat.py`（`recommendation_v2/rag_query_builder.py` から。設定 `OPENAI_RAG_QUERY_ENABLED` が有効でモデルが設定されている場合） | `POST {base}/chat/completions` | `LLM_BASE_URL`、未設定時 `OPENAI_BASE_URL`（`https://api.openai.com/v1`）。モデルは `LLM_MODEL`、未設定時 `OPENAI_RAG_QUERY_MODEL`（`gpt-4.1`） | 推薦要求の構造化テキスト（目標効果、安全文脈、感情・疲労・ストレスの各スコア、心拍数、道路種別・速度・天候・現地時刻、好み・嫌いなジャンル、よく聴くアーティスト） |
| テキスト埋め込み | `infrastructure/ai/openai_compatible_embedding.py` | `POST {base}/embeddings` | `EMBEDDING_BASE_URL`、未設定時 `OPENAI_BASE_URL`。モデルは `EMBEDDING_MODEL`、未設定時 `OPENAI_EMBEDDING_MODEL`（`text-embedding-3-small`） | 推薦時の検索クエリ文、索引構築時（`scripts/rebuild_vector_index.py`）の歌詞チャンク本文 |
| 音声検索用のテキスト埋め込み | 同上（`create_audio_embedding_model`） | `POST {base}/embeddings` | `AUDIO_EMBEDDING_BASE_URL`（既定なし。CLAP サービスを指す） | 検索クエリ文。接続先は本リポジトリの CLAP サービス（ローカル） |
| 設定エディタの接続確認 | `tool/settings_ui/checks.py` | LLM：`GET {base}/models`<br>埋め込み・音声埋め込み：`POST {base}/embeddings` | 本体の設定（上記）と同じ | LLM はなし。埋め込みは確認用の固定文字列 |
| 歌詞の埋め込み同期 | `tool/lyric_vdb_builder/backend/scripts/sync_chroma_embeddings.py`（`openai` SDK を使用） | `embeddings` API | `EMBEDDING_BASE_URL`、`OPENAI_BASE_URL`、既定は提供者 `openai` なら `https://api.openai.com/v1`、それ以外は `http://127.0.0.1:11434/v1` | 歌詞チャンク本文 |

- 接続先を OpenAI とする場合、OpenAI の利用規約（Terms of Use、法人向けは Services Agreement 等）およびデータの取扱い条件に従う。LLM には運転者の生体由来データ（心拍数、感情・疲労・ストレスのスコア）と運転状況が送信されるため、第三者提供・越境移転の観点を含めて、利用可否と契約条件を確認する必要がある。
- 接続先をローカルの Ollama（`docker-compose.llm.yml`、`127.0.0.1:11434`）または llama.cpp（`start_llama_server_vulkan.bat`、`127.0.0.1:8080/v1`）とする場合、外部への送信は生じないが、各ソフトウェアと使用するモデル（重み）のライセンスに従う。

#### (3) LRCLIB（第三者サービス、歌詞データ）

| 利用箇所 | 呼び出し先 | 内容 |
|---|---|---|
| `tool/lyric_vdb_builder/backend/app/main.py`（`POST /api/lrclib/search-missing-lyrics`） | `GET https://lrclib.net/api/search`（URL は定数） | 楽曲名・アーティスト名で歌詞を検索し、結果を `music.lyrics` に保存する。`User-Agent` に設定 `LRCLIB_USER_AGENT`（既定 `TAN_recommender-lyric_vdb_builder v0.1.0 (https://github.com/jsshinji/TAN_recommender)`）を付け、設定 `LRCLIB_APP_ID` があれば `Lrclib-App-Id` ヘッダも付ける。要求は 0.3 秒間隔で逐次送信し、429／500／502／503／504 は最大 4 回まで再試行する |
| `application/track_features/providers.py`（`LrclibMetadataClient`） | `GET {LRCLIB_BASE_URL}/get`（既定 `https://lrclib.net/api`） | 楽曲名・アーティスト名で歌詞と言語を取得する。`User-Agent` は付与しない（httpx の既定値）。呼び出し元の `TrackFeatureBuilderService` は `scripts/feature_builder_runner.py` からのみ生成され、HTTP ルート `POST /v1/track-features/build` は 410 を返す |

- LRCLIB はキー不要の公開 API であるが、利用条件（レート制限、クライアント識別の要請等）は LRCLIB の公開情報で確認する必要がある。
- 取得した歌詞は第三者の著作物であり、DB への保存、チャンク化、埋め込みベクトル化（OpenAI へ送信する場合を含む）の可否は、LRCLIB の利用条件とは別に権利処理の観点から確認する必要がある。

#### (4) Hugging Face Hub（CLAP モデルの取得）

`clap_service/encoder.py` は、`transformers` の `ClapProcessor.from_pretrained(model_id)` と `ClapModel.from_pretrained(model_id)` でモデルを読み込む。`model_id` は環境変数 `CLAP_SERVICE_MODEL`、`AUDIO_EMBEDDING_MODEL` の順に参照し、既定値は `laion/larger_clap_general` である。コード上は `local_files_only` や `revision` の指定がないため、ローカルのキャッシュにモデルがない場合は初回起動時に Hugging Face Hub から取得される（取得先・キャッシュ位置は `huggingface-hub` の既定に従う）。

- Hugging Face Hub の利用規約、およびモデル `laion/larger_clap_general` のライセンス（モデルカードの記載）を確認する必要がある。本章ではモデルのライセンスを確認していない。
- `revision` を固定していないため、Hub 上のモデルが更新された場合、新規環境で取得される重みが TAN_audio_VDBBuilder の音声索引（`audio_v1`）構築時のものと異なり得る。

#### (5) 同一プロジェクト内のサービス（第三者サービスではない）

次の 2 サービスは本プロジェクト内で開発する社内サービスであり、第三者サービスではない。各サービスの OSS 利用状況は、それぞれのリポジトリの文書で管理する。

| サービス | 本リポジトリとの関係 | 接続 |
|---|---|---|
| TAN_mimamori | 本サービスの呼出し元。推薦決定（`POST /v1/recommendations/decide`）、フィードバック（`POST /v1/recommendations/feedback`）、再生効果の観測結果（`POST /v1/recommendations/effect-outcome`）、Spotify プレーヤー用トークン（`GET /v1/spotify/player-token`）を利用する | 本サービスから TAN_mimamori への送信はない |
| TAN_audio_VDBBuilder | 音声コレクション `audio_v1` を Chroma（`infrastructure/settings.py` の選択肢説明では 8001 番ポートのインスタンス）に構築する。本サービスは同コレクションを読み取って音声検索に用いる。`clap_service/` のコードは同リポジトリ `@8237e1d` からの複製 | HTTP 等による直接の通信はなく、Chroma のコレクションを介して連携する |

### 8.5 本書作成時の確認方法

本章の一覧は、次の手順で作成した。ネットワークからの取得は行っていない。

| 項目 | 内容 |
|---|---|
| 基準コミット | `b3e4b37`（`b3e4b37eb9eab34f895d36085bcd452ec16b5c33`、main） |
| 依存定義 | 本体 `pyproject.toml`・`uv.lock`（最終変更コミットはいずれも `bf6815e`、2026-10-13）<br>`tool/settings_ui/pyproject.toml`（`4eb9e6f`、2026-09-30）・`tool/settings_ui/uv.lock`（`bf6815e`、2026-10-13）<br>`tool/lyric_vdb_builder/pyproject.toml`・`tool/lyric_vdb_builder/uv.lock`（`9131c24`、2026-09-30） |
| ロックファイル形式 | 3 ファイルとも `version = 1`、`revision = 3`（uv 0.9.1 で確認）。全パッケージの取得元は `https://pypi.org/simple`（本体の editable／virtual 指定を除く） |
| メタデータ取得環境 | 本体 `.venv`、`tool/settings_ui/.venv`、`tool/lyric_vdb_builder/.venv`（いずれも Windows 11 x64、CPython 3.12.11、uv 0.9.1 で作成）。補助として uv キャッシュ（`%LOCALAPPDATA%\uv\cache\archive-v0`） |
| 作成日 | 2026-10-16 |

1. **依存グラフの算出**：各 `uv.lock` の `[[package]]` の `dependencies` と `optional-dependencies` をたどり、本体は (a) `[project].dependencies`、(b) extras `clap`、(c) extras `dev`、設定エディタは (d) `[project].dependencies`、(e) extras `dev`、DB 構築ツールは (f) `[project].dependencies` を起点とする推移的閉包をそれぞれ求めた。extras 付きで指定された依存（`sqlalchemy[asyncio]`、`uvicorn[standard]`、`psycopg[binary]`）は、その extras の依存も含めた。同名で版の異なるパッケージ（本体の `networkx` 3.6.1／3.7、設定エディタの `numpy` 2.4.6／2.5.3）は別行とした。環境マーカーは評価せず、マーカー付きの依存も一覧に含めて備考に記載した。
2. **件数の照合**：`uv export --offline --frozen --no-hashes --no-emit-project` の出力件数を各起点で取得し、手順 1 の集合と名称・版まで一致することを確認した。本体は extras なし 88 件、`--extra clap` 117 件、`--extra dev` 93 件、`--all-extras` 122 件、設定エディタは extras なし 106 件（ほかに本体を指す `-e ../..` 1 行）、`--extra dev` 109 件、DB 構築ツールは 95 件である。備考欄のマーカーは同出力の記載による。
3. **ライセンスの取得**：各 `.venv/Lib/site-packages/*.dist-info/METADATA` の `License-Expression`、`License`、`Classifier: License :: ...` 欄、および `dist-info/licenses/` 等に同梱された LICENSE／COPYING／NOTICE ファイルを、スクリプト（`python -I` で実行）で読み取った。判定の優先順位は E → L → C → F（8 章冒頭の記号表）とし、情報源間に不一致があるもの、または判定できないものは「要確認」とした。`.venv` に同一版がないものは uv キャッシュの同一版を用いた（本体 8 件：`huggingface-hub`、`tokenizers`、`jinja2`、`mpmath`、`networkx` 3.6.1、`safetensors`、`setuptools`、`sympy`。設定エディタ 2 件：`audioop-lts`、`numpy` 2.4.6）。あわせて、全 dist-info の LICENSE 類を「GPL」「General Public License」「Eclipse Public」で全文検索し、SBOM（CycloneDX）の構成要素のライセンスを GPL／MPL／EPL で抽出して、該当箇所を目視で確認した（8.3 (1)）。`pillow` の任意機能は設定エディタの `.venv` で `PIL.features.check()` を実行して確認した。
4. **バージョンの照合**：`.venv` の dist-info と `uv.lock` の版を照合した。本体 `.venv` の 92 パッケージ（本体自身を除く）のうち 90 件は一致し、`huggingface-hub` と `tokenizers` の 2 件が不一致であった（8.1）。`clap` extra は未導入である。設定エディタ `.venv` の 106 パッケージ、DB 構築ツール `.venv` の 94 パッケージはすべて一致した。`uv.lock` にあって `.venv` にないものは、上記のほかは環境マーカーにより当環境に導入されないもの（`uvloop`、`audioop-lts`、`numpy` 2.4.6 等）のみである。
5. **利用箇所の確認**：`chromadb`、`torch`、`transformers`、`gradio`、`psycopg`、`openai` の import 箇所と、Spotify・LRCLIB・OpenAI 互換 API・Hugging Face Hub の呼び出し箇所を全文検索で特定し、該当ソースを読んで 8.1、8.2、8.4 の記載を確認した。

再現する場合は、基準コミットを checkout し、本体で `uv sync --frozen --all-extras`、`tool/settings_ui/` で `uv sync --frozen --all-extras`、`tool/lyric_vdb_builder/` で `uv sync --frozen` を実行したうえで、上記 1〜5 を行う。依存関係の木構造は `uv tree --frozen` でも確認できる。

**納品前の再確認**：本一覧は上記コミット時点のものである。納品物の基準コミットで各 `uv.lock` が変更されている場合は、本章を再作成する必要がある。また、本体 `.venv` を `uv.lock` に同期したうえで（特に `clap` extra を導入して）`torch`・`transformers` 等のライセンスを確認すること、8.3 (2) の要確認パッケージ、`tool/lyric_vdb_builder/` の LGPL パッケージの扱い、ならびに Spotify Developer Terms／Developer Policy、OpenAI の利用規約、LRCLIB の利用条件、CLAP モデルのライセンスの最新版について、納品前に改めて確認することを推奨する。

### 8.6 設定エディタ（`tool/settings_ui/`）の依存

`tool/settings_ui/pyproject.toml` の `[project].dependencies` は `tan-recommender`（`[tool.uv.sources]` で `path = "../.."`、editable）と `gradio>=6.29,<7` の 2 件である。`[tool.uv] package = false` であり、ツール自身はパッケージとして導入されない。`tan-recommender`（本体）を除く推移的閉包は **106 パッケージ**（直接依存 1、間接依存 105）であり、`uv export` の出力件数と一致する。

- 本体を経由するパッケージの導入元は `tan-recommender` と記載した（本体の実行時依存は、本表では間接依存となる）。備考「gradio 経由のみ」は `tan-recommender` からは到達しないパッケージであり、`gradio` 自身を除いて 15 件ある。
- `gradio` の import は `tool/settings_ui/app.py` に限られる。`app.py` は import 前に環境変数 `GRADIO_ANALYTICS_ENABLED` を `False` に設定し、`gr.Blocks(analytics_enabled=False)`、`launch(share=False)` で起動する。
- `numpy` は Python の版により 2.4.6（3.12 未満）と 2.5.3（3.12 以上）に分かれて解決されている。

| No. | 名称 | バージョン（uv.lock） | ライセンス | 根拠 | 区分 | 導入元 | 備考 |
|---:|---|---|---|:-:|---|---|---|
| 1 | `aiohappyeyeballs` | 2.7.1 | PSF-2.0 | L | 間接依存 | tan-recommender | — |
| 2 | `aiohttp` | 3.14.3 | Apache-2.0 AND MIT | L | 間接依存 | tan-recommender | — |
| 3 | `aiosignal` | 1.4.0 | Apache-2.0 | L | 間接依存 | tan-recommender | — |
| 4 | `alembic` | 1.20.0 | MIT | E | 間接依存 | tan-recommender | — |
| 5 | `annotated-doc` | 0.0.5 | MIT | E | 間接依存 | gradio | — |
| 6 | `annotated-types` | 0.8.0 | MIT | E | 間接依存 | gradio | — |
| 7 | `anyio` | 4.15.1 | MIT | E | 間接依存 | gradio | — |
| 8 | `asyncpg` | 0.31.0 | Apache-2.0 | E | 間接依存 | tan-recommender | — |
| 9 | `attrs` | 26.1.0 | MIT | E | 間接依存 | tan-recommender | — |
| 10 | `audioop-lts` | 0.2.2 | PSF-2.0 | E | 間接依存 | gradio | gradio 経由のみ。マーカー `python_full_version >= '3.13'`。.venv 未導入（マーカー不一致）。uv キャッシュ内の同一版 dist-info で判定 |
| 11 | `bcrypt` | 5.0.0 | Apache-2.0 | L | 間接依存 | tan-recommender | — |
| 12 | `brotli` | 1.2.0 | MIT | L | 間接依存 | gradio | gradio 経由のみ |
| 13 | `build` | 1.6.1 | MIT | E | 間接依存 | tan-recommender | — |
| 14 | `certifi` | 2026.7.22 | MPL-2.0 | L | 間接依存 | gradio | — |
| 15 | `charset-normalizer` | 3.5.1 | MIT | L | 間接依存 | tan-recommender | — |
| 16 | `chromadb` | 1.5.9 | Apache-2.0 | F | 間接依存 | tan-recommender | メタデータは「分類子 Apache Software License」のみ。LICENSE 本文で版を判定 |
| 17 | `click` | 8.5.0 | BSD-3-Clause | E | 間接依存 | gradio | — |
| 18 | `colorama` | 0.4.6 | BSD-3-Clause | F | 間接依存 | gradio | マーカー `os_name == 'nt' or sys_platform == 'win32'`。メタデータは「分類子 BSD License」のみ。LICENSE 本文で条項数を判定 |
| 19 | `durationpy` | 0.11 | MIT | L | 間接依存 | tan-recommender | — |
| 20 | `fastapi` | 0.142.1 | MIT | E | 間接依存 | gradio | — |
| 21 | `filelock` | 4.0.7 | MIT | E | 間接依存 | gradio | — |
| 22 | `flatbuffers` | 25.12.19 | Apache-2.0 | L | 間接依存 | tan-recommender | dist-info に LICENSE ファイル同梱なし |
| 23 | `frozenlist` | 1.8.0 | Apache-2.0 | L | 間接依存 | tan-recommender | — |
| 24 | `fsspec` | 2026.9.0 | BSD-3-Clause | E | 間接依存 | gradio | — |
| 25 | `googleapis-common-protos` | 1.75.5 | Apache-2.0 | E | 間接依存 | tan-recommender | — |
| 26 | `gradio` | 6.29.0 | Apache-2.0 | E | 直接依存 | （直接） | — |
| 27 | `gradio-client` | 2.7.1 | Apache-2.0 | E | 間接依存 | gradio | gradio 経由のみ。dist-info に LICENSE ファイル同梱なし |
| 28 | `greenlet` | 3.5.6 | MIT AND PSF-2.0 | E | 間接依存 | tan-recommender | — |
| 29 | `groovy` | 0.1.2 | 要確認（MIT License） | — | 間接依存 | gradio | gradio 経由のみ。分類子は MIT、同梱 LICENSE 本文は Apache License 2.0 で不一致 |
| 30 | `grpcio` | 1.84.0 | Apache-2.0 | E | 間接依存 | tan-recommender | — |
| 31 | `h11` | 0.16.0 | MIT | L | 間接依存 | gradio | — |
| 32 | `hf-gradio` | 0.4.1 | MIT | E | 間接依存 | gradio | gradio 経由のみ |
| 33 | `hf-xet` | 1.6.0 | Apache-2.0 | E | 間接依存 | gradio | マーカー `platform_machine == 'AMD64' or platform_machine == 'aarch64' or platform_machine == 'amd64' or platform_machine == 'arm64' or platform_machine == 'x86_64'` |
| 34 | `httpcore` | 1.0.9 | BSD-3-Clause | E | 間接依存 | gradio | — |
| 35 | `httptools` | 0.8.0 | MIT | E | 間接依存 | gradio | — |
| 36 | `httpx` | 0.28.1 | BSD-3-Clause | L | 間接依存 | gradio | — |
| 37 | `huggingface-hub` | 1.33.0 | Apache-2.0 | L | 間接依存 | gradio | — |
| 38 | `idna` | 3.20 | BSD-3-Clause | E | 間接依存 | gradio | — |
| 39 | `importlib-resources` | 7.1.0 | Apache-2.0 | E | 間接依存 | tan-recommender | — |
| 40 | `jinja2` | 3.1.6 | BSD-3-Clause | F | 間接依存 | gradio | gradio 経由のみ。メタデータは「分類子 BSD License」のみ。LICENSE 本文で条項数を判定 |
| 41 | `jsonschema` | 4.26.0 | MIT | E | 間接依存 | tan-recommender | — |
| 42 | `jsonschema-specifications` | 2025.9.1 | MIT | E | 間接依存 | tan-recommender | — |
| 43 | `kubernetes` | 36.0.3 | Apache-2.0 | L | 間接依存 | tan-recommender | — |
| 44 | `mako` | 1.4.3 | MIT | E | 間接依存 | tan-recommender | — |
| 45 | `markdown-it-py` | 4.2.0 | MIT | C | 間接依存 | gradio | — |
| 46 | `markupsafe` | 3.0.3 | BSD-3-Clause | E | 間接依存 | gradio | — |
| 47 | `mdurl` | 0.1.2 | MIT | C | 間接依存 | gradio | — |
| 48 | `mmh3` | 5.3.0 | MIT | F | 間接依存 | tan-recommender | License 欄にライセンス全文（MIT License）が記載されており、LICENSE 本文で確認 |
| 49 | `multidict` | 6.9.1 | Apache-2.0 | L | 間接依存 | tan-recommender | — |
| 50 | `numpy` | 2.4.6 | BSD-3-Clause AND 0BSD AND MIT AND Zlib AND CC0-1.0 | E | 間接依存 | gradio | マーカー `python_full_version < '3.12'`。.venv 未導入（マーカー不一致）。uv キャッシュ内の同一版 dist-info で判定 |
| 51 | `numpy` | 2.5.3 | BSD-3-Clause AND 0BSD AND MIT AND Zlib AND CC0-1.0 | E | 間接依存 | gradio | マーカー `python_full_version >= '3.12'` |
| 52 | `oauthlib` | 4.0.0 | BSD-3-Clause | L | 間接依存 | tan-recommender | — |
| 53 | `onnxruntime` | 1.30.0 | MIT | L | 間接依存 | tan-recommender | dist-info に LICENSE ファイル同梱なし |
| 54 | `opentelemetry-api` | 1.45.0 | Apache-2.0 | E | 間接依存 | gradio | — |
| 55 | `opentelemetry-exporter-otlp-common` | 0.66b0 | Apache-2.0 | E | 間接依存 | tan-recommender | — |
| 56 | `opentelemetry-exporter-otlp-proto-common` | 1.45.0 | Apache-2.0 | E | 間接依存 | tan-recommender | — |
| 57 | `opentelemetry-exporter-otlp-proto-grpc` | 1.45.0 | Apache-2.0 | E | 間接依存 | tan-recommender | — |
| 58 | `opentelemetry-proto` | 1.45.0 | Apache-2.0 | E | 間接依存 | tan-recommender | — |
| 59 | `opentelemetry-sdk` | 1.45.0 | Apache-2.0 | E | 間接依存 | tan-recommender | — |
| 60 | `opentelemetry-semantic-conventions` | 0.66b0 | Apache-2.0 | E | 間接依存 | tan-recommender | — |
| 61 | `orjson` | 3.12.0 | MPL-2.0 AND (Apache-2.0 OR MIT) | E | 間接依存 | gradio | — |
| 62 | `overrides` | 7.7.0 | Apache-2.0 | L | 間接依存 | tan-recommender | — |
| 63 | `packaging` | 26.3 | Apache-2.0 OR BSD-2-Clause | E | 間接依存 | gradio | — |
| 64 | `pandas` | 3.0.6 | BSD-3-Clause | F | 間接依存 | gradio | gradio 経由のみ。License 欄にライセンス全文（BSD 3-Clause License）が記載されており、LICENSE 本文で確認 |
| 65 | `pillow` | 12.3.0 | MIT-CMU | E | 間接依存 | gradio | gradio 経由のみ |
| 66 | `propcache` | 0.5.4 | Apache-2.0 | L | 間接依存 | tan-recommender | — |
| 67 | `protobuf` | 7.36.2 | BSD-3-Clause | L | 間接依存 | tan-recommender | — |
| 68 | `pybase64` | 1.5.0 | BSD-2-Clause | E | 間接依存 | tan-recommender | — |
| 69 | `pydantic` | 2.13.5 | MIT | E | 間接依存 | gradio | — |
| 70 | `pydantic-core` | 2.46.5 | MIT | E | 間接依存 | gradio | — |
| 71 | `pydantic-settings` | 2.15.0 | MIT | E | 間接依存 | tan-recommender | — |
| 72 | `pydub` | 0.25.1 | MIT | L | 間接依存 | gradio | gradio 経由のみ |
| 73 | `pygments` | 2.21.0 | BSD-2-Clause | E | 間接依存 | gradio | — |
| 74 | `pypika` | 0.51.1 | Apache-2.0 | L | 間接依存 | tan-recommender | — |
| 75 | `pyproject-hooks` | 1.3.3 | MIT | E | 間接依存 | tan-recommender | — |
| 76 | `python-dateutil` | 2.9.0.post0 | 要確認（Dual License） | — | 間接依存 | gradio | License 欄は「Dual License」、分類子は BSD と Apache の併記。LICENSE 本文は 2017 年 12 月以降の寄与を Apache-2.0／BSD-3-Clause の二重ライセンス、それ以前を BSD-3-Clause と記載 |
| 77 | `python-dotenv` | 1.2.3 | BSD-3-Clause | L | 間接依存 | tan-recommender | — |
| 78 | `python-multipart` | 0.0.32 | Apache-2.0 | E | 間接依存 | gradio | gradio 経由のみ |
| 79 | `pytz` | 2026.4 | MIT | L | 間接依存 | gradio | gradio 経由のみ |
| 80 | `pyyaml` | 6.0.3 | MIT | L | 間接依存 | gradio | — |
| 81 | `referencing` | 0.37.0 | MIT | E | 間接依存 | tan-recommender | — |
| 82 | `requests` | 2.34.2 | Apache-2.0 | L | 間接依存 | tan-recommender | — |
| 83 | `requests-oauthlib` | 2.0.0 | ISC | L | 間接依存 | tan-recommender | 分類子は BSD License。License 欄と LICENSE 本文は ISC |
| 84 | `rich` | 15.0.0 | MIT | L | 間接依存 | gradio | — |
| 85 | `rpds-py` | 2026.6.3 | MIT | E | 間接依存 | tan-recommender | — |
| 86 | `safehttpx` | 0.1.7 | 要確認（MIT License） | — | 間接依存 | gradio | gradio 経由のみ。分類子は MIT、同梱 LICENSE 本文は Apache License 2.0 で不一致 |
| 87 | `semantic-version` | 2.10.0 | BSD-2-Clause | F | 間接依存 | gradio | gradio 経由のみ。メタデータは「BSD」のみ。LICENSE 本文で条項数を判定 |
| 88 | `shellingham` | 1.5.4 | ISC | L | 間接依存 | gradio | — |
| 89 | `six` | 1.17.0 | MIT | L | 間接依存 | gradio | — |
| 90 | `sqlalchemy` | 2.1.1 | MIT | E | 間接依存 | tan-recommender | — |
| 91 | `starlette` | 1.7.0 | BSD-3-Clause | E | 間接依存 | gradio | — |
| 92 | `tenacity` | 9.1.4 | Apache-2.0 | L | 間接依存 | tan-recommender | — |
| 93 | `tokenizers` | 0.23.2 | 要確認（分類子 Apache Software License） | — | 間接依存 | tan-recommender | 分類子は Apache Software License のみで版の記載がなく、dist-info に LICENSE ファイル同梱なし |
| 94 | `tomlkit` | 0.14.0 | MIT | L | 間接依存 | gradio | gradio 経由のみ |
| 95 | `tqdm` | 4.70.1 | MPL-2.0 AND MIT | L | 間接依存 | gradio | — |
| 96 | `typer` | 0.27.2 | MIT | E | 間接依存 | gradio | — |
| 97 | `typing-extensions` | 4.16.0 | PSF-2.0 | E | 間接依存 | gradio | — |
| 98 | `typing-inspection` | 0.4.4 | MIT | E | 間接依存 | gradio | — |
| 99 | `tzdata` | 2026.4 | Apache-2.0 | L | 間接依存 | gradio | gradio 経由のみ。マーカー `sys_platform == 'emscripten' or sys_platform == 'win32'` |
| 100 | `urllib3` | 2.8.0 | MIT | E | 間接依存 | tan-recommender | — |
| 101 | `uvicorn` | 0.54.0 | BSD-3-Clause | E | 間接依存 | gradio | — |
| 102 | `uvloop` | 0.22.1 | 要確認（メタデータなし） | — | 間接依存 | gradio | マーカー `platform_python_implementation != 'PyPy' and sys_platform != 'cygwin' and sys_platform != 'win32'`。当環境（Windows／Python 3.12）ではマーカー不一致のため .venv 未導入 |
| 103 | `watchfiles` | 1.3.0 | MIT | L | 間接依存 | gradio | — |
| 104 | `websocket-client` | 1.9.2 | Apache-2.0 | L | 間接依存 | tan-recommender | — |
| 105 | `websockets` | 17.1 | BSD-3-Clause | E | 間接依存 | gradio | — |
| 106 | `yarl` | 1.25.1 | Apache-2.0 | L | 間接依存 | tan-recommender | — |

extras `dev`（`pytest>=8.0.0`）からのみ到達するパッケージは次の **3 パッケージ**である。`dev` の推移的閉包 6 件のうち 3 件（`colorama`、`packaging`、`pygments`）は上表と重複する。件数は `--extra dev` 付きの出力 109 件から 106 件を差し引いた値と一致する。

| No. | 名称 | バージョン（uv.lock） | ライセンス | 根拠 | 区分 | 導入元 | 備考 |
|---:|---|---|---|:-:|---|---|---|
| 1 | `iniconfig` | 2.3.0 | MIT | E | 間接依存 | pytest | — |
| 2 | `pluggy` | 1.6.0 | MIT | L | 間接依存 | pytest | — |
| 3 | `pytest` | 9.1.1 | MIT | E | 直接依存 | （直接） | — |

### 8.7 DB 構築ツール（`tool/lyric_vdb_builder/`）の依存

`tool/lyric_vdb_builder/pyproject.toml`（プロジェクト名 `api-test`、`requires-python = ">=3.12"`）の `[project].dependencies` に記載された直接依存 11 件と、その推移的依存を合わせた **95 パッケージ**（直接依存 11、間接依存 84）である。extras はない。件数は `uv export` の出力件数と一致する。

- 備考「chromadb 経由のみ」は、`chromadb` 以外の直接依存からは到達しないパッケージである。`chromadb` と `openai` の import は `backend/scripts/sync_chroma_embeddings.py` に限られる。
- 直接依存の `itsdangerous` を直接 import する箇所はない。`backend/app/main.py` が使用する Starlette の `SessionMiddleware` が内部で使用する。
- `psycopg`・`psycopg-binary` は LGPL-3.0-only である（8.3 (1)）。

| No. | 名称 | バージョン（uv.lock） | ライセンス | 根拠 | 区分 | 導入元 | 備考 |
|---:|---|---|---|:-:|---|---|---|
| 1 | `aiohappyeyeballs` | 2.6.2 | PSF-2.0 | L | 間接依存 | chromadb | chromadb 経由のみ |
| 2 | `aiohttp` | 3.13.5 | Apache-2.0 AND MIT | L | 間接依存 | chromadb | chromadb 経由のみ |
| 3 | `aiosignal` | 1.4.0 | Apache-2.0 | L | 間接依存 | chromadb | chromadb 経由のみ |
| 4 | `alembic` | 1.18.4 | MIT | E | 直接依存 | （直接） | — |
| 5 | `annotated-doc` | 0.0.4 | MIT | E | 間接依存 | fastapi | — |
| 6 | `annotated-types` | 0.7.0 | MIT | C | 間接依存 | pydantic | — |
| 7 | `anyio` | 4.13.0 | MIT | E | 間接依存 | httpx | — |
| 8 | `attrs` | 26.1.0 | MIT | E | 間接依存 | chromadb | chromadb 経由のみ |
| 9 | `bcrypt` | 5.0.0 | Apache-2.0 | L | 間接依存 | chromadb | chromadb 経由のみ |
| 10 | `build` | 1.5.0 | MIT | E | 間接依存 | chromadb | chromadb 経由のみ |
| 11 | `certifi` | 2026.5.20 | MPL-2.0 | L | 間接依存 | httpx | — |
| 12 | `charset-normalizer` | 3.4.7 | MIT | L | 間接依存 | chromadb | chromadb 経由のみ |
| 13 | `chromadb` | 1.5.9 | Apache-2.0 | F | 直接依存 | （直接） | メタデータは「分類子 Apache Software License」のみ。LICENSE 本文で版を判定 |
| 14 | `click` | 8.4.1 | BSD-3-Clause | E | 間接依存 | uvicorn | — |
| 15 | `colorama` | 0.4.6 | BSD-3-Clause | F | 間接依存 | uvicorn | マーカー `os_name == 'nt' or sys_platform == 'win32'`。メタデータは「分類子 BSD License」のみ。LICENSE 本文で条項数を判定 |
| 16 | `distro` | 1.9.0 | Apache-2.0 | L | 間接依存 | openai | — |
| 17 | `durationpy` | 0.10 | MIT | L | 間接依存 | chromadb | chromadb 経由のみ |
| 18 | `fastapi` | 0.136.1 | MIT | E | 直接依存 | （直接） | — |
| 19 | `filelock` | 3.29.0 | MIT | E | 間接依存 | chromadb | chromadb 経由のみ |
| 20 | `flatbuffers` | 25.12.19 | Apache-2.0 | L | 間接依存 | chromadb | chromadb 経由のみ。dist-info に LICENSE ファイル同梱なし |
| 21 | `frozenlist` | 1.8.0 | Apache-2.0 | L | 間接依存 | chromadb | chromadb 経由のみ |
| 22 | `fsspec` | 2026.4.0 | BSD-3-Clause | E | 間接依存 | chromadb | chromadb 経由のみ |
| 23 | `googleapis-common-protos` | 1.75.0 | Apache-2.0 | L | 間接依存 | chromadb | chromadb 経由のみ |
| 24 | `greenlet` | 3.5.1 | MIT AND PSF-2.0 | E | 間接依存 | sqlalchemy | マーカー `platform_machine == 'AMD64' or platform_machine == 'WIN32' or platform_machine == 'aarch64' or platform_machine == 'amd64' or platform_machine == 'ppc64le' or platform_machine == 'win32' or platform_machine == 'x86_64'` |
| 25 | `grpcio` | 1.80.0 | Apache-2.0 | E | 間接依存 | chromadb | chromadb 経由のみ |
| 26 | `h11` | 0.16.0 | MIT | L | 間接依存 | uvicorn | — |
| 27 | `hf-xet` | 1.5.0 | Apache-2.0 | E | 間接依存 | chromadb | chromadb 経由のみ。マーカー `platform_machine == 'AMD64' or platform_machine == 'aarch64' or platform_machine == 'amd64' or platform_machine == 'arm64' or platform_machine == 'x86_64'` |
| 28 | `httpcore` | 1.0.9 | BSD-3-Clause | E | 間接依存 | httpx | — |
| 29 | `httptools` | 0.7.1 | MIT | E | 間接依存 | uvicorn | — |
| 30 | `httpx` | 0.28.1 | BSD-3-Clause | L | 直接依存 | （直接） | — |
| 31 | `huggingface-hub` | 1.16.1 | Apache-2.0 | L | 間接依存 | chromadb | chromadb 経由のみ |
| 32 | `idna` | 3.16 | BSD-3-Clause | E | 間接依存 | httpx | — |
| 33 | `importlib-resources` | 7.1.0 | Apache-2.0 | E | 間接依存 | chromadb | chromadb 経由のみ |
| 34 | `itsdangerous` | 2.2.0 | BSD-3-Clause | F | 直接依存 | （直接） | メタデータは「分類子 BSD License」のみ。LICENSE 本文で条項数を判定 |
| 35 | `jiter` | 0.15.0 | MIT | E | 間接依存 | openai | — |
| 36 | `jsonschema` | 4.26.0 | MIT | E | 間接依存 | chromadb | chromadb 経由のみ |
| 37 | `jsonschema-specifications` | 2025.9.1 | MIT | E | 間接依存 | chromadb | chromadb 経由のみ |
| 38 | `kubernetes` | 36.0.1 | Apache-2.0 | L | 間接依存 | chromadb | chromadb 経由のみ |
| 39 | `mako` | 1.3.12 | MIT | L | 間接依存 | alembic | — |
| 40 | `markdown-it-py` | 4.2.0 | MIT | C | 間接依存 | chromadb | chromadb 経由のみ |
| 41 | `markupsafe` | 3.0.3 | BSD-3-Clause | E | 間接依存 | alembic | — |
| 42 | `mdurl` | 0.1.2 | MIT | C | 間接依存 | chromadb | chromadb 経由のみ |
| 43 | `mmh3` | 5.2.1 | MIT | F | 間接依存 | chromadb | chromadb 経由のみ。License 欄にライセンス全文（MIT License）が記載されており、LICENSE 本文で確認 |
| 44 | `multidict` | 6.7.1 | Apache-2.0 | L | 間接依存 | chromadb | chromadb 経由のみ |
| 45 | `numpy` | 2.4.6 | BSD-3-Clause AND 0BSD AND MIT AND Zlib AND CC0-1.0 | E | 間接依存 | chromadb | chromadb 経由のみ |
| 46 | `oauthlib` | 3.3.1 | BSD-3-Clause | L | 間接依存 | chromadb | chromadb 経由のみ |
| 47 | `onnxruntime` | 1.26.0 | MIT | L | 間接依存 | chromadb | chromadb 経由のみ。dist-info に LICENSE ファイル同梱なし |
| 48 | `openai` | 2.38.0 | Apache-2.0 | L | 直接依存 | （直接） | — |
| 49 | `opentelemetry-api` | 1.42.1 | Apache-2.0 | E | 間接依存 | chromadb | chromadb 経由のみ |
| 50 | `opentelemetry-exporter-otlp-proto-common` | 1.42.1 | Apache-2.0 | E | 間接依存 | chromadb | chromadb 経由のみ |
| 51 | `opentelemetry-exporter-otlp-proto-grpc` | 1.42.1 | Apache-2.0 | E | 間接依存 | chromadb | chromadb 経由のみ |
| 52 | `opentelemetry-proto` | 1.42.1 | Apache-2.0 | E | 間接依存 | chromadb | chromadb 経由のみ |
| 53 | `opentelemetry-sdk` | 1.42.1 | Apache-2.0 | E | 間接依存 | chromadb | chromadb 経由のみ |
| 54 | `opentelemetry-semantic-conventions` | 0.63b1 | Apache-2.0 | E | 間接依存 | chromadb | chromadb 経由のみ |
| 55 | `orjson` | 3.11.9 | MPL-2.0 AND (Apache-2.0 OR MIT) | E | 間接依存 | chromadb | chromadb 経由のみ |
| 56 | `overrides` | 7.7.0 | Apache-2.0 | L | 間接依存 | chromadb | chromadb 経由のみ |
| 57 | `packaging` | 26.2 | Apache-2.0 OR BSD-2-Clause | E | 間接依存 | chromadb | chromadb 経由のみ |
| 58 | `propcache` | 0.5.2 | Apache-2.0 | L | 間接依存 | chromadb | chromadb 経由のみ |
| 59 | `protobuf` | 6.33.6 | BSD-3-Clause | L | 間接依存 | chromadb | chromadb 経由のみ |
| 60 | `psycopg` | 3.3.4 | LGPL-3.0-only | E | 直接依存 | （直接） | — |
| 61 | `psycopg-binary` | 3.3.4 | LGPL-3.0-only | E | 間接依存 | psycopg | マーカー `implementation_name != 'pypy'` |
| 62 | `pybase64` | 1.4.3 | BSD-2-Clause | L | 間接依存 | chromadb | chromadb 経由のみ |
| 63 | `pydantic` | 2.13.4 | MIT | E | 直接依存 | （直接） | — |
| 64 | `pydantic-core` | 2.46.4 | MIT | E | 間接依存 | pydantic | — |
| 65 | `pydantic-settings` | 2.14.1 | MIT | E | 間接依存 | chromadb | chromadb 経由のみ |
| 66 | `pygments` | 2.20.0 | BSD-2-Clause | E | 間接依存 | chromadb | chromadb 経由のみ |
| 67 | `pypika` | 0.51.1 | Apache-2.0 | L | 間接依存 | chromadb | chromadb 経由のみ |
| 68 | `pyproject-hooks` | 1.2.0 | MIT | C | 間接依存 | chromadb | chromadb 経由のみ |
| 69 | `python-dateutil` | 2.9.0.post0 | 要確認（Dual License） | — | 間接依存 | chromadb | chromadb 経由のみ。License 欄は「Dual License」、分類子は BSD と Apache の併記。LICENSE 本文は 2017 年 12 月以降の寄与を Apache-2.0／BSD-3-Clause の二重ライセンス、それ以前を BSD-3-Clause と記載 |
| 70 | `python-dotenv` | 1.2.2 | BSD-3-Clause | L | 直接依存 | （直接） | — |
| 71 | `pyyaml` | 6.0.3 | MIT | L | 間接依存 | chromadb | — |
| 72 | `referencing` | 0.37.0 | MIT | E | 間接依存 | chromadb | chromadb 経由のみ |
| 73 | `requests` | 2.34.2 | Apache-2.0 | L | 間接依存 | chromadb | chromadb 経由のみ |
| 74 | `requests-oauthlib` | 2.0.0 | ISC | L | 間接依存 | chromadb | chromadb 経由のみ。分類子は BSD License。License 欄と LICENSE 本文は ISC |
| 75 | `rich` | 15.0.0 | MIT | L | 間接依存 | chromadb | chromadb 経由のみ |
| 76 | `rpds-py` | 2026.5.1 | MIT | E | 間接依存 | chromadb | chromadb 経由のみ |
| 77 | `shellingham` | 1.5.4 | ISC | L | 間接依存 | chromadb | chromadb 経由のみ |
| 78 | `six` | 1.17.0 | MIT | L | 間接依存 | chromadb | chromadb 経由のみ |
| 79 | `sniffio` | 1.3.1 | MIT OR Apache-2.0 | L | 間接依存 | openai | — |
| 80 | `sqlalchemy` | 2.0.50 | MIT | L | 直接依存 | （直接） | — |
| 81 | `starlette` | 1.0.1 | BSD-3-Clause | E | 間接依存 | fastapi | — |
| 82 | `tenacity` | 9.1.4 | Apache-2.0 | L | 間接依存 | chromadb | chromadb 経由のみ |
| 83 | `tokenizers` | 0.23.1 | 要確認（分類子 Apache Software License） | — | 間接依存 | chromadb | chromadb 経由のみ。分類子は Apache Software License のみで版の記載がなく、dist-info に LICENSE ファイル同梱なし |
| 84 | `tqdm` | 4.67.3 | MPL-2.0 AND MIT | L | 間接依存 | chromadb | — |
| 85 | `typer` | 0.26.4 | MIT | E | 間接依存 | chromadb | chromadb 経由のみ |
| 86 | `typing-extensions` | 4.15.0 | PSF-2.0 | E | 間接依存 | alembic | — |
| 87 | `typing-inspection` | 0.4.2 | MIT | E | 間接依存 | fastapi | — |
| 88 | `tzdata` | 2026.2 | Apache-2.0 | L | 間接依存 | psycopg | マーカー `sys_platform == 'win32'` |
| 89 | `urllib3` | 2.7.0 | MIT | E | 間接依存 | chromadb | chromadb 経由のみ |
| 90 | `uvicorn` | 0.47.0 | BSD-3-Clause | E | 直接依存 | （直接） | — |
| 91 | `uvloop` | 0.22.1 | 要確認（メタデータなし） | — | 間接依存 | uvicorn | マーカー `platform_python_implementation != 'PyPy' and sys_platform != 'cygwin' and sys_platform != 'win32'`。当環境（Windows／Python 3.12）ではマーカー不一致のため .venv 未導入 |
| 92 | `watchfiles` | 1.2.0 | MIT | L | 間接依存 | uvicorn | — |
| 93 | `websocket-client` | 1.9.0 | Apache-2.0 | L | 間接依存 | chromadb | chromadb 経由のみ |
| 94 | `websockets` | 16.0 | BSD-3-Clause | E | 間接依存 | uvicorn | — |
| 95 | `yarl` | 1.24.2 | Apache-2.0 | L | 間接依存 | chromadb | chromadb 経由のみ |

---

## 第 9 章　テストとの対応

本リポジトリのテストは、次の 3 か所に置かれている。

| 置き場所 | ファイル数 | テスト関数 | 実行ケース数 | 位置付け |
|---|---|---|---|---|
| `tests/` | 39（ほかに補助ファイル 3、README 2） | 348 | 868 | 推薦サービス（`src/tan_recommender/`）と、一部のスクリプト・設定例・スキーマ定義を対象とする pytest のテスト一式 |
| `tool/settings_ui/tests/` | 8 | 152 | 458 | 設定エディタ（4.14）のテスト。独立した uv プロジェクトの環境で実行する |
| `tool/lyric_vdb_builder/tests/` | 2（うち `__init__.py` 1） | 5 | 5 | DB 構築ツール（4.15）の埋め込み同期スクリプトのテスト。unittest 形式 |

「テスト関数」は `test_` で始まる関数（unittest 形式ではテストメソッド）の件数、「実行ケース数」は pytest の `--collect-only` で数えた、パラメータ化による展開後の件数である。

### 9.1 `tests/` のテスト

テスト数はテスト関数の件数、実行ケース数はパラメータ化による展開後の件数である。テストファイルは `tests/` からの相対パスで示す。

#### (1) 推薦の統括と候補検索

| テストファイル | 被検証モジュール | テスト数 | 実行ケース数 | 検証内容 |
|---|---|---|---|---|
| `unit/test_orchestrator.py` | `application/recommendation_v2/orchestrator.py` | 25 | 25 | 信頼度の算出、候補取得元の選択と縮退応答、検索件数と切詰め、再ランキングの配線、曲カタログへの登録、段階ごとの所要時間、介入時の除外と多様性制約 |
| `unit/test_retrieval.py` | `application/recommendation_v2/retrieval.py` | 22 | 23 | 補助関数、重複除去・並べ替え・切詰め、歌詞と音声の重み付き融合と音声失敗時の扱い、主 DB によるメタデータ補完、ジャンルの取得 |
| `unit/test_retrieval_context_builder_audio.py` | `application/recommendation_v2/profile.py` | 8 | 8 | 歌詞・音声の埋め込みの作成、音声失敗時の継続、音声の埋め込みのキャッシュ（同時要求で 1 回、失敗は保持しない、事前作成） |
| `unit/test_rag_query_builder.py` | `application/recommendation_v2/rag_query_builder.py` | 5 | 5 | 構造化した文脈の内容、LLM 無効時・API キーなし時に文脈をそのまま検索文とすること |
| `unit/test_audio_query_adapter.py` | `application/recommendation_v2/audio_query_adapter.py` | 2 | 2 | 目標効果ごとの音声検索文 |
| `unit/test_candidate_filter.py` | `application/recommendation_v2/filters.py` | 15 | 15 | アーティストごとの上限、再生済み曲の除外、介入中の多様性制約とその緩和 |
| `unit/test_stage_timing.py` | `application/recommendation_v2/stage_timing.py` | 6 | 6 | 段階ごとの所要時間の記録・累積・合計・ログ用文字列 |
| `unit/test_ab_bucketing.py` | `application/recommendation_v2/ab_bucketing.py`、`orchestrator.py` | 16 | 16 | A/B 割当ての再現性・独立性・比率、割当てキーの選択、音声検索の群の決定と記録 |
| `unit/test_query_snapshot.py` | `application/recommendation_v2/orchestrator.py`、`infrastructure/repositories/recommendation_query_snapshot_repository.py` | 5 | 5 | 問合せスナップショットの記録内容、記録の有無、DB 障害の握りつぶし |
| `unit/test_retrieval_snapshot.py` | `application/recommendation_v2/orchestrator.py`、`infrastructure/repositories/recommendation_retrieval_snapshot_repository.py` | 10 | 10 | 検索スナップショットの融合スコア内訳、音声の NULL と 0 の区別、順位、記録の有無、DB 障害の握りつぶし |
| `unit/test_audio_evaluation.py` | `application/recommendation_v2/audio_evaluation.py` | 8 | 11 | 歌詞のみと融合の比較指標、比較不能な標本の扱い、入力の検証 |
| `unit/test_audio_evaluation_cli.py` | `scripts/evaluate_audio_retrieval.py` | 5 | 7 | 読取り専用ストアでの検索と候補数、接続前の入力検証、コレクション利用不可時の失敗、保存済み結果からの再評価、入力ファイルの上書き防止 |
| `unit/test_audio_evaluation_export.py` | `scripts/export_audio_evaluation_samples.py` | 2 | 2 | 出力データが評価用モデルとして読めること、次元数不一致の拒否 |

#### (2) 再ランキングと効果学習、フィードバック

| テストファイル | 被検証モジュール | テスト数 | 実行ケース数 | 検証内容 |
|---|---|---|---|---|
| `unit/test_reranker.py` | `application/recommendation_v2/reranker.py` | 41 | 41 | 再ランキングの適用条件、嗜好による引上げとアーティスト除外、効果項・探索項、説明文、A/B 割当て、介入文脈による罰則と探索の抑制 |
| `unit/test_effect_scoring.py` | `application/recommendation_v2/effect_scoring.py` | 45 | 56 | ベースライン帯の統計と残差化、評価、時間減衰、縮小推定と層の代替、個人と全体の切替え、探索ボーナス、トレース |
| `unit/test_effect_score_service.py` | `application/recommendation_v2/effect_score_service.py`、`infrastructure/repositories/effect_score_repository.py`（`_as_list()` のみ） | 16 | 22 | ジャンル値の正規化、集計期間、トレース、再評価（replay）、設定値からのパラメータ変換と既定値 |
| `unit/test_effect_outcome_recorder.py` | `application/recommendation_v2/effect_outcome_recorder.py`、`infrastructure/repositories/track_effect_event_repository.py`（`event_key_for()`、`baseline_band_of()`）、`schemas/recommender_service_models.py` | 17 | 24 | イベントキーとベースライン帯の導出、`accepted`／`duplicate` の応答、保存失敗の伝播、効果結果の契約の検証 |
| `unit/test_feedback_recorder.py` | `application/recommendation_v2/feedback_recorder.py` | 3 | 3 | 操作履歴の追加、嗜好スコアの再計算、重複時の扱い、明細の記録 |
| `unit/test_feedback_compat.py` | `compatibility/api_compat/recommendation_service.py` | 3 | 5 | 操作種別からフィードバック種別への変換、`decide()` の委譲 |

#### (3) API（結合・契約・スモーク）

| テストファイル | 被検証モジュール | テスト数 | 実行ケース数 | 検証内容 |
|---|---|---|---|---|
| `contract/test_decide_contract.py` | `schemas/recommender_service_models.py` | 11 | 19 | `/decide` の要求・応答の契約（既定値、`candidate_source` の列挙値、介入文脈の範囲と語彙） |
| `integration/test_recommendations_api.py` | `app/main.py`、`compatibility/api_compat/recommendation_service.py`、`application/recommendation_v2/feedback_recorder.py` | 5 | 5 | `POST /v1/recommendations/decide`（判定処理は模擬）と `POST /v1/recommendations/feedback`（記録処理は模擬しない）。検証エラー時の 422 を含む |
| `integration/test_effect_outcome_api.py` | `app/main.py`、`schemas/recommender_service_models.py` | 7 | 15 | `POST /v1/recommendations/effect-outcome` の受付・重複・保存失敗時の 503・契約違反の 422、`GET /v1/debug/effect-outcomes` |
| `integration/test_effect_scores_api.py` | `app/main.py`、`application/recommendation_v2/effect_scoring.py` | 6 | 6 | `GET /v1/debug/effect-scores` の応答内容（層の内訳、パラメータ、トレース）と、判定処理を呼ばないこと |
| `integration/test_disabled_endpoints.py` | `app/main.py` | 3 | 3 | 外部パイプラインへ移管した 3 つのエンドポイントが 410 を返すこと |
| `integration/test_healthz.py` | `app/main.py` | 2 | 2 | ヘルスチェックとアプリケーションのタイトル |
| `smoke/test_imports.py` | `app/main.py` | 1 | 1 | アプリケーションの import 可否 |

#### (4) インフラ層・リポジトリ・設定

| テストファイル | 被検証モジュール | テスト数 | 実行ケース数 | 検証内容 |
|---|---|---|---|---|
| `unit/test_ai_providers.py` | `infrastructure/ai/openai_compatible_chat.py`、`openai_compatible_embedding.py` | 4 | 4 | OpenAI 互換の要求先と認証ヘッダー、埋め込みの並べ直し、次元数の不一致 |
| `unit/test_chroma_collection_config.py` | `infrastructure/vector_store/chroma_store.py` | 5 | 5 | コレクション設定の決定順、期待するメタデータと不一致の列挙 |
| `unit/test_chroma_model_consistency.py` | `infrastructure/vector_store/chroma_store.py` | 5 | 5 | 名前空間による絞込みと旧来の代替検索、次元数の検証、メタデータ不一致時の無効化、読取り専用時にコレクションを作成しないこと |
| `unit/test_token_repository.py` | `infrastructure/repositories/spotify_token_repository.py` | 6 | 6 | トークンの有効期限（30 秒の猶予）、DB 利用不可時のメモリへの退避 |
| `unit/test_track_effect_event_repository_queries.py` | `infrastructure/repositories/track_effect_event_repository.py` | 1 | 1 | デバッグ用集計 SQL の NULL パラメータの型変換（SQL 文の検証。DB 不要） |
| `unit/test_query_snapshot_schema_consistency.py` | `sql/schema.sql`、`alembic/versions/20260922_0003_query_snapshot.py`、`infrastructure/repositories/recommendation_query_snapshot_repository.py` | 1 | 1 | 問合せスナップショットのテーブル定義・マイグレーション・INSERT 文・行データクラスの列の一致 |
| `unit/test_retrieval_snapshot_schema_consistency.py` | `sql/schema.sql`、`alembic/versions/20260920_0002_retrieval_snapshot.py`、`infrastructure/repositories/recommendation_retrieval_snapshot_repository.py` | 3 | 3 | 検索スナップショットのテーブル定義・マイグレーション・INSERT 文・行データクラスの列の一致 |
| `unit/test_settings_metadata.py` | `infrastructure/settings.py`、`infrastructure/settings_meta.py`、`infrastructure/ai/factory.py` | 15 | 485 | 全設定項目（88 項目）の画面表示用メタデータ、例示値、環境変数名の一意性、A/B 比率の範囲 |
| `unit/test_local_model_settings.py` | `infrastructure/settings.py` | 2 | 2 | `LLM_*`・`EMBEDDING_*` と旧来の `OPENAI_*` の優先順位 |
| `unit/test_env_examples.py` | `.env.example`、`.env.local.example`、`.env.openai.example`、`scripts/gen_env_example.py`、`infrastructure/settings.py` | 4 | 6 | `.env.example` が生成結果と一致し値を持たないこと、設定例が既知のキーのみを使い検証に通ること |

#### (5) Spotify 連携・ダッシュボード・CLAP 埋め込みサービス

| テストファイル | 被検証モジュール | テスト数 | 実行ケース数 | 検証内容 |
|---|---|---|---|---|
| `unit/test_spotify_oauth.py` | `application/spotify_oauth.py` | 7 | 7 | `state` の 1 回限りの消費、認可 URL、再生用トークンの取得元の順位 |
| `unit/test_db_viewer_redaction.py` | `application/dashboard/db_viewer_service.py` | 2 | 2 | DB ビューアが Spotify トークンの列を伏字にすること |
| `unit/test_clap_embeddings_api.py` | `clap_service/api.py` | 4 | 4 | OpenAI 互換の埋め込み API、認証・モデル名・次元数の検証、ヘルスチェック、設定の代替 |
| 合計 | | 348 | 868 | |

#### (6) 補助ファイル

| ファイル | 内容 |
|---|---|
| `conftest.py` | `src/` を import パスに加える |
| `builders.py` | テストデータの生成関数（推薦要求、検索候補、再ランキング結果、フィードバック要求、ベクトル検索結果） |
| `pytest.ini` | pytest と asyncio の設定（`asyncio_mode = auto`） |
| `README.md`、`README.ja.md` | テストの概要と実行方法（中国語と日本語訳）。対応表に掲載されているのは 39 テストファイルのうち 11 ファイルである |

### 9.2 `tool/` 配下のテスト

#### (1) `tool/settings_ui/tests/`（設定エディタ）

`tool/settings_ui/pyproject.toml` の pytest 設定（`pythonpath = ["."]`、`testpaths = ["tests"]`）により、テストは `tool/settings_ui/` 直下のモジュールを直接 import する。`tan_recommender` パッケージはリポジトリルートを editable で導入したものを使う。

| テストファイル | 被検証モジュール | テスト数 | 実行ケース数 | 検証内容 |
|---|---|---|---|---|
| `test_env_file.py`（85 行） | `env_file.py`（読込み） | 8 | 33 | `.env` の解析結果からの元のファイルのバイト単位での再現（LF、CRLF、末尾改行なし、引用符などの標本）、値が python-dotenv の解釈と一致すること、ハッシュ、存在しないファイル、重複キー（最後の行が有効）・解析できない行・BOM・`=` のない行の報告 |
| `test_env_writer.py`（155 行） | `env_file.py`（書込み） | 17 | 58 | 特殊な値の読み戻しの一致、変数展開構文（`${...}`）の拒否、対象行のみの書換え（`export`、行末コメント、引用符内の `#` を保持）、複数行の値、重複キーは有効な最後の行のみ、大文字小文字を区別しない照合、削除、新しいキーの管理セクションへの追加、改行コード・BOM の保持 |
| `test_i18n.py`（132 行） | `i18n.py`、`field_text.py`、`schema.py`、`app.py` | 10 | 219 | 既定言語が日本語であること、全メッセージ（207 件）が全言語の文言を持ち差込み変数が一致すること、全グループ・全項目の表示文言、言語の切替えで文言以外が変わらないこと、検証結果・保存エラーが管理者の言語に従うこと、言語間で保存のロックを共有すること、言語ごとのページ |
| `test_p3.py`（280 行） | `checks.py`、`service.py` | 21 | 21 | 接続確認（失敗の結果化と秘密情報の伏字化、推薦サービス未起動時の警告、無効な機能のスキップ、LLM のモデル一覧との照合、埋め込みの次元数、Spotify のリダイレクト先、ローカル Chroma のディレクトリを作成しないこと、コレクションのメタデータ比較）、未保存の値での確認、プリセット（リポジトリの `.env.*.example`、秘密情報を消さない差分、未知の名前の拒否）、バックアップの一覧・復元・検証 |
| `test_rules.py`（207 行） | `rules.py` | 20 | 36 | 項目間の規則（音声検索と A/B の組合せ、CLAP モデル、再ランキングの重みの合計、LLM・埋め込みの API キーの代替、リモート LLM のキーなし、0 除算と負値）、実験の要約、検索モードの判定 |
| `test_save.py`（251 行） | `service.py`（保存）、`env_file.py` | 23 | 25 | 対象行のみの書換え、新しいキーのグループへの追加、削除と既定値への復帰、旧別名の置換、秘密情報を差分に出さないこと、DSN のパスワードの保持、エラーを生む変更・不正値・変数展開の阻止、高リスクの変更の確認、バックアップと監査ログ、外部での編集との競合、バックアップの間引き |
| `test_schema_and_app.py`（413 行） | `schema.py`、`app.py`、`service.py` | 27 | 37 | 画面定義（全項目をグループ順に 1 回ずつ、表示範囲、環境変数名、型の導出、値の文字列化）と、Gradio のイベント処理をブラウザなしで呼び出す試験（非公開設定、秘密情報を返さないこと、差分表示と保存、競合、依存項目と重みの連動、確認タブ、プリセット、復元、候補値、プレースホルダー、項目一覧） |
| `test_service.py`（238 行） | `service.py`（読込み） | 26 | 29 | 値の解決（既定値、`.env`、プロセスの環境変数の優先、大文字小文字、旧別名、代替値）、不正値・範囲外の検出、項目間規則、重大度順、秘密情報と DSN のパスワードの伏字化、近い名前の提案、外部キー、ファイルなし、重複・BOM・文字コードエラーの報告 |
| 合計 | | 152 | 458 | |

#### (2) `tool/lyric_vdb_builder/tests/`（DB 構築ツール）

| テストファイル | 被検証モジュール | テスト数 | 実行ケース数 | 検証内容 |
|---|---|---|---|---|
| `local_embedding_contract.py`（132 行） | `tool/lyric_vdb_builder/backend/scripts/sync_chroma_embeddings.py`（`load_settings()`、`embed_texts()`、`build_vector_id()`、`expected_collection_metadata()`、`validate_collection_metadata()`） | 5 | 5 | ローカル（Ollama）の埋め込み設定で OpenAI のキーを要求しないこと、旧来の `OPENAI_*` 設定を引き続き読めること、埋め込み要求に次元数を渡し応答を `index` の順に並べ直すこと、コレクション名でベクトル ID が変わること、厳格検証で異なるモデルのコレクションを拒否すること |
| `__init__.py`（1 行） | — | — | — | docstring のみ |

- ファイル名が `test_*.py` に一致しないため、pytest と `python -m unittest discover` の既定の検出対象にならない（`unittest discover -s tests` は 0 件となる）。モジュール名を指定して実行する必要がある（9.4 を参照）。
- `tool/lyric_vdb_builder/` の環境には pytest が導入されていない。
- 埋め込みクライアントは模擬クラスであり、DB・Chroma・埋め込みサービスへは接続しない。

### 9.3 テストから直接参照されていないモジュール

`src/tan_recommender/` の 57 モジュール（パッケージ宣言の `__init__.py` を除く）について、`tests/` 以下の import 文（`builders.py` を含む）で import されているかを機械的に調べた。import されているのは 33 モジュール、されていないのは次の 24 モジュールである。

| モジュール | 状況 |
|---|---|
| `app/schemas/dashboard_models.py` | 直接のテストはない。`app/main.py` の import 時に読み込まれるが、ダッシュボードの API（`GET /v1/debug/dashboard/summary`）のテストはない |
| `app/schemas/db_viewer_models.py` | 直接のテストはない。`test_db_viewer_redaction.py` が `DbViewerService.list_table_rows()` の応答として間接的に使用する。DB ビューアの API のテストはない |
| `app/schemas/effect_outcome_models.py`、`effect_score_models.py` | 直接のテストはない。`integration/test_effect_outcome_api.py`、`test_effect_scores_api.py` で API の応答モデルとして使用される |
| `app/schemas/spotify_sync_debug_models.py`、`app/schemas/track_feature_models.py`、`schemas/sync_models.py` | 直接のテストはない。`integration/test_disabled_endpoints.py` が 410 を返すエンドポイントへ要求本文を送るため、要求モデルの検証のみ実行される |
| `application/core/spotify_user_data_sync_service.py` | テストはない。`scripts/feature_builder_runner.py` から使用される |
| `application/dashboard/summary_service.py` | テストはない。`app/main.py` の import 時に生成されるのみである |
| `application/track_features/builder.py`、`providers.py`、`repository.py` | テストはない。`scripts/feature_builder_runner.py` から使用される |
| `application/recommendation_v2/rag_query_prompt.py` | 直接のテストはない。`rag_query_builder.py` がシステムプロンプトとして読み込むが、テストでは LLM を呼び出さないため、プロンプトの内容は検証されない |
| `clap_service/encoder.py` | テストはない。`test_clap_embeddings_api.py` は模擬のランタイムを使い、CLAP モデルの読込みと推論（`ClapTextEncoder`）は実行しない |
| `infrastructure/adapters/spotify_client.py` | テストはない。`SemanticRetriever` の生成時に生成されるが、テストでは模擬オブジェクトに置き換える。Spotify Web API への要求を検証するテストはない |
| `infrastructure/ai/protocols.py` | 直接のテストはない（型の定義のみ） |
| `infrastructure/db.py` | 直接のテストはない。リポジトリのテストは `get_engine` を置き換える。`integration/test_recommendations_api.py` のフィードバックのテスト 2 件は実際に `get_engine()` を呼ぶ |
| `infrastructure/repositories/feedback_event_repository.py` | テストはない。`test_reranker.py` では件数取得を模擬に置き換える |
| `infrastructure/repositories/main_music_catalog_repository.py` | テストはない。`test_retrieval.py` では模擬に置き換える |
| `infrastructure/repositories/recommendation_feedback_repository.py` | 直接のテストはない。`test_feedback_recorder.py` では模擬に置き換える。`integration/test_recommendations_api.py` のフィードバックのテストでは実際に呼ばれ、DB に接続できない場合は例外を握りつぶす |
| `infrastructure/repositories/track_catalog_repository.py` | テストはない。推薦の統括処理のテストでは登録処理を模擬に置き換える |
| `schemas/request_models.py`、`schemas/response_models.py` | 直接のテストはない。`schemas/recommender_service_models.py` が列挙型（`EmotionLabel`、`TargetEffect` など）と `MusicPreferences` を import しており、契約テスト等で間接的に使用される |
| `schemas/spotify_auth_models.py` | 直接のテストはない。`test_spotify_oauth.py` で `get_player_token()` の戻り値として使用される |

`src/tan_recommender/` 以外については、次のとおりである。
- `app/static/` の HTML（ダッシュボード、DB ビューア）のテストはない。
- `alembic/versions/` の `upgrade()`／`downgrade()` を実 DB に適用するテストはない。`test_query_snapshot_schema_consistency.py`、`test_retrieval_snapshot_schema_consistency.py` は 2 つのマイグレーションファイルの列定義を正規表現で読むのみである。
- `scripts/` のうちテストから読み込まれるのは `evaluate_audio_retrieval.py`、`export_audio_evaluation_samples.py`、`gen_env_example.py` の 3 ファイルのみである。

### 9.4 テストの実行方法

**`tests/`**：依存は `pyproject.toml` の `dev` の追加依存（`pytest>=8.0.0`、`pytest-asyncio>=0.23.0`）である。リポジトリのルートで次を実行する。

```powershell
.venv\Scripts\python.exe -m pytest tests
```

- `.venv\Scripts\pytest.exe tests` でも同じ 868 件が収集されることを確認した。`tests/pytest.ini` が設定ファイルとなるため、キャッシュ（`.pytest_cache`）は `tests/` 以下に作られる（`.gitignore` の対象）。
- `tests/README.md` には `pip install -e ".[dev]"` と `pytest tests/` が記載されている。リポジトリルートの `README.md` にはテストの実行方法の記載がない。

**`tool/settings_ui/tests/`**：`tool/settings_ui/` で次を実行する（`tool/settings_ui/README.md` の記載）。

```powershell
uv run --extra dev pytest
```

本書の作成時は、同じ環境の Python を直接指定して `tool\settings_ui\.venv\Scripts\python.exe -m pytest` を実行した。

**`tool/lyric_vdb_builder/tests/`**：README に実行方法の記載はない。本書の作成時は `tool/lyric_vdb_builder/` で次を実行した。

```powershell
.venv\Scripts\python.exe -m unittest tests.local_embedding_contract -v
```

### 9.5 本書作成時の実行結果

基準コミット `b3e4b37` で、本書の作成時（2026-10-16、Windows 11 Enterprise、Python 3.12.11、pytest 9.1.1、pytest-asyncio 1.4.0）に実行した結果を示す。リポジトリルートには `.env` が存在し、実行時には 127.0.0.1 の 5431（`.env` の DB）、8000（Chroma）、8080（LLM）、8091、11434、18090 番ポートで待ち受けているプロセスはなかった。リポジトリにファイルを残さないため、pytest は `-p no:cacheprovider` を付けて実行した。

| 対象 | 収集数 | 結果 | 実行時間 |
|---|---|---|---|
| `tests/` | 868 | 868 件成功、失敗 0（警告 1） | 163.06 秒（`--durations` を付けて再実行した 2 回目は 154.12 秒、同じく 868 件成功） |
| `tool/settings_ui/tests/` | 458 | 457 件成功、失敗 0、1 件を実行対象から除外（警告 1） | 118.62 秒 |
| `tool/lyric_vdb_builder/tests/` | 5 | 5 件成功 | 0.009 秒 |

版数 1.1 の未使用コード整理後の作業ツリーで 2026-11-10 に再実行した結果は、`tests/` が 893 件成功、`tool/settings_ui/tests/` が 459 件成功であった。整理の前後で `tests/` の成功件数に増減はない。

- `tests/` の警告は、`fastapi.testclient` の import 時の `StarletteDeprecationWarning`（`starlette.testclient` で `httpx` を使うことの非推奨）である。
- `tests/` で所要時間の長いテストは、いずれも `RecommendationOrchestrator` または `SemanticRetriever` を生成するテストまたはフィードバックの結合テストで、1 件あたり約 2〜4 秒であった（`test_orchestrator.py` の 2 件と `test_recommendations_api.py` のフィードバックの 2 件が約 4 秒）。これらの生成時には、`ChromaTrackVectorStore` が `.env` の `CHROMA_HOST` への接続を試みる。本書の作成時に Chroma が起動していない状態で `ChromaTrackVectorStore` を 1 回生成したところ、「Could not connect to a Chroma server」のエラーログを出して約 4 秒を要した。
- `tool/settings_ui/tests/` では、`test_schema_and_app.py::test_check_tab_reports_through_the_form` を `--deselect` で除外した。このテストは設定エディタの「すべて確認」の処理を呼び出し、DB・Chroma・LLM・歌詞の埋め込み・CLAP・Spotify 設定・推薦サービスの確認をすべて実行する。テスト用の `.env`（一時ディレクトリ）には `OPENAI_API_KEY` のダミー値以外の接続先がないため、コードを読んだ範囲では LLM と埋め込みの確認が既定値の `https://api.openai.com/v1`（`/models`、`/embeddings`）へ要求を送り得る。外部サービスへの接続を避けるため実行しなかった。
- `tool/settings_ui/tests/` の警告は、`test_p3.py::test_failures_become_results_and_are_redacted` で Alembic の設定読込み時に出る `DeprecationWarning`（`path_separator` の未指定）である。

### 9.6 テストの実行条件

| 項目 | 内容 |
|---|---|
| `.env` | `get_settings()` と `RecommenderCoreSettings` は、実行ディレクトリにかかわらずリポジトリルートの `.env` を読み込む（`_env_file=None` を指定するテストを除く）。`.env` がない場合は既定値で動作する。`AUDIO_RETRIEVAL_ENABLED=true` で `AUDIO_COLLECTION` が空、または `FUSION_WEIGHT_LYRICS` と `FUSION_WEIGHT_AUDIO` の合計が 1 でない場合は、`SemanticRetriever` の生成時に例外となり、`app/main.py` を import するテストを含む多数のテストが失敗する |
| 設定値の前提 | `test_candidate_filter.py` と、`test_orchestrator.py` の多様性制約のテストは、`RECOMMENDER_MAX_PER_ARTIST`、`RECOMMENDER_INTERVENTION_MAX_PER_ARTIST`、`RECOMMENDER_INTERVENTION_MAX_PER_GENRE` が既定値であることを前提とする（本書作成時の `.env` では `RECOMMENDER_MAX_PER_ARTIST=2`、ほかの 2 項目は未設定）。そのほかの推薦の統括処理のテストは、必要な設定値を `model_copy()` で上書きしている |
| PostgreSQL | 不要。ただし `integration/test_recommendations_api.py` のフィードバックのテスト 2 件は記録処理を模擬せず、`.env` の `DATABASE_URL` へ接続して `music_user_track_event` と `music_recommendation_feedback` への書込みを試みる。接続できない場合は警告ログを出して例外を握りつぶすため、期待結果は変わらない。接続できた場合は実際に行が書き込まれ、新規の場合は運転者 `driver_001` の `music_user_track_score` が再計算（削除と再挿入）される |
| Chroma | 不要。ただし `app/main.py` の import 時（推薦サービス、ダッシュボード、DB ビューアの生成）と、`RecommendationOrchestrator`・`SemanticRetriever` を生成するテスト（`test_ab_bucketing.py`、`test_feedback_compat.py`、`test_orchestrator.py`、`test_query_snapshot.py`、`test_retrieval.py`、`test_retrieval_snapshot.py`）では、`ChromaTrackVectorStore` が `.env` の `CHROMA_HOST` へ接続し、`get_or_create_collection()` を呼ぶ。接続できない場合は検索を無効にするのみで、期待結果は変わらない（検索処理は模擬に置き換えている）。接続できた場合、コレクションがなければ作成される。`CHROMA_HOST` が空の場合は `CHROMA_PERSIST_PATH`（既定 `./.chroma`）のローカル DB を開く |
| LLM | 不要。ただし `test_rag_query_builder.py::test_build_returns_raw_context_when_api_key_missing` は、LLM の接続先（`LLM_BASE_URL`、未設定なら `OPENAI_BASE_URL`）が `api.openai.com` を含まない場合、実際にチャット要求を送る。その際の認証ヘッダーには `LLM_API_KEY`（未設定なら `OPENAI_API_KEY`）の値が使われる。接続に失敗すると構造化した文脈をそのまま返すため成功するが、接続先の LLM が応答すると検索文が書き換わり、このテストは失敗する。本書作成時の `.env` では接続先が `http://127.0.0.1:8080/v1` で、待ち受けがなかった |
| 埋め込み・CLAP | 不要（埋め込みモデルはすべて模擬に置き換え、CLAP モデルは読み込まない） |
| Spotify | 不要。テストから Spotify Web API・アカウントサービスへの要求は発生しない（Spotify クライアントとトークン更新処理を模擬に置き換える） |
| 背景処理 | `TestClient` を `with` なしで使う。`app/main.py` に lifespan の定義はない |
| リポジトリ内のファイル | `tests/` は、`docs/evaluation/audio-retrieval-example.json`、`sql/schema.sql`、`alembic/versions/` の 2 ファイル、`scripts/` の 3 ファイル、`.env.example`、`.env.local.example`、`.env.openai.example` を読む。`docs/` は本書の対象外であるが、`test_audio_evaluation_cli.py` の 1 件はこのファイルがないと失敗する |
| ネットワーク | `tests/` は外部インターネットへの接続を前提としない。コードを読んだ範囲では、外部ホストへの要求が発生するのは、`.env` の DB・Chroma・LLM の接続先が外部ホストを指している場合に限られる。`tool/settings_ui/tests/` は、9.5 で除外した 1 件を除き、接続確認の対象を閉じたポート（`http://127.0.0.1:1`）、一時ディレクトリ、または模擬に置き換えている。ただし画面のイベント処理を呼び出すテスト（`test_schema_and_app.py` の一部）では、再読込み・保存の処理が推薦サービスの稼働確認として既定の `http://127.0.0.1:18090/healthz` への接続を試みる（ローカルのみ） |

---

## 付録 A　モジュール依存関係図

`src/tan_recommender/` のパッケージ単位の import 関係を示す。基準コミットのソースコード（版数 1.1 で削除したファイルに係る依存を除く）の import 文（`import`、`from … import`）を構文解析して機械的に抽出した（同一パッケージ内の import は省略。関数内の import も含む）。パッケージの単位は次のとおりとし、サブパッケージを持つディレクトリ直下のファイルは「（直下）」と表記する。

- `application（直下）`：`application/spotify_oauth.py`
- `infrastructure（直下）`：`infrastructure/settings.py`、`settings_meta.py`、`db.py`
- `app/main.py` は単独の単位とする（`app/__init__.py` は import を持たない）

```
 app/main.py ─┬─► compatibility/api_compat ──► application/recommendation_v2 ─┬─► infrastructure/ai
              ├─► application/recommendation_v2                              ├─► infrastructure/vector_store
              ├─► application（直下：spotify_oauth.py）                       ├─► infrastructure/adapters
              ├─► application/dashboard ──► infrastructure/vector_store      └─► infrastructure/repositories
              ├─► infrastructure/repositories
              └─► app/schemas ──► schemas
                       ▲
                       └── application/dashboard（上位層の app/schemas を参照）

 infrastructure/adapters ──► infrastructure/repositories ──► infrastructure（直下：settings・db）──► なし
 infrastructure/repositories ──► application/recommendation_v2（effect_scoring.py のみ。層の逆向き参照）
 infrastructure/ai、infrastructure/vector_store ──► infrastructure（直下）
 application/core、application/track_features ──► infrastructure/*（API サーバーからは呼び出されない）
 clap_service ──► なし（別プロセス。他のパッケージを import しない）
 scripts ──► application/*、infrastructure/*、schemas
 tests ──► app/main.py、application/*、compatibility、clap_service、infrastructure/*、schemas
```

| パッケージ | 依存先（import しているパッケージ） |
|---|---|
| `app/main.py` | `app/schemas`、`application（直下）`、`application/dashboard`、`application/recommendation_v2`、`compatibility/api_compat`、`infrastructure/repositories`、`schemas` |
| `app/schemas` | `schemas` |
| `compatibility/api_compat` | `application/recommendation_v2`、`schemas` |
| `application（直下）` | `infrastructure（直下）`、`infrastructure/repositories`、`schemas` |
| `application/recommendation_v2` | `infrastructure（直下）`、`infrastructure/adapters`、`infrastructure/ai`、`infrastructure/repositories`、`infrastructure/vector_store`、`schemas` |
| `application/core` | `infrastructure/adapters`、`infrastructure/repositories`、`schemas` |
| `application/dashboard` | `app/schemas`、`infrastructure（直下）`、`infrastructure/repositories`、`infrastructure/vector_store` |
| `application/track_features` | `infrastructure（直下）`、`infrastructure/ai`、`infrastructure/vector_store` |
| `infrastructure（直下）` | なし |
| `infrastructure/adapters` | `infrastructure（直下）`、`infrastructure/repositories` |
| `infrastructure/ai` | `infrastructure（直下）` |
| `infrastructure/repositories` | `application/recommendation_v2`、`infrastructure（直下）`、`schemas` |
| `infrastructure/vector_store` | `infrastructure（直下）` |
| `schemas` | なし |
| `clap_service` | なし |
| `scripts`（`scripts/*.py`） | `application/core`、`application/recommendation_v2`、`application/track_features`、`infrastructure（直下）`、`infrastructure/ai`、`infrastructure/vector_store`、`schemas` |
| `tests`（`tests/**/*.py`） | `app/main.py`、`application（直下）`、`application/dashboard`、`application/recommendation_v2`、`clap_service`、`compatibility/api_compat`、`infrastructure（直下）`、`infrastructure/ai`、`infrastructure/repositories`、`infrastructure/vector_store`、`schemas` |

- 層の逆向きの参照が 2 か所ある。①`infrastructure/repositories/effect_score_repository.py` が `application/recommendation_v2/effect_scoring.py` のデータ型を import する。②`application/dashboard/` が応答モデルとして `app/schemas/` を import する。循環 import にはなっていない（`effect_scoring.py` は `infrastructure/repositories` を import しない）。
- `application/recommendation_v2` から `application/core` への依存はない。`infrastructure/adapters` への依存は `retrieval.py` → `spotify_client.py`（楽曲情報の補完）である。
- `application/core`（`SpotifyUserDataSyncService`）と `application/track_features`（`TrackFeatureBuilderService`）は `app/main.py` から import されない。いずれも `scripts/feature_builder_runner.py` からのみ使用される。
- `clap_service` は `scripts/serve_clap_embeddings.py` が uvicorn に文字列（`"tan_recommender.clap_service.api:create_app"`）で渡して起動するため、import 文としては `tests`（`test_clap_embeddings_api.py`）からのみ参照される。
- 抽出に用いたスクリプトは文書作成時の作業用であり、本リポジトリには含まれない。
