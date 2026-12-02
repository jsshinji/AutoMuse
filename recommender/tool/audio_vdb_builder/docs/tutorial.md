# 使用说明：从本地音频到可用的音频向量库

适用于已建好 `TAN_recommender` 主库（及歌词向量库）的环境：客户准备 WAV / MP3，将每个文件对应到主库中的曲目后建库。曲名、歌手等曲目信息从主库读取，不需要手工填写。所有命令在 Windows **PowerShell** 中执行；本工具位于 mono 仓库 `prompt-generation-app` 的 `recommender\tool\audio_vdb_builder` 目录；文中的“仓库根目录”指推荐服务目录 `recommender\`；除特别说明外，工作目录均为该目录（包含本工具 `pyproject.toml` 的目录）。第 8、9 步改在仓库根目录执行，届时会说明。

流程：**准备环境 → 配置 → 放置音频 → 对应曲目 → 生成 manifest → 构建 → 查询服务 → 验收**。

## 1. 准备环境

打开 PowerShell，进入本工具目录，例如仓库位于 `C:\prompt-generation-app` 时：

```powershell
cd C:\prompt-generation-app\recommender\tool\audio_vdb_builder
uv --version
```

预期：uv 返回版本号。未安装 uv 时，可以在 PowerShell 中安装，然后重新打开窗口：

```powershell
irm https://astral.sh/uv/install.ps1 | iex
```

使用随包 Chroma 时，还需安装并启动 Docker Desktop，`docker version` 应返回客户端和服务端信息。安装这些运行环境需要联网并遵循客户机器的软件安装权限。

准备 Python 和依赖（首次需要联网）：

```powershell
uv sync --locked --extra text-eval --extra audio
```

预期：正常退出，本工具目录生成 `.venv/`。本工具有独立的运行环境，与推荐服务的环境互不影响。CPU 可以运行，无需 GPU；程序在 CUDA 可用时自动选择 GPU。

确认 `TAN_recommender` 主库可以连接，记录连接地址、库名、账号和密码。主库是包含 `music` schema（曲目、歌手、专辑、歌单、歌词向量记录）的 PostgreSQL 数据库，与 `TAN_recommender` 的 `DATABASE_URL` 指向同一个库。本软件：

- 只读取 `music` schema 中的曲目信息，不修改主库数据；
- 在同一个库中另建构建账本 schema（第 2 步的 `LEDGER_SCHEMA`），记录已入库的音频。

所用账号需要读取 `music` schema 的权限，以及在账本 schema 中建表、读写的权限；新 schema 还需要创建 schema 的权限。账号由部署方分配。

## 2. 创建配置

首次复制模板，已有 `.env` 时直接编辑已有文件并保留凭据：

```powershell
Copy-Item .env.example .env
```

用文本编辑器打开 `.env`，填入实际连接和本次客户数据的名称：

```ini
DATABASE_URL=postgresql+asyncpg://用户名:密码@数据库地址:5432/数据库名
AUDIO_COLLECTION=audio_customer_v1
LEDGER_SCHEMA=audio_customer_v1
CHROMA_NAMESPACE=default
AUDIO_ROOT=./audio
```

`DATABASE_URL` 填主库连接。前缀必须为 `postgresql+asyncpg://`，与 `TAN_recommender` 的 `DATABASE_URL` 格式相同；用户名、密码中的 `@`、`:`、`/` 等特殊字符需进行 URL 编码。

首次客户建库采用**新的 collection 和独立账本 schema**。消费系统已有约定时，collection 和 namespace 使用约定值。一个 collection 内保持同一切片规则；采用连续 30 秒等不同于既有数据的切片方式时使用新 collection。

当前账本按“曲目 ID + 模型 + 模型版本”保存记录。同模型的新 collection 若共用原 schema，会覆盖原 collection 的账本记录。因此新版本建库也要使用独立 schema，保留旧库和旧账本直到切换完成。

核对端口：Chroma 默认 `127.0.0.1:8001`，查询服务默认 `127.0.0.1:8091`。Windows 可先检查保留端口：

```powershell
netsh interface ipv4 show excludedportrange protocol=tcp
```

如果 Chroma 改为 8101，在 `.env` 中同时设置以下两项：

```ini
CHROMA_PORT=8101
CHROMA_COSINE_PORT=8101
```

`CHROMA_PORT` 供构建连接使用，`CHROMA_COSINE_PORT` 决定 Compose 的主机映射端口。进程环境变量优先于 `.env`；PowerShell 中已有旧值时也需调整。

查询服务由推荐服务提供，其端口在**仓库根目录** `.env` 的 `CLAP_SERVICE_PORT` 设置（见第 8 步）；后续示例中的 URL 要同步替换。音频和服务模型均保持 `laion/larger_clap_general`、512 维。完整配置见第 11 节。

## 3. 放置音频

每首一个文件，直接放在 `audio/` 顶层。文件名有两种方式，可以混用：

```text
audio/
├── 4uLU6hMCjMI75M1A2tKUQC.wav   ← 以 Spotify 曲目 ID 命名：自动对应，无需填写 CSV
├── 曲目一.wav                   ← 其他文件名：在第 4 步的 CSV 中填写对应曲目
└── song002.mp3
```

- 支持 WAV / MP3。生成工具不扫描子目录。
- 以 ID 命名时，文件名（不含扩展名）就是主库中的 22 位曲目 ID，区分大小写。
- 默认接受 **25–35 秒**的切片；整首歌曲由客户先截取，工具不自动截取或拼接。
- 文件应可完整解码。构建时自动转为单声道、重采样到 48 kHz。
- 一个曲目 ID 对应一个文件。客户核实音频内容与该曲目对应。

检查文件：

```powershell
Get-ChildItem audio -File | Where-Object { $_.Extension -in '.wav', '.mp3' }
```

预期：包含本次全部目标音频。

## 4. 对应曲目

全部音频都以曲目 ID 命名时，跳过本步，直接进入第 5 步。

有其他文件名时执行：

```powershell
uv run --extra audio python scripts/generate_manifest.py --init-mapping
```

预期：输出 `Catalog ready` 和 `CSV ready`，生成两个文件：

| 文件 | 内容 | 用途 |
|---|---|---|
| `audio/catalog.csv` | 主库全部曲目：ID、曲名、歌手、专辑、所属歌单、是否为歌词向量所用 ID | 查找曲目 ID 用，不需要修改 |
| `audio/tracks.csv` | 需要对应的音频文件，每个一行 | 填写对应关系 |

`named_by_track_id` 是已按 ID 命名、不需要填写的文件数。

用 Excel 打开 `catalog.csv`，按曲名或歌手查找音频对应的曲目，复制 `spotify_track_id`，填入 `tracks.csv` 同一文件的行：

| 列 | 要求 | 填写方式 |
|---|---|---|
| `audio_file` | 已自动填写，不要修改 | 与顶层音频文件名一致，含扩展名 |
| `spotify_track_id` | 必填 | 曲目 ID；也可填曲目 URI 或 Spotify 曲目链接 |

ID 以外的两种写法：

```text
spotify:track:4uLU6hMCjMI75M1A2tKUQC
https://open.spotify.com/track/4uLU6hMCjMI75M1A2tKUQC
```

以上只演示格式，请填写音频实际对应的曲目。链接可带分享参数或 `/intl-ja/` 等语言路径；专辑、歌单和短链接不能使用。曲目必须存在于主库，`catalog.csv` 中找不到的曲目需先由主库一侧收录。

同一首歌在主库中可能有单曲版、专辑版等多个 ID。有多个候选时，选择 `lyrics_vectors` 列为 `yes` 的行，即歌词向量所用的 ID；选了其他 ID 时第 5 步会给出提示。

保存为 **CSV UTF-8（逗号分隔）**，仍命名 `tracks.csv`，不要保存为 `.xlsx`。

新增音频后重复执行 `--init-mapping`，会保留已有填写内容并追加新文件，同时按主库最新内容重写 `catalog.csv`。旧行不自动删除；删除文件时同步删除 CSV 行。编辑前可备份 CSV。

## 5. 校验并生成 manifest

保存并关闭 CSV 后执行：

```powershell
uv run --extra audio python scripts/generate_manifest.py
```

工具读取 `.env` 中的 `DATABASE_URL` 连接主库，对每个音频检查：

- 对应关系：有 CSV 行，或以曲目 ID 命名；ID 格式正确且存在于主库；文件、ID 均不重复；
- 音频：文件存在、可完整读取、时长在范围内；
- 歌词对应：所选 ID 与该歌曲歌词向量所用的 ID 不同时给出 WARN。

| 输出 | 含义 | 下一步 |
|---|---|---|
| `Manifest: PASS` | 检查通过，已生成 | 进入第 6 步 |
| `Manifest: WARN` | 检查通过，有提示 | 阅读提示，需要时修正后重新执行；否则进入第 6 步 |
| `Manifest: FAIL` / `ERROR` | 命令退出码为 2 | 修正问题并重新执行 |

WARN 常见两种：

- **需要重采样**：音频不是 48 kHz，构建时自动转换，无需处理。
- **与歌词侧 ID 不同**：提示中给出歌词向量使用的 ID。推荐系统按曲目 ID 合并歌词与音频的检索结果，ID 不同时同一首歌的两侧结果不会合并。除非有意使用该版本，否则改填提示中的 ID。

成功时生成 `audio/manifest.jsonl`，每行一首，包含曲目 ID、从主库读取的曲名 / 歌手 / 专辑 / 歌单和实际时长等。校验结果写在 `audio/manifest-report.json`：

- `tracks`：每个音频对应的曲目 ID、曲名和歌手。**逐条核对音频内容与曲名一致。**
- `tracks_without_audio`：主库中尚无音频的曲目，可用于确认覆盖范围。

主库无法连接、CSV 格式错误或文件打不开时直接报错，报告可能尚未生成。

**任何校验错误都会阻止生成，不输出部分 manifest，也不覆盖已有 manifest。** 失败时原文件可能仍是旧数据，应修正后重新生成。

## 6. 启动 Chroma 并演练

已有 Chroma 时核对连接即可；使用随包实例时：

```powershell
docker compose -f docker-compose.chroma-cosine.yml up -d
docker compose -f docker-compose.chroma-cosine.yml ps
```

预期：`chroma-cosine` 运行，端口与 `.env` 一致。数据保存在 Docker volume `tan_audio_vdb_chroma_cosine_data`。

演练构建：

```powershell
uv run --extra text-eval --extra audio python scripts/build_index.py --dry-run --report audio/build-plan.json
```

预期：正常退出，`status: dry_run`，`track_count` 等于本次清单曲目数，`unique_vector_ids` 与之相等。

演练读取完整 `.env`、manifest 和音频并计算哈希，不加载模型或连接数据库。它不能代替实际连接与写入验收。

## 7. 正式构建

```powershell
uv run --extra text-eval --extra audio python scripts/build_index.py --resume --report audio/build-report.json
```

首次编码会加载或下载模型，期间逐首显示进度。`--resume` 首次也可保留；已有向量时必须使用。只有账本中的内容哈希和向量 ID 一致、且向量在 Chroma 中存在时，才跳过该曲目。

预期：正常退出，报告包含：

- `collection.verified_vector_count`：本次计划的全部向量已存在。
- `collection.ending_count`：库内总数，不少于本次计划数。
- `build.encoded` / `cache_hits` / `resume_skips`：新编码、缓存命中和跳过数。
- `smoke_queries.calm_down` / `refresh_up`：查询有结果，每条 `metadata.spotify_track_id` 存在。

少于 100 首时报告显示 `warn` 和数量提示，不表示写入失败；验收数量按项目约定。

失败时本次报告可能尚未写入，原报告可能仍存在。先确认本次正常退出，再检查报告。修正后用相同配置重新执行 `--resume`。

## 8. 启动查询服务并预热

查询服务是推荐服务的一部分（`src/tan_recommender/clap_service`），在**仓库根目录**启动，使用根目录的运行环境。另开 PowerShell，启动并保持该窗口运行：

```powershell
cd C:\prompt-generation-app\recommender
uv run --extra clap python scripts/serve_clap_embeddings.py
```

首次执行会安装 `clap` 依赖。也可以双击根目录的 `clap_start.bat`。服务读取**仓库根目录**的 `.env`（推荐服务的配置文件，进程环境变量优先）：模型与维度取其中的 `AUDIO_EMBEDDING_MODEL` / `AUDIO_EMBEDDING_DIMENSIONS`，必须与本工具 `.env` 的同名项相同；端口等见第 11 节。在另一窗口检查（改过端口时替换 URL）：

```powershell
Invoke-RestMethod http://127.0.0.1:8091/healthz
```

预期：`status=ok`、模型 `laion/larger_clap_general`、`dimensions=512`。`model_loaded` 初始可能为 `False`，健康检查不会加载模型。再发送真实请求以验证计算并预热：

```powershell
$body = @{ model = 'laion/larger_clap_general'; input = 'calm acoustic guitar, slow tempo'; encoding_format = 'float' } | ConvertTo-Json
$headers = @{}
# 根目录 .env 设置了 CLAP_SERVICE_API_KEY 或 AUDIO_EMBEDDING_API_KEY 时，取消下一行注释并填相同值：
# $headers.Authorization = 'Bearer 实际API密钥'
$r = Invoke-RestMethod http://127.0.0.1:8091/v1/embeddings -Method Post -ContentType 'application/json' -Body $body -Headers $headers -TimeoutSec 180
$r.data[0].embedding.Count
```

预期：成功并输出 `512`；之后 `/healthz` 返回 `model_loaded=True`。首个请求包含模型加载，可能较慢。

接口接受字符串或字符串数组，默认最多 64 条；`model` 精确匹配服务配置，`dimensions` 可省略或为 512，`encoding_format` 只支持 `float`。空输入、错误模型/维度或超量返回 400；鉴权失败返回 401；缺字段或字段格式错误返回 422。

## 9. 验收与消费系统联调

| 项目 | 验收条件 |
|---|---|
| 映射 | 本次命令正常退出，报告 `errors` 为空，`tracks` 包含全部目标音频且曲名与音频内容一致 |
| 构建 | 本次正常退出，计划向量全部存在，两组冒烟有带 ID 的结果 |
| 服务 | 真实请求成功返回 512 个数值，模型已加载 |
| 内容 | 客户核实音频与 ID 对应，覆盖项目约定曲目 |

接入推荐服务时，在消费系统的配置（仓库根目录的 `.env`）中对齐以下各项：

| 消费系统配置 | 对应值 |
|---|---|
| `CHROMA_HOST` / `CHROMA_PORT` / `CHROMA_NAMESPACE` | 本软件同名配置；歌词和音频按消费系统约定使用同一实例 |
| `AUDIO_COLLECTION` | 本次 collection 名 |
| `AUDIO_EMBEDDING_PROVIDER` / `_MODEL` / `_MODEL_VERSION` / `_DIMENSIONS` | 本软件相应音频配置 |
| `AUDIO_PROMPT_VERSION` | 本软件同名配置 |
| `AUDIO_EMBEDDING_BASE_URL` | `http://查询服务地址:端口/v1` |
| `AUDIO_EMBEDDING_API_KEY` | 查询服务的密钥；未另设 `CLAP_SERVICE_API_KEY` 时服务直接使用本项，不鉴权则两者留空 |

开启 `AUDIO_RETRIEVAL_ENABLED=true` 和严格 collection 校验。查询向量由同一 CLAP 模型文本塔生成，查询内容使用简短音乐属性描述。

按消费系统自身的部署说明准备依赖后，在**仓库根目录**执行：

```powershell
uv run --env-file .env python scripts/smoke_audio_retrieval.py --target-effect refresh_up --limit 5
```

预期：`results` 有结果，每条有 **`track_id`**，这是脚本输出的规范化字段名。默认参数检查音频召回，不调用 LLM；增加歌词查询参数时会增加歌词分支的依赖。

## 10. 更新、停止、备份与恢复

**增加曲目：**加入音频（以 ID 命名，或执行 `--init-mapping` 后填新增 CSV 行）→ 生成 manifest → 相同配置执行第 7 步。未变化的已入库曲目会跳过。新曲目须先收录到主库。

**替换同曲音频：**保持切片规则与曲目 ID，替换文件，重新生成 manifest 并构建。内容哈希变化触发重新编码并覆盖原 ID。

**删除或修正 ID：**当前构建不删除向量。从 CSV / manifest 移除曲目、删除音频或更改旧 ID 后，旧向量仍可能存在。需要下架、修正错误 ID 或更改切片规则时，用新的 collection 和独立 schema 完整构建，验收后切换消费系统。

**主库曲目信息变化：**曲名等信息在生成 manifest 时从主库读取。音频未变化时 `--resume` 可能跳过，不保证刷新已发布元数据；需要刷新时按新 collection 与独立 schema 重建。

**停止与重启：**服务窗口按 `Ctrl+C` 停止，按第 8 步重启。没有提供开机自动启动或异常自动重启配置。Chroma 可执行：

```powershell
docker compose -f docker-compose.chroma-cosine.yml stop
```

再次 `up -d` 启动。共享实例的停止会影响其他使用方，应在维护时段执行。

**备份：**保存 `audio/` 全目录，尤其音频、`tracks.csv`、`manifest.jsonl`（`catalog.csv` 可由 `--init-mapping` 重新生成）；另行保存实际配置和 PostgreSQL 账本。数据库和 Docker volume 按部署环境约定备份。本地数据不在 Git 中，软件没有自动备份任务。缓存默认在 `audio/cache/m4/`，有音频时可以再生。

**恢复：**Chroma 丢失但音频和 manifest 在时，相同配置重新 `--resume`，会补写缺失向量。音频丢失需客户重新准备。volume 若同时保存歌词库，删除它会同时影响歌词，恢复须由消费系统处理。

## 11. 配置与参数参考

### 配置读取

生成工具和构建工具读取 `--env-file`（默认为本工具目录的 `.env`），进程环境覆盖同名项；生成工具只用其中的 `DATABASE_URL`。Compose 默认读本工具目录的 `.env`，进程环境优先。查询服务不读本工具的 `.env`，只读**仓库根目录**的 `.env`。

构建与服务的模型、维度靠两份 `.env` 的 `AUDIO_EMBEDDING_MODEL` / `AUDIO_EMBEDDING_DIMENSIONS` 保持一致。

| 变量 | 用途 | 模板值 / 要求 |
|---|---|---|
| `DATABASE_URL` | 主库：读取曲目信息，写入账本 | 必填，异步驱动前缀 |
| `LEDGER_SCHEMA` | 账本 schema | 模板 `audio_vdb`，主流程建议独立 `audio_customer_v1` |
| `CHROMA_HOST` / `CHROMA_PORT` | 构建连接 | `127.0.0.1` / `8001`；务必填写，代码端口缺省为 `8000` |
| `CHROMA_NAMESPACE` | 向量区画 | `default`，须与消费系统一致；代码缺省为空 |
| `AUDIO_COLLECTION` | collection 名 | 模板 `audio_v1`，主流程选新名字 |
| `AUDIO_ROOT` | 构建输入 | `./audio` |
| `AUDIO_EMBEDDING_PROVIDER` | 模型标记 | `laion-clap` |
| `AUDIO_EMBEDDING_MODEL` | 音频模型 | `laion/larger_clap_general` |
| `AUDIO_EMBEDDING_MODEL_VERSION` | 版本标记 | 空串合法，须与消费系统一致 |
| `AUDIO_EMBEDDING_DIMENSIONS` | 维度 | `512` |
| `AUDIO_PROMPT_VERSION` | 查询方式标记 | `v1` |
| `AUDIO_TARGET_SAMPLE_RATE` | 目标采样率 | `48000` |
| `CHROMA_COSINE_PORT` | Compose 主机端口 | 缺省 `8001`，与 `CHROMA_PORT` 同步 |
| `CHROMA_COSINE_IMAGE` | 镜像 | 缺省 `chromadb/chroma:1.5.9` |
| `CHROMA_COSINE_CONTAINER_NAME` | 容器名 | 缺省 `VectorDB_chroma_cosine` |

查询服务的配置写在**仓库根目录**的 `.env` 中，全部可省略：

| 变量 | 用途 | 缺省 / 要求 |
|---|---|---|
| `CLAP_SERVICE_HOST` / `CLAP_SERVICE_PORT` | 服务监听 | `127.0.0.1` / `8091` |
| `CLAP_SERVICE_MODEL` | 服务模型 | 未设置时使用 `AUDIO_EMBEDDING_MODEL`，通常不需要设置 |
| `CLAP_SERVICE_DIMENSIONS` | 服务维度 | 未设置时使用 `AUDIO_EMBEDDING_DIMENSIONS` |
| `CLAP_SERVICE_API_KEY` | 鉴权 | 未设置时使用 `AUDIO_EMBEDDING_API_KEY`；两者都空为不鉴权 |
| `CLAP_SERVICE_MAX_BATCH_SIZE` | 单次文本上限 | `64` |
| `CLAP_SERVICE_DEVICE` | 服务设备 | 省略为自动，或 `cpu` / `cuda:0` |

`AUDIO_ROOT` 只影响构建输入。换目录时，生成工具另传 `--audio-root`，构建另传 `--cache-root` / `--report`。主流程统一使用 `audio/`。

### manifest 生成工具

| 参数 | 默认 | 作用 |
|---|---|---|
| `--init-mapping` | 关闭 | 写出曲目目录；创建 CSV / 追加新文件，保留填写内容 |
| `--env-file` | `.env` | 读取 `DATABASE_URL` |
| `--audio-root` | `audio` | 顶层音频目录 |
| `--mapping` | `<audio-root>/tracks.csv` | CSV 输入；全部以 ID 命名时可以不存在 |
| `--catalog` | `<audio-root>/catalog.csv` | 曲目目录输出 |
| `--manifest` | `<audio-root>/manifest.jsonl` | 校验通过后的输出 |
| `--report` | `<audio-root>/manifest-report.json` | 报告 |
| `--expected-seconds` / `--duration-tolerance` | `30` / `5` | 时长规则 |

时长阈值可按约定调整，更改切片规则应新建 collection。mapping、catalog、manifest、report 路径须互不相同，不能指向音频文件。

### 构建工具

| 参数 | 默认 | 作用 |
|---|---|---|
| `--env-file` | `.env` | 配置 |
| `--manifest` | `<AUDIO_ROOT>/manifest.jsonl` | 输入 |
| `--resume` | 关闭 | 跳过未变化且已入库曲目；主流程始终使用 |
| `--dry-run` | 关闭 | 只生成计划 |
| `--report` | `audio/m4-build-report.json` | 主流程显式指定计划或构建报告 |
| `--cache-root` | `audio/cache/m4` | 向量缓存 |
| `--batch-size` | `8` | 每批写入数，音频逐首编码 |
| `--max-tracks` | `0`（不限） | 前 N 首，试运行用 |
| `--device` | 自动 | 编码设备 |
| `--seed` | `20260918` | 改变会切换缓存目录，已有 resume 行仍可能跳过 |

查询服务无命令行参数。

## 12. 常见问题

| 现象 | 处理 |
|---|---|
| 找不到音频 | 放在 `audio/` 顶层，核对工作目录及 WAV / MP3 扩展名 |
| CSV 缺表头 / 列数错误 / `unknown CSV columns` | 只保留 `audio_file`、`spotify_track_id` 两列，保存 CSV UTF-8 逗号分隔 |
| ID 缺失或不合法 | 从 `catalog.csv` 复制 ID，或填曲目 URI / 链接 |
| `not a track in the main music database` | 曲目不在主库：核对 ID，或先在主库一侧收录该曲目 |
| `cannot read tracks from the main music database` | 核对 `DATABASE_URL`、主库是否运行、账号是否能读 `music` schema |
| WARN `lyrics vectors of this song use track ID` | 同曲的其他版本：改填提示中的 ID，有意使用该版本时可忽略 |
| 文件 / ID 重复 | 每个文件、曲目只留一行；多个切片先整理 |
| 文件缺失 / 路径错误 | 只填顶层文件名，含扩展名，不填绝对路径或子目录 |
| `no CSV row and is not named by a track ID` | 以曲目 ID 重命名文件，或再执行 `--init-mapping` 填新增行 |
| `cannot decode audio` | 检查损坏或格式，重新准备有效文件，命令带 `--extra audio` |
| 时长超出容差 | 准备 25–35 秒切片；标准改变按约定新建库 |
| `missing settings` | 核对本工具目录的 `.env` 和必填项；其他路径用构建 `--env-file` |
| PostgreSQL 驱动 / 连接错误 | 核对异步前缀、地址、凭据、库名和权限 |
| Chroma 连接失败 | 确认容器运行及两个端口配置一致，检查进程环境变量 |
| `collection metadata mismatch` | 保留原库，用匹配配置或新 collection 与独立 schema |
| 服务使用旧端口 | 核对仓库根目录 `.env` 的 `CLAP_SERVICE_PORT` 和进程环境变量，改配置后重启 |
| 健康检查正常但查询失败 | 执行真实请求，检查模型下载、依赖和服务窗口日志 |
| HTTP 401 / 400 / 422 | 分别核对鉴权、模型/维度/输入/批次数、JSON 字段和 `float` 格式 |
| 消费系统召回为空 | 核对地址、collection、namespace、模型、音频开关及构建结果 |
