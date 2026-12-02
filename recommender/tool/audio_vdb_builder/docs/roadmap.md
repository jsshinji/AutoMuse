# 路线图

builder 阶段的交付状态与待办。「当前状态」一栏截至 2026-10-05。

> 2026-11-12：本工具并入 `TAN_recommender/tool/audio_vdb_builder/`，CLAP 查询服务归推荐服务，客户 ZIP 打包脚本随之移除（[ADR 0007](decisions/0007-merge-into-recommender.md)）。下文「本仓库」指本工具目录，「上游」指仓库根目录的推荐服务；各条状态未因并入而重新核对。
DoD 定义见 [ADR 0006](decisions/0006-reposition-as-builder.md#新的-definition-of-done)。

**本文是项目状态的唯一来源。** readme 与其他文档只引用这里，不各自维护状态。

## 当前状态

| 项 | 状态 |
|---|---|
| `audio_v1`（线上那份） | 84 条，上游 2026-09-22 在其本机 `8101` 实例上确认 `available=True` |
| 本仓库工作副本 | `audio/` 为空：**84 个切片、manifest、播放日志都不在**，`audio_v1` 无法从本机重建 |
| 覆盖 | 84 / 100；上游歌词库 72 首全部在音频库中，另有 12 首仅在音频库 |
| DoD 1（只用本仓库工具重建） | ⚠️ 工具链齐全，但尚未按 runbook 完整走过一次 |
| DoD 2（≥ 100 首且覆盖歌词库） | ❌ 差 16 首 |
| DoD 3（增量补曲） | ⚠️ 盘点已支持多会话（R1）；previewer「已采集」与盘点结果不同步（R7）；未实测 |
| DoD 4（上游严格校验） | ✅ |
| DoD 5（契约变更有记录） | ✅ 自本次起由 [upstream-contract.md](upstream-contract.md) 承担 |
| 测试 | Python 72 passed；previewer 27 passed（2026-10-05 复跑） |
| 文档与代码对齐 | ✅ 2026-10-05 逐项核对（`d21db60`）；发现的不一致见 R8 与 R6 |

## 待办

### R1 · 多会话盘点 ✅ 2026-09-30

盘点改为扫描全部日志与全部录音会话，按开始时间配对、按会话内顺序映射，跨会话以最新为准；
会话级错位整会话拒绝，不再把错位的映射写进 manifest。规则见 [pipeline.md](pipeline.md) ②。
尚未用真实采集走过一遍（随 R3 一起验证）。

### R2 · 采集产物的备份 🔴

`audio_v1` 已经因为 volume 丢失 + 本地切片丢失而无法重建过一次（上游 2026-09-22 记录）。
切片是整条管线里**唯一不可再生**的东西（再生 = 按 runbook 重录 ≈ 每首 33 秒）。
需要决定备份位置（不能进 Git；可以是团队网盘 / 对象存储），并把播放日志、manifest 与 previewer 曲库
`tools/TAN_spotify_previewer/data/tracks.json`（同样被 Git 忽略、不可重建）一起备份。
各产物能否再生见 [configuration.md §4](configuration.md#4-audio-下的产物)。

### R3 · 补齐到 ≥ 100 首 🟡

上游计划把「补齐到 100 首」列为无条件、最高优先级的事项（其 rollout plan §5 方案 A、§8）。
R1 已完成，可以只采新增曲目。补齐前先与上游确认：歌单里要加哪些曲目，是否优先纯器乐曲
（音频分支增益最大、歌词库完全看不到的那部分）。

### R4 · 短曲目（< 30s）的处理 ⚪

previewer 对 `L < 30s` 退化为单段，切片会短于盘点的 30±5s 容差而报错。
需要决定：放宽容差、单独标记，还是不收录。当前 84 首中没有这种情况。

### R5 · 下架曲目 ⚪

`build_index.py` 只追加 / 覆盖，不删除。previewer 曲库会给移除曲目打 `removed_at`，
但 collection 里的向量不会随之消失。是否需要同步删除由上游需求决定。

### R7 · previewer 的「已采集」应以盘点结果为准 🟡

previewer 在播放完成时就写 `collected_at`，不知道盘点是否接受了那次录音。被拒绝会话里的曲目因此
不会再进入「只采集未采集的」队列，目前只能全量重播或手改 `tracks.json`（[runbook](runbook.md#2-盘点)）。
方向：让 previewer 同步时读取 `audio/manifest.jsonl`，以「在 manifest 里」作为已采集的判据。

### R8 · `.env.example` 的 `CHROMA_NAMESPACE` 为空 ✅ 2026-10-05（模板）/ 🟡（已有 `.env`）

线上 `audio_v1`、上游 `.env` 与契约 §2.2 都是 `vector_namespace=default`，但模板里这项是空的。
按模板建库会得到 `vector_namespace=""`：上游按 namespace 过滤，严格模式下一条音频也查不到；
vector id 也随之全变，对线上 `audio_v1` 跑 `--resume` 会**追加一套新 id 的向量**（每首两条），
账本行则被改写成新 id。

- 模板已改为 `CHROMA_NAMESPACE=default`；
- **2026-10-05 之前从模板复制的 `.env` 需要手工补上这一项**；
- 若已经用空 namespace 往某个 collection 写过向量，那个 collection 应弃用重建，不要在其上续建。

### R6 · 代码整理（文档之后）⚪

- `scripts/spike_*.py`、`src/tan_audio_vdb/eval/`、`notebooks/`：调研代码，保留作为换模型时的回归手段，
  但与管线入口分开存放；
- `scripts/build_index.py` 的 `M4` 命名、`audio/cache/m4`、`m4-build-report.json` 等里程碑痕迹；
- ✅ 2026-11-12 `AUDIO_EMBEDDING_MODEL` 与 `CLAP_SERVICE_MODEL`：服务归上游后模板不再列出后者，
  服务直接使用仓库根目录 `.env` 的 `AUDIO_EMBEDDING_MODEL`；剩下的是两份 `.env` 之间的一致，仍靠人工；
- `build_index.py` 的 `CHROMA_PORT` 代码默认仍是旧实例的 `8000`（模板为 `8001`）；
- `AUDIO_ROOT` 只被构建读取，盘点的 `--audio-root`、构建的 `--cache-root` / `--report` 都写死在 `audio/` 下
  （[configuration.md](configuration.md#22-账本与音频)）；
- 构建不检查已有 collection 里向量的 `vector_namespace` 与当前配置是否一致（R8 的根因之一）；
- `data/cache/` 由 Git 跟踪（`.gitkeep`），但没有任何代码使用，是调研阶段的遗留；
- `.env.example` 里的 `LYRICS_COLLECTION`、`FUSION_WEIGHT_*` 本仓库代码不读，只是与上游的对照；
- 账本唯一约束 `(spotify_track_id, model_name, model_version)` 不含 `collection_name` /
  `prompt_version`，且 `mark_upserted` 以它做 `ON CONFLICT DO UPDATE`。同一模型建第二个 collection
  （如换 `prompt_version` 的 `audio_v2`）时，会**静默覆盖** `audio_v1` 的账本行；之后对 v1 跑 `--resume`
  会把每首都判为未入库而重写。需要在建 v2 之前改掉。

## 待确认（需要人来回答）

| # | 问题 | 为什么需要回答 |
|---|---|---|
| Q1 | 通过 Spotify 播放 + 系统环回录音来采集切片，合规依据是什么？ | ADR 0004 原写「不实现任何抓取逻辑」，`tools/` 并入后不再成立（ADR 0006）。在确认前，产物只在本地使用、不分发 |
| Q2 | `docker-compose.chroma-cosine.yml` 这个 Chroma 实例归谁管？ | 它同时承载上游歌词库。volume 的备份、升级、删除都会影响上游 |
| Q3 | CLAP endpoint 是否需要容器化 / 常驻？ | 上游 v1 结论为继续用开发脚本（查询向量已按进程缓存）；2026-11-12 起服务归上游，由上游的部署文档回答；若上游改为动态音频 query 需重新评估 |
| Q4 | previewer 旧仓库的 Spotify Client Secret 是否已轮换？ | 其 [HANDOFF.md](../tools/TAN_spotify_previewer/docs/HANDOFF.md) §3.1 记录旧密钥曾被推送到 GitHub 历史，当时未轮换 |
