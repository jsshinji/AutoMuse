# 同类产品 UI 调研

- **调研日**：2026-12-02
- **方法**：网络检索公开资料（新闻稿、媒体报道、产品页面）

## 注意事项

- 多数车企的情绪感知功能是 CES 概念展示。媒体报道多描述它们“做什么”，很少描述画面“长什么样”。找不到画面依据的地方，下文会注明。
- 部分官方页面（奔驰 CES 2024、Harman 博客、Smart Eye 的资料 PDF）访问时已失效，相关内容依据的是搜索引擎摘要或二手报道，标为“未核实”。
- 下文“对我们的启示”是我们的推断，不是被调研方的说法。

## 1. 车企的车内健康 / 情绪功能

| 产品 | 做什么、怎么呈现 | 对我们的启示 | 来源 |
|---|---|---|---|
| 奔驰 Energizing Comfort / Energizing Coach | 把灯光、音乐、空调、香氛、按摩组合成“程序”（清新、温暖、活力等），每个程序有自己的配色、环绕声景和动画；Coach 可结合 Garmin 手表的压力和心率推荐程序，MBUX 可显示脉搏并与以往行程比较。压力本身如何绘制未找到官方说明（未核实） | 把 `calm_down` / `refresh_up` 做成有名字、有配色的两种“模式” | [Automotive World](https://www.automotiveworld.com/news/meet-the-s-class-digital-luxury-well-being/)、[CAR](https://carmagazine.co.uk/car-news/tech/mercedes-energising-comfort-how-does-it-work)、[TechRadar](https://techradar.com/news/mercedes-benz-and-garmin-smartwatch-could-tell-your-car-how-stressed-you-are) |
| 奔驰 MBUX Virtual Assistant（CES 2024） | 一颗用 Unity 渲染的发光“星”，用颜色、亮度、强度表达平静、兴奋等情绪 | 抽象的光形象能传达“系统在关注你”，又避免拟人形象的违和感，契合“見守り” | [Ubergizmo](https://www.ubergizmo.com/2024/01/mercedes-benz-ces-2024/)、[Just Auto](https://www.just-auto.com/newsletters/ces2024-more-on-that-mbux) |
| Kia READ（CES 2019，与 MIT Media Lab） | 读取表情、心率、皮肤电，调整车舱：调暗灯光并播放放松音乐、座椅随音乐振动。展台用座舱模型，观众坐进去看车舱对自己作出反应 | 功能上与我们最接近；展台的吸引点是“坐下来，看它对你作出反应” | [Engadget](https://www.engadget.com/2019/01/04/kia-ai-tailors-vehicle-interiors-passengers-emotions/)、[CarAdvice](https://www.caradvice.com.au/news/kia-mood-recognition-ces/) |
| 丰田 Concept-i「Yui」（CES 2017）、LQ（2019） | 从表情、动作、声音推定情绪和清醒度；Concept-i 把情绪与 GPS 结合成“情绪地图”。Yui 位于仪表台中央，用光、声音、触觉交流；LQ 中 Yui 按场景选曲，座椅气囊在疲劳时调整姿势、放松时引导腹式呼吸。未找到 Yui 形象的详细描述 | 日系车企“代理形象 + 音乐 + 身体节律干预”的先例；情绪地图可借鉴为行程回顾 | [Toyota Pressroom](https://pressroom.toyota.com/toyota-concept-i-future-of-mobility-human-ces-2017/)、[Toyota Global](https://global.toyota/en/newsroom/corporate/30063126.html) |
| MINI Experience Modes（OS 9） | 每种模式改变圆形 OLED、仪表投影、氛围灯和声音；Vivid 模式取正在播放的专辑封面颜色 | 用正在播放的曲目给界面着色，把音乐和状态连成一体 | [MotoringFile](https://www.motoringfile.com/2023/07/28/an-in-depth-look-at-the-new-mini-experience-modes)、[BMW Group](https://www.press.bmwgroup.com/global/article/detail/T0423920EN/) |
| Genesis GV80 Mood Curator | 组合音乐、灯光、香氛、按摩的预设；据一篇评测，会在 27 英寸屏上播放舒缓视频 | 同上，“模式化”的干预 | [Genesis](https://www.genesis.com/qa/en/models/luxury-suv-genesis/gv80/technology.html) |
| Volvo EX90 Driver Understanding | 刻意极简：先在仪表中给出温和提示，再逐级升级为声音，最后安全停车 | 日常使用时保持安静，需要时才提示 | [Autocar](https://www.autocar.co.uk/car-news/new-cars/volvo-ex90)、[InsideEVs](https://insideevs.com/news/732383/volvo-ex90-attention-monitor/) |
| Honda NeuV（2017）、Nissan B2V（2018） | NeuV 有“情绪引擎”和 HANA 助手；B2V 在驾驶模拟器中演示。两者如何可视化均未找到资料 | — | [Honda](https://global.honda/newsroom/news/2017/c170106eng.html)、[Nissan](https://global.nissannews.com/en/releases/180103-01-e) |

## 2. 供应商的展台演示

| 产品 | 做什么、怎么呈现 | 对我们的启示 | 来源 |
|---|---|---|---|
| Smart Eye / Affectiva | 观众面对摄像头，看实时的分类结果。据 CES 2025 资料的搜索摘要（未核实），指标包括投入度、情绪效价、喜悦、皱眉、张嘴，演示中刻意简化为少数几个；另有四座座舱模型和随视线转动的机器人头部 | 展台显示观众本人的信号，但只保留少数指标——全部显示对路过的人信息过多 | [Smart Eye CES 2025](https://smarteye.se/news/smart-eye-showcases-next-generation-automotive-innovations-at-ces-2025/)、[Smart Eye CES 2022](https://smarteye.se/ces-2022/) |
| Cerence + Smart Eye（CES 2024） | 驾驶员监控的状态（疲劳 / 清醒）改变语音助手的回应方式。画面呈现未找到资料 | — | [Business Wire](https://www.businesswire.com/news/home/20240109320844/en/) |
| Harman Ready Care | 宣传为“闭环的车内感知与定制干预”：用雷达非接触测量心率、呼吸、心跳间期，读取视线和认知负荷；干预包括提醒、音量、灯光、空调，以及结合可穿戴设备心率的低压力路线。干预大多不是视觉性的 | “闭环”是与我们“感知 → 介入 → 验证 → 再介入”最接近的业界说法，可作为展示的核心概念 | [TechCrunch](https://techcrunch.com/2023/01/04/harmans-driver-monitoring-system-can-measure-your-heart-rate)、[Carscoops](https://www.carscoops.com/2023/01/harman-introduces-updated-ready-care-and-external-car-microphone-at-ces/) |
| 其他 | Continental（CES 2025）：显示屏后的生体感知，为乘客提供视觉提示；LG（CES 2025）：心率 + 表情，用沉浸式互动模拟展示；Panasonic（CES 2019）：用摄像头和热感推定压力和情绪；Seeing Machines：CES 2015 用屏幕上的点显示实时视线。Bosch、Denso、Valeo 未找到具体的可视化资料 | — | [WardsAuto](https://wardsauto.com/interiors-ux/continental-to-showcase-in-cabin-health-monitoring-for-all-occupants)、[LG](https://www.lg.com/global/newsroom/news/vehicle-solutions/lg-unveils-ai-powered-in-cabin-sensing-solution-at-ces-2025)、[Panasonic](https://news.panasonic.com/global/press/en190108-8)、[Automotive World](https://www.automotiveworld.com/articles/eyeballing-driver) |

## 3. 自适应 / 功能性音乐应用

| 产品 | 做什么、怎么呈现 | 对我们的启示 | 来源 |
|---|---|---|---|
| Endel | 根据时间、天气、心率、运动生成声景；每种声景有自己的生成式视觉，Apple Watch 界面为单色 | 用缓慢变形的抽象图形表达状态，而不是数字 | [Endel](https://endel.io/)、[TechCrunch](https://techcrunch.com/2022/05/20/endel-sony-partnership/) |
| Brain.fm | 先选目标（专注、放松、睡眠），可调“神经效果强度”；计时器可选无限、正计时、倒计时 | 用计时器框定一次体验，对应我们的观测窗口 | [Brain.fm](https://brain.fm)、[Brain.fm Help](https://brainfm.helpscoutdocs.com/article/16-science) |
| Spotify DJ | AI 语音在曲目之间解释选曲；Spotify 称解释能让听众更愿意尝试原本会跳过的歌 | “为什么是这首歌”只用一句话 | [Spotify Newsroom](https://newsroom.spotify.com/2023-02-22/spotify-debuts-a-new-ai-dj-right-in-your-pocket/)、[TechCrunch](https://techcrunch.com/2023/02/22/spotify-launches-dj-a-new-personalized-music-lineup-that-includes-ai-powered-commentary/) |
| Apple Music 正在播放 | 用专辑封面颜色生成背景，封面可动态化 | 与 MINI Vivid 相同的思路 | [iMore](https://imore.com/now-playing-apple-music-app-gets-complete-redesign-ios-14)、[MacRumors](https://www.macrumors.com/2025/06/11/ios-26-animated-lock-screen-album-art/) |
| Headspace / Calm | 随引导伸缩的呼吸圆，缓入缓出，呼气长于吸气（依据为第三方设计分析，非官方资料） | 光球脉动的动效参考 | [第三方分析](https://blakecrosley.com/guides/design/headspace) |

## 4. 展台的常见做法

- **“你的脸在驱动它”**：Kia READ 和 Smart Eye 都以观众的实时画面作为吸引点。
- **座舱模型 + 墙面大屏**：Kia、Smart Eye、LG 采用。
- **驾驶模拟器 + 讲解员**：Nissan 采用。
- 展台供应商的建议：不需要讲解员也能看懂；停留时间 3–4 分钟（该数字为供应商说法，无出处）。
- **未找到**正式记载“车内画面 + AI 流程画面”双屏讲解或待机循环规范的公开资料，这两点是根据行业做法的推断。

## 5. 归纳：采用的模式

| 模式 | 依据 | 在本模块中的落点 |
|---|---|---|
| 1. 状态用会呼吸的形体表示，不以数字为主 | 奔驰“星”、丰田 Yui、Endel | 车载屏的光球（[03 画面规格 §1.2](../03-screens.md#12-状态的可视化映射)） |
| 2. 每种干预是有名字、有配色的模式 | Energizing、MINI、Mood Curator | リラックス / リフレッシュ（[§1.3](../03-screens.md#13-两种模式)） |
| 3. 把闭环画出来 | Harman Ready Care 的“闭环”说法；我们的差异点是验证 | 讲解屏的验证段：曲线、目标区间、介入与切歌标记、倒计时 |
| 4. 选曲理由只写一句 | Spotify DJ | 车载屏显示 `why`；完整流程只放讲解屏 |
| 5. 用曲目颜色给界面着色 | MINI Vivid、Apple Music | 车载屏背景（后续，C-7） |
| 6. 按场合区分信息量 | Volvo（日常极简）、Smart Eye / READ（展台丰富） | 车载屏与讲解屏分开（[ADR 0001](../decisions/0001-dual-screen-with-replay.md)） |
