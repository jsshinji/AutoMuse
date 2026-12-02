# ADR 0002 — 音频向量使用本仓库自己的记账表

- **状态**：accepted
- **日期**：2026-09-14
- **关闭**：O3

## 背景

readme 初稿把这件事描述成一个两难：`music.embeddings.chunk_id` 是指向
`lyrics_chunks(id)` 的 `NOT NULL` 外键，而纯器乐曲 —— 恰恰是音频 embedding 增益最大的那部分 ——
没有任何 chunk 可指。表面上只有两个选择：只索引已有歌词 chunk 的曲目（丢掉最有价值的样本），
或者放宽该列（这是一次上游 schema 变更，且那个库上跑着两条独立的 Alembic 链）。

但读完代码后，这个两难并不成立。`music.embeddings` 在整个上游仓库中**只出现在一个文件里**：

```text
scripts/rebuild_vector_index.py:78   FROM music.embeddings      （resume 游标）
scripts/rebuild_vector_index.py:92   INSERT INTO music.embeddings（成功）
scripts/rebuild_vector_index.py:137  INSERT INTO music.embeddings（失败）
```

`src/` 下**零引用**。`/decide` 链路完全不读这张表。
它既不是检索的 join 目标，也不是服务任何对外行为的事实来源 ——
它的存在只是为了让 `rebuild_vector_index.py --resume` 能靠 `MAX(chunk_id)` 找到上次断点。

所以 `music.embeddings` 并不是"embedding 注册表"，
而是**某一个脚本的 resume 游标**；它的 schema 围绕歌词 chunk 设计，
只是因为它从来只跟踪过歌词 chunk。

## 决策

不把音频向量写入 `music.embeddings`，也不修改这张表。

本仓库在自己的 schema 下维护**属于本仓库的**构建账本：

```sql
CREATE TABLE IF NOT EXISTS audio_vdb.audio_embeddings (
  id               BIGSERIAL PRIMARY KEY,
  spotify_track_id TEXT NOT NULL,          -- join key 是它，不是 chunk_id
  clip_path        TEXT NOT NULL,
  clip_sha256      CHAR(64) NOT NULL,      -- 只重建变化过的切片
  vector_store     TEXT NOT NULL DEFAULT 'chroma',
  vector_namespace TEXT NOT NULL DEFAULT '',
  vector_id        TEXT NOT NULL,
  collection_name  TEXT NOT NULL,
  model_name       TEXT NOT NULL,
  model_version    TEXT NOT NULL DEFAULT '',
  dimensions       INTEGER NOT NULL CHECK (dimensions > 0),
  status           TEXT NOT NULL DEFAULT 'created',
  metadata         JSONB NOT NULL DEFAULT '{}'::jsonb,
  created_at       TIMESTAMPTZ NOT NULL DEFAULT NOW(),
  updated_at       TIMESTAMPTZ NOT NULL DEFAULT NOW(),
  UNIQUE (vector_store, vector_namespace, vector_id),
  UNIQUE (spotify_track_id, model_name, model_version)
);
```

以 `spotify_track_id` 为键 —— 音频切片和上游检索链路
（`retrieval.py:_normalize_track_id`）实际使用的都是它。
由于键里不含歌词，**纯器乐曲不需要任何特例处理**。

## 影响

- **上游 schema 零变更。** 不需要在一个跑着两条独立 squash 过的 Alembic 链的数据库上做迁移，
  也不需要与 `tool/backend` 那条链协调。
- **纯器乐曲是一等公民**，与其他曲目一样入库。
- **`--resume` 依然可行**，依据从 chunk-id 高水位换成 `clip_sha256`。
  内容寻址的 resume 在这里严格更优：替换掉某一个切片后重跑，
  只会重建那一个切片，而不是它之后的全部。
- **spike 仓库的表留在 spike 仓库里。** 万一这个项目被放弃，上游没有任何东西需要回收。
- 代价是歌词与音频的构建状态分散在两张表里。
  但鉴于**服务运行期两张表都没人读**，把它们统一起来只能换来整洁，换不来别的。

## 被否决的方案

- **复用 `music.embeddings` + `purpose='audio_semantic'`** —— readme 初稿的第一直觉，是错的。
  它需要为一个 PoC 把共享表上的 `chunk_id` 改成可空；
  更严重的是它会**悄悄破坏 `rebuild_vector_index.py` 的 resume 游标**：
  该查询按 model / prompt / collection 过滤取 `MAX(chunk_id)`，
  但**并不按 `purpose` 过滤**，因此写进同一张表的音频行可能推高歌词重建的游标。
- **只索引已有歌词 chunk 的曲目** —— 丢掉纯器乐曲，
  而这正是音频 embedding 预期增益最明确的那部分样本。
