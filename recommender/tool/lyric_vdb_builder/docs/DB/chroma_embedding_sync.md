# Chroma Embedding 同步说明

本文说明如何使用 `backend/scripts/sync_chroma_embeddings.py`，将主库
`music.lyrics_chunks` 通过本地 Ollama 生成向量，写入模型专属 Chroma
collection，并把映射关系回写到 `music.embeddings`。

建库流程只使用 embedding 模型，不调用聊天 LLM。当前与 recommender 对齐的
模型是 `qwen3-embedding:4b`，输出维度为 2560。

## 前提

1. PostgreSQL 和 Chroma 已启动。
2. Ollama 正在 `127.0.0.1:11434` 运行。
3. `ollama list` 中存在 `qwen3-embedding:4b`。
4. `music.lyrics_chunks` 中已有非空数据。

## 配置

脚本默认读取 `tool/lyric_vdb_builder/.env`。推荐配置如下：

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
EMBEDDING_BATCH_SIZE=4

CHROMA_HOST=127.0.0.1
CHROMA_PORT=8100
CHROMA_COLLECTION=music_lyrics_qwen3_embedding_4b_local_v1_lyrics_v1
CHROMA_NAMESPACE=default
VECTOR_STORE=chroma
VECTOR_COLLECTION_STRICT_VALIDATION=true

EMBED_PURPOSE=lyrics_semantic
EMBED_MAX_BATCHES=50
LOG_LEVEL=INFO
```

`EMBEDDING_API_KEY=ollama` 是 OpenAI-compatible 客户端需要的占位值，不会被
本机 Ollama 验证。旧的 `OPENAI_API_KEY`、`OPENAI_BASE_URL` 和
`OPENAI_EMBED_*` 配置仍兼容；新配置优先。

更换 embedding 模型、模型版本、维度或 Prompt 版本时，必须使用新的
`CHROMA_COLLECTION` 并重新建库。不要在同一个 collection 中混用模型。

## 执行

从 `tool/lyric_vdb_builder` 目录运行：

```powershell
uv sync
uv run python -m unittest discover -s tests -p "*_contract.py" -v
uv run python backend/scripts/sync_chroma_embeddings.py --batch-size 4 --max-batches 1
```

小批验证通过后继续运行：

```powershell
uv run python backend/scripts/sync_chroma_embeddings.py --batch-size 4 --max-batches 50
```

也可以启动 Web 控制台，在 `http://127.0.0.1:8080/vector-db` 使用
`build embeddings`、`peak DB` 和 `main DB check`。

## 安全校验

脚本开始建库前会：

1. 调用 embedding 接口生成探针向量。
2. 校验实际维度与 `EMBEDDING_DIMENSIONS` 一致。
3. 创建或打开带模型元数据的 Chroma collection。
4. 校验 Provider、模型、版本、维度、Prompt 版本和距离类型。

任何元数据不一致都会终止，不会继续把向量写入错误 collection。设置
`VECTOR_COLLECTION_STRICT_VALIDATION=false` 可以关闭校验，但只建议用于旧数据迁移。

每批处理会：

1. 读取尚未成功写入当前模型和 collection 的歌词 chunk。
2. 批量调用 Ollama embedding。
3. 校验批内所有向量维度稳定。
4. upsert Chroma。
5. 将 `upserted` 状态和完整模型元数据写回 PostgreSQL。

embedding 或 Chroma 写入失败时，对应行会记录为 `failed`，修复后可直接重跑。

## 向量标识

工具与 recommender 使用相同的稳定 ID：

```text
sha256("{vector_store}|{collection}|{namespace}|{chunk_id}|{model}|{model_version}|{prompt_version}")
```

collection 名称参与 ID，避免蓝绿建库时新旧 collection 使用同一向量 ID。

## 验证

检查 PostgreSQL：

```powershell
docker exec MainDB_postgres16 psql -p 5431 -U music_app -d music_reco -c "SELECT model_name, model_version, dimensions, status, count(*) FROM music.embeddings GROUP BY model_name, model_version, dimensions, status ORDER BY model_name, status;"
```

检查 Ollama 模型：

```powershell
docker exec tan-ollama ollama list
docker exec tan-ollama ollama ps
```

如果脚本提示 collection metadata mismatch，应修改 `CHROMA_COLLECTION` 指向一个
新的模型专属名称，而不是关闭严格校验或覆盖旧集合。
