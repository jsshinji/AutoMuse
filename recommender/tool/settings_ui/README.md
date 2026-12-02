# settings_ui

推荐服务 `.env` 的配置管理 GUI，基于 Gradio。

状态：**P3 + 易用性改进。** 可以查看每个配置的实际生效值、来源和校验结果，在界面上修改和保存，并提供连接检查、预设和备份恢复。

## 界面

界面提供日文、中文、英文三种语言，**默认日文**：`/` 为日本語，`/zh` 为中文，`/en` 为 English，页首导航栏可切换。各页面的校验结果、连接检查和保存提示也使用该页面的语言。

- **快速开始**（页首，可折叠）：使用步骤和预设。`.env` 不存在时自动展开；
- **配置项**：按分组分页。每项显示说明、`环境变量名`、默认值和当前来源；下方的“常用值”按钮一键填入默认值或常用值（如 llama.cpp / Ollama / OpenAI 的地址、各 embedding 模型的维度），有回退字段的项还提供“留空 · 使用 …”。依赖的开关关闭时，常用值按钮随之隐藏。输入框为空时的占位文字说明留空的含义；
- **参数说明**：全部配置项的一览表（分组、名称、环境变量、默认值、常用值、说明），可搜索；
- 说明、常用值都来自 `settings.py` 中各字段的 `ui(help=..., examples=...)`（中文原文），与 `.env.example` 同源。新增字段时请同时写 `help`，并在 `field_text.py` 中补上日文和英文；测试会检查每个字段都有说明和三种语言的译文、每个常用值都能通过校验。新增界面文案时在 `i18n.py` 中同时写三种语言，测试会检查语言齐全且占位符一致。

## 保存时会发生什么

- 只改写目标键所在的行，注释、空行、顺序、换行符（CRLF/LF）保持不变；新增的键放在文件末尾 `# --- managed by settings UI: <分组> ---` 段中；
- 页面底部实时显示待保存的 diff 和保存后的校验结果。以下情况不能保存：保存后出现新的错误、修改的字段本身有错误、高风险修改未勾选确认、`.env` 在打开页面后被其他程序修改过；
- 保存前把原文件备份到 `.env.bak/`（保留最近 20 份），再原子替换；每次保存追加一行到 `.env.bak/settings-audit.log`，密钥只记录打码后的值；
- 保存后需重启推荐服务才会生效；用 `recommender_start.bat`（控制台窗口）启动的推荐服务会因 `--reload-include .env` 自动重启。页首显示推荐服务是否在运行。

## 其他功能

| 位置 | 作用 |
|---|---|
| 快速开始 → 预设 | 以仓库中的 `.env.*.example` 为预设（下拉框显示文件首行注释作为说明），把勾选的差异项填入表单（不直接保存）；预设中为空的密钥不会覆盖你的密钥 |
| 快速开始 → 检索模式预设 | 纯歌词 RAG / 纯音频 RAG / 混合 RAG 三个局部预设（定义在 `service.RETRIEVAL_PRESETS`），只改音频总开关、融合权重和音频 A/B（关闭，使该模式作用于全部请求）。纯音频 = 歌词 0 / 音频 1：歌词检索仍会执行，只作为音频无结果时的回退。音频 collection 与 CLAP 地址只在当前为空时默认勾选。选择后显示该模式的说明，实验总览中显示当前“检索模式” |
| 连接检查 Tab | 用表单中的值（含未保存的修改）检查数据库与迁移版本、Chroma collection 及其 metadata、LLM `/models`、歌词与 CLAP 向量维度、Spotify 配置、推荐服务。只读，不创建 collection，不产生生成费用 |
| 备份与恢复 Tab | 查看 `.env.bak/` 中的备份，预览恢复后的变化和校验结果后恢复 |
| 其他键 Tab | `.env` 中推荐服务不读取的键（含疑似拼写错误）和其他组件使用的键 |

密钥输入框留空表示不修改，勾选“清空”写入空值。`DATABASE_URL` 中的密码显示为 `***`，保留 `***` 保存即沿用原密码。

## 运行

```bat
cd tool\settings_ui
uv run python app.py
```

或双击 `settings_ui_start.bat`。首次运行时 uv 会创建本目录下的 `.venv`。默认打开 <http://127.0.0.1:7860>。

| 参数 | 说明 |
|---|---|
| `--env-file PATH` | 要编辑的 `.env`，默认是推荐服务读取的仓库根目录 `.env` |
| `--port N` | 端口，默认 7860，也可用环境变量 `SETTINGS_UI_PORT` |
| `--no-browser` | 不自动打开浏览器 |
| `--recommender-url URL` | 推荐服务地址，用于状态显示和 Spotify 回调检查，默认 `http://127.0.0.1:18090`，也可用 `SETTINGS_UI_RECOMMENDER_URL` |

只监听 `127.0.0.1`，不提供公网分享、MCP 和 API 文档页，这些都写死在代码里。在共用电脑上，启动前设置环境变量 `SETTINGS_UI_PASSWORD`（可选 `SETTINGS_UI_USER`，默认 `admin`）即可启用登录。

## 结构

| 文件 | 职责 |
|---|---|
| `env_file.py` | 用 python-dotenv 的解析器无损读取 `.env`（逐字节可还原）；保留格式的写回 |
| `schema.py` | 从 `RecommenderCoreSettings` 的 UI 元数据生成分组和字段描述 |
| `rules.py` | 跨字段规则与实验总览，每条规则对应服务中的实际行为 |
| `service.py` | `SettingsAdmin`：`load()` 来源判定、逐字段校验、密钥打码；`plan()` / `save()` 生成 diff、校验、备份、写入、审计；`check()`、预设、备份恢复 |
| `checks.py` | 连通性检查，复用推荐服务的 AI factory 与 Chroma collection 校验 |
| `app.py` | Gradio 界面：展示、表单与事件绑定，不含业务逻辑；每种语言一个页面 |
| `i18n.py` | 界面与服务端消息的三语文案（日、中、英并列），`t(lang, key, **params)` |
| `field_text.py` | 各分组与字段说明的日文、英文译文；中文原文在 `settings.py`，由 `schema.localize()` 叠加 |

`app.py` 在任何 import 之前先保存 `os.environ` 副本，来源判定只使用这份副本，避免被 import 过程中对环境变量的修改干扰（`tan_recommender` 过去在 import 时会 `load_dotenv`，已在 P3 移除）。

## 依赖

独立 uv 项目，不依赖 `tool/lyric_vdb_builder/`。通过 editable path 依赖引入仓库根目录的 `tan-recommender` 包，Gradio 只安装在本目录的环境中。

## 测试

```bat
cd tool\settings_ui
uv run --extra dev pytest
```
