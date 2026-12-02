// 生成面向音乐创作者的音频向量库概览幻灯片（日文版）。内容与 build_deck.js（中文版）逐页对应。
//   npm install && node build_deck_ja.js [输出路径]
// 默认输出 ../audio-vdb-overview.ja.pptx。修改中文版时同步修改本文件。
const path = require("path");
const { createDeck } = require("./deck_common");

const OUT = process.argv[2] || path.join(__dirname, "..", "audio-vdb-overview.ja.pptx");
const FONT = "Meiryo UI";

(async () => {
  const { pres, C, H, equalizer, iconCircle, card, text, termNote, finish } = createDeck({
    font: FONT,
    lang: "ja-JP",
    title: "「音」でぴったりの曲を見つける：音声ベクトルDB 概要",
    footer: "TAN 音声ベクトルDB ・ 概要",
    termNote: "＊ の付いた用語は、最後の付録で説明しています",
  });

  // ---------- 1. cover ----------
  pres.addSection({ title: "オープニング" });
  let s = pres.addSlide({ masterName: "TITLE_DARK", sectionTitle: "オープニング" });
  s.addText("「音」で、\nぴったりの曲を見つける", { placeholder: "title" });
  s.addText("音声ベクトルDB（TAN_audio_VDBBuilder）概要 ・ 音楽制作者向け", { placeholder: "body" });
  equalizer(s, 9.55, 5.6, [1.2, 2.1, 3.0, 2.4, 1.6, 2.8, 3.3, 2.2, 1.4], 0.26, 0.13, "Cover equalizer");
  text(s, "2026 年 11 月", { x: 0.7, y: 6.5, w: 4, h: 0.4, fontSize: 14, color: C.accent5 });
  s.addNotes("この資料では、できるだけ専門用語を使わずに、推薦システムのために新しく作った「音声ベクトルDB」が何で、何ができて、皆さんに何を用意していただくのかを説明します。");

  // ---------- 2. one-liner ----------
  s = pres.addSlide({ masterName: "CONTENT", sectionTitle: "オープニング" });
  s.addText("「歌詞を読む」に加えて「音を聴く」推薦へ", { placeholder: "title" });
  card(s, 0.7, 1.75, 5.6, 4.1, H.lt2, "Card lyrics");
  await iconCircle(s, 1.1, 2.15, 1.0, "FaBookOpen", C.accent3, "Lyrics");
  text(s, "これまで：歌詞を読む", { x: 2.35, y: 2.3, w: 3.8, h: 0.6, fontSize: 22, bold: true, color: C.text2 });
  text(s, "曲が「何を歌っているか」を理解：\nテーマ、ストーリー、感情の言葉。", { x: 1.1, y: 3.5, w: 4.8, h: 1.0, fontSize: 16 });
  text(s, "インスト曲や外国語の曲、\n「歌詞は悲しいのに曲は明るい」曲は、\n歌詞だけでは判断を誤りやすい。", { x: 1.1, y: 4.5, w: 4.8, h: 1.1, fontSize: 16, color: C.accent6 });
  s.addShape(pres.shapes.RIGHT_ARROW, { x: 6.45, y: 3.5, w: 0.45, h: 0.6, fill: { color: C.accent5 }, line: { type: "none" }, objectName: "Arrow" });
  card(s, 7.05, 1.75, 5.6, 4.1, H.dk2, "Card audio");
  await iconCircle(s, 7.45, 2.15, 1.0, "FaHeadphones", C.accent1, "Audio");
  text(s, "新しく：音を聴く", { x: 8.7, y: 2.3, w: 3.8, h: 0.6, fontSize: 22, bold: true, color: C.background1 });
  text(s, "曲が「どう聞こえるか」を感じ取る：", { x: 7.45, y: 3.5, w: 4.8, h: 0.5, fontSize: 16, color: C.background1 });
  const tags = ["テンポ", "勢い", "ムード", "質感", "楽器"];
  tags.forEach((t, i) => {
    const x = 7.45 + i * 0.95;
    s.addShape(pres.shapes.ROUNDED_RECTANGLE, { x, y: 4.2, w: 0.82, h: 0.5, rectRadius: 0.25, fill: { color: i % 2 ? C.accent2 : C.accent1 }, line: { type: "none" }, objectName: "Tag " + t });
    text(s, t, { x, y: 4.2, w: 0.82, h: 0.5, fontSize: 13, bold: true, color: C.background1, align: "center", valign: "middle" });
  });
  text(s, "両方を合わせて、テーマも雰囲気も合う推薦に。", { x: 7.45, y: 5.0, w: 4.8, h: 0.55, fontSize: 16, color: C.background2 });
  s.addNotes("ひとことで言うと、これまでの「歌詞で曲を探す」しくみに、「音で曲を探す」しくみを加えるものです。");

  // ---------- 3. where it is used ----------
  s = pres.addSlide({ masterName: "CONTENT", sectionTitle: "オープニング" });
  s.addText("使われる場所：車内の音楽推薦", { placeholder: "title" });
  text(s, "そのときの運転シーンに合わせて、「元気を出す」曲や「落ち着く」曲を推薦します。", { x: 0.7, y: 1.55, w: 11.9, h: 0.5, fontSize: 18, color: C.accent6 });
  const flow = [
    ["FaCarSide", C.accent3, "運転シーン", "例：深夜の長距離、\n朝の渋滞、週末のドライブ"],
    ["FaSlidersH", C.accent1, "求める効果", "元気を出す（気分を上げる）\nまたは 落ち着く（心を静める）"],
    ["FaMusic", C.accent2, "推薦する曲", "楽曲ライブラリ＊から、\n歌詞も音も合う曲を選ぶ"],
  ];
  for (let i = 0; i < flow.length; i++) {
    const [ic, col, head, body] = flow[i];
    const x = 0.7 + i * 4.2;
    card(s, x, 2.45, 3.6, 3.4, H.lt2, "Flow card " + (i + 1));
    await iconCircle(s, x + 1.3, 2.8, 1.0, ic, col, head);
    text(s, head, { x: x + 0.3, y: 4.0, w: 3.0, h: 0.55, fontSize: 20, bold: true, color: C.text2, align: "center" });
    text(s, body, { x: x + 0.2, y: 4.65, w: 3.2, h: 1.1, fontSize: 15, align: "center" });
    if (i < flow.length - 1)
      s.addShape(pres.shapes.RIGHT_ARROW, { x: x + 3.68, y: 4.0, w: 0.44, h: 0.55, fill: { color: C.accent5 }, line: { type: "none" }, objectName: "Flow arrow " + (i + 1) });
  }
  termNote(s);
  s.addNotes("音声ベクトルDBは、TAN の車内推薦システムの一部です。推薦システムはまず、そのシーンに「元気を出す」曲と「落ち着く」曲のどちらが合うかを判断し、楽曲ライブラリから合う曲を探します。シーンの例は説明のためのものです。");

  // ---------- 4. idea 1: sound map ----------
  pres.addSection({ title: "しくみ" });
  s = pres.addSlide({ masterName: "CONTENT", sectionTitle: "しくみ" });
  s.addText("曲ごとに「音の地図」上の位置がある", { placeholder: "title" });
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
  text(s, "ノリがよく力強い", { x: 3.0, y: 2.25, w: 2.6, h: 0.45, fontSize: 16, bold: true, color: C.accent1 });
  text(s, "静かで穏やか", { x: 2.0, y: 4.75, w: 2.4, h: 0.45, fontSize: 16, bold: true, color: C.accent2, align: "right" });
  text(s, "（イメージ図）", { x: 5.3, y: 1.95, w: 1.6, h: 0.35, fontSize: 12, color: C.accent5, align: "right" });
  const steps4 = [
    ["FaHeadphones", C.accent3, "AI がまず約 30 秒の\n切り出し音源を「聴く」"],
    ["FaWaveSquare", C.accent1, "聴いた印象を数字の列（512 個）\nで記録。これを「ベクトル＊」と呼ぶ"],
    ["FaMapMarkerAlt", C.accent2, "印象が近い曲ほど、\n地図の上でも近くに置かれる"],
  ];
  for (let i = 0; i < steps4.length; i++) {
    const [ic, col, t] = steps4[i];
    const y = 1.95 + i * 1.45;
    await iconCircle(s, 7.6, y, 0.8, ic, col, "Idea step " + (i + 1));
    text(s, t, { x: 8.65, y: y - 0.05, w: 4.0, h: 0.9, fontSize: 16, valign: "middle" });
  }
  text(s, "この地図に検索機能を加えたものが、\n音声ベクトルDB＊です", { x: 7.6, y: 6.0, w: 5.05, h: 0.75, fontSize: 16, bold: true, color: C.text2 });
  termNote(s);
  s.addNotes("地図をイメージしてください。曲はそれぞれ地図上の点です。AI が切り出し音源を聴いて座標を決めるので、印象が似ている曲は自然と集まります。実際の座標は 512 次元あり、ここで平面に描いているのはイメージです。");

  // ---------- 5. idea 2: search sound with words ----------
  s = pres.addSlide({ masterName: "CONTENT", sectionTitle: "しくみ" });
  s.addText("音楽の説明文ひとつで、合う音が見つかる", { placeholder: "title" });
  text(s, "ここで使う AI（CLAP＊）は、大量の「音」と「その音を説明する文」を一緒に学習しているため、文章と音を同じ地図の上で比べられます。", { x: 0.7, y: 1.55, w: 11.9, h: 0.8, fontSize: 18, color: C.accent6 });
  card(s, 0.7, 2.75, 4.6, 2.6, H.dk2, "Query bubble");
  text(s, "説明文", { x: 1.05, y: 3.0, w: 3.9, h: 0.45, fontSize: 14, color: C.accent4, bold: true });
  text(s, "calm acoustic guitar,\nslow tempo", { x: 1.05, y: 3.5, w: 3.9, h: 0.9, fontSize: 20, bold: true, color: C.background1 });
  text(s, "（静かなアコースティックギター、\nゆったりしたテンポ）", { x: 1.05, y: 4.45, w: 3.9, h: 0.75, fontSize: 14, color: C.background2 });
  s.addShape(pres.shapes.RIGHT_ARROW, { x: 5.5, y: 3.75, w: 0.7, h: 0.6, fill: { color: C.accent5 }, line: { type: "none" }, objectName: "Arrow query" });
  card(s, 6.4, 2.75, 6.25, 2.6, H.lt2, "Result list");
  text(s, "地図の上で、いちばん近い曲を探す", { x: 6.75, y: 3.0, w: 5.6, h: 0.45, fontSize: 14, bold: true, color: C.accent2 });
  ["穏やかなアコースティック・フォーク", "やさしいピアノ小品", "ゆったりしたアコギの弾き語り"].forEach((t, i) => {
    const y = 3.55 + i * 0.55;
    s.addShape(pres.shapes.OVAL, { x: 6.8, y: y + 0.1, w: 0.28, h: 0.28, fill: { color: C.accent2 }, line: { type: "none" }, objectName: "Result dot " + (i + 1) });
    text(s, t, { x: 7.25, y, w: 5.2, h: 0.48, fontSize: 16, valign: "middle" });
  });
  text(s, "説明文は現在英語を使います（この AI は主に英語の説明文で学習しているため）。右の結果はイメージです。", { x: 0.7, y: 5.75, w: 11.9, h: 0.5, fontSize: 14, color: C.accent5 });
  termNote(s);
  s.addNotes("推薦システムは、シーンの要望を短い音楽の説明文に書き換え、それを使って音の地図の上でいちばん近い曲を探します。右側の曲のジャンルはイメージです。");

  // ---------- CLAP 0. profile ----------
  pres.addSection({ title: "CLAP を知る" });
  s = pres.addSlide({ masterName: "CONTENT", sectionTitle: "CLAP を知る" });
  s.addText("CLAP とは：プロフィール", { placeholder: "title" });
  card(s, 0.7, 1.75, 4.6, 4.5, H.dk2, "Profile card");
  text(s, "CLAP", { x: 1.05, y: 2.0, w: 3.9, h: 0.9, fontSize: 44, bold: true, color: C.accent1 });
  text(s, "Contrastive Language-Audio Pretraining", { x: 1.05, y: 2.95, w: 3.9, h: 0.7, fontSize: 14, bold: true, color: C.background1 });
  text(s, "「音と文章をペアで学ぶ」という意味。", { x: 1.05, y: 3.7, w: 3.9, h: 0.5, fontSize: 15, color: C.background2 });
  text(s, "公式のひとこと紹介：", { x: 1.05, y: 4.45, w: 3.9, h: 0.35, fontSize: 12, color: C.accent4 });
  text(s, "\"CLAP is to audio\nwhat CLIP is to image.\"", { x: 1.05, y: 4.8, w: 3.9, h: 0.65, fontSize: 14, italic: true, color: C.background1 });
  text(s, "画像にとっての CLIP＊ が、\n音にとっての CLAP。", { x: 1.05, y: 5.5, w: 3.9, h: 0.7, fontSize: 14, color: C.background2 });
  const facts = [
    ["FaUsers", C.accent3, "誰が作った", "非営利団体 LAION の研究チーム。\n論文は 2022 年 11 月に公開、\n国際会議 ICASSP 2023＊ に採択。"],
    ["FaBookOpen", C.accent2, "何を学んだ", "論文の公開素材は約 63 万組の\n「音 + 説明文」。私たちが使う\n汎用版は、一般の音・音楽・\n人の声で学習。"],
    ["FaBalanceScale", C.accent1, "商用利用は", "オープンソース＊。\nコードもモデルも商用利用可\n（CC0 / Apache-2.0）。\n学習データは著作権上非公開。"],
    ["FaChartLine", C.accent4, "利用状況", "GitHub＊ のスター約 2,300。\nHugging Face＊ で先月\n約 35 万回ダウンロード。"],
  ];
  for (let i = 0; i < facts.length; i++) {
    const [ic, col, head, body] = facts[i];
    const x = 5.65 + (i % 2) * 3.55;
    const y = 1.75 + Math.floor(i / 2) * 2.35;
    card(s, x, y, 3.35, 2.15, H.lt2, "Fact " + head);
    await iconCircle(s, x + 0.25, y + 0.22, 0.6, ic, col, head);
    text(s, head, { x: x + 1.0, y: y + 0.3, w: 2.2, h: 0.45, fontSize: 18, bold: true, color: C.text2 });
    text(s, body, { x: x + 0.25, y: y + 0.88, w: 2.95, h: 1.2, fontSize: 12 });
  }
  text(s, "出典：Hugging Face モデルページ laion/larger_clap_general、GitHub LAION-AI/CLAP、論文 arXiv:2211.06687（2026 年 11 月閲覧）", { x: 0.7, y: 6.5, w: 11.0, h: 0.35, fontSize: 11, color: C.accent5 });
  termNote(s);
  s.addNotes("CLAP は非営利団体 LAION が公開したオープンソースのモデルで、論文は 2022 年 11 月に公開され、ICASSP 2023 に採択されました。公式は「音の CLIP」と紹介しています。CLIP は画像と文章をペアで学ぶモデルで、CLAP は同じ考え方で音を学びます。論文で公開された学習素材 LAION-Audio-630K は 633,526 組の音と説明文です。私たちが使う larger_clap_general は、公式の説明では一般の音・音楽・人の声で学習しています。コードは CC0、モデルの重みは Apache-2.0 で、どちらも商用利用できます。学習データそのものは著作権の都合で公開されていません。ダウンロード数は 2026 年 11 月に Hugging Face を確認したときの数字（先月約 35.5 万回）です。");

  // ---------- CLAP 1. how it learned ----------
  s = pres.addSlide({ masterName: "CONTENT", sectionTitle: "CLAP を知る" });
  s.addText("CLAP はどうやって「聴く」ことを覚えたか", { placeholder: "title" });
  card(s, 0.7, 1.75, 6.1, 3.9, H.lt2, "Pairs card");
  text(s, "学習素材：音 + 説明文（例）", { x: 1.0, y: 1.95, w: 5.6, h: 0.4, fontSize: 14, bold: true, color: C.accent6 });
  const pairs = [
    ["FaGuitar", C.accent1, "upbeat electric guitar and drums", "明るいエレキギターとドラム"],
    ["FaMusic", C.accent2, "soft piano, slow and calm", "やわらかく穏やかなピアノ"],
    ["FaDog", C.accent3, "a dog barking in the distance", "遠くで犬が吠える声"],
  ];
  for (let i = 0; i < pairs.length; i++) {
    const [ic, col, en, ja] = pairs[i];
    const y = 2.5 + i * 1.0;
    await iconCircle(s, 1.0, y, 0.75, ic, col, "Pair sound " + (i + 1));
    s.addShape(pres.shapes.LINE, { x: 1.8, y: y + 0.375, w: 0.45, h: 0, line: { color: C.accent5, width: 2, dashType: "dash" }, objectName: "Pair link " + (i + 1) });
    s.addShape(pres.shapes.ROUNDED_RECTANGLE, { x: 2.3, y: y + 0.02, w: 4.2, h: 0.72, rectRadius: 0.1, fill: { color: C.background1 }, line: { color: "D9D6E6", width: 0.75 }, objectName: "Pair caption " + (i + 1) });
    text(s, en, { x: 2.5, y: y + 0.07, w: 3.9, h: 0.35, fontSize: 14, bold: true, color: C.text2 });
    text(s, ja, { x: 2.5, y: y + 0.4, w: 3.9, h: 0.3, fontSize: 12, color: C.accent6 });
  }
  const learn = [
    ["「音 + 説明文」を大量に聴いた", "音楽、身の回りの音、人の声を含みます。"],
    ["ペア合わせを繰り返し練習", "説明が合うものは近くに、合わないものは遠くに。\nこうして音と文章が同じ地図に並びます。"],
    ["タグも文章に書き直す", "「ピアノ」「雨音」のようなタグしかない素材は、\n説明文に書き直してから学ぶと、よりよく学べます。"],
  ];
  learn.forEach(([head, body], i) => {
    const y = 1.8 + i * 1.3;
    text(s, String(i + 1), { x: 7.3, y, w: 0.5, h: 0.6, fontSize: 28, bold: true, color: [C.accent1, C.accent2, C.accent3][i] });
    text(s, head, { x: 7.85, y: y + 0.05, w: 4.8, h: 0.45, fontSize: 18, bold: true, color: C.text2 });
    text(s, body, { x: 7.85, y: y + 0.5, w: 4.8, h: 0.75, fontSize: 14 });
  });
  card(s, 0.7, 5.85, 11.95, 0.8, H.dk2, "Learning takeaway");
  text(s, "だから得意なのは「短い英語の説明文」。推薦の前にシーンを短い説明文に書き換えるのは、このためです。", { x: 1.0, y: 5.85, w: 11.4, h: 0.8, fontSize: 16, bold: true, color: C.background1, valign: "middle" });
  s.addNotes("CLAP は「音と文章をペアにして学ぶ」という意味です。説明文の付いた大量の音を聴き、合うものどうしを近くに、合わないものを遠くに置く練習をしました。論文ではもう一つ、キーワードのタグしかない素材を説明文に書き直してから学ぶ工夫も紹介されています（論文では keyword-to-caption と呼んでいます）。左の 3 組は例で、実際の学習素材は英語の説明文です。短い文で学んでいるため、推薦システムは運転シーンを短い音楽の説明文に書き換えてから CLAP に渡します。");

  // ---------- CLAP 2. official example ----------
  s = pres.addSlide({ masterName: "CONTENT", sectionTitle: "CLAP を知る" });
  s.addText("公式の例：教えていなくても正解できる", { placeholder: "title" });
  text(s, "Hugging Face モデルページの例：音といくつかの候補の説明文を渡すと、それぞれに点数をつけます。", { x: 0.7, y: 1.55, w: 11.9, h: 0.5, fontSize: 18, color: C.accent6 });
  card(s, 0.7, 2.35, 3.3, 2.6, H.dk2, "Example audio");
  await iconCircle(s, 1.05, 2.65, 0.9, "FaDog", C.accent3, "Dog audio");
  text(s, "犬の鳴き声", { x: 1.05, y: 3.75, w: 2.7, h: 0.5, fontSize: 20, bold: true, color: C.background1 });
  text(s, "（公開音声データセットの\nサンプル音源）", { x: 1.05, y: 4.25, w: 2.7, h: 0.6, fontSize: 12, color: C.background2 });
  s.addShape(pres.shapes.RIGHT_ARROW, { x: 4.2, y: 3.35, w: 0.6, h: 0.6, fill: { color: C.accent5 }, line: { type: "none" }, objectName: "Arrow example" });
  card(s, 5.0, 2.35, 7.65, 2.6, H.lt2, "Example scores");
  text(s, "候補の説明文", { x: 5.35, y: 2.55, w: 3.5, h: 0.4, fontSize: 14, bold: true, color: C.accent6 });
  text(s, "スコア", { x: 11.0, y: 2.55, w: 1.3, h: 0.4, fontSize: 14, bold: true, color: C.accent6, align: "right" });
  const labels = [["Sound of a dog", "犬の音", 0.999, "99.9%", C.accent1], ["Sound of vacuum cleaner", "掃除機の音", 0.001, "0.1%", C.accent5]];
  labels.forEach(([en, ja, v, pct, col], i) => {
    const y = 3.1 + i * 0.9;
    text(s, en, { x: 5.35, y, w: 3.2, h: 0.4, fontSize: 16, bold: true, color: C.text2 });
    text(s, ja, { x: 5.35, y: y + 0.4, w: 3.2, h: 0.35, fontSize: 12, color: C.accent6 });
    s.addShape(pres.shapes.ROUNDED_RECTANGLE, { x: 8.6, y: y + 0.12, w: 2.4, h: 0.32, rectRadius: 0.16, fill: { color: C.background1 }, line: { color: "D9D6E6", width: 0.75 }, objectName: "Score track " + (i + 1) });
    s.addShape(pres.shapes.ROUNDED_RECTANGLE, { x: 8.6, y: y + 0.12, w: Math.max(0.32, 2.4 * v), h: 0.32, rectRadius: 0.16, fill: { color: col }, line: { type: "none" }, objectName: "Score bar " + (i + 1) });
    text(s, pct, { x: 11.1, y: y + 0.05, w: 1.2, h: 0.45, fontSize: 16, bold: true, color: col === C.accent1 ? C.accent1 : C.accent6, align: "right" });
  });
  const usage = [
    [0.7, C.accent3, "公式の使い方", "音を聴く → 候補の説明文から、いちばん合うものを選ぶ"],
    [6.75, C.accent1, "私たちの使い方（逆向き）", "説明文 → 楽曲ライブラリ＊から、いちばん合う曲を選ぶ"],
  ];
  for (const [x, col, head, body] of usage) {
    s.addShape(pres.shapes.ROUNDED_RECTANGLE, { x, y: 5.25, w: 5.9, h: 1.15, rectRadius: 0.12, fill: { color: C.background1 }, line: { color: col, width: 1.5 }, objectName: "Usage " + head });
    text(s, head, { x: x + 0.3, y: 5.36, w: 5.3, h: 0.4, fontSize: 16, bold: true, color: col });
    text(s, body, { x: x + 0.3, y: 5.8, w: 5.4, h: 0.5, fontSize: 14 });
  }
  termNote(s);
  s.addNotes("これは Hugging Face モデルページにある公式の例です。CLAP に犬の鳴き声と、「犬の音」「掃除機の音」という 2 つの候補の説明文を渡すと、前者に 99.9% の点数をつけます。「犬の鳴き声を聞き分ける」ための専用の学習はしていませんが、音と説明文のペアを大量に学んでいるので、そのまま判断できます。私たちの使い方はその逆で、音楽の説明文を渡して、楽曲ライブラリからいちばん合う曲を探します。");

  // ---------- CLAP 3. how it listens to a clip ----------
  s = pres.addSlide({ masterName: "CONTENT", sectionTitle: "CLAP を知る" });
  s.addText("切り出し音源を、どう「聴く」のか", { placeholder: "title" });
  const listen = [
    ["FaFileAudio", C.accent1, "形式をそろえる", "モノラル・48 kHz に\nそろえる。"],
    ["FaImage", C.accent3, "スペクトログラム＊化", "一枚の絵のように：\n横が時間、縦が音の高さ、\n色の濃さが音量。"],
    ["FaSearch", C.accent2, "約 10 秒ずつ詳しく", "長い音源は数か所を\n取り出して見てから、\nまとめる。"],
    ["FaMapMarkerAlt", C.accent4, "512 個の数字に", "これがこの曲の\n「音の地図」上の座標。"],
  ];
  for (let i = 0; i < listen.length; i++) {
    const [ic, col, head, body] = listen[i];
    const x = 0.7 + i * 3.05;
    card(s, x, 1.75, 2.75, 3.6, H.lt2, "Listen step " + (i + 1));
    text(s, String(i + 1), { x: x + 0.25, y: 1.9, w: 0.5, h: 0.55, fontSize: 24, bold: true, color: col });
    await iconCircle(s, x + 0.95, 2.35, 0.85, ic, col, head);
    text(s, head, { x: x + 0.15, y: 3.35, w: 2.45, h: 0.5, fontSize: 16, bold: true, color: C.text2, align: "center" });
    text(s, body, { x: x + 0.15, y: 3.9, w: 2.45, h: 1.3, fontSize: 13, align: "center" });
    if (i < listen.length - 1)
      s.addShape(pres.shapes.RIGHT_ARROW, { x: x + 2.8, y: 3.3, w: 0.22, h: 0.4, fill: { color: C.accent5 }, line: { type: "none" }, objectName: "Listen arrow " + (i + 1) });
  }
  card(s, 0.7, 5.65, 11.95, 0.95, "FFF4DC", "Listen tip");
  text(s, [
    { text: "制作者にとっての意味：", options: { bold: true, color: C.text2 } },
    { text: "詳しく見られるのは音源の一部なので、曲全体の雰囲気を代表する部分を切り出すと、結果が安定します。取り出し方は固定しているので、同じ音源なら毎回同じ座標になります。" },
  ], { x: 1.0, y: 5.65, w: 11.4, h: 0.95, fontSize: 14, valign: "middle" });
  termNote(s);
  s.addNotes("公式資料によると、CLAP は音をスペクトログラムに変換して分析し、標準では一度に約 10 秒を処理します。それより長い音声は、数か所を取り出し、全体を縮めたものと合わせて見ます（transformers のドキュメントでは fusion と呼ばれています）。私たちの切り出し音源は約 30 秒なので、すべての部分が同じように詳しく見られるわけではありません。DB 構築プログラムは取り出し方の乱数を固定しているので、同じ音源からは毎回同じ結果になります。文章を読む部分は英語の言語モデルで、説明文に英語を使うのはこのためです。");

  // ---------- CLAP 4. two ears, one map ----------
  s = pres.addSlide({ masterName: "CONTENT", sectionTitle: "CLAP を知る" });
  s.addText("2 つの「耳」で、1 枚の地図を共有", { placeholder: "title" });
  const ears = [
    [0.7, "FaHeadphones", C.accent1, "DB 構築時：音を聴く", "各曲の切り出し音源を「聴いて」、地図の上に置く。", "事前に一度だけ"],
    [8.75, "FaCommentDots", C.accent3, "推薦時：文章を読む", "音楽の説明文を「読んで」地図に置き、いちばん近い曲を探す。", "推薦のたびに検索サービス＊が実行"],
  ];
  for (const [x, ic, col, head, body, chip] of ears) {
    card(s, x, 1.85, 3.9, 3.7, H.lt2, "Ear " + head);
    await iconCircle(s, x + 0.35, 2.15, 0.9, ic, col, head);
    text(s, head, { x: x + 0.35, y: 3.2, w: 3.4, h: 0.5, fontSize: 18, bold: true, color: C.text2 });
    text(s, body, { x: x + 0.35, y: 3.75, w: 3.3, h: 0.95, fontSize: 15 });
    s.addShape(pres.shapes.ROUNDED_RECTANGLE, { x: x + 0.35, y: 4.8, w: 3.2, h: 0.45, rectRadius: 0.22, fill: { color: C.background1 }, line: { color: col, width: 1 }, objectName: "Chip " + head });
    text(s, chip, { x: x + 0.35, y: 4.8, w: 3.2, h: 0.45, fontSize: 12, align: "center", valign: "middle", color: C.text2 });
  }
  s.addShape(pres.shapes.RIGHT_ARROW, { x: 4.72, y: 3.4, w: 0.5, h: 0.6, fill: { color: C.accent5 }, line: { type: "none" }, objectName: "Arrow build" });
  s.addShape(pres.shapes.LEFT_ARROW, { x: 8.13, y: 3.4, w: 0.5, h: 0.6, fill: { color: C.accent5 }, line: { type: "none" }, objectName: "Arrow query" });
  card(s, 5.35, 1.85, 2.65, 3.7, H.dk2, "Shared map");
  text(s, "同じ\n「音の地図」", { x: 5.35, y: 2.1, w: 2.65, h: 0.9, fontSize: 18, bold: true, color: C.background1, align: "center" });
  [[5.8, 3.4, C.accent1], [6.25, 3.2, C.accent1], [6.05, 3.8, C.accent1], [7.1, 4.4, C.accent2], [7.45, 4.85, C.accent2], [6.85, 4.95, C.accent2]].forEach(([x, y, col], i) => {
    s.addShape(pres.shapes.OVAL, { x, y, w: 0.26, h: 0.26, fill: { color: col }, line: { type: "none" }, objectName: "Map dot " + (i + 1) });
  });
  s.addShape(pres.shapes.OVAL, { x: 6.5, y: 4.15, w: 0.3, h: 0.3, fill: { color: C.accent4 }, line: { color: C.background1, width: 1.5 }, objectName: "Query dot" });
  text(s, "説明文", { x: 5.95, y: 4.5, w: 1.1, h: 0.3, fontSize: 12, color: C.accent4, align: "center" });
  text(s, "2 つの耳は同じ CLAP の一部なので、音と文章を直接比べられます。\nDB 構築と推薦では必ず同じモデルを使います。片方を替えると、地図が合わなくなります。", { x: 0.7, y: 5.85, w: 11.95, h: 0.8, fontSize: 16, color: C.accent6 });
  termNote(s);
  s.addNotes("CLAP には、音を聴く部分と文章を読む部分の 2 つがあり、同じ地図を共有しています。DB 構築のときは「音を聴く」部分だけを使って各曲を地図に置き、推薦のときは「文章を読む」部分で説明文を地図に置いて、いちばん近い曲を探します。そのため、DB 構築と検索サービスでは必ず同じモデル・同じ設定を使う必要があります。");

  // ---------- 6. finding: chart ----------
  s = pres.addSlide({ masterName: "CONTENT", sectionTitle: "CLAP を知る" });
  s.addText("音楽家のように説明すると、よく見つかる", { placeholder: "title" });
  s.addChart(pres.charts.BAR, [{
    name: "正解率",
    labels: ["ランダムに当てる", "運転シーンの長文をそのまま使う", "短い音楽の説明文に変える"],
    values: [50, 50.6, 76.3],
  }], {
    x: 0.7, y: 1.7, w: 7.2, h: 4.6, barDir: "bar",
    chartColors: [H.accent5, H.accent3, H.accent1],
    showValue: true, dataLabelPosition: "outEnd", dataLabelFormatCode: '0.0"%"',
    dataLabelColor: H.dk1, dataLabelFontSize: 14, dataLabelFontFace: FONT,
    catAxisLabelColor: H.dk1, catAxisLabelFontSize: 13, catAxisLabelFontFace: FONT,
    catAxisOrientation: "maxMin",
    valAxisHidden: true, valAxisMinVal: 0, valAxisMaxVal: 100,
    valGridLine: { style: "none" }, catGridLine: { style: "none" },
    showLegend: false, showTitle: false, barGapWidthPct: 60,
    objectName: "Accuracy chart",
  });
  card(s, 8.3, 1.75, 4.35, 4.55, H.lt2, "Finding card");
  text(s, "よい説明文に含める要素", { x: 8.65, y: 2.05, w: 3.8, h: 0.45, fontSize: 18, bold: true, color: C.text2 });
  ["テンポの速さ", "エネルギーの強さ", "ムード", "音の質感", "楽器"].forEach((t, i) => {
    const y = 2.65 + i * 0.5;
    s.addShape(pres.shapes.OVAL, { x: 8.7, y: y + 0.12, w: 0.2, h: 0.2, fill: { color: i % 2 ? C.accent2 : C.accent1 }, line: { type: "none" }, objectName: "Element dot " + (i + 1) });
    text(s, t, { x: 9.05, y, w: 3.3, h: 0.45, fontSize: 16, valign: "middle" });
  });
  text(s, "長いシーンの物語だと、\nかえって AI が要点をつかめない", { x: 8.65, y: 5.25, w: 3.85, h: 0.85, fontSize: 15, color: C.accent6 });
  text(s, "テスト方法：「元気を出す / 落ち着く」の印を付けた 50 曲から 2 曲ずつ比べ、要望に合う方を AI が判定できるかを測定（2026 年 9 月の社内テスト）。", { x: 0.7, y: 6.35, w: 7.4, h: 0.55, fontSize: 11, color: C.accent5 });
  s.addNotes("社内テストの結果です。運転シーンの長い文章をそのまま AI に渡すと、正解率は約 51% で、ランダムに当てた場合（50%）とほとんど変わりませんでした。テンポ、エネルギー、ムード、質感、楽器といった短い説明文に変えると、約 76% まで上がりました。システムがシーンを音楽の説明文に書き換えるのはこのためです。");

  // ---------- 7. build flow ----------
  pres.addSection({ title: "DB 構築と利用" });
  s = pres.addSlide({ masterName: "CONTENT", sectionTitle: "DB 構築と利用" });
  s.addText("DB 構築は 5 ステップ、ほとんどは自動", { placeholder: "title" });
  const build = [
    ["FaFileAudio", C.accent1, "音源を用意", "1 曲につき\n25～35 秒の\nWAV / MP3", "手作業"],
    ["FaTags", C.accent3, "曲と対応付け", "ファイル名か表で\n「どの曲か」を\n指定", "手作業"],
    ["FaCheckCircle", C.accent2, "自動チェック", "再生できるか、長さ、\n楽曲ライブラリ＊に\nあるか", "自動"],
    ["FaWaveSquare", C.accent1, "座標を作る", "AI が 1 曲ずつ\n「聴いて」座標を\n記録", "自動"],
    ["FaDatabase", C.accent2, "音声DBに保存", "推薦時に\nいつでも検索", "自動"],
  ];
  for (let i = 0; i < build.length; i++) {
    const [ic, col, head, body, who] = build[i];
    const x = 0.7 + i * 2.43;
    card(s, x, 1.85, 2.15, 4.45, H.lt2, "Step card " + (i + 1));
    text(s, String(i + 1), { x: x + 0.2, y: 2.0, w: 0.6, h: 0.6, fontSize: 28, bold: true, color: col });
    await iconCircle(s, x + 0.62, 2.7, 0.9, ic, col, "Step " + (i + 1));
    text(s, head, { x: x + 0.05, y: 3.75, w: 2.05, h: 0.5, fontSize: 17, bold: true, color: C.text2, align: "center" });
    text(s, body, { x: x + 0.05, y: 4.3, w: 2.05, h: 1.3, fontSize: 13, align: "center" });
    s.addShape(pres.shapes.ROUNDED_RECTANGLE, { x: x + 0.5, y: 5.7, w: 1.15, h: 0.38, rectRadius: 0.19, fill: { color: who === "手作業" ? C.accent4 : C.background1 }, line: { color: C.accent5, width: 0.75 }, objectName: "Who " + (i + 1) });
    text(s, who, { x: x + 0.5, y: 5.7, w: 1.15, h: 0.38, fontSize: 12, bold: true, align: "center", valign: "middle", color: C.text1 });
  }
  termNote(s);
  s.addNotes("人の手が必要なのは最初の 2 ステップだけです。音源を用意し、それぞれがどの曲かを指定します。ファイル名をそのまま楽曲 ID にすれば、表の記入も不要です。その後のチェック、作成、保存はすべてプログラムが行います。");

  // ---------- 8. at recommendation time ----------
  s = pres.addSlide({ masterName: "CONTENT", sectionTitle: "DB 構築と利用" });
  s.addText("推薦時は、歌詞と音の 2 ルートで探す", { placeholder: "title" });
  card(s, 0.7, 2.9, 2.6, 1.5, H.dk2, "Need box");
  text(s, "シーンの要望", { x: 0.7, y: 3.05, w: 2.6, h: 0.5, fontSize: 18, bold: true, color: C.background1, align: "center" });
  text(s, "例：元気を出したい", { x: 0.7, y: 3.6, w: 2.6, h: 0.5, fontSize: 14, color: C.background2, align: "center" });
  const lanes = [
    [1.85, "FaBookOpen", C.accent3, "歌詞DB＊", "何を歌っているか"],
    [4.25, "FaHeadphones", C.accent1, "音声DB", "どう聞こえるか"],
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
  text(s, "「同じ曲」でまとめる", { x: 8.5, y: 3.05, w: 4.15, h: 0.5, fontSize: 18, bold: true, color: C.background1, align: "center" });
  text(s, "両方に合う曲を上位に", { x: 8.5, y: 3.6, w: 4.15, h: 0.5, fontSize: 14, color: C.background2, align: "center" });
  card(s, 0.7, 5.75, 11.95, 0.85, "FFF4DC", "Version tip");
  text(s, [
    { text: "注意：", options: { bold: true, color: C.text2 } },
    { text: "両者は「楽曲ID＊」で同じ曲を見分けます。シングル版とアルバム版などは ID が異なるため、音声は歌詞と同じ版を使ってください。" },
  ], { x: 1.0, y: 5.75, w: 11.4, h: 0.85, fontSize: 15, valign: "middle" });
  termNote(s);
  s.addNotes("推薦時は 2 つのルートで同時に探し、同じ曲どうしをまとめます。まとめるときの目印は楽曲 ID なので、同じ曲の音声と歌詞は同じ版に対応させる必要があります。一致しない場合は、DB 構築ツールが注意を表示します。");

  // ---------- 9. can / cannot ----------
  s = pres.addSlide({ masterName: "CONTENT", sectionTitle: "DB 構築と利用" });
  s.addText("できること、できないこと", { placeholder: "title" });
  const cols = [
    [0.7, "FaCheckCircle", C.accent2, "できる", [
      "聞こえ方が近い曲を見つける",
      "「静かで穏やか」と「ノリがよく力強い」を区別",
      "歌詞のないインスト曲も見つかる",
      "曲を追加したときは新しい分だけ処理",
    ]],
    [6.85, "FaTimesCircle", C.accent1, "できない", [
      "作品の良し悪しや録音品質の評価",
      "「どの曲か」の自動判別（人手で対応付けが必要）",
      "歌詞の内容の理解（歌詞DBが担当）",
      "音源の自動切り出し",
    ]],
  ];
  for (const [x, ic, col, head, items] of cols) {
    card(s, x, 1.75, 5.8, 3.75, H.lt2, "Column " + head);
    await iconCircle(s, x + 0.4, 2.1, 0.85, ic, col, head);
    text(s, head, { x: x + 1.45, y: 2.25, w: 4.0, h: 0.6, fontSize: 22, bold: true, color: C.text2 });
    text(s, items.map((t, i) => ({ text: t, options: { bullet: { indent: 18 }, breakLine: i < items.length - 1 } })),
      { x: x + 0.45, y: 3.15, w: 5.15, h: 2.2, fontSize: 15, paraSpaceAfter: 8 });
  }
  card(s, 0.7, 5.8, 11.95, 0.8, H.dk2, "Takeaway band");
  text(s, "ひとことで：判断しているのは「聞こえ方が似ているか」で、「作品の良し悪し」ではありません。", { x: 1.0, y: 5.8, w: 11.4, h: 0.8, fontSize: 17, bold: true, color: C.background1, valign: "middle" });
  s.addNotes("音声ベクトルDBが得意なのは「聞こえ方」の近さで、作品の評価ではありません。どの切り出し音源がどの曲かは、人がシステムに教える必要があります。");

  // ---------- 10. tips for creators ----------
  s = pres.addSlide({ masterName: "CONTENT", sectionTitle: "DB 構築と利用" });
  s.addText("音源を用意するときのポイント", { placeholder: "title" });
  const tips = [
    ["FaStar", C.accent1, "いちばん代表的な部分を選ぶ", "AI が聴くのはこの部分だけ。曲の雰囲気が最も出る部分（サビなど）がおすすめ。"],
    ["FaRulerHorizontal", C.accent3, "同じDB内では切り出し方をそろえる", "長さや選び方を統一。\n切り出し方を変えるときは新しいDBを作る。"],
    ["FaMusic", C.accent2, "1 曲につき音源は 1 つ", "同じ曲の音源が複数あるときは、\n1 ファイルにまとめる。"],
    ["FaCodeBranch", C.accent4, "歌詞DBと同じ版にする", "シングル版・アルバム版などは、\n歌詞DBと同じ楽曲 ID の版を選ぶ。"],
    ["FaShieldAlt", C.accent6, "使ってよい音源か確認する", "提供する音源が、\n今回の処理に使ってよいものか確認する。"],
  ];
  for (let i = 0; i < tips.length; i++) {
    const [ic, col, head, body] = tips[i];
    const colIdx = i < 3 ? 0 : 1;
    const row = i < 3 ? i : i - 3;
    const x = 0.7 + colIdx * 6.15;
    const y = 1.75 + row * 1.6;
    card(s, x, y, 5.8, 1.4, H.lt2, "Tip " + (i + 1));
    await iconCircle(s, x + 0.3, y + 0.3, 0.8, ic, col, head);
    text(s, head, { x: x + 1.3, y: y + 0.16, w: 4.4, h: 0.45, fontSize: 17, bold: true, color: C.text2 });
    text(s, body, { x: x + 1.3, y: y + 0.63, w: 4.35, h: 0.72, fontSize: 13 });
  }
  equalizer(s, 7.45, 6.35, [0.6, 1.0, 1.35, 0.9, 0.55, 1.15, 1.4, 0.8], 0.24, 0.3, "Tips equalizer");
  s.addNotes("切り出し方によって、AI が何を「聴く」かが決まります。どの部分を選ぶかは提案であり、具体的なルールはプロジェクトで決めて構いませんが、同じDBの中では統一してください。");

  // ---------- 11. summary ----------
  pres.addSection({ title: "まとめ" });
  s = pres.addSlide({ masterName: "CLOSING_DARK", sectionTitle: "まとめ" });
  s.addText("まとめ", { placeholder: "title" });
  const sum = [
    ["FaHeadphones", C.accent1, "音も「検索」できる", "曲ごとに音の地図上の位置があり、\n印象の近い曲どうしが近くに並ぶ。"],
    ["FaCommentDots", C.accent3, "音楽家の言葉で説明", "テンポ・勢い・ムード・質感・楽器。\n短い説明文のほうが正確。"],
    ["FaFileAudio", C.accent2, "音源と対応付けを用意", "残りのチェック・作成・保存は、\nすべて自動で行われる。"],
  ];
  for (let i = 0; i < sum.length; i++) {
    const [ic, col, head, body] = sum[i];
    const x = 0.7 + i * 4.1;
    await iconCircle(s, x, 2.35, 1.0, ic, col, head);
    text(s, head, { x, y: 3.6, w: 3.8, h: 0.6, fontSize: 21, bold: true, color: C.background1 });
    text(s, body, { x, y: 4.3, w: 3.8, h: 1.3, fontSize: 15, color: C.background2 });
  }
  equalizer(s, 9.3, 6.75, [0.35, 0.6, 0.85, 0.55, 0.4, 0.75, 0.9, 0.5, 0.3], 0.2, 0.12, "Closing equalizer");
  s.addNotes("3 つのポイントのおさらいです。具体的な操作手順は『使用手順書』を参照してください。");

  // ---------- 12. appendix ----------
  pres.addSection({ title: "付録" });
  const head = (t) => ({ text: t, options: { bold: true, color: H.lt1, fill: { color: H.dk2 } } });
  const glossary = [
    [
      ["音声ベクトルDB（VDB）", "「聞こえ方」で曲を保存・検索するデータベース。VDB は Vector Database の略。本プロジェクトでは Chroma というソフトウェアで保存しています。"],
      ["ベクトル", "AI が音楽を聴いて出す数字の列（ここでは 512 個）。その曲の「音の地図」上の座標にあたります。"],
      ["CLAP", "AI モデルの名前で、Contrastive Language-Audio Pretraining の略。「音と文章をペアにして学ぶ」という意味。本プロジェクトでは LAION が公開した汎用版 laion/larger_clap_general を使用。"],
      ["CLIP", "OpenAI が 2021 年に発表した、「画像 + 文章」をペアで学ぶモデル。CLAP は同じ考え方を音に応用しています。"],
      ["スペクトログラム", "音を絵にしたもの。横が時間、縦が音の高さ（周波数）、色の濃さがその時刻・その高さの音量を表します。"],
    ],
    [
      ["オープンソース", "プログラムやモデルを公開し、誰でもダウンロードして使えるようにすること。商用利用の可否はライセンス次第で、CLAP のコード（CC0）とモデル（Apache-2.0）はどちらも商用利用できます。"],
      ["GitHub", "世界最大のプログラムコード公開サービス。CLAP のコードは github.com/LAION-AI/CLAP で公開されており、「スター」はお気に入り登録の数にあたります。"],
      ["Hugging Face", "AI モデルを公開する代表的なサービス。モデルのダウンロードや、説明・使用例の確認ができます。CLAP のモデルページは huggingface.co/laion/larger_clap_general。"],
      ["ICASSP", "IEEE が主催する、音響・音声・信号処理の国際会議。音の分野の主要な学会の一つです。"],
    ],
    [
      ["検索サービス", "本プロジェクトが提供する小さなプログラム。推薦時に音楽の説明文を受け取り、CLAP の「文章を読む」部分で地図上の座標に変換します。"],
      ["楽曲ライブラリ", "推薦システムがすでに持っている楽曲のデータベース（TAN_recommender のメインDB）。曲名・アーティスト・アルバム・プレイリストなどを保存しています。"],
      ["楽曲ID（Spotify 楽曲ID）", "Spotify が楽曲の版ごとに付けている 22 文字の ID。同じ曲でも、シングル版とアルバム版では ID が異なります。"],
      ["歌詞DB", "歌詞の内容で曲を探す、もう一つのベクトルDB。音声DBと組み合わせて使います。"],
    ],
  ];
  glossary.forEach((rows, page) => {
    s = pres.addSlide({ masterName: "CONTENT", sectionTitle: "付録" });
    s.addText(`付録：用語の説明（${page + 1}/${glossary.length}）`, { placeholder: "title" });
    s.addTable([[head("用語"), head("わかりやすい説明")], ...rows], {
      x: 0.7, y: 1.65, w: 11.95, colW: [3.0, 8.95],
      fontSize: 13, color: H.dk1, valign: "middle", lang: "ja-JP",
      border: { type: "solid", pt: 0.75, color: "D9D6E6" },
      fill: { color: H.lt1 }, rowH: 0.78, margin: [0.06, 0.12, 0.06, 0.12],
      objectName: `Glossary table ${page + 1}`,
    });
    s.addNotes("本文で ＊ の付いた用語を、ここで説明しています。");
  });

  await finish(OUT);
})();
