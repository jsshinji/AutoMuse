# 日文软件规格书生成脚本

生成 [`../TAN_audio_VDBBuilder_software_spec_ja_v1.0.docx`](../TAN_audio_VDBBuilder_software_spec_ja_v1.0.docx)（『TAN 音の特徴データ作成システム（TAN_audio_VDBBuilder）ソフトウェア仕様書』，面向非工程师读者）。版式、样式、章节结构与 `TAN_recommender/docs/specifications/_build/` 的推荐服务规格书一致，几份文档作为一套交付。正文以本目录的脚本为准，不要直接在 Word 里改了不回写，否则下次生成会被覆盖。

| 文件 | 作用 |
|---|---|
| `build_spec.js` | 正文、表格、样式；用 npm `docx` 生成 .docx |
| `figures.py` | 生成 `fig/` 下的三张图（matplotlib，字体 Yu Gothic） |
| `fig/` | 已生成的图，`build_spec.js` 直接读取 |
| `finalize.ps1` | 用 Word 打开 .docx 更新目录并保存，可选导出 PDF 检查版式 |

## 生成步骤（Windows）

在本目录执行：

```powershell
npm install                                              # 首次
uv run --no-project --with matplotlib python figures.py  # 仅在修改图时需要
node build_spec.js                                       # 输出到 ../TAN_audio_VDBBuilder_software_spec_ja_v1.0.docx
.\finalize.ps1                                           # 更新目录；加 -Pdf <路径> 可同时导出 PDF
```

`finalize.ps1` 需要本机安装 Microsoft Word。不运行它时，打开文件时 Word 会提示更新域，目录才会显示。

## 修改时注意

- 内容依据的代码基线写在第 0 章（当前 `15f8ba0`）。功能、默认值或状态变化时，同步更新正文、附录 B 的设置项和改订履历。
- 状态与数值的来源：现状与待办以 [`docs/roadmap.md`](../../roadmap.md) 为准；配置默认值以 [`docs/configuration.md`](../../configuration.md) 为准；实测数字以 `docs/surveys/` 下的记录为准。不要写没有记录的数字。
- 区分"実装済み / 動作確認済み / 効果確認済み"三层，与推荐服务规格书的定义相同。不要把 84 首的开发环境验证写成选曲效果已验证。
- 用语与推荐服务规格书保持一致（音の特徴データ、音の特徴サービス、ベクトルデータベース、厳格チェック等）。引用推荐服务侧的行为时以其规格书为准。
- 与 `TAN_recommender` 的模板相比，`table()` 多了两处：表格使用固定布局（`TableLayoutType.FIXED`，否则 Word 会按不可断行的设置名、URL 自动调整列宽），以及按列指定字号（附录 B 的设置名列用 8.5pt）。
