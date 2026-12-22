const pptxgen = require("pptxgenjs");
const path = require("path");

const ASSETS = path.join(__dirname, "..", "building_blocks", "_assets");

const C = {
  gold: "D4A853",
  navy: "1A1A2E",
  dark: "0F0F1A",
  cream: "F5F0EB",
  gray: "8A8A9A",
  muted: "5A5A6A",
  card: "EDE8E1",
  white: "FFFFFF",
  green: "3A7A52",
  body: "1F1F2E",
};

const FONT = {
  title: "Georgia",
  body: "Calibri",
};

function brandMark(slide, x = 0.5, y = 0.28) {
  slide.addText("PLACEMENTHUB", {
    x,
    y,
    w: 3.5,
    h: 0.28,
    fontFace: FONT.body,
    fontSize: 10,
    color: C.gray,
    bold: true,
    charSpacing: 3,
    margin: 0,
  });
}

function titleBar(slide, title, y = 0.58) {
  slide.addShape(pres.shapes.RECTANGLE, {
    x: 0.5,
    y: y + 0.08,
    w: 0.07,
    h: 0.38,
    fill: { color: C.gold },
    line: { color: C.gold },
  });
  slide.addText(title, {
    x: 0.72,
    y,
    w: 8.5,
    h: 0.55,
    fontFace: FONT.title,
    fontSize: 28,
    color: C.navy,
    bold: true,
    margin: 0,
    valign: "middle",
  });
}

function pageNum(slide, n) {
  slide.addText(String(n).padStart(2, "0"), {
    x: 9.0,
    y: 5.25,
    w: 0.55,
    h: 0.25,
    fontFace: FONT.body,
    fontSize: 11,
    color: C.gray,
    align: "right",
    margin: 0,
  });
}

const pres = new pptxgen();
pres.defineLayout({ name: "LAYOUT_16x9", width: 10, height: 5.625 });
pres.layout = "LAYOUT_16x9";
pres.author = "Sandeep Jain";
pres.title = "PlacementHub Pitch Deck v01";
pres.subject = "Pre-Seed Investor Pitch";

// ─────────────────────────────────────────────
// 01 TITLE
// ─────────────────────────────────────────────
{
  const s = pres.addSlide();
  s.addShape(pres.shapes.RECTANGLE, {
    x: 0, y: 0, w: 10, h: 5.625,
    fill: { color: C.dark },
    line: { color: C.dark },
  });
  s.addShape(pres.shapes.RECTANGLE, {
    x: 3.2, y: 1.55, w: 3.6, h: 0.02,
    fill: { color: C.gold },
    line: { color: C.gold },
  });
  s.addText("PLACEMENTHUB", {
    x: 0.5, y: 1.75, w: 9, h: 0.7,
    fontFace: FONT.body, fontSize: 40, bold: true,
    color: C.gold, align: "center", charSpacing: 4, margin: 0,
  });
  s.addText("The Operating System for Placements, Alumni & Institutional Engagement", {
    x: 1.2, y: 2.5, w: 7.6, h: 0.45,
    fontFace: FONT.body, fontSize: 15,
    color: C.cream, align: "center", margin: 0,
  });
  s.addShape(pres.shapes.RECTANGLE, {
    x: 3.2, y: 3.1, w: 3.6, h: 0.02,
    fill: { color: C.gold },
    line: { color: C.gold },
  });
  s.addText("PRE-SEED ROUND", {
    x: 0.5, y: 3.35, w: 9, h: 0.3,
    fontFace: FONT.body, fontSize: 12, bold: true,
    color: C.gold, align: "center", charSpacing: 3, margin: 0,
  });
  s.addText("Founder: Sandeep Jain", {
    x: 0.5, y: 3.7, w: 9, h: 0.28,
    fontFace: FONT.body, fontSize: 13,
    color: C.gray, align: "center", margin: 0,
  });
  s.addShape(pres.shapes.RECTANGLE, {
    x: 0.5, y: 5.05, w: 0.35, h: 0.015,
    fill: { color: C.gold },
    line: { color: C.gold },
  });
  s.addText("PLACEMENTHUB", {
    x: 0.5, y: 5.12, w: 2.5, h: 0.25,
    fontFace: FONT.body, fontSize: 9, bold: true,
    color: C.cream, charSpacing: 2, margin: 0,
  });
}

// ─────────────────────────────────────────────
// 02 PROBLEM
// ─────────────────────────────────────────────
{
  const s = pres.addSlide();
  s.addShape(pres.shapes.RECTANGLE, {
    x: 0, y: 0, w: 10, h: 5.625,
    fill: { color: C.cream },
  });
  brandMark(s);
  titleBar(s, "Higher Education Engagement is Broken");

  const bullets = [
    "Placement processes are fragmented across spreadsheets, emails, and legacy tools",
    "Campus hiring remains seasonal — companies appear once a year, then disappear",
    "Alumni networks remain underutilized — institutions lose touch with graduates within 2 years",
    "Institutions manage critical placement workflows manually, creating bottlenecks",
    "Students face limited transparency into opportunities, timelines, and outcomes",
  ];
  bullets.forEach((t, i) => {
    const y = 1.35 + i * 0.45;
    s.addShape(pres.shapes.RECTANGLE, {
      x: 0.5, y: y + 0.1, w: 0.14, h: 0.03,
      fill: { color: C.gold },
    });
    s.addText(t, {
      x: 0.78, y, w: 5.0, h: 0.42,
      fontFace: FONT.body, fontSize: 13.5, color: C.body, margin: 0, valign: "top",
    });
  });

  s.addShape(pres.shapes.ROUNDED_RECTANGLE, {
    x: 0.5, y: 4.2, w: 5.3, h: 0.9,
    fill: { color: C.card },
    rectRadius: 0.06,
  });
  s.addText([
    { text: "10M+", options: { bold: true, color: C.gold, fontSize: 22, breakLine: false } },
    { text: "  graduates produced annually in India — yet placement coordination remains largely analog", options: { color: C.body, fontSize: 12 } },
  ], {
    x: 0.7, y: 4.35, w: 4.9, h: 0.6,
    fontFace: FONT.body, valign: "middle", margin: 0,
  });

  s.addImage({
    path: path.join(ASSETS, "image1.png"),
    x: 6.05, y: 0.9, w: 3.6, h: 4.2,
  });
  pageNum(s, 2);
}

// ─────────────────────────────────────────────
// 03 SOLUTION
// ─────────────────────────────────────────────
{
  const s = pres.addSlide();
  s.addShape(pres.shapes.RECTANGLE, {
    x: 0, y: 0, w: 10, h: 5.625, fill: { color: C.cream },
  });
  brandMark(s);
  titleBar(s, "One Platform. Four Stakeholders.");

  const cards = [
    { title: "Students", desc: "Apply, track, and manage placements with full transparency" },
    { title: "Employers", desc: "Discover, assess, and hire the right candidates efficiently" },
    { title: "Institutions", desc: "Administer placements, analytics, and compliance in one place" },
    { title: "Alumni", desc: "Hire, mentor, and give back to your alma mater" },
  ];
  cards.forEach((c, i) => {
    const x = 0.5 + i * 2.35;
    s.addShape(pres.shapes.ROUNDED_RECTANGLE, {
      x, y: 1.3, w: 2.2, h: 1.85,
      fill: { color: C.card },
      rectRadius: 0.06,
    });
    s.addShape(pres.shapes.RECTANGLE, {
      x: x + 0.85, y: 1.55, w: 0.5, h: 0.06,
      fill: { color: C.gold },
    });
    s.addText(c.title, {
      x: x + 0.12, y: 1.85, w: 1.96, h: 0.35,
      fontFace: FONT.body, fontSize: 15, bold: true,
      color: C.navy, align: "center", margin: 0,
    });
    s.addText(c.desc, {
      x: x + 0.12, y: 2.3, w: 1.96, h: 0.65,
      fontFace: FONT.body, fontSize: 12,
      color: C.body, align: "center", margin: 0,
    });
  });

  s.addText("Single Platform For:", {
    x: 0.5, y: 3.4, w: 4, h: 0.3,
    fontFace: FONT.body, fontSize: 13, bold: true, color: C.navy, margin: 0,
  });

  const features = [
    ["Placements", "End-to-end placement lifecycle from posting to offer"],
    ["Alumni Hiring & Mentoring", "Leverage alumni for recruitment and student guidance"],
    ["Internships, Projects & Mentorship", "Continuous industry exposure throughout the academic year"],
    ["Institutional Engagement", "Analytics, compliance, and reporting in one place"],
  ];
  features.forEach((f, i) => {
    const y = 3.75 + i * 0.35;
    s.addShape(pres.shapes.RECTANGLE, {
      x: 0.5, y: y + 0.08, w: 0.12, h: 0.12,
      fill: { color: C.gold },
    });
    s.addText([
      { text: f[0] + " — ", options: { bold: true, color: C.navy } },
      { text: f[1], options: { color: C.body } },
    ], {
      x: 0.75, y, w: 8.5, h: 0.32,
      fontFace: FONT.body, fontSize: 13, margin: 0, valign: "middle",
    });
  });
  pageNum(s, 3);
}

// ─────────────────────────────────────────────
// 04 DIFFERENTIATOR (NEW)
// ─────────────────────────────────────────────
{
  const s = pres.addSlide();
  s.addShape(pres.shapes.RECTANGLE, {
    x: 0, y: 0, w: 10, h: 5.625, fill: { color: C.cream },
  });
  brandMark(s);
  titleBar(s, "From Seasonal Drives to Continuous Engagement");

  s.addText("The key shift: campus hiring stops being a once-a-year event and becomes a year-round ecosystem.", {
    x: 0.5, y: 1.25, w: 9, h: 0.4,
    fontFace: FONT.body, fontSize: 14, italic: true, color: C.muted, margin: 0,
  });

  // Before card
  s.addShape(pres.shapes.ROUNDED_RECTANGLE, {
    x: 0.5, y: 1.85, w: 4.3, h: 2.85,
    fill: { color: C.card },
    rectRadius: 0.08,
  });
  s.addText("TODAY", {
    x: 0.75, y: 2.05, w: 3.8, h: 0.28,
    fontFace: FONT.body, fontSize: 11, bold: true, color: C.gold, charSpacing: 2, margin: 0,
  });
  s.addText("Event-Driven Placement Season", {
    x: 0.75, y: 2.35, w: 3.8, h: 0.4,
    fontFace: FONT.title, fontSize: 18, bold: true, color: C.navy, margin: 0,
  });
  const before = [
    "Companies visit only during placement season",
    "Students scramble with limited preparation windows",
    "Colleges juggle disconnected tools and emails",
    "Talent discovery starts late — and ends quickly",
  ];
  before.forEach((t, i) => {
    s.addText("–  " + t, {
      x: 0.75, y: 2.9 + i * 0.38, w: 3.8, h: 0.35,
      fontFace: FONT.body, fontSize: 13, color: C.body, margin: 0,
    });
  });

  // After card
  s.addShape(pres.shapes.ROUNDED_RECTANGLE, {
    x: 5.2, y: 1.85, w: 4.3, h: 2.85,
    fill: { color: C.navy },
    rectRadius: 0.08,
  });
  s.addText("WITH PLACEMENTHUB", {
    x: 5.45, y: 2.05, w: 3.8, h: 0.28,
    fontFace: FONT.body, fontSize: 11, bold: true, color: C.gold, charSpacing: 2, margin: 0,
  });
  s.addText("Continuous Campus Ecosystem", {
    x: 5.45, y: 2.35, w: 3.8, h: 0.4,
    fontFace: FONT.title, fontSize: 18, bold: true, color: C.cream, margin: 0,
  });
  const after = [
    "Industry engages throughout the academic year",
    "Skills, internships, projects & mentorships build readiness",
    "One platform for placements, alumni & engagement",
    "Employers discover talent early and continuously",
  ];
  after.forEach((t, i) => {
    s.addText("–  " + t, {
      x: 5.45, y: 2.9 + i * 0.38, w: 3.8, h: 0.35,
      fontFace: FONT.body, fontSize: 13, color: C.cream, margin: 0,
    });
  });
  pageNum(s, 4);
}

// ─────────────────────────────────────────────
// 05 CAPABILITIES
// ─────────────────────────────────────────────
{
  const s = pres.addSlide();
  s.addShape(pres.shapes.RECTANGLE, {
    x: 0, y: 0, w: 10, h: 5.625, fill: { color: C.cream },
  });
  brandMark(s);
  titleBar(s, "Key Capabilities");

  const cols = [
    {
      title: "For Students",
      items: ["Applications", "Placement tracking", "Offer management", "Interview scheduling", "Profile builder"],
    },
    {
      title: "For Employers",
      items: ["Hiring workflows", "Candidate management", "Assessments", "Job postings", "Analytics"],
    },
    {
      title: "For Institutions",
      items: ["Placement administration", "Analytics dashboard", "Compliance reporting", "Student management", "Communication tools"],
    },
    {
      title: "For Alumni",
      items: ["Hiring from alma mater", "Mentoring students", "Scholarship giving", "Network access", "Event participation"],
    },
  ];
  cols.forEach((col, i) => {
    const x = 0.5 + i * 2.35;
    s.addShape(pres.shapes.RECTANGLE, {
      x: x + 0.85, y: 1.35, w: 0.5, h: 0.06,
      fill: { color: C.gold },
    });
    s.addText(col.title, {
      x, y: 1.6, w: 2.2, h: 0.4,
      fontFace: FONT.body, fontSize: 15, bold: true,
      color: C.navy, align: "center", margin: 0,
    });
    col.items.forEach((item, j) => {
      s.addText(item, {
        x, y: 2.2 + j * 0.48, w: 2.2, h: 0.42,
        fontFace: FONT.body, fontSize: 13, color: C.body, align: "center", margin: 0,
      });
    });
  });
  pageNum(s, 5);
}

// ─────────────────────────────────────────────
// 06 PRODUCT IN ACTION
// ─────────────────────────────────────────────
{
  const s = pres.addSlide();
  s.addShape(pres.shapes.RECTANGLE, {
    x: 0, y: 0, w: 10, h: 5.625, fill: { color: C.cream },
  });
  brandMark(s);
  titleBar(s, "Product in Action");

  // Correct mapping from original deck media
  const shots = [
    { img: "image4.png", label: "Dashboard Overview", x: 0.4, y: 1.2 },
    { img: "image2.png", label: "Placement Workflow", x: 5.1, y: 1.2 },
    { img: "image5.png", label: "Employer Portal", x: 0.4, y: 3.3 },
    { img: "image3.png", label: "Alumni Engagement", x: 5.1, y: 3.3 },
  ];
  shots.forEach((sh) => {
    s.addShape(pres.shapes.ROUNDED_RECTANGLE, {
      x: sh.x, y: sh.y, w: 4.5, h: 1.85,
      fill: { color: C.card }, rectRadius: 0.05,
    });
    s.addImage({
      path: path.join(ASSETS, sh.img),
      x: sh.x + 0.08, y: sh.y + 0.08, w: 4.34, h: 1.4,
    });
    s.addText(sh.label, {
      x: sh.x + 0.15, y: sh.y + 1.5, w: 4.2, h: 0.28,
      fontFace: FONT.body, fontSize: 12, bold: true,
      color: C.navy, valign: "middle", margin: 0,
    });
  });
  pageNum(s, 6);
}

// ─────────────────────────────────────────────
// 07 MARKET
// ─────────────────────────────────────────────
{
  const s = pres.addSlide();
  s.addShape(pres.shapes.RECTANGLE, {
    x: 0, y: 0, w: 10, h: 5.625, fill: { color: C.cream },
  });
  brandMark(s);
  titleBar(s, "A Large, Fragmented Market");

  const stats = [
    { n: "₹5,000 Cr", d: "Estimated addressable market for campus placement and industry engagement solutions in India" },
    { n: "10M+", d: "Graduates produced annually — a massive talent pool needing structured placement support" },
    { n: "Sub 10%", d: "Combined share of the three largest competitors — the market remains open and fragmented" },
    { n: "NEP 2020", d: "Policy tailwind mandating stronger placement cells and industry–academia collaboration" },
  ];
  stats.forEach((st, i) => {
    const col = i % 2;
    const row = Math.floor(i / 2);
    const x = 0.5 + col * 4.7;
    const y = 1.3 + row * 1.85;
    s.addShape(pres.shapes.ROUNDED_RECTANGLE, {
      x, y, w: 4.45, h: 1.65,
      fill: { color: C.navy },
      rectRadius: 0.08,
    });
    s.addText(st.n, {
      x: x + 0.3, y: y + 0.3, w: 3.85, h: 0.5,
      fontFace: FONT.title, fontSize: 26, bold: true, color: C.gold, margin: 0,
    });
    s.addText(st.d, {
      x: x + 0.3, y: y + 0.9, w: 3.85, h: 0.55,
      fontFace: FONT.body, fontSize: 13, color: C.cream, margin: 0,
    });
  });
  pageNum(s, 7);
}

// ─────────────────────────────────────────────
// 08 WHY STICKY (NEW)
// ─────────────────────────────────────────────
{
  const s = pres.addSlide();
  s.addShape(pres.shapes.RECTANGLE, {
    x: 0, y: 0, w: 10, h: 5.625, fill: { color: C.cream },
  });
  brandMark(s);
  titleBar(s, "Why Customers Adopt — and Stay");

  const reasons = [
    {
      t: "One Platform, Not Many Tools",
      d: "Colleges manage placements, internships, industry interactions, mentorships and student development in a single system — replacing fragmented spreadsheets and point tools.",
    },
    {
      t: "Continuous Talent Access for Employers",
      d: "Recruiters engage year-round with emerging talent through internships, projects and early discovery — not only during a short placement window.",
    },
    {
      t: "Network Effects Compound Value",
      d: "As more colleges, students and employers join, opportunities and outcomes increase for everyone — making the ecosystem harder to replace with isolated solutions.",
    },
  ];
  reasons.forEach((r, i) => {
    const y = 1.3 + i * 1.2;
    s.addShape(pres.shapes.ROUNDED_RECTANGLE, {
      x: 0.5, y, w: 9, h: 1.05,
      fill: { color: i === 1 ? C.navy : C.card },
      rectRadius: 0.06,
    });
    s.addShape(pres.shapes.OVAL, {
      x: 0.75, y: y + 0.25, w: 0.55, h: 0.55,
      fill: { color: C.gold },
    });
    s.addText(String(i + 1), {
      x: 0.75, y: y + 0.25, w: 0.55, h: 0.55,
      fontFace: FONT.body, fontSize: 16, bold: true,
      color: C.dark, align: "center", valign: "middle", margin: 0,
    });
    const titleColor = i === 1 ? C.cream : C.navy;
    const bodyColor = i === 1 ? "C8C4BC" : C.body;
    s.addText(r.t, {
      x: 1.55, y: y + 0.15, w: 7.7, h: 0.32,
      fontFace: FONT.body, fontSize: 16, bold: true, color: titleColor, margin: 0,
    });
    s.addText(r.d, {
      x: 1.55, y: y + 0.5, w: 7.7, h: 0.45,
      fontFace: FONT.body, fontSize: 13, color: bodyColor, margin: 0,
    });
  });
  pageNum(s, 8);
}

// ─────────────────────────────────────────────
// 09 BUSINESS MODEL
// ─────────────────────────────────────────────
{
  const s = pres.addSlide();
  s.addShape(pres.shapes.RECTANGLE, {
    x: 0, y: 0, w: 10, h: 5.625, fill: { color: C.cream },
  });
  brandMark(s);
  titleBar(s, "Business Model");
  s.addText("Multiple revenue streams for sustainable growth", {
    x: 0.72, y: 1.15, w: 8, h: 0.3,
    fontFace: FONT.body, fontSize: 14, color: C.muted, margin: 0,
  });

  const streams = [
    { t: "Annual SaaS Subscription", d: "Recurring revenue from institutions for core platform access" },
    { t: "Per-Student Licensing", d: "Scalable pricing tied to enrollment — grows with the institution" },
    { t: "Premium Employer Access", d: "Featured listings and advanced candidate search for recruiters" },
    { t: "Alumni Engagement Modules", d: "Dedicated fundraising and mentorship tools for alumni relations" },
    { t: "White-Label Deployments", d: "Custom-branded solutions for large university systems" },
  ];
  // 3 top + 2 bottom
  streams.slice(0, 3).forEach((st, i) => {
    const x = 0.5 + i * 3.1;
    s.addShape(pres.shapes.ROUNDED_RECTANGLE, {
      x, y: 1.65, w: 2.95, h: 1.55,
      fill: { color: C.card },
      rectRadius: 0.06,
    });
    s.addShape(pres.shapes.RECTANGLE, {
      x: x + 0.2, y: 1.9, w: 0.4, h: 0.05,
      fill: { color: C.gold },
    });
    s.addText(st.t, {
      x: x + 0.2, y: 2.15, w: 2.55, h: 0.4,
      fontFace: FONT.body, fontSize: 13, bold: true, color: C.navy, margin: 0,
    });
    s.addText(st.d, {
      x: x + 0.2, y: 2.6, w: 2.55, h: 0.45,
      fontFace: FONT.body, fontSize: 12, color: C.body, margin: 0,
    });
  });
  streams.slice(3).forEach((st, i) => {
    const x = 1.85 + i * 3.1;
    s.addShape(pres.shapes.ROUNDED_RECTANGLE, {
      x, y: 3.45, w: 2.95, h: 1.55,
      fill: { color: C.card },
      rectRadius: 0.06,
    });
    s.addShape(pres.shapes.RECTANGLE, {
      x: x + 0.2, y: 3.7, w: 0.4, h: 0.05,
      fill: { color: C.gold },
    });
    s.addText(st.t, {
      x: x + 0.2, y: 3.95, w: 2.55, h: 0.4,
      fontFace: FONT.body, fontSize: 13, bold: true, color: C.navy, margin: 0,
    });
    s.addText(st.d, {
      x: x + 0.2, y: 4.4, w: 2.55, h: 0.45,
      fontFace: FONT.body, fontSize: 12, color: C.body, margin: 0,
    });
  });
  pageNum(s, 9);
}

// ─────────────────────────────────────────────
// 10 PROGRESS (UPDATED)
// ─────────────────────────────────────────────
{
  const s = pres.addSlide();
  s.addShape(pres.shapes.RECTANGLE, {
    x: 0, y: 0, w: 10, h: 5.625, fill: { color: C.cream },
  });
  brandMark(s);
  titleBar(s, "Current Progress");

  const items = [
    { done: true, t: "Functional end-to-end platform live — ready for institutional deployment" },
    { done: true, t: "Email outreach across ~50,000 colleges; social campaigns targeting ~500 colleges" },
    { done: true, t: "Direct discussions underway with 20 colleges for pilot / institutional partnerships" },
    { done: true, t: "Early employer activity live — 3 internship opportunities posted on the platform" },
    { done: false, t: "Converting outreach into signed institutional partners and active employer supply" },
    { done: false, t: "Pre-revenue — focused on validation, adoption and first paid deployments" },
  ];
  items.forEach((it, i) => {
    const y = 1.2 + i * 0.68;
    s.addShape(pres.shapes.ROUNDED_RECTANGLE, {
      x: 0.5, y, w: 9, h: 0.55,
      fill: { color: C.card },
      rectRadius: 0.05,
    });
    s.addShape(pres.shapes.OVAL, {
      x: 0.7, y: y + 0.1, w: 0.35, h: 0.35,
      fill: { color: it.done ? C.green : C.gold },
    });
    s.addText(it.done ? "✓" : "→", {
      x: 0.7, y: y + 0.1, w: 0.35, h: 0.35,
      fontFace: FONT.body, fontSize: 13, bold: true,
      color: C.white, align: "center", valign: "middle", margin: 0,
    });
    s.addText(it.t, {
      x: 1.25, y, w: 8, h: 0.55,
      fontFace: FONT.body, fontSize: 14, color: C.navy, valign: "middle", margin: 0,
    });
  });
  pageNum(s, 10);
}

// ─────────────────────────────────────────────
// 11 MILESTONES (NEW)
// ─────────────────────────────────────────────
{
  const s = pres.addSlide();
  s.addShape(pres.shapes.RECTANGLE, {
    x: 0, y: 0, w: 10, h: 5.625, fill: { color: C.cream },
  });
  brandMark(s);
  titleBar(s, "Six-Month Milestones");

  s.addText("Build all three sides of the ecosystem — not registrations alone.", {
    x: 0.72, y: 1.2, w: 8.5, h: 0.3,
    fontFace: FONT.body, fontSize: 14, italic: true, color: C.muted, margin: 0,
  });

  const miles = [
    { n: "10", label: "Colleges", d: "Onboard as pilot or institutional partners, converting current discussions into active engagements" },
    { n: "25", label: "Employers", d: "Generate 100 opportunities across internships, jobs, live projects and industry interactions" },
    { n: "5,000", label: "Students", d: "Drive meaningful participation through applications, projects, mentorships and internships" },
  ];
  miles.forEach((m, i) => {
    const x = 0.5 + i * 3.1;
    s.addShape(pres.shapes.ROUNDED_RECTANGLE, {
      x, y: 1.7, w: 2.95, h: 2.9,
      fill: { color: i === 1 ? C.navy : C.card },
      rectRadius: 0.08,
    });
    s.addText(m.n, {
      x: x + 0.2, y: 2.0, w: 2.55, h: 0.7,
      fontFace: FONT.title, fontSize: 36, bold: true,
      color: C.gold, align: "center", margin: 0,
    });
    s.addText(m.label, {
      x: x + 0.2, y: 2.7, w: 2.55, h: 0.35,
      fontFace: FONT.body, fontSize: 16, bold: true,
      color: i === 1 ? C.cream : C.navy, align: "center", margin: 0,
    });
    s.addText(m.d, {
      x: x + 0.25, y: 3.2, w: 2.45, h: 1.1,
      fontFace: FONT.body, fontSize: 12,
      color: i === 1 ? "C8C4BC" : C.body, align: "center", margin: 0,
    });
  });
  pageNum(s, 11);
}

// ─────────────────────────────────────────────
// 12 GTM
// ─────────────────────────────────────────────
{
  const s = pres.addSlide();
  s.addShape(pres.shapes.RECTANGLE, {
    x: 0, y: 0, w: 10, h: 5.625, fill: { color: C.cream },
  });
  brandMark(s);
  titleBar(s, "Go-To-Market Strategy");

  const steps = [
    { t: "Reach Institutions at Scale", d: "Email + LinkedIn + social outreach to TPOs and placement cells across India" },
    { t: "Convert Pilots Locally", d: "Use Pune-based direct engagement to close first institutional partners" },
    { t: "Supply Opportunities", d: "Onboard employers for internships, projects and continuous campus hiring" },
    { t: "Prove Outcomes", d: "Document student engagement, opportunity fill rates and placement impact" },
    { t: "Scale via Referrals", d: "Expand through institutional networks and regional partners nationally" },
  ];
  steps.forEach((st, i) => {
    const y = 1.3 + i * 0.75;
    // connector line
    if (i < steps.length - 1) {
      s.addShape(pres.shapes.RECTANGLE, {
        x: 0.72, y: y + 0.45, w: 0.03, h: 0.45,
        fill: { color: "D0CBC3" },
      });
    }
    s.addShape(pres.shapes.OVAL, {
      x: 0.55, y: y + 0.05, w: 0.38, h: 0.38,
      fill: { color: C.gold },
    });
    s.addText(String(i + 1), {
      x: 0.55, y: y + 0.05, w: 0.38, h: 0.38,
      fontFace: FONT.body, fontSize: 13, bold: true,
      color: C.dark, align: "center", valign: "middle", margin: 0,
    });
    s.addText(st.t, {
      x: 1.2, y, w: 8, h: 0.3,
      fontFace: FONT.body, fontSize: 15, bold: true, color: C.navy, margin: 0,
    });
    s.addText(st.d, {
      x: 1.2, y: y + 0.3, w: 8, h: 0.28,
      fontFace: FONT.body, fontSize: 13, color: C.muted, margin: 0,
    });
  });
  pageNum(s, 12);
}

// ─────────────────────────────────────────────
// 13 ASK
// ─────────────────────────────────────────────
{
  const s = pres.addSlide();
  s.addShape(pres.shapes.RECTANGLE, {
    x: 0, y: 0, w: 10, h: 5.625, fill: { color: C.dark },
  });
  s.addText("SEED FUNDING ROUND", {
    x: 0.5, y: 1.2, w: 9, h: 0.3,
    fontFace: FONT.body, fontSize: 13, bold: true,
    color: C.gray, align: "center", charSpacing: 3, margin: 0,
  });
  s.addText("₹50 Lakh", {
    x: 0.5, y: 1.65, w: 9, h: 0.75,
    fontFace: FONT.title, fontSize: 48, bold: true,
    color: C.gold, align: "center", margin: 0,
  });
  s.addShape(pres.shapes.RECTANGLE, {
    x: 3.5, y: 2.55, w: 3, h: 0.02,
    fill: { color: C.gold },
  });
  s.addText("Use of Funds", {
    x: 0.5, y: 2.8, w: 9, h: 0.3,
    fontFace: FONT.body, fontSize: 14, bold: true,
    color: C.cream, align: "center", margin: 0,
  });
  s.addText("Product refinement · Institutional outreach · Pilot deployments\nIntern support · Onboarding capacity · Infrastructure", {
    x: 1.2, y: 3.2, w: 7.6, h: 0.7,
    fontFace: FONT.body, fontSize: 14,
    color: C.gray, align: "center", margin: 0,
  });
  s.addShape(pres.shapes.RECTANGLE, {
    x: 3.5, y: 4.05, w: 3, h: 0.02,
    fill: { color: C.gold },
  });
  s.addText("Goal: Onboard first institutional partners and establish commercial traction", {
    x: 0.8, y: 4.25, w: 8.4, h: 0.35,
    fontFace: FONT.body, fontSize: 13,
    color: C.cream, align: "center", margin: 0,
  });
  s.addText("PLACEMENTHUB", {
    x: 0.5, y: 5.05, w: 9, h: 0.25,
    fontFace: FONT.body, fontSize: 11, bold: true,
    color: C.gold, align: "center", charSpacing: 3, margin: 0,
  });
  pageNum(s, 13);
}

// ─────────────────────────────────────────────
// 14 FOUNDER
// ─────────────────────────────────────────────
{
  const s = pres.addSlide();
  s.addShape(pres.shapes.RECTANGLE, {
    x: 0, y: 0, w: 10, h: 5.625, fill: { color: C.cream },
  });
  s.addText("FOUNDER BACKGROUND", {
    x: 0.5, y: 0.35, w: 9, h: 0.4,
    fontFace: FONT.body, fontSize: 20, bold: true, color: C.navy, margin: 0,
  });
  s.addShape(pres.shapes.RECTANGLE, {
    x: 0.5, y: 0.85, w: 0.4, h: 0.02,
    fill: { color: C.gold },
  });
  s.addText("30+ years of leadership across staffing, campus engagement, and talent development.", {
    x: 1.05, y: 0.75, w: 8.4, h: 0.3,
    fontFace: FONT.body, fontSize: 13, color: C.muted, margin: 0,
  });

  s.addShape(pres.shapes.ROUNDED_RECTANGLE, {
    x: 0.5, y: 1.2, w: 9, h: 0.7,
    fill: { color: C.navy },
    rectRadius: 0.05,
  });
  s.addText("Experienced leader in staffing, campus engagement, talent development, and large-scale program delivery — now building PlacementHub to transform campus hiring in India.", {
    x: 0.75, y: 1.3, w: 8.5, h: 0.5,
    fontFace: FONT.body, fontSize: 13, italic: true, color: C.cream, margin: 0, valign: "middle",
  });

  // Left column
  s.addShape(pres.shapes.OVAL, {
    x: 0.5, y: 2.15, w: 0.35, h: 0.35,
    fill: { color: C.gold },
  });
  s.addText("Leadership & Delivery", {
    x: 1.0, y: 2.15, w: 3.5, h: 0.35,
    fontFace: FONT.body, fontSize: 15, bold: true, color: C.navy, valign: "middle", margin: 0,
  });
  const left = [
    "30+ years leading recruitment, workforce planning and talent initiatives",
    "Built and mentored delivery teams across India and Ireland",
    "Shipped school management, enrolment and visitor systems for international markets",
    "Combines product, operations and customer relationships end-to-end",
  ];
  left.forEach((t, i) => {
    s.addText("–  " + t, {
      x: 0.5, y: 2.65 + i * 0.45, w: 4.4, h: 0.42,
      fontFace: FONT.body, fontSize: 12, color: C.body, margin: 0,
    });
  });

  // Right column
  s.addShape(pres.shapes.OVAL, {
    x: 5.2, y: 2.15, w: 0.35, h: 0.35,
    fill: { color: C.navy },
  });
  s.addText("Campus & Platform Focus", {
    x: 5.7, y: 2.15, w: 3.8, h: 0.35,
    fontFace: FONT.body, fontSize: 15, bold: true, color: C.navy, valign: "middle", margin: 0,
  });
  const right = [
    "Designed campus hiring and internship engagement programs with colleges",
    "Built PlacementHub and InternSafar as live campus platforms",
    "Focusing early on market validation and institutional partnerships",
    "linkedin.com/in/jain35",
  ];
  right.forEach((t, i) => {
    s.addText("–  " + t, {
      x: 5.2, y: 2.65 + i * 0.45, w: 4.3, h: 0.42,
      fontFace: FONT.body, fontSize: 12, color: C.body, margin: 0,
    });
  });

  s.addText("PLACEMENTHUB", {
    x: 6.5, y: 5.2, w: 2.2, h: 0.25,
    fontFace: FONT.body, fontSize: 9, bold: true, color: C.gray, align: "right", charSpacing: 2, margin: 0,
  });
  pageNum(s, 14);
}

const out = path.join(__dirname, "..", "PlacementHub Pitch Deck v01.pptx");
pres.writeFile({ fileName: out }).then(() => {
  console.log("Wrote", out);
}).catch((e) => {
  console.error(e);
  process.exit(1);
});
