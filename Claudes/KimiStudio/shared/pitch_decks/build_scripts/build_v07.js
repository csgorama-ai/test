/**
 * PlacementHub Pitch Deck v07
 * Content revised by Kimi (NVIDIA) from v04 + facts:
 *   KimiStudio\revise_pitch.py --base data\pitch_v04.json  ->  data\pitch_v05_kimi.json  ->  (small edits) data\pitch_v06_final.json
 * Colour theme taken from the PlacementHub logo (deep blue -> indigo -> violet, ink text); the logo is on the title,
 * the closing and the footer of every slide. Adds the "roadmap" and "table" slide types (templates show [ ] blanks).
 *
 *   node build_v06.js [path\to\pitch.json] [version, default v05]
 * Never overwrites an existing deck: writes v05, or v05b, v05c ... if v05 exists.
 */
const pptxgen = require("pptxgenjs");
const fs = require("fs");
const path = require("path");

const VER = process.argv[3] || "v06";
const SPEC = process.argv[2] || "C:\\Users\\sandeep\\Downloads\\Claudes\\KimiStudio\\data\\pitch_v06_final.json";
const FACTS = "C:\\Users\\sandeep\\Downloads\\Claudes\\KimiStudio\\data\\facts_pitch_placementhub_v06.json";
const ASSETS = path.join(__dirname, "..", "building_blocks", "_assets");
const LOGO = path.join(ASSETS, "logo_full.png"), LOGO_R = 1634 / 412;   // cropped from Logo\placementlogo.png
const BAND = path.join(ASSETS, "grad_band.png");                        // logo gradient: 002FA8 -> 4C23F0 -> 7220FC
const spec = JSON.parse(fs.readFileSync(SPEC, "utf8"));
const facts = JSON.parse(fs.readFileSync(FACTS, "utf8"));

// colours sampled from the logo
const C = { white: "FFFFFF", ink: "0B0B2E", navy: "1A1460", deep: "002FA8", blue: "4C23F0", violet: "7220FC",
  blueSoft: "EFEBFE", card: "F5F3FF", gray: "6B7280", grayLight: "9CA3AF", body: "374151", soft: "CFC8FA", line: "E5E7EB", tint: "A99BFA" };
const F = "Calibri";
const W = 10, H = 5.625, M = 0.55;
const BLANK = /^\s*(\[\s*\]|tbd)\s*$/i;

const pres = new pptxgen();
pres.defineLayout({ name: "PH16x9", width: W, height: H });
pres.layout = "PH16x9";
pres.author = "Sandeep Jain";
pres.company = "PlacementHub";
pres.title = `PlacementHub Pitch Deck ${VER}`;
pres.subject = "Pre-seed investor deck (content revised with Kimi)";

/* ---------- text fitting: shrink the font until the text fits its box (estimate, Calibri) ---------- */
function fitSize(text, w, h, max, min = 9) {
  for (let size = max; size >= min; size -= 0.5) {
    const cw = size * 0.0072, lh = size * 1.22 / 72;
    let lines = 1, cur = 0;
    for (const para of String(text || "").split("\n")) {
      if (cur) { lines++; cur = 0; }
      for (const wd of para.split(/\s+/)) {
        const len = (wd.length + 1) * cw;
        if (cur + len > w - 0.05 && cur > 0) { lines++; cur = len; } else cur += len;
      }
    }
    if (lines * lh <= h) return size;
  }
  return min;
}
function T(s, text, o) {
  const size = fitSize(text, o.w, o.h, o.size || 13, o.min || 9);
  s.addText(String(text || ""), Object.assign({ fontFace: F, color: C.body, margin: 0, valign: "top" }, o, { fontSize: size }));
}

/* ---------- shared chrome ---------- */
let page = 0, curTemplate = false;
const total = spec.slides.length;
function base(s, eyebrow, title) {
  page++;
  s.background = { color: C.white };
  if (eyebrow) s.addText(String(eyebrow).toUpperCase(), { x: M, y: 0.28, w: 6, h: 0.28, fontFace: F, fontSize: 11, bold: true, color: C.blue, charSpacing: 2, margin: 0 });
  if (title) {
    T(s, title, { x: M, y: 0.55, w: 8.4, h: 0.5, size: 26, min: 18, bold: true, color: C.ink });
    s.addImage({ path: BAND, x: M, y: 1.1, w: 0.7, h: 0.055 });
  }
  if (curTemplate) { s.addShape(pres.shapes.ROUNDED_RECTANGLE, { x: 7.1, y: 0.27, w: 1.35, h: 0.28, fill: { color: "FFF4CC" }, line: { color: "E0A800", width: 1, dashType: "dash" }, rectRadius: 0.05 });
    s.addText("TEMPLATE", { x: 7.1, y: 0.27, w: 1.35, h: 0.28, fontFace: F, fontSize: 10, bold: true, color: "8A6100", align: "center", valign: "middle", margin: 0 }); }
  s.addText(`${page} / ${total}`, { x: 8.6, y: 0.28, w: 0.9, h: 0.28, fontFace: F, fontSize: 10, color: C.grayLight, align: "right", margin: 0 });
  s.addShape(pres.shapes.LINE, { x: M, y: 5.25, w: W - 2 * M, h: 0, line: { color: C.line, width: 0.75 } });
  s.addImage({ path: LOGO, x: M, y: 5.31, w: 0.2 * LOGO_R, h: 0.2 });
  s.addText("Pre-seed  ·  Confidential", { x: M + 0.2 * LOGO_R + 0.12, y: 5.3, w: 3, h: 0.22, fontFace: F, fontSize: 8.5, color: C.grayLight, margin: 0 });
  s.addText("placementhub.online", { x: W - M - 3, y: 5.3, w: 3, h: 0.22, fontFace: F, fontSize: 8.5, color: C.grayLight, align: "right", margin: 0,
    hyperlink: { url: "https://placementhub.online" } });
}
function takeaway(s, text, y = 4.72) {
  if (!text) return;
  s.addShape(pres.shapes.RECTANGLE, { x: M, y, w: 0.06, h: 0.38, fill: { color: C.violet }, line: { color: C.violet } });
  T(s, text, { x: M + 0.18, y: y - 0.01, w: W - 2 * M - 0.2, h: 0.42, size: 12.5, min: 10, bold: true, color: C.ink, valign: "middle" });
}
const circle = (s, x, y, d, fill, label, size = 14, color = C.white) => {
  s.addShape(pres.shapes.OVAL, { x, y, w: d, h: d, fill: { color: fill }, line: { color: fill } });
  s.addText(String(label), { x, y, w: d, h: d, fontFace: F, fontSize: size, bold: true, color, align: "center", valign: "middle", margin: 0 });
};
const card = (s, x, y, w, h, fill = C.card) => s.addShape(pres.shapes.ROUNDED_RECTANGLE, { x, y, w, h, fill: { color: fill }, line: { color: fill }, rectRadius: 0.08 });
// a value cell: blanks ([ ]) are drawn as a dashed box so they are easy to spot and fill in later
function cell(s, v, x, y, w, h, o = {}) {
  if (BLANK.test(String(v))) {
    const bw = Math.min(w - 0.1, o.blankW || 1.0), bh = Math.min(h - 0.08, 0.3);
    s.addShape(pres.shapes.ROUNDED_RECTANGLE, { x: x + (o.align === "left" ? 0 : (w - bw) / 2), y: y + (h - bh) / 2, w: bw, h: bh,
      fill: { color: C.blueSoft }, line: { color: C.tint, width: 1, dashType: "dash" }, rectRadius: 0.05 });
  } else T(s, v, { x, y, w, h, size: o.size || 13, bold: true, color: o.color || C.ink, align: o.align || "center", valign: "middle" });
}

/* ---------- slide types ---------- */
const R = {};

R.title = d => {
  const s = pres.addSlide(); page++;
  s.background = { color: C.white };
  s.addImage({ path: BAND, x: 0, y: 4.85, w: W, h: 0.775 });
  const lw = 3.4; s.addImage({ path: LOGO, x: (W - lw) / 2, y: 0.45, w: lw, h: lw / LOGO_R });
  T(s, d.title, { x: M, y: 1.55, w: W - 2 * M, h: 1.25, size: 30, min: 22, bold: true, color: C.ink, align: "center", valign: "middle" });
  T(s, d.subtitle, { x: 1.0, y: 2.9, w: 8.0, h: 0.75, size: 15, min: 11, color: C.gray, align: "center" });
  s.addImage({ path: BAND, x: 4.55, y: 3.75, w: 0.9, h: 0.045 });
  T(s, d.line || `${facts.founder.split(",")[0]}  ·  ${facts.round} round  ·  ${facts.country}  ·  ${facts.deck_date}`, { x: M, y: 3.95, w: W - 2 * M, h: 0.3, size: 13, color: C.grayLight, align: "center" });
  s.addText("Confidential — for discussion purposes only", { x: M, y: 5.1, w: W - 2 * M, h: 0.3, fontFace: F, fontSize: 11, color: C.white, align: "center", margin: 0 });
};

R.summary = d => {
  const s = pres.addSlide(); base(s, d.eyebrow || "At a glance", d.title);
  const pts = (d.points || []).slice(0, 5), rowH = 3.55 / pts.length;
  pts.forEach((p, i) => {
    const y = 1.4 + i * rowH;
    card(s, M, y, W - 2 * M, rowH - 0.1, C.card);
    T(s, p.label, { x: M + 0.2, y: y + 0.05, w: 1.9, h: rowH - 0.2, size: 13, bold: true, color: C.blue, valign: "middle" });
    T(s, p.text, { x: M + 2.2, y: y + 0.05, w: W - 2 * M - 2.4, h: rowH - 0.2, size: 13, color: C.body, valign: "middle" });
  });
};

R.cards = d => {
  const s = pres.addSlide(); base(s, d.eyebrow, d.title);
  let y = 1.35;
  if (d.lead) { T(s, d.lead, { x: M, y, w: W - 2 * M, h: 0.4, size: 13, color: C.gray, italic: true }); y += 0.5; }
  const items = (d.items || []).slice(0, 3), h = (4.55 - y) / items.length;
  items.forEach((it, i) => {
    const yy = y + i * h;
    card(s, M, yy, W - 2 * M, h - 0.12);
    circle(s, M + 0.25, yy + (h - 0.12) / 2 - 0.24, 0.48, C.blue, i + 1, 15);
    T(s, it.title, { x: M + 1.0, y: yy + 0.07, w: W - 2 * M - 1.2, h: 0.3, size: 15, bold: true, color: C.ink });
    T(s, it.text, { x: M + 1.0, y: yy + 0.38, w: W - 2 * M - 1.2, h: h - 0.46, size: 12.5, min: 11, color: C.body });
  });
  takeaway(s, d.takeaway);
};

R.statement = d => {
  const s = pres.addSlide(); base(s, d.eyebrow, d.title);
  card(s, M, 1.4, W - 2 * M, 1.6, C.navy);
  T(s, d.statement, { x: M + 0.35, y: 1.55, w: W - 2 * M - 0.7, h: 0.75, size: 17, min: 12, bold: true, color: C.white });
  T(s, d.support, { x: M + 0.35, y: 2.33, w: W - 2 * M - 0.7, h: 0.55, size: 12.5, color: C.soft });
  (d.columns || []).slice(0, 3).forEach((c, i) => {
    const x = M + i * 3.0;
    s.addShape(pres.shapes.RECTANGLE, { x, y: 3.3, w: 0.45, h: 0.045, fill: { color: C.violet }, line: { color: C.violet } });
    T(s, c.title, { x, y: 3.45, w: 2.8, h: 0.32, size: 15, bold: true, color: C.ink });
    T(s, c.text, { x, y: 3.82, w: 2.8, h: 1.25, size: 12.5, color: C.body });
  });
};

R.compare = d => {
  const s = pres.addSlide(); base(s, d.eyebrow, d.title);
  const col = (side, x, head, mark, markColor) => {
    T(s, side.title, { x, y: 1.4, w: 3.9, h: 0.4, size: 17, bold: true, color: head });
    (side.points || []).slice(0, 4).forEach((p, i) => {
      const y = 1.95 + i * 0.66;
      circle(s, x, y + 0.04, 0.3, markColor, mark, 11);
      T(s, p, { x: x + 0.45, y, w: 3.45, h: 0.58, size: 13, color: C.body, valign: "middle" });
    });
  };
  col(d.left, M, C.grayLight, "✕", C.grayLight);
  circle(s, 4.65, 2.75, 0.7, C.violet, "vs", 16);
  col(d.right, 5.55, C.blue, "✓", C.blue);
  takeaway(s, d.takeaway);
};

R.lists = d => {
  const s = pres.addSlide(); base(s, d.eyebrow, d.title);
  let y = 1.35;
  if (d.lead) { T(s, d.lead, { x: M, y, w: W - 2 * M, h: 0.4, size: 13, color: C.gray, italic: true }); y += 0.55; }
  (d.cols || []).slice(0, 4).forEach((c, i) => {
    const x = M + i * 2.25, w = 2.1;
    card(s, x, y, w, 4.95 - y);
    s.addImage({ path: BAND, x: x + 0.2, y: y + 0.22, w: 0.4, h: 0.045 });
    T(s, c.title, { x: x + 0.2, y: y + 0.35, w: w - 0.35, h: 0.4, size: 14.5, bold: true, color: C.ink });
    (c.items || []).slice(0, 4).forEach((it, j) => {
      T(s, it, { x: x + 0.2, y: y + 0.82 + j * 0.53, w: w - 0.35, h: 0.5, size: 12, min: 10, color: C.body, bullet: true });
    });
  });
};

R.screens = d => {
  const s = pres.addSlide(); base(s, d.eyebrow, d.title);
  // image4 = dashboard, image2 = placement workflow, image5 = employer portal, image3 = alumni engagement (as in v02)
  const imgs = ["image4.png", "image2.png", "image5.png", "image3.png"], caps = d.captions || [];
  imgs.forEach((img, i) => {
    const x = M - 0.15 + (i % 2) * 4.6, y = 1.35 + Math.floor(i / 2) * 1.68;
    card(s, x, y, 4.45, 1.58);
    s.addImage({ path: path.join(ASSETS, img), x: x + 0.08, y: y + 0.07, w: 4.29, h: 1.17, sizing: { type: "cover", w: 4.29, h: 1.17 } });
    T(s, caps[i] || "", { x: x + 0.15, y: y + 1.27, w: 4.15, h: 0.26, size: 11.5, bold: true, color: C.ink });
  });
  takeaway(s, d.takeaway, 4.75);
};

R.stats = d => {
  const s = pres.addSlide(); base(s, d.eyebrow, d.title);
  (d.stats || []).slice(0, 4).forEach((st, i) => {
    const x = M + i * 2.25, w = 2.1;
    card(s, x, 1.45, w, 2.95);
    T(s, st.value, { x: x + 0.1, y: 1.7, w: w - 0.2, h: 0.7, size: 26, min: 16, bold: true, color: C.blue, align: "center", valign: "middle" });
    T(s, st.label, { x: x + 0.1, y: 2.45, w: w - 0.2, h: 0.4, size: 14, bold: true, color: C.ink, align: "center" });
    T(s, st.text, { x: x + 0.15, y: 2.9, w: w - 0.3, h: 1.35, size: 12, color: C.gray, align: "center" });
  });
  takeaway(s, d.takeaway);
};

R.funnel = d => {
  const s = pres.addSlide(); base(s, d.eyebrow, d.title);
  T(s, d.lead, { x: M, y: 1.3, w: W - 2 * M, h: 0.55, size: 13, color: C.gray, italic: true });
  const steps = (d.steps || []).slice(0, 5), n = steps.length, gap = 0.08, w = (W - 2 * M - gap * (n - 1)) / n;
  const fills = [C.deep, "2A28D0", C.blue, "5F22F6", C.violet];
  steps.forEach((st, i) => {
    const x = M + i * (w + gap);
    s.addShape(i ? pres.shapes.CHEVRON : pres.shapes.PENTAGON, { x, y: 2.0, w: w + 0.12, h: 0.7, fill: { color: fills[i % 5] }, line: { color: C.white, width: 1 } });
    T(s, st.title, { x: x + 0.3, y: 2.0, w: w - 0.42, h: 0.7, size: 12, min: 9.5, bold: true, color: C.white, align: "center", valign: "middle" });
    circle(s, x + w / 2 - 0.16, 2.88, 0.32, fills[i % 5], i + 1, 11);
    T(s, st.text, { x: x + 0.05, y: 3.3, w: w - 0.1, h: 1.3, size: 12, color: C.body, align: "center" });
  });
  takeaway(s, d.takeaway);
};

R.numbered = d => {
  const s = pres.addSlide(); base(s, d.eyebrow, d.title);
  let y = 1.35;
  if (d.lead) { T(s, d.lead, { x: M, y, w: W - 2 * M, h: 0.4, size: 13, color: C.gray, italic: true }); y += 0.5; }
  const items = (d.items || []).slice(0, 5), h = Math.min(0.85, (4.6 - y) / items.length);
  items.forEach((it, i) => {
    const yy = y + i * h;
    circle(s, M, yy + 0.06, 0.44, C.blue, i + 1, 14);
    T(s, it.title, { x: M + 0.7, y: yy, w: W - 2 * M - 0.8, h: 0.32, size: 15, bold: true, color: C.ink });
    T(s, it.text, { x: M + 0.7, y: yy + 0.32, w: W - 2 * M - 0.8, h: h - 0.36, size: 12.5, color: C.body });
  });
  takeaway(s, d.takeaway);
};

R.checklist = d => {
  const s = pres.addSlide(); base(s, d.eyebrow, d.title);
  const done = (d.done || []).slice(0, 6), next = (d.next || []).slice(0, 3);
  T(s, "Done", { x: M, y: 1.32, w: 4, h: 0.3, size: 12, bold: true, color: C.blue });
  const rh = Math.min(0.46, 2.15 / Math.max(done.length, 1)), nh = Math.min(0.4, (4.9 - (1.95 + done.length * rh)) / Math.max(next.length, 1));
  done.forEach((t, i) => { const y = 1.62 + i * rh; circle(s, M, y + (rh - 0.28) / 2, 0.28, C.blue, "✓", 10); T(s, t, { x: M + 0.45, y, w: W - 2 * M - 0.5, h: rh, size: 12.5, min: 10, color: C.ink, valign: "middle" }); });
  const y0 = 1.66 + done.length * rh;
  T(s, "Next", { x: M, y: y0, w: 4, h: 0.3, size: 12, bold: true, color: C.violet });
  next.forEach((t, i) => { const y = y0 + 0.3 + i * nh; circle(s, M, y + (nh - 0.28) / 2, 0.28, C.violet, "→", 10); T(s, t, { x: M + 0.45, y, w: W - 2 * M - 0.5, h: nh, size: 12.5, min: 10, color: C.ink, valign: "middle" }); });
};

R.milestones = d => {
  const s = pres.addSlide(); base(s, d.eyebrow, d.title);
  T(s, d.lead, { x: M, y: 1.32, w: W - 2 * M, h: 0.35, size: 13, color: C.gray, italic: true });
  (d.items || []).slice(0, 3).forEach((m, i) => {
    const x = M + i * 3.0, hl = i === 1;
    card(s, x, 1.85, 2.85, 2.65, hl ? C.navy : C.card);
    T(s, m.value, { x: x + 0.15, y: 2.05, w: 2.55, h: 0.7, size: 34, min: 20, bold: true, color: hl ? C.tint : C.blue, align: "center", valign: "middle" });
    T(s, m.label, { x: x + 0.15, y: 2.8, w: 2.55, h: 0.4, size: 17, bold: true, color: hl ? C.white : C.ink, align: "center" });
    T(s, m.text, { x: x + 0.25, y: 3.25, w: 2.35, h: 1.1, size: 12.5, color: hl ? C.soft : C.body, align: "center" });
  });
  takeaway(s, d.takeaway);
};

R.process = d => {
  const s = pres.addSlide(); base(s, d.eyebrow, d.title);
  const steps = (d.steps || []).slice(0, 5), n = steps.length, w = (W - 2 * M - 0.12 * (n - 1)) / n;
  steps.forEach((st, i) => {
    const x = M + i * (w + 0.12);
    card(s, x, 1.55, w, 0.7, i === 2 ? C.blue : C.card);
    T(s, st.title, { x, y: 1.55, w, h: 0.7, size: 14, bold: true, color: i === 2 ? C.white : C.ink, align: "center", valign: "middle" });
    T(s, st.text, { x: x + 0.05, y: 2.4, w: w - 0.1, h: 1.5, size: 12, color: C.body, align: "center" });
  });
  if (d.note) { card(s, M, 4.05, W - 2 * M, 0.95, C.blueSoft); T(s, d.note, { x: M + 0.25, y: 4.12, w: W - 2 * M - 0.5, h: 0.8, size: 12.5, color: C.ink, valign: "middle" }); }
};

R.roadmap = d => {
  const s = pres.addSlide(); base(s, d.eyebrow || "Roadmap", d.title);
  const ph = (d.phases || []).slice(0, 5), n = ph.length, gap = 0.12, w = (W - 2 * M - gap * (n - 1)) / n;
  s.addImage({ path: BAND, x: M + w / 2, y: 1.71, w: (n - 1) * (w + gap), h: 0.05 });   // timeline
  ph.forEach((p, i) => {
    const x = M + i * (w + gap), done = i === 0;
    circle(s, x + w / 2 - 0.17, 1.565, 0.34, done ? C.deep : C.blue, done ? "✓" : i + 1, 11);
    T(s, p.when, { x, y: 2.0, w, h: 0.34, size: 13.5, min: 10, bold: true, color: done ? C.deep : C.ink, align: "center", valign: "middle" });
    card(s, x, 2.42, w, 2.15, done ? C.blueSoft : C.card);
  });
  // one font size for every phase, so the columns read evenly
  const size = Math.min(...ph.map(p => fitSize((p.items || []).slice(0, 3).join("\n"), w - 0.4, 1.75, 12, 9.5)));
  ph.forEach((p, i) => {
    const x = M + i * (w + gap);
    s.addText((p.items || []).slice(0, 3).map(it => ({ text: it, options: { bullet: { indent: 11 }, paraSpaceAfter: 6 } })),
      { x: x + 0.1, y: 2.55, w: w - 0.18, h: 1.9, fontFace: F, fontSize: size, color: C.body, valign: "top", margin: 0 });
  });
  takeaway(s, d.takeaway);
};

R.table = d => {
  const s = pres.addSlide(); base(s, d.eyebrow, d.title);
  let y = 1.33;
  if (d.lead) { T(s, d.lead, { x: M, y, w: W - 2 * M, h: 0.38, size: 13, color: C.gray, italic: true }); y += 0.48; }
  const cols = d.columns || [], rows = (d.rows || []).slice(0, 7), bottom = d.note ? 4.12 : 4.55;
  if (cols.length <= 2) {
    // metric tiles (e.g. unit economics): 3 per row
    const per = rows.length > 4 ? 3 : 2, nr = Math.ceil(rows.length / per), tw = (W - 2 * M - 0.15 * (per - 1)) / per, th = (bottom - y - 0.12 * (nr - 1)) / nr;
    const ls = Math.min(...rows.map(r => fitSize(r.label, tw - 0.3, 0.34, 13.5, 10)));
    rows.forEach((r, i) => {
      const x = M + (i % per) * (tw + 0.15), yy = y + Math.floor(i / per) * (th + 0.12);
      card(s, x, yy, tw, th);
      s.addText(String(r.label), { x: x + 0.2, y: yy + 0.1, w: tw - 0.3, h: 0.34, fontFace: F, fontSize: ls, bold: true, color: C.blue, margin: 0, valign: "top" });
      cell(s, (r.cells || [])[0], x + 0.2, yy + 0.45, tw - 0.4, th - 0.55, { align: "left", blankW: 1.3, size: 20, color: C.ink });
    });
  } else {
    const lw = cols.length >= 5 ? 2.9 : 3.6, vw = (W - 2 * M - lw) / (cols.length - 1), hh = 0.38;
    const rh = Math.min(0.5, (bottom - y - hh) / rows.length);
    card(s, M, y, W - 2 * M, hh, C.navy);
    cols.forEach((c, j) => T(s, c, { x: j ? M + lw + (j - 1) * vw : M + 0.2, y, w: j ? vw : lw - 0.2, h: hh, size: 12, bold: true, color: C.white, align: j ? "center" : "left", valign: "middle" }));
    rows.forEach((r, i) => {
      const yy = y + hh + i * rh;
      if (i % 2) s.addShape(pres.shapes.RECTANGLE, { x: M, y: yy, w: W - 2 * M, h: rh, fill: { color: C.card }, line: { color: C.card } });
      T(s, r.label, { x: M + 0.2, y: yy, w: lw - 0.3, h: rh, size: 12.5, min: 10, bold: true, color: C.ink, valign: "middle" });
      (r.cells || []).slice(0, cols.length - 1).forEach((v, j) => cell(s, v, M + lw + j * vw, yy, vw, rh, { size: 13, color: C.blue, blankW: Math.min(1.0, vw - 0.3) }));
    });
    s.addShape(pres.shapes.LINE, { x: M, y: y + hh + rows.length * rh, w: W - 2 * M, h: 0, line: { color: C.line, width: 0.75 } });
  }
  if (d.note) T(s, d.note, { x: M, y: 4.18, w: W - 2 * M, h: 0.42, size: 11.5, min: 9.5, color: C.gray, italic: true, valign: "middle" });
  takeaway(s, d.takeaway);
};

R.ask = d => {
  const s = pres.addSlide(); base(s, d.eyebrow || "The ask", d.title);
  // percentages always come from the facts file, never from the model
  const pal = [C.deep, C.blue, C.violet, "9333EA"];
  const uses = Object.entries(facts.use_of_funds_percent).map(([label, pct], i) => {
    const k = (d.uses || []).find(u => String(u.label || "").toLowerCase().split(/\W+/)[0] === label.toLowerCase().split(/\W+/)[0]) || {};
    return { label, pct, text: k.text || "", c: pal[i % pal.length] };
  });
  let x = M; const bw = 5.3;
  uses.forEach(u => { const w = u.pct / 100 * bw; s.addShape(pres.shapes.RECTANGLE, { x, y: 1.45, w, h: 0.5, fill: { color: u.c }, line: { color: C.white, width: 1 } });
    s.addText(`${u.pct}%`, { x, y: 1.45, w, h: 0.5, fontFace: F, fontSize: 11, bold: true, color: C.white, align: "center", valign: "middle", margin: 0 }); x += w; });
  uses.forEach((u, i) => {
    const y = 2.2 + i * 0.68;
    s.addShape(pres.shapes.ROUNDED_RECTANGLE, { x: M, y: y + 0.06, w: 0.22, h: 0.22, fill: { color: u.c }, line: { color: u.c }, rectRadius: 0.03 });
    T(s, `${u.label}  ·  ${u.pct}%`, { x: M + 0.35, y, w: 4.9, h: 0.3, size: 13.5, bold: true, color: C.ink });
    T(s, u.text, { x: M + 0.35, y: y + 0.3, w: 5.2, h: 0.24, size: 11.5, min: 10, color: C.gray });
  });
  card(s, 6.2, 1.45, 3.25, 3.5, C.navy);
  s.addImage({ path: BAND, x: 6.45, y: 2.58, w: 0.6, h: 0.045 });
  T(s, `Raising ${facts.amount}`, { x: 6.45, y: 1.7, w: 2.8, h: 0.5, size: 22, bold: true, color: C.white });
  T(s, `${facts.round} round`, { x: 6.45, y: 2.2, w: 2.8, h: 0.3, size: 12, bold: true, color: C.tint });
  T(s, d.goal || facts.funding_goal, { x: 6.45, y: 2.65, w: 2.8, h: 2.0, size: 13, color: C.soft });
};

R.team = d => {
  const s = pres.addSlide(); base(s, d.eyebrow || "Team", d.title);
  card(s, M, 1.4, W - 2 * M, 1.0, C.navy);
  T(s, `${d.name || "Sandeep Jain"} — ${d.role || "CEO & Founder"}`, { x: M + 0.3, y: 1.48, w: W - 2 * M - 0.6, h: 0.36, size: 17, bold: true, color: C.white });
  T(s, d.summary, { x: M + 0.3, y: 1.86, w: W - 2 * M - 0.6, h: 0.46, size: 12.5, color: C.soft });
  [d.left, d.right].forEach((col, i) => {
    if (!col) return; const x = M + i * 4.55;
    T(s, col.title, { x, y: 2.6, w: 4.3, h: 0.32, size: 14.5, bold: true, color: C.blue });
    (col.points || []).slice(0, 3).forEach((p, j) => T(s, p, { x, y: 3.0 + j * 0.68, w: 4.3, h: 0.62, size: 12.5, color: C.body, bullet: true }));
  });
};

R.closing = d => {
  const s = pres.addSlide(); page++;
  s.background = { color: C.white };
  s.addImage({ path: BAND, x: 0, y: 4.85, w: W, h: 0.775 });
  const lw = 2.4; s.addImage({ path: LOGO, x: (W - lw) / 2, y: 0.3, w: lw, h: lw / LOGO_R });
  T(s, d.title || "Let's talk.", { x: M, y: 0.95, w: W - 2 * M, h: 0.6, size: 32, bold: true, color: C.ink, align: "center", valign: "middle" });
  T(s, d.line, { x: 1.0, y: 1.55, w: 8.0, h: 0.5, size: 14, color: C.gray, align: "center" });
  const ns = (d.next_steps || []).slice(0, 3);
  ns.forEach((t, i) => { const x = 1.0 + i * 2.75; card(s, x, 2.15, 2.5, 1.0); circle(s, x + 0.15, 2.23, 0.34, C.violet, i + 1, 11);
    T(s, t, { x: x + 0.15, y: 2.6, w: 2.2, h: 0.5, size: 12, bold: true, color: C.ink }); });
  const c = facts.contacts;
  const links = [[c.email, "mailto:" + c.email], [c.linkedin, "https://" + c.linkedin], [c.website, "https://" + c.website], [c.competition_page, "https://" + c.competition_page]];
  links.forEach(([label, url], i) => s.addText(label, { x: 0.5 + (i % 4) * 2.3 + 0.1, y: 3.5, w: 2.3, h: 0.32, fontFace: F, fontSize: 12.5,
    color: C.blue, align: "center", margin: 0, hyperlink: { url } }));
  s.addText("PLACEMENTHUB  ·  " + c.email, { x: M, y: 5.1, w: W - 2 * M, h: 0.3, fontFace: F, fontSize: 12, color: C.white, align: "center", margin: 0 });
};

/* ---------- build ---------- */
for (const d of spec.slides) {
  const r = R[d.type];
  if (!r) { console.warn("skipped unknown slide type:", d.type); continue; }
  curTemplate = !!d.template; r(d);
}

let out = path.join(__dirname, "..", `PlacementHub Pitch Deck ${VER}.pptx`);
for (let k = 0; fs.existsSync(out); k++) out = path.join(__dirname, "..", `PlacementHub Pitch Deck ${VER}${"bcdefghij"[k]}.pptx`);
pres.writeFile({ fileName: out }).then(() => console.log("Wrote", out, `(${spec.slides.length} slides)`)).catch(e => { console.error(e); process.exit(1); });



