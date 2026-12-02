# 概览幻灯片生成脚本

生成面向音乐创作者的音频向量库概览幻灯片，中日两版逐页对应（各 19 页）。正文以本目录的脚本为准，不要只在 PowerPoint 里改了不回写，否则下次生成会被覆盖。

| 输出 | 标题 | 脚本 |
|---|---|---|
| [`../audio-vdb-overview.pptx`](../audio-vdb-overview.pptx) | 『用“声音”找到合适的歌：音频向量库概览』（中文） | `build_deck.js` |
| [`../audio-vdb-overview.ja.pptx`](../audio-vdb-overview.ja.pptx) | 『「音」でぴったりの曲を見つける：音声ベクトルDB 概要』（日文） | `build_deck_ja.js` |

| 文件 | 作用 |
|---|---|
| `deck_common.js` | 两版共用的主题配色、版式、图标与绘图辅助函数，以及写入主题配色和东亚字体的收尾步骤 |
| `build_deck.js` / `build_deck_ja.js` | 各语言每一页的内容、坐标和演讲备注；用 npm `pptxgenjs` 生成 .pptx |
| `preview.ps1` | 用 PowerPoint 逐页导出 PNG 到 `preview/`（不入库），检查文字溢出 |

## 生成步骤（Windows）

在本目录执行：

```powershell
npm install                # 首次
npm run build              # 生成中日两版到 ../；单独生成：node build_deck.js / node build_deck_ja.js [输出路径]
.\preview.ps1 -Deck ..\audio-vdb-overview.ja.pptx   # 可选；需要本机安装 PowerPoint，默认检查中文版
```

## 修改时注意

- **两版逐页对应。** 改内容时先改中文版，再同步日文版；两个脚本的页序、坐标和图标保持一致，只在文字放不下时单独调整字号或断行。
- 受众是音乐创作者：正文避免专业词汇。不得不用的词在正文后加 `＊`（脚本会渲染成上标 `*`），并在最后几页的术语表中补上说明。
- 数字只用有记录的值。第 11 页的判断正确率（50.6% / 76.3%）来自 [ADR 0005](../../decisions/0005-clap-with-audio-caption-query.md) 与 [M2b 实测](../../surveys/spike-m2b-audio-retrieval.md)（2026 年 9 月，50 首标注曲目）。示例场景、学习材料示例和检索结果是示意，页面上已注明。
- “认识 CLAP”一节（第 6–11 页）：简历、学习方式、官方示例、怎样听一段片段、两只“耳朵”、描述方式。模型事实取自官方资料（2026 年 11 月查阅），更新时重新核对：
  - Hugging Face 模型页 <https://huggingface.co/laion/larger_clap_general>：官方一句话介绍、通用版的训练范围、许可（Apache-2.0）、狗叫声示例（99.9% / 0.1%）、月下载量；
  - GitHub <https://github.com/LAION-AI/CLAP>：LAION、ICASSP 2023、代码许可（CC0）、训练数据因版权未公开、星数；
  - 论文 <https://arxiv.org/abs/2211.06687>：2022 年 11 月公开、LAION-Audio-630K（633,526 组）、标签改写成句子（keyword-to-caption）；
  - transformers 文档 <https://huggingface.co/docs/transformers/model_doc/clap>：默认输入约 10 秒、长音频取样几段再综合（fusion）。
  - 与本项目实现相关的部分（48 kHz 单声道、固定随机种子）以 `src/tan_audio_vdb/embedding/audio_encoders.py` 为准；选型背景见 [模型调研](../../surveys/audio-embedding-landscape.md)。
- 配色：珊瑚红表示“提神 / 动感”，青绿色表示“安静 / 舒缓”，在 `deck_common.js` 中统一定义。
- 字体：中文版微软雅黑，日文版 Meiryo UI。脚本会写入主题的东亚字体位，避免在其他语言的系统上被替换成当地默认字体。
- 日文用语：“提神 / 放松”对应曲库歌单名「元気を出す / 落ち着く」；片段称「切り出し音源」，曲库称「楽曲ライブラリ」，曲目编号称「楽曲ID」。
- 中日文换行由 PowerPoint 决定。改文字后用 `preview.ps1` 检查；需要固定断行时在字符串中写 `\n`。
