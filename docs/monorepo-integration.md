# mono 仓库整合记录

- **日期**：2026-11-13
- **范围**：把 `TAN_mimamori` 与 `TAN_recommender` 两个独立仓库并入本仓库

## 来源

| 目录 | 来源仓库 | 导入的提交 |
|---|---|---|
| `mimamori/` | `jsshinji/TAN_mimamori` | `4219f01`（main） |
| `recommender/` | `jsshinji/TAN_recommender` | `b8bd26d`（main） |

导入的是这两个提交的**文件快照**（`git archive`），不含提交历史。需要查更早的历史或 `git blame` 时，回到原仓库。

## 决策

1. **只导入当前快照，不迁移历史。** 新仓库从干净的历史开始；代价是历史只能在原仓库查。
2. **两个服务保持为独立项目。** 目录各自保留原结构，各用各的 `pyproject.toml`、`uv.lock`、虚拟环境和 `.env`；仓库根目录不设公共 Python 环境或 workspace。两者之间原本就只有 HTTP 调用，没有代码导入。
3. **不合并重复的契约模型。** `recommender_service_models.py` 在两边各有一份，本次不动；抽成共享包需要其中一个项目把另一个当依赖安装，留作后续工作。
4. **文档只修正会失效的路径，不批量改名。** `TAN_mimamori`、`TAN_recommender` 继续作为服务名称使用；约定见根 [README](../README.md) 的“阅读子项目文档时的约定”。

## 导入时的改动

除新增根目录的 `README.md`、`README.ja.md`、`.gitignore` 和本文外，对快照做了以下修改：

| 文件 | 改动 |
|---|---|
| `recommender/README.md` | 加 mono 仓库位置说明；目录树根改为 `recommender/`；指向 mimamori 设计文档的路径改为 `../mimamori/...` |
| `recommender/src/tan_recommender/application/recommendation_v2/effect_scoring.py` | docstring 中的设计文档路径（仅注释） |
| `recommender/tests/README.md`、`README.ja.md` | 测试计划路径改为实际位置 `mimamori/docs/testing/done/test_plan_zh.md` |
| `recommender/docs/operations/deployment.md`、`deployment.ja.md` | 部署目录示例改为 `C:\deploy\prompt-generation-app\recommender`；说明“仓库根目录”指 `recommender\` |
| `recommender/tool/audio_vdb_builder/docs/tutorial.md`、`tutorial.ja.md` | 示例路径改为 `C:\prompt-generation-app\recommender\...` |
| `mimamori/docs/README.md`、`mimamori/backend/README.md`、`mimamori/test/README.md` | 加位置说明；推荐服务从“外部仓库”改为同仓库的相邻目录 |
| 两个 `CHANGELOG.md` | 各加一条迁入记录 |

代码逻辑没有改动。

## 未处理的事项

- 两边的日文规格书、取扱説明書、幻灯片（docx / pptx）及其生成脚本仍按独立仓库描述，未重新生成。
- `recommender/tool/lyric_vdb_builder` 的默认 LRCLIB User-Agent 里仍是原仓库地址 `github.com/jsshinji/TAN_recommender`。
- 带日期的验收记录、`plans/done/`、`archive/` 中的旧路径保持原样。
- `recommender/tests/unit/test_query_snapshot.py::test_treatment_query_snapshot_is_replayable` 依赖本地 `recommender/.env` 中的 `CHROMA_NAMESPACE`：没有 `.env` 的全新检出中会失败（设置 `CHROMA_NAMESPACE=default` 后通过）。这是原仓库就有的行为，与迁移无关，尚未修。
- 原仓库中误入版本管理的 Word 锁文件 `docs/specifications/~$N_recommender_software_spec_ja_v1.0.docx` 没有带过来。
- 没有 CI 配置；原仓库也没有。
- 原仓库的处置（加迁移说明、归档）尚未进行。

## 后续：改名为 AutoMuse

- **日期**：2026-12-08
- 本仓库由 `prompt-generation-app` 改名为 `AutoMuse`，远程仓库为 `github.com/jsshinji/AutoMuse`。
- 已改为新名称的文档：根 `README.md`、`recommender/README.md`、`mimamori/docs/README.md`、`recommender/docs/README.md`、`recommender/docs/operations/deployment.ja.md`（部署目录示例为 `C:\deploy\AutoMuse\recommender`）、`recommender/tool/audio_vdb_builder/docs/tutorial.md`、`tutorial.ja.md`（示例路径为 `C:\AutoMuse\recommender\...`）。两个 `CHANGELOG.md` 各加一条改名记录。
- 上文“导入时的改动”一节记录的是当时的路径，保持原样。
