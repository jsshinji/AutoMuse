# API Test

这是一个用于测试 Spotify、PostgreSQL、LRCLIB 和 Chroma Vector DB 的本地 Web 控制台项目。

后端使用 `FastAPI`，前端使用原生 `HTML/JS`，Python 依赖通过 `uv` 管理。

当前项目已经包含以下完整链路：

1. Spotify 授权与数据拉取
2. Spotify 歌单和曲目写入主库
3. 基于 LRCLIB 的歌词补充
4. `lyrics -> lyrics_chunks` 切块
5. 使用 Ollama/OpenAI-compatible Embedding 写入 Chroma
6. 将向量映射关系回写主库 `music.embeddings`

## 当前已实现

### 1. Dashboard 页面

访问 `/`，对应文件：

- `frontend/index.html`
- `frontend/app.js`

已实现功能：

1. Spotify 登录：`Authorization Code + PKCE`
2. Spotify token 刷新
3. Spotify 接口调用按钮
4. API 原始响应文本输出
5. Playlists 列表展示
6. Playlist items 列表展示
7. LRCLIB 测试区块

当前 Dashboard 中可用按钮：

#### Spotify

- `Login with Spotify`
- `Refresh Token`
- `recently_played`
- `saved_tracks`
- `playlists`
- `get items from Playlists`
- `top_tracks`
- `debug_scope_via_me`

说明：

- `debug_access_token` 按钮仍在页面上，但后端没有对应接口，当前不可用。

#### LRCLIB

- `list up songs`
  - 从主库中选出当前没有有效歌词的 songs
- `search lyrics records`
  - 调用 LRCLIB `/api/search`
  - 只搜索 `list up songs` 结果中的前 5 首，避免过度请求
  - 请求串行发送、间隔 300 ms，带 `User-Agent`（可用 `LRCLIB_USER_AGENT` 覆盖）；
    遇到 `429` / `503` 按 `Retry-After` 最多重试 3 次

### 2. DB Console 页面

访问 `/db`，对应文件：

- `frontend/db.html`
- `frontend/db.js`

当前已实现按钮：

- `Write Playlists Into Main DB`
- `Write Lyrics Into Main DB`
- `Build Lyrics Chunks`
- `Preview Current Main DB`
- `lyrics chunks check`

功能说明：

#### Write Playlists Into Main DB

使用当前 Spotify 会话：

1. 拉取用户 playlists
2. 最多处理前 10 个 playlist
3. 对每个 playlist 拉取尽可能完整的 items
4. 写入 PostgreSQL 主库 `music` schema

#### Write Lyrics Into Main DB

流程：

1. 从主库选择没有有效歌词的 songs
2. 优先处理 `unsearched`
3. 再轮转处理历史 `not_found`
4. 每次最多对前 5 首 song 调用 LRCLIB 搜索
5. 将命中的 `plainLyrics` / `syncedLyrics` 写入 `music.lyrics`
6. 未命中的 song 会写入 `status='not_found'`，避免永远卡死在同一批记录

#### Build Lyrics Chunks

复用脚本 `backend/scripts/build_lyrics_chunks.py`：

1. 从 `music.lyrics` 读取有歌词文本的记录
2. 优先使用 `synced_text`
3. 否则回退到 `plain_text`
4. 将歌词切分写入 `music.lyrics_chunks`

#### Preview Current Main DB

返回主库摘要信息，包括：

- 各核心表计数
- LRCLIB 状态统计：`fetched / not_found / unsearched`
- `ingest_runs`
- `playlists`
- `tracks`
- `playlist_items`

#### lyrics chunks check

显示 `music.lyrics_chunks` 顶部 25 条记录。

### 3. Vector DB Console 页面

访问 `/vector-db`，对应文件：

- `frontend/vector_db.html`
- `frontend/vector_db.js`

当前已实现按钮：

- `build embeddings`
- `peak DB`
- `main DB check`

功能说明：

#### build embeddings

复用脚本 `backend/scripts/sync_chroma_embeddings.py`：

1. 从主库 `music.lyrics_chunks` 读取待处理 chunk
2. 调用配置的 Embedding Provider（默认是本机 Ollama）
3. 写入 Chroma
4. 把映射关系回写主库 `music.embeddings`

#### peak DB

读取 Chroma 顶部 25 条记录，并显示：

- `vector_id`
- `document`
- `metadata`

#### main DB check

读取主库 `music.embeddings` 顶部 25 条记录，便于和 Chroma 交叉核对：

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

## 当前后端接口

主入口文件：`backend/app/main.py`

### 页面路由

- `GET /`
- `GET /db`
- `GET /vector-db`
- `GET /healthz`

### Spotify 认证

- `GET /auth/spotify/status`
- `GET /auth/spotify/login`
- `GET /auth/spotify/callback`
- `POST /auth/spotify/refresh`

### Spotify 数据接口

- `GET /api/spotify/recently-played`
- `GET /api/spotify/saved-tracks`
- `GET /api/spotify/me`
- `GET /api/spotify/playlists`
- `GET /api/spotify/top-tracks`
- `GET /api/spotify/playlists/{playlist_id}/items`

### 主库相关接口

- `POST /api/db/write-playlists`
- `GET /api/db/preview`
- `GET /api/db/lyrics-chunks-preview`
- `GET /api/db/songs-without-lyrics`
- `POST /api/db/write-lyrics`
- `POST /api/db/build-lyrics-chunks`

### LRCLIB 相关接口

- `POST /api/lrclib/search-missing-lyrics`

### Vector DB 相关接口

- `POST /api/vector-db/build-embeddings`
- `GET /api/vector-db/preview`
- `GET /api/vector-db/main-db-preview`

## 主库结构概览

主库使用 PostgreSQL 16，当前业务核心 schema 为 `music`。

主要实体包括：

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

其中推荐链路核心关系为：

1. `songs`
2. `lyrics`
3. `lyrics_chunks`
4. `embeddings`
5. Chroma collection

## 目录结构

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

## 环境变量

根据 embedding provider 选择模板并复制为 `.env`：

```powershell
# 本地 Ollama
Copy-Item .env.local.example .env

# 或 OpenAI
Copy-Item .env.openai.example .env
```

通用默认模板仍保留为 `.env.example`。

当前 `.env.example` 已覆盖：

### 基础配置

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

说明：

- FastAPI 默认读取 `.env`
- `build_lyrics_chunks.py` 默认读取 `.env`
- `sync_chroma_embeddings.py` 默认也读取 `.env`
- `.env.local.example` 使用 Ollama `qwen3-embedding:4b`，维度为 `2560`
- `.env.openai.example` 使用 OpenAI `text-embedding-3-small`，维度为 `1536`
- 两种模型必须使用不同的 `CHROMA_COLLECTION`
- `.env.chroma` 仍会被 `.gitignore` 忽略，但当前推荐统一使用 `.env`

## 启动方式

### 1. 安装依赖

```powershell
uv sync
```

### 2. 启动 PostgreSQL

```powershell
docker compose -f docker-compose.postgres.yml up -d
```

当前配置：

- 容器名：`MainDB_postgres16`
- 端口：`5431:5431`
- PostgreSQL 内部监听端口：`5431`

### 3. 初始化主库

```powershell
uv run alembic -c backend/db/postgres/alembic.ini upgrade head
uv run alembic -c backend/db/postgres/alembic.ini current
```

当前工具迁移链只有一个初始版本 `20260824_0001`，用于从空数据库一次性
创建完整的 `music` schema，不支持旧 revision 原地升级。

### 4. 启动 Chroma

按 embedding provider 启动对应的 Chroma 实例，两者数据互不共享：

```powershell
# 本地 Ollama embedding（.env.local.example）
docker compose -f docker-compose.chroma.local.yml up -d

# 或 OpenAI embedding（.env.openai.example）
docker compose -f docker-compose.chroma.yml up -d
```

| compose 文件 | 用途 | 容器名 | 端口 | 数据卷 |
| --- | --- | --- | --- | --- |
| `docker-compose.chroma.local.yml` | 本地 LLM embedding（`qwen3-embedding:4b`） | `VectorDB_chroma_local` | `8100:8000` | `tool_chroma_local_data` |
| `docker-compose.chroma.yml` | OpenAI embedding（`text-embedding-3-small`） | `VectorDB_chroma` | `8000:8000` | `tool_chroma_data` |

`.env.openai.example` 默认连接本仓库的 `8000` 实例（`docker-compose.chroma.yml`，只含歌词向量），与部署说明一致；
使用混合或音频检索时，将本工具和推荐服务的 `CHROMA_PORT` 都改为 `audio_vdb_builder` 的 `8001` cosine 实例（与 `audio_v1` 同一实例）。

### 5. 启动 FastAPI

```powershell
uv run uvicorn backend.app.main:app --host 127.0.0.1 --port 8080 --reload
```

### 6. 打开页面

- Dashboard: `http://127.0.0.1:8080/`
- DB Console: `http://127.0.0.1:8080/db`
- Vector DB Console: `http://127.0.0.1:8080/vector-db`

## 独立脚本

### 1. 构建歌词 chunks

```powershell
uv run python backend/scripts/build_lyrics_chunks.py
```

常见参数：

```powershell
uv run python backend/scripts/build_lyrics_chunks.py --batch-size 50 --max-lyrics 500
uv run python backend/scripts/build_lyrics_chunks.py --force
```

### 2. 同步 embeddings 到 Chroma

```powershell
uv run python backend/scripts/sync_chroma_embeddings.py --batch-size 4 --max-batches 50
```

## 已知限制

1. `debug_access_token` 按钮当前没有对应后端接口。
2. LRCLIB 搜索目前每次只处理前 5 首 song，这是刻意限流设计。
3. 本地 embedding 依赖 Ollama `11434` 端口和已下载的
   `qwen3-embedding:4b`；建库流程不调用聊天模型。
4. 文档目录下部分旧 Markdown 文件存在历史编码问题，但不影响当前代码运行。

## 相关文档

- `docs/deploy_postgres_chroma_from_zero.md`
- `docs/DB/alembic_main_db_init.md`
- `docs/DB/chroma_embedding_sync.md`
- `docs/spotify_button_data_list.md`
- `docs/LRCLIB/LRCLIB.md`
