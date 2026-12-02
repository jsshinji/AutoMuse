# 数据库对外交接说明

本文用于把当前项目中的两套数据库交给其他项目接入时，明确需要提供给对方工程师的基本信息，以及推荐的读取、写入、维护方法。

适用对象：

1. 需要直接连接 PostgreSQL 主库的工程师
2. 需要直接连接 Chroma Vector DB 的工程师
3. 需要同时读写主库和 Vector DB，并保持两边映射一致的工程师

---

## 1. 需要告知对方的最小信息

### 1.1 PostgreSQL 主库

至少要提供：

1. 连接地址
2. 端口
3. 数据库名
4. 用户名
5. 密码
6. schema 名称
7. 只读还是可写权限
8. 是否允许建表 / 改表 / 跑 migration

当前项目默认值：

```env
PG_DSN=postgresql://music_app:music_app_pw@127.0.0.1:5431/music_reco
```

关键信息拆开后是：

- Host: `127.0.0.1`
- Port: `5431`
- Database: `music_reco`
- User: `music_app`
- Schema: `music`

### 1.2 Chroma Vector DB

至少要提供：

1. Chroma host
2. Chroma port
3. collection 名称
4. namespace 规则
5. 向量模型名
6. 模型版本
7. prompt/version 规则
8. `vector_id` 生成规则

当前项目默认值：

```env
CHROMA_HOST=127.0.0.1
CHROMA_PORT=8100
CHROMA_COLLECTION=music_lyrics_qwen3_embedding_4b_local_v1_lyrics_v1
CHROMA_NAMESPACE=default
VECTOR_STORE=chroma
EMBEDDING_PROVIDER=openai_compatible
EMBEDDING_BASE_URL=http://127.0.0.1:11434/v1
EMBEDDING_MODEL=qwen3-embedding:4b
EMBEDDING_MODEL_VERSION=local-v1
EMBEDDING_PROMPT_VERSION=lyrics-v1
EMBEDDING_DIMENSIONS=2560
```

### 1.3 主库和 Vector DB 的映射规则

这是最关键的交接信息，必须明确告诉对方：

1. 主库是事实源
2. Chroma 是派生索引
3. 主库通过 `music.embeddings` 记录和 Chroma 的映射关系
4. 当前最小向量单位不是 `song`，而是 `lyrics_chunk`

也就是说：

```text
song -> lyrics -> lyrics_chunk -> embedding row -> chroma vector
```

---

## 2. 需要提供的主库结构信息

### 2.1 推荐对外说明的核心表

不是所有表都要详细介绍，但至少要告诉对方这些表的用途：

#### `music.songs`

规范化歌曲实体。
同一首歌的不同 Spotify track 版本，会尽量归并到同一个 `song`。

对方工程师应知道：

- 主键：`id`
- 业务含义：歌曲规范实体
- 主要字段：
  - `title`
  - `primary_artist_text`
  - `duration_ms`
  - `isrc`
  - `canonical_key`

#### `music.tracks`

Spotify track 实体。
和 `songs` 是多版本映射关系的入口。

主要字段：

- `spotify_track_id`
- `song_id`
- `name`
- `spotify_album_id`
- `duration_ms`
- `popularity`
- `isrc`

#### `music.playlists`

Spotify 播放列表主数据。

主要字段：

- `spotify_playlist_id`
- `name`
- `owner_user_id`
- `tracks_total`
- `snapshot_id`

#### `music.playlist_items`

播放列表中的具体条目，是推荐和行为分析的重要来源。

主要字段：

- `run_id`
- `spotify_playlist_id`
- `item_position`
- `item_type`
- `spotify_track_id`
- `item_name`
- `added_at`

#### `music.lyrics`

整首歌词表。

主要字段：

- `id`
- `song_id`
- `source`
- `source_ref`
- `plain_text`
- `synced_text`
- `lyrics_hash`
- `status`
- `fetched_at`

当前 `status` 典型值：

- `fetched`
- `not_found`

#### `music.lyrics_chunks`

歌词切块表，是向量化的直接输入。

主要字段：

- `id`
- `lyrics_id`
- `chunk_index`
- `chunk_text`
- `token_count`
- `start_ms`
- `end_ms`
- `chunk_hash`

#### `music.embeddings`

主库和 Chroma 的映射表。

主要字段：

- `id`
- `chunk_id`
- `vector_store`
- `vector_namespace`
- `vector_id`
- `model_name`
- `model_version`
- `prompt_version`
- `dimensions`
- `purpose`
- `status`
- `metadata`

这是对外协作时必须重点说明的表。

---

## 3. 需要提供的 Vector DB 结构信息

当前 Chroma 中，每条记录至少应包含：

1. `id`
2. `document`
3. `metadata`

当前写入的 metadata 典型字段：

- `song_id`
- `lyrics_id`
- `chunk_id`
- `spotify_track_id`
- `model_name`
- `model_version`
- `prompt_version`
- `namespace`

必须明确告诉对方：

- Chroma 里的 `id` 对应主库 `music.embeddings.vector_id`
- Chroma metadata 里的 `chunk_id` 对应主库 `music.lyrics_chunks.id`

---

## 4. 需要提供的写入规则

如果对方项目需要写入这两套数据库，必须告诉他们以下规则。

### 4.1 不要直接把 song 写成向量

当前系统的向量最小单位是 `lyrics_chunk`，不是 `song`，不是 `track`。

原因：

1. RAG 检索粒度更细
2. 便于处理长歌词
3. 便于重建和回溯

### 4.2 必须先写主库，再写 Chroma

正确顺序：

1. 写入 `music.lyrics`
2. 写入 `music.lyrics_chunks`
3. 生成 embedding
4. 写入 Chroma
5. 回写 `music.embeddings`

不建议反过来先写 Chroma，因为这样主库会失去事实源地位。

### 4.3 `vector_id` 必须稳定

当前规则：

```text
sha256("{vector_store}|{namespace}|{chunk_id}|{model}|{model_version}|{prompt_version}")
```

这条规则必须同步给所有写入方。
否则不同项目写出的 `vector_id` 不一致，会导致主库无法对账。

### 4.4 写入 Chroma 后必须回写主库

Chroma 写入成功后，必须更新 `music.embeddings`：

- `vector_id`
- `status='upserted'`
- `metadata`
- `updated_at`

失败时也要落主库状态：

- `status='failed'`
- `metadata.error`

这样其他项目才能知道哪些 chunk 已经成功向量化，哪些还需要重试。

---

## 5. 建议提供给对方工程师的连接示例

### 5.1 PostgreSQL 连接示例

Python:

```python
import psycopg

dsn = "postgresql://music_app:music_app_pw@127.0.0.1:5431/music_reco"

with psycopg.connect(dsn) as conn:
    with conn.cursor() as cur:
        cur.execute("SELECT count(*) FROM music.songs")
        print(cur.fetchone())
```

### 5.2 Chroma 连接示例

Python:

```python
import chromadb

client = chromadb.HttpClient(host="127.0.0.1", port=8100)
collection = client.get_collection(
    name="music_lyrics_qwen3_embedding_4b_local_v1_lyrics_v1"
)

result = collection.get(limit=5, include=["documents", "metadatas"])
print(result)
```

---

## 6. 建议提供给对方工程师的常用查询

### 6.1 查最近写入的 lyrics chunks

```sql
SELECT id, lyrics_id, chunk_index, chunk_text, created_at
FROM music.lyrics_chunks
ORDER BY id DESC
LIMIT 25;
```

### 6.2 查最近写入的 embeddings

```sql
SELECT id, chunk_id, vector_id, model_name, model_version, prompt_version, status, updated_at
FROM music.embeddings
ORDER BY id DESC
LIMIT 25;
```

### 6.3 查哪些 chunks 还没写入向量

```sql
SELECT lc.id, lc.lyrics_id, lc.chunk_index
FROM music.lyrics_chunks lc
LEFT JOIN music.embeddings e
  ON e.chunk_id = lc.id
WHERE e.id IS NULL;
```

### 6.4 查哪些 embeddings 失败了

```sql
SELECT id, chunk_id, vector_id, status, metadata->>'error' AS error
FROM music.embeddings
WHERE status = 'failed'
ORDER BY updated_at DESC
LIMIT 25;
```

---

## 7. 建议提供给对方工程师的 Chroma 使用方法

### 7.1 读取 Top N

```python
result = collection.get(limit=25, offset=0, include=["documents", "metadatas"])
```

### 7.2 按 vector_id 精确取回

```python
result = collection.get(
    ids=["your_vector_id"],
    include=["documents", "metadatas"]
)
```

### 7.3 做相似度检索

```python
result = collection.query(query_embeddings=[query_vector], n_results=10)
```

说明：

- 如果要和主库交叉确认，优先用 `vector_id` 和 `metadata.chunk_id`
- 不建议只依赖 `document` 文本做关联

---

## 8. 推荐的协作约束

如果多个项目会同时接入，建议明确以下边界。

### 8.1 谁负责 schema 变更

建议只有一个项目负责：

- Alembic migration
- schema 设计变更
- 索引变更

其他项目只使用现有 schema，不直接改表。

### 8.2 谁负责 embedding 版本升级

建议只有一个 owner 负责：

- `EMBEDDING_PROVIDER`
- `EMBEDDING_MODEL`
- `EMBEDDING_MODEL_VERSION`
- `EMBEDDING_PROMPT_VERSION`
- `EMBEDDING_DIMENSIONS`
- `CHROMA_COLLECTION`

否则多个项目会把不同模型结果混写进同一条链路。

### 8.3 谁负责失败重试

建议明确一个统一策略：

1. 遇到 `music.embeddings.status='failed'` 是否自动重试
2. 重试次数上限是多少
3. 是否允许覆盖旧向量

---

## 9. 推荐的交付清单

把数据库交给其他项目时，建议至少交付以下内容：

1. `.env.example`
2. 主库 DSN
3. Chroma host/port/collection
4. `vector_id` 生成规则
5. 主库核心表说明
6. 一份读取示例代码
7. 一份写入示例代码
8. 一份对账 SQL
9. migration 入口说明
10. 当前 owner 联系人

---

## 10. 当前项目中可参考的现成实现

### 主库写入

- `backend/app/db_store.py`

### 歌词切块

- `backend/scripts/build_lyrics_chunks.py`

### embedding 同步到 Chroma

- `backend/scripts/sync_chroma_embeddings.py`

### Web 侧调试入口

- `frontend/db.html`
- `frontend/vector_db.html`

---

## 11. 一句话交接原则

对外协作时，必须把这条原则讲清楚：

**PostgreSQL 主库是事实源，Chroma 是派生索引；所有向量写入都必须能回溯到主库的 `music.lyrics_chunks` 和 `music.embeddings`。**
