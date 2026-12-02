# audio_vdb_builder

将客户准备的本地音频文件转换为音频向量库，供推荐服务按音乐的声音特征检索曲目。本工具是 `TAN_recommender` 仓库 `tool/` 下的独立 uv 项目（原独立仓库 `TAN_audio_VDBBuilder`）。检索时所需的查询文本向量服务由推荐服务自身提供（仓库根目录 `scripts/serve_clap_embeddings.py`），不在本工具内。

## 使用流程

```text
准备音频 → 对应主库曲目（ID 命名或 CSV）→ 校验并生成 manifest
        → 构建向量库 → 启动查询服务 → 验收
```

首次使用请从 [使用说明](docs/tutorial.md) 的第 1 步开始。说明包含每一步的命令、预期结果、配置参考、更新操作、备份和排错。

## 需要准备什么

| 项目 | 要求 |
|---|---|
| 前提 | `TAN_recommender` 主库（PostgreSQL `music` schema）及歌词向量库已建好 |
| 音频 | 每首曲目一个 WAV 或 MP3 切片，放在 `audio/` 顶层；默认接受 25–35 秒 |
| 曲目对应关系 | 每个文件对应主库中的哪首曲目：以曲目 ID 命名文件，或在生成的 CSV 中填写 ID |
| 运行环境 | 说明以 Windows PowerShell 为操作环境；需要 uv，Python ≥ 3.11 由 uv 管理 |
| 数据服务 | Chroma，以及主库所在的 PostgreSQL（读取曲目信息，另建账本 schema）；使用随包 Compose 启动 Chroma 时需要 Docker |
| 网络 | 首次安装依赖、取得 Docker 镜像和 CLAP 模型权重时需要联网 |

Spotify 曲目 ID 用于与推荐系统中的曲目对应。曲名、歌手、专辑等信息从主库读取，无需手工填写；工具检查 ID 是否存在于主库、映射是否完整，但不会识别音频内容，客户应核实文件内容确实属于所对应的曲目。客户应自行确认提供的音频允许用于本次处理。

## 目录内容

| 文件或目录 | 用途 |
|---|---|
| `readme.md` | 本文：用途、输入要求和操作入口 |
| `docs/tutorial.md` | 完整的逐步使用说明 |
| `scripts/generate_manifest.py` | 从主库读取曲目目录、创建 CSV、检查音频并生成 manifest |
| `scripts/build_index.py` | 构建、增量更新音频向量库 |
| 仓库根目录 `scripts/serve_clap_embeddings.py` | 启动查询向量服务（属于推荐服务，使用根目录的环境和 `.env`） |
| `src/`、`pyproject.toml`、`uv.lock` | 程序和依赖定义 |
| `.env.example` | 配置模板，复制为 `.env` 后填写 |
| `docker-compose.chroma-cosine.yml` | 本地 Chroma 启动配置 |
| `audio/` | 客户音频、曲目清单及构建产物的存放目录 |

本工具随 `TAN_recommender` 仓库一起交付，客户阅读上述两份说明的日文版（`readme.ja.md`、`docs/tutorial.ja.md`）；`docs/` 下其余文档、`tools/` 下的采集工具以及调研脚本为内部资料。音频、已填写的映射清单、数据库数据、模型权重和实际连接凭据由部署方准备。首次运行会下载模型；离线部署须事先准备依赖、镜像和模型缓存。

## 输出与使用范围

- 音频向量库：每首一个 512 维向量，使用 `laion/larger_clap_general`，以 cosine 距离检索。
- 构建账本：保存在 PostgreSQL 中，用于后续跳过未变化的音频。
- 查询服务（推荐服务提供）：`GET /healthz` 和 OpenAI 兼容的 `POST /v1/embeddings`。
- 本地报告：用于检查映射、构建计划、写入结果和查询验证。

生成工具要求文件与曲目 ID 一一对应。同曲目的多个切片应先整理成一个文件。它只检查和生成清单，不会自动截取、拼接或修改音频。

构建成功表示数据已写入并通过相关检查；推荐效果需要在消费系统中另行评估。模型、查询服务和消费系统的配置必须一致。首次使用采用新的 collection 与独立账本 schema；配置与现有版本限制见使用说明。
