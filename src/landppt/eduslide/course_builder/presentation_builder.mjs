import fs from "node:fs/promises";
import path from "node:path";
import { Presentation, PresentationFile } from "@oai/artifact-tool";

const W = 1280;
const H = 720;
const FONT = "Microsoft YaHei";
const COLORS = {
  canvas: "#F7F8FA",
  paper: "#FFFFFF",
  ink: "#151A23",
  navy: "#111827",
  navySoft: "#1F2937",
  muted: "#667085",
  rule: "#D7DCE3",
  blue: "#2F6BFF",
  bluePale: "#EAF0FF",
  teal: "#0F8B8D",
  tealPale: "#E7F4F2",
  coral: "#E65D45",
  coralPale: "#FFF0EB",
  gold: "#D39A24",
};
const ACCENTS = [COLORS.blue, COLORS.teal, COLORS.coral, COLORS.gold];

async function writeBlob(filePath, blob) {
  await fs.mkdir(path.dirname(filePath), { recursive: true });
  await fs.writeFile(filePath, new Uint8Array(await blob.arrayBuffer()));
}

function addText(slide, value, position, fontSize, options = {}) {
  const box = slide.shapes.add({
    geometry: "textbox",
    name: options.name,
    position,
    fill: "none",
    line: { style: "solid", fill: "none", width: 0 },
  });
  box.text = value;
  box.text.style = {
    typeface: options.typeface || FONT,
    fontSize,
    color: options.color || COLORS.ink,
    bold: options.bold || false,
    alignment: options.alignment || "left",
    verticalAlignment: options.verticalAlignment || "top",
    autoFit: options.autoFit || "shrinkText",
    wrap: "square",
    insets: options.insets || { top: 0, right: 0, bottom: 0, left: 0 },
  };
  return box;
}

function addRect(slide, position, fill, options = {}) {
  return slide.shapes.add({
    geometry: options.geometry || "rect",
    name: options.name,
    position,
    fill,
    line: options.line || { style: "solid", fill: "none", width: 0 },
  });
}

function normalize(value) {
  return String(value || "")
    .replace(/\[教材第\s*\d+\s*页\]/gi, " ")
    .replace(/\[教材图片:\s*[^\]]+\]/gi, " ")
    .replace(/\[IMAGE:[^\]]+\]/gi, " ")
    .replace(/\[[A-Za-z][A-Za-z\s._-]*\d{4}[A-Za-z\s._-]*\]/g, " ")
    .replace(/\s+/g, " ")
    .trim()
    .replace(/^[\s,，;；:：—-]+|[\s,，;；:：—-]+$/g, "");
}

function smartTrim(value, limit) {
  let text = normalize(value);
  if (text.length <= limit) return text.replace(/[，、；：。！？]+$/g, "");
  const head = text.slice(0, limit + 1);
  const stops = [...head.matchAll(/[，、；：。！？）)]/g)]
    .map((match) => match.index + 1)
    .filter((index) => index >= Math.max(8, Math.floor(limit * 0.55)));
  text = stops.length ? head.slice(0, stops.at(-1)) : head.slice(0, limit);
  text = text.replace(/[（(][^）)]*$/, "").replace(/[，、；：。！？（(\s]+$/g, "");
  text = text.replace(/\s+[A-Za-z][A-Za-z0-9/-]{0,3}$/g, "").trim();
  return text;
}

function displayTitle(item) {
  const raw = String(item.title || "").replace(/\[教材第\s*\d+\s*页\]/gi, "");
  const lines = raw.split(/\r?\n/).map(normalize).filter((line) => /[\u4e00-\u9fffA-Za-z]{4}/.test(line));
  const preferred = lines.find((line) => !/^(历史事件|资料|注释|图注|图\s*\d+|表\s*\d+|\d{4}\]?研发)/.test(line));
  let title = preferred || normalize(item.bullets?.[0]) || normalize(raw) || "本页核心概念";
  title = title
    .replace(/^(如前面讨论的那样|前面的讨论已经|我们再考虑|在前面的内容中|你也许现在要试着|你也许会发现|让我们(?:先)?|我们可以)[，,：:\s]*/, "")
    .replace(/^\d+(?:\.\d+)*[.、]?\s*/, "")
    .replace(/[（(][A-Za-z][^）)]*[）)]/g, "")
    .split(/[。！？；]/, 1)[0];
  return smartTrim(title, 26) || "本页核心概念";
}

function displayBullets(item, maximum = 4) {
  return (Array.isArray(item.bullets) ? item.bullets : [])
    .map((bullet) => smartTrim(bullet, 34))
    .filter(Boolean)
    .slice(0, maximum);
}

function lessonLabel(value) {
  const text = normalize(value).replace(/[（）]/g, " ").replace(/\s+/g, " ");
  return text || "课程讲义";
}

function chapterNumber(value) {
  const match = String(value || "").match(/第\s*(\d+)\s*章/);
  return match ? match[1].padStart(2, "0") : "01";
}

function titleSize(title, base = 52) {
  if (title.length > 24) return Math.max(46, base - 6);
  if (title.length > 18) return Math.max(48, base - 3);
  return base;
}

function addPageChrome(slide, lesson, page, count, dark = false) {
  const ink = dark ? "#D5DBE6" : COLORS.muted;
  addText(slide, lessonLabel(lesson.title), { left: 58, top: 28, width: 520, height: 28 }, 16, {
    color: ink,
    bold: true,
    name: "lesson-label",
  });
  addRect(slide, { left: 58, top: 64, width: 54, height: 4 }, page === 1 ? COLORS.coral : COLORS.blue);
  addText(slide, `${String(page).padStart(2, "0")} / ${String(count).padStart(2, "0")}`,
    { left: 1110, top: 658, width: 112, height: 24 }, 13, {
      color: ink,
      alignment: "right",
      name: "page-number",
    });
}

function addCover(presentation, lesson, item, page, count) {
  const slide = presentation.slides.add();
  slide.background.fill = COLORS.navy;
  const title = displayTitle(item);
  const bullets = displayBullets(item, 2);

  addText(slide, chapterNumber(lesson.title), { left: 894, top: 58, width: 316, height: 220 }, 184, {
    color: COLORS.navySoft,
    bold: true,
    alignment: "right",
    name: "cover-chapter-number",
  });
  addText(slide, "课程讲义", { left: 64, top: 58, width: 210, height: 34 }, 18, {
    color: "#B9C2D0",
    bold: true,
    name: "cover-kicker",
  });
  addRect(slide, { left: 64, top: 116, width: 76, height: 6 }, COLORS.coral);
  addText(slide, title, { left: 64, top: 214, width: 970, height: 196 }, titleSize(title, 72), {
    color: COLORS.paper,
    bold: true,
    verticalAlignment: "bottom",
    name: "cover-title",
  });
  if (bullets[0]) {
    addText(slide, smartTrim(bullets[0], 52), { left: 68, top: 452, width: 850, height: 72 }, 27, {
      color: "#C8D0DC",
      name: "cover-subtitle",
    });
  }
  addText(slide, lessonLabel(lesson.title), { left: 66, top: 600, width: 450, height: 34 }, 19, {
    color: "#98A4B5",
    bold: true,
    name: "cover-lesson",
  });
  addRect(slide, { left: 64, top: 654, width: 258, height: 8 }, COLORS.blue);
  addRect(slide, { left: 322, top: 654, width: 144, height: 8 }, COLORS.teal);
  addRect(slide, { left: 466, top: 654, width: 88, height: 8 }, COLORS.coral);
  addText(slide, `${String(page).padStart(2, "0")} / ${String(count).padStart(2, "0")}`,
    { left: 1110, top: 654, width: 112, height: 24 }, 13, {
      color: "#98A4B5",
      alignment: "right",
    });
}

async function addImage(slide, imagePath, position, alt) {
  const bytes = await fs.readFile(imagePath);
  const extension = path.extname(imagePath).toLowerCase();
  const contentType = extension === ".png" ? "image/png" : extension === ".webp" ? "image/webp" : "image/jpeg";
  slide.images.add({
    blob: bytes.buffer.slice(bytes.byteOffset, bytes.byteOffset + bytes.byteLength),
    contentType,
    alt,
    fit: "contain",
    position,
  });
}

async function addVisualSlide(presentation, lesson, item, imagePath, page, count) {
  const slide = presentation.slides.add();
  slide.background.fill = COLORS.canvas;
  addPageChrome(slide, lesson, page, count);
  const title = displayTitle(item);
  const bullets = displayBullets(item, 4);

  addText(slide, title, { left: 58, top: 98, width: 520, height: 118 }, titleSize(title), {
    bold: true,
    name: "visual-title",
  });
  bullets.forEach((bullet, index) => {
    const y = 258 + index * 78;
    addRect(slide, { left: 60, top: y + 3, width: 8, height: 38 }, ACCENTS[index % ACCENTS.length]);
    addText(slide, bullet, { left: 88, top: y - 2, width: 474, height: 54 }, 25, {
      bold: index === 0,
      name: `visual-bullet-${index + 1}`,
    });
  });

  addRect(slide, { left: 642, top: 92, width: 596, height: 536 }, COLORS.blue);
  addRect(slide, { left: 660, top: 110, width: 578, height: 518 }, COLORS.paper);
  try {
    await addImage(slide, imagePath, { left: 686, top: 136, width: 526, height: 440 }, title);
  } catch {
    addText(slide, "教材图示暂不可用", { left: 760, top: 330, width: 360, height: 46 }, 26, {
      color: COLORS.muted,
      alignment: "center",
    });
  }
  addText(slide, "教材图示", { left: 686, top: 588, width: 170, height: 24 }, 14, {
    color: COLORS.muted,
    bold: true,
    name: "visual-caption",
  });
}

function addConceptSlide(presentation, lesson, item, page, count) {
  const slide = presentation.slides.add();
  slide.background.fill = COLORS.canvas;
  addPageChrome(slide, lesson, page, count);
  const title = displayTitle(item);
  const bullets = displayBullets(item, 4);

  addRect(slide, { left: 58, top: 100, width: 470, height: 518 }, COLORS.navy);
  addText(slide, String(page).padStart(2, "0"), { left: 88, top: 132, width: 120, height: 80 }, 58, {
    color: COLORS.blue,
    bold: true,
    name: "concept-number",
  });
  addText(slide, title, { left: 88, top: 252, width: 382, height: 250 }, titleSize(title, 56), {
    color: COLORS.paper,
    bold: true,
    verticalAlignment: "center",
    name: "concept-title",
  });
  addRect(slide, { left: 88, top: 560, width: 118, height: 7 }, COLORS.coral);

  bullets.forEach((bullet, index) => {
    const y = 142 + index * 108;
    addText(slide, `0${index + 1}`, { left: 590, top: y, width: 70, height: 40 }, 22, {
      color: ACCENTS[index % ACCENTS.length],
      bold: true,
    });
    addText(slide, bullet, { left: 680, top: y - 2, width: 492, height: 64 }, 28, {
      bold: index === 0,
      name: `concept-bullet-${index + 1}`,
    });
    if (index < bullets.length - 1) {
      addRect(slide, { left: 590, top: y + 76, width: 582, height: 1 }, COLORS.rule);
    }
  });
}

function addCompareSlide(presentation, lesson, item, page, count) {
  const slide = presentation.slides.add();
  slide.background.fill = COLORS.paper;
  addPageChrome(slide, lesson, page, count);
  const title = displayTitle(item);
  const bullets = displayBullets(item, 4);
  addText(slide, title, { left: 58, top: 98, width: 1100, height: 92 }, titleSize(title), {
    bold: true,
    name: "compare-title",
  });

  if (bullets.length <= 3) {
    const count = Math.max(1, bullets.length);
    const columnWidth = 1164 / count;
    bullets.forEach((bullet, index) => {
      const left = 58 + index * columnWidth;
      if (index > 0) {
        addRect(slide, { left, top: 244, width: 1, height: 334 }, COLORS.rule);
      }
      addText(slide, `0${index + 1}`, { left: left + 30, top: 262, width: 96, height: 66 }, 44, {
        color: ACCENTS[index % ACCENTS.length],
        bold: true,
      });
      addRect(slide, { left: left + 30, top: 346, width: Math.min(116, columnWidth - 60), height: 6 },
        ACCENTS[index % ACCENTS.length]);
      addText(slide, bullet, {
        left: left + 30,
        top: 386,
        width: columnWidth - 60,
        height: 146,
      }, 32, {
        bold: index === 0,
        verticalAlignment: "center",
        name: `compare-item-${index + 1}`,
      });
    });
    return;
  }

  addRect(slide, { left: 640, top: 232, width: 1, height: 352 }, COLORS.rule);
  addRect(slide, { left: 58, top: 407, width: 1164, height: 1 }, COLORS.rule);
  const positions = [
    { left: 58, top: 236 }, { left: 680, top: 236 },
    { left: 58, top: 432 }, { left: 680, top: 432 },
  ];
  bullets.forEach((bullet, index) => {
    const position = positions[index];
    addText(slide, `0${index + 1}`, { left: position.left, top: position.top, width: 76, height: 48 }, 28, {
      color: ACCENTS[index % ACCENTS.length],
      bold: true,
    });
    addText(slide, bullet, { left: position.left + 92, top: position.top, width: 446, height: 116 }, 28, {
      bold: index === 0,
      verticalAlignment: "center",
      name: `compare-item-${index + 1}`,
    });
  });
}

function addStepsSlide(presentation, lesson, item, page, count) {
  const slide = presentation.slides.add();
  slide.background.fill = COLORS.canvas;
  addPageChrome(slide, lesson, page, count);
  const title = displayTitle(item);
  const bullets = displayBullets(item, 4);
  addText(slide, title, { left: 58, top: 98, width: 1100, height: 92 }, titleSize(title), {
    bold: true,
    name: "steps-title",
  });
  const usable = bullets.length || 1;
  const gap = 1080 / usable;
  const centers = bullets.map((_, index) => 100 + gap / 2 + index * gap);
  if (centers.length > 1) {
    addRect(slide, { left: centers[0], top: 321, width: centers.at(-1) - centers[0], height: 3 }, COLORS.rule);
  }
  bullets.forEach((bullet, index) => {
    const center = centers[index];
    addRect(slide, { left: center - 27, top: 296, width: 54, height: 54 }, ACCENTS[index % ACCENTS.length], {
      geometry: "ellipse",
    });
    addText(slide, String(index + 1), { left: center - 22, top: 306, width: 44, height: 32 }, 22, {
      color: COLORS.paper,
      bold: true,
      alignment: "center",
      name: `step-number-${index + 1}`,
    });
    addText(slide, bullet, { left: center - gap * 0.39, top: 382, width: gap * 0.78, height: 142 }, 27, {
      bold: index === 0,
      alignment: "center",
      name: `step-${index + 1}`,
    });
  });
}

function addExampleSlide(presentation, lesson, item, page, count) {
  const slide = presentation.slides.add();
  slide.background.fill = COLORS.coralPale;
  addPageChrome(slide, lesson, page, count);
  const title = displayTitle(item);
  const bullets = displayBullets(item, 3);
  addText(slide, "“", { left: 58, top: 104, width: 120, height: 116 }, 112, {
    color: COLORS.coral,
    bold: true,
    name: "example-quote-mark",
  });
  addText(slide, title, { left: 162, top: 152, width: 1010, height: 150 }, titleSize(title, 58), {
    bold: true,
    verticalAlignment: "center",
    name: "example-title",
  });
  addRect(slide, { left: 164, top: 338, width: 1008, height: 2 }, "#F0C7BD");
  bullets.forEach((bullet, index) => {
    const x = 164 + index * 338;
    addText(slide, `0${index + 1}`, { left: x, top: 390, width: 70, height: 40 }, 22, {
      color: ACCENTS[(index + 2) % ACCENTS.length],
      bold: true,
    });
    addText(slide, bullet, { left: x, top: 446, width: 286, height: 116 }, 27, {
      bold: index === 0,
      name: `example-point-${index + 1}`,
    });
  });
}

function addFocusSlide(presentation, lesson, item, page, count) {
  const slide = presentation.slides.add();
  slide.background.fill = COLORS.navy;
  addPageChrome(slide, lesson, page, count, true);
  const title = displayTitle(item);
  const bullets = displayBullets(item, 2);
  addRect(slide, { left: 70, top: 174, width: 10, height: 328 }, COLORS.coral);
  addText(slide, title, { left: 118, top: 166, width: 1030, height: 260 }, titleSize(title, 66), {
    color: COLORS.paper,
    bold: true,
    verticalAlignment: "center",
    name: "focus-title",
  });
  if (bullets[0]) {
    addText(slide, bullets[0], { left: 122, top: 486, width: 840, height: 72 }, 28, {
      color: "#C8D0DC",
      name: "focus-support",
    });
  }
  addRect(slide, { left: 1036, top: 516, width: 146, height: 10 }, COLORS.blue);
  addRect(slide, { left: 1078, top: 548, width: 104, height: 10 }, COLORS.teal);
}

function addSummarySlide(presentation, lesson, item, page, count) {
  const slide = presentation.slides.add();
  slide.background.fill = COLORS.canvas;
  addPageChrome(slide, lesson, page, count);
  const bullets = displayBullets(item, 4);
  addRect(slide, { left: 58, top: 100, width: 386, height: 518 }, COLORS.blue);
  addText(slide, "本节\n带走", { left: 94, top: 162, width: 286, height: 210 }, 68, {
    color: COLORS.paper,
    bold: true,
    verticalAlignment: "center",
    name: "summary-heading",
  });
  addRect(slide, { left: 96, top: 424, width: 122, height: 7 }, COLORS.coral);
  addText(slide, displayTitle(item), { left: 96, top: 470, width: 290, height: 76 }, 24, {
    color: "#DDE6FF",
    bold: true,
    name: "summary-subtitle",
  });
  bullets.forEach((bullet, index) => {
    const y = 136 + index * 98;
    addText(slide, String(index + 1).padStart(2, "0"), { left: 516, top: y, width: 62, height: 40 }, 22, {
      color: ACCENTS[index % ACCENTS.length],
      bold: true,
    });
    addText(slide, bullet, { left: 602, top: y - 2, width: 562, height: 60 }, 29, {
      bold: index === 0,
      name: `summary-point-${index + 1}`,
    });
    if (index < bullets.length - 1) {
      addRect(slide, { left: 516, top: y + 70, width: 648, height: 1 }, COLORS.rule);
    }
  });
  addText(slide, "现在，试着用一分钟复述这张知识地图。", { left: 516, top: 570, width: 620, height: 36 }, 19, {
    color: COLORS.muted,
    name: "summary-prompt",
  });
}

function resolvedLayout(item, index, count, hasImage) {
  if (index === 0) return "cover";
  if (index === count - 1) return "summary";
  if (hasImage) return "visual";
  const requested = String(item.layout || "").toLowerCase();
  if (["concept", "steps", "compare", "example", "focus"].includes(requested)) return requested;
  const bullets = displayBullets(item, 4);
  if (bullets.length >= 4) return "compare";
  if (bullets.length === 3) return "steps";
  if (bullets.length <= 1) return "focus";
  return "concept";
}

async function main() {
  const inputPath = process.argv[2];
  const outputPath = process.argv[3];
  const previewDir = process.argv[4];
  if (!inputPath || !outputPath || !previewDir) {
    throw new Error("Usage: presentation_builder.mjs <lesson.json> <output.pptx> <preview-dir>");
  }
  const config = JSON.parse(await fs.readFile(inputPath, "utf8"));
  const lesson = config.lesson;
  const presentation = Presentation.create({ slideSize: { width: W, height: H } });

  for (let index = 0; index < lesson.slides.length; index += 1) {
    const item = lesson.slides[index];
    const page = index + 1;
    const count = lesson.slides.length;
    const imagePath = item.image ? path.resolve(config.imagesRoot, item.image) : null;
    const layout = resolvedLayout(item, index, count, Boolean(imagePath));
    if (layout === "cover") addCover(presentation, lesson, item, page, count);
    else if (layout === "visual") await addVisualSlide(presentation, lesson, item, imagePath, page, count);
    else if (layout === "compare") addCompareSlide(presentation, lesson, item, page, count);
    else if (layout === "steps") addStepsSlide(presentation, lesson, item, page, count);
    else if (layout === "example") addExampleSlide(presentation, lesson, item, page, count);
    else if (layout === "focus") addFocusSlide(presentation, lesson, item, page, count);
    else if (layout === "summary") addSummarySlide(presentation, lesson, item, page, count);
    else addConceptSlide(presentation, lesson, item, page, count);
  }

  await fs.mkdir(previewDir, { recursive: true });
  for (const [index, slide] of presentation.slides.items.entries()) {
    const stem = `slide-${String(index + 1).padStart(2, "0")}`;
    await writeBlob(path.join(previewDir, `${stem}.png`),
      await presentation.export({ slide, format: "png", scale: 1 }));
    await fs.writeFile(path.join(previewDir, `${stem}.layout.json`),
      await (await slide.export({ format: "layout" })).text());
  }
  await writeBlob(path.join(previewDir, "montage.webp"),
    await presentation.export({ format: "webp", montage: true, scale: 1 }));
  const pptx = await PresentationFile.exportPptx(presentation);
  await pptx.save(outputPath);
}

main().catch((error) => {
  console.error(error);
  process.exitCode = 1;
});
