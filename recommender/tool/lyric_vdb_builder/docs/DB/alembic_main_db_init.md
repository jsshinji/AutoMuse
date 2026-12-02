# Alembic 初始化主库（PostgreSQL 16）

## 文件位置

- Alembic 配置：`backend/db/postgres/alembic.ini`
- Alembic 目录：`backend/db/postgres/alembic/`
- 初始化 migration：`backend/db/postgres/alembic/versions/20260824_0001_init_main_db.py`
- 被执行的主库 SQL：`backend/db/postgres/init/001_schema.sql`

说明：主库初始化仅通过 Alembic 执行，不建议再用 Docker `initdb` 目录重复执行同一份 SQL。

当前迁移链只有一个初始版本：`20260824_0001`。它负责完整创建 `music`
schema；`public.music_*` 推荐服务表由仓库根目录的独立 Alembic 链管理。

## 执行方式

先确保 PostgreSQL 已启动，然后执行：

```powershell
uv sync
uv run alembic -c backend/db/postgres/alembic.ini upgrade head
```

## 数据库连接配置

优先级从高到低：

1. `ALEMBIC_DATABASE_URL`
2. `PG_DSN`
3. `DATABASE_URL`
4. `backend/db/postgres/alembic.ini` 中的 `sqlalchemy.url`

示例：

```powershell
$env:PG_DSN="postgresql+psycopg://music_app:music_app_pw@127.0.0.1:5431/music_reco"
uv run alembic -c backend/db/postgres/alembic.ini upgrade head
```

## 回滚

```powershell
uv run alembic -c backend/db/postgres/alembic.ini downgrade base
```

该初始化版本的 `downgrade` 会删除完整的 `music` schema：

```sql
DROP SCHEMA IF EXISTS music CASCADE;
```

## 使用范围

当前迁移链是压平后的单一初始版本，仅用于初始化全新数据库，不处理旧 revision 的原地升级。需要重建时删除数据卷后重新执行迁移：

```powershell
docker compose -f docker-compose.postgres.yml down -v
docker compose -f docker-compose.postgres.yml up -d
uv run alembic -c backend/db/postgres/alembic.ini upgrade head
```
