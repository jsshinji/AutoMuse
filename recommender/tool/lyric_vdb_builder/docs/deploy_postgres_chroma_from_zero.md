# PostgreSQL + Chroma 从 0 部署说明

本文说明如何在当前项目中，从 0 启动主库 PostgreSQL 16 和 Chroma，并完成主库初始化、后端启动以及 embedding 同步。

适用目录：项目的 `tool/lyric_vdb_builder/` 目录。

## 目标

完成以下部署：

1. 启动 PostgreSQL 16
2. 使用 Alembic 初始化主库 schema
3. 启动 Chroma
4. 启动 FastAPI
5. 运行 `lyrics -> lyrics_chunks -> embeddings -> Chroma` 链路

## 前提条件

本机需要：

1. Docker Desktop
2. `docker compose`
3. `uv`
4. 已启动 Ollama，并已下载 `qwen3-embedding:4b`

## 关键文件

- PostgreSQL compose：`docker-compose.postgres.yml`
- Chroma compose（本地 Ollama embedding，`8100`）：`docker-compose.chroma.local.yml`
- Chroma compose（OpenAI embedding，`8000`）：`docker-compose.chroma.yml`
- Alembic 配置：`backend/db/postgres/alembic.ini`
- 主库 schema SQL：`backend/db/postgres/init/001_schema.sql`
- Alembic 初始版本：`backend/db/postgres/alembic/versions/20260824_0001_init_main_db.py`
- 歌词切块脚本：`backend/scripts/build_lyrics_chunks.py`
- embedding 同步脚本：`backend/scripts/sync_chroma_embeddings.py`
- 通用环境变量模板：`.env.example`
- 本地 Ollama 模板：`.env.local.example`
- OpenAI 模板：`.env.openai.example`

## 1. 准备环境变量

根据 embedding provider 选择一个模板：

```powershell
# 本地 Ollama（推荐）
Copy-Item .env.local.example .env

# 或 OpenAI
Copy-Item .env.openai.example .env
```

不要混用两个模板的模型、维度和 collection 配置。切换 provider 时必须使用
对应的模型专属 `CHROMA_COLLECTION`，并重新构建向量库。

至少确认以下变量：

```env
PG_DSN=postgresql://music_app:music_app_pw@127.0.0.1:5431/music_reco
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
EMBEDDING_BATCH_SIZE=4
```

如果要使用 Spotify 页面功能，还需要填写：

```env
SPOTIFY_CLIENT_ID=your_spotify_client_id
SPOTIFY_CLIENT_SECRET=your_spotify_client_secret
SPOTIFY_REDIRECT_URI=http://127.0.0.1:8080/auth/spotify/callback
```

## 2. 安装 Python 依赖

```powershell
uv sync
```

## 3. 启动 PostgreSQL 16

```powershell
docker compose -f docker-compose.postgres.yml up -d
```

当前配置：

- 容器名：`MainDB_postgres16`
- 宿主机端口：`5431`
- 容器内端口：`5431`
- `listen_addresses=*`

检查状态：

```powershell
docker ps --filter "name=MainDB_postgres16"
```

检查端口连通性：

```powershell
Test-NetConnection 127.0.0.1 -Port 5431
```

## 4. 初始化主库

执行 Alembic：

```powershell
uv run alembic -c backend/db/postgres/alembic.ini upgrade head
uv run alembic -c backend/db/postgres/alembic.ini current
```

期望版本：

```text
20260824_0001 (head)
```

当前只有这一个初始版本，负责从空数据库一次性创建完整 `music` schema。
它不处理任何旧 revision 的原地升级。

验证 schema：

```powershell
docker exec -it MainDB_postgres16 psql -p 5431 -U music_app -d music_reco -c "\dn"
docker exec -it MainDB_postgres16 psql -p 5431 -U music_app -d music_reco -c "\dt music.*"
```

至少应看到这些核心表：

- `songs`
- `lyrics`
- `lyrics_chunks`
- `embeddings`
- `enrichment_jobs`

## 5. 启动 Chroma

按 embedding provider 启动对应的实例，两者数据互不共享：

```powershell
# 本地 Ollama embedding（推荐）
docker compose -f docker-compose.chroma.local.yml up -d

# 或 OpenAI embedding
docker compose -f docker-compose.chroma.yml up -d
```

当前配置：

| compose 文件 | 用途 | 容器名 | 宿主机端口 | 容器内端口 |
| --- | --- | --- | --- | --- |
| `docker-compose.chroma.local.yml` | 本地 Ollama embedding | `VectorDB_chroma_local` | `8100` | `8000` |
| `docker-compose.chroma.yml` | OpenAI embedding | `VectorDB_chroma` | `8000` | `8000` |

检查状态：

```powershell
docker ps --filter "name=VectorDB_chroma"
```

可选健康检查：

```powershell
# 本地 Ollama embedding
curl http://127.0.0.1:8100/api/v2/heartbeat

# OpenAI embedding
curl http://127.0.0.1:8000/api/v2/heartbeat
```

## 6. 启动 FastAPI

```powershell
uv run uvicorn backend.app.main:app --host 127.0.0.1 --port 8080 --reload
```

打开页面：

- Dashboard：`http://127.0.0.1:8080/`
- DB Console：`http://127.0.0.1:8080/db`
- Vector DB Console：`http://127.0.0.1:8080/vector-db`

## 7. 写入主库基础数据

建议顺序：

1. 打开 Dashboard
2. 登录 Spotify
3. 点击 `playlists`
4. 点击 `get items from Playlists`
5. 进入 DB Console
6. 点击 `Write Playlists Into Main DB`
7. 点击 `Write Lyrics Into Main DB`
8. 点击 `Build Lyrics Chunks`

完成后，主库应已经具备：

- `songs`
- `tracks`
- `playlist_items`
- `lyrics`
- `lyrics_chunks`

## 8. 同步 embeddings 到 Chroma

执行：

```powershell
uv run python backend/scripts/sync_chroma_embeddings.py --batch-size 4 --max-batches 50
```

脚本会：

1. 从 `music.lyrics_chunks` 读取待处理 chunk
2. 通过 OpenAI-compatible 接口调用本机 Ollama embedding
3. upsert 到 Chroma
4. 把映射关系回写 `music.embeddings`

## 9. 验证结果

### 9.1 检查主库 embeddings

```powershell
docker exec -it MainDB_postgres16 psql -p 5431 -U music_app -d music_reco -c "SELECT status, count(*) FROM music.embeddings GROUP BY status ORDER BY status;"
```

### 9.2 检查 Web 页面

在 DB Console：

1. `Preview Current Main DB`
2. `lyrics chunks check`

在 Vector DB Console：

1. `build embeddings`
2. `peak DB`
3. `main DB check`

### 9.3 对账思路

核对：

- `music.embeddings.vector_id`
- `music.embeddings.chunk_id`
- Chroma `vector_id`
- Chroma metadata 中的 `chunk_id`

## 10. 常用运维命令

### 停止服务

```powershell
docker compose -f docker-compose.postgres.yml down
docker compose -f docker-compose.chroma.local.yml down
docker compose -f docker-compose.chroma.yml down
```

### 删除数据卷并重建

危险操作，会清空数据库和 Chroma 数据：

```powershell
docker compose -f docker-compose.postgres.yml down -v
docker compose -f docker-compose.chroma.local.yml down -v
docker compose -f docker-compose.chroma.yml down -v
```

### 重建主库 schema

推荐直接删除 PostgreSQL 数据卷并从空库重建：

```powershell
docker compose -f docker-compose.postgres.yml down -v
docker compose -f docker-compose.postgres.yml up -d
uv run alembic -c backend/db/postgres/alembic.ini upgrade head
```

## 11. 常见问题

### 11.1 PostgreSQL 连接失败

优先检查：

1. 容器是否启动
2. `PG_DSN` 是否正确
3. 端口 `5431` 是否可用
4. `Test-NetConnection 127.0.0.1 -Port 5431` 是否成功

### 11.2 Alembic 迁移失败

检查：

1. `uv sync` 是否完成
2. `backend/db/postgres/alembic.ini` 配置是否正确
3. PostgreSQL 是否已经启动

### 11.3 提示旧 revision 不存在或对象已经存在

当前迁移链不兼容旧 revision，也不接管已经初始化过的 schema。开发环境直接删除
PostgreSQL 数据卷，从空库重新执行唯一初始迁移：

```powershell
docker compose -f docker-compose.postgres.yml down -v
docker compose -f docker-compose.postgres.yml up -d
uv run alembic -c backend/db/postgres/alembic.ini upgrade head
```

### 11.4 Ollama embedding 调用失败

检查：

1. `http://127.0.0.1:11434` 是否可访问
2. `ollama list` 是否存在 `qwen3-embedding:4b`
3. `EMBEDDING_BASE_URL`、`EMBEDDING_MODEL` 和维度是否正确

必要时减小批量：

```powershell
uv run python backend/scripts/sync_chroma_embeddings.py --batch-size 2 --max-batches 1
```

### 11.5 Chroma 写入失败

检查：

1. `CHROMA_HOST`
2. `CHROMA_PORT`
3. 本地 Ollama embedding 用 `docker compose -f docker-compose.chroma.local.yml up -d`（`8100`），
   OpenAI embedding 用 `docker compose -f docker-compose.chroma.yml up -d`（`8000`）

### 11.6 embeddings 中大量 `failed`

先查最近错误：

```sql
SELECT id, chunk_id, metadata->>'error' AS error
FROM music.embeddings
WHERE status = 'failed'
ORDER BY updated_at DESC
LIMIT 20;
```

修复后直接重跑同步脚本即可，写入是幂等的。
