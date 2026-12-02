# M0 音频盘点

- **日期**：2026-09-18
- **状态**：✅ 数据质量通过；⚠️ 覆盖量 84/100
- **输入**：`audio/*.wav` 与 `audio/logs/play-20260918-155331.jsonl`
- **可复现命令**：`python scripts/inventory_audio.py`

## 结果

| 检查项 | 结果 |
|---|---|
| 音频文件 | 84 |
| 成功解码 | 84/84 |
| Spotify ID 映射 | 84/84（100%） |
| 唯一 Spotify ID | 84 |
| 时长（最短 / 中位 / 最长） | 31.028 / 31.263 / 32.735 秒 |
| 采样率 | 全部 48,000 Hz |
| 声道 | 全部双声道 |
| 位深 | 全部 16-bit PCM |
| 总体积 | 505,670,256 bytes（约 0.471 GiB） |

全部文件处于 30±5 秒的容差内，没有解码失败、缺失 ID、重复 ID 或未配对日志记录。
当前唯一警告是曲目数尚未达到仓库 Definition of Done 要求的 100 首；这不阻塞 M2b，
但在 M4 全量构建验收前还需要补充至少 16 首。

## 映射规则与产物

录音文件末尾使用一基序号（例如 `_01.wav`），播放日志中的 `track_start.index`
使用零基序号。`scripts/inventory_audio.py` 对二者做显式映射并生成：

- `audio/manifest.jsonl`：后续 embedding 与入库使用的稳定曲目清单；
- `audio/inventory-report.json`：完整机器可读盘点结果。

这两个产物与原始音频一起被 Git 忽略。后续流程必须消费 manifest，不能重新依赖目录顺序。
