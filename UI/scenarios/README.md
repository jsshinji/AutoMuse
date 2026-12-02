# scenarios/ — 回放场景文件

> 状态（2026-12-02）：只有两个手工编写的场景（`composed_*`，画面上显示“シミュレーション”），真实录制的场景尚未入库。格式见[展会模式 §3](../docs/04-demo-mode.md#3-场景文件格式)，录制与入库见 [§4](../docs/04-demo-mode.md#4-录制)。
>
> 这里的每个有效场景都会进入待机循环（除非设置了 `UI_ATTRACT_SCENARIOS`），不要把测试用的文件留在这里。

| 路径 | 内容 | 是否入库 |
|---|---|---|
| `scenarios/*.jsonl` | 经过审阅、用于展会的场景 | 入库 |
| `scenarios/recorded/` | 操作员控制台录制的原始文件（`rec_*.jsonl`；录制中为 `.jsonl.part`） | 不入库（见 `UI/.gitignore`） |

场景文件只记录等级、数值和曲目元数据，**不包含人脸图像或原始视频**。录制时 `driver_id`、`context_id` 等标识已替换为演示值。入库前仍需人工审阅：用 `server/tools/promote_recording.py` 截取片段，确认曲目信息可以公开展示、被录制的人同意展示。
