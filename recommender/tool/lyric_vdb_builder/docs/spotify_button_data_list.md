# Spotify 按钮分类与可获取信息清单

更新时间：2026-05-31

本文基于当前 Dashboard 按钮与后端接口实现，按按钮类别整理“当前能从 Spotify 获取的信息”。

## 1. 授权与会话类按钮

| 按钮文本 | 前端行为 / 接口 | 可获取信息 |
|---|---|---|
| `Login with Spotify` | 跳转 `/auth/spotify/login`，进入 Spotify OAuth | 用户授权结果（授权后会回调并写入会话 token） |
| `Refresh Token` | `POST /auth/spotify/refresh` | 刷新后的授权状态：`authorized`、`expires_at`、`scope` |

补充：页面加载时会调用 `GET /auth/spotify/status`，显示当前授权状态（`configured`、`authorized`、`expires_at`、`scope`）。

## 2. Spotify 数据拉取类按钮（完整字段版）

### 2.1 `recently_played`

- 接口：`GET /api/spotify/recently-played`（后端固定 `limit=20`）
- 来源：Spotify `GET /me/player/recently-played`
- 返回结构：
  - 顶层分页字段：`href`、`limit`、`next`、`cursors.after`、`total`（如返回）
  - `items[]`：每条最近播放记录，常用字段：
    - `played_at`：播放时间（ISO 时间）
    - `context`：播放上下文（如 playlist/album）
    - `track`：曲目对象，常用：
      - `id`、`name`、`href`、`uri`、`duration_ms`、`explicit`、`popularity`
      - `artists[]`（`id`、`name`、`href`、`uri`）
      - `album`（`id`、`name`、`release_date`、`images[]`、`href`）
      - `external_urls.spotify`

### 2.2 `saved_tracks`

- 接口：`GET /api/spotify/saved-tracks`（后端固定 `limit=20`）
- 来源：Spotify `GET /me/tracks`
- 返回结构：
  - 顶层分页字段：`href`、`limit`、`next`、`offset`、`previous`、`total`
  - `items[]`：每条收藏记录，常用字段：
    - `added_at`：收藏时间
    - `track`：曲目对象，常用：
      - `id`、`name`、`href`、`uri`、`duration_ms`、`explicit`、`popularity`、`preview_url`
      - `artists[]`（`id`、`name`）
      - `album`（`id`、`name`、`album_type`、`release_date`、`images[]`）
      - `external_ids.isrc`
      - `external_urls.spotify`

### 2.3 `playlists`

- 接口：`GET /api/spotify/playlists`（后端固定 `limit=50`、`offset=0`）
- 来源：Spotify `GET /me/playlists`
- 返回结构：
  - 顶层分页字段：`href`、`limit`、`next`、`offset`、`previous`、`total`
  - `items[]`：每个播放列表，常用字段：
    - 基本信息：`id`、`name`、`description`、`public`、`collaborative`
    - 链接与标识：`href`、`uri`、`external_urls.spotify`
    - 封面：`images[]`（`url`、`height`、`width`）
    - 所有者：`owner.id`、`owner.display_name`、`owner.href`、`owner.external_urls.spotify`
    - 曲目总数：`tracks.href`、`tracks.total`
    - 快照版本：`snapshot_id`

### 2.4 `get items from Playlists`

- 前端流程：
  - 第一步：调用 `GET /api/spotify/playlists` 拿播放列表
  - 第二步：最多取前 10 个播放列表，逐个调用
    `GET /api/spotify/playlists/{playlist_id}/items?market=JP&limit=50&offset=...`
  - 第三步：按 `next` 分页直到该播放列表无下一页
- 单个播放列表 items 接口来源：Spotify `GET /playlists/{playlist_id}/items`
- `items` 返回结构与可获取字段：
  - 顶层分页字段：`href`、`limit`、`next`、`offset`、`previous`、`total`
  - `items[]`：每条播放列表条目，常用字段：
    - 条目元数据：`added_at`、`is_local`、`added_by.id`
    - 媒体对象：`item`（当前主结构，兼容旧结构 `track/episode`）
    - 媒体常用字段：`id`、`name`、`type`（`track`/`episode`）、`href`、`uri`
    - 若为歌曲：`duration_ms`、`explicit`、`artists[]`、`album`、`external_urls.spotify`
    - 若为播客：`show`、`release_date` 等 episode 字段
- 当前前端展示字段：
  - 列表显示：`[playlistName] trackName - href`
  - `trackName` 解析顺序：`item.name` -> `track.name` -> `episode.name` -> 兜底文本

### 2.5 `top_tracks`

- 接口：`GET /api/spotify/top-tracks`（后端固定 `limit=20`、`time_range=medium_term`）
- 来源：Spotify `GET /me/top/tracks`
- 返回结构：
  - 顶层字段：`href`、`limit`、`next`、`offset`、`previous`、`total`
  - `items[]`：每首 Top 曲目，常用字段：
    - `id`、`name`、`href`、`uri`、`duration_ms`、`explicit`、`popularity`
    - `artists[]`（`id`、`name`、`genres` 视返回而定）
    - `album`（`id`、`name`、`release_date`、`images[]`）
    - `external_urls.spotify`

## 3. 调试类按钮

| 按钮文本 | 接口 | 可获取信息 |
|---|---|---|
| `debug_scope_via_me` | `GET /api/spotify/me` | 当前 token 的 `scope_raw`、`scopes`，以及用户 profile（`id`、`display_name` 等） |
| `debug_access_token` | `GET /api/spotify/debug-token` | 当前后端未实现该路由，按钮点击会报错，暂无可用数据 |

## 4. 当前结论

- 已可稳定获取：最近播放、收藏歌曲、播放列表、播放列表曲目、Top Tracks、用户 profile 与 scope。
- 尚未可用：`debug_access_token`（仅有前端按钮，后端未提供接口）。
