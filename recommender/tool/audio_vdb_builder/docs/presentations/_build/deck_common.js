// 中文版与日文版概览幻灯片共用的主题、版式和绘图辅助函数。
// 各语言脚本（build_deck.js / build_deck_ja.js）只写每页的内容。
const pptxgen = require("pptxgenjs");
const JSZip = require("jszip");
const fs = require("fs");
const React = require("react");
const ReactDOMServer = require("react-dom/server");
const sharp = require("sharp");
const fa = require("react-icons/fa");

const COLORS = {
  dk1: "1E1B2E", lt1: "FFFFFF", dk2: "2B2350", lt2: "F1F0F7",
  accent1: "FF6B4A", accent2: "3FB8AF", accent3: "7C6CF2",
  accent4: "FFC24B", accent5: "8E8AA6", accent6: "4A4370",
  hlink: "7C6CF2", folHlink: "8E8AA6",
};
const THEME_NAME = "Sound Map";

async function icon(name, color = "FFFFFF") {
  const svg = ReactDOMServer.renderToStaticMarkup(
    React.createElement(fa[name], { color: "#" + color, size: 256 })
  );
  const buf = await sharp(Buffer.from(svg)).png().toBuffer();
  return "image/png;base64," + buf.toString("base64");
}

// font: one face for headings and body, written into both the Latin and East Asian slots.
// lang: proofing language of the text (zh-CN / ja-JP).
function createDeck({ font, lang, title, footer, termNote }) {
  const pres = new pptxgen();
  pres.layout = "LAYOUT_WIDE"; // 13.333 x 7.5
  pres.theme = { headFontFace: font, bodyFontFace: font };
  pres.title = title;
  pres.author = "TAN_audio_VDBBuilder";
  const C = pres.SchemeColor;
  const H = COLORS; // hex, for options that only take hex

  // ---------- layouts ----------
  const slideNumber = { x: 12.0, y: 6.95, w: 0.6, h: 0.35, fontSize: 10, color: H.accent5, align: "right" };
  pres.defineSlideMaster({
    title: "TITLE_DARK",
    background: { color: H.dk2 },
    objects: [
      { placeholder: { options: { name: "title", type: "title", x: 0.7, y: 2.2, w: 8.2, h: 1.9, fontSize: 40, bold: true, color: C.background1, valign: "bottom", align: "left", margin: 0 }, text: "" } },
      { placeholder: { options: { name: "body", type: "body", x: 0.7, y: 4.35, w: 8.2, h: 1.2, fontSize: 18, color: C.background2, valign: "top", margin: 0 }, text: "" } },
    ],
  });
  pres.defineSlideMaster({
    title: "CONTENT",
    background: { color: H.lt1 },
    objects: [
      { placeholder: { options: { name: "title", type: "title", x: 0.7, y: 0.45, w: 11.9, h: 0.95, fontSize: 32, bold: true, color: C.text2, valign: "middle", align: "left", margin: 0 }, text: "" } },
      { text: { text: footer, options: { x: 0.7, y: 6.95, w: 6, h: 0.35, fontSize: 10, color: C.accent5, margin: 0, lang } } },
    ],
    slideNumber,
  });
  pres.defineSlideMaster({
    title: "CLOSING_DARK",
    background: { color: H.dk2 },
    objects: [
      { placeholder: { options: { name: "title", type: "title", x: 0.7, y: 0.6, w: 11.9, h: 1.0, fontSize: 34, bold: true, color: C.background1, valign: "middle", align: "left", margin: 0 }, text: "" } },
    ],
    slideNumber,
  });

  // ---------- helpers ----------
  // Motif: equalizer bars, coral (energetic) fading into teal (calm).
  function equalizer(slide, x, baseY, heights, barW = 0.22, gap = 0.12, name = "Equalizer") {
    heights.forEach((h, i) => {
      const color = i < heights.length / 2 ? C.accent1 : C.accent2;
      slide.addShape(pres.shapes.ROUNDED_RECTANGLE, {
        x: x + i * (barW + gap), y: baseY - h, w: barW, h, rectRadius: barW / 2,
        fill: { color }, line: { type: "none" }, objectName: `${name} ${i + 1}`,
      });
    });
  }
  async function iconCircle(slide, x, y, d, iconName, fill, name) {
    slide.addShape(pres.shapes.OVAL, { x, y, w: d, h: d, fill: { color: fill }, line: { type: "none" }, objectName: name + " circle" });
    const pad = d * 0.27;
    slide.addImage({ data: await icon(iconName), x: x + pad, y: y + pad, w: d - 2 * pad, h: d - 2 * pad, objectName: name + " icon", altText: name });
  }
  function card(slide, x, y, w, h, fill, name) {
    slide.addShape(pres.shapes.ROUNDED_RECTANGLE, {
      x, y, w, h, rectRadius: 0.12, fill: { color: fill }, line: { type: "none" }, objectName: name,
    });
  }
  // "＊" marks a term explained in the appendix; render it as a small superscript "*".
  // Lines are split here because pptxgenjs breaks after every piece of a split run.
  function toRuns(t) {
    const input = typeof t === "string" ? [{ text: t }] : t;
    if (!input.some((r) => r.text.includes("＊") || r.text.includes("\n"))) return t;
    const runs = [];
    input.forEach((r) => {
      const lines = r.text.split("\n");
      lines.forEach((line, li) => {
        const parts = line.split("＊");
        parts.forEach((part, pi) => {
          if (part) runs.push({ text: part, options: { ...(r.options || {}) } });
          if (pi < parts.length - 1) runs.push({ text: "*", options: { ...(r.options || {}), superscript: true } });
        });
        if (li < lines.length - 1 && runs.length) runs[runs.length - 1].options.breakLine = true;
      });
    });
    return runs;
  }
  const text = (slide, t, o) => slide.addText(toRuns(t), { isTextBox: true, margin: 0, valign: "top", color: C.text1, fontSize: 16, lang, ...o });
  const termNoteBox = (slide) =>
    text(slide, termNote, { x: 7.0, y: 6.95, w: 4.8, h: 0.35, fontSize: 10, color: C.accent5, align: "right" });

  async function finish(out) {
    await pres.writeFile({ fileName: out });
    await finishTheme(out, font);
    console.log("written", out);
  }

  return { pres, C, H, equalizer, iconCircle, card, text, termNote: termNoteBox, finish };
}

// pptxgenjs writes Office's stock palette and leaves the East Asian font slot empty.
// Write the deck's colors and name, and the CJK font (otherwise the viewer's locale
// default would be used). Folder entries are dropped: cloud co-editing rejects them.
async function finishTheme(file, font) {
  const slots = Object.keys(COLORS);
  const scheme = `<a:clrScheme name="${THEME_NAME}">`
    + slots.map((k) => `<a:${k}><a:srgbClr val="${COLORS[k]}"/></a:${k}>`).join("")
    + "</a:clrScheme>";
  const zip = await JSZip.loadAsync(fs.readFileSync(file));
  const out = new JSZip();
  for (const [name, entry] of Object.entries(zip.files)) {
    if (entry.dir) continue;
    if (name === "ppt/theme/theme1.xml") {
      const xml = (await entry.async("string"))
        .replace(/<a:clrScheme\b[\s\S]*?<\/a:clrScheme>/, () => scheme)
        .replace(/(<a:(?:theme|fontScheme)\b[^>]*?\bname=")[^"]*"/g, (_, head) => `${head}${THEME_NAME}"`)
        .replace(/<a:ea typeface=""\s*\/>/g, `<a:ea typeface="${font}"/>`);
      if (!xml.includes(scheme)) throw new Error("theme1.xml has no color scheme to replace");
      out.file(name, xml, { createFolders: false });
    } else {
      out.file(name, await entry.async("nodebuffer"), { createFolders: false });
    }
  }
  fs.writeFileSync(file, await out.generateAsync({ type: "nodebuffer", compression: "DEFLATE" }));
}

module.exports = { createDeck };
