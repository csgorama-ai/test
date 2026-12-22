"""
Certificate redesign: NVIDIA NIM (Kimi) reviews the current PlacementHub certificate and proposes better wording
and design choices; this script draws the certificate (A4 landscape PDF + PNG preview) from those choices.

  python make_cert.py --key-file path\\to\\key1.json      -> ask Kimi, save kimi_cert.json, draw the certificate
  python make_cert.py --from-json kimi_cert.json         -> redraw from saved choices (no API call)

The key is read from the file and never printed. Only a text description of the certificate is sent to NVIDIA.
"""
import argparse, json, math, os, re, sys, time, urllib.request, urllib.error
from reportlab.lib.colors import HexColor, Color, white
from reportlab.lib.pagesizes import A4, landscape
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.pdfgen import canvas
from reportlab.graphics.barcode import qr
from reportlab.graphics.shapes import Drawing
from reportlab.graphics import renderPDF

import kimi_config as cfg
import kimi_common as kc
NIM_URL, MODEL = cfg.NIM_URL, cfg.MODEL   # set in config.json
_PH = cfg.CFG.get("brands", {}).get("placementhub", {})
VERIFY_URL = _PH.get("verify_url", "https://placementhub.online/verify/{id}")      # QR target; {id} = certificate ID
VERIFY_SHOWN = re.sub(r"^https?://", "", VERIFY_URL.split("{id}")[0]).rstrip("/")   # printed in the verify line
FONTS = {"Serif": "georgia.ttf", "Serif-B": "georgiab.ttf", "Serif-I": "georgiai.ttf", "Sans": "segoeui.ttf", "Sans-B": "segoeuib.ttf",
         "Sans-L": "segoeuil.ttf", "Sans-SL": "segoeuisl.ttf", "Script": "gabriola.ttf", "Script2": "MTCORSVA.TTF"}
for k, f in FONTS.items(): pdfmetrics.registerFont(TTFont(k, os.path.join(cfg.asset("fonts_dir"), f)))

CURRENT = """Current certificate (A4 landscape, PDF):
- Dark navy outer band with a fine diamond pattern; white inner card; double frame lines in blue/violet; thin concentric arcs in each corner with small diamonds.
- Top centre: PlacementHub logo (violet-blue rounded 'P' with graduation cap, wordmark 'PlacementHub' with 'Hub' in violet).
- Title 'CERTIFICATE OF ACHIEVEMENT' in bold serif capitals, widely spaced, navy; small divider with a diamond.
- 'This certificate is proudly presented to' (light italic sans).
- '[STUDENT NAME]' large serif italic over a long blue line.
- '[ P O S I T I O N  /  R A N K ]' spaced bold serif in violet.
- 'For outstanding achievement and winning performance in the' / 'Inter-College Business Plan / Business Case Competition' (bold violet serif) / 'Organised by PlacementHub.'
- 'For demonstrating creativity, entrepreneurial thinking, problem-solving abilities and the confidence to present innovative business ideas.'
- Two small fields: COMPETITION DATE [DATE], COLLEGE [COLLEGE NAME].
- Bottom: two signature lines ([AUTHORISED SIGNATORY NAME] / PLACEMENTHUB and [ORGANISING COMMITTEE / EVENT COORDINATOR] / PLACEMENTHUB) with a violet-and-navy rosette seal in the centre: star, 'PLACEMENTHUB' and 'WINNER' around it, two ribbon tails.
- Fonts: Poppins (sans), Lora / serif. Colours: navy #0B0F3A, blue #1D2FB8, violet #6D3AF0.
It is used for winners of student competitions run on the PlacementHub Competition Management System (teams of students; events have a name, a date, a rank such as Winner / Runner-up / Finalist)."""

PROMPT = CURRENT + """

You are a senior certificate and brand designer. The certificate is already good. Propose a BETTER version that
keeps the PlacementHub brand. Think about hierarchy, prestige (winners), verifiability, team events, and wording.

Return ONLY a JSON object, no markdown:
{"critique": [5 short points: what to keep or improve],
 "wording": {"title": str, "rank_label": "e.g. WINNER", "presented_to": str, "achievement_line": str,
             "competition": "use [EVENT NAME] placeholder or a generic name", "organised_by": str,
             "citation": "max 30 words", "team_line": "e.g. as a member of team [TEAM NAME]",
             "field1_label": str, "field2_label": str, "field3_label": str,
             "sign1_title": str, "sign2_title": str, "verify_line": "max 12 words"},
 "design": {"primary": "#hex dark brand colour", "accent": "#hex brand accent", "metal": "#hex gold or champagne for prestige",
            "paper": "#hex near-white background",
            "name_font": "script | serif_italic", "title_style": "serif_caps | sans_caps",
            "rank_display": "ribbon | pill | text", "frame": "double_line | corner_ornaments | guilloche",
            "seal": "gold_rosette | brand_rosette",
            "extras": ["certificate_id", "qr_verify", "team_line", "watermark_logo"] (choose any)},
 "rationale": "max 60 words"}"""

# ---------------------------------------------------------------- variants
# Applied on top of the saved design (or Kimi's reply), so every variant keeps the same layout and brand.
# Winners keep the gold; the participant variant uses the brand violet so gold stays special.
VARIANTS = {
    "winner": {"wording": {"title": "CERTIFICATE OF ACHIEVEMENT", "rank_label": "WINNER",
                           "achievement_line": "in recognition of outstanding achievement and distinguished performance in"},
               "design": {"metal": "#C8A96A", "seal": "gold_rosette", "no_verify": True}},
    "runner-up": {"wording": {"title": "CERTIFICATE OF ACHIEVEMENT", "rank_label": "RUNNER-UP",
                              "achievement_line": "in recognition of excellent performance and a well-earned place in"},
                  "design": {"metal": "#C8A96A", "seal": "gold_rosette", "no_verify": True}},
    "finalist": {"wording": {"title": "CERTIFICATE OF MERIT", "rank_label": "FINALIST",
                             "achievement_line": "in recognition of reaching the final round of"},
                 "design": {"metal": "#B9BFCB", "seal": "gold_rosette", "no_verify": True}},
    "participant": {"wording": {"title": "CERTIFICATE OF PARTICIPATION", "rank_label": "PARTICIPANT",
                                "presented_to": "Proudly presented to",
                                "achievement_line": "for active participation and commendable effort in",
                                "citation": "For taking up the challenge with curiosity and commitment, and for developing and presenting "
                                            "an original business idea."},
                    "design": {"metal": "#A994F2", "seal": "brand_rosette", "rank_display": "pill", "no_verify": True, "label_r": 34.34}},
}


def apply_variant(spec, variant, keep_wording=False):
    """Overlay a variant. keep_wording=True keeps Kimi's own wording (used when Kimi wrote it for this variant)."""
    v = VARIANTS[variant]; spec = json.loads(json.dumps(spec))
    if not keep_wording: spec.setdefault("wording", {}).update(v["wording"])
    else: spec.setdefault("wording", {})["rank_label"] = v["wording"]["rank_label"]
    spec.setdefault("design", {}).update(v["design"]); spec["_variant"] = variant
    return spec


def ask_kimi(key, variant):
    extra = "" if variant == "winner" else (f"\n\nThis request is for the {variant.upper()} version of the certificate (same layout and brand). "
             f"Write wording that suits a {variant}: warm and respectful, without claiming a win. Set rank_label to \"{variant.upper()}\".")
    spec, _ = kc.ask_json(PROMPT + extra, key, max_tokens=4000, temperature=0.5)
    if not isinstance(spec.get("wording"), dict) or not isinstance(spec.get("design"), dict):
        sys.exit("Kimi's reply has no wording/design; see data\\_last_reply.json")
    return spec

# ---------------------------------------------------------------- drawing
W, H = landscape(A4)
def col(h, fallback):
    return HexColor(h) if isinstance(h, str) and re.fullmatch(r"#[0-9A-Fa-f]{6}", h.strip()) else HexColor(fallback)
def mix(c, t):  # tint towards white
    return Color(c.red + (1 - c.red) * t, c.green + (1 - c.green) * t, c.blue + (1 - c.blue) * t)

def spaced(c, txt, x, y, font, size, cs=0, color=None):
    if color: c.setFillColor(color)
    w = pdfmetrics.stringWidth(txt, font, size) + cs * (len(txt) - 1)
    t = c.beginText(x - w / 2, y); t.setFont(font, size); t.setCharSpace(cs); t.textOut(txt); t.setCharSpace(0); c.drawText(t)
    return w

def fit(txt, font, size, maxw):
    while size > 8 and pdfmetrics.stringWidth(txt, font, size) > maxw: size -= 0.5
    return size

def wrap(txt, font, size, maxw):
    words, lines, cur = txt.split(), [], ""
    for wd in words:
        t = (cur + " " + wd).strip()
        if pdfmetrics.stringWidth(t, font, size) <= maxw: cur = t
        else: lines.append(cur); cur = wd
    return lines + [cur] if cur else lines

def star(c, cx, cy, r1, r2, n=5, rot=90):
    p = c.beginPath()
    for i in range(n * 2):
        r = r1 if i % 2 == 0 else r2; a = math.radians(rot + 180 * i / n)
        (p.moveTo if i == 0 else p.lineTo)(cx + r * math.cos(a), cy + r * math.sin(a))
    p.close(); return p

def arc_text(c, txt, cx, cy, r, font, size, start, top=True, color=white):
    c.setFillColor(color); c.setFont(font, size)
    span = sum(pdfmetrics.stringWidth(ch, font, size) for ch in txt) / r
    a = start + span / 2 if top else start - span / 2
    for ch in txt:
        w = pdfmetrics.stringWidth(ch, font, size) / r
        mid = a - w / 2 if top else a + w / 2
        c.saveState(); c.translate(cx + r * math.cos(mid), cy + r * math.sin(mid))
        c.rotate(math.degrees(mid) - 90 if top else math.degrees(mid) + 90); c.drawCentredString(0, 0, ch); c.restoreState()
        a = a - w if top else a + w

def seal(c, cx, cy, D, label):
    metal, primary, accent = D["metal"], D["primary"], D["accent"]
    gold = D["seal"] != "brand_rosette"; outer, inner = (metal, mix(metal, -0.0)) if gold else (accent, primary)
    # ribbon tails
    for sgn, cc in ((-1, primary), (1, accent)):
        p = c.beginPath(); x0 = cx + sgn * 6
        p.moveTo(x0 - 13, cy - 20); p.lineTo(x0 + 13, cy - 20); p.lineTo(x0 + 13 + sgn * 8, cy - 78); p.lineTo(x0 + sgn * 6, cy - 68); p.lineTo(x0 - 13 + sgn * 8, cy - 78); p.close()
        c.setFillColor(cc); c.drawPath(p, stroke=0, fill=1)
    c.setFillColor(outer); c.drawPath(star(c, cx, cy, 52, 46, 28, 0), stroke=0, fill=1)
    c.setFillColor(primary); c.circle(cx, cy, 42, stroke=0, fill=1)
    c.setStrokeColor(metal if gold else white); c.setLineWidth(1.2); c.circle(cx, cy, 38, stroke=1, fill=0); c.setLineWidth(0.6); c.circle(cx, cy, 26, stroke=1, fill=0)
    c.setFillColor(metal if gold else white); c.drawPath(star(c, cx, cy + 1, 15, 6.5), stroke=0, fill=1)
    arc_text(c, "PLACEMENTHUB", cx, cy, 30.5, "Sans-B", 6.2, math.pi / 2, True, metal if gold else white)
    # Bottom word (WINNER / PARTICIPANT ...): on the lower arc the letters hang INWARD from the baseline, so the baseline must sit one
    # cap-height further out. That puts the word in the same radial band as PLACEMENTHUB, clear of the inner circle (r 26).
    cap_top, cap_bot = 0.70 * 6.2, 0.70 * 6.6                                                   # cap height of Segoe UI Bold = 0.70 em
    r_bottom = D.get("label_r") or (30.5 + cap_top / 2 + cap_bot / 2)                           # same mid-band radius as the top word (participant seal: measured on the approved iLEAD certificate)
    arc_text(c, label.upper()[:14], cx, cy, r_bottom, "Sans-B", 6.6, -math.pi / 2, False, metal if gold else white)

def position_text(p):
    """"2nd" -> "2ND POSITION"; anything else the user typed (e.g. "Joint 2nd place") is printed in capitals as given."""
    p = (p or "").strip()
    if not p: return ""
    return p.upper() + " POSITION" if re.fullmatch(r"\d+\s*(st|nd|rd|th)", p, re.I) else p.upper()

PLACEHOLDERS = {"name": "[STUDENT NAME]", "team": "[TEAM NAME]", "event": "[EVENT NAME]", "date": "[DATE]",
                "college": "[COLLEGE NAME]", "cert_id": "PH-[YEAR]-[NNNNN]"}


def fill(text, f):
    """Replace [EVENT NAME], [TEAM NAME], ... in Kimi's wording with real values when they are given."""
    for k, ph in PLACEHOLDERS.items():
        if f.get(k): text = text.replace(ph, f[k])
    return text


def draw_team_line(c, template, f, cx, y, accent):
    """Prefix in muted grey; team name gets a light accent wash so it stands apart as the variable."""
    team = (f.get("team") or "").strip() or PLACEHOLDERS["team"]
    if "[TEAM NAME]" in template:
        before, after = template.split("[TEAM NAME]", 1)
        prefix, suffix = fill(before, f), fill(after, f)
    else:
        filled = fill(template, f)
        if team and team in filled:
            i = filled.rfind(team)
            prefix, suffix = filled[:i], filled[i + len(team):]
        else:
            c.setFillColor(HexColor("#4B5563")); c.setFont("Sans", 10.5); c.drawCentredString(cx, y, filled)
            return
    size, pf, tf = 10.5, "Sans", "Sans-B"
    pw = pdfmetrics.stringWidth(prefix, pf, size)
    tw = pdfmetrics.stringWidth(team, tf, size)
    sw = pdfmetrics.stringWidth(suffix, pf, size) if suffix else 0
    pad_x, pad_y = 4.5, 2.2
    total = pw + tw + 2 * pad_x + sw
    x = cx - total / 2
    c.setFillColor(HexColor("#4B5563")); c.setFont(pf, size); c.drawString(x, y, prefix)
    x += pw
    c.setFillColor(mix(accent, 0.88))
    c.roundRect(x, y - pad_y - 0.5, tw + 2 * pad_x, size + 2 * pad_y, 3.5, stroke=0, fill=1)
    c.setFillColor(accent); c.setFont(tf, size); c.drawString(x + pad_x, y, team)
    if suffix:
        c.setFillColor(HexColor("#4B5563")); c.setFont(pf, size); c.drawString(x + tw + 2 * pad_x, y, suffix)


def draw(spec, out_pdf, logo, rows):
    """Draw one page per row (a row is a dict of name/team/event/date/college/cert_id/rank) into one PDF."""
    c = canvas.Canvas(out_pdf, pagesize=(W, H))
    c.setTitle("PlacementHub Certificate - " + spec["wording"].get("rank_label", "Winner").title()); c.setAuthor("PlacementHub")
    for f in rows: draw_page(c, spec, logo, f)
    c.save()


def draw_page(c, spec, logo, f):
    w, d = dict(spec["wording"]), spec["design"]
    if f.get("rank"): w["rank_label"] = f["rank"]
    D = {"primary": col(d.get("primary"), "#0B0F3A"), "accent": col(d.get("accent"), "#6D3AF0"), "metal": col(d.get("metal"), "#C9A24A"),
         "paper": col(d.get("paper"), "#FFFDF8"), "seal": d.get("seal", "gold_rosette"), "label_r": d.get("label_r")}
    P, A, M = D["primary"], D["accent"], D["metal"]; ext = set(d.get("extras", []))
    cert_id = f.get("cert_id") or PLACEHOLDERS["cert_id"]
    # outer band with a fine diagonal pattern
    c.setFillColor(P); c.rect(0, 0, W, H, stroke=0, fill=1)
    c.setStrokeColor(mix(P, 0.12)); c.setLineWidth(0.4)
    for i in range(-int(H), int(W), 9): c.line(i, 0, i + H, H); c.line(i + H, 0, i, H)
    m = 26; c.setFillColor(D["paper"]); c.rect(m, m, W - 2 * m, H - 2 * m, stroke=0, fill=1)
    # guilloche waves (very light) behind the body
    if d.get("frame") == "guilloche":
        c.setLineWidth(0.35)
        for k in range(14):
            c.setStrokeColor(mix(A, 0.86 + 0.008 * (k % 5))); p = c.beginPath(); y0 = 150 + k * 3.2
            for x in range(m, int(W - m) + 1, 4):
                y = y0 + 18 * math.sin(x / 38 + k * 0.45) * math.sin(x / 210)
                (p.moveTo if x == m else p.lineTo)(x, y)
            c.drawPath(p, stroke=1, fill=0)
    # watermark: big faint star mark
    if "watermark_logo" in ext:
        c.saveState(); c.setFillColor(mix(A, 0.975)); c.drawPath(star(c, W / 2, H / 2 + 5, 120, 50), stroke=0, fill=1); c.restoreState()
    # frames
    c.setStrokeColor(M); c.setLineWidth(2.2); c.rect(m + 10, m + 10, W - 2 * m - 20, H - 2 * m - 20)
    c.setStrokeColor(A); c.setLineWidth(0.7); c.rect(m + 15, m + 15, W - 2 * m - 30, H - 2 * m - 30)
    if d.get("frame") in ("corner_ornaments", "guilloche", None):
        for (x, y, sx, sy) in ((m + 15, m + 15, 1, 1), (W - m - 15, m + 15, -1, 1), (m + 15, H - m - 15, 1, -1), (W - m - 15, H - m - 15, -1, -1)):
            c.setStrokeColor(M); c.setLineWidth(1.6); c.line(x + sx * 8, y + sy * 8, x + sx * 58, y + sy * 8); c.line(x + sx * 8, y + sy * 8, x + sx * 8, y + sy * 58)
            c.setLineWidth(0.6); c.setStrokeColor(A); c.line(x + sx * 14, y + sy * 14, x + sx * 40, y + sy * 14); c.line(x + sx * 14, y + sy * 14, x + sx * 14, y + sy * 40)
            c.setFillColor(M); c.saveState(); c.translate(x + sx * 8, y + sy * 8); c.rotate(45); c.rect(-3.2, -3.2, 6.4, 6.4, stroke=0, fill=1); c.restoreState()
    # logo
    lw = 190; lh = lw * 415 / 1637; c.drawImage(logo, W / 2 - lw / 2, H - 64 - lh, lw, lh, mask="auto")
    y = H - 64 - lh - 44
    # title
    title = w.get("title", "Certificate of Achievement").upper()
    if d.get("title_style") == "sans_caps": spaced(c, title, W / 2, y, "Sans-B", fit(title, "Sans-B", 28, 620), 5, P)
    else: spaced(c, title, W / 2, y, "Serif-B", fit(title, "Serif-B", 30, 620), 4.5, P)
    # rank
    rank = w.get("rank_label", "WINNER").upper(); seal_label = rank; y -= 30
    pos = position_text(f.get("position")); pos_style = d.get("position_style", "pill")
    if pos and pos_style == "pill": rank = f"{rank} \u00b7 {pos}"                      # e.g. WINNER · 2ND POSITION (the seal keeps just WINNER)
    rd = d.get("rank_display", "ribbon")
    if rd == "text": spaced(c, rank, W / 2, y - 6, "Serif-B", 14, 6, A)
    else:
        tw = pdfmetrics.stringWidth(rank, "Sans-B", 12) + 6 * (len(rank) - 1) + 44; x0 = W / 2 - tw / 2; h = 22
        if rd == "ribbon":
            for sgn in (-1, 1):
                ex = x0 if sgn < 0 else x0 + tw; p = c.beginPath()
                p.moveTo(ex, y - 12); p.lineTo(ex + sgn * 22, y - 12); p.lineTo(ex + sgn * 14, y - 12 + h / 2); p.lineTo(ex + sgn * 22, y - 12 + h); p.lineTo(ex, y - 12 + h); p.close()
                c.setFillColor(mix(M, -0.0) if False else Color(M.red * .78, M.green * .78, M.blue * .78)); c.drawPath(p, stroke=0, fill=1)
            c.setFillColor(M); c.rect(x0, y - 9, tw, h, stroke=0, fill=1)
        else:
            c.setFillColor(M); c.roundRect(x0, y - 9, tw, h, 11, stroke=0, fill=1)
        spaced(c, rank, W / 2, y - 2.5, "Sans-B", 12, 6, P)
    # presented to + name
    y -= 34; c.setFillColor(HexColor("#4B5563")); c.setFont("Serif-I", 12.5); c.drawCentredString(W / 2, y, w.get("presented_to", "This certificate is proudly presented to"))
    y -= 44; nm = f.get("name") or PLACEHOLDERS["name"]
    nf, ns = ("Script", 50) if d.get("name_font", "script") == "script" else ("Serif-I", 42)
    c.setFillColor(P); c.setFont(nf, fit(nm, nf, ns, 600)); c.drawCentredString(W / 2, y, nm)     # long names shrink to fit
    y -= 13; c.setStrokeColor(M); c.setLineWidth(1.2); c.line(W / 2 - 230, y, W / 2 + 230, y)
    c.setFillColor(M); c.saveState(); c.translate(W / 2, y); c.rotate(45); c.rect(-3, -3, 6, 6, stroke=0, fill=1); c.restoreState()
    # team line
    # shown when the design asks for it; skipped for a real person with no team (individual entry)
    if "team_line" in ext and w.get("team_line") and not (f.get("name") and not f.get("team")):
        y -= 16
        draw_team_line(c, w["team_line"], f, W / 2, y, A)
    # achievement + competition
    y -= 19; c.setFillColor(HexColor("#374151")); c.setFont("Sans-L", 11); c.drawCentredString(W / 2, y, f"for outstanding achievement and securing {pos.lower()} in" if pos and pos_style == "line" else w.get("achievement_line", ""))
    y -= 23; comp = fill(w.get("competition", "[EVENT NAME]"), f); c.setFillColor(A); s = fit(comp, "Serif-B", 20, 600); c.setFont("Serif-B", s); c.drawCentredString(W / 2, y, comp)
    y -= 15; c.setFillColor(P); c.setFont("Sans-SL", 10); c.drawCentredString(W / 2, y, w.get("organised_by", "Organised by PlacementHub"))
    y -= 19; c.setFillColor(HexColor("#4B5563"))
    for ln in wrap(w.get("citation", ""), "Serif-I", 10.5, 560)[:2]: c.setFont("Serif-I", 10.5); c.drawCentredString(W / 2, y, ln); y -= 13.5
    # fields row
    fy = 172; labels = [w.get("field1_label", "Date"), w.get("field2_label", "College"), w.get("field3_label", "Certificate ID")]
    vals = [f.get("date") or PLACEHOLDERS["date"], f.get("college") or PLACEHOLDERS["college"], cert_id]
    xs = [W / 2 - 250, W / 2 + 250] if "certificate_id" not in ext else [W / 2 - 280, W / 2 - 110, W / 2 + 250]
    if "certificate_id" not in ext: labels, vals = labels[:2], vals[:2]
    else: xs = [W / 2 - 215, W / 2 + 215, None]
    for i, (lab, val) in enumerate(zip(labels, vals)):
        if xs[i] is None: continue
        spaced(c, lab.upper(), xs[i], fy, "Sans-B", 7.5, 2, A); c.setFillColor(P)
        if i == 1 and len(val) > 28:                      # a long college name wraps onto up to 3 lines at full size instead of shrinking
            c.setFont("Sans", 11)
            for j, ln in enumerate(wrap(val, "Sans", 11, 200)[:3]): c.drawCentredString(xs[i], fy - 15 - j * 13.2, ln)
        else:
            c.setFont("Sans", fit(val, "Sans", 11, 230)); c.drawCentredString(xs[i], fy - 15, val)
    # signatures
    sy = 92
    for x, ttl, who in ((W / 2 - 200, f.get("sign1_title") or w.get("sign1_title", "Authorised Signatory"), f.get("sign1")),
                        (W / 2 + 200, f.get("sign2_title") or w.get("sign2_title", "Event Coordinator"), f.get("sign2"))):
        c.setStrokeColor(P); c.setLineWidth(0.9); c.line(x - 95, sy + 18, x + 95, sy + 18)
        who = who or "[NAME]"; c.setFillColor(P); c.setFont("Sans-B", fit(who, "Sans-B", 11.4, 185)); c.drawCentredString(x, sy + 5, who)    # 11.4 pt = 9.5 pt + 20%
        spaced(c, ttl.upper(), x, sy - 8, "Sans", fit(ttl.upper(), "Sans", 7, 175), 1.2, A)
    # seal
    seal(c, W / 2, 140, D, seal_label)
    # certificate id + QR (bottom corners inside the frame); left off the certificates that carry "no_verify"
    if "certificate_id" in ext and not d.get("no_verify"):
        c.setFillColor(HexColor("#6B7280")); c.setFont("Sans-B", 7); c.drawString(m + 80, m + 30, w.get("field3_label", "Certificate ID").upper() + ":  " + cert_id)
    if "qr_verify" in ext and not d.get("no_verify"):
        q = qr.QrCodeWidget(VERIFY_URL.replace("{id}", cert_id.replace("[", "").replace("]", ""))); b = q.getBounds(); s = 46
        dr = Drawing(s, s, transform=[s / (b[2] - b[0]), 0, 0, s / (b[3] - b[1]), 0, 0]); q.barFillColor = P; dr.add(q)
        renderPDF.draw(dr, c, W - m - 36 - s, m + 36)
        c.setFillColor(HexColor("#6B7280")); c.setFont("Sans", 7); c.drawString(m + 80, m + 20, fill(w.get("verify_line", "Scan the QR code to verify this certificate."), f).replace("[VERIFY URL]", VERIFY_SHOWN))
    c.showPage()

CSV_COLUMNS = ("name", "team", "event", "date", "college", "cert_id", "rank", "position")


def read_names(path):
    """CSV with a header row. Column names (any case): name, team, event, date, college, cert_id, rank. Only 'name' is required."""
    import csv
    if not os.path.exists(path): sys.exit(f"Names file not found: {path}")
    with open(path, encoding="utf-8-sig", newline="") as fh:     # utf-8-sig: works with CSVs saved from Excel
        rd = csv.DictReader(fh)
        heads = {h.strip().lower().replace(" ", "_"): h for h in (rd.fieldnames or [])}
        if "name" not in heads: sys.exit(f"{path} needs a 'name' column. Columns found: {', '.join(rd.fieldnames or [])}")
        rows = []
        for r in rd:
            row = {k: (r.get(heads[k]) or "").strip() for k in CSV_COLUMNS if k in heads}
            if row.get("name"): rows.append(row)
    if not rows: sys.exit(f"No names found in {path}")
    return rows


def safe(text):
    return re.sub(r"[^A-Za-z0-9]+", "_", text).strip("_")[:60] or "certificate"


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description="PlacementHub certificate (A4 landscape PDF + PNG preview): winner, runner-up, finalist or participant.")
    g = ap.add_argument_group("design")
    g.add_argument("--variant", choices=list(VARIANTS), default="winner", help="certificate type (default winner)")
    g.add_argument("--from-json", help="saved design to redraw (default data\\kimi_cert.json); no API call")
    g.add_argument("--ask", action="store_true", help="ask Kimi for new wording/design for this variant (default key from config.json)")
    g.add_argument("--key-file", help="key file to use with --ask")
    g = ap.add_argument_group("details (leave out to keep the [PLACEHOLDERS])")
    g.add_argument("--names", help="CSV: name, team, event, date, college, cert_id, rank (one certificate per row)")
    g.add_argument("--name"); g.add_argument("--team"); g.add_argument("--event"); g.add_argument("--date")
    g.add_argument("--college"); g.add_argument("--cert-id", dest="cert_id"); g.add_argument("--rank", help="override the rank label, e.g. \"2ND RUNNER-UP\"")
    g.add_argument("--position", help="position won, e.g. 2nd. Printed on the certificate (see --position-style)")
    g.add_argument("--position-style", dest="position_style", choices=["pill", "line"], default="pill", help="pill = WINNER · 2ND POSITION in the rank pill; line = WINNER pill and the position in the sentence above the event name")
    g.add_argument("--sign1", help="name under the left signature line"); g.add_argument("--sign2", help="name under the right signature line")
    g.add_argument("--sign1-title", dest="sign1_title", help="role under the left name (default AUTHORISED SIGNATORY · PLACEMENTHUB)")
    g.add_argument("--sign2-title", dest="sign2_title", help="role under the right name, e.g. FACULTY COORDINATOR")
    g = ap.add_argument_group("output")
    g.add_argument("--out", help="output PDF (default output\\certificates\\PlacementHub_Certificate_<variant>.pdf)")
    g.add_argument("--no-split", action="store_true", help="with --names: only the combined PDF, not one PDF per person")
    g.add_argument("--dpi", type=int, default=110, help="resolution of the PNG preview (default 110; use 300 for print size)")
    a = ap.parse_args()

    if a.key_file or a.ask:
        spec = apply_variant(ask_kimi(kc.read_key(cfg.key_file(a.key_file)), a.variant), a.variant, keep_wording=True)
        saved = cfg.saved_json(f"kimi_cert_{a.variant}.json")
        with open(saved, "w", encoding="utf8") as fh: json.dump(spec, fh, indent=2, ensure_ascii=False)
        print("Saved", saved, "(redraw later with --from-json)")
    else:
        src = a.from_json or cfg.saved_json("kimi_cert.json")
        if not os.path.exists(src): sys.exit(f"Saved design not found: {src}. Use --ask to get one from Kimi.")
        with open(src, encoding="utf8") as fh: spec = json.load(fh)
        # a design saved for this variant keeps its own wording; the base (winner) design gets the variant overlay
        spec = apply_variant(spec, a.variant, keep_wording=spec.get("_variant") == a.variant)

    spec.setdefault("design", {})["position_style"] = a.position_style
    shared = {k: getattr(a, k) for k in CSV_COLUMNS + ("sign1", "sign2", "sign1_title", "sign2_title") if getattr(a, k, None)}
    rows = [{**shared, **{k: v for k, v in r.items() if v}} for r in read_names(a.names)] if a.names else [shared]
    out = a.out or os.path.join(cfg.folder("output_certificates"), f"PlacementHub_Certificate_{a.variant}.pdf")
    logo = cfg.logo("placementhub")
    try:
        draw(spec, out, logo, rows)
    except PermissionError:
        sys.exit(f"Cannot write {out}. Is it open in a PDF viewer? Close it or use --out with another name.")
    import fitz
    fitz.open(out)[0].get_pixmap(dpi=a.dpi).save(out[:-4] + ".png")
    print(f"Saved {out} ({len(rows)} page{'s' if len(rows) != 1 else ''}) and a PNG preview of page 1")

    if a.names and not a.no_split and len(rows) > 1:
        folder = os.path.join(os.path.dirname(out), safe(os.path.splitext(os.path.basename(out))[0]))
        os.makedirs(folder, exist_ok=True)
        for i, r in enumerate(rows, start=1):
            draw(spec, os.path.join(folder, f"{i:03d}_{safe(r['name'])}.pdf"), logo, [r])
        print(f"Saved {len(rows)} individual PDFs in {folder}")



