# prompt-generation-app

TAN 車載コンテキスト音楽推薦・見守りシステムのソースコードと文書です。本リポジトリはモノレポで、独立して動作する 2 つのサービスとそのツールを含みます。

## 構成

```text
prompt-generation-app/
├── mimamori/        制御サービス（旧 TAN_mimamori リポジトリ）
│   ├── backend/     FastAPI サービスとツール：判断、再生、フィードバック、再生観測、継続介入
│   ├── test/        テスト
│   └── docs/        仕様、操作ガイド、設計、契約
├── recommender/     推薦サービス（旧 TAN_recommender リポジトリ）
│   ├── src/         FastAPI サービス：検索、リランキング、Spotify OAuth。CLAP クエリベクトルサービスを含む
│   ├── tests/       テスト
│   ├── tool/        オフラインツール（それぞれ独立した uv プロジェクト）
│   │   ├── lyric_vdb_builder/   メイン楽曲DBと歌詞ベクトルDBの構築
│   │   ├── audio_vdb_builder/   音声ベクトルDBの構築
│   │   └── settings_ui/         推薦サービスの .env 設定画面
│   └── docs/        仕様、デプロイ、アーキテクチャ
├── UI/              車載画面と展示会デモ（M4：録画・待機ループ・起動スクリプトを実装、実録シナリオと現地リハーサルは未実施。文書は中国語）
│   ├── web/         フロントエンド：車載画面、解説画面、オペレーター画面（React + Vite）
│   ├── server/      集約サービス（BFF）：イベント配信、ライブ／リプレイ切り替え（FastAPI）
│   ├── scenarios/   展示会用のリプレイシナリオ
│   └── docs/        要件、アーキテクチャ、画面仕様、展示会モード、設計判断
└── docs/            リポジトリ全体に関する記録
```

| ディレクトリ | 役割 | 入口となる文書 |
|---|---|---|
| [mimamori/](mimamori/docs/README.md) | 運転コンテキストを受け取り、音楽による介入の要否を判断し、推薦サービスから候補曲を取得して再生を実行し、効果を返します | [文書索引](mimamori/docs/README.md)、[操作ガイド](mimamori/docs/guides/operation_guide_jp.md) |
| [recommender/](recommender/README.md) | コンテキストに応じて候補曲を返します：歌詞の意味検索、オプションの音声検索、個人化と効果によるリランキング | [README](recommender/README.md)、[文書索引](recommender/docs/README.md)、[デプロイ手順](recommender/docs/operations/deployment.ja.md) |
| [UI/](UI/README.md) | 日常利用の車載画面と、展示会向けの解説画面・リプレイ。Gradio のモック画面とプレイヤーテスト画面を置き換える予定です（M4 まで実装：プリセット起動・再生・フィードバック、解説画面の実データ表示、録画・待機ループ・起動スクリプト。実際の Spotify 再生は結合確認待ちのため、旧画面はまだ残しています） | [README](UI/README.md)、[文書索引](UI/docs/README.md) |

## 2 つのサービスの関係

```text
運転コンテキスト / 緊張度 ──► mimamori backend (18080) ──HTTP──► recommender (18090) ──► PostgreSQL / Chroma
                                │  再生、観測、介入                 │  オプション：CLAP クエリサービス (8091)
                                └──────── 効果の結果を返送 ─────────┘
```

- 2 つのサービスは HTTP だけで通信し、互いのコードをインポートしません。mimamori は `mimamori/backend/.env` の `RECOMMENDER_BASE_URL`（既定 `http://127.0.0.1:18090`）で推薦サービスを指定します。
- インターフェース契約のモデルは 2 か所に複製されています。インターフェースを変更するときは両方を修正してください：`mimamori/backend/app/schemas/recommender_service_models.py` と `recommender/src/tan_recommender/schemas/recommender_service_models.py`。
- Spotify OAuth は推薦サービスが一括して処理します。

## 各プロジェクトは独立して動作します

各プロジェクトは固有の `pyproject.toml`、`uv.lock`、仮想環境、`.env` を持ちます。リポジトリのルートに共通の Python 環境はありません。

| プロジェクト | ディレクトリ | 設定ファイル |
|---|---|---|
| 制御サービス | `mimamori/backend/` | `mimamori/backend/.env` |
| 推薦サービス（CLAP クエリサービスを含む） | `recommender/` | `recommender/.env` |
| 歌詞DB構築ツール | `recommender/tool/lyric_vdb_builder/` | 同ディレクトリの `.env` |
| 音声ベクトルDB構築ツール | `recommender/tool/audio_vdb_builder/` | 同ディレクトリの `.env` |
| 設定画面 | `recommender/tool/settings_ui/` | `recommender/.env` を編集 |

`.env`、仮想環境、音声、データベースのデータは Git の管理対象外です。

## 起動順序

初回は、[推薦サービスのデプロイ手順](recommender/docs/operations/deployment.ja.md)に従ってデータベース、楽曲ライブラリ、ベクトルを準備してから、[mimamori の操作ガイド](mimamori/docs/guides/operation_guide_jp.md)に従って制御サービスを起動します。日常の起動：

1. データベースとモデルのコンテナ（推薦サービスのデプロイ手順 第 4 節）。
2. 音声検索を使う場合：CLAP クエリサービス（`recommender\clap_start.bat`）。
3. 推薦サービス：`recommender\recommender_start.bat`（`18090`）。
4. 制御サービス：`mimamori\backend\backend_start.bat`（`18080`）。
5. 必要に応じて：モック画面 `mimamori\backend\mock_event_trigger_ui.bat`（`17860`）、tension bridge、設定画面。
6. 車載画面・解説画面：`UI\server\server_start.bat`（`17870`）。初回は `UI\web` で `npm install` と `npm run build` が必要です（[UI/server の README](UI/server/README.md)）。他のサービスがなくても、リプレイで動作します。展示会では `UI\start.ps1` で、サーバーの自動再起動とキオスク表示まで一度に起動できます（[UI の README](UI/README.md)）。

基本デモだけの場合、制御サービスは推薦サービスやデータベースに接続せずに単独で動作します（操作ガイド 第 2 節）。

## テスト

```powershell
# 制御サービス
cd mimamori\backend
uv run --extra dev pytest ..\test

# 推薦サービス
cd recommender
uv run --extra dev pytest tests\unit

# UI 集約サービス
cd UI\server
uv run --extra dev pytest
```

ツールのテストはそれぞれのディレクトリで実行します。各ツールの説明を参照してください。

## サブプロジェクトの文書を読むときの約束

2 つのサブプロジェクトの文書は、それぞれが独立したリポジトリだった時期に書かれたものです。

- 文中の「リポジトリのルート」「本リポジトリ」は、**そのサブプロジェクトのディレクトリ**（`mimamori/` または `recommender/`）を指し、コマンドもそこで実行します。
- `TAN_mimamori/...`、`TAN_recommender/...` 形式のパスは、それぞれ `mimamori/...`、`recommender/...` に対応します。`TAN_mimamori`、`TAN_recommender` は 2 つのサービスの名称として引き続き使います。
- 日付付きの受入記録、計画、アーカイブ文書は、ディレクトリの変更に合わせて書き換えず、そのまま残しています。

統合の経緯と判断は [docs/monorepo-integration.md](docs/monorepo-integration.md) を参照してください。
