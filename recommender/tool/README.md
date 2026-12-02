# tool

离线/运维工具，每个子目录都是独立的 uv 项目，有各自的 `pyproject.toml`、依赖和运行环境，彼此不互相引用。

| 目录 | 用途 |
|---|---|
| [lyric_vdb_builder/](lyric_vdb_builder/README.md) | 建库工具：PostgreSQL / Chroma 部署、Spotify 与 LRCLIB 数据导入、歌词切块与 embedding 同步 |
| [audio_vdb_builder/](audio_vdb_builder/readme.md) | 音频向量库构建工具：把本地音频对应到主库曲目，用 CLAP 编码后写入 Chroma 的音频 collection（如 `audio_v1`）。检索时的 CLAP 查询向量服务不在这里，而在推荐服务内（根目录 `scripts/serve_clap_embeddings.py`）。使用说明见 [tutorial.md](audio_vdb_builder/docs/tutorial.md) |
| [settings_ui/](settings_ui/README.md) | 推荐服务 `.env` 配置管理 GUI（Gradio） |

运行某个工具时先进入对应子目录，再执行 `uv run ...`。
