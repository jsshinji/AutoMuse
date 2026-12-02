# デプロイ手順

本書は、TAN Recommender を初めて導入するお客様向けに、実行環境のインストールから、設定、データベースの初期化、楽曲データの取り込み、ベクトルの構築、受入確認までの手順を説明します。

Windows 上の単一マシンにデプロイする構成を採用します。PostgreSQL、Chroma、ローカルモデルサービスは Docker 上で実行し、推薦サービスとデータベース構築ツールはホストマシン上で実行します。第 1～10 節の検索方式は歌詞の意味検索とし、`AUDIO_RETRIEVAL_ENABLED=false` に設定します。音声検索が必要な場合は、そのうえで第 11 節を実施します。

## 1. デプロイ前の準備

### 1.1 実行環境のインストール

1. Docker Desktop をインストールし、必要な仮想化機能と WSL 2 環境を有効にします。Docker Desktop を起動し、Linux コンテナを使用します。
2. `uv` をインストールして PowerShell を開き直し、`uv` が `PATH` に登録されていることを確認します。
3. 納品パッケージをデプロイ先ディレクトリ（例：`C:\deploy\prompt-generation-app`）にすべて展開します。推薦サービスはその中の `recommender\` ディレクトリにあります。設定ファイル、マイグレーションファイル、`uv.lock`、および `tool/lyric_vdb_builder/` ディレクトリ全体を保持してください。音声検索（第 11 節）を使う場合は、`tool/audio_vdb_builder/` ディレクトリも保持してください。

PowerShell でデプロイ先ディレクトリに移動し、必要なツールが利用できることを確認します。

```powershell
Set-Location C:\deploy\prompt-generation-app\recommender
docker version
docker compose version
uv --version
uv python install 3.12
```

`docker version` には、クライアントとサーバーの両方の情報が表示される必要があります。Python は 3.12 に統一し、`uv` でインストール・管理します。PostgreSQL クライアントを別途インストールする必要はありません。

初回インストールでは、Python、依存パッケージ、コンテナイメージのダウンロードにインターネット接続が必要です。ローカルモデル構成では、モデルのダウンロードも必要になります。構築ツールでデータを取り込む際には、Spotify と LRCLIB への接続が必要です。OpenAI 構成では、設定したモデル API へ継続的に接続する必要があります。

### 1.2 モデル構成の選択

いずれかの構成を選択し、以降の手順では対応する設定を使用します。

| 項目 | ローカルモデル構成 | OpenAI 構成 |
|---|---|---|
| チャットモデル | Ollama：`qwen3:4b-instruct` | `gpt-4.1` |
| 歌詞ベクトルモデル | Ollama：`qwen3-embedding:4b` | `text-embedding-3-small` |
| ベクトルの次元数 | 2560 | 1536 |
| Chroma のホスト側ポート | 8100 | 8000 |
| モデル API の認証情報 | ローカル用の仮の値 `ollama` | お客様の API Key |

ローカル構成では、チャットとベクトルの両方の API を Ollama で提供します。データベースと選択したモデルを同時に実行できるだけのメモリを Docker Desktop に割り当て、モデルファイルと楽曲データに必要なディスク容量を確保してください。必要なリソースは、お客様の楽曲数と同時リクエスト数に応じて受入確認を行います。

### 1.3 サービスのアドレスとポート

| サービス | ローカルアドレス | 用途 |
|---|---|---|
| PostgreSQL 16 | `127.0.0.1:5431` | 楽曲データ、認証情報、推薦へのフィードバック |
| Chroma | `127.0.0.1:8100` または `127.0.0.1:8000` | 歌詞ベクトルのインデックス |
| Ollama（ローカル構成） | `http://127.0.0.1:11434` | チャットおよびベクトルモデルの API |
| データベース構築ツール | `http://127.0.0.1:8080` | データの取り込みと管理 |
| 推薦サービス | `http://127.0.0.1:18090` | 推薦 API |

デプロイ前に、選択したポートが使用可能であることを確認します。ポートを変更する場合は、Compose のホスト側ポート、2 つの `.env` の接続先、および対応する起動コマンドを合わせて変更してください。Spotify コールバックに関係する場合は、アプリに登録したコールバック URL も更新します。

本書の「リポジトリのルート」「ルート」は、推薦サービスのディレクトリ `recommender\`（モノレポ `prompt-generation-app` のサブディレクトリ。旧 `TAN_recommender` リポジトリのルート）を指します。以下のコマンドは、特に指定がなければこのディレクトリで実行します。構築ツールのディレクトリに移動する場合は、`Push-Location` と `Pop-Location` で明示します。

## 2. プロジェクトの依存パッケージのインストール

推薦サービスとデータベース構築ツールの依存パッケージをインストールします。

```powershell
uv sync --locked --python 3.12

Push-Location .\tool\lyric_vdb_builder
uv sync --locked --python 3.12
Pop-Location
```

それぞれのディレクトリにある仮想環境とロックファイルを使用します。

## 3. 設定ファイルの作成

リポジトリのルートディレクトリと `tool/lyric_vdb_builder/` に、それぞれ `.env` を作成し、UTF-8 で保存します。本節の内容を記入し、OpenAI を使用する場合は、さらに 3.3 節の変更を適用してください。

### 3.1 推薦サービスの設定

ルートディレクトリの `.env`：

```env
DATABASE_URL=postgresql+asyncpg://music_app:music_app_pw@127.0.0.1:5431/music_reco

LLM_ENABLED=true
LLM_PROVIDER=ollama
LLM_BASE_URL=http://127.0.0.1:11434/v1
LLM_API_KEY=ollama
LLM_MODEL=qwen3:4b-instruct
LLM_TIMEOUT_SECONDS=30
LLM_TEMPERATURE=0.2
LLM_MAX_OUTPUT_TOKENS=200

EMBEDDING_PROVIDER=ollama
EMBEDDING_BASE_URL=http://127.0.0.1:11434/v1
EMBEDDING_API_KEY=ollama
EMBEDDING_MODEL=qwen3-embedding:4b
EMBEDDING_MODEL_VERSION=local-v1
EMBEDDING_PROMPT_VERSION=lyrics-v1
EMBEDDING_DIMENSIONS=2560
EMBEDDING_TIMEOUT_SECONDS=120
EMBEDDING_BATCH_SIZE=4

CHROMA_HOST=127.0.0.1
CHROMA_PORT=8100
CHROMA_COLLECTION=music_lyrics_qwen3_embedding_4b_local_v1_lyrics_v1
CHROMA_NAMESPACE=default
VECTOR_COLLECTION_STRICT_VALIDATION=true
AUDIO_RETRIEVAL_ENABLED=false
RETRIEVAL_SNAPSHOT_ENABLED=true

SPOTIFY_CLIENT_ID=
SPOTIFY_CLIENT_SECRET=
SPOTIFY_REDIRECT_URI=http://127.0.0.1:18090/v1/spotify/callback
SPOTIFY_SCOPE=streaming user-read-email user-read-private user-read-playback-state user-modify-playback-state user-read-recently-played user-library-read playlist-read-private playlist-read-collaborative user-top-read
SPOTIFY_MARKET=JP
```

### 3.2 データベース構築ツールの設定

`tool/lyric_vdb_builder/.env`：

```env
APP_NAME=TAN Music Data Manager
APP_HOST=127.0.0.1
APP_PORT=8080
SESSION_SECRET=replace-with-a-random-secret

PG_DSN=postgresql://music_app:music_app_pw@127.0.0.1:5431/music_reco

SPOTIFY_CLIENT_ID=
SPOTIFY_CLIENT_SECRET=
SPOTIFY_REDIRECT_URI=http://127.0.0.1:8080/auth/spotify/callback
SPOTIFY_SCOPES=user-read-recently-played user-library-read playlist-read-private playlist-read-collaborative user-top-read

EMBEDDING_PROVIDER=ollama
EMBEDDING_BASE_URL=http://127.0.0.1:11434/v1
EMBEDDING_API_KEY=ollama
EMBEDDING_MODEL=qwen3-embedding:4b
EMBEDDING_MODEL_VERSION=local-v1
EMBEDDING_PROMPT_VERSION=lyrics-v1
EMBEDDING_DIMENSIONS=2560
EMBEDDING_TIMEOUT_SECONDS=120
EMBEDDING_BATCH_SIZE=4

CHROMA_HOST=127.0.0.1
CHROMA_PORT=8100
CHROMA_COLLECTION=music_lyrics_qwen3_embedding_4b_local_v1_lyrics_v1
CHROMA_NAMESPACE=default
VECTOR_STORE=chroma
VECTOR_COLLECTION_STRICT_VALIDATION=true
EMBED_PURPOSE=lyrics_semantic
LOG_LEVEL=INFO
```

次のコマンドでランダムな値を生成し、`SESSION_SECRET` に設定します。

```powershell
uv run python -c "import secrets; print(secrets.token_urlsafe(32))"
```

**任意：データベースパスワードの変更。** デフォルトのパスワードは `music_app_pw` です。変更する必要がない場合は、本書の設定とマイグレーションコマンドをそのまま使用できます。独自のパスワードを使用する場合は、PostgreSQL を初めて起動する前に、`tool/lyric_vdb_builder/docker-compose.postgres.yml` の `POSTGRES_PASSWORD` をお客様のデプロイ用パスワードに変更してください。2 つの `.env` の接続文字列と第 5 節のマイグレーション用接続文字列も更新し、同じパスワードを使用します。接続文字列内の特殊文字は URL エンコードする必要があります。

単一マシンにデプロイする場合は、コンテナを起動する前に、PostgreSQL の Compose のポート公開設定を `127.0.0.1:5431:5431` に変更します。選択した Chroma の Compose では `127.0.0.1:8100:8000`（OpenAI 構成では `127.0.0.1:8000:8000`）に変更し、データベースへのアクセスを同じマシン内に限定してください。

`.env` に記入した実際のキーとパスワードはお客様が管理し、バージョン管理リポジトリにはコミットしないでください。

### 3.3 OpenAI 構成での変更項目

OpenAI を使用する場合は、上記の設定で次の項目を変更します。「両方」と記載した項目は、ルートディレクトリの `.env` と `tool/lyric_vdb_builder/.env` の両方を変更してください。

| 設定項目 | ファイル | 値 |
|---|---|---|
| `LLM_PROVIDER` | ルート | `openai` |
| `LLM_BASE_URL` | ルート | `https://api.openai.com/v1` |
| `LLM_API_KEY` | ルート | お客様の API Key |
| `LLM_MODEL` | ルート | `gpt-4.1` |
| `EMBEDDING_PROVIDER` | 両方 | `openai` |
| `EMBEDDING_BASE_URL` | 両方 | `https://api.openai.com/v1` |
| `EMBEDDING_API_KEY` | 両方 | お客様の API Key |
| `EMBEDDING_MODEL` | 両方 | `text-embedding-3-small` |
| `EMBEDDING_MODEL_VERSION` | 両方 | `openai-v1` |
| `EMBEDDING_DIMENSIONS` | 両方 | `1536` |
| `EMBEDDING_TIMEOUT_SECONDS` | 両方 | `30` |
| `EMBEDDING_BATCH_SIZE` | 両方 | `32` |
| `CHROMA_PORT` | 両方 | `8000` |
| `CHROMA_COLLECTION` | 両方 | `music_lyrics_openai_v1_lyrics_v1_cosine` |

その他の設定は本節の値を維持します。この構成では、本リポジトリに付属する Chroma インスタンスを使用します。

構築時と推薦検索時で、embedding provider、モデル、モデルバージョン、次元数、Prompt バージョン、Chroma インスタンス、collection、namespace を一致させる必要があります。チャットモデルは独立して設定できます。

### 3.4 Spotify アプリの設定

構築ツールで Spotify データを取り込む場合、または推薦サービスの Spotify 認証機能を使用する場合は、お客様の Spotify Developer App を用意し、Client ID と Client Secret を対応する `.env` に設定します。

使用するコールバック URL をアプリの設定に登録します。

| 用途 | コールバック URL |
|---|---|
| 構築ツールの認証 | `http://127.0.0.1:8080/auth/spotify/callback` |
| 推薦サービスの認証 | `http://127.0.0.1:18090/v1/spotify/callback` |

同じアプリを使用できますが、認証はそれぞれ行う必要があります。登録したコールバック URL は、`.env` の `SPOTIFY_REDIRECT_URI` と完全に一致させてください。

## 4. データベースとモデルサービスの起動

### 4.1 PostgreSQL と Chroma

ローカルモデル構成では、次を実行します。

```powershell
docker compose -f .\tool\lyric_vdb_builder\docker-compose.postgres.yml -f .\tool\lyric_vdb_builder\docker-compose.chroma.local.yml up -d
docker compose -f .\tool\lyric_vdb_builder\docker-compose.postgres.yml -f .\tool\lyric_vdb_builder\docker-compose.chroma.local.yml ps
Invoke-RestMethod http://127.0.0.1:8100/api/v2/heartbeat
```

OpenAI 構成では、次を実行します。

```powershell
docker compose -f .\tool\lyric_vdb_builder\docker-compose.postgres.yml -f .\tool\lyric_vdb_builder\docker-compose.chroma.yml up -d
docker compose -f .\tool\lyric_vdb_builder\docker-compose.postgres.yml -f .\tool\lyric_vdb_builder\docker-compose.chroma.yml ps
Invoke-RestMethod http://127.0.0.1:8000/api/v2/heartbeat
```

PostgreSQL の状態が `healthy` になるまで待ち、接続を確認します。

```powershell
docker exec MainDB_postgres16 pg_isready -h 127.0.0.1 -p 5431 -U music_app -d music_reco
Test-NetConnection 127.0.0.1 -Port 5431
```

それぞれ `accepting connections` と `TcpTestSucceeded: True` が返ることを確認します。Chroma の heartbeat API は成功レスポンスを返す必要があります。コンテナの初回起動では準備が整うまで時間がかかります。heartbeat リクエストが一時的に接続できない場合は、Chroma の起動完了後に再確認してください。

### 4.2 Ollama（ローカルモデル構成のみ）

```powershell
docker compose -f .\docker-compose.llm.yml up -d
docker compose -f .\docker-compose.llm.yml exec ollama ollama pull qwen3:4b-instruct
docker compose -f .\docker-compose.llm.yml exec ollama ollama pull qwen3-embedding:4b
docker compose -f .\docker-compose.llm.yml exec ollama ollama list
Invoke-RestMethod http://127.0.0.1:11434/v1/models
```

2 つのモデルのダウンロードが完了し、モデル一覧 API にアクセスできることを確認します。モデルファイルは Docker の名前付きボリューム `ollama_models` に保存されます。

## 5. データベースの初期化

主となる楽曲データベースと推薦サービスは、`music_reco` データベースを共有します。それぞれのマイグレーションコマンドを実行してください。

| マイグレーションの実行場所 | 作成する内容 | バージョン管理テーブル | 本納品版の想定 head |
|---|---|---|---|
| `tool/lyric_vdb_builder/` | `music` スキーマ：楽曲、プレイリスト、歌詞、ベクトルの対応関係など | `public.alembic_version` | `20260824_0001` |
| リポジトリのルート | `public.music_*`：推薦記録、フィードバック、認証情報、スナップショットなど | `public.alembic_version_recommender` | `20260922_0003` |

### 5.1 主となる楽曲データベースの初期化

構築ツールのマイグレーションコマンドは、環境変数から接続文字列を取得します。デフォルトのパスワードを使用する場合は、次のコマンドをそのまま実行できます。第 3 節でパスワードを変更した場合のみ、以下の接続文字列のパスワードも合わせて変更してください。

```powershell
Push-Location .\tool\lyric_vdb_builder
$env:ALEMBIC_DATABASE_URL = "postgresql+psycopg://music_app:music_app_pw@127.0.0.1:5431/music_reco"
try {
    uv run alembic -c backend/db/postgres/alembic.ini upgrade head
    uv run alembic -c backend/db/postgres/alembic.ini current
} finally {
    Remove-Item Env:ALEMBIC_DATABASE_URL
    Pop-Location
}
```

現在のバージョンが `20260824_0001 (head)` であることを確認します。

### 5.2 推薦サービス用テーブルの初期化

ルートディレクトリのマイグレーションは、同じディレクトリの `.env` から `DATABASE_URL` を自動的に読み込みます。

```powershell
uv run alembic upgrade head
uv run alembic current
```

現在のバージョンが `20260922_0003 (head)` であることを確認します。

### 5.3 データベース構造の確認

```powershell
docker exec MainDB_postgres16 psql -p 5431 -U music_app -d music_reco -c "SELECT 'data_tool' AS component, version_num FROM public.alembic_version UNION ALL SELECT 'recommender', version_num FROM public.alembic_version_recommender;"
docker exec MainDB_postgres16 psql -p 5431 -U music_app -d music_reco -c "\dt music.*"
docker exec MainDB_postgres16 psql -p 5431 -U music_app -d music_reco -c "\dt public.music_*"
```

`music` スキーマに `songs`、`tracks`、`lyrics`、`lyrics_chunks`、`embeddings` などのテーブルがあり、`public.music_*` が合計 9 個あることを確認します。この段階では業務データは未登録です。マイグレーションコマンドでは、テーブル構造のみが作成されます。

## 6. 楽曲データの取り込みとベクトルの構築

初回デプロイでは、検索可能な楽曲、歌詞、ベクトルを準備してから、実際の推薦結果の受入確認を行います。以下では、プロジェクトに付属するデータベース構築ツールでデータを準備します。推薦サービスは検索と推薦を担当します。

### 6.1 データベース構築ツールの起動

1 つの PowerShell ウィンドウで次を実行し、プロセスを起動したままにします。

```powershell
Push-Location .\tool\lyric_vdb_builder
uv run uvicorn backend.app.main:app --host 127.0.0.1 --port 8080
Pop-Location
```

`http://127.0.0.1:8080/` を開き、`Login with Spotify` をクリックします。楽曲データを取り込むお客様のアカウントで認証を完了してください。

### 6.2 楽曲と歌詞の取り込み

同じブラウザーで `http://127.0.0.1:8080/db` を開き、次の順序で操作します。

1. `Write Playlists Into Main DB` をクリックしてプレイリストと楽曲を取り込みます。`Write Saved Tracks Into Main DB` で保存済みの楽曲を取り込むこともできます。プレイリストの取り込みでは、1 回につき先頭から最大 10 個のプレイリストを処理します。
2. `Preview Current Main DB` をクリックし、楽曲が書き込まれていることを確認します。
3. `Write Lyrics Into Main DB` をクリックして LRCLIB から歌詞を取得します。このボタンは 1 回につき最大 5 曲を処理するため、書き込み結果を確認しながら複数回に分けて実行できます。
4. `Build Lyrics Chunks` をクリックして歌詞をチャンクに分割します。1 回につき最大 500 件の歌詞を処理するため、それを超える場合は複数回に分けて実行します。
5. `lyrics chunks check` をクリックし、空でない歌詞チャンクが存在することを確認します。

すべての楽曲で歌詞が取得できるとは限りません。受入確認用の楽曲データには、歌詞の取得とチャンク分割が完了し、Spotify track ID を持つ楽曲を少なくとも１つ含めてください。

### 6.3 ベクトルインデックスの構築

別の PowerShell ウィンドウを開き、リポジトリのルートディレクトリに移動します。次のコマンドは両方のモデル構成で使用でき、ルートディレクトリの `.env` にある embedding と Chroma の設定を使用します。

```powershell
uv run python .\scripts\rebuild_vector_index.py --batch-size 4 --max-batches 1
```

初回は少量のデータで検証します。このコマンドは collection を作成し、歌詞ベクトルを書き込むとともに、対応関係を `music.embeddings` に記録します。出力が次の条件を満たすことを確認してください。

- `processed` が 0 より大きい。
- `failed` が 0。
- `collection_count` が 0 より大きい。
- `embedding_dimensions` が選択した構成と一致する。

検証に成功したら、残りのデータを構築します。

```powershell
uv run python .\scripts\rebuild_vector_index.py --resume
```

少量データの検証で既にデータを書き込んでいるため、ここでは `--resume` を使用します。完了時に `failed=0`、`stopped_reason=no_candidates` であれば、未処理のチャンクは残っていません。

`http://127.0.0.1:8080/vector-db` を開き、`peak DB` と `main DB check` で Chroma のレコードと主データベースの対応関係を照合します。PostgreSQL は元の楽曲データを保存し、Chroma は歌詞から生成したインデックスを保存します。各ベクトルから `music.embeddings` を通じて歌詞チャンクを参照できるようにする必要があります。

## 7. 推薦サービスの起動

データベースとベクトルの構築が完了したら、新しい PowerShell ウィンドウでリポジトリのルートディレクトリに移動し、次を実行します。

```powershell
uv run uvicorn tan_recommender.app.main:app --host 127.0.0.1 --port 18090
```

このプロセスは起動状態を維持してください。サービスはルートディレクトリの `.env` を読み込み、Chroma から推薦候補を取得し、PostgreSQL から楽曲情報を取得します。

Spotify 認証機能を使用する場合は、ブラウザーで `http://127.0.0.1:18090/v1/spotify/login?driver_id=driver_001` を開き、認証を完了します。`driver_001` は受入確認用の識別子です。実際の連携では、業務側のドライバー識別子を使用してください。

## 8. デプロイの受入確認

別の PowerShell ウィンドウで、本節のコマンドを実行します。

### 8.1 プロセスとデータ接続の確認

```powershell
Invoke-RestMethod http://127.0.0.1:18090/healthz
Invoke-RestMethod http://127.0.0.1:18090/v1/debug/dashboard/summary
Invoke-RestMethod http://127.0.0.1:18090/v1/debug/chroma/rows
```

`/healthz` が `status=ok` を返せば、アプリケーションのプロセスが応答できています。データベースへの問い合わせが成功し、Chroma に検索可能なレコードが存在することも確認したうえで、以下の実際の推薦テストを行います。

### 8.2 推薦結果の確認

```powershell
$decideBody = @"
{
  "request_id": "req-deployment-check-001",
  "context_id": "ctx-deployment-check-001",
  "driver_id": "driver_001",
  "target_effect": "calm_down",
  "state_summary": {
    "emotion_label": "anxious",
    "emotion_score": 0.7,
    "fatigue_score": 0.2,
    "stress_score": 0.7,
    "heart_rate_bpm": 90
  },
  "driving_summary": {
    "road_type": "urban",
    "traffic_density": "moderate",
    "speed_kmh": 30,
    "continuous_drive_min": 25,
    "weather": "clear",
    "cabin_mode": "normal",
    "local_time": "18:00"
  }
}
"@
$decideResult = Invoke-RestMethod -Method Post -Uri http://127.0.0.1:18090/v1/recommendations/decide -ContentType "application/json; charset=utf-8" -Body $decideBody
$decideResult | ConvertTo-Json -Depth 10
```

受入確認では、楽曲 ID と表示情報を含む、空でない `recommendations` が返却される必要があります。`degraded`、`trace.fallback_reason`、および各処理段階の所要時間も確認してください。HTTP 200 または空のリストが返却されるだけでは、推薦に使用できる楽曲データが準備できていると判断されません。

### 8.3 フィードバックの書き込み確認

空でない推薦結果が取得したら、同じウィンドウで続けて次を実行します。

```powershell
$feedbackBody = @{
    recommendation_id = $decideResult.recommendation_id
    context_id = "ctx-deployment-check-001"
    driver_id = "driver_001"
    track_id = $decideResult.recommendations[0].track_id
    user_action = "accept"
    observe_at_sec = 30
    state_delta = @{
        heart_rate_bpm_delta = 0
        stress_score_delta = 0
        emotion_score_delta = 0
    }
} | ConvertTo-Json -Depth 5
Invoke-RestMethod -Method Post -Uri http://127.0.0.1:18090/v1/recommendations/feedback -ContentType "application/json; charset=utf-8" -Body $feedbackBody
```

初回の送信では `result=accepted`、同じフィードバックの再送では `result=duplicate` が返却されることを確認します。この手順では、受入確認用のフィードバックを 1 件書き込みます。ドライバーとコンテキストには、テスト用の識別子を使用してください。

Spotify 認証機能を使用する場合は、次も確認します。

```powershell
Invoke-RestMethod "http://127.0.0.1:18090/v1/spotify/status?driver_id=driver_001"
```

認証済みであれば `authorized=true` が返却されることを確認します。

### 8.4 受入確認の完了条件

- PostgreSQL と Chroma に接続でき、両方のデータベースマイグレーションが想定する head に到達している。
- 楽曲、歌詞チャンク、ベクトル、および主データベースの対応関係に有効なデータがある。
- 推薦サービスが空でない推薦を返し、応答時間がお客様の呼び出し元のタイムアウト設定に収まる。
- フィードバックを書き込め、再送時に冪等なレスポンスが返ってくる。
- Spotify 認証機能を使用する場合、認証状態を取得でき、推薦サービスの再起動後も、データベースから認証情報を読み込める。

API の全フィールドは、サービスの `http://127.0.0.1:18090/docs` と [API ガイド](../product/api-guide.ja.md)を参照してください。

## 9. 日常の起動とデータの保存

次回以降は、まず Docker Desktop を起動し、第 4 節で選択した構成の Compose 起動コマンドを実行します。データベースとモデルが利用可能であることを確認してから、第 7 節の推薦サービス起動コマンドを実行してください。構築ツールは、データの取り込みや管理が必要なときに起動します。

コンテナのデータは、Docker の名前付きボリュームに保存されます。

| 内容 | データボリューム |
|---|---|
| PostgreSQL | `tool_pgdata` |
| ローカル構成の Chroma | `tool_chroma_local_data` |
| OpenAI 構成の Chroma | `tool_chroma_data` |
| Ollama モデル | 現在の Compose プロジェクト内の `ollama_models` |

ホストマシン上のアプリケーションを停止するには、対応するウィンドウで `Ctrl+C` を押します。コンテナを停止するには、対応する Compose ファイルを指定して `stop` コマンドを使用できます。データボリュームは保持してください。データベースの初期化後に、同じデータをもう一度取り込む必要はありません。

バックアップには、PostgreSQL、Chroma のデータ、およびお客様の設定ファイルを含めます。楽曲を追加する際は、第 6 節に従って楽曲の取り込み、歌詞の取得、チャンク分割を行い、`--resume` で新しいチャンクのベクトルを書き込みます。ベクトルモデルを変更する場合は、新しい collection を使用し、構築側と推薦側の設定を合わせて変更してください。インデックスを再構築したうえで、受入確認を行います。

本書の起動コマンドはフォアグラウンドで実行されます。無人運用する場合は、お客様のプロセス管理またはシステム起動タスクに推薦サービスを登録し、作業ディレクトリをリポジトリのルートに設定して、標準出力とエラーログを保存してください。モデルとデータベースは、推薦サービスより先に利用可能な状態にする必要があります。

ローカルでの受入確認には、すべて `127.0.0.1` のアドレスを使用します。他のマシンから呼び出す場合は、お客様のネットワーク構成に合わせてサービスの待受アドレスとアクセス先を設定してください。外部にサービスを提供する場合、データベース、ベクトルデータベース、構築ツールのコンソール、および `/v1/debug/*` 管理 API へのアクセスは、管理用ネットワークに限定します。

## 10. デプロイ時の確認方法

| 現象 | 確認内容 |
|---|---|
| `docker version` にサーバー情報が表示されない | Docker Desktop が起動しているか、Linux コンテナエンジンが利用可能か |
| サービスがポートを使用できない | ポートが既に使用されていないか、Compose、`.env`、起動コマンドの設定が一致しているか |
| PostgreSQL に接続できない | コンテナのヘルス状態、5431 ポート、データベース名、アカウント、パスワード |
| Chroma の heartbeat リクエストが失敗する | 選択した Chroma コンテナが起動しているか、2 つの `.env` が対応するポートを使用しているか |
| ローカルモデルへのリクエストが失敗する | 2 つのモデルのダウンロードが完了しているか、モデル名が一致しているか、Docker のメモリが十分か |
| OpenAI モデルへのリクエストが失敗する | API Key、モデルへのアクセス権、API アドレス、ネットワーク接続 |
| Spotify 認証が失敗する | お客様のアプリの認証情報、アカウントのアクセス権、コールバック URL が正しいか |
| ベクトル構築で `processed=0` になる | 主データベースに空でない歌詞チャンクがあるか |
| collection の検証が失敗する | 両側の provider、モデル、バージョン、次元数、Prompt バージョン、collection が一致しているか |
| 推薦が空になる | ベクトル数、namespace、楽曲の対応関係、リクエストのフィルター条件、`trace.fallback_reason` |
| 推薦がタイムアウトする | モデルのコールドスタート、モデル API、Chroma、データベース問い合わせの所要時間、およびサービス側の各処理のタイムアウトと呼び出し元の全体の制限時間 |

コンテナのログを確認します。

```powershell
docker logs --tail 100 MainDB_postgres16
# 選択した構成に応じて、いずれか 1 行を実行
docker logs --tail 100 VectorDB_chroma_local
docker logs --tail 100 VectorDB_chroma
# ローカルモデル構成
docker compose -f .\docker-compose.llm.yml logs --tail 100 ollama
```

推薦サービスや構築ツールのエラーは、実行中のウィンドウ、またはお客様のプロセス管理ツールが保存したログで確認します。`.env` を変更したら、対応するホストマシン上のプロセスを再起動し、該当する受入確認の手順を再実行してください。

## 11. オプション：音声ベクトルDBと音声検索

第 1～8 節で構築するのは歌詞検索です。音楽の音響的な特徴で検索する場合は、さらに `tool/audio_vdb_builder/` で音声ベクトルDBを構築し、推薦サービスに含まれる CLAP クエリサービスを起動します。両者の役割は次のとおりです。

| 部分 | 場所 | 実行環境と設定 |
|---|---|---|
| 音声ベクトルDBの構築（オフライン、必要時に実行） | `tool/audio_vdb_builder/` | このディレクトリ自身の仮想環境、ロックファイル、`.env` |
| CLAP クエリベクトルサービス（常駐、推薦サービスが呼び出す） | ルートの `scripts/serve_clap_embeddings.py`（コードは `src/tan_recommender/clap_service/`） | ルートの仮想環境（`clap` の依存関係グループ）とルートの `.env` |

前提：第 5、6 節が完了し、メインDBに楽曲があること。お客様が 1 曲につき 25～35 秒の WAV / MP3 クリップを 1 ファイル用意していること。CLAP モデルは CPU のみで動作し、初回はモデルの重みをダウンロードするためネットワーク接続が必要です。

### 11.1 依存関係のインストール

```powershell
Push-Location .\tool\audio_vdb_builder
uv sync --locked --python 3.12 --extra text-eval --extra audio
Pop-Location
```

クエリサービスの依存関係は、11.4 の起動時に `uv run --extra clap` が自動的にインストールします。

### 11.2 構築ツールの設定

```powershell
Copy-Item .\tool\audio_vdb_builder\.env.example .\tool\audio_vdb_builder\.env
```

`tool/audio_vdb_builder/.env` に次の項目を記入し、それ以外はテンプレートの値のままにします。

```env
DATABASE_URL=postgresql+asyncpg://music_app:music_app_pw@127.0.0.1:5431/music_reco
CHROMA_HOST=127.0.0.1
CHROMA_PORT=8100
CHROMA_NAMESPACE=default
AUDIO_COLLECTION=audio_v1
LEDGER_SCHEMA=audio_vdb
```

- `DATABASE_URL` はルートの `.env` と同じ値です。ツールは `music` スキーマを読み取るだけで、同じデータベース内に `LEDGER_SCHEMA` で指定したビルド台帳用スキーマを自動的に作成します。使用するアカウントにはスキーマの作成権限が必要です。
- **音声コレクションは、歌詞コレクションと同じ Chroma インスタンスに置く必要があります。** `CHROMA_PORT` には今回のデプロイで使うインスタンスを指定します（ローカルモデル構成は `8100`、OpenAI 構成は `8000`）。この場合、ツールのディレクトリにある `docker-compose.chroma-cosine.yml` を起動する必要はありません。これは独立したインスタンス（`8001`）を別途起動するためのもので、そのインスタンスを使う場合は歌詞ベクトルも同じインスタンスに構築し、ルートと `tool/lyric_vdb_builder/` の 2 つの `.env` の `CHROMA_PORT` も `8001` に変更します。
- `CHROMA_NAMESPACE` はルートの `.env` と同じ値にします。

### 11.3 音声の準備と構築

音声を `tool/audio_vdb_builder/audio/` の直下に置きます。ファイル名をメインDBの楽曲 ID にするか、CSV で対応付けます。詳しい手順、期待される出力、トラブルシューティングは、ツールの[使用手順書](../../tool/audio_vdb_builder/docs/tutorial.ja.md)の手順 3～7 を参照してください。コマンドの概要：

```powershell
Push-Location .\tool\audio_vdb_builder
# 楽曲 ID 以外のファイル名がある場合：audio\tracks.csv を生成し、記入してから続行します
uv run --extra audio python scripts/generate_manifest.py --init-mapping
uv run --extra audio python scripts/generate_manifest.py
uv run --extra text-eval --extra audio python scripts/build_index.py --dry-run --report audio/build-plan.json
uv run --extra text-eval --extra audio python scripts/build_index.py --resume --report audio/build-report.json
Pop-Location
```

`generate_manifest.py` は `Manifest: PASS` または `WARN` を出力します。構築が正常終了すると、`audio/build-report.json` の `collection.verified_vector_count` が今回の楽曲数と一致します。

### 11.4 CLAP クエリサービスの設定と起動

ルートの `.env` に次の項目を追加または変更します。

```env
AUDIO_RETRIEVAL_ENABLED=true
AUDIO_EMBEDDING_PROVIDER=laion-clap
AUDIO_EMBEDDING_BASE_URL=http://127.0.0.1:8091/v1
AUDIO_EMBEDDING_API_KEY=
AUDIO_EMBEDDING_MODEL=laion/larger_clap_general
AUDIO_EMBEDDING_MODEL_VERSION=
AUDIO_EMBEDDING_DIMENSIONS=512
AUDIO_EMBEDDING_TIMEOUT_SECONDS=120
AUDIO_PROMPT_VERSION=v1
AUDIO_COLLECTION=audio_v1
FUSION_WEIGHT_LYRICS=0.5
FUSION_WEIGHT_AUDIO=0.5
```

`AUDIO_EMBEDDING_PROVIDER`、`_MODEL`、`_MODEL_VERSION`、`_DIMENSIONS`、`AUDIO_PROMPT_VERSION`、`AUDIO_COLLECTION` は、`tool/audio_vdb_builder/.env` の同名の項目と一致させる必要があります。一致しない場合、コレクションの厳密な検証に失敗します。2 つの融合の重みの合計は `1.0` でなければなりません。

新しい PowerShell ウィンドウでリポジトリのルートに移動し、起動してプロセスを実行したままにします（`clap_start.bat` をダブルクリックして起動することもできます）。

```powershell
uv run --extra clap python .\scripts\serve_clap_embeddings.py
```

サービスはルートの `.env` を読み込み、既定では `127.0.0.1:8091` で待ち受けます。このポートにバインドできない場合は、ルートの `.env` で `CLAP_SERVICE_PORT` を設定し、`AUDIO_EMBEDDING_BASE_URL` も合わせて変更します。別のウィンドウで確認します。

```powershell
Invoke-RestMethod http://127.0.0.1:8091/healthz
```

`status=ok`、`dimensions=512` が返ります。モデルは最初のベクトルリクエストで読み込まれ、1 分ほどかかります。

### 11.5 推薦サービスの再起動と受入確認

第 7 節の推薦サービスを再起動して新しい設定を読み込ませ、リポジトリのルートで次を実行します。

```powershell
uv run --env-file .env python .\scripts\smoke_audio_retrieval.py --target-effect refresh_up --limit 5
```

`results` が空でなく、各結果に `track_id` があることを確認します。このコマンドは音声の検索だけを確認し、チャットモデルは呼び出しません。その後、8.2 節の手順で推薦結果をもう一度確認します。

音声検索を無効にする場合は、ルートの `.env` の `AUDIO_RETRIEVAL_ENABLED` を `false` に戻し、推薦サービスを再起動します。音声ベクトルDBとクエリサービスは残しておいて構いません。

### 11.6 日常の運用とデータの保存

- 起動順序：第 4 節のコンテナ → CLAP クエリサービス → 推薦サービス。クエリサービスが利用できない場合、推薦サービスは自動的に歌詞だけの順位付けに切り替わります。
- 無人運用では、CLAP クエリサービスも推薦サービスと同様にプロセス管理の対象にし、作業ディレクトリをリポジトリのルートにします。
- 楽曲の追加：先に第 6 節の手順でメインDBに登録し、音声を `audio/` に追加して 11.3 を繰り返します（常に `--resume` を付けます。変更のない楽曲はスキップされます）。
- バックアップ：`tool/audio_vdb_builder/audio/`（音声、`tracks.csv`、`manifest.jsonl`。Git の管理対象外）、2 つの `.env`、PostgreSQL のビルド台帳スキーマ。音声ベクトルは歌詞ベクトルと同じ Chroma のデータボリュームに保存されます。
