/**
 * PlacementHub Pitch Deck v02
 * Same content as v01, styled after Kimi "Professional Pitch Deck Template (Light)"
 * Palette: white / navy / royal blue / orange accent
 */
const pptxgen = require("pptxgenjs");
const path = require("path");

const ASSETS = path.join(__dirname, "..", "building_blocks", "_assets");

const C = {
  white: "FFFFFF",
  navy: "0F1C3F",
  blue: "2B6CB0",
  blueSoft: "E8F1FB",
  orange: "E89B2D",
  card: "F3F6FA",
  gray: "6B7280",
  grayLight: "9CA3AF",
  body: "374151",
  dark: "111827",
};

const FONT = { h: "Calibri", b: "Calibri" };

const pres = new pptxgen();
pres.defineLayout({ name: "LAYOUT_16x9", width: 10, height: 5.625 });
pres.layout = "LAYOUT_16x9";
pres.author = "Sandeep Jain";
pres.title = "PlacementHub Pitch Deck v02";
pres.subject = "Pre-Seed Investor Pitch — Kimi template style";

function eyebrow(slide, text) {
  slide.addText(text, {
    x: 0.55, y: 0.28, w: 6, h: 0.28,
    fontFace: FONT.b, fontSize: 11, bold: true, color: C.blue,
    charSpacing: 2, margin: 0,
  });
}

function slideTitle(slide, text) {
  slide.addText(text, {
    x: 0.55, y: 0.55, w: 8.5, h: 0.5,
    fontFace: FONT.h, fontSize: 28, bold: true, color: C.navy, margin: 0,
  });
  slide.addShape(pres.shapes.RECTANGLE, {
    x: 0.55, y: 1.1, w: 0.55, h: 0.055,
    fill: { color: C.blue }, line: { color: C.blue },
  });
}

function pageNum(slide, n) {
  slide.addText(String(n), {
    x: 9.1, y: 0.28, w: 0.5, h: 0.28,
    fontFace: FONT.b, fontSize: 12, color: C.grayLight, align: "right", margin: 0,
  });
}

function whiteBg(slide) {
  slide.addShape(pres.shapes.RECTANGLE, {
    x: 0, y: 0, w: 10, h: 5.625, fill: { color: C.white },
  });
}

// ── 01 TITLE ──────────────────────────────────────────────
{
  const s = pres.addSlide();
  whiteBg(s);
  s.addShape(pres.shapes.RECTANGLE, {
    x: 0, y: 4.85, w: 10, h: 0.775, fill: { color: C.navy },
  });
  s.addText("PLACEMENTHUB", {
    x: 0.55, y: 0.4, w: 4, h: 0.3,
    fontFace: FONT.b, fontSize: 12, bold: true, color: C.blue, charSpacing: 2, margin: 0,
  });
  s.addText("The Operating System for\nPlacements, Alumni & Institutional Engagement", {
    x: 0.55, y: 1.7, w: 8.9, h: 1.3,
    fontFace: FONT.h, fontSize: 30, bold: true, color: C.navy, align: "center", margin: 0,
  });
  s.addText("One platform connecting students, colleges, employers and alumni — year-round.", {
    x: 1.2, y: 3.15, w: 7.6, h: 0.35,
    fontFace: FONT.b, fontSize: 15, color: C.gray, align: "center", margin: 0,
  });
  s.addShape(pres.shapes.RECTANGLE, {
    x: 4.55, y: 3.65, w: 0.9, h: 0.045, fill: { color: C.orange },
  });
  s.addText("Sandeep Jain  ·  Pre-Seed Round  ·  India", {
    x: 0.55, y: 3.9, w: 8.9, h: 0.3,
    fontFace: FONT.b, fontSize: 13, color: C.grayLight, align: "center", margin: 0,
  });
  s.addText("Confidential — For discussion purposes only", {
    x: 0.55, y: 5.1, w: 8.9, h: 0.3,
    fontFace: FONT.b, fontSize: 11, color: C.white, align: "center", margin: 0,
  });
}

// ── 02 PROBLEM ────────────────────────────────────────────
{
  const s = pres.addSlide();
  whiteBg(s);
  eyebrow(s, "PROBLEM");
  slideTitle(s, "Higher education engagement is broken");
  pageNum(s, 2);

  const pains = [
    { t: "Fragmented placement ops", d: "Spreadsheets, emails and legacy tools create bottlenecks for colleges and students." },
    { t: "Seasonal, not continuous", d: "Companies visit once a year — talent discovery starts late and ends quickly." },
    { t: "Underused alumni networks", d: "Institutions lose touch with graduates within 2 years, wasting a strategic hiring channel." },
  ];
  pains.forEach((p, i) => {
    const y = 1.45 + i * 1.2;
    s.addShape(pres.shapes.ROUNDED_RECTANGLE, {
      x: 0.55, y, w: 8.9, h: 1.05,
      fill: { color: C.card }, rectRadius: 0.08,
    });
    s.addShape(pres.shapes.OVAL, {
      x: 0.8, y: y + 0.28, w: 0.5, h: 0.5, fill: { color: C.blue },
    });
    s.addText(String(i + 1), {
      x: 0.8, y: y + 0.28, w: 0.5, h: 0.5,
      fontFace: FONT.b, fontSize: 16, bold: true, color: C.white,
      align: "center", valign: "middle", margin: 0,
    });
    s.addText(p.t, {
      x: 1.55, y: y + 0.18, w: 7.6, h: 0.32,
      fontFace: FONT.b, fontSize: 16, bold: true, color: C.navy, margin: 0,
    });
    s.addText(p.d, {
      x: 1.55, y: y + 0.52, w: 7.6, h: 0.35,
      fontFace: FONT.b, fontSize: 13, color: C.body, margin: 0,
    });
  });
}

// ── 03 SOLUTION ───────────────────────────────────────────
{
  const s = pres.addSlide();
  whiteBg(s);
  eyebrow(s, "SOLUTION");
  slideTitle(s, "Our answer");
  pageNum(s, 3);

  s.addShape(pres.shapes.ROUNDED_RECTANGLE, {
    x: 0.55, y: 1.45, w: 8.9, h: 1.55,
    fill: { color: C.navy }, rectRadius: 0.1,
  });
  s.addText("PlacementHub is the campus operating system that turns seasonal placement drives into a continuous industry–academia ecosystem.", {
    x: 0.9, y: 1.65, w: 8.2, h: 0.7,
    fontFace: FONT.b, fontSize: 18, bold: true, color: C.white, margin: 0,
  });
  s.addText("Students, colleges, employers and alumni share one platform for placements, internships, mentorships and institutional engagement.", {
    x: 0.9, y: 2.4, w: 8.2, h: 0.4,
    fontFace: FONT.b, fontSize: 13, color: "C5D0E0", margin: 0,
  });

  const bens = [
    { t: "For colleges", d: "One system for placements, compliance, analytics and industry engagement." },
    { t: "For employers", d: "Year-round access to emerging talent — not just a two-week drive." },
    { t: "For students", d: "More opportunities, clearer pipelines, and stronger employability outcomes." },
  ];
  bens.forEach((b, i) => {
    const x = 0.55 + i * 3.1;
    s.addShape(pres.shapes.RECTANGLE, {
      x, y: 3.35, w: 0.45, h: 0.045, fill: { color: C.blue },
    });
    s.addText(b.t, {
      x, y: 3.55, w: 2.9, h: 0.32,
      fontFace: FONT.b, fontSize: 15, bold: true, color: C.navy, margin: 0,
    });
    s.addText(b.d, {
      x, y: 3.95, w: 2.9, h: 0.7,
      fontFace: FONT.b, fontSize: 13, color: C.body, margin: 0,
    });
  });
}

// ── 04 DIFFERENTIATOR ─────────────────────────────────────
{
  const s = pres.addSlide();
  whiteBg(s);
  eyebrow(s, "DIFFERENTIATOR");
  slideTitle(s, "Us vs. them");
  pageNum(s, 4);

  s.addText("The old way", {
    x: 0.55, y: 1.5, w: 3.8, h: 0.4,
    fontFace: FONT.b, fontSize: 18, bold: true, color: C.grayLight, margin: 0,
  });
  const old = [
    "Companies visit only in placement season",
    "Students scramble with short prep windows",
    "Colleges juggle disconnected tools",
    "Talent discovery starts late — and ends fast",
  ];
  old.forEach((t, i) => {
    s.addText(t, {
      x: 0.55, y: 2.15 + i * 0.55, w: 3.8, h: 0.45,
      fontFace: FONT.b, fontSize: 14, color: C.body, bullet: true, margin: 0,
    });
  });

  s.addShape(pres.shapes.OVAL, {
    x: 4.55, y: 2.85, w: 0.7, h: 0.7, fill: { color: C.orange },
  });
  s.addText("vs", {
    x: 4.55, y: 2.85, w: 0.7, h: 0.7,
    fontFace: FONT.b, fontSize: 16, bold: true, color: C.white,
    align: "center", valign: "middle", margin: 0,
  });

  s.addText("Our way", {
    x: 5.6, y: 1.5, w: 3.8, h: 0.4,
    fontFace: FONT.b, fontSize: 18, bold: true, color: C.blue, margin: 0,
  });
  const neu = [
    "Industry engages throughout the year",
    "Skills, internships & mentorships build readiness",
    "One platform for placements, alumni & engagement",
    "Employers discover talent early and continuously",
  ];
  neu.forEach((t, i) => {
    s.addText(t, {
      x: 5.6, y: 2.15 + i * 0.55, w: 3.8, h: 0.45,
      fontFace: FONT.b, fontSize: 14, color: C.body, bullet: true, margin: 0,
    });
  });
}

// ── 05 STAKEHOLDERS ───────────────────────────────────────
{
  const s = pres.addSlide();
  whiteBg(s);
  eyebrow(s, "PLATFORM");
  slideTitle(s, "One platform. Four stakeholders.");
  pageNum(s, 5);

  const cards = [
    { n: "01", t: "Students", d: "Apply, track and manage placements with full transparency." },
    { n: "02", t: "Employers", d: "Discover, assess and hire the right candidates efficiently." },
    { n: "03", t: "Institutions", d: "Administer placements, analytics and compliance in one place." },
    { n: "04", t: "Alumni", d: "Hire, mentor and give back to your alma mater." },
  ];
  cards.forEach((c, i) => {
    const x = 0.45 + i * 2.4;
    s.addShape(pres.shapes.ROUNDED_RECTANGLE, {
      x, y: 1.55, w: 2.25, h: 3.3,
      fill: { color: C.card }, rectRadius: 0.1,
    });
    s.addText(c.n, {
      x: x + 0.2, y: 1.85, w: 1.85, h: 0.4,
      fontFace: FONT.b, fontSize: 22, bold: true, color: C.blue, margin: 0,
    });
    s.addText(c.t, {
      x: x + 0.2, y: 2.5, w: 1.85, h: 0.4,
      fontFace: FONT.b, fontSize: 16, bold: true, color: C.navy, margin: 0,
    });
    s.addText(c.d, {
      x: x + 0.2, y: 3.1, w: 1.85, h: 1.3,
      fontFace: FONT.b, fontSize: 13, color: C.body, margin: 0,
    });
  });
}

// ── 06 CAPABILITIES ───────────────────────────────────────
{
  const s = pres.addSlide();
  whiteBg(s);
  eyebrow(s, "PRODUCT");
  slideTitle(s, "Key capabilities");
  pageNum(s, 6);

  const cols = [
    { t: "For Students", items: ["Applications & tracking", "Offer management", "Interview scheduling", "Profile builder"] },
    { t: "For Employers", items: ["Hiring workflows", "Candidate management", "Assessments & postings", "Recruitment analytics"] },
    { t: "For Institutions", items: ["Placement admin", "Analytics dashboard", "Compliance reporting", "Student management"] },
    { t: "For Alumni", items: ["Alma mater hiring", "Student mentoring", "Scholarships & giving", "Network & events"] },
  ];
  cols.forEach((col, i) => {
    const x = 0.45 + i * 2.4;
    s.addShape(pres.shapes.RECTANGLE, {
      x, y: 1.5, w: 0.4, h: 0.045, fill: { color: C.blue },
    });
    s.addText(col.t, {
      x, y: 1.7, w: 2.25, h: 0.4,
      fontFace: FONT.b, fontSize: 15, bold: true, color: C.navy, margin: 0,
    });
    col.items.forEach((item, j) => {
      s.addText(item, {
        x, y: 2.3 + j * 0.55, w: 2.25, h: 0.45,
        fontFace: FONT.b, fontSize: 13, color: C.body, bullet: true, margin: 0,
      });
    });
  });
}

// ── 07 PRODUCT ────────────────────────────────────────────
{
  const s = pres.addSlide();
  whiteBg(s);
  eyebrow(s, "PRODUCT");
  slideTitle(s, "Product in action");
  pageNum(s, 7);

  // Correct mapping from original deck:
  // image4 = Dashboard, image2 = Placement Workflow, image5 = Employer Portal, image3 = Alumni/Sponsorships
  const shots = [
    { img: "image4.png", label: "Dashboard Overview", x: 0.4, y: 1.4 },
    { img: "image2.png", label: "Placement Workflow", x: 5.1, y: 1.4 },
    { img: "image5.png", label: "Employer Portal", x: 0.4, y: 3.35 },
    { img: "image3.png", label: "Alumni Engagement", x: 5.1, y: 3.35 },
  ];
  shots.forEach((sh) => {
    s.addShape(pres.shapes.ROUNDED_RECTANGLE, {
      x: sh.x, y: sh.y, w: 4.5, h: 1.75,
      fill: { color: C.card }, rectRadius: 0.06,
    });
    s.addImage({
      path: path.join(ASSETS, sh.img),
      x: sh.x + 0.08, y: sh.y + 0.08, w: 4.34, h: 1.35,
    });
    s.addText(sh.label, {
      x: sh.x + 0.15, y: sh.y + 1.42, w: 4.2, h: 0.28,
      fontFace: FONT.b, fontSize: 12, bold: true, color: C.navy, margin: 0,
    });
  });
}

// ── 08 MARKET ─────────────────────────────────────────────
{
  const s = pres.addSlide();
  whiteBg(s);
  eyebrow(s, "MARKET");
  slideTitle(s, "A large, fragmented opportunity");
  pageNum(s, 8);

  const stats = [
    { n: "₹5,000 Cr", l: "Addressable market", d: "Campus placement & industry engagement solutions in India" },
    { n: "10M+", l: "Graduates / year", d: "Massive talent pool needing structured placement support" },
    { n: "Sub 10%", l: "Top-3 share", d: "Largest competitors remain fragmented — room to win" },
    { n: "NEP 2020", l: "Policy tailwind", d: "Mandates stronger placement cells & industry collaboration" },
  ];
  stats.forEach((st, i) => {
    const x = 0.45 + i * 2.4;
    s.addText(st.n, {
      x, y: 2.0, w: 2.25, h: 0.7,
      fontFace: FONT.h, fontSize: 26, bold: true, color: C.blue, margin: 0, align: "center",
    });
    s.addText(st.l, {
      x, y: 2.75, w: 2.25, h: 0.35,
      fontFace: FONT.b, fontSize: 14, bold: true, color: C.navy, margin: 0, align: "center",
    });
    s.addText(st.d, {
      x, y: 3.2, w: 2.25, h: 1.0,
      fontFace: FONT.b, fontSize: 12, color: C.gray, margin: 0, align: "center",
    });
  });
}

// ── 09 WHY STICKY ─────────────────────────────────────────
{
  const s = pres.addSlide();
  whiteBg(s);
  eyebrow(s, "WHY US");
  slideTitle(s, "Why customers adopt — and stay");
  pageNum(s, 9);

  const reasons = [
    { t: "One platform, not many tools", d: "Colleges manage placements, internships, industry interactions and student development in a single system." },
    { t: "Continuous talent access", d: "Employers engage year-round through internships, projects and early discovery — not only in placement season." },
    { t: "Network effects compound", d: "As more colleges, students and employers join, opportunities and outcomes increase for everyone." },
  ];
  reasons.forEach((r, i) => {
    const x = 0.45 + i * 3.15;
    s.addShape(pres.shapes.ROUNDED_RECTANGLE, {
      x, y: 1.55, w: 3.0, h: 3.2,
      fill: { color: i === 1 ? C.navy : C.card }, rectRadius: 0.1,
    });
    s.addText(String(i + 1).padStart(2, "0"), {
      x: x + 0.25, y: 1.85, w: 2.5, h: 0.4,
      fontFace: FONT.b, fontSize: 20, bold: true,
      color: i === 1 ? C.orange : C.blue, margin: 0,
    });
    s.addText(r.t, {
      x: x + 0.25, y: 2.5, w: 2.5, h: 0.7,
      fontFace: FONT.b, fontSize: 16, bold: true,
      color: i === 1 ? C.white : C.navy, margin: 0,
    });
    s.addText(r.d, {
      x: x + 0.25, y: 3.35, w: 2.5, h: 1.1,
      fontFace: FONT.b, fontSize: 13,
      color: i === 1 ? "C5D0E0" : C.body, margin: 0,
    });
  });
}

// ── 10 BUSINESS MODEL ─────────────────────────────────────
{
  const s = pres.addSlide();
  whiteBg(s);
  eyebrow(s, "BUSINESS");
  slideTitle(s, "How we make money");
  pageNum(s, 10);

  const streams = [
    { n: "1", t: "Annual SaaS subscription", d: "Recurring revenue from institutions for core platform access" },
    { n: "2", t: "Per-student licensing", d: "Scalable pricing tied to enrollment — grows with the institution" },
    { n: "3", t: "Premium employer access", d: "Featured listings and advanced candidate search for recruiters" },
    { n: "4", t: "Alumni & white-label modules", d: "Fundraising, mentorship tools and custom university deployments" },
  ];
  streams.forEach((st, i) => {
    const y = 1.45 + i * 0.9;
    s.addShape(pres.shapes.OVAL, {
      x: 0.55, y: y + 0.1, w: 0.5, h: 0.5, fill: { color: C.blue },
    });
    s.addText(st.n, {
      x: 0.55, y: y + 0.1, w: 0.5, h: 0.5,
      fontFace: FONT.b, fontSize: 16, bold: true, color: C.white,
      align: "center", valign: "middle", margin: 0,
    });
    s.addText(st.t, {
      x: 1.3, y: y, w: 7.8, h: 0.35,
      fontFace: FONT.b, fontSize: 16, bold: true, color: C.navy, margin: 0,
    });
    s.addText(st.d, {
      x: 1.3, y: y + 0.35, w: 7.8, h: 0.35,
      fontFace: FONT.b, fontSize: 13, color: C.body, margin: 0,
    });
  });
}

// ── 11 PROGRESS ───────────────────────────────────────────
{
  const s = pres.addSlide();
  whiteBg(s);
  eyebrow(s, "TRACTION");
  slideTitle(s, "Current progress");
  pageNum(s, 11);

  const items = [
    { done: true, t: "Functional end-to-end platform live and ready for institutional deployment" },
    { done: true, t: "Email outreach across ~50,000 colleges; social campaigns targeting ~500 colleges" },
    { done: true, t: "Direct discussions underway with 20 colleges for pilot partnerships" },
    { done: true, t: "Early employer activity — 3 internship opportunities posted on the platform" },
    { done: false, t: "Converting outreach into signed institutional partners and active employer supply" },
    { done: false, t: "Pre-revenue — focused on validation, adoption and first paid deployments" },
  ];
  items.forEach((it, i) => {
    const y = 1.4 + i * 0.65;
    s.addShape(pres.shapes.OVAL, {
      x: 0.55, y: y + 0.05, w: 0.35, h: 0.35,
      fill: { color: it.done ? C.blue : C.orange },
    });
    s.addText(it.done ? "✓" : "→", {
      x: 0.55, y: y + 0.05, w: 0.35, h: 0.35,
      fontFace: FONT.b, fontSize: 12, bold: true, color: C.white,
      align: "center", valign: "middle", margin: 0,
    });
    s.addText(it.t, {
      x: 1.15, y, w: 8.2, h: 0.45,
      fontFace: FONT.b, fontSize: 14, color: C.navy, valign: "middle", margin: 0,
    });
  });
}

// ── 12 MILESTONES ─────────────────────────────────────────
{
  const s = pres.addSlide();
  whiteBg(s);
  eyebrow(s, "ROADMAP");
  slideTitle(s, "Six-month milestones");
  pageNum(s, 12);

  s.addText("Build all three sides of the ecosystem — not registrations alone.", {
    x: 0.55, y: 1.35, w: 8.9, h: 0.3,
    fontFace: FONT.b, fontSize: 14, italic: true, color: C.gray, margin: 0,
  });

  const miles = [
    { n: "10", l: "Colleges", d: "Pilot or institutional partners from current discussions" },
    { n: "25", l: "Employers", d: "Plus 100 opportunities across jobs, internships & projects" },
    { n: "5,000", l: "Students", d: "Meaningful participation via applications and engagement" },
  ];
  miles.forEach((m, i) => {
    const x = 0.55 + i * 3.15;
    s.addShape(pres.shapes.ROUNDED_RECTANGLE, {
      x, y: 1.9, w: 3.0, h: 2.85,
      fill: { color: i === 1 ? C.navy : C.card }, rectRadius: 0.1,
    });
    s.addText(m.n, {
      x: x + 0.2, y: 2.25, w: 2.6, h: 0.7,
      fontFace: FONT.h, fontSize: 36, bold: true,
      color: i === 1 ? C.orange : C.blue, align: "center", margin: 0,
    });
    s.addText(m.l, {
      x: x + 0.2, y: 3.05, w: 2.6, h: 0.4,
      fontFace: FONT.b, fontSize: 18, bold: true,
      color: i === 1 ? C.white : C.navy, align: "center", margin: 0,
    });
    s.addText(m.d, {
      x: x + 0.3, y: 3.55, w: 2.4, h: 0.85,
      fontFace: FONT.b, fontSize: 13,
      color: i === 1 ? "C5D0E0" : C.body, align: "center", margin: 0,
    });
  });
}

// ── 13 GTM ────────────────────────────────────────────────
{
  const s = pres.addSlide();
  whiteBg(s);
  eyebrow(s, "GO-TO-MARKET");
  slideTitle(s, "Five-step process");
  pageNum(s, 13);

  const steps = [
    { t: "Reach", d: "Email, LinkedIn & social to TPOs across India" },
    { t: "Convert", d: "Pune-based direct engagement for first pilots" },
    { t: "Supply", d: "Onboard employers for continuous opportunities" },
    { t: "Prove", d: "Document engagement & placement outcomes" },
    { t: "Scale", d: "Expand via referrals & regional partners" },
  ];
  steps.forEach((st, i) => {
    const x = 0.35 + i * 1.95;
    const isMid = i === 2;
    // chevron-like rounded rect
    s.addShape(pres.shapes.ROUNDED_RECTANGLE, {
      x, y: 1.8, w: 1.8, h: 0.7,
      fill: { color: isMid ? C.blue : C.card }, rectRadius: 0.06,
    });
    s.addText(st.t, {
      x, y: 1.8, w: 1.8, h: 0.7,
      fontFace: FONT.b, fontSize: 14, bold: true,
      color: isMid ? C.white : C.navy, align: "center", valign: "middle", margin: 0,
    });
    s.addText(st.d, {
      x, y: 2.7, w: 1.8, h: 1.2,
      fontFace: FONT.b, fontSize: 12, color: C.body, align: "center", margin: 0,
    });
  });

  s.addText("Primary customers: colleges (TPOs), employers and students across urban and rural India. Delivery is digital; outreach is hybrid.", {
    x: 0.55, y: 4.4, w: 8.9, h: 0.5,
    fontFace: FONT.b, fontSize: 13, color: C.gray, margin: 0,
  });
}

// ── 14 ASK ────────────────────────────────────────────────
{
  const s = pres.addSlide();
  whiteBg(s);
  eyebrow(s, "THE ASK");
  slideTitle(s, "Use of funds");
  pageNum(s, 14);

  // Donut-like stacked composition via shapes (simplified bars + summary)
  const slices = [
    { t: "Product & platform", p: 40, c: C.navy },
    { t: "Institutional outreach", p: 30, c: C.blue },
    { t: "Pilot onboarding", p: 20, c: C.orange },
    { t: "Infrastructure", p: 10, c: "94A3B8" },
  ];
  // Horizontal stacked bar
  let x = 0.55;
  slices.forEach((sl) => {
    const w = (sl.p / 100) * 8.9;
    s.addShape(pres.shapes.RECTANGLE, {
      x, y: 1.55, w, h: 0.55, fill: { color: sl.c },
    });
    x += w;
  });

  slices.forEach((sl, i) => {
    const y = 2.4 + i * 0.45;
    s.addShape(pres.shapes.ROUNDED_RECTANGLE, {
      x: 0.55, y: y + 0.08, w: 0.22, h: 0.22,
      fill: { color: sl.c }, rectRadius: 0.03,
    });
    s.addText(`${sl.t}  ·  ${sl.p}%`, {
      x: 0.95, y, w: 5, h: 0.4,
      fontFace: FONT.b, fontSize: 14, color: C.navy, valign: "middle", margin: 0,
    });
  });

  s.addShape(pres.shapes.ROUNDED_RECTANGLE, {
    x: 6.2, y: 2.4, w: 3.25, h: 2.4,
    fill: { color: C.navy }, rectRadius: 0.1,
  });
  s.addText("Raising ₹50 Lakh", {
    x: 6.45, y: 2.7, w: 2.75, h: 0.45,
    fontFace: FONT.b, fontSize: 18, bold: true, color: C.white, margin: 0,
  });
  s.addText("Goal: onboard first institutional partners and establish commercial traction.", {
    x: 6.45, y: 3.3, w: 2.75, h: 0.9,
    fontFace: FONT.b, fontSize: 13, color: "C5D0E0", margin: 0,
  });
  s.addText("Pre-seed round", {
    x: 6.45, y: 4.3, w: 2.75, h: 0.3,
    fontFace: FONT.b, fontSize: 12, bold: true, color: C.orange, margin: 0,
  });
}

// ── 15 FOUNDER ────────────────────────────────────────────
{
  const s = pres.addSlide();
  whiteBg(s);
  eyebrow(s, "TEAM");
  slideTitle(s, "Founder background");
  pageNum(s, 15);

  s.addShape(pres.shapes.ROUNDED_RECTANGLE, {
    x: 0.55, y: 1.45, w: 8.9, h: 1.0,
    fill: { color: C.navy }, rectRadius: 0.08,
  });
  s.addText("Sandeep Jain — CEO & Founder", {
    x: 0.85, y: 1.55, w: 8.3, h: 0.35,
    fontFace: FONT.b, fontSize: 18, bold: true, color: C.white, margin: 0,
  });
  s.addText("30+ years across staffing, campus engagement, talent development and technology delivery in India and Ireland.", {
    x: 0.85, y: 1.95, w: 8.3, h: 0.35,
    fontFace: FONT.b, fontSize: 13, color: "C5D0E0", margin: 0,
  });

  const left = [
    "Led recruitment, workforce planning and talent initiatives across enterprise and startup environments",
    "Built and mentored delivery teams across India and Ireland",
    "Shipped school management, enrolment and visitor systems for international markets",
  ];
  const right = [
    "Designed campus hiring and internship programs with colleges",
    "Built PlacementHub and InternSafar as live campus platforms",
    "Now prioritising early market validation and institutional partnerships",
  ];

  s.addText("Leadership & delivery", {
    x: 0.55, y: 2.7, w: 4.3, h: 0.35,
    fontFace: FONT.b, fontSize: 15, bold: true, color: C.blue, margin: 0,
  });
  left.forEach((t, i) => {
    s.addText(t, {
      x: 0.55, y: 3.15 + i * 0.55, w: 4.3, h: 0.5,
      fontFace: FONT.b, fontSize: 13, color: C.body, bullet: true, margin: 0,
    });
  });

  s.addText("Campus & platform focus", {
    x: 5.2, y: 2.7, w: 4.3, h: 0.35,
    fontFace: FONT.b, fontSize: 15, bold: true, color: C.blue, margin: 0,
  });
  right.forEach((t, i) => {
    s.addText(t, {
      x: 5.2, y: 3.15 + i * 0.55, w: 4.3, h: 0.5,
      fontFace: FONT.b, fontSize: 13, color: C.body, bullet: true, margin: 0,
    });
  });
}

// ── 16 CLOSE ──────────────────────────────────────────────
{
  const s = pres.addSlide();
  whiteBg(s);
  s.addShape(pres.shapes.RECTANGLE, {
    x: 0, y: 4.85, w: 10, h: 0.775, fill: { color: C.navy },
  });
  s.addText("Let's talk.", {
    x: 0.55, y: 1.6, w: 8.9, h: 0.7,
    fontFace: FONT.h, fontSize: 36, bold: true, color: C.navy, align: "center", margin: 0,
  });
  s.addText("Next step: a short walkthrough of the live platform and pilot partnership model.", {
    x: 1.2, y: 2.45, w: 7.6, h: 0.4,
    fontFace: FONT.b, fontSize: 15, color: C.gray, align: "center", margin: 0,
  });
  s.addShape(pres.shapes.RECTANGLE, {
    x: 4.55, y: 3.05, w: 0.9, h: 0.045, fill: { color: C.orange },
  });
  s.addText("jainsandeep729@gmail.com\nlinkedin.com/in/jain35  ·  campus-placement-omega.vercel.app", {
    x: 0.55, y: 3.3, w: 8.9, h: 0.7,
    fontFace: FONT.b, fontSize: 14, color: C.body, align: "center", margin: 0,
  });
  s.addText("PLACEMENTHUB  ·  jainsandeep729@gmail.com", {
    x: 0.55, y: 5.1, w: 8.9, h: 0.3,
    fontFace: FONT.b, fontSize: 12, color: C.white, align: "center", margin: 0,
  });
}

const out = path.join(__dirname, "..", "PlacementHub Pitch Deck v02.pptx");
pres.writeFile({ fileName: out }).then(() => {
  console.log("Wrote", out);
}).catch((e) => {
  console.error(e);
  process.exit(1);
});
