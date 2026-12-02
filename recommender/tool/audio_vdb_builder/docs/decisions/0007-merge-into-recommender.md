# ADR 0007 — 并入 TAN_recommender：建库留在 tool/，查询服务归推荐服务

- **状态**：accepted
- **日期**：2026-11-12
- **关闭**：roadmap Q3 的归属部分（CLAP endpoint 由谁维护）；补充 ADR 0006 的「仓库定位」

## 背景

ADR 0006 把本项目定位为独立仓库 `TAN_audio_VDBBuilder`：构建 `audio_v1`，并提供 CLAP 查询向量服务。
此后推荐服务为了不依赖另一个仓库的运行环境，已经把查询服务复制了一份
（`TAN_recommender` `bf6815e`：`src/tan_recommender/clap_service/`、`scripts/serve_clap_embeddings.py`、
`clap_start.bat`，来源 `TAN_audio_VDBBuilder@8237e1d`）。结果是同一个 endpoint 有两份实现、两套启动方式，
而建库工具与它唯一的消费者分在两个仓库里，配置对照（契约 §7）要跨仓库维护。

## 决策

把本项目整体并入 `TAN_recommender` 仓库，按职责拆成两处：

| 部分 | 位置 | 运行环境 |
|---|---|---|
| 建库：manifest 生成、盘点、索引构建、账本、评测与调研脚本、采集工具、文档 | `tool/audio_vdb_builder/`（本目录） | 本目录自己的 `pyproject.toml` / `uv.lock` / `.env`，与 `tool/lyric_vdb_builder/` 同样是独立 uv 项目 |
| 查询向量 endpoint | 仓库根目录 `src/tan_recommender/clap_service/`、`scripts/serve_clap_embeddings.py`、`clap_start.bat` | 推荐服务的环境（`--extra clap`）与仓库根目录的 `.env` |

查询服务只保留推荐服务里的那一份。本目录不再包含 `src/tan_audio_vdb/service/`、
`scripts/serve_clap_embeddings.py`、`tests/test_clap_embeddings_api.py` 和 `service` 依赖组
（对应的测试是仓库根目录的 `tests/unit/test_clap_embeddings_api.py`）。

Python 包名 `tan_audio_vdb`、collection / 账本 / vector id 的定义都不变，已建好的 `audio_v1` 不受影响。

## 影响

### 上游影响

- 推荐服务的代码不变；`clap_service` 的 docstring、README 与部署文档改为指向本目录。
- 配置仍是两份 `.env`（本目录一份、仓库根目录一份），对照关系见契约 §7；
  `CLAP_SERVICE_*` 只写在仓库根目录的 `.env`。
- **文本编码有两份实现**：`clap_service/encoder.py`（查询侧）与本目录
  `src/tan_audio_vdb/embedding/audio_encoders.py` 的 `encode_text`（构建时的冒烟查询）。
  两个 uv 项目互不导入，所以没有合成一份；改模型或预处理时两处同步，
  两份 `pyproject.toml` 的 `transformers` 约束也一起改。

### 客户交付

并入前由 `scripts/package_delivery.py` 生成只含建库程序与两份日文说明的客户 ZIP。
查询服务移出后，这个包不再自成一体，脚本及其测试已移除；本工具随 `TAN_recommender` 仓库交付。
原测试中「中日两版说明的章节数与命令一致」的检查保留为 `tests/test_docs_sync.py`。
「包内不出现内部资料」的检查随打包一起取消。

### 回滚

并入是文件移动加删除一份重复实现：原仓库 `TAN_audio_VDBBuilder`（`39fce91`）保留完整历史，
需要时可从那里恢复独立形态。并入时没有迁移 Git 历史。

## 被否决的方案

- **保持两个仓库，只删掉推荐服务里的那份服务副本**：推荐服务又得依赖另一个仓库的运行环境才能做音频检索，
  正是 `bf6815e` 要解决的问题。
- **把建库代码并进推荐服务的主包与主环境**：建库需要 `librosa` / `soundfile` 等音频依赖和独立的账本逻辑，
  推荐服务运行时用不到；`tool/` 下的工具约定为各自独立的 uv 项目。
- **在本目录保留一份可独立启动的查询服务**：继续是两份实现，且客户会面对两种启动方式。
- **让两处共用一份文本编码实现**：需要其中一个 uv 项目把另一个当依赖安装，违反 `tool/` 的独立约定；
  代价是上面提到的人工同步。
