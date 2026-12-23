"""
Design a social poster (Instagram / WhatsApp) from a brief or a sample poster.

Unlike make_poster.py (fixed winner / event templates), this script reads whatever you give
it — a text brief or an existing poster image — asks Kimi what the theme, content and intent
are, and draws a brand poster to match. Facts you lock in (--facts) or that Kimi extracts
as fields are printed exactly; Kimi only invents layout choice and marketing wording.

Theme, content and intent come from --input (and optional --notes) only — not from an unrelated campaign facts file.

Examples (run from the KimiStudio folder)
  From a written brief:
    python make_design_poster.py --input brief.txt --ask
  Redesign a poster made in another tool (same content, new brand layout — no extra copy):
    python make_design_poster.py --input "input\\CadraThon Code-to-Career Competition Poster.png" --mode redesign --ask
  Story size, with a note about this input:
    python make_design_poster.py --input brief.txt --format story --notes "Instagram story, keep the headline short" --ask
  Redraw a saved design (no API call):
    python make_design_poster.py --from-json data\\design_poster_CadraThon.json --format all

Sizes: square 1080x1080, portrait 1080x1350, story 1080x1920. A caption .txt is saved next to each poster.
"""
import argparse, json, math, os, random, re, sys
from datetime import datetime
import numpy as np
from PIL import Image, ImageDraw, ImageFilter, ImageFont, ImageOps

import kimi_config as cfg
import kimi_common as kc
import poster_compose as pc

FORMATS = {"square": (1080, 1080), "portrait": (1080, 1350), "story": (1080, 1920)}
LAYOUTS = ("hero", "features", "announce", "checklist", "quote", "facts")
FONT_FILES = {"black": "seguibl.ttf", "bold": "segoeuib.ttf", "semi": "seguisb.ttf", "reg": "segoeui.ttf", "light": "segoeuil.ttf"}
WHITE, INK = (255, 255, 255), (20, 14, 36)

LAYOUT_SCHEMA = """Return ONLY a JSON object, no markdown, in exactly this shape:
{"intent": "one of: promote | announce | invite | educate | celebrate | launch | reminder | recruit",
 "theme": "short phrase for the mood / subject, max 6 words",
 "layout": "one of: hero | features | announce | checklist | quote | facts",
 "copy": {
   "kicker": "max 4 words, often CAPS, or empty string",
   "headline": "main title, max 6 words",
   "subhead": "optional second line, max 10 words, or empty string",
   "message": "1-2 short sentences, max 28 words, or empty string",
   "points": [{"title": "max 4 words", "text": "max 12 words"}],
   "cta": "button text, max 4 words, or empty string",
   "qr_label": "max 4 words, or empty string",
   "caption": "Instagram/WhatsApp caption, max 70 words, warm and on-brand",
   "hashtags": [5-8 hashtags]
 },
 "fields": {
   "title": "short name for saving the file, max 6 words",
   "dates": {"label": "value"} or {},
   "fee": "string or empty",
   "website": "string or empty",
   "email": "string or empty",
   "whatsapp": "string or empty",
   "qr": "full https URL for a QR code, or empty string"
 },
 "design": {
   "mood": "one of: bold | calm | festive | tech | academic",
   "headline_case": "upper | title",
   "show_logo": true
 }}
Choose layout by intent:
- hero: launch / invite with one big title and a short pitch
- features: 3-4 benefit or feature points (points required, 3 or 4 items)
- announce: results, news, or a strong single announcement
- checklist: benefits or "what you get" as short titled points
- quote: one powerful line (put it in headline or message); points unused
- facts: dates / fee / contacts matter; use fields.dates and fields.qr when present
points: use 3-4 items for features/checklist; use [] for hero/announce/quote when not needed.
FACTS from the user (if any) override anything you write in fields for the same keys — never invent
dates, contacts, fees or links that are not in the input or the locked facts."""


COMPOSE_SCHEMA = """Design the poster as an ORDERED LIST OF SECTIONS that suits THIS content. Return ONLY a JSON object, no markdown:
{"intent": "promote | announce | invite | educate | celebrate | launch | reminder | recruit",
 "theme": "short phrase for the subject, max 6 words",
 "design": {
   "theme": "light | sunny | dark   (light = white with purple waves; sunny = warm yellow with white cards; dark = deep purple gradient)",
   "header": "banner | centered | left   (banner = big italic title on a purple banner with a yellow tagline strip; centered = big title on the page; left = left-aligned editorial title)",
   "headline_case": "upper | title",
   "mood": "bold | calm | festive | tech | academic   (only matters for the dark theme)",
   "show_logo": true},
 "copy": {
   "kicker": "small line above or below the title, max 6 words, e.g. THE AI PROBLEM-SOLVING CONTEST, or empty",
   "headline": "the event / campaign NAME or main title, max 6 words",
   "subhead": "one tagline sentence, max 14 words, or empty",
   "caption": "WhatsApp / Instagram caption, max 70 words, warm and on-brand",
   "hashtags": [5-8 hashtags]},
 "fields": {"title": "short file name, max 6 words", "website": "", "email": "", "whatsapp": "", "qr": "", "fee": "", "dates": {}},
 "sections": [ ... 4 to 8 sections, in reading order, each one of:
   {"type": "text", "style": "big | normal | quote", "text": "a hook line or a short paragraph"},
   {"type": "steps", "items": [{"icon": "idea", "label": "max 4 words"}]}                    (2-4 items: a journey or process)
   {"type": "prize", "label": "FIRST PRIZE", "amount": "\\u20b910,000", "sub": "optional line"}  (a headline prize / reward)
       several prizes in the material: {"type": "prize", "tiers": [{"label": "1ST PRIZE", "amount": "\\u20b910,000"}, {"label": "2ND PRIZE", "amount": "\\u20b95,000"}]}
       (max 3 tiers; ONLY the prizes the material actually lists, never invent one)
   {"type": "facts", "items": [{"icon": "calendar", "label": "Registration", "value": "7 Jan 27"}]}   (dates, venue, fee, duration; 2-6 items)
   {"type": "cards", "items": [{"icon": "target", "title": "max 4 words", "text": "one short sentence"}]}   (2-4 items: benefits, rules, steps explained)
   {"type": "stats", "items": [{"value": "150+", "label": "real-world topics"}]}            (2-4 big numbers)
   {"type": "chips", "title": "150+ REAL-WORLD TOPICS", "items": ["Water", "Traffic"]}      (a list of topics / tags, ALL of them)
   {"type": "pill", "tag": "FREE", "text": "for college students"}                           (one key highlight)
   {"type": "cta", "text": "REGISTER NOW", "sub": "optional small line under the button"}
   {"type": "contact"}                                                                       (draws e-mail / phone from fields)
   {"type": "qr", "label": "Scan to register"}                                               (only if fields.qr is set) ]}
Icons you may use: idea rocket people trophy medal calendar clock check target chat search star book rupee pin globe mail phone bolt laptop cap.

HOW TO DESIGN
- Pick sections that match what the material actually says. Do NOT follow a fixed recipe; a contest, a workshop, a result
  announcement, a job opening and a thank-you note should look different. Vary theme, header and section order.
- Typical good shapes: contest -> banner header, text hook, steps (the journey), prize, facts (dates), pill (free), cta.
  Learning / awareness -> left or centered header, big text hook, cards, chips (topics), cta.
  Results / news -> centered header, prize or stats, text, cta.
- COMPLETENESS: every fact, number, list item, audience, prize, date, rule and call to action in the material must appear
  in some section (wording may be shortened). Lists of topics go into chips in FULL. Never drop information to save space.
- Ignore placeholders and notes to the designer, e.g. "[link to be added]" or "(mention only ...)": never print them.
- Say each thing ONCE: do not repeat a fact in two sections (e.g. a stat AND a chips title for the same number).
  Keep the poster airy: at most 6 sections after the header, and merge small facts into one facts / pill section.
- Use only the facts given: never invent dates, prices, prizes, contacts or links. If the material says not to mention something, leave it out.
- The website is drawn automatically at the bottom from fields.website; do not add it as a section."""


# ---------------------------------------------------------------- small helpers
def font(kind, size):
    for f in (FONT_FILES.get(kind, "segoeui.ttf"), "segoeuib.ttf", "arial.ttf"):
        p = os.path.join(cfg.asset("fonts_dir"), f)
        if os.path.exists(p): return ImageFont.truetype(p, max(8, int(size)))
    return ImageFont.load_default()


def hexrgb(h, fallback="#3D0066"):
    h = h if isinstance(h, str) and re.fullmatch(r"#[0-9A-Fa-f]{6}", h.strip()) else fallback
    return tuple(int(h.strip()[i:i + 2], 16) for i in (1, 3, 5))


def tint(c, t): return tuple(int(v + (255 - v) * t) for v in c)
def shade(c, t): return tuple(int(v * (1 - t)) for v in c)
def light(c): return 0.299 * c[0] + 0.587 * c[1] + 0.114 * c[2] > 165


def fit(text, kind, size, maxw, minsize=18):
    while size > minsize and font(kind, size).getlength(text) > maxw: size -= 2
    return font(kind, size)


def wrap(text, f, maxw):
    words, lines, cur = str(text).split(), [], ""
    for wd in words:
        t = (cur + " " + wd).strip()
        if f.getlength(t) <= maxw or not cur: cur = t
        else: lines.append(cur); cur = wd
    return lines + ([cur] if cur else [])


def balanced(text, f, maxw, max_lines=2):
    lines = wrap(text, f, maxw)
    if len(lines) != 2: return lines[:max_lines]
    words = str(text).split()
    best = min(range(1, len(words)), key=lambda i: max(f.getlength(" ".join(words[:i])), f.getlength(" ".join(words[i:]))))
    a, b = " ".join(words[:best]), " ".join(words[best:])
    return [a, b] if max(f.getlength(a), f.getlength(b)) <= maxw else lines


def spaced_width(text, f, sp): return sum(f.getlength(ch) for ch in text) + sp * max(0, len(text) - 1)


def spaced(d, cx, y, text, f, fill, sp):
    x = cx - spaced_width(text, f, sp) / 2
    for ch in text: d.text((x, y), ch, font=f, fill=fill); x += f.getlength(ch) + sp


def rmask(w, h, r):
    m = Image.new("L", (w, h), 0); ImageDraw.Draw(m).rounded_rectangle((0, 0, w - 1, h - 1), r, fill=255); return m


def make_qr(data, size):
    from reportlab.graphics.barcode import qr
    from reportlab.graphics.shapes import Drawing
    from reportlab.graphics import renderPDF
    import fitz
    w = qr.QrCodeWidget(data, barLevel="M"); b = w.getBounds(); s = 300.0
    dr = Drawing(s, s, transform=[s / (b[2] - b[0]), 0, 0, s / (b[3] - b[1]), 0, 0]); dr.add(w)
    page = fitz.open("pdf", renderPDF.drawToString(dr))[0]
    pix = page.get_pixmap(matrix=fitz.Matrix(size / page.rect.width, size / page.rect.height), alpha=False)
    return Image.frombytes("RGB", (pix.width, pix.height), pix.samples).convert("L").point(lambda v: 0 if v < 128 else 255).convert("RGB")


def slug(text):
    return re.sub(r"[^A-Za-z0-9]+", "_", str(text)).strip("_")[:50] or "design_poster"


def photo_block(path, w, h, A):
    im = ImageOps.fit(Image.open(path).convert("RGB"), (w, h), Image.LANCZOS, centering=(0.5, 0.4))
    frame = Image.new("RGBA", (w + 16, h + 16), (0, 0, 0, 0))
    frame.paste(Image.new("RGBA", frame.size, A + (255,)), (0, 0), rmask(*frame.size, 40))
    frame.paste(im, (8, 8), rmask(w, h, 34)); return frame


# ---------------------------------------------------------------- background
def background(W, H, P, S, A, mood, seed):
    t = np.linspace(0, 1, H)[:, None]
    if mood == "calm":
        top, bottom = np.array(tint(P, 0.15)), np.array(tint(S, 0.35))
        power = 1.1
    elif mood == "festive":
        top, bottom = np.array(shade(P, 0.15)), np.array(shade(S, 0.05))
        power = 1.5
    elif mood == "tech":
        top, bottom = np.array(shade(P, 0.35)), np.array(S)
        power = 1.2
    elif mood == "academic":
        top, bottom = np.array(shade(P, 0.20)), np.array(tint(S, 0.10))
        power = 1.3
    else:  # bold
        top, bottom = np.array(shade(P, 0.25)), np.array(S)
        power = 1.4
    arr = (top + (bottom - top) * (t ** power))[:, None, :].repeat(W, 1).astype(np.uint8)
    img = Image.fromarray(arr, "RGB").convert("RGBA")
    glow = Image.new("RGBA", (W, H), (0, 0, 0, 0)); g = ImageDraw.Draw(glow)
    g.ellipse((-W * 0.3, H * 0.30, W * 1.3, H * 0.95), fill=S + (110,))
    g.ellipse((W * 0.55, -W * 0.25, W * 1.35, W * 0.45), fill=tint(S, 0.25) + (85,))
    if mood == "festive":
        g.ellipse((-W * 0.2, -H * 0.05, W * 0.55, H * 0.35), fill=A + (70,))
    img = Image.alpha_composite(img, glow.filter(ImageFilter.GaussianBlur(W * 0.12)))
    if mood in ("bold", "festive"):
        conf = Image.new("RGBA", (W, H), (0, 0, 0, 0)); rnd = random.Random(seed)
        for _ in range(55 if mood == "festive" else 40):
            x, y = rnd.random() * W, rnd.random() * H
            if W * 0.14 < x < W * 0.86 and H * 0.10 < y < H * 0.90: continue
            s = rnd.randint(5, 14); col = rnd.choice([A, WHITE, tint(S, 0.4)]) + (rnd.randint(80, 180),)
            piece = Image.new("RGBA", (s * 2, s), col).rotate(rnd.randint(0, 180), expand=True)
            conf.alpha_composite(piece, (int(x), int(y)))
        img = Image.alpha_composite(img, conf)
    return img


def accent_orb(size, A, P):
    """Soft decorative mark when there is no photo / QR — keeps the middle from feeling empty."""
    S = size; L = Image.new("RGBA", (S, S), (0, 0, 0, 0)); cx = cy = S / 2
    rays = Image.new("RGBA", L.size, (0, 0, 0, 0)); r = ImageDraw.Draw(rays)
    for i in range(12):
        a0 = math.radians(i * 30); a1 = a0 + math.radians(10)
        r.polygon([(cx, cy), (cx + S * 0.48 * math.cos(a0), cy + S * 0.48 * math.sin(a0)),
                   (cx + S * 0.48 * math.cos(a1), cy + S * 0.48 * math.sin(a1))], fill=WHITE + (28,))
    L = Image.alpha_composite(L, rays.filter(ImageFilter.GaussianBlur(S * 0.03)))
    d = ImageDraw.Draw(L)
    d.ellipse((S * 0.22, S * 0.22, S * 0.78, S * 0.78), fill=A + (230,))
    d.ellipse((S * 0.32, S * 0.32, S * 0.68, S * 0.68), fill=tint(A, 0.35) + (255,))
    d.ellipse((S * 0.40, S * 0.40, S * 0.60, S * 0.60), fill=WHITE + (255,))
    ring = Image.new("RGBA", L.size, (0, 0, 0, 0))
    ImageDraw.Draw(ring).ellipse((S * 0.12, S * 0.12, S * 0.88, S * 0.88), outline=P + (90,), width=max(3, S // 40))
    return Image.alpha_composite(L, ring)


# ---------------------------------------------------------------- ask Kimi
def resolve_mode(mode, inp):
    """auto: redesign when the input is a poster/image, otherwise new from a brief."""
    if mode != "auto": return mode
    return "redesign" if inp.get("kind") == "poster" else "new"


ASSET_HELP = {
    "cadra_wordmark": 'EXTRA SECTION YOU MAY USE: {"type": "image", "name": "cadra_wordmark", "width": "0.82"} = the ORIGINAL CadraThon title picture: "Cadra" in black and "Thon" in orange, '
                      'with the tagline "Proof of work is the hiring signal." under it (wide, about 3.2:1, on a pale paper-coloured card). When you use it, set design.header to "none" '
                      '(the picture IS the title, so no title text is drawn) and put it FIRST in the list. Do not repeat the tagline anywhere else. Include it once.',
    "cadra_badge": 'EXTRA SECTION YOU MAY USE: {"type": "image", "name": "cadra_badge"} = the round dark "CADRA CERTIFIED / PROOF OF BUILD" seal. '
                   'It is drawn on the top-right corner of the title banner (header "banner") or of the cadra_wordmark picture; it takes no space in the list. Include it once.',
    "cadra_terminal": 'EXTRA SECTION YOU MAY USE: {"type": "image", "name": "cadra_terminal", "width": "0.45"} = a dark "CADRA - BUILD SESSION" terminal window picture '
                      '(wide, about 1.6:1). It is drawn centred; put it right after the hook text / steps and before the cards. Include it once.',
}


def build_prompt(inp, notes, fmt, facts, brand, mode):
    lines = [
        f"You are a social media designer for {brand['name']}.",
        f"Poster size: {fmt} ({FORMATS.get(fmt, FORMATS['portrait'])[0]}x{FORMATS.get(fmt, FORMATS['portrait'])[1]} px).",
    ]
    if mode == "redesign":
        lines += [
            "REDESIGN mode: the SAMPLE POSTER below was made in another tool.",
            "Restyle it as a cleaner Instagram/WhatsApp poster in this brand.",
            "Keep the SAME content that appears on the sample. Do not add slogans, points, benefits,",
            "dates, fees, contacts, QR links, CTAs or claims that are not already on the sample.",
            "You may shorten wording slightly so it fits, and choose a better layout — but invent nothing new.",
            "If a field is not on the sample, leave it as an empty string or [].",
            "The caption may restate only what is already on the poster; hashtags may use the brand and topic names already present.",
        ]
    else:
        lines += [
            "Read the material below. Infer its theme, content and intent, then design ONE Instagram/WhatsApp poster.",
            "Do not invent dates, fees, emails, phone numbers, websites or QR links. Copy those only from the material or FACTS.",
            "Prefer the brand voice: clear, confident, useful for students and colleges.",
        ]
    # In redesign, notes are layout/size hints only — fold that into describe_input still, but label them
    note_block = notes
    if mode == "redesign" and notes:
        note_block = "LAYOUT / FORMAT NOTES ONLY (do not treat as new content to put on the poster):\n" + notes
    src = kc.describe_input(inp, note_block)
    if src: lines.append("\n" + src + "\n")
    else: lines.append("\nNo sample file was attached; design from the notes / facts only.\n")
    if facts:
        lines.append("LOCKED FACTS (print exactly; never change or invent alternatives):\n"
                     + json.dumps(facts, ensure_ascii=False, indent=1))
    lines.append(COMPOSE_SCHEMA)
    for nm, hp in ASSET_HELP.items():                    # ready-made pictures: only offered when the notes name them
        if nm in ((notes or "") + " " + (inp.get("text") or "")): lines.append(hp)
    return "\n".join(lines)


def normalize_spec(raw, locked_facts, brand, inp_name, saw_image, mode="new"):
    """Clean Kimi's reply into a drawable spec; locked facts always win."""
    layout = str(raw.get("layout", "hero")).lower().strip()
    if layout not in LAYOUTS: layout = "hero"
    intent = str(raw.get("intent", "promote")).lower().strip()
    theme = str(raw.get("theme", "")).strip() or intent
    cp_in = raw.get("copy") if isinstance(raw.get("copy"), dict) else {}
    fl_in = raw.get("fields") if isinstance(raw.get("fields"), dict) else {}
    des_in = raw.get("design") if isinstance(raw.get("design"), dict) else {}

    points = []
    for p in (cp_in.get("points") or []):
        if not isinstance(p, dict): continue
        title, text = str(p.get("title", "")).strip(), str(p.get("text", "")).strip()
        if title or text: points.append({"title": title, "text": text})
    if layout in ("features", "checklist") and len(points) < 2:
        # degrade gracefully rather than drawing an empty grid
        layout = "hero"

    dates = fl_in.get("dates") if isinstance(fl_in.get("dates"), dict) else {}
    fields = {
        "title": str(fl_in.get("title") or cp_in.get("headline") or theme or "poster").strip(),
        "dates": {str(k): str(v) for k, v in dates.items() if str(v).strip()},
        "fee": str(fl_in.get("fee") or "").strip(),
        "website": str(fl_in.get("website") or "").strip(),
        "email": str(fl_in.get("email") or "").strip(),
        "whatsapp": str(fl_in.get("whatsapp") or "").strip(),
        "qr": str(fl_in.get("qr") or "").strip(),
    }
    for k, v in locked_facts.items():
        if k == "dates" and isinstance(v, dict):
            fields["dates"] = {str(a): str(b) for a, b in v.items() if str(b).strip()}
        elif isinstance(v, str) and v.strip():
            fields[k] = v.strip()
        elif k in ("website", "email", "whatsapp", "qr", "fee", "title") and v:
            fields[k] = str(v).strip()

    # brand contacts only for new designs; redesign must not inject contacts absent from the sample
    if mode != "redesign":
        for k in ("website", "email", "whatsapp"):
            if not fields.get(k) and brand.get(k): fields[k] = brand[k]

    mood = str(des_in.get("mood", "bold")).lower().strip()
    if mood not in ("bold", "calm", "festive", "tech", "academic"): mood = "bold"
    hcase = str(des_in.get("headline_case", "title")).lower().strip()
    if hcase not in ("upper", "title"): hcase = "title"
    show_logo = des_in.get("show_logo", True)
    if not isinstance(show_logo, bool): show_logo = True

    copy = {
        "kicker": str(cp_in.get("kicker") or "").strip(),
        "headline": str(cp_in.get("headline") or fields["title"] or brand["name"]).strip(),
        "subhead": str(cp_in.get("subhead") or "").strip(),
        "message": str(cp_in.get("message") or "").strip(),
        "points": points,
        "cta": str(cp_in.get("cta") or "").strip(),
        "qr_label": str(cp_in.get("qr_label") or "").strip(),
        "caption": str(cp_in.get("caption") or "").strip(),
        "hashtags": [str(t).strip() for t in (cp_in.get("hashtags") or []) if str(t).strip()][:10],
    }
    sections = clean_sections(raw.get("sections"))
    # a stats block that only repeats a number already in a chips title (e.g. "150+") is redundant: drop it
    chip_titles = " ".join(s.get("title", "") for s in sections if s["type"] == "chips").lower()
    sections = [s for s in sections if not (s["type"] == "stats" and chip_titles and all(
        str(i.get("value", "")).lower() in chip_titles for i in s.get("items", []) if isinstance(i, dict)))]
    # contacts the user locked in with --facts must be on the poster: add the icon row if the model left it out
    if (locked_facts.get("email") or locked_facts.get("whatsapp")) and not any(s["type"] == "contact" for s in sections):
        pos = next((i for i, s in enumerate(sections) if s["type"] == "cta"), len(sections))
        sections.insert(pos + 1 if pos < len(sections) else pos, {"type": "contact"})
    th = str(des_in.get("theme", "light")).lower().strip()
    if th not in pc.THEMES: th = "light"
    hd = str(des_in.get("header", "banner")).lower().strip()
    if hd not in pc.HEADERS: hd = "banner"
    return {
        "intent": intent, "theme": theme, "layout": layout,
        "fields": fields, "copy": copy,
        "design": {"mood": mood, "headline_case": hcase, "show_logo": show_logo, "theme": th, "header": hd},
        "sections": sections,
        "_meta": {"brand": brand["id"], "input": inp_name, "mode": mode, "saw_image": saw_image, "model": cfg.MODEL, "kimi": True},
    }


def clean_sections(raw):
    """Keep only well-formed sections of known types, with string values."""
    out = []
    for s in (raw if isinstance(raw, list) else []):
        if not isinstance(s, dict) or str(s.get("type", "")).lower() not in pc.SECTION_TYPES: continue
        t = str(s["type"]).lower(); n = {"type": t}
        for k, v in s.items():
            if k == "type": continue
            if k in ("items", "tiers") and isinstance(v, list):
                n[k] = [({a: str(b).strip() for a, b in i.items()} if isinstance(i, dict) else str(i).strip()) for i in v if i]
            elif isinstance(v, (str, int, float)): n[k] = str(v).strip()
        out.append(n)
    return out


def _strings(o):
    if isinstance(o, str): yield o
    elif isinstance(o, dict):
        for v in o.values(): yield from _strings(v)
    elif isinstance(o, (list, tuple)):
        for v in o: yield from _strings(v)


def coverage_report(spec, source_text):
    """Compare the brief with what is on the poster: numbers / links must be there, words should mostly be there."""
    on_poster = " ".join(_strings({"c": {k: v for k, v in spec["copy"].items() if k not in ("caption", "hashtags")},
                                   "s": spec.get("sections", []), "f": spec["fields"]})).lower()
    src = re.sub(r"[#*_<>\[\]]", " ", source_text)
    norm = lambda s: re.sub(r"[^a-z0-9\u20b9.@/:]+", "", s.lower())
    flat = norm(on_poster)
    nums = sorted(set(re.findall(r"[\u20b9$]?\d[\d,.]*\+?", src)) | set(re.findall(r"(?:https?://|www\.)\S+", src)))
    miss_nums = [n.strip(".,") for n in nums if n.strip(".,") and norm(n.strip(".,")) not in flat]
    stop = {"about", "which", "their", "there", "these", "those", "would", "could", "should", "please", "where", "while", "being", "other", "after"}
    words = sorted({w for w in re.findall(r"[A-Za-z]{6,}", src.lower()) if w not in stop})
    miss_words = [w for w in words if w not in on_poster]
    pct = 100 * (1 - len(miss_words) / max(1, len(words)))
    print(f"  content check: {pct:.0f}% of the brief's key words are on the poster")
    if miss_nums: print("    numbers / links NOT on the poster: " + ", ".join(miss_nums))
    if miss_words: print("    words not found (may just be reworded): " + ", ".join(miss_words[:25]))
    return pct, miss_nums, miss_words


def ask_design(inp, notes, fmt, facts, brand, key, mode="new"):
    prompt = build_prompt(inp, notes, fmt, facts, brand, mode)
    raw, saw = kc.ask_json(prompt, key, inp["images"], max_tokens=4500, temperature=0.55)
    if not isinstance(raw, dict):
        sys.exit("Kimi did not return a JSON object; see data\\_last_reply.json")
    return normalize_spec(raw, facts, brand, inp.get("name", ""), saw, mode=mode)


def default_from_text(inp, facts, brand):
    """Offline fallback when --ask is not used: build a simple hero poster from the brief text."""
    text = (inp.get("text") or "").strip()
    lines = [ln.strip() for ln in text.splitlines() if ln.strip()]
    headline = lines[0][:60] if lines else (facts.get("event") or facts.get("title") or brand["name"])
    message = " ".join(lines[1:4])[:180] if len(lines) > 1 else "Details in the caption."
    fields = {
        "title": str(facts.get("title") or facts.get("event") or headline)[:60],
        "dates": facts.get("dates") if isinstance(facts.get("dates"), dict) else {},
        "fee": str(facts.get("fee") or "").strip(),
        "website": str(facts.get("website") or brand.get("website") or "").strip(),
        "email": str(facts.get("email") or brand.get("email") or "").strip(),
        "whatsapp": str(facts.get("whatsapp") or brand.get("whatsapp") or "").strip(),
        "qr": str(facts.get("qr") or "").strip(),
    }
    layout = "facts" if fields["dates"] else "hero"
    return {
        "intent": "promote", "theme": "from brief", "layout": layout,
        "fields": fields,
        "copy": {
            "kicker": "NOW OPEN" if layout == "facts" else "ANNOUNCEMENT",
            "headline": headline, "subhead": "", "message": message, "points": [],
            "cta": "Learn more", "qr_label": "Scan for details",
            "caption": message, "hashtags": [f"#{brand['name'].replace(' ', '')}"],
        },
        "design": {"mood": "bold", "headline_case": "title", "show_logo": True},
        "_meta": {"brand": brand["id"], "input": inp.get("name", ""), "saw_image": False, "kimi": False},
    }


# ---------------------------------------------------------------- layout / render
def render(spec, fmt, brand, photo=None):
    if spec.get("sections"):                       # composed poster: sections chosen to fit the content
        return pc.render_composed(spec, fmt, brand, photo, dark_bg=background)
    W, H = FORMATS[fmt]
    f, cp = spec["fields"], spec["copy"]
    des = spec.get("design") or {}
    layout = spec.get("layout", "hero")
    mood = des.get("mood", "bold")
    hcase = des.get("headline_case", "title")
    P, S, A = hexrgb(brand["primary"]), hexrgb(brand["secondary"]), hexrgb(brand["accent"])
    on_accent = INK if light(A) else WHITE
    M = int(W * 0.08); CW = W - 2 * M
    logo = None
    if des.get("show_logo", True) and brand.get("logo_path"):
        logo = Image.open(kc.trimmed_logo(brand["logo_path"])).convert("RGBA")

    head = cp.get("headline") or f.get("title") or brand["name"]
    if hcase == "upper": head = head.upper()

    for k in [x / 100 for x in range(115 if fmt == "story" else 100, 55, -5)]:
        blocks = []

        if logo:
            lh = int(70 * k); lw = int(logo.width * lh / logo.height)
            if lw > CW * 0.6: lw = int(CW * 0.6); lh = int(logo.height * lw / logo.width)
            def _logo(img, d, y, lw=lw, lh=lh):
                cw_, ch_ = lw + 56, lh + 34; x = (W - cw_) // 2
                img.paste(Image.new("RGBA", (cw_, ch_), WHITE + (255,)), (x, y), rmask(cw_, ch_, ch_ // 2))
                img.alpha_composite(logo.resize((lw, lh), Image.LANCZOS), (x + 28, y + 17))
            blocks.append((lh + 34, _logo))

        if cp.get("kicker"):
            fk = font("bold", 28 * k); sp = int(7 * k); kt = cp["kicker"].upper()
            while spaced_width(kt, fk, sp) > CW and fk.size > 14: fk = font("bold", fk.size - 2)
            blocks.append((int(fk.size * 1.3), lambda img, d, y, fk=fk, sp=sp, kt=kt: spaced(d, W / 2, y, kt, fk, A, sp)))

        size = (100 if layout == "quote" else 92) * k
        while True:
            fh = font("black", size); full = wrap(head, fh, CW)
            if (len(full) <= 2 and all(fh.getlength(x) <= CW for x in full)) or size <= 28: break
            size -= 3
        hl = balanced(head, fh, CW) if len(full) == 2 else full[:2]
        blocks.append((int(fh.size * 1.12 * len(hl)),
                       lambda img, d, y, fh=fh, hl=hl: [d.text((W / 2, y + i * fh.size * 1.12), ln, font=fh, fill=WHITE, anchor="mt") for i, ln in enumerate(hl)]))

        if cp.get("subhead"):
            fs = font("semi", 36 * k); sl = wrap(cp["subhead"], fs, CW)[:2]
            blocks.append((int(fs.size * 1.25 * len(sl)),
                           lambda img, d, y, fs=fs, sl=sl: [d.text((W / 2, y + i * fs.size * 1.25), ln, font=fs, fill=tint(S, 0.75), anchor="mt") for i, ln in enumerate(sl)]))

        if layout == "announce" and (cp.get("cta") or f.get("fee")):
            badge = (cp.get("cta") or f.get("fee") or "").upper()
            fr = fit(badge, "black", 36 * k, CW - 120)
            pw = int(fr.getlength(badge) + 90 * k); ph = int(fr.size * 1.75)
            def _pill(img, d, y, fr=fr, pw=pw, ph=ph, badge=badge):
                x = (W - pw) // 2; d.rounded_rectangle((x, y, x + pw, y + ph), ph // 2, fill=A)
                d.text((W / 2, y + ph / 2), badge, font=fr, fill=on_accent, anchor="mm")
            blocks.append((ph, _pill))

        if layout in ("features", "checklist") and cp.get("points"):
            pts = cp["points"][:4]
            if layout == "features":
                cols = 2 if len(pts) >= 4 else min(2, len(pts))
                rows = (len(pts) + cols - 1) // cols
                gap_x, gap_y = int(18 * k), int(16 * k)
                card_w = (CW - gap_x * (cols - 1)) // cols
                # cards grow to fit their text (up to 5 lines) instead of silently cutting it after 2 lines
                fb = font("reg", 22 * k)
                wraps = [wrap(p["text"], fb, card_w - 36)[:5] if p.get("text") else [] for p in pts]
                nlines = max([len(w_) for w_ in wraps] + [2])
                card_h = max(int(118 * k), int(18 * k) + int(28 * k) + 10 + int(nlines * fb.size * 1.25) + int(18 * k))
                def _feats(img, d, y, pts=pts, cols=cols, card_w=card_w, card_h=card_h, gap_x=gap_x, gap_y=gap_y, k=k, wraps=wraps):
                    for i, p in enumerate(pts):
                        r, c = divmod(i, cols)
                        x = M + c * (card_w + gap_x); yy = y + r * (card_h + gap_y)
                        card = Image.new("RGBA", (card_w, card_h), WHITE + (38,))
                        img.alpha_composite(Image.composite(card, Image.new("RGBA", (card_w, card_h), (0, 0, 0, 0)), rmask(card_w, card_h, 22)), (x, yy))
                        ft = fit(p["title"] or "·", "black", 28 * k, card_w - 36)
                        d.text((x + 18, yy + int(18 * k)), p["title"] or "·", font=ft, fill=A)
                        if p.get("text"):
                            fb = font("reg", 22 * k); bl = wraps[i]
                            for j, ln in enumerate(bl):
                                d.text((x + 18, yy + int(18 * k) + ft.size + 10 + j * int(fb.size * 1.25)), ln, font=fb, fill=WHITE)
                blocks.append((rows * (card_h + gap_y) - gap_y, _feats))
            else:
                row_h = int(72 * k)
                def _checks(img, d, y, pts=pts, row_h=row_h, k=k):
                    for i, p in enumerate(pts):
                        yy = y + i * (row_h + int(12 * k))
                        row = Image.new("RGBA", (CW, row_h), WHITE + (34,))
                        img.alpha_composite(Image.composite(row, Image.new("RGBA", (CW, row_h), (0, 0, 0, 0)), rmask(CW, row_h, row_h // 2)), (M, yy))
                        d.ellipse((M + 18, yy + row_h / 2 - 12, M + 42, yy + row_h / 2 + 12), fill=A)
                        d.text((M + 30, yy + row_h / 2), "✓", font=font("bold", 22 * k), fill=on_accent, anchor="mm")
                        line = (p["title"] + (" — " + p["text"] if p.get("text") else "")).strip(" —")
                        fl = fit(line, "semi", 28 * k, CW - 90)
                        d.text((M + 58, yy + row_h / 2), line, font=fl, fill=WHITE, anchor="lm")
                blocks.append((len(pts) * (row_h + int(12 * k)) - int(12 * k), _checks))

        if layout == "facts" or (f.get("dates") and layout in ("hero", "announce")):
            dates = f.get("dates") or {}
            if isinstance(dates, dict) and dates:
                fl, fv = font("semi", 28 * k), font("black", 30 * k); rh = int(72 * k)
                def _dates(img, d, y, fl=fl, fv=fv, rh=rh, dates=dates, k=k):
                    for i, (lab, val) in enumerate(dates.items()):
                        yy = y + i * (rh + int(12 * k))
                        row = Image.new("RGBA", (CW, rh), WHITE + (34,))
                        img.alpha_composite(Image.composite(row, Image.new("RGBA", (CW, rh), (0, 0, 0, 0)), rmask(CW, rh, rh // 2)), (M, yy))
                        d.text((M + 28, yy + rh / 2), str(lab), font=fl, fill=WHITE, anchor="lm")
                        d.text((M + CW - 28, yy + rh / 2), str(val), font=fv, fill=A, anchor="rm")
                blocks.append((len(dates) * (rh + int(12 * k)) - int(12 * k), _dates))
            if f.get("fee") and layout == "facts":
                ff = fit(f["fee"], "bold", 32 * k, CW)
                blocks.append((int(ff.size * 1.3), lambda img, d, y, ff=ff: d.text((W / 2, y), f["fee"], font=ff, fill=WHITE, anchor="mt")))

        if cp.get("message") and layout != "quote":
            fm = font("semi" if layout == "hero" else "light", 32 * k)
            ml = wrap(cp["message"], fm, CW * 0.95)[:3]
            blocks.append((int(fm.size * 1.28 * len(ml)),
                           lambda img, d, y, fm=fm, ml=ml: [d.text((W / 2, y + i * fm.size * 1.28), ln, font=fm, fill=tint(S, 0.85), anchor="mt") for i, ln in enumerate(ml)]))
        elif layout == "quote" and cp.get("message"):
            fm = font("light", 36 * k); ml = wrap('"' + cp["message"].strip('"') + '"', fm, CW * 0.9)[:4]
            blocks.append((int(fm.size * 1.3 * len(ml)),
                           lambda img, d, y, fm=fm, ml=ml: [d.text((W / 2, y + i * fm.size * 1.3), ln, font=fm, fill=WHITE, anchor="mt") for i, ln in enumerate(ml)]))

        need_visual = bool(photo) or bool(f.get("qr")) or layout in ("hero", "announce", "quote")
        if need_visual:
            blocks.append(("VISUAL", None))

        if cp.get("cta") and layout not in ("announce",):
            label = cp["cta"].upper()
            fcta = fit(label, "black", 38 * k, CW - 120)
            cw2 = int(fcta.getlength(label) + 110 * k); chh = int(fcta.size * 1.8)
            def _cta(img, d, y, fcta=fcta, cw2=cw2, chh=chh, label=label):
                x = (W - cw2) // 2; d.rounded_rectangle((x, y, x + cw2, y + chh), chh // 2, fill=A)
                d.text((W / 2, y + chh / 2), label, font=fcta, fill=on_accent, anchor="mm")
            blocks.append((chh, _cta))

        foot = "   |   ".join(x for x in (
            f.get("website"), f.get("email"),
            ("WhatsApp " + f["whatsapp"]) if f.get("whatsapp") else "",
        ) if x)
        if foot:
            ffo = fit(foot, "reg", 24 * k, CW)
            blocks.append((int(ffo.size * 1.4), lambda img, d, y, ffo=ffo: d.text((W / 2, y), foot, font=ffo, fill=tint(S, 0.7), anchor="mt")))

        gap = int(24 * k) if fmt != "story" else int(36 * k)
        fixed = sum(h for h, _ in blocks if h != "VISUAL") + gap * (len(blocks) - 1)
        top = int(H * 0.05); bottom = int(H * 0.045)
        visual_h = H - top - bottom - fixed
        min_v = int(H * (0.12 if f.get("qr") else 0.10))
        if "VISUAL" not in [h for h, _ in blocks]:
            if fixed + top + bottom <= H or k <= 0.6: break
        elif visual_h >= min_v or k <= 0.6:
            break

    seed = len((f.get("title") or "") + (cp.get("headline") or "") + theme_seed(spec))
    img = background(W, H, P, S, A, mood, seed); d = ImageDraw.Draw(img)
    y = top
    if not any(h == "VISUAL" for h, _ in blocks) and len(blocks) > 1:
        # no visual block to absorb spare height: loosen the gaps a little and centre the stack vertically
        extra = H - top - bottom - fixed
        if extra > 0:
            add = min(extra // (len(blocks) - 1), int(gap * 1.2)); gap += add
            y = top + (extra - add * (len(blocks) - 1)) // 2
    for h, fn in blocks:
        if h == "VISUAL":
            vh = max(visual_h, 50)
            if f.get("qr"):
                qs = min(int(vh * 0.72), int(W * 0.36))
                lab = (cp.get("qr_label") or "Scan for details").upper()
                fq = fit(lab, "bold", 24 * k, CW * 0.6)
                cardw = int(max(qs, fq.getlength(lab)) + 48)
                cardh = qs + 36 + int(fq.size * 1.5)
                cx0 = (W - cardw) // 2; cy0 = y + (vh - cardh) // 2
                d.rounded_rectangle((cx0, cy0, cx0 + cardw, cy0 + cardh), 24, fill=WHITE)
                img.paste(make_qr(f["qr"], qs), ((W - qs) // 2, cy0 + 18))
                d.text((W / 2, cy0 + qs + 26), lab, font=fq, fill=P, anchor="mt")
            elif photo:
                ph_h = vh - 12; ph_w = min(CW, int(ph_h * 1.35))
                fr = photo_block(photo, ph_w, ph_h, A)
                img.alpha_composite(fr, ((W - fr.width) // 2, y + (vh - fr.height) // 2))
            else:
                orb = accent_orb(int(min(vh * 0.9, W * 0.42)), A, P)
                img.alpha_composite(orb, ((W - orb.width) // 2, y + (vh - orb.height) // 2))
            y += vh + gap; d = ImageDraw.Draw(img); continue
        fn(img, d, y); y += h + gap
    return img.convert("RGB")


def theme_seed(spec):
    return str(spec.get("theme", "")) + str(spec.get("intent", ""))


def _nvidia_defaults():
    cfg.PROVIDER = "nvidia"
    cfg.NIM_URL = cfg.CFG.get("nvidia", {}).get("api_url", "https://integrate.api.nvidia.com/v1/chat/completions")
    cfg.MODEL = cfg.CFG.get("nvidia", {}).get("model", "moonshotai/kimi-k3.1-pro")


def _activate_deepseek():
    path = cfg.DEEPSEEK_FILE
    if not os.path.exists(path):
        sys.exit(f"DeepSeek key file not found: {path}")
    with open(path, encoding="utf-8-sig") as fh:
        d = json.load(fh)
    cfg.PROVIDER = "deepseek"
    cfg.NIM_URL = d.get("base_url", "https://api.deepseek.com").rstrip("/") + "/chat/completions"
    cfg.MODEL = (cfg.CFG.get("deepseek") or {}).get("model") or d.get("model") or "deepseek-chat"
    print(f"  provider: DeepSeek ({cfg.MODEL})")
    return path


def _pick_nvidia_key(given=None):
    """Random keyN.json from keys_dir (or --key-file / default)."""
    if given:
        return cfg.key_file(given)
    keys_dir = cfg.CFG.get("nvidia", {}).get("keys_dir") or ""
    if not os.path.isabs(keys_dir):
        keys_dir = os.path.normpath(os.path.join(cfg.TOOLS_DIR, keys_dir))
    candidates = []
    if keys_dir and os.path.isdir(keys_dir):
        candidates = sorted(
            os.path.join(keys_dir, n) for n in os.listdir(keys_dir)
            if re.fullmatch(r"key\d+\.json", n, re.I)
        )
    if not candidates:
        path = cfg.key_file(None)
        print(f"  using key file: {os.path.basename(path)} (default; no keyN.json found to randomise)")
        return path
    # cfg.key_file(None) already randomises and prints when PROVIDER is nvidia — avoid a double pick
    path = random.choice(candidates)
    print(f"  using key file: {os.path.basename(path)} (random)")
    return path


def pick_provider_and_key(given=None, has_images=False):
    """Choose DeepSeek or Kimi (NVIDIA). Respects --provider deepseek and --key-file.

    With no explicit DeepSeek provider: randomly pick DeepSeek or Kimi for text briefs.
    Poster images need vision, so those runs stay on Kimi (DeepSeek is text-only).
    """
    if given:
        if "deepseek" in os.path.basename(given).lower():
            return _activate_deepseek()
        _nvidia_defaults()
        with open(given, encoding="utf-8-sig") as fh:            # 2026-12-22: a key file may name its own endpoint
            kd = json.load(fh)                                   # (DeepInfra paid key: same Kimi, other address)
        if kd.get("api_url"):
            cfg.NIM_URL, cfg.MODEL = kd["api_url"], kd.get("model") or cfg.MODEL
            print(f"  provider: Kimi on {kd.get('provider', 'custom endpoint')} ({cfg.MODEL})")
        else:
            print(f"  provider: Kimi on NVIDIA ({cfg.MODEL})")
        return cfg.key_file(given)

    # User forced DeepSeek on the command line (--provider deepseek, stripped by kimi_config)
    if cfg.PROVIDER == "deepseek":
        return _activate_deepseek()

    # User forced Kimi on the command line (--provider nvidia): no coin-flip
    if cfg.PROVIDER_FORCED:
        _nvidia_defaults()
        print(f"  provider: Kimi on NVIDIA ({cfg.MODEL}) (--provider nvidia)")
        return _pick_nvidia_key(None)

    deepseek_ok = os.path.exists(cfg.DEEPSEEK_FILE)
    # Images: Kimi only. Text: coin-flip between DeepSeek and Kimi when DeepSeek is available.
    use_deepseek = deepseek_ok and (not has_images) and (random.choice([True, False]))
    if use_deepseek:
        return _activate_deepseek()
    _nvidia_defaults()
    print(f"  provider: Kimi on NVIDIA ({cfg.MODEL})")
    return _pick_nvidia_key(None)


# ---------------------------------------------------------------- main
if __name__ == "__main__":
    ap = argparse.ArgumentParser(
        description="Design an Instagram / WhatsApp poster from a text brief or a sample poster (any theme / intent).")
    g = ap.add_argument_group("what to make")
    g.add_argument("--ref", action="append", help="reference picture shown to the model (repeat for more); sent in the order given, after any --input picture")
    g.add_argument("--input", help="brief or sample poster: .txt .md .docx .pdf .png .jpg .jpeg .webp")
    g.add_argument("--mode", choices=["auto", "new", "redesign"], default="auto",
                   help="new = from a brief; redesign = restyle a poster from another tool with the same content, nothing added; "
                        "auto (default) = redesign for poster images, new for text briefs")
    g.add_argument("--format", choices=list(FORMATS) + ["all"], default="portrait",
                   help="square 1080x1080, portrait 1080x1350, story 1080x1920, or all (default portrait)")
    g.add_argument("--notes", default="", help="extra instructions about this input (tone, audience, emphasis); "
                   "in redesign mode these are layout/format hints only, not new content")
    g.add_argument("--facts", help="optional: lock dates/contacts/qr that belong to THIS input only (not another campaign)")
    g.add_argument("--photo", help="optional photo (.jpg/.png) for the middle of the poster")
    g = ap.add_argument_group("wording overrides (always win over Kimi)")
    g.add_argument("--kicker"); g.add_argument("--headline"); g.add_argument("--subhead")
    g.add_argument("--message"); g.add_argument("--cta")
    g = ap.add_argument_group("brand, Kimi and output")
    g.add_argument("--brand", help="brand from config.json: " + ", ".join(cfg.CFG.get("brands", {})))
    g.add_argument("--ask", action="store_true",
                   help="ask DeepSeek or Kimi to interpret the input and design the poster (random provider for text; Kimi for images)")
    g.add_argument("--key-file", help="specific key file (implies --ask). deepseek.json forces DeepSeek; keyN.json forces Kimi on NVIDIA")
    g.add_argument("--from-json", help="redraw a saved data\\design_poster_*.json (no API call)")
    g.add_argument("--out", help="output path without size suffix (default output\\posters\\design_<title>)")
    a = ap.parse_args()

    if a.from_json:
        with open(a.from_json, encoding="utf8") as fh: spec = json.load(fh)
        b = cfg.brand(a.brand or spec.get("_meta", {}).get("brand"))
    else:
        if not a.input and not a.notes and not a.facts:
            sys.exit("Give --input (poster or text), and/or --notes / --facts. Or redraw with --from-json.")
        b = cfg.brand(a.brand)
        inp = kc.read_input(a.input)
        for r_ in (a.ref or []):                          # extra reference pictures, sent to the model after the --input pictures, in this order
            if not os.path.exists(r_): sys.exit(f"--ref file not found: {r_}")
            inp["images"] = list(inp.get("images") or []) + list(kc.read_input(r_).get("images") or [])
        mode = resolve_mode(a.mode, inp)
        if mode == "redesign":
            if not a.input:
                sys.exit("--mode redesign needs --input pointing at the poster from the other tool (.png .jpg .pdf …)")
            if inp.get("kind") != "poster" and not inp.get("images"):
                sys.exit("--mode redesign expects a poster image or PDF from another tool, not a text-only brief. "
                         "Use --mode new for a written brief.")
        facts = {k: v for k, v in kc.read_facts(a.facts).items() if isinstance(v, (str, dict, int, float))}
        # normalise numeric-looking facts to strings for the footer
        for k in list(facts):
            if isinstance(facts[k], (int, float)): facts[k] = str(facts[k])
        if a.ask or a.key_file:
            if not a.input and not a.notes and not facts:
                sys.exit("--ask needs --input, --notes or --facts so Kimi has something to design from")
            print(f"  mode: {mode}")
            key_path = pick_provider_and_key(a.key_file, has_images=bool(inp.get("images")))
            spec = ask_design(inp, a.notes, a.format if a.format != "all" else "portrait",
                              facts, b, kc.read_key(key_path), mode=mode)
            meta = spec.setdefault("_meta", {})
            meta["key_file"] = os.path.basename(key_path)
            meta["provider"] = cfg.PROVIDER
            meta["model"] = cfg.MODEL
            if inp.get("text"): coverage_report(spec, inp["text"])
        else:
            if mode == "redesign" or (inp.get("kind") == "poster" and not inp.get("text")):
                sys.exit("Redesigning a poster needs --ask (or --key-file) so Kimi can read the sample. "
                         "Without --ask, use a .txt/.md brief with --mode new, or redraw with --from-json.")
            print("  no --ask: building a simple hero/facts poster from the text (no API call)")
            spec = default_from_text(inp, facts, b)

    for k in ("kicker", "headline", "subhead", "message", "cta"):
        if getattr(a, k): spec["copy"][k] = getattr(a, k)
    if a.photo and not os.path.exists(a.photo): sys.exit(f"Photo not found: {a.photo}")

    name = slug(spec["fields"].get("title") or spec["copy"].get("headline") or "poster")
    # HH-MM so each run keeps prior files for comparison (colon is not allowed in Windows names)
    stamp = datetime.now().strftime("%H-%M")
    base = a.out or os.path.join(cfg.folder("output_posters"), "design_" + name)
    base = f"{base}_{stamp}"; os.makedirs(os.path.dirname(os.path.abspath(base)), exist_ok=True)
    if not a.from_json:
        saved = cfg.saved_json(f"design_poster_{slug(os.path.basename(a.out)) if a.out else name}_{stamp}.json")
        with open(saved, "w", encoding="utf8") as fh: json.dump(spec, fh, indent=2, ensure_ascii=False)
        print("Saved design to", saved, "(edit it and redraw with --from-json)")

    for fmt in (FORMATS if a.format == "all" else [a.format]):
        out = f"{base}_{fmt}.png"
        try:
            render(spec, fmt, b, a.photo).save(out, optimize=True)
        except PermissionError:
            sys.exit(f"Cannot write {out}. Is it open in another program?")
        print(f"Saved {out} ({FORMATS[fmt][0]}x{FORMATS[fmt][1]})  layout={spec.get('layout')} intent={spec.get('intent')}")
    cap = spec["copy"].get("caption", ""); tags = " ".join(spec["copy"].get("hashtags", []))
    if cap or tags:
        with open(base + "_caption.txt", "w", encoding="utf8") as fh:
            fh.write((cap + "\n\n" + tags).strip() + "\n")
        print("Saved caption", base + "_caption.txt")
