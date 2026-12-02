# 文档地图（内部）

本文是内部资料地图。`docs/` 下只有使用说明（日文版）面向客户。

本工具原为独立仓库 `TAN_audio_VDBBuilder`，2026-11-12 并入 `TAN_recommender/tool/audio_vdb_builder/`（[ADR 0007](decisions/0007-merge-into-recommender.md)）。并入之前写成的文档里，「本仓库」指本工具目录，「上游」指同一仓库根目录下的推荐服务，`../TAN_recommender/...` 形式的路径对应现在的仓库根目录。CLAP 查询服务已归推荐服务（`src/tan_recommender/clap_service/`）。

## 客户交付

客户流程为：本地音频 → 对应主库曲目（ID 命名或 CSV）→ manifest 校验 → 构建 → 查询服务 → 验收。
面向客户的文档只有 readme 和使用说明两份，客户阅读日文版：

| 日文版（客户用） | 中文版（内部工作稿） |
|---|---|
| [readme.ja.md](../readme.ja.md) | [readme.md](../readme.md) |
| [tutorial.ja.md](tutorial.ja.md) | [tutorial.md](tutorial.md) |

**修改说明时先改中文版，再同步日文版**；[`tests/test_docs_sync.py`](../tests/test_docs_sync.py)
比对两版的章节标题数与全部 PowerShell 命令行，未同步时测试失败。
调研、ADR、交接、规格书以及其余维护文档为内部资料。

本工具随 `TAN_recommender` 仓库一起交付，不再单独打包：并入之前生成客户 ZIP 的
`scripts/package_delivery.py` 及其测试已移除（[ADR 0007](decisions/0007-merge-into-recommender.md)）。
需要只交付部分文件时，范围按仓库整体的交付方式决定。

正式模型编码、数据库写入和消费系统联调按交付环境另行验收，不能由自动测试替代。

下方为内部资料地图；其中旧采集流程、实测数量和交付状态保留原有日期，客户使用以上述两份文档为准。

## 构成

```text
docs/
├── README.md               本文：文档地图与写作约定
│
│   ── 交付面（对上游的承诺）──────────────────────────────
├── upstream-contract.md    交给 TAN_recommender 的 collection / endpoint / 账本，字段级定义与变更规则
│
│   ── 上手与操作 ─────────────────────────────────────────
├── tutorial.md             客户使用说明（中文工作稿）：本地音频对应主库曲目，逐步到建库与验收
├── tutorial.ja.md          同上日文版，客户阅读这一份
├── runbook.md              日常：采集 / 盘点 / 构建 / 起服务 / 验收 / 回滚（参考式，带报错对照表）
│
│   ── 参考 ───────────────────────────────────────────────
├── pipeline.md             四段管线的输入、输出、映射规则与不变量
├── configuration.md        每个环境变量与命令行参数：谁读取、默认值、注意事项
│
│   ── 状态 ───────────────────────────────────────────────
├── roadmap.md              交付状态（DoD 逐条）、待办 R*、待确认 Q* —— 项目状态的唯一来源
│
│   ── 决策 ───────────────────────────────────────────────
├── decisions/              ADR 0001–0007 + 模板 0000；已冻结的设计及其理由
│
│   ── 内部参考（非客户文档）───────────────────────────────
├── specifications/         日文软件规格书（.docx，面向非工程师读者）；_build/ 下是生成脚本，正文以脚本为准
├── presentations/          说明用幻灯片；audio-vdb-overview(.ja).pptx 面向音乐创作者介绍音频向量库与 CLAP（中文 / 日文）
│
│   ── 快照与归档（不再更新）──────────────────────────────
├── handoff/
│   └── tan-recommender-handoff.md   2026-09-20 交给上游的交接快照
└── surveys/                调研阶段 M0–M5 的实测记录
```

采集工具的文档随工具放在 `tools/` 下：
[previewer readme](../tools/TAN_spotify_previewer/readme.md)、[loopback README](../tools/TAN_audio_loopback/README.md)。

## 按角色读

| 你是 | 先读 | 再读 |
|---|---|---|
| 上游 `TAN_recommender` 的开发者 | [upstream-contract.md](upstream-contract.md) | [roadmap.md](roadmap.md) 的待确认事项；ADR [0001](decisions/0001-dual-collection-weighted-fusion.md)、[0005](decisions/0005-clap-with-audio-caption-query.md) |
| 客户与首次建库的人 | [tutorial.md](tutorial.md)（客户读 [日文版](tutorial.ja.md)） | 同文的配置参考与排错 |
| 日常补曲 / 重建的操作者 | [runbook.md](runbook.md) | [configuration.md](configuration.md) |
| 接手维护本仓库的开发者 | [pipeline.md](pipeline.md)、[configuration.md](configuration.md) | [roadmap.md](roadmap.md)、[decisions/](decisions/)；换模型时读 [surveys/](surveys/README.md) |

## 按「我想……」查

| 我想 | 看 |
|---|---|
| 知道本仓库交给上游什么、字段怎么定义、改了要通知谁 | [upstream-contract.md](upstream-contract.md) |
| 从客户本地音频建好库 | [tutorial.md](tutorial.md) |
| 动手采集 / 盘点 / 建库 / 起服务 / 验收 / 回滚 | [runbook.md](runbook.md) |
| 理解数据怎么从歌单变成向量、每段保证什么 | [pipeline.md](pipeline.md) |
| 查某个配置项或命令行参数 | [configuration.md](configuration.md) |
| 知道交付到哪一步、还缺什么、有哪些问题等人回答 | [roadmap.md](roadmap.md) |
| 知道某个设计为什么是这样 | [decisions/](decisions/) |
| 换模型或重新评估检索方案 | [surveys/](surveys/README.md)（初筛标准与必做 baseline 仍然有效） |
| 用非技术语言向相关方说明本软件 | [specifications/](specifications/_build/README.md)（日文软件规格书，内部参考；内容为并入前的独立仓库形态） |

## 优先级

冲突时：**契约 > ADR > 其他现行文档 > 快照 / 归档**。代码与文档冲突时以代码为准，并修正文档。

## 快照与归档

| 文档 | 性质 |
|---|---|
| [handoff/tan-recommender-handoff.md](handoff/tan-recommender-handoff.md) | 2026-09-20 交给上游的交接快照。开头列出了此后被推翻的内容 |
| [surveys/](surveys/README.md) | 调研阶段 M0–M5 的实测记录，文中的「当前」「下一步」均指当时 |
| [specifications/](specifications/)、[presentations/](presentations/) | 规格书与幻灯片写于并入之前，仍按独立仓库 `TAN_audio_VDBBuilder`（含查询服务与客户 ZIP）描述 |
| [previewer docs/HANDOFF.md](../tools/TAN_spotify_previewer/docs/HANDOFF.md) | previewer 并入前的交接记录（2026-09-13）。仓库地址、`logs/` 路径已过时；「踩过的坑」一节仍然有效 |
| [previewer docs/DEVLOG.md](../tools/TAN_spotify_previewer/docs/DEVLOG.md) | previewer 开发期的原始需求、里程碑与验收记录 |

ADR 0001–0005 与归档文档中的「readme §N」指调研阶段的旧 readme（`git show 2f8d96c:readme.md`），对应关系见 [surveys/README.md](surveys/README.md)。

## 写文档的约定

- 数字写实测值并注明日期与来源，不写估计；
- 引用代码写 `文件:行号` 或函数名；引用上游写其仓库内路径与读取时的 commit；
- **状态只写在 [roadmap.md](roadmap.md)**。其他文档需要提到进度时链接过去，不另抄一份；
- 契约的任何变化都要同时改 [upstream-contract.md](upstream-contract.md)，并视情况新增 ADR；
- 新增或修改配置项、命令行参数时，同时改 [configuration.md](configuration.md) 与 `.env.example`；
- 状态、默认值、对外承诺有变化时，同步更新日文规格书（改 `specifications/_build/build_spec.js` 后重新生成，不要直接改 .docx）；
- 新 ADR 从 [decisions/0000-template.md](decisions/0000-template.md) 复制，「被否决的方案」必须写明原因；
- **不要移动现有文档的路径**：`handoff/tan-recommender-handoff.md` 被上游 rollout plan 引用；
  `upstream-contract.md` 与 `surveys/` 下的文件被 `src/` 的注释和自动生成的 notebook 引用。
