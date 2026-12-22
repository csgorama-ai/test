"""
Infographic PowerPoint: Kimi (NVIDIA) writes the slide content, python-pptx draws the slides in your brand.

Examples (run from the KimiStudio folder)
  python make_deck.py --topic "Campus placement trends 2027" --ask
  python make_deck.py --input brief.docx --brand placementhub --slides 10 --ask
  python make_deck.py --input old_deck.pptx --mode improve --audience "college TPOs" --ask
  python make_deck.py --input flyer.png --notes "Bizathon launch for principals" --facts data\\facts_bizathon.json --ask
  python make_deck.py --from-json data\\MyDeck.json --brand internsafar        -> redraw only, no API call
  python make_deck.py                                                         -> built-in sample, no API call

Input (--input): .txt .md .docx (written brief), .pptx (sample deck), .pdf, .png .jpg (sample poster).
Facts (--facts): JSON with dates, contacts and links. Kimi is told to use them exactly, and the closing slide
shows the contacts from this file (or the brand in config.json), never from the model.
The model only returns JSON; every slide is a real, editable PowerPoint shape or chart.
"""
import argparse, json, os, re, sys
from pptx import Presentation
from pptx.chart.data import CategoryChartData
from pptx.dml.color import RGBColor
from pptx.enum.chart import XL_CHART_TYPE, XL_LEGEND_POSITION, XL_LABEL_POSITION
from pptx.enum.shapes import MSO_SHAPE, MSO_CONNECTOR
from pptx.enum.text import PP_ALIGN, MSO_ANCHOR
from pptx.util import Inches, Pt, Emu

import kimi_config as cfg
import kimi_common as kc

# Default colours (overwritten by apply_brand). NAVY = brand primary, TEAL = secondary, AMBER = accent.
NAVY, TEAL, AMBER, CORAL, SLATE = RGBColor(0x1B, 0x36, 0x5D), RGBColor(0x0F, 0xA3, 0xB1), RGBColor(0xF2, 0xA5, 0x41), RGBColor(0xE5, 0x6B, 0x6F), RGBColor(0x5B, 0x6B, 0x7F)
LIGHT, WHITE, INK, MUTED = RGBColor(0xF4, 0xF7, 0xFA), RGBColor(0xFF, 0xFF, 0xFF), RGBColor(0x1F, 0x29, 0x37), RGBColor(0x6B, 0x72, 0x80)
PALETTE = [TEAL, NAVY, AMBER, CORAL, SLATE, RGBColor(0x7C, 0x5C, 0xBF)]
FONT = "Segoe UI"
LOGO = None          # full path to the brand logo, set by apply_brand
CONTACT = ""         # contact line on the closing slide, from --facts or the brand
W, H = Inches(13.333), Inches(7.5)


def rgb(hex_):
    h = str(hex_).lstrip("#")
    if not re.fullmatch(r"[0-9A-Fa-f]{6}", h): raise ValueError(f"bad colour {hex_!r} (use #RRGGBB)")
    return RGBColor.from_string(h.upper())


def is_light(c):
    """True for light fills (e.g. yellow), where white text would be hard to read."""
    r, g, b = c[0], c[1], c[2]
    return (0.299 * r + 0.587 * g + 0.114 * b) > 165


def txt(c):
    """Colour for text on a white/light background: light brand colours (yellow) are darkened so they stay readable."""
    if not is_light(c): return c
    return RGBColor(int(c[0] * 0.55), int(c[1] * 0.55), int(c[2] * 0.55))


trimmed_logo = kc.trimmed_logo


def apply_brand(b, facts):
    """Set the module colours, font, logo and contact line from a brand in config.json."""
    global NAVY, TEAL, AMBER, CORAL, SLATE, PALETTE, FONT, LOGO, CONTACT
    NAVY, TEAL, AMBER = rgb(b["primary"]), rgb(b["secondary"]), rgb(b["accent"])
    extra = [rgb(x) for x in b.get("extra", [])] + [RGBColor(0xE5, 0x6B, 0x6F), RGBColor(0x5B, 0x6B, 0x7F), RGBColor(0x0F, 0xA3, 0xB1)]
    CORAL, SLATE = extra[1], extra[2]
    PALETTE = [TEAL, NAVY, AMBER, extra[0], CORAL, SLATE]
    FONT = b.get("font") or FONT
    LOGO = trimmed_logo(b["logo_path"]) if b.get("logo_path") else None
    parts = [facts.get("email") or b.get("email"), ("WhatsApp " + (facts.get("whatsapp") or b.get("whatsapp"))) if (facts.get("whatsapp") or b.get("whatsapp")) else "",
             facts.get("website") or facts.get("url") or b.get("website")]
    CONTACT = "   |   ".join(p for p in parts if p)

# ---------------------------------------------------------------- sample content (used when no topic / no key)
SAMPLE = {
  "title": "Competition Management System",
  "subtitle": "Running intercollegiate competitions alongside PlacementHub",
  "slides": [
    {"layout": "agenda", "title": "Agenda", "items": ["Why a competition platform", "How an event runs", "Who does what", "Progress so far", "Roll-out plan"]},
    {"layout": "kpis", "title": "The picture today", "cards": [
      {"value": "5", "label": "Events configured"}, {"value": "56", "label": "Teams registered"},
      {"value": "3", "label": "Colleges taking part"}, {"value": "172", "label": "Prototype screens reviewed"}]},
    {"layout": "process", "title": "How an event runs", "steps": [
      {"title": "Set up", "text": "Organiser adds milestones, rubric and rules"}, {"title": "Register", "text": "College list or self-registration"},
      {"title": "Submit", "text": "Team lead uploads up to 3 versions"}, {"title": "Review", "text": "Organiser reviews earlier stages"},
      {"title": "Finals", "text": "Judges score their own teams"}]},
    {"layout": "hub", "title": "Who does what", "center": "Event", "spokes": [
      "Organiser runs the event", "Students submit as teams", "Judges score the finals", "Faculty guides follow their college", "Sponsor follows results", "SuperAdmin manages accounts"]},
    {"layout": "timeline", "title": "Milestones of a sample event", "events": [
      {"date": "25 Nov", "title": "Business plan brief"}, {"date": "12 Dec", "title": "Deck & supporting files"},
      {"date": "20 Dec", "title": "Evaluator Q&A"}, {"date": "28 Dec", "title": "Finals with judges"}]},
    {"layout": "bar_chart", "title": "Submissions by stage", "categories": ["Brief", "Deck", "Q&A", "Finals"],
      "series": [{"name": "Teams eligible", "values": [24, 18, 18, 18]}, {"name": "Submitted", "values": [21, 7, 0, 0]}]},
    {"layout": "donut", "title": "Students by college", "segments": [
      {"label": "Westbridge", "value": 59}, {"label": "Northfield", "value": 31}, {"label": "Riverside", "value": 22}]},
    {"layout": "comparison", "title": "Before and after", "left": {"title": "Today (manual)", "points": ["Email and spreadsheets", "Judges see every team", "Topics changed informally", "No single view per college"]},
      "right": {"title": "With the platform", "points": ["One portal for every role", "Judges see only their teams", "Topic approval with a reason", "Dashboards for organisers and guides"]}},
    {"layout": "matrix", "title": "What to build first", "x_label": "Effort", "y_label": "Value", "quadrants": [
      {"title": "Quick wins", "text": "Dashboards, rules & help"}, {"title": "Big bets", "text": "Google Meet + Calendar API"},
      {"title": "Fill-ins", "text": "Certificates, surveys"}, {"title": "Later", "text": "PAN, social posts"}]},
    {"layout": "quote", "text": "Judges' time is precious, so they join only the final stage. The organiser reviews everything before it.", "author": "Design decision D28"},
    {"layout": "closing", "title": "Next steps", "points": ["Sign off Requirements v0.5", "Finalise the database design", "Google Meet integration trial", "Start the build"]}]
}

# ---------------------------------------------------------------- NVIDIA NIM call
LAYOUTS = """Return ONLY a JSON object, no markdown, in exactly this shape:
{{"title": str, "subtitle": str, "slides": [ ... ]}}
Each slide is one of these. Choose the layout that fits the content best, in a sensible order. Use agenda, quote and closing
at most once; other layouts may repeat when the content needs it. The last slide must be "closing":
{{"layout":"agenda","title":str,"items":[4-6 short str]}}
{{"layout":"kpis","title":str,"cards":[4 x {{"value":"short number like 42% or 3.2x","label":"2-4 words"}}]}}
{{"layout":"process","title":str,"steps":[4-5 x {{"title":"1-2 words","text":"max 8 words"}}]}}
{{"layout":"hub","title":str,"center":"1-2 words","spokes":[6 x "max 6 words"]}}
{{"layout":"timeline","title":str,"events":[4-5 x {{"date":"short","title":"max 5 words"}}]}}
{{"layout":"bar_chart","title":str,"categories":[3-6 str],"series":[1-2 x {{"name":str,"values":[numbers, one per category]}}]}}
{{"layout":"donut","title":str,"segments":[3-5 x {{"label":str,"value":number}}]}}
{{"layout":"comparison","title":str,"left":{{"title":str,"points":[3-4 x "max 7 words"]}},"right":{{"title":str,"points":[3-4 x "max 7 words"]}}}}
{{"layout":"matrix","title":str,"x_label":str,"y_label":str,"quadrants":[4 x {{"title":"1-3 words","text":"max 8 words"}}]}}
{{"layout":"quote","text":"max 30 words","author":str}}
{{"layout":"closing","title":str,"points":[3-4 x "max 7 words"]}}
Keep every text short: it goes inside shapes."""


def build_prompt(topic, n, inp, notes, mode, audience, tone, facts, brand_name):
    lines = [f"You are a senior presentation designer and business writer. Brand: {brand_name}."]
    if mode == "improve":
        lines.append(f"Below is existing material. Redesign it as a clearer, better structured {n}-slide infographic deck. "
                     "Keep its message, real numbers and names; cut repetition; turn lists into the visual layouts below.")
    else:
        lines.append(f"Write the content for a {n}-slide infographic presentation" + (f" about: {topic}" if topic else " based on the material below") + ".")
    if topic and mode == "improve": lines.append(f"Topic / focus: {topic}")
    if audience: lines.append(f"Audience: {audience}.")
    if tone: lines.append(f"Tone: {tone}.")
    src = kc.describe_input(inp, notes)
    if src: lines.append("\n" + src + "\n")
    if facts:
        lines.append("FACTS (use exactly as written wherever relevant; never invent other dates, numbers, contacts or links):\n"
                     + json.dumps(facts, ensure_ascii=False, indent=1))
    lines.append("Use real numbers from the material or facts when they exist. If you must illustrate, keep numbers plausible "
                 "and do not present them as facts. Do not put contact details on slides; the closing slide adds them.")
    lines.append("")
    return "\n".join(lines) + "\n" + LAYOUTS.replace("{{", "{").replace("}}", "}")


def ask_deck(a, inp, facts, b):
    mode = a.mode if a.mode != "auto" else ("improve" if inp["kind"] in ("deck", "poster") else "new")
    prompt = build_prompt(a.topic, a.slides, inp, a.notes, mode, a.audience, a.tone, facts, b["name"])
    deck, saw = kc.ask_json(prompt, kc.read_key(cfg.key_file(a.key_file)), inp["images"], max_tokens=6000)
    if not isinstance(deck.get("slides"), list) or not deck.get("title"):
        sys.exit("Kimi's reply has no title or slides list; see data\\_last_reply.json")
    deck["_meta"] = {"brand": b["id"], "mode": mode, "input": inp["name"], "topic": a.topic or "", "saw_image": saw, "model": cfg.MODEL}
    return deck

# ---------------------------------------------------------------- drawing helpers
def tb(slide, x, y, w, h, text, size=14, bold=False, color=INK, align=PP_ALIGN.LEFT, anchor=MSO_ANCHOR.TOP):
    box = slide.shapes.add_textbox(x, y, w, h); tf = box.text_frame; tf.word_wrap = True; tf.vertical_anchor = anchor
    tf.margin_left = tf.margin_right = Inches(0.05)
    for i, line in enumerate(str(text).split("\n")):
        p = tf.paragraphs[0] if i == 0 else tf.add_paragraph(); p.alignment = align
        r = p.add_run(); r.text = line; f = r.font; f.size = Pt(size); f.bold = bold; f.color.rgb = color; f.name = FONT
    return box

def shape(slide, kind, x, y, w, h, fill, text="", size=14, color=WHITE, bold=True, line=None):
    s = slide.shapes.add_shape(kind, x, y, w, h)
    s.fill.solid(); s.fill.fore_color.rgb = fill
    if line: s.line.color.rgb = line
    else: s.line.fill.background()
    s.shadow.inherit = False
    if color == WHITE and is_light(fill): color = INK          # e.g. white text on a yellow brand colour
    if text != "":
        tf = s.text_frame; tf.word_wrap = True; tf.vertical_anchor = MSO_ANCHOR.MIDDLE
        for m in ("margin_left", "margin_right"): setattr(tf, m, Inches(0.08))
        for i, line_ in enumerate(str(text).split("\n")):
            p = tf.paragraphs[0] if i == 0 else tf.add_paragraph(); p.alignment = PP_ALIGN.CENTER
            r = p.add_run(); r.text = line_; r.font.size = Pt(size); r.font.bold = bold if i == 0 else False; r.font.color.rgb = color; r.font.name = FONT
    return s

def header(slide, title, n, total):
    shape(slide, MSO_SHAPE.RECTANGLE, 0, 0, Inches(0.18), H, TEAL)
    tb(slide, Inches(0.6), Inches(0.35), Inches(10.4) if LOGO else Inches(11), Inches(0.8), title, 30, True, NAVY)
    shape(slide, MSO_SHAPE.RECTANGLE, Inches(0.62), Inches(1.12), Inches(1.0), Inches(0.06), AMBER)
    tb(slide, Inches(11.6), Inches(6.95), Inches(1.4), Inches(0.35), f"{n} / {total}", 10, False, MUTED, PP_ALIGN.RIGHT)
    add_logo(slide, Inches(11.55), Inches(0.38), Inches(0.5))

def add_logo(slide, x, y, h, right_align=True):
    """Brand logo at height h; with right_align the logo ends at x + 1.3 in (top-right corner)."""
    if not LOGO: return None
    from PIL import Image
    with Image.open(LOGO) as im: ratio = im.width / im.height
    w = int(h * ratio)
    if right_align: x = Inches(12.95) - w
    return slide.shapes.add_picture(LOGO, x, y, w, h)

def blank(prs): return prs.slides.add_slide(prs.slide_layouts[6])

# ---------------------------------------------------------------- layouts
def s_title(prs, d):
    s = blank(prs); shape(s, MSO_SHAPE.RECTANGLE, 0, 0, W, H, NAVY)
    shape(s, MSO_SHAPE.OVAL, Inches(9.2), Inches(-1.6), Inches(6), Inches(6), TEAL)
    shape(s, MSO_SHAPE.OVAL, Inches(10.9), Inches(4.4), Inches(3.6), Inches(3.6), AMBER)
    tb(s, Inches(0.9), Inches(2.4), Inches(8.6), Inches(1.6), d["title"], 44, True, WHITE)
    shape(s, MSO_SHAPE.RECTANGLE, Inches(0.95), Inches(4.05), Inches(1.4), Inches(0.08), AMBER)
    tb(s, Inches(0.9), Inches(4.3), Inches(8.6), Inches(1.0), d.get("subtitle", ""), 20, False, RGBColor(0xD6, 0xE4, 0xF0))
    if LOGO:   # white card so a dark wordmark stays readable on the dark background
        card = shape(s, MSO_SHAPE.ROUNDED_RECTANGLE, Inches(0.9), Inches(0.7), Inches(3.3), Inches(1.05), WHITE)
        pic = add_logo(s, Inches(1.05), Inches(0.82), Inches(0.8), right_align=False)
        if pic.width > Inches(3.0):   # very wide logo: shrink to fit the card
            k = Inches(3.0) / pic.width; pic.width = int(pic.width * k); pic.height = int(pic.height * k)
        card.width = pic.width + Inches(0.3)

def s_agenda(s, d):
    items = d["items"][:6]; top = Inches(1.6); step = Inches(5.2) / len(items)
    for i, it in enumerate(items):
        y = top + step * i
        shape(s, MSO_SHAPE.OVAL, Inches(1.0), y, Inches(0.62), Inches(0.62), PALETTE[i % len(PALETTE)], f"{i + 1:02d}", 14)
        shape(s, MSO_SHAPE.ROUNDED_RECTANGLE, Inches(1.85), y, Inches(9.5), Inches(0.62), LIGHT)
        tb(s, Inches(2.1), y, Inches(9.2), Inches(0.62), it, 18, False, INK, anchor=MSO_ANCHOR.MIDDLE)

def s_kpis(s, d):
    cards = d["cards"][:4]; n = len(cards); gap = Inches(0.35); w = (Inches(12.1) - gap * (n - 1)) / n
    for i, c in enumerate(cards):
        x = Inches(0.6) + (w + gap) * i; col = PALETTE[i % len(PALETTE)]
        shape(s, MSO_SHAPE.ROUNDED_RECTANGLE, x, Inches(2.0), w, Inches(3.6), LIGHT)
        shape(s, MSO_SHAPE.RECTANGLE, x, Inches(2.0), w, Inches(0.14), col)
        v = str(c["value"]); vsize = 54 if len(v) <= 5 else 40 if len(v) <= 8 else 30     # keep the number on one line
        tb(s, x, Inches(2.6), w, Inches(1.5), v, vsize, True, txt(col), PP_ALIGN.CENTER, MSO_ANCHOR.MIDDLE)
        tb(s, x + Inches(0.2), Inches(4.2), w - Inches(0.4), Inches(1.0), c["label"], 18, False, SLATE, PP_ALIGN.CENTER)

def s_process(s, d):
    steps = d["steps"][:5]; n = len(steps); w = Inches(12.2) / n
    for i, st in enumerate(steps):
        x = Inches(0.55) + w * i; col = PALETTE[i % len(PALETTE)]
        shape(s, MSO_SHAPE.CHEVRON if i else MSO_SHAPE.PENTAGON, x, Inches(2.3), w + Inches(0.15), Inches(1.3), col, st["title"], 18)
        shape(s, MSO_SHAPE.OVAL, x + w / 2 - Inches(0.3), Inches(3.95), Inches(0.6), Inches(0.6), WHITE, str(i + 1), 16, txt(col), line=col)
        tb(s, x + Inches(0.15), Inches(4.75), w - Inches(0.2), Inches(1.6), st["text"], 15, False, INK, PP_ALIGN.CENTER)

def s_hub(s, d):
    import math
    cx, cy, r = Inches(6.67), Inches(4.25), Inches(2.25); spokes = d["spokes"][:6]
    for i, sp in enumerate(spokes):
        a = -math.pi / 2 + 2 * math.pi * i / len(spokes)
        x, y = cx + int(r * math.cos(a)), cy + int(r * math.sin(a))
        ln = s.shapes.add_connector(MSO_CONNECTOR.STRAIGHT, cx, cy, x, y); ln.line.color.rgb = RGBColor(0xCB, 0xD5, 0xE1); ln.line.width = Pt(2)
        bw, bh = Inches(2.9), Inches(0.95)
        shape(s, MSO_SHAPE.ROUNDED_RECTANGLE, x - bw / 2, y - bh / 2, bw, bh, PALETTE[i % len(PALETTE)], sp, 14)
    longest = max((len(w_) for w_ in str(d["center"]).split()), default=1)       # fit the longest word on one line
    csize = 20 if longest <= 7 else 14 if longest <= 10 else 11
    c = shape(s, MSO_SHAPE.OVAL, cx - Inches(1.0), cy - Inches(1.0), Inches(2.0), Inches(2.0), NAVY, d["center"], csize)
    c.text_frame.margin_left = c.text_frame.margin_right = Inches(0.02)

def s_timeline(s, d):
    ev = d["events"][:5]; n = len(ev); x0, x1, y = Inches(1.9), Inches(11.4), Inches(4.1)
    shape(s, MSO_SHAPE.RECTANGLE, x0, y - Inches(0.04), x1 - x0, Inches(0.08), RGBColor(0xCB, 0xD5, 0xE1))
    step = (x1 - x0) / (n - 1 if n > 1 else 1)
    for i, e in enumerate(ev):
        x = x0 + step * i; col = PALETTE[i % len(PALETTE)]; up = i % 2 == 0
        shape(s, MSO_SHAPE.OVAL, x - Inches(0.2), y - Inches(0.2), Inches(0.4), Inches(0.4), col)
        by = y - Inches(2.0) if up else y + Inches(0.55)
        shape(s, MSO_SHAPE.ROUNDED_RECTANGLE, x - Inches(1.2), by, Inches(2.4), Inches(1.45), LIGHT)
        shape(s, MSO_SHAPE.RECTANGLE, x - Inches(1.2), by, Inches(2.4), Inches(0.1), col)
        tb(s, x - Inches(1.15), by + Inches(0.15), Inches(2.3), Inches(0.45), e["date"], 16, True, txt(col), PP_ALIGN.CENTER)
        tb(s, x - Inches(1.15), by + Inches(0.6), Inches(2.3), Inches(0.8), e["title"], 14, False, INK, PP_ALIGN.CENTER)

def style_chart(ch, legend=True):
    ch.font.name = FONT; ch.font.size = Pt(14); ch.font.color.rgb = SLATE
    ch.has_title = False; ch.has_legend = legend
    if legend: ch.legend.position = XL_LEGEND_POSITION.BOTTOM; ch.legend.include_in_layout = False

def s_bar(s, d):
    cd = CategoryChartData(); cd.categories = d["categories"]
    for se in d["series"][:2]: cd.add_series(se["name"], [float(v) for v in se["values"]])
    ch = s.shapes.add_chart(XL_CHART_TYPE.COLUMN_CLUSTERED, Inches(1.0), Inches(1.5), Inches(11.4), Inches(5.5), cd).chart
    style_chart(ch, len(d["series"]) > 1)
    ch.value_axis.has_major_gridlines = True; ch.value_axis.major_gridlines.format.line.color.rgb = RGBColor(0xE5, 0xE7, 0xEB)
    ch.value_axis.format.line.fill.background(); ch.category_axis.tick_labels.font.size = Pt(14)
    pl = ch.plots[0]; pl.gap_width = 60; pl.overlap = -10; pl.has_data_labels = True
    pl.data_labels.font.size = Pt(14); pl.data_labels.font.bold = True; pl.data_labels.number_format = '0'; pl.data_labels.number_format_is_linked = False; pl.data_labels.position = XL_LABEL_POSITION.OUTSIDE_END
    for i, se in enumerate(pl.series): se.format.fill.solid(); se.format.fill.fore_color.rgb = [NAVY, TEAL][i % 2]

def s_donut(s, d):
    seg = d["segments"][:5]; total = sum(float(x["value"]) for x in seg) or 1
    cd = CategoryChartData(); cd.categories = [x["label"] for x in seg]; cd.add_series("Share", [float(x["value"]) for x in seg])
    ch = s.shapes.add_chart(XL_CHART_TYPE.DOUGHNUT, Inches(0.6), Inches(1.4), Inches(6.4), Inches(5.6), cd).chart
    style_chart(ch, False)
    for i, pt in enumerate(ch.plots[0].series[0].points): pt.format.fill.solid(); pt.format.fill.fore_color.rgb = PALETTE[i % len(PALETTE)]
    tb(s, Inches(2.8), Inches(3.75), Inches(2.0), Inches(0.9), f"{int(total)}\ntotal", 22, True, NAVY, PP_ALIGN.CENTER, MSO_ANCHOR.MIDDLE)
    for i, x in enumerate(seg):
        y = Inches(2.0) + Inches(0.95) * i; col = PALETTE[i % len(PALETTE)]
        shape(s, MSO_SHAPE.ROUNDED_RECTANGLE, Inches(7.6), y, Inches(0.5), Inches(0.5), col)
        tb(s, Inches(8.3), y - Inches(0.05), Inches(2.6), Inches(0.6), x["label"], 18, False, INK, anchor=MSO_ANCHOR.MIDDLE)
        tb(s, Inches(10.8), y - Inches(0.05), Inches(1.8), Inches(0.6), f"{float(x['value']) / total:.0%}", 20, True, txt(col), PP_ALIGN.RIGHT, MSO_ANCHOR.MIDDLE)

def s_comparison(s, d):
    # crosses only when the left column is a "before / without" column; otherwise both columns get ticks
    neg = bool(re.search(r"\b(today|before|current|manual|without|old|problem|pain|challenge)", d["left"]["title"], re.I))
    for i, side in enumerate([d["left"], d["right"]]):
        x = Inches(0.6) + Inches(6.25) * i; col = [SLATE, TEAL][i]
        shape(s, MSO_SHAPE.ROUNDED_RECTANGLE, x, Inches(1.6), Inches(5.9), Inches(0.85), col, side["title"], 20)
        shape(s, MSO_SHAPE.ROUNDED_RECTANGLE, x, Inches(2.6), Inches(5.9), Inches(4.2), LIGHT)
        for j, pnt in enumerate(side["points"][:4]):
            y = Inches(2.9) + Inches(0.95) * j
            shape(s, MSO_SHAPE.OVAL, x + Inches(0.3), y + Inches(0.08), Inches(0.42), Inches(0.42), col, "✕" if i == 0 and neg else "✓", 12)
            tb(s, x + Inches(0.9), y, Inches(4.8), Inches(0.6), pnt, 17, False, INK, anchor=MSO_ANCHOR.MIDDLE)
    shape(s, MSO_SHAPE.OVAL, Inches(6.25), Inches(1.6), Inches(0.85), Inches(0.85), AMBER, "VS", 14)

def s_matrix(s, d):
    q = d["quadrants"][:4]; x0, y0, cw, chh = Inches(2.6), Inches(1.55), Inches(4.6), Inches(2.5)
    cols = [TEAL, NAVY, AMBER, SLATE]
    for i, qq in enumerate(q):
        x, y = x0 + cw * (i % 2) + Inches(0.08) * (i % 2), y0 + chh * (i // 2) + Inches(0.08) * (i // 2)
        shape(s, MSO_SHAPE.ROUNDED_RECTANGLE, x, y, cw, chh, cols[i], qq["title"] + "\n" + qq["text"], 20)
    tb(s, x0, y0 + chh * 2 + Inches(0.2), cw * 2, Inches(0.4), d.get("x_label", "") + "  →", 14, True, SLATE, PP_ALIGN.CENTER)
    tb(s, Inches(0.6), y0 + chh - Inches(0.25), Inches(1.8), Inches(0.5), "↑  " + d.get("y_label", ""), 14, True, SLATE, PP_ALIGN.RIGHT)

def s_quote(prs, d, n, total):
    s = blank(prs); shape(s, MSO_SHAPE.RECTANGLE, 0, 0, W, H, LIGHT)
    tb(s, Inches(0.9), Inches(0.9), Inches(2), Inches(2), "“", 160, True, TEAL)
    tb(s, Inches(1.6), Inches(2.3), Inches(10.2), Inches(2.6), d["text"], 30, False, NAVY)
    shape(s, MSO_SHAPE.RECTANGLE, Inches(1.65), Inches(5.15), Inches(0.9), Inches(0.06), AMBER)
    tb(s, Inches(1.6), Inches(5.3), Inches(8), Inches(0.5), d.get("author", ""), 16, True, SLATE)
    tb(s, Inches(11.6), Inches(6.95), Inches(1.4), Inches(0.35), f"{n} / {total}", 10, False, MUTED, PP_ALIGN.RIGHT)

def s_closing(prs, d):
    s = blank(prs); shape(s, MSO_SHAPE.RECTANGLE, 0, 0, W, H, NAVY)
    shape(s, MSO_SHAPE.OVAL, Inches(10.6), Inches(5.2), Inches(4.2), Inches(4.2), TEAL)
    tb(s, Inches(0.9), Inches(0.8), Inches(11), Inches(1), d["title"], 40, True, WHITE)
    for i, p in enumerate(d["points"][:4]):
        x = Inches(0.9) + Inches(3.0) * i
        shape(s, MSO_SHAPE.ROUNDED_RECTANGLE, x, Inches(2.6), Inches(2.75), Inches(2.6), WHITE)
        shape(s, MSO_SHAPE.OVAL, x + Inches(0.95), Inches(2.25), Inches(0.8), Inches(0.8), AMBER, str(i + 1), 18, NAVY)
        tb(s, x + Inches(0.2), Inches(3.3), Inches(2.35), Inches(1.7), p, 17, True, NAVY, PP_ALIGN.CENTER, MSO_ANCHOR.MIDDLE)
    tb(s, Inches(0.9), Inches(6.0), Inches(9.5), Inches(0.5), d.get("thanks") or "Thank you", 18, True, RGBColor(0xD6, 0xE4, 0xF0))
    if CONTACT: tb(s, Inches(0.9), Inches(6.5), Inches(9.5), Inches(0.5), CONTACT, 14, False, RGBColor(0xD6, 0xE4, 0xF0))

BODY = {"agenda": s_agenda, "kpis": s_kpis, "process": s_process, "hub": s_hub, "timeline": s_timeline,
        "bar_chart": s_bar, "donut": s_donut, "comparison": s_comparison, "matrix": s_matrix}

def build(deck, path):
    prs = Presentation(); prs.slide_width, prs.slide_height = W, H
    s_title(prs, deck); slides = deck["slides"]; total = len(slides) + 1
    for i, d in enumerate(slides, start=2):
        lay = d.get("layout")
        try:
            if lay == "quote": s_quote(prs, d, i, total)
            elif lay == "closing": s_closing(prs, d)
            elif lay in BODY: s = blank(prs); header(s, d["title"], i, total); BODY[lay](s, d)
            else: print(f"  skipped slide {i}: unknown layout {lay!r}")
        except (KeyError, TypeError, ValueError) as e:
            print(f"  skipped slide {i} ({lay}): the content is missing {e}")
    prs.save(path); return len(prs.slides)

def slug(text):
    s = re.sub(r"[^A-Za-z0-9]+", "_", str(text)).strip("_")
    return (s[:60] or "deck")


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description="Build an infographic PowerPoint in your brand. Content from Kimi (NVIDIA), a saved JSON, or the built-in sample.")
    g = ap.add_argument_group("what to make")
    g.add_argument("--topic", help='topic or focus, e.g. "Campus placement trends 2027"')
    g.add_argument("--input", help="brief or sample: .txt .md .docx .pptx .pdf .png .jpg")
    g.add_argument("--notes", default="", help="extra instructions, or a short description of a poster image")
    g.add_argument("--mode", choices=["auto", "new", "improve"], default="auto",
                   help="new = write from the brief; improve = redesign the sample; auto = improve for .pptx/posters, new otherwise")
    g.add_argument("--slides", type=int, default=11, help="number of content slides to ask for (default 11)")
    g.add_argument("--audience", default="", help='e.g. "college TPOs", "investors", "first-year students"')
    g.add_argument("--tone", default="", help='e.g. "formal", "friendly", "persuasive"')
    g = ap.add_argument_group("brand and facts")
    g.add_argument("--brand", help=f"brand from config.json (default {cfg.CFG.get('default_brand', 'placementhub')}): " + ", ".join(cfg.CFG.get("brands", {})))
    g.add_argument("--facts", help="JSON file with dates, contacts and links to use exactly")
    g = ap.add_argument_group("Kimi and output")
    g.add_argument("--ask", action="store_true", help="ask Kimi using the default key in config.json")
    g.add_argument("--key-file", help='key file {"api_key": "nvapi-..."} (implies --ask); the key is never printed')
    g.add_argument("--from-json", help="redraw from a saved data\\*.json (no API call)")
    g.add_argument("--out", help="output .pptx (default: output\\decks\\<deck title>.pptx)")
    a = ap.parse_args()
    if a.slides < 3 or a.slides > 20: sys.exit("--slides must be between 3 and 20")

    facts = kc.read_facts(a.facts)
    if a.from_json:
        with open(a.from_json, encoding="utf8") as f: deck = json.load(f)
        meta = deck.get("_meta", {})
        facts = facts or meta.get("facts", {})
        b = cfg.brand(a.brand or meta.get("brand"))
    elif a.ask or a.key_file or a.topic or a.input:
        if not (a.topic or a.input or a.notes): sys.exit("Give --topic, --input or --notes so Kimi knows what the deck is about")
        b = cfg.brand(a.brand)
        deck = ask_deck(a, kc.read_input(a.input), facts, b)
        deck["_meta"]["facts"] = facts
    else:
        print("No --topic, --input or --from-json: building the built-in sample (no API call)")
        b = cfg.brand(a.brand); deck = SAMPLE

    apply_brand(b, facts)
    out = a.out or os.path.join(cfg.folder("output_decks"), slug(deck.get("title", "deck")) + ".pptx")
    if not a.from_json and deck is not SAMPLE:
        saved = cfg.saved_json(os.path.splitext(os.path.basename(out))[0] + ".json")
        with open(saved, "w", encoding="utf8") as f: json.dump(deck, f, indent=2, ensure_ascii=False)
        print("Saved content to", saved, "(edit it and redraw with --from-json)")
    try:
        n = build(deck, out)
    except PermissionError:
        sys.exit(f"Cannot write {out}. Is it open in PowerPoint? Close it or use --out with another name.")
    print(f"Saved {out} ({n} slides, brand {b['name']})")
