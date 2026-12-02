// 生成面向音乐创作者的音频向量库概览幻灯片（中文）。日文版见 build_deck_ja.js。
//   npm install && node build_deck.js [输出路径]
// 默认输出 ../audio-vdb-overview.pptx。正文以本脚本为准，不要只在 PowerPoint 里改。
const path = require("path");
const { createDeck } = require("./deck_common");

const OUT = process.argv[2] || path.join(__dirname, "..", "audio-vdb-overview.pptx");
const FONT = "Microsoft YaHei";

(async () => {
  const { pres, C, H, equalizer, iconCircle, card, text, termNote, finish } = createDeck({
    font: FONT,
    lang: "zh-CN",
    title: "用声音找到合适的歌：音频向量库概览",
    footer: "TAN 音频向量库 · 概览",
    termNote: "带 ＊ 的词语，说明见最后的附录",
  });

  // ---------- 1. cover ----------
  pres.addSection({ title: "开场" });
  let s = pres.addSlide({ masterName: "TITLE_DARK", sectionTitle: "开场" });
  s.addText("用“声音”找到合适的歌", { placeholder: "title" });
  s.addText("音频向量库（TAN_audio_VDBBuilder）概览 · 面向音乐创作者", { placeholder: "body" });
  equalizer(s, 9.55, 5.6, [1.2, 2.1, 3.0, 2.4, 1.6, 2.8, 3.3, 2.2, 1.4], 0.26, 0.13, "Cover equalizer");
  text(s, "2026 年 11 月", { x: 0.7, y: 6.5, w: 4, h: 0.4, fontSize: 14, color: C.accent5 });
  s.addNotes("这份资料用尽量少的技术词汇，说明我们为推荐系统新建的“音频向量库”是什么、能做什么、需要大家准备什么。");

  // ---------- 2. one-liner ----------
  s = pres.addSlide({ masterName: "CONTENT", sectionTitle: "开场" });
  s.addText("让推荐系统不只“读歌词”，也能“听声音”", { placeholder: "title" });
  card(s, 0.7, 1.75, 5.6, 4.1, H.lt2, "Card lyrics");
  await iconCircle(s, 1.1, 2.15, 1.0, "FaBookOpen", C.accent3, "Lyrics");
  text(s, "原来：读歌词", { x: 2.35, y: 2.3, w: 3.7, h: 0.6, fontSize: 22, bold: true, color: C.text2 });
  text(s, "理解一首歌“在唱什么”：\n主题、故事、情感用词。", { x: 1.1, y: 3.5, w: 4.8, h: 1.2, fontSize: 16 });
  text(s, "纯音乐、外语歌，或者“歌词悲伤、旋律欢快”的歌，只看歌词容易判断错。", { x: 1.1, y: 4.5, w: 4.8, h: 1.0, fontSize: 16, color: C.accent6 });
  s.addShape(pres.shapes.RIGHT_ARROW, { x: 6.45, y: 3.5, w: 0.45, h: 0.6, fill: { color: C.accent5 }, line: { type: "none" }, objectName: "Arrow" });
  card(s, 7.05, 1.75, 5.6, 4.1, H.dk2, "Card audio");
  await iconCircle(s, 7.45, 2.15, 1.0, "FaHeadphones", C.accent1, "Audio");
  text(s, "新增：听声音", { x: 8.7, y: 2.3, w: 3.7, h: 0.6, fontSize: 22, bold: true, color: C.background1 });
  text(s, "感受一首歌“听起来怎么样”：", { x: 7.45, y: 3.5, w: 4.8, h: 0.5, fontSize: 16, color: C.background1 });
  const tags = ["节奏", "能量", "情绪", "质感", "乐器"];
  tags.forEach((t, i) => {
    const x = 7.45 + i * 0.95;
    s.addShape(pres.shapes.ROUNDED_RECTANGLE, { x, y: 4.2, w: 0.82, h: 0.5, rectRadius: 0.25, fill: { color: i % 2 ? C.accent2 : C.accent1 }, line: { type: "none" }, objectName: "Tag " + t });
    text(s, t, { x, y: 4.2, w: 0.82, h: 0.5, fontSize: 14, bold: true, color: C.background1, align: "center", valign: "middle" });
  });
  text(s, "两者结合，推荐既“对题”，也“对味”。", { x: 7.45, y: 5.0, w: 4.8, h: 0.55, fontSize: 16, color: C.background2 });
  s.addNotes("一句话概括：在原来按歌词找歌的基础上，加上按声音找歌。");

  // ---------- 3. where it is used ----------
  s = pres.addSlide({ masterName: "CONTENT", sectionTitle: "开场" });
  s.addText("用在哪里：车内音乐推荐", { placeholder: "title" });
  text(s, "根据当下的驾驶场景，推荐让人“提神”或“放松”的歌。", { x: 0.7, y: 1.55, w: 11.9, h: 0.5, fontSize: 18, color: C.accent6 });
  const flow = [
    ["FaCarSide", C.accent3, "驾驶场景", "例如：深夜长途、\n早高峰堵车、周末出游"],
    ["FaSlidersH", C.accent1, "需要的效果", "提神（让人精神起来）\n或 放松（让人平静下来）"],
    ["FaMusic", C.accent2, "推荐的歌", "从曲库＊中挑出歌词和声音\n都合适的曲目"],
  ];
  for (let i = 0; i < flow.length; i++) {
    const [ic, col, head, body] = flow[i];
    const x = 0.7 + i * 4.2;
    card(s, x, 2.45, 3.6, 3.4, H.lt2, "Flow card " + (i + 1));
    await iconCircle(s, x + 1.3, 2.8, 1.0, ic, col, head);
    text(s, head, { x: x + 0.3, y: 4.0, w: 3.0, h: 0.55, fontSize: 20, bold: true, color: C.text2, align: "center" });
    text(s, body, { x: x + 0.3, y: 4.65, w: 3.0, h: 1.3, fontSize: 16, align: "center" });
    if (i < flow.length - 1)
      s.addShape(pres.shapes.RIGHT_ARROW, { x: x + 3.68, y: 4.0, w: 0.44, h: 0.55, fill: { color: C.accent5 }, line: { type: "none" }, objectName: "Flow arrow " + (i + 1) });
  }
  termNote(s);
  s.addNotes("音频向量库是 TAN 车内推荐系统的一部分。推荐系统先判断场景需要“提神”还是“放松”，再去曲库里找合适的歌。场景示例仅作说明。");

  // ---------- 4. idea 1: sound map ----------
  pres.addSection({ title: "原理" });
  s = pres.addSlide({ masterName: "CONTENT", sectionTitle: "原理" });
  s.addText("每首歌在“声音地图”上有一个位置", { placeholder: "title" });
  // illustration: map with two clusters
  card(s, 0.7, 1.75, 6.4, 4.75, H.lt2, "Sound map");
  const pts = [
    // energetic cluster (coral)
    [1.4, 2.3], [2.0, 2.0], [1.75, 2.75], [2.45, 2.5], [1.2, 3.05], [2.2, 3.15],
    // calm cluster (teal)
    [4.9, 4.5], [5.5, 4.3], [5.2, 5.05], [5.95, 4.9], [4.6, 5.2], [5.75, 5.5],
  ];
  pts.forEach(([x, y], i) => {
    s.addShape(pres.shapes.OVAL, { x, y, w: 0.32, h: 0.32, fill: { color: i < 6 ? C.accent1 : C.accent2 }, line: { color: C.background1, width: 1.5 }, objectName: "Song dot " + (i + 1) });
  });
  text(s, "动感、有力", { x: 3.0, y: 2.25, w: 2.2, h: 0.45, fontSize: 16, bold: true, color: C.accent1 });
  text(s, "安静、舒缓", { x: 2.4, y: 4.75, w: 2.0, h: 0.45, fontSize: 16, bold: true, color: C.accent2, align: "right" });
  text(s, "（示意图）", { x: 5.6, y: 1.95, w: 1.3, h: 0.35, fontSize: 12, color: C.accent5, align: "right" });
  // explanation
  const steps4 = [
    ["FaHeadphones", C.accent3, "AI 先“听”一段约 30 秒的片段"],
    ["FaWaveSquare", C.accent1, "把听感记成一串数字（512 个），称为“向量＊”"],
    ["FaMapMarkerAlt", C.accent2, "听感相近的歌，位置也相近"],
  ];
  for (let i = 0; i < steps4.length; i++) {
    const [ic, col, t] = steps4[i];
    const y = 1.95 + i * 1.45;
    await iconCircle(s, 7.6, y, 0.8, ic, col, "Idea step " + (i + 1));
    text(s, t, { x: 8.65, y: y + 0.02, w: 4.0, h: 0.8, fontSize: 18, valign: "middle" });
  }
  text(s, "这张“地图”加上查找功能，就是音频向量库＊", { x: 7.6, y: 6.0, w: 5.05, h: 0.5, fontSize: 16, bold: true, color: C.text2 });
  termNote(s);
  s.addNotes("可以把它想象成一张地图：每首歌是一个点。AI 听完片段后给出坐标，听感相似的歌自然聚在一起。实际的坐标有 512 个维度，这里画成平面只是示意。");

  // ---------- 5. idea 2: search sound with words ----------
  s = pres.addSlide({ masterName: "CONTENT", sectionTitle: "原理" });
  s.addText("用一句音乐描述，就能找到相应的声音", { placeholder: "title" });
  text(s, "这里使用的 AI（CLAP＊）同时学习过大量“声音”和“描述这段声音的文字”，所以文字和声音能放在同一张地图上比较。", { x: 0.7, y: 1.55, w: 11.9, h: 0.8, fontSize: 18, color: C.accent6 });
  // query bubble
  card(s, 0.7, 2.75, 4.6, 2.6, H.dk2, "Query bubble");
  text(s, "一句描述", { x: 1.05, y: 3.0, w: 3.9, h: 0.45, fontSize: 14, color: C.accent4, bold: true });
  text(s, "calm acoustic guitar,\nslow tempo", { x: 1.05, y: 3.5, w: 3.9, h: 0.9, fontSize: 20, bold: true, color: C.background1 });
  text(s, "（安静的原声吉他，慢速）", { x: 1.05, y: 4.5, w: 3.9, h: 0.5, fontSize: 16, color: C.background2 });
  s.addShape(pres.shapes.RIGHT_ARROW, { x: 5.5, y: 3.75, w: 0.7, h: 0.6, fill: { color: C.accent5 }, line: { type: "none" }, objectName: "Arrow query" });
  // result list
  card(s, 6.4, 2.75, 6.25, 2.6, H.lt2, "Result list");
  text(s, "在地图上找离它最近的歌", { x: 6.75, y: 3.0, w: 5.6, h: 0.45, fontSize: 14, bold: true, color: C.accent2 });
  ["舒缓的原声民谣", "轻柔的钢琴小品", "慢节奏的木吉他弹唱"].forEach((t, i) => {
    const y = 3.55 + i * 0.55;
    s.addShape(pres.shapes.OVAL, { x: 6.8, y: y + 0.1, w: 0.28, h: 0.28, fill: { color: C.accent2 }, line: { type: "none" }, objectName: "Result dot " + (i + 1) });
    text(s, t, { x: 7.25, y, w: 5.2, h: 0.48, fontSize: 16, valign: "middle" });
  });
  text(s, "描述目前使用英文，因为这个 AI 主要是用英文描述学习的；右侧结果为示意。", { x: 0.7, y: 5.75, w: 11.9, h: 0.5, fontSize: 14, color: C.accent5 });
  termNote(s);
  s.addNotes("推荐系统会把场景需求转成一句简短的音乐描述，再用它在声音地图上找最接近的歌。右侧歌曲类型只是示意。");

  // ---------- CLAP 0. profile ----------
  pres.addSection({ title: "认识 CLAP" });
  s = pres.addSlide({ masterName: "CONTENT", sectionTitle: "认识 CLAP" });
  s.addText("CLAP 是什么：一份简历", { placeholder: "title" });
  card(s, 0.7, 1.75, 4.6, 4.6, H.dk2, "Profile card");
  text(s, "CLAP", { x: 1.05, y: 2.0, w: 3.9, h: 0.9, fontSize: 44, bold: true, color: C.accent1 });
  text(s, "Contrastive Language-Audio Pretraining", { x: 1.05, y: 2.95, w: 3.9, h: 0.7, fontSize: 14, bold: true, color: C.background1 });
  text(s, "意思是“把声音和文字配对着学习”。", { x: 1.05, y: 3.7, w: 3.9, h: 0.5, fontSize: 16, color: C.background2 });
  text(s, "官方一句话介绍：", { x: 1.05, y: 4.45, w: 3.9, h: 0.35, fontSize: 12, color: C.accent4 });
  text(s, "“CLAP is to audio\nwhat CLIP is to image.”", { x: 1.05, y: 4.8, w: 3.9, h: 0.65, fontSize: 14, italic: true, color: C.background1 });
  text(s, "CLAP 之于声音，就像 CLIP＊ 之于图片。", { x: 1.05, y: 5.55, w: 3.9, h: 0.5, fontSize: 14, color: C.background2 });
  const facts = [
    ["FaUsers", C.accent3, "谁做的", "非营利组织 LAION 的研究团队。\n论文 2022 年 11 月公开，\n入选国际会议 ICASSP 2023＊。"],
    ["FaBookOpen", C.accent2, "学了什么", "论文公开的材料约 63 万组\n“声音 + 说明”。我们用的通用版\n学的是一般声音、音乐和人声。"],
    ["FaBalanceScale", C.accent1, "能不能商用", "开源＊，代码和模型都允许\n商业使用（CC0 / Apache-2.0）。\n训练数据因版权原因未公开。"],
    ["FaChartLine", C.accent4, "有多少人在用", "GitHub＊ 约 2,300 星。\nHugging Face＊ 上个月\n下载约 35 万次。"],
  ];
  for (let i = 0; i < facts.length; i++) {
    const [ic, col, head, body] = facts[i];
    const x = 5.65 + (i % 2) * 3.55;
    const y = 1.75 + Math.floor(i / 2) * 2.35;
    card(s, x, y, 3.35, 2.15, H.lt2, "Fact " + head);
    await iconCircle(s, x + 0.25, y + 0.22, 0.6, ic, col, head);
    text(s, head, { x: x + 1.0, y: y + 0.3, w: 2.2, h: 0.45, fontSize: 18, bold: true, color: C.text2 });
    text(s, body, { x: x + 0.25, y: y + 0.95, w: 2.9, h: 1.15, fontSize: 13 });
  }
  text(s, "来源：Hugging Face 模型页 laion/larger_clap_general、GitHub LAION-AI/CLAP、论文 arXiv:2211.06687（2026 年 11 月查阅）", { x: 0.7, y: 6.45, w: 11.0, h: 0.35, fontSize: 11, color: C.accent5 });
  termNote(s);
  s.addNotes("CLAP 是非营利组织 LAION 发布的开源模型，论文 2022 年 11 月公开，入选 ICASSP 2023。官方把它比作“声音版的 CLIP”：CLIP 是把图片和文字配对学习的模型，CLAP 用同样的思路学声音。论文公开的学习材料 LAION-Audio-630K 有 633,526 组声音和文字说明；我们用的 larger_clap_general，官方说明是用一般声音、音乐和人声训练。程序代码是 CC0，模型权重是 Apache-2.0，都允许商用；训练数据本身因版权原因没有公开。下载量是 2026 年 11 月查阅 Hugging Face 时的数字（上月约 35.5 万次）。");

  // ---------- CLAP 1. how it learned ----------
  s = pres.addSlide({ masterName: "CONTENT", sectionTitle: "认识 CLAP" });
  s.addText("CLAP 是怎样学会“听”的", { placeholder: "title" });
  // left: sound-caption pairs, like flashcards
  card(s, 0.7, 1.75, 6.1, 3.9, H.lt2, "Pairs card");
  text(s, "学习材料：一段声音 + 一句说明（示例）", { x: 1.0, y: 1.95, w: 5.6, h: 0.4, fontSize: 14, bold: true, color: C.accent6 });
  const pairs = [
    ["FaGuitar", C.accent1, "upbeat electric guitar and drums", "欢快的电吉他和鼓"],
    ["FaMusic", C.accent2, "soft piano, slow and calm", "柔和舒缓的钢琴"],
    ["FaDog", C.accent3, "a dog barking in the distance", "远处的狗叫声"],
  ];
  for (let i = 0; i < pairs.length; i++) {
    const [ic, col, en, zh] = pairs[i];
    const y = 2.5 + i * 1.0;
    await iconCircle(s, 1.0, y, 0.75, ic, col, "Pair sound " + (i + 1));
    s.addShape(pres.shapes.LINE, { x: 1.8, y: y + 0.375, w: 0.45, h: 0, line: { color: C.accent5, width: 2, dashType: "dash" }, objectName: "Pair link " + (i + 1) });
    s.addShape(pres.shapes.ROUNDED_RECTANGLE, { x: 2.3, y: y + 0.02, w: 4.2, h: 0.72, rectRadius: 0.1, fill: { color: C.background1 }, line: { color: "D9D6E6", width: 0.75 }, objectName: "Pair caption " + (i + 1) });
    text(s, en, { x: 2.5, y: y + 0.07, w: 3.9, h: 0.35, fontSize: 14, bold: true, color: C.text2 });
    text(s, zh, { x: 2.5, y: y + 0.4, w: 3.9, h: 0.3, fontSize: 12, color: C.accent6 });
  }
  // right: three steps
  const learn = [
    ["听了海量的“声音 + 一句说明”", "包括音乐、日常声音和人声。"],
    ["反复练习配对", "说明对得上的放近，对不上的拉远；久而久之，声音和文字落在同一张地图上。"],
    ["标签也改写成句子", "只有“钢琴”“雨声”这类标签的素材，先改写成完整的描述句再学，学得更好。"],
  ];
  learn.forEach(([head, body], i) => {
    const y = 1.8 + i * 1.3;
    text(s, String(i + 1), { x: 7.3, y, w: 0.5, h: 0.6, fontSize: 28, bold: true, color: [C.accent1, C.accent2, C.accent3][i] });
    text(s, head, { x: 7.85, y: y + 0.05, w: 4.8, h: 0.45, fontSize: 18, bold: true, color: C.text2 });
    text(s, body, { x: 7.85, y: y + 0.5, w: 4.8, h: 0.75, fontSize: 14 });
  });
  card(s, 0.7, 5.85, 11.95, 0.8, H.dk2, "Learning takeaway");
  text(s, "所以它最熟悉“简短的英文描述”——推荐时要先把场景改写成一句短描述，原因就在这里。", { x: 1.0, y: 5.85, w: 11.4, h: 0.8, fontSize: 16, bold: true, color: C.background1, valign: "middle" });
  s.addNotes("CLAP 的意思是“把声音和文字配对着学习”。它听过大量带一句文字说明的声音，练习把对得上的放在一起、对不上的分开。论文里还有一个做法：只有关键词标签的素材，会先改写成完整的描述句再拿来学（论文称为 keyword-to-caption）。左边三组只是示例，真实的学习材料是英文说明。因为它学的都是短句，所以推荐系统会先把驾驶场景改写成一句简短的音乐描述再交给它。");

  // ---------- CLAP 2. official example ----------
  s = pres.addSlide({ masterName: "CONTENT", sectionTitle: "认识 CLAP" });
  s.addText("官方示例：没专门教过，也能答对", { placeholder: "title" });
  text(s, "Hugging Face 模型页上的示例：给它一段声音和几句候选说明，它给每句打分。", { x: 0.7, y: 1.55, w: 11.9, h: 0.5, fontSize: 18, color: C.accent6 });
  card(s, 0.7, 2.35, 3.3, 2.6, H.dk2, "Example audio");
  await iconCircle(s, 1.05, 2.65, 0.9, "FaDog", C.accent3, "Dog audio");
  text(s, "一段狗叫声", { x: 1.05, y: 3.75, w: 2.7, h: 0.5, fontSize: 20, bold: true, color: C.background1 });
  text(s, "（公开声音数据集里的示例音频）", { x: 1.05, y: 4.25, w: 2.7, h: 0.5, fontSize: 12, color: C.background2 });
  s.addShape(pres.shapes.RIGHT_ARROW, { x: 4.2, y: 3.35, w: 0.6, h: 0.6, fill: { color: C.accent5 }, line: { type: "none" }, objectName: "Arrow example" });
  card(s, 5.0, 2.35, 7.65, 2.6, H.lt2, "Example scores");
  text(s, "候选说明", { x: 5.35, y: 2.55, w: 3.5, h: 0.4, fontSize: 14, bold: true, color: C.accent6 });
  text(s, "得分", { x: 11.2, y: 2.55, w: 1.1, h: 0.4, fontSize: 14, bold: true, color: C.accent6, align: "right" });
  const labels = [["Sound of a dog", "狗的声音", 0.999, "99.9%", C.accent1], ["Sound of vacuum cleaner", "吸尘器的声音", 0.001, "0.1%", C.accent5]];
  labels.forEach(([en, zh, v, pct, col], i) => {
    const y = 3.1 + i * 0.9;
    text(s, en, { x: 5.35, y, w: 3.2, h: 0.4, fontSize: 16, bold: true, color: C.text2 });
    text(s, zh, { x: 5.35, y: y + 0.4, w: 3.2, h: 0.35, fontSize: 12, color: C.accent6 });
    s.addShape(pres.shapes.ROUNDED_RECTANGLE, { x: 8.6, y: y + 0.12, w: 2.4, h: 0.32, rectRadius: 0.16, fill: { color: C.background1 }, line: { color: "D9D6E6", width: 0.75 }, objectName: "Score track " + (i + 1) });
    s.addShape(pres.shapes.ROUNDED_RECTANGLE, { x: 8.6, y: y + 0.12, w: Math.max(0.32, 2.4 * v), h: 0.32, rectRadius: 0.16, fill: { color: col }, line: { type: "none" }, objectName: "Score bar " + (i + 1) });
    text(s, pct, { x: 11.1, y: y + 0.05, w: 1.2, h: 0.45, fontSize: 16, bold: true, color: col === C.accent1 ? C.accent1 : C.accent6, align: "right" });
  });
  const usage = [
    [0.7, C.accent3, "官方的用法", "听一段声音 → 从几句说明里挑出最贴切的"],
    [6.75, C.accent1, "我们的用法（反过来）", "给一句音乐描述 → 从曲库＊里挑出最贴切的歌"],
  ];
  for (const [x, col, head, body] of usage) {
    s.addShape(pres.shapes.ROUNDED_RECTANGLE, { x, y: 5.25, w: 5.9, h: 1.15, rectRadius: 0.12, fill: { color: C.background1 }, line: { color: col, width: 1.5 }, objectName: "Usage " + head });
    text(s, head, { x: x + 0.3, y: 5.38, w: 5.3, h: 0.4, fontSize: 16, bold: true, color: col });
    text(s, body, { x: x + 0.3, y: 5.82, w: 5.3, h: 0.45, fontSize: 16 });
  }
  termNote(s);
  s.addNotes("这是 Hugging Face 模型页上的官方示例：给 CLAP 一段狗叫声，和“狗的声音”“吸尘器的声音”两句候选说明，它给前者 99.9% 的分数。它并没有专门为“分辨狗叫”训练过，只是因为学过大量声音和说明的配对，所以能直接判断。我们的用法正好反过来：给一句音乐描述，在曲库里找最贴切的歌。");

  // ---------- CLAP 3. how it listens to a clip ----------
  s = pres.addSlide({ masterName: "CONTENT", sectionTitle: "认识 CLAP" });
  s.addText("它怎样“听”一段片段", { placeholder: "title" });
  const listen = [
    ["FaFileAudio", C.accent1, "统一格式", "先统一成单声道、\n48 kHz 的声音。"],
    ["FaImage", C.accent3, "变成频谱图＊", "像一张图：横向是时间，\n纵向是音高，\n颜色深浅是音量。"],
    ["FaSearch", C.accent2, "一次细看约 10 秒", "更长的片段会取样成\n几段来看，再综合起来。"],
    ["FaMapMarkerAlt", C.accent4, "得到 512 个数字", "也就是这首歌\n在声音地图上的坐标。"],
  ];
  for (let i = 0; i < listen.length; i++) {
    const [ic, col, head, body] = listen[i];
    const x = 0.7 + i * 3.05;
    card(s, x, 1.75, 2.75, 3.6, H.lt2, "Listen step " + (i + 1));
    text(s, String(i + 1), { x: x + 0.25, y: 1.9, w: 0.5, h: 0.55, fontSize: 24, bold: true, color: col });
    await iconCircle(s, x + 0.95, 2.35, 0.85, ic, col, head);
    text(s, head, { x: x + 0.2, y: 3.35, w: 2.35, h: 0.5, fontSize: 18, bold: true, color: C.text2, align: "center" });
    text(s, body, { x: x + 0.25, y: 3.9, w: 2.25, h: 1.3, fontSize: 14, align: "center" });
    if (i < listen.length - 1)
      s.addShape(pres.shapes.RIGHT_ARROW, { x: x + 2.8, y: 3.3, w: 0.22, h: 0.4, fill: { color: C.accent5 }, line: { type: "none" }, objectName: "Listen arrow " + (i + 1) });
  }
  card(s, 0.7, 5.65, 11.95, 0.95, "FFF4DC", "Listen tip");
  text(s, [
    { text: "对创作者的意义：", options: { bold: true, color: C.text2 } },
    { text: "片段里被细看的是其中几段，所以选一段从头到尾都能代表整首歌气质的片段，结果更稳定。取样方式已固定，同一个片段每次得到的坐标相同。" },
  ], { x: 1.0, y: 5.65, w: 11.4, h: 0.95, fontSize: 15, valign: "middle" });
  termNote(s);
  s.addNotes("根据官方资料：CLAP 把声音转成频谱图来分析，默认一次处理约 10 秒；更长的音频会取样出几段，再加上整体的缩略版一起看（transformers 文档中称为 fusion）。我们的片段约 30 秒，所以并不是每一秒都被同等细看。建库程序固定了取样的随机方式，同一个片段每次结果一样。读文字的部分是一个英文语言模型，这也是描述用英文的原因。");

  // ---------- CLAP 2. two ears, one map ----------
  s = pres.addSlide({ masterName: "CONTENT", sectionTitle: "认识 CLAP" });
  s.addText("两只“耳朵”，共用一张地图", { placeholder: "title" });
  const ears = [
    [0.7, "FaHeadphones", C.accent1, "建库时：听声音", "“听”每首歌的片段，把它放到地图上。", "提前完成，一次即可"],
    [8.75, "FaCommentDots", C.accent3, "推荐时：读文字", "“读”一句音乐描述，也放到地图上，再找离它最近的歌。", "每次推荐时由查询服务＊完成"],
  ];
  for (const [x, ic, col, head, body, chip] of ears) {
    card(s, x, 1.85, 3.9, 3.7, H.lt2, "Ear " + head);
    await iconCircle(s, x + 0.35, 2.15, 0.9, ic, col, head);
    text(s, head, { x: x + 0.35, y: 3.2, w: 3.3, h: 0.5, fontSize: 20, bold: true, color: C.text2 });
    text(s, body, { x: x + 0.35, y: 3.75, w: 3.3, h: 0.9, fontSize: 16 });
    s.addShape(pres.shapes.ROUNDED_RECTANGLE, { x: x + 0.35, y: 4.8, w: 3.2, h: 0.45, rectRadius: 0.22, fill: { color: C.background1 }, line: { color: col, width: 1 }, objectName: "Chip " + head });
    text(s, chip, { x: x + 0.35, y: 4.8, w: 3.2, h: 0.45, fontSize: 13, align: "center", valign: "middle", color: C.text2 });
  }
  s.addShape(pres.shapes.RIGHT_ARROW, { x: 4.72, y: 3.4, w: 0.5, h: 0.6, fill: { color: C.accent5 }, line: { type: "none" }, objectName: "Arrow build" });
  s.addShape(pres.shapes.LEFT_ARROW, { x: 8.13, y: 3.4, w: 0.5, h: 0.6, fill: { color: C.accent5 }, line: { type: "none" }, objectName: "Arrow query" });
  card(s, 5.35, 1.85, 2.65, 3.7, H.dk2, "Shared map");
  text(s, "同一张\n声音地图", { x: 5.35, y: 2.1, w: 2.65, h: 0.9, fontSize: 18, bold: true, color: C.background1, align: "center" });
  [[5.8, 3.4, C.accent1], [6.25, 3.2, C.accent1], [6.05, 3.8, C.accent1], [7.1, 4.4, C.accent2], [7.45, 4.85, C.accent2], [6.85, 4.95, C.accent2]].forEach(([x, y, col], i) => {
    s.addShape(pres.shapes.OVAL, { x, y, w: 0.26, h: 0.26, fill: { color: col }, line: { type: "none" }, objectName: "Map dot " + (i + 1) });
  });
  s.addShape(pres.shapes.OVAL, { x: 6.5, y: 4.15, w: 0.3, h: 0.3, fill: { color: C.accent4 }, line: { color: C.background1, width: 1.5 }, objectName: "Query dot" });
  text(s, "描述", { x: 6.0, y: 4.5, w: 0.9, h: 0.3, fontSize: 12, color: C.accent4, align: "center" });
  text(s, "两只耳朵出自同一个 CLAP，声音和文字才能直接比较。\n建库和推荐必须用同一个模型，换掉任何一边，地图就对不上了。", { x: 0.7, y: 5.85, w: 11.95, h: 0.8, fontSize: 16, color: C.accent6 });
  termNote(s);
  s.addNotes("CLAP 有两部分：一部分听声音，一部分读文字，它们共用同一张地图。建库时只用“听声音”的部分，把每首歌放上地图；推荐时用“读文字”的部分，把一句描述放上地图，再找最近的歌。所以建库和查询服务必须使用同一个模型和同样的设置。");

  // ---------- 6. finding: chart ----------
  s = pres.addSlide({ masterName: "CONTENT", sectionTitle: "认识 CLAP" });
  s.addText("像音乐人一样描述，找得更准", { placeholder: "title" });
  s.addChart(pres.charts.BAR, [{
    name: "猜对的比例",
    labels: ["随便猜", "直接用一大段驾驶场景文字", "改用简短的音乐描述"],
    values: [50, 50.6, 76.3],
  }], {
    x: 0.7, y: 1.7, w: 7.2, h: 4.6, barDir: "bar",
    chartColors: [H.accent5, H.accent3, H.accent1],
    showValue: true, dataLabelPosition: "outEnd", dataLabelFormatCode: '0.0"%"',
    dataLabelColor: H.dk1, dataLabelFontSize: 14, dataLabelFontFace: FONT,
    catAxisLabelColor: H.dk1, catAxisLabelFontSize: 14, catAxisLabelFontFace: FONT,
    catAxisOrientation: "maxMin",
    valAxisHidden: true, valAxisMinVal: 0, valAxisMaxVal: 100,
    valGridLine: { style: "none" }, catGridLine: { style: "none" },
    showLegend: false, showTitle: false, barGapWidthPct: 60,
    objectName: "Accuracy chart",
  });
  card(s, 8.3, 1.75, 4.35, 4.55, H.lt2, "Finding card");
  text(s, "好的描述包含", { x: 8.65, y: 2.05, w: 3.7, h: 0.45, fontSize: 18, bold: true, color: C.text2 });
  ["节奏快慢", "能量高低", "情绪", "声音质感", "乐器"].forEach((t, i) => {
    const y = 2.65 + i * 0.5;
    s.addShape(pres.shapes.OVAL, { x: 8.7, y: y + 0.12, w: 0.2, h: 0.2, fill: { color: i % 2 ? C.accent2 : C.accent1 }, line: { type: "none" }, objectName: "Element dot " + (i + 1) });
    text(s, t, { x: 9.05, y, w: 3.3, h: 0.45, fontSize: 16, valign: "middle" });
  });
  text(s, "长篇的场景故事，\n反而让 AI 抓不住重点", { x: 8.65, y: 5.25, w: 3.75, h: 0.85, fontSize: 16, color: C.accent6 });
  text(s, "测试方法：50 首标好“提神 / 放松”的歌，每次取两首比较，看 AI 能否判断哪首更符合需求。2026 年 9 月内部测试。", { x: 0.7, y: 6.35, w: 7.4, h: 0.55, fontSize: 11, color: C.accent5 });
  s.addNotes("内部测试结果：把一大段驾驶场景文字直接交给 AI，判断正确率约 51%，和随便猜（50%）差不多；改成节奏、能量、情绪、质感、乐器这类简短描述后，提高到约 76%。这也是为什么系统会先把场景翻译成音乐描述。");

  // ---------- 7. build flow ----------
  pres.addSection({ title: "建库与使用" });
  s = pres.addSlide({ masterName: "CONTENT", sectionTitle: "建库与使用" });
  s.addText("建库只需五步，大部分由程序自动完成", { placeholder: "title" });
  const build = [
    ["FaFileAudio", C.accent1, "准备片段", "每首歌一段\n25–35 秒的\nWAV / MP3", "人工"],
    ["FaTags", C.accent3, "对上曲目", "用文件名或表格\n说明“这段是\n哪首歌”", "人工"],
    ["FaCheckCircle", C.accent2, "自动检查", "能否播放、长度、\n是否在曲库＊中", "自动"],
    ["FaWaveSquare", C.accent1, "生成坐标", "AI 逐首“听”，\n记下声音坐标", "自动"],
    ["FaDatabase", C.accent2, "存入音频库", "供推荐时\n随时查找", "自动"],
  ];
  for (let i = 0; i < build.length; i++) {
    const [ic, col, head, body, who] = build[i];
    const x = 0.7 + i * 2.43;
    card(s, x, 1.85, 2.15, 4.45, H.lt2, "Step card " + (i + 1));
    text(s, String(i + 1), { x: x + 0.2, y: 2.0, w: 0.6, h: 0.6, fontSize: 28, bold: true, color: col });
    await iconCircle(s, x + 0.62, 2.7, 0.9, ic, col, "Step " + (i + 1));
    text(s, head, { x: x + 0.1, y: 3.75, w: 1.95, h: 0.5, fontSize: 18, bold: true, color: C.text2, align: "center" });
    text(s, body, { x: x + 0.1, y: 4.3, w: 1.95, h: 1.3, fontSize: 14, align: "center" });
    s.addShape(pres.shapes.ROUNDED_RECTANGLE, { x: x + 0.55, y: 5.7, w: 1.05, h: 0.38, rectRadius: 0.19, fill: { color: who === "人工" ? C.accent4 : C.background1 }, line: { color: C.accent5, width: 0.75 }, objectName: "Who " + (i + 1) });
    text(s, who, { x: x + 0.55, y: 5.7, w: 1.05, h: 0.38, fontSize: 12, bold: true, align: "center", valign: "middle", color: C.text1 });
  }
  termNote(s);
  s.addNotes("需要人来做的只有前两步：准备片段、说明每个片段是哪首歌。文件名直接用曲目编号的，连表格都不用填。之后的检查、生成和入库都由程序完成。");

  // ---------- 8. at recommendation time ----------
  s = pres.addSlide({ masterName: "CONTENT", sectionTitle: "建库与使用" });
  s.addText("推荐时，歌词和声音两路一起找", { placeholder: "title" });
  card(s, 0.7, 2.9, 2.6, 1.5, H.dk2, "Need box");
  text(s, "场景需求", { x: 0.7, y: 3.05, w: 2.6, h: 0.5, fontSize: 18, bold: true, color: C.background1, align: "center" });
  text(s, "例如：需要提神", { x: 0.7, y: 3.6, w: 2.6, h: 0.5, fontSize: 14, color: C.background2, align: "center" });
  const lanes = [
    [1.85, "FaBookOpen", C.accent3, "歌词库＊", "这首歌在唱什么"],
    [4.25, "FaHeadphones", C.accent1, "音频库", "这首歌听起来怎样"],
  ];
  for (const [y, ic, col, head, sub] of lanes) {
    const cy = y + 0.6; // lane centre; the need and merge boxes centre on 3.65
    s.addShape(pres.shapes.LINE, { x: 3.3, y: Math.min(cy, 3.65), w: 0.7, h: Math.abs(cy - 3.65), line: { color: C.accent5, width: 2 }, flipV: cy < 3.65, objectName: "Lane in " + head });
    card(s, 4.0, y, 3.9, 1.2, H.lt2, "Lane " + head);
    await iconCircle(s, 4.2, y + 0.2, 0.8, ic, col, head);
    text(s, head, { x: 5.2, y: y + 0.15, w: 2.6, h: 0.45, fontSize: 18, bold: true, color: C.text2 });
    text(s, sub, { x: 5.2, y: y + 0.62, w: 2.6, h: 0.45, fontSize: 14 });
    s.addShape(pres.shapes.LINE, { x: 7.9, y: Math.min(y + 0.6, 3.65), w: 0.6, h: Math.abs(y + 0.6 - 3.65), line: { color: C.accent5, width: 2 }, flipV: y + 0.6 > 3.65, objectName: "Lane out " + head });
  }
  card(s, 8.5, 2.9, 4.15, 1.5, H.dk2, "Merge box");
  text(s, "按“同一首歌”合并", { x: 8.5, y: 3.05, w: 4.15, h: 0.5, fontSize: 18, bold: true, color: C.background1, align: "center" });
  text(s, "两边都合适的歌排在前面", { x: 8.5, y: 3.6, w: 4.15, h: 0.5, fontSize: 14, color: C.background2, align: "center" });
  card(s, 0.7, 5.75, 11.95, 0.85, "FFF4DC", "Version tip");
  text(s, [
    { text: "注意：", options: { bold: true, color: C.text2 } },
    { text: "两边靠“曲目编号＊”认出同一首歌。单曲版、专辑版等不同版本的编号不同，音频要和歌词用同一个版本。" },
  ], { x: 1.0, y: 5.75, w: 11.4, h: 0.85, fontSize: 16, valign: "middle" });
  termNote(s);
  s.addNotes("推荐时两路同时找，再按同一首歌合并。合并靠曲目编号，所以同一首歌的音频和歌词要对应到同一个版本；不一致时，建库工具会给出提示。");

  // ---------- 9. can / cannot ----------
  s = pres.addSlide({ masterName: "CONTENT", sectionTitle: "建库与使用" });
  s.addText("它能做什么，不能做什么", { placeholder: "title" });
  const cols = [
    [0.7, "FaCheckCircle", C.accent2, "能做到", [
      "找到听感相近的歌",
      "区分“安静舒缓”和“动感有力”",
      "没有歌词的纯音乐也能被找到",
      "新增歌曲时只处理新的部分",
    ]],
    [6.85, "FaTimesCircle", C.accent1, "做不到", [
      "评价作品好坏或录音音质",
      "自动听出“这是哪首歌”（需要人工对应）",
      "理解歌词内容（由歌词库负责）",
      "自动剪辑片段",
    ]],
  ];
  for (const [x, ic, col, head, items] of cols) {
    card(s, x, 1.75, 5.8, 3.75, H.lt2, "Column " + head);
    await iconCircle(s, x + 0.4, 2.1, 0.85, ic, col, head);
    text(s, head, { x: x + 1.45, y: 2.25, w: 4.0, h: 0.6, fontSize: 22, bold: true, color: C.text2 });
    text(s, items.map((t, i) => ({ text: t, options: { bullet: { indent: 18 }, breakLine: i < items.length - 1 } })),
      { x: x + 0.45, y: 3.2, w: 5.1, h: 2.1, fontSize: 16, paraSpaceAfter: 10 });
  }
  card(s, 0.7, 5.8, 11.95, 0.8, H.dk2, "Takeaway band");
  text(s, "一句话：它判断的是“听起来像不像”，而不是“作品好不好”。", { x: 1.0, y: 5.8, w: 11.4, h: 0.8, fontSize: 18, bold: true, color: C.background1, valign: "middle" });
  s.addNotes("音频库擅长的是“听感”的相似，而不是评价作品。每个片段是哪首歌，需要人工告诉系统。");

  // ---------- 10. tips for creators ----------
  s = pres.addSlide({ masterName: "CONTENT", sectionTitle: "建库与使用" });
  s.addText("准备片段时的建议", { placeholder: "title" });
  const tips = [
    ["FaStar", C.accent1, "选最有代表性的段落", "AI 只听这一段。建议选最能体现整首歌气质的部分，例如副歌或主要段落。"],
    ["FaRulerHorizontal", C.accent3, "同一个库，切法保持一致", "长度、选段方式统一。想换切法时，另建一个新的库。"],
    ["FaMusic", C.accent2, "一首歌只放一个片段", "同一首歌有多个片段时，先整理成一个文件。"],
    ["FaCodeBranch", C.accent4, "版本要和歌词库一致", "单曲版、专辑版等，选与歌词库相同的版本编号。"],
    ["FaShieldAlt", C.accent6, "确认音频可以使用", "提供的音频需要允许用于本次处理。"],
  ];
  for (let i = 0; i < tips.length; i++) {
    const [ic, col, head, body] = tips[i];
    const colIdx = i < 3 ? 0 : 1;
    const row = i < 3 ? i : i - 3;
    const x = 0.7 + colIdx * 6.15;
    const y = 1.75 + row * 1.6;
    card(s, x, y, 5.8, 1.4, H.lt2, "Tip " + (i + 1));
    await iconCircle(s, x + 0.3, y + 0.3, 0.8, ic, col, head);
    text(s, head, { x: x + 1.3, y: y + 0.18, w: 4.3, h: 0.45, fontSize: 18, bold: true, color: C.text2 });
    text(s, body, { x: x + 1.3, y: y + 0.65, w: 4.3, h: 0.7, fontSize: 14 });
  }
  // the empty 6th cell carries the motif
  equalizer(s, 7.45, 6.35, [0.6, 1.0, 1.35, 0.9, 0.55, 1.15, 1.4, 0.8], 0.24, 0.3, "Tips equalizer");
  s.addNotes("片段的选法直接决定 AI “听到”的是什么。选段是建议，具体规则可以由项目约定，但同一个库里要保持一致。");

  // ---------- 11. summary ----------
  pres.addSection({ title: "总结" });
  s = pres.addSlide({ masterName: "CLOSING_DARK", sectionTitle: "总结" });
  s.addText("总结", { placeholder: "title" });
  const sum = [
    ["FaHeadphones", C.accent1, "声音也能被“搜索”", "每首歌在声音地图上有个位置，\n听感相近的歌彼此靠近。"],
    ["FaCommentDots", C.accent3, "用音乐人的语言描述", "节奏、能量、情绪、质感、乐器：\n简短的描述比长篇故事更准。"],
    ["FaFileAudio", C.accent2, "准备好片段，对好曲目", "其余的检查、生成和入库，\n都由程序自动完成。"],
  ];
  for (let i = 0; i < sum.length; i++) {
    const [ic, col, head, body] = sum[i];
    const x = 0.7 + i * 4.1;
    await iconCircle(s, x, 2.35, 1.0, ic, col, head);
    text(s, head, { x, y: 3.6, w: 3.7, h: 0.6, fontSize: 22, bold: true, color: C.background1 });
    text(s, body, { x, y: 4.3, w: 3.7, h: 1.3, fontSize: 16, color: C.background2 });
  }
  equalizer(s, 9.3, 6.75, [0.35, 0.6, 0.85, 0.55, 0.4, 0.75, 0.9, 0.5, 0.3], 0.2, 0.12, "Closing equalizer");
  s.addNotes("三点回顾。具体的操作步骤见《使用说明》。");

  // ---------- 12. appendix ----------
  pres.addSection({ title: "附录" });
  const head = (t) => ({ text: t, options: { bold: true, color: H.lt1, fill: { color: H.dk2 } } });
  const glossary = [
    [
      ["音频向量库（VDB）", "按“听感”存放和查找歌曲的数据库。VDB 是 Vector Database 的缩写。本项目使用名为 Chroma 的软件来存放。"],
      ["向量", "AI 听完一段音乐后给出的一串数字（这里是 512 个），相当于这首歌在“声音地图”上的坐标。"],
      ["CLAP", "一种 AI 模型，名字是 Contrastive Language-Audio Pretraining 的缩写，意思是“把声音和文字配对着学习”。本项目使用 LAION 发布的通用版 laion/larger_clap_general。"],
      ["CLIP", "OpenAI 在 2021 年发布的“图片 + 文字”配对学习模型。CLAP 把同样的思路用在声音上。"],
      ["频谱图", "把声音画成图：横向是时间，纵向是音高（频率），颜色深浅表示该时刻、该音高的音量。"],
    ],
    [
      ["开源", "程序或模型公开发布，任何人都可以下载使用。能否商用要看各自的许可；CLAP 的代码（CC0）和模型（Apache-2.0）都允许商用。"],
      ["GitHub", "全球最大的程序代码公开平台。CLAP 的代码发布在 github.com/LAION-AI/CLAP，“星”数相当于收藏数。"],
      ["Hugging Face", "最常用的 AI 模型公开平台，可以下载模型、查看说明和示例。CLAP 的模型页是 huggingface.co/laion/larger_clap_general。"],
      ["ICASSP", "IEEE 主办的声学、语音与信号处理国际会议，是声音领域的主要学术会议之一。"],
    ],
    [
      ["查询服务", "本项目提供的一个小程序：推荐时接收一句音乐描述，用 CLAP“读文字”的部分把它换算成地图上的坐标。"],
      ["曲库", "推荐系统已有的歌曲资料库（TAN_recommender 主库），保存曲名、歌手、专辑、歌单等信息。"],
      ["曲目编号（Spotify 曲目 ID）", "Spotify 给每个曲目版本分配的 22 位编号。同一首歌的单曲版和专辑版编号不同。"],
      ["歌词库", "按歌词内容查找歌曲的另一个向量库，与音频库配合使用。"],
    ],
  ];
  glossary.forEach((rows, page) => {
    s = pres.addSlide({ masterName: "CONTENT", sectionTitle: "附录" });
    s.addText(`附录：术语说明（${page + 1}/${glossary.length}）`, { placeholder: "title" });
    s.addTable([[head("术语"), head("通俗说明")], ...rows], {
      x: 0.7, y: 1.65, w: 11.95, colW: [3.0, 8.95],
      fontSize: 14, color: H.dk1, valign: "middle",
      border: { type: "solid", pt: 0.75, color: "D9D6E6" },
      fill: { color: H.lt1 }, rowH: 0.78, margin: [0.06, 0.12, 0.06, 0.12],
      objectName: `Glossary table ${page + 1}`,
    });
    s.addNotes("正文中带＊的词语都在这里说明。");
  });

  await finish(OUT);
})();
