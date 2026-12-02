# API Test

Spotify、PostgreSQL、LRCLIB、Chroma Vector DB をテストするためのローカル Web コンソールプロジェクトです。

バックエンドは `FastAPI`、フロントエンドは素の `HTML/JS` で、Python の依存関係は `uv` で管理しています。

現在、本プロジェクトには以下の一連の処理がすべて含まれています：

1. Spotify の認可とデータ取得
2. Spotify のプレイリストと曲をメイン DB に書き込み
3. LRCLIB による歌詞の補完
4. `lyrics -> lyrics_chunks` のチャンク分割
5. Ollama/OpenAI 互換の Embedding を使った Chroma への書き込み
6. ベクトルの対応関係をメイン DB の `music.embeddings` に書き戻し

## 実装済みの機能

### 1. Dashboard ページ

`/` にアクセスします。対応するファイル：

- `frontend/index.html`
- `frontend/app.js`

実装済みの機能：

1. Spotify ログイン：`Authorization Code + PKCE`
2. Spotify トークンのリフレッシュ
3. Spotify API 呼び出しボタン
4. API の生レスポンステキストの出力
5. Playlists の一覧表示
6. Playlist items の一覧表示
7. LRCLIB テストセクション

現在 Dashboard で使用できるボタン：

#### Spotify

- `Login with Spotify`
- `Refresh Token`
- `recently_played`
- `saved_tracks`
- `playlists`
- `get items from Playlists`
- `top_tracks`
- `debug_scope_via_me`

補足：

- `debug_access_token` ボタンはページ上に残っていますが、対応するバックエンドのエンドポイントがないため、現在は使用できません。

#### LRCLIB

- `list up songs`
  - メイン DB から、現在有効な歌詞がない songs を抽出します
- `search lyrics records`
  - LRCLIB の `/api/search` を呼び出します
  - 過剰なリクエストを避けるため、`list up songs` の結果のうち先頭 5 曲のみを検索します
  - リクエストは 300 ms 間隔で逐次送信し、`User-Agent` を付与します（`LRCLIB_USER_AGENT` で上書き可）。
    `429` / `503` を受け取った場合は `Retry-After` に従って最大 3 回リトライします

### 2. DB Console ページ

`/db` にアクセスします。対応するファイル：

- `frontend/db.html`
- `frontend/db.js`

実装済みのボタン：

- `Write Playlists Into Main DB`
- `Write Lyrics Into Main DB`
- `Build Lyrics Chunks`
- `Preview Current Main DB`
- `lyrics chunks check`

機能説明：

#### Write Playlists Into Main DB

現在の Spotify セッションを使って：

1. ユーザーの playlists を取得します
2. 最大で先頭 10 個の playlist を処理します
3. 各 playlist について、できる限りすべての items を取得します
4. PostgreSQL メイン DB の `music` スキーマに書き込みます

#### Write Lyrics Into Main DB

処理の流れ：

1. メイン DB から有効な歌詞がない songs を選びます
2. `unsearched` を優先して処理します
3. 次に過去の `not_found` をローテーションで処理します
4. 1 回あたり最大で先頭 5 曲の song について LRCLIB を検索します
5. ヒットした `plainLyrics` / `syncedLyrics` を `music.lyrics` に書き込みます
6. ヒットしなかった song は `status='not_found'` として書き込み、同じレコード群でいつまでも止まらないようにします

#### Build Lyrics Chunks

スクリプト `backend/scripts/build_lyrics_chunks.py` を再利用します：

1. `music.lyrics` から歌詞テキストのあるレコードを読み込みます
2. `synced_text` を優先して使用します
3. ない場合は `plain_text` にフォールバックします
4. 歌詞を分割して `music.lyrics_chunks` に書き込みます

#### Preview Current Main DB

メイン DB の概要情報を返します。内容は次のとおりです：

- 各主要テーブルの件数
- LRCLIB の状態別集計：`fetched / not_found / unsearched`
- `ingest_runs`
- `playlists`
- `tracks`
- `playlist_items`

#### lyrics chunks check

`music.lyrics_chunks` の先頭 25 件を表示します。

### 3. Vector DB Console ページ

`/vector-db` にアクセスします。対応するファイル：

- `frontend/vector_db.html`
- `frontend/vector_db.js`

実装済みのボタン：

- `build embeddings`
- `peak DB`
- `main DB check`

機能説明：

#### build embeddings

スクリプト `backend/scripts/sync_chroma_embeddings.py` を再利用します：

1. メイン DB の `music.lyrics_chunks` から未処理の chunk を読み込みます
2. 設定された Embedding Provider（デフォルトはローカルの Ollama）を呼び出します
3. Chroma に書き込みます
4. 対応関係をメイン DB の `music.embeddings` に書き戻します

#### peak DB

Chroma の先頭 25 件を読み込み、次の項目を表示します：

- `vector_id`
- `document`
- `metadata`

#### main DB check

メイン DB の `music.embeddings` の先頭 25 件を読み込み、Chroma との突き合わせに使えるようにします：

- `chunk_id`
- `vector_id`
- `vector_store`
- `vector_namespace`
- `model_name`
- `model_version`
- `prompt_version`
- `status`
- `song_title`
- `primary_artist_text`

## 現在のバックエンドエンドポイント

メインのエントリファイル：`backend/app/main.py`

### ページルート

- `GET /`
- `GET /db`
- `GET /vector-db`
- `GET /healthz`

### Spotify 認証

- `GET /auth/spotify/status`
- `GET /auth/spotify/login`
- `GET /auth/spotify/callback`
- `POST /auth/spotify/refresh`

### Spotify データ API

- `GET /api/spotify/recently-played`
- `GET /api/spotify/saved-tracks`
- `GET /api/spotify/me`
- `GET /api/spotify/playlists`
- `GET /api/spotify/top-tracks`
- `GET /api/spotify/playlists/{playlist_id}/items`

### メイン DB 関連エンドポイント

- `POST /api/db/write-playlists`
- `GET /api/db/preview`
- `GET /api/db/lyrics-chunks-preview`
- `GET /api/db/songs-without-lyrics`
- `POST /api/db/write-lyrics`
- `POST /api/db/build-lyrics-chunks`

### LRCLIB 関連エンドポイント

- `POST /api/lrclib/search-missing-lyrics`

### Vector DB 関連エンドポイント

- `POST /api/vector-db/build-embeddings`
- `GET /api/vector-db/preview`
- `GET /api/vector-db/main-db-preview`

## メイン DB の構造概要

メイン DB は PostgreSQL 16 を使用しており、現在の業務の中心となるスキーマは `music` です。

主なエンティティ：

- `ingest_runs`
- `spotify_users`
- `playlists`
- `songs`
- `albums`
- `artists`
- `tracks`
- `track_artists`
- `playlist_items`
- `lyrics`
- `lyrics_chunks`
- `embeddings`
- `enrichment_jobs`

このうち、推薦の処理系統における中核の関係は次のとおりです：

1. `songs`
2. `lyrics`
3. `lyrics_chunks`
4. `embeddings`
5. Chroma collection

## ディレクトリ構成

```text
backend/
  app/
    config.py
    db_store.py
    main.py
    spotify.py
  db/
    postgres/
      alembic.ini
      alembic/
      init/
  scripts/
    build_lyrics_chunks.py
    sync_chroma_embeddings.py
docker-compose.postgres.yml
docker-compose.chroma.yml
docker-compose.chroma.local.yml
frontend/
  index.html
  app.js
  db.html
  db.js
  vector_db.html
  vector_db.js
  styles.css
docs/
```

## 環境変数

embedding provider に応じてテンプレートを選び、`.env` としてコピーします：

```powershell
# ローカル Ollama
Copy-Item .env.local.example .env

# または OpenAI
Copy-Item .env.openai.example .env
```

汎用のデフォルトテンプレートとして `.env.example` も引き続き残しています。

現在の `.env.example` がカバーしている内容：

### 基本設定

```env
APP_NAME=API Test
APP_HOST=127.0.0.1
APP_PORT=8080
SESSION_SECRET=replace-with-a-random-secret
```

### PostgreSQL

```env
PG_DSN=postgresql://music_app:music_app_pw@127.0.0.1:5431/music_reco
```

### Spotify

```env
SPOTIFY_CLIENT_ID=your_spotify_client_id
SPOTIFY_CLIENT_SECRET=your_spotify_client_secret
SPOTIFY_REDIRECT_URI=http://127.0.0.1:8080/auth/spotify/callback
SPOTIFY_SCOPES=user-read-recently-played user-library-read playlist-read-private playlist-read-collaborative user-top-read
```

### Local Embedding / Chroma

```env
EMBEDDING_PROVIDER=openai_compatible
EMBEDDING_BASE_URL=http://127.0.0.1:11434/v1
EMBEDDING_API_KEY=ollama
EMBEDDING_MODEL=qwen3-embedding:4b
EMBEDDING_MODEL_VERSION=local-v1
EMBEDDING_PROMPT_VERSION=lyrics-v1
EMBEDDING_DIMENSIONS=2560
EMBEDDING_TIMEOUT_SECONDS=120

CHROMA_HOST=127.0.0.1
CHROMA_PORT=8100
CHROMA_COLLECTION=music_lyrics_qwen3_embedding_4b_local_v1_lyrics_v1
CHROMA_NAMESPACE=default
VECTOR_STORE=chroma
VECTOR_COLLECTION_STRICT_VALIDATION=true

EMBED_PURPOSE=lyrics_semantic
EMBEDDING_BATCH_SIZE=4
EMBED_MAX_BATCHES=50
LOG_LEVEL=INFO
```

補足：

- FastAPI はデフォルトで `.env` を読み込みます
- `build_lyrics_chunks.py` もデフォルトで `.env` を読み込みます
- `sync_chroma_embeddings.py` もデフォルトで `.env` を読み込みます
- `.env.local.example` は Ollama の `qwen3-embedding:4b` を使用し、次元数は `2560` です
- `.env.openai.example` は OpenAI の `text-embedding-3-small` を使用し、次元数は `1536` です
- 2 つのモデルには別々の `CHROMA_COLLECTION` を使用する必要があります
- `.env.chroma` は引き続き `.gitignore` で無視されますが、現在は `.env` に統一することを推奨しています

## 起動方法

### 1. 依存関係のインストール

```powershell
uv sync
```

### 2. PostgreSQL の起動

```powershell
docker compose -f docker-compose.postgres.yml up -d
```

現在の設定：

- コンテナ名：`MainDB_postgres16`
- ポート：`5431:5431`
- PostgreSQL 内部の待ち受けポート：`5431`

### 3. メイン DB の初期化

```powershell
uv run alembic -c backend/db/postgres/alembic.ini upgrade head
uv run alembic -c backend/db/postgres/alembic.ini current
```

現在、このツールのマイグレーションチェーンには初期リビジョン `20260824_0001` のみがあり、空のデータベースから
`music` スキーマ全体を一度に作成するためのものです。旧リビジョンからのインプレースアップグレードには対応していません。

### 4. Chroma の起動

embedding provider に応じて対応する Chroma インスタンスを起動します。両者のデータは共有されません：

```powershell
# ローカル Ollama embedding（.env.local.example）
docker compose -f docker-compose.chroma.local.yml up -d

# または OpenAI embedding（.env.openai.example）
docker compose -f docker-compose.chroma.yml up -d
```

| compose ファイル | 用途 | コンテナ名 | ポート | データボリューム |
| --- | --- | --- | --- | --- |
| `docker-compose.chroma.local.yml` | ローカル LLM の embedding（`qwen3-embedding:4b`） | `VectorDB_chroma_local` | `8100:8000` | `tool_chroma_local_data` |
| `docker-compose.chroma.yml` | OpenAI の embedding（`text-embedding-3-small`） | `VectorDB_chroma` | `8000:8000` | `tool_chroma_data` |

`.env.openai.example` はデプロイ手順と同じく、デフォルトで本リポジトリの `8000` インスタンス（`docker-compose.chroma.yml`、歌詞ベクトルのみ）に接続します。
混合検索または音声検索を使う場合は、本ツールと推薦サービスの `CHROMA_PORT` を両方とも `audio_vdb_builder` の `8001` cosine インスタンス（`audio_v1` と同じインスタンス）に変更します。

### 5. FastAPI の起動

```powershell
uv run uvicorn backend.app.main:app --host 127.0.0.1 --port 8080 --reload
```

### 6. ページを開く

- Dashboard: `http://127.0.0.1:8080/`
- DB Console: `http://127.0.0.1:8080/db`
- Vector DB Console: `http://127.0.0.1:8080/vector-db`

## 単体で実行するスクリプト

### 1. 歌詞 chunks の構築

```powershell
uv run python backend/scripts/build_lyrics_chunks.py
```

よく使う引数：

```powershell
uv run python backend/scripts/build_lyrics_chunks.py --batch-size 50 --max-lyrics 500
uv run python backend/scripts/build_lyrics_chunks.py --force
```

### 2. embeddings を Chroma に同期

```powershell
uv run python backend/scripts/sync_chroma_embeddings.py --batch-size 4 --max-batches 50
```

## 既知の制限事項

1. `debug_access_token` ボタンには現在、対応するバックエンドのエンドポイントがありません。
2. LRCLIB の検索は現在 1 回あたり先頭 5 曲の song のみを処理します。これは意図的なレート制限の設計です。
3. ローカルの embedding は Ollama の `11434` ポートと、ダウンロード済みの
   `qwen3-embedding:4b` に依存します。DB 構築の処理ではチャットモデルを呼び出しません。
4. ドキュメントディレクトリ内の一部の古い Markdown ファイルには過去の文字コードの問題がありますが、現在のコードの動作には影響しません。

## 関連ドキュメント

- `docs/deploy_postgres_chroma_from_zero.md`
- `docs/DB/alembic_main_db_init.md`
- `docs/DB/chroma_embedding_sync.md`
- `docs/spotify_button_data_list.md`
- `docs/LRCLIB/LRCLIB.md`
