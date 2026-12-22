"""
Bizathon standee (6 ft x 2 ft, 3600 x 10800 px at 150 dpi): Kimi on NVIDIA reviews the approved design and
proposes improved wording, colours and section order; this script draws the new standee from that JSON.

  python make_standee.py --key-file C:\\Users\\sandeep\\Downloads\\Claudes\\nvidia_keys\\key1.json   -> ask Kimi, then draw
  python make_standee.py --from-json kimi_standee.json                                             -> redraw only (no API call)

Facts (dates, email, WhatsApp, website, QR target, "free") are fixed in FACTS below and are never taken from the model.
The photo is cut from the approved design; the QR code is regenerated from the link it contains.
"""
import argparse, base64, io, json, math, os, re, sys, time, urllib.request, urllib.error
import numpy as np
from PIL import Image, ImageDraw, ImageFont

import kimi_config as cfg
HERE = cfg.folder("saved_json_dir")                      # saved JSON replies live here
SRC = cfg.asset("standee_approved_design")
LOGO = cfg.logo("placementhub")
OUT_PNG = os.path.join(cfg.folder("output_standees"), "Bizathon_Standee_6ft_x_2ft_Kimi.png")
NIM_URL, MODEL = cfg.NIM_URL, cfg.MODEL                  # set in config.json
W, H, DPI, M = 3600, 10800, 150, 180          # 24 x 72 in; M = side safe margin (1.2 in)

FACTS = {"brand": "PlacementHub", "dates": ["7 Jan 27", "14 Jan 27", "28 Jan – 11 Feb 27"],
         "email": "support@placementhub.online", "whatsapp": "+91 724 907 2620", "url": "placementhub.online/competition",
         "qr": "https://placementhub.online/competition/"}

DESC = """Approved design: PlacementHub "Bizathon" standee, roll-up 6 ft tall x 2 ft wide, portrait, stands on the floor.
Top to bottom:
1. White rounded card with the PlacementHub logo (violet 'P' tile + dark purple wordmark).
2. Photo: young Indian students at a whiteboard with a 'STARTUP IDEA' mind map, violet rounded border.
3. Purple gradient panel: 'BIZATHON' huge yellow bold italic, 'BUSINESS PLAN COMPETITION' white caps.
4. Yellow pill: 'From Campus to CEO — Start Here!' in black bold italic.
5. Three small icon steps in a row: 'Have Idea?' | 'Make Business Plan' | 'Compete' (small text).
6. Purple panel: medal icon, 'ATTRACTIVE PRIZES' yellow, 'Certificates for Every Participant' white.
7. Three lilac rows with calendar icons: 'College Registration 7 Jan 27', 'Proposal Deadline 14 Jan 27', 'Presentation 28 Jan – 11 Feb 27'.
8. Lilac pill: 'FREE' badge + 'for Colleges and Students'.
9. Yellow button 'CONTACT'.
10. White card: support@placementhub.online, 'WhatsApp +91 724 907 2620', 'For more details visit placementhub.online/competition', small QR 'SCAN FOR DETAILS' (about 3 in wide) on the right.
11. Purple skyline footer: a college building and city towers.
Colours: deep purple #3D0066 to violet #7A00C2, yellow #FFD600, lilac #F1E6FF, background #FAF7FF.
Audience: college students and placement officers walking past at events. Viewing distance 1-3 m. On a floor standee, eye level is the top third; the bottom 1.5 ft is hard to read."""

PROMPT = DESC + """

You are a senior print and event-signage designer. The design is approved and good. Propose a BETTER version that keeps the
PlacementHub brand and every fact (dates, email, WhatsApp, website, free entry). Think about: readability from 2-3 m,
hierarchy, what sits at eye level, QR size and height for scanning, clutter, and a clear call to action.

Return ONLY a JSON object, no markdown:
{"critique": [5-7 short points],
 "copy": {"title": "keep BIZATHON", "subtitle": "max 4 words", "tagline": "max 7 words",
          "steps_heading": "max 3 words", "steps": [3 x {"title": "max 3 words", "text": "max 8 words"}],
          "prize_title": "max 3 words", "prize_sub": "max 7 words",
          "dates_heading": "max 3 words", "date_labels": ["label for college registration", "label for proposal deadline", "label for presentations"],
          "free_badge": "max 1 word", "free_line": "max 6 words", "cta": "max 3 words, e.g. Register now", "qr_label": "max 4 words"},
 "design": {"primary": "#hex deep brand purple", "secondary": "#hex violet", "highlight": "#hex yellow", "background": "#hex near-white",
            "hero_size": "large | medium | small",
            "order": the 10 sections in top-to-bottom order, using exactly these names once each:
                     ["header","title","tagline","hero","dates","contact","steps","prizes","free","footer"] (header first, footer last)},
 "rationale": "max 60 words"}"""

# ---------------------------------------------------------------- NVIDIA call (image first, then text only)
def read_key(path):
    with open(path, encoding="utf8") as f: k = json.load(f).get("api_key", "").strip()
    if not k: sys.exit(f"No api_key in {path}")
    return k

def post(key, content):
    body = json.dumps({"model": MODEL, "temperature": 0.5, "max_tokens": 6000, "reasoning_effort": "low", "messages": [{"role": "user", "content": content}]}).encode()
    req = urllib.request.Request(NIM_URL, data=body, headers={"Authorization": "Bearer " + key, "Content-Type": "application/json", "Accept": "application/json"})
    for attempt in range(1, 2):
        try:
            with urllib.request.urlopen(req, timeout=170) as r: return json.load(r)
        except urllib.error.HTTPError as e:
            msg = e.read().decode(errors="replace")[:300]
            if e.code in (429, 500, 502, 503, 504) and attempt < 6:
                print(f"  NVIDIA busy ({e.code}), retrying in {10 * attempt}s"); time.sleep(10 * attempt); continue
            raise RuntimeError(f"HTTP {e.code}: {msg}")
        except (urllib.error.URLError, TimeoutError) as e:
            if attempt < 6: print(f"  network problem ({e}), retrying"); time.sleep(10); continue
            raise RuntimeError(f"Could not reach NVIDIA: {e}")

def ask_kimi(key, with_image=False):
    if not with_image:   # the text description is faster and more reliable on the free endpoint
        data = post(key, PROMPT); seen = False
        return parse(data, seen)
    im = Image.open(SRC).convert("RGB").resize((360, 1080)); buf = io.BytesIO(); im.save(buf, "JPEG", quality=70)
    img = "data:image/jpeg;base64," + base64.b64encode(buf.getvalue()).decode()
    try:
        data = post(key, [{"type": "text", "text": PROMPT}, {"type": "image_url", "image_url": {"url": img}}]); seen = True
    except RuntimeError as e:
        print(f"  image not accepted ({str(e)[:120]}); sending the text description only"); data = post(key, PROMPT); seen = False
    return parse(data, seen)

def parse(data, seen):
    json.dump(data, open(os.path.join(HERE, "_last_reply.json"), "w", encoding="utf8"), indent=2, ensure_ascii=False)  # for troubleshooting
    ch = data["choices"][0]; msg = ch.get("message") or {}
    print(f"  reply received (finish_reason: {ch.get('finish_reason')}, tokens: {(data.get('usage') or {}).get('total_tokens')})")
    # thinking models may leave 'content' empty and put everything in 'reasoning_content'
    text = re.sub(r"<think>.*?</think>", "", msg.get("content") or "", flags=re.S)
    m = re.search(r"\{.*\}", text, re.S)
    if not m: sys.exit("No JSON in the reply (see _last_reply.json). finish_reason: " + str(ch.get("finish_reason")))
    spec = json.loads(m.group(0)); spec["_model"] = MODEL; spec["_saw_image"] = seen
    return spec

# ---------------------------------------------------------------- drawing helpers
FD = cfg.asset("fonts_dir")
def font(name, size): return ImageFont.truetype(os.path.join(FD, name), int(size))
BLACK_I, BLACK, BOLD, SEMI, REG, BOLD_I = "seguibli.ttf", "seguibl.ttf", "segoeuib.ttf", "seguisb.ttf", "segoeui.ttf", "segoeuiz.ttf"
def hexrgb(h, fb):
    h = h if isinstance(h, str) and re.fullmatch(r"#[0-9A-Fa-f]{6}", h.strip()) else fb
    return tuple(int(h.strip()[i:i + 2], 16) for i in (1, 3, 5))
def tint(c, t): return tuple(int(v + (255 - v) * t) for v in c)
def shade(c, t): return tuple(int(v * (1 - t)) for v in c)

def fit(text, fname, size, maxw, minsize=40):
    while size > minsize and font(fname, size).getlength(text) > maxw: size -= 4
    return font(fname, size)

def wrap(text, f, maxw):
    words, lines, cur = text.split(), [], ""
    for wd in words:
        t = (cur + " " + wd).strip()
        if f.getlength(t) <= maxw: cur = t
        else: lines.append(cur); cur = wd
    return lines + ([cur] if cur else [])

def rmask(w, h, r):
    m = Image.new("L", (w, h), 0); ImageDraw.Draw(m).rounded_rectangle((0, 0, w - 1, h - 1), r, fill=255); return m

def grad(w, h, c1, c2, vertical=False):
    t = np.linspace(0, 1, h if vertical else w)
    arr = np.array([[c1[i] + (c2[i] - c1[i]) * x for i in range(3)] for x in t], dtype=np.uint8)
    arr = np.repeat(arr[:, None, :], w, 1) if vertical else np.repeat(arr[None, :, :], h, 0)
    return Image.fromarray(arr, "RGB")

def panel(img, box, c1, c2, r):
    x0, y0, x1, y1 = box; w, h = x1 - x0, y1 - y0; img.paste(grad(w, h, c1, c2), (x0, y0), rmask(w, h, r))

def star(cx, cy, r1, r2, n=5, rot=-90):
    return [(cx + (r1 if i % 2 == 0 else r2) * math.cos(math.radians(rot + 180 * i / n)), cy + (r1 if i % 2 == 0 else r2) * math.sin(math.radians(rot + 180 * i / n))) for i in range(2 * n)]

def make_qr(data, size):
    """Crisp QR from the link: reportlab draws it as vectors, PyMuPDF rasterises it."""
    from reportlab.graphics.barcode import qr
    from reportlab.graphics.shapes import Drawing
    from reportlab.graphics import renderPDF
    import fitz
    w = qr.QrCodeWidget(data, barLevel="M"); b = w.getBounds(); s = 300.0
    d = Drawing(s, s, transform=[s / (b[2] - b[0]), 0, 0, s / (b[3] - b[1]), 0, 0]); d.add(w)
    pdf = renderPDF.drawToString(d); page = fitz.open("pdf", pdf)[0]
    pix = page.get_pixmap(matrix=fitz.Matrix(size / page.rect.width, size / page.rect.height), alpha=False)
    return Image.frombytes("RGB", (pix.width, pix.height), pix.samples).convert("L").point(lambda v: 0 if v < 128 else 255).convert("RGB")

# ---------------------------------------------------------------- sections (each returns its height; draws when y is given)
def build(spec, out_png):
    cp, ds = spec["copy"], spec["design"]
    P, S, Y, BG = hexrgb(ds.get("primary"), "#3D0066"), hexrgb(ds.get("secondary"), "#7A00C2"), hexrgb(ds.get("highlight"), "#FFD600"), hexrgb(ds.get("background"), "#FAF7FF")
    INK, MUTED = (24, 16, 40), (88, 78, 110)
    img = Image.new("RGB", (W, H), BG); d = ImageDraw.Draw(img); CW = W - 2 * M
    src = Image.open(SRC).convert("RGB")
    hero_h = {"large": 1600, "medium": 1300, "small": 1000}.get(ds.get("hero_size", "medium"), 1550)

    def header(y):
        logo = Image.open(LOGO).convert("RGBA"); lw = 2200; lh = int(logo.height * lw / logo.width); logo = logo.resize((lw, lh), Image.LANCZOS)
        img.paste(logo, ((W - lw) // 2, y + 40), logo); return lh + 80

    def hero(y):
        ph = src.crop((227, 936, 3373, 2530)); tw, th = CW, hero_h
        sc = max(tw / ph.width, th / ph.height); ph = ph.resize((int(ph.width * sc), int(ph.height * sc)), Image.LANCZOS)
        ph = ph.crop(((ph.width - tw) // 2, (ph.height - th) // 2, (ph.width - tw) // 2 + tw, (ph.height - th) // 2 + th))
        d.rounded_rectangle((M - 16, y - 16, M + tw + 16, y + th + 16), 110, fill=tint(S, 0.45)); img.paste(ph, (M, y), rmask(tw, th, 96)); return th + 32

    def title(y):
        h = 1250; panel(img, (M, y, W - M, y + h), P, S, 130)
        f = fit(cp.get("title", "BIZATHON").upper(), BLACK_I, 680, CW - 300); d.text((W // 2, y + 500), cp.get("title", "BIZATHON").upper(), font=f, fill=Y, anchor="mm")
        sub = cp.get("subtitle", "Business Plan Competition").upper(); fs = fit(sub, SEMI, 210, CW - 360)
        d.text((W // 2, y + 960), sub, font=fs, fill=(255, 255, 255), anchor="mm"); return h

    def tagline(y):
        h = 470; x0, x1 = M + 120, W - M - 120; panel(img, (x0, y, x1, y + h), Y, tint(Y, 0.25), 235)
        t = cp.get("tagline", "From Campus to CEO — Start Here!"); f = fit(t, BLACK_I, 200, x1 - x0 - 220)
        d.text((W // 2, y + h // 2), t, font=f, fill=P, anchor="mm"); return h

    def steps(y):
        hd = cp.get("steps_heading", "How it works").upper(); d.text((W // 2, y + 90), hd, font=font(BLACK, 175), fill=P, anchor="mm")
        cy0, n, gap = y + 260, 3, 80; cw = (CW - gap * 2) // 3; ch = 1100
        for i, stp in enumerate((cp.get("steps") or [])[:3]):
            x = M + i * (cw + gap); d.rounded_rectangle((x, cy0, x + cw, cy0 + ch), 90, fill=(255, 255, 255), outline=tint(S, 0.75), width=8)
            cx = x + cw // 2; d.ellipse((cx - 165, cy0 + 90, cx + 165, cy0 + 420), fill=P); d.text((cx, cy0 + 255), str(i + 1), font=font(BLACK, 210), fill=Y, anchor="mm")
            ft = fit(stp.get("title", ""), BLACK, 150, cw - 120); d.text((cx, cy0 + 560), stp.get("title", ""), font=ft, fill=P, anchor="mm")
            fb = font(SEMI, 98); yy = cy0 + 700
            for ln in wrap(stp.get("text", ""), fb, cw - 140)[:3]: d.text((cx, yy), ln, font=fb, fill=MUTED, anchor="mm"); yy += 125
        return 260 + ch

    def prizes(y):
        h = 880; panel(img, (M, y, W - M, y + h), P, S, 130); cx, cy = M + 470, y + h // 2 - 20
        for sgn, c in ((-1, shade(Y, 0.25)), (1, shade(Y, 0.1))):
            d.polygon([(cx + sgn * 40 - 110, cy + 150), (cx + sgn * 40 + 110, cy + 150), (cx + sgn * 160, cy + 430), (cx + sgn * 60, cy + 360), (cx - sgn * 40, cy + 450)], fill=c)
        d.ellipse((cx - 270, cy - 300, cx + 270, cy + 240), fill=Y); d.ellipse((cx - 210, cy - 240, cx + 210, cy + 180), outline=shade(Y, 0.35), width=22)
        d.polygon(star(cx, cy - 30, 150, 62), fill=P)
        tx = M + 900; tw = W - M - 140 - tx
        f1 = fit(cp.get("prize_title", "Attractive Prizes").upper(), BLACK, 260, tw); d.text((tx, y + 330), cp.get("prize_title", "Attractive Prizes").upper(), font=f1, fill=Y, anchor="lm")
        f2 = font(SEMI, 130); yy = y + 540
        for ln in wrap(cp.get("prize_sub", "Certificates for every participant"), f2, tw)[:2]: d.text((tx, yy), ln, font=f2, fill=(255, 255, 255), anchor="lm"); yy += 165
        return h

    def dates(y):
        hd = cp.get("dates_heading", "Key dates").upper(); d.text((W // 2, y + 90), hd, font=font(BLACK, 175), fill=P, anchor="mm")
        labels = (cp.get("date_labels") or ["College registration", "Proposal deadline", "Presentations"])[:3]; ry, rh, gap = y + 260, 400, 50
        lx = M + 230; d.line((lx, ry + rh // 2, lx, ry + 2 * (rh + gap) + rh // 2), fill=tint(S, 0.55), width=24)
        for i, (lab, dt) in enumerate(zip(labels, FACTS["dates"])):
            yy = ry + i * (rh + gap); last = i == 2
            d.rounded_rectangle((M + 440, yy, W - M, yy + rh), 90, fill=P if last else tint(S, 0.9))
            d.ellipse((lx - 95, yy + rh // 2 - 95, lx + 95, yy + rh // 2 + 95), fill=Y if last else S, outline=BG, width=20)
            fl = fit(lab, BOLD, 150, 1150); d.text((M + 560, yy + rh // 2), lab, font=fl, fill=(255, 255, 255) if last else P, anchor="lm")
            fdt = fit(dt, BLACK, 175, W - M - 140 - (M + 560) - fl.getlength(lab) - 80); d.text((W - M - 120, yy + rh // 2), dt, font=fdt, fill=Y if last else INK, anchor="rm")
        return 260 + 3 * rh + 2 * gap

    def free(y):
        h = 480; x0, x1 = M + 120, W - M - 120; d.rounded_rectangle((x0, y, x1, y + h), 240, fill=tint(S, 0.82))
        b = cp.get("free_badge", "FREE").upper(); fb = font(BLACK, 230); bw = int(fb.getlength(b)) + 300
        d.rounded_rectangle((x0 + 60, y + 60, x0 + 60 + bw, y + h - 60), 180, fill=S); d.text((x0 + 60 + bw // 2, y + h // 2), b, font=fb, fill=(255, 255, 255), anchor="mm")
        t = cp.get("free_line", "for colleges and students"); ft = fit(t, BOLD, 155, x1 - (x0 + 60 + bw) - 160)
        d.text(((x0 + 60 + bw + x1) // 2, y + h // 2), t, font=ft, fill=P, anchor="mm"); return h

    def contact(y):
        h = 1450; d.rounded_rectangle((M, y, W - M, y + h), 120, fill=(255, 255, 255), outline=tint(S, 0.7), width=10)
        qs = 1000; qx, qy = W - M - 110 - qs, y + 290
        lab = cp.get("qr_label", "Scan to register").upper(); fq = fit(lab, BLACK, 120, qs + 80); d.text((qx + qs // 2, y + 170), lab, font=fq, fill=S, anchor="mm")
        img.paste(make_qr(FACTS["qr"], qs), (qx, qy))
        lx, tw = M + 150, qx - M - 260
        cta = cp.get("cta", "Register now"); bf = fit(cta.upper(), BLACK_I, 210, tw - 120); bw = int(bf.getlength(cta.upper())) + 220
        panel(img, (lx, y + 150, lx + bw, y + 480), Y, tint(Y, 0.25), 165); d.text((lx + bw // 2, y + 315), cta.upper(), font=bf, fill=P, anchor="mm")
        rows = [("Email", FACTS["email"]), ("WhatsApp", FACTS["whatsapp"]), ("Website", FACTS["url"])]; yy = y + 640
        for k, v in rows:
            d.text((lx, yy), k.upper(), font=font(BOLD, 92), fill=MUTED, anchor="lm"); fv = fit(v, BOLD, 140, tw); d.text((lx, yy + 135), v, font=fv, fill=P if k == "Website" else INK, anchor="lm"); yy += 270
        return h

    def footer(y):
        h = H - y; base = tint(S, 0.25)
        d.ellipse((-600, y, W + 600, y + 800), fill=tint(S, 0.7)); d.ellipse((-700, y + 130, W + 700, y + 1200), fill=base); d.rectangle((0, min(y + 600, H - 1), W, H), fill=base)
        bx, by = M + 140, H - 90  # college building
        d.polygon([(bx - 60, by - 420), (bx + 760, by - 420), (bx + 350, by - 620)], fill=shade(S, 0.2))
        d.rectangle((bx - 20, by - 420, bx + 720, by), fill=shade(S, 0.35))
        for i in range(5): d.rectangle((bx + 40 + i * 140, by - 350, bx + 110 + i * 140, by), fill=tint(S, 0.85))
        for i, (tx, th) in enumerate([(2350, 360), (2620, 560), (2900, 430), (3150, 620)]):
            d.rectangle((tx, H - th - 100, tx + 220, H), fill=shade(S, 0.2 + 0.08 * (i % 2)))
            for wy in range(H - th - 40, H - 120, 110):
                for wx in (tx + 45, tx + 135): d.rectangle((wx, wy, wx + 40, wy + 50), fill=tint(S, 0.85))
        return h

    SEC = {"header": header, "hero": hero, "title": title, "tagline": tagline, "steps": steps, "prizes": prizes, "dates": dates, "free": free, "contact": contact}
    order = [s for s in ds.get("order", []) if s in SEC and s != "header"]
    order = ["header"] + [s for s in dict.fromkeys(order)] + [s for s in SEC if s not in order and s != "header"]
    # measure on a scratch canvas, then lay out with even gaps, leaving the bottom for the footer
    keep = img.copy(); hs = []
    for s in order: hs.append(SEC[s](0))
    img.paste(keep); footer_h = 760; top = 140
    space = H - footer_h - top - sum(hs)
    if space < 60 * len(order) and "hero" in order:  # shrink the photo first if the content does not fit
        cut = min(hero_h - 900, 60 * len(order) - space); hero_h -= cut; hs[order.index("hero")] -= cut; space += cut
    gap = max(40, space // (len(order)))
    if space < 60 * len(order): print(f"  layout is tight: {space} px left for gaps")
    y = top
    for s, hh in zip(order, hs): SEC[s](y); y += hh + gap
    footer(max(y, H - footer_h))
    img.save(out_png, dpi=(DPI, DPI)); img.save(out_png.replace(".png", ".pdf"), "PDF", resolution=DPI)
    return order, space

if __name__ == "__main__":
    ap = argparse.ArgumentParser(); ap.add_argument("--key-file"); ap.add_argument("--ask", action="store_true", help="ask Kimi using the default key in config.json"); ap.add_argument("--from-json"); ap.add_argument("--with-image", action="store_true", help="also send a small preview image (slower)"); ap.add_argument("--out", default=OUT_PNG); a = ap.parse_args()
    if a.from_json: spec = json.load(open(a.from_json, encoding="utf8"))
    elif a.key_file or a.ask:
        spec = ask_kimi(read_key(cfg.key_file(a.key_file)), a.with_image); json.dump(spec, open(os.path.join(HERE, "kimi_standee.json"), "w", encoding="utf8"), indent=2, ensure_ascii=False)
        print("Saved kimi_standee.json (Kimi saw the image: %s)" % spec["_saw_image"])
    else: sys.exit("Pass --key-file (ask Kimi) or --from-json (redraw)")
    order, space = build(spec, a.out); print("Order:", " > ".join(order), "| spare px:", space); print("Saved", a.out)
