"""
Social poster (Instagram / WhatsApp): result announcements and event promotions, drawn in your brand.

Examples (run from the KimiStudio folder)
  Winner announcement, default wording, no API call:
    python make_poster.py --team "Team Eternal Petals" --college "Dyal Singh College" --rank "Winner" --position "1st Position" --event "Business Case Competition"
  Same, with Kimi writing the headline, message and caption, in all three sizes:
    python make_poster.py --team "Team Eternal Petals" --college "Dyal Singh College" --rank "Winner" --position "1st Position" --event "Business Case Competition" --format all --ask
  Event promotion from a facts file (dates, contacts, QR link):
    python make_poster.py --template event --facts data\\facts_bizathon.json --format story --ask
  Redraw a saved poster (no API call), e.g. in another size or with a photo:
    python make_poster.py --from-json data\\poster_Team_Eternal_Petals.json --format square --photo team.jpg

Sizes: square 1080x1080 (Instagram feed), portrait 1080x1350 (Instagram feed, tallest), story 1080x1920 (Instagram story / WhatsApp status).
Facts you type (team, college, rank, event, dates, links) are drawn exactly as given; Kimi only writes the headline,
short message and the caption. A caption .txt is saved next to each poster for pasting into Instagram / WhatsApp.
"""
import argparse, json, math, os, random, re, sys
import numpy as np
from PIL import Image, ImageDraw, ImageFilter, ImageFont, ImageOps

import kimi_config as cfg
import kimi_common as kc

FORMATS = {"square": (1080, 1080), "portrait": (1080, 1350), "story": (1080, 1920)}
FONT_FILES = {"black": "seguibl.ttf", "bold": "segoeuib.ttf", "semi": "seguisb.ttf", "reg": "segoeui.ttf", "light": "segoeuil.ttf"}
WHITE, INK = (255, 255, 255), (20, 14, 36)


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
    """Wrap, and when it needs 2 lines, split so both lines are about the same length (no single orphan word)."""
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
    """Crisp QR from a link: reportlab draws vectors, PyMuPDF rasterises them."""
    from reportlab.graphics.barcode import qr
    from reportlab.graphics.shapes import Drawing
    from reportlab.graphics import renderPDF
    import fitz
    w = qr.QrCodeWidget(data, barLevel="M"); b = w.getBounds(); s = 300.0
    dr = Drawing(s, s, transform=[s / (b[2] - b[0]), 0, 0, s / (b[3] - b[1]), 0, 0]); dr.add(w)
    page = fitz.open("pdf", renderPDF.drawToString(dr))[0]
    pix = page.get_pixmap(matrix=fitz.Matrix(size / page.rect.width, size / page.rect.height), alpha=False)
    return Image.frombytes("RGB", (pix.width, pix.height), pix.samples).convert("L").point(lambda v: 0 if v < 128 else 255).convert("RGB")


# ---------------------------------------------------------------- background and graphics
def background(W, H, P, S, A, seed):
    t = np.linspace(0, 1, H)[:, None]
    top, bottom = np.array(shade(P, 0.25)), np.array(S)
    arr = (top + (bottom - top) * (t ** 1.4))[:, None, :].repeat(W, 1).astype(np.uint8)
    img = Image.fromarray(arr, "RGB").convert("RGBA")
    glow = Image.new("RGBA", (W, H), (0, 0, 0, 0)); g = ImageDraw.Draw(glow)
    g.ellipse((-W * 0.3, H * 0.30, W * 1.3, H * 0.95), fill=S + (120,))
    g.ellipse((W * 0.55, -W * 0.25, W * 1.35, W * 0.45), fill=tint(S, 0.25) + (90,))
    img = Image.alpha_composite(img, glow.filter(ImageFilter.GaussianBlur(W * 0.12)))
    conf = Image.new("RGBA", (W, H), (0, 0, 0, 0)); rnd = random.Random(seed)       # light confetti near the edges
    for _ in range(70):
        x, y = rnd.random() * W, rnd.random() * H
        if W * 0.16 < x < W * 0.84 and H * 0.12 < y < H * 0.92: continue
        s = rnd.randint(6, 16); col = rnd.choice([A, WHITE, tint(S, 0.4)]) + (rnd.randint(90, 190),)
        piece = Image.new("RGBA", (s * 2, s), col).rotate(rnd.randint(0, 180), expand=True)
        conf.alpha_composite(piece, (int(x), int(y)))
    return Image.alpha_composite(img, conf)


def trophy(size, A, P):
    """Trophy drawn as shapes on a transparent layer, with soft rays behind it."""
    S = size; L = Image.new("RGBA", (int(S * 1.6), S), (0, 0, 0, 0)); cx = L.width / 2
    rays = Image.new("RGBA", L.size, (0, 0, 0, 0)); r = ImageDraw.Draw(rays)
    for i in range(16):
        a0 = math.radians(i * 22.5); a1 = a0 + math.radians(9)
        r.polygon([(cx, S * 0.32), (cx + S * math.cos(a0), S * 0.32 + S * math.sin(a0)), (cx + S * math.cos(a1), S * 0.32 + S * math.sin(a1))], fill=WHITE + (22,))
    rays = rays.filter(ImageFilter.GaussianBlur(S * 0.02))
    yy, xx = np.mgrid[0:L.height, 0:L.width]                                  # fade rays out before the layer edge
    dist = np.sqrt(((xx - cx) / (L.width / 2)) ** 2 + ((yy - S * 0.32) / (S * 0.68)) ** 2)
    fade = np.clip(1 - dist, 0, 1) ** 1.2
    ra = np.array(rays); ra[..., 3] = (ra[..., 3] * fade).astype(np.uint8)
    L = Image.alpha_composite(L, Image.fromarray(ra, "RGBA"))
    d = ImageDraw.Draw(L); dark = shade(A, 0.28); y0 = S * 0.08; cw = S * 0.60; hw = S * 0.05
    d.arc((cx - cw / 2 - S * 0.16, y0 + S * 0.02, cx - cw / 2 + S * 0.08, y0 + S * 0.30), 90, 270, fill=dark, width=int(hw))
    d.arc((cx + cw / 2 - S * 0.08, y0 + S * 0.02, cx + cw / 2 + S * 0.16, y0 + S * 0.30), -90, 90, fill=dark, width=int(hw))
    d.pieslice((cx - cw / 2, y0 - S * 0.44, cx + cw / 2, y0 + S * 0.44), 0, 180, fill=A)
    d.rectangle((cx - cw / 2, y0 - S * 0.03, cx + cw / 2, y0 + S * 0.02), fill=tint(A, 0.25))
    d.ellipse((cx - cw * 0.36, y0 + S * 0.05, cx - cw * 0.24, y0 + S * 0.28), fill=tint(A, 0.45))       # shine
    d.polygon([(cx - S * 0.05, y0 + S * 0.43), (cx + S * 0.05, y0 + S * 0.43), (cx + S * 0.035, y0 + S * 0.60), (cx - S * 0.035, y0 + S * 0.60)], fill=dark)
    d.rounded_rectangle((cx - S * 0.20, y0 + S * 0.60, cx + S * 0.20, y0 + S * 0.70), S * 0.02, fill=A)
    d.rounded_rectangle((cx - S * 0.27, y0 + S * 0.70, cx + S * 0.27, y0 + S * 0.84), S * 0.025, fill=dark)
    sr1, sr2, scy = S * 0.095, S * 0.04, y0 + S * 0.19
    d.polygon([(cx + (sr1 if i % 2 == 0 else sr2) * math.cos(math.radians(-90 + 36 * i)), scy + (sr1 if i % 2 == 0 else sr2) * math.sin(math.radians(-90 + 36 * i))) for i in range(10)], fill=WHITE)
    return L


def photo_block(path, w, h, A):
    im = ImageOps.fit(Image.open(path).convert("RGB"), (w, h), Image.LANCZOS, centering=(0.5, 0.4))
    frame = Image.new("RGBA", (w + 16, h + 16), (0, 0, 0, 0))
    frame.paste(Image.new("RGBA", frame.size, A + (255,)), (0, 0), rmask(*frame.size, 40))
    frame.paste(im, (8, 8), rmask(w, h, 34)); return frame


# ---------------------------------------------------------------- copy (wording)
def default_copy(template, f):
    if template == "winner":
        return {"kicker": "RESULTS ANNOUNCED", "headline": "CONGRATULATIONS",
                "message": "For an outstanding performance. Well done to the whole team!",
                "caption": f"Congratulations to {f.get('team', 'our winners')}" + (f" ({f['college']})" if f.get("college") else "")
                           + f" on winning {f.get('position', '').lower() + ' in ' if f.get('position') else ''}the {f.get('event', 'competition')}!",
                "hashtags": ["#PlacementHub", "#Winners", "#StudentAchievers"]}
    return {"kicker": "REGISTRATIONS OPEN", "headline": f.get("event", "Event"), "message": f.get("tagline", ""),
            "cta": "Register now", "qr_label": "Scan to register",
            "caption": f"{f.get('event', 'Our event')} is open for registrations.", "hashtags": ["#PlacementHub"]}


def ask_copy(template, fields, fmt, inp, notes, brand, key):
    if template == "winner":
        task = ("Write the wording for a social media poster (Instagram / WhatsApp) announcing a competition result.\n"
                "Return ONLY a JSON object, no markdown:\n"
                '{"kicker": "max 3 words, caps, e.g. RESULTS ANNOUNCED", "headline": "1-2 words, e.g. CONGRATULATIONS",'
                ' "message": "max 14 words praising the achievement, do not repeat the team, college or event name",'
                ' "caption": "Instagram/WhatsApp caption, max 60 words, warm and professional, may use the facts exactly",'
                ' "hashtags": [5-8 hashtags]}')
    else:
        task = ("Write the wording for a social media poster (Instagram / WhatsApp) promoting this event.\n"
                "Return ONLY a JSON object, no markdown:\n"
                '{"kicker": "max 3 words, caps", "headline": "short event name, max 3 words", "message": "max 12 words, the main benefit",'
                ' "cta": "max 3 words", "qr_label": "max 3 words", "caption": "max 60 words", "hashtags": [5-8 hashtags]}')
    prompt = (f"You are a social media designer for {brand['name']}. Poster size: {fmt}.\n"
              "FACTS (are printed on the poster exactly as written; never change them or invent other facts, numbers, dates or links):\n"
              + json.dumps(fields, ensure_ascii=False, indent=1) + "\n\n" + kc.describe_input(inp, notes) + "\n\n" + task)
    copy, _ = kc.ask_json(prompt, key, inp["images"], max_tokens=3000, temperature=0.6)
    return copy


# ---------------------------------------------------------------- layout
def render(spec, fmt, brand, photo=None):
    W, H = FORMATS[fmt]; f, cp, tpl = spec["fields"], spec["copy"], spec["template"]
    P, S, A = hexrgb(brand["primary"]), hexrgb(brand["secondary"]), hexrgb(brand["accent"])
    on_accent = INK if light(A) else WHITE
    M = int(W * 0.08); CW = W - 2 * M
    logo = Image.open(kc.trimmed_logo(brand["logo_path"])).convert("RGBA") if brand.get("logo_path") else None

    for k in [x / 100 for x in range(115 if fmt == "story" else 100, 55, -5)]:      # shrink until everything fits
        blocks = []                                                                     # (height, draw(img, d, y))
        if logo:
            lh = int(70 * k); lw = int(logo.width * lh / logo.height)
            if lw > CW * 0.6: lw = int(CW * 0.6); lh = int(logo.height * lw / logo.width)
            def _logo(img, d, y, lw=lw, lh=lh):
                cw_, ch_ = lw + 56, lh + 34; x = (W - cw_) // 2
                img.paste(Image.new("RGBA", (cw_, ch_), WHITE + (255,)), (x, y), rmask(cw_, ch_, ch_ // 2))
                img.alpha_composite(logo.resize((lw, lh), Image.LANCZOS), (x + 28, y + 17))
            blocks.append((lh + 34, _logo))
        if cp.get("kicker"):
            fk = font("bold", 30 * k); sp = int(7 * k); kt = cp["kicker"].upper()
            while spaced_width(kt, fk, sp) > CW and fk.size > 16: fk = font("bold", fk.size - 2)
            blocks.append((int(fk.size * 1.3), lambda img, d, y, fk=fk, sp=sp, kt=kt: spaced(d, W / 2, y, kt, fk, A, sp)))
        head = cp.get("headline") or ("CONGRATULATIONS" if tpl == "winner" else f.get("event", ""))
        head = head.upper() if tpl == "winner" else head
        size = 118 * k if tpl == "winner" else 96 * k                          # largest size that fits in at most 2 lines
        while True:
            fh = font("black", size); full = wrap(head, fh, CW)
            if (len(full) <= 2 and all(fh.getlength(x) <= CW for x in full)) or size <= 30: break
            size -= 3
        hl = balanced(head, fh, CW) if len(full) == 2 else full[:2]
        blocks.append((int(fh.size * 1.12 * len(hl)), lambda img, d, y, fh=fh, hl=hl: [d.text((W / 2, y + i * fh.size * 1.12), ln, font=fh, fill=WHITE, anchor="mt") for i, ln in enumerate(hl)]))

        if tpl == "winner":
            rank = " · ".join(x for x in (f.get("rank", ""), f.get("position", "")) if x).upper()
            if rank:
                fr = fit(rank, "black", 40 * k, CW - 120); pw = int(fr.getlength(rank) + 90 * k); ph = int(fr.size * 1.75)
                def _pill(img, d, y, fr=fr, pw=pw, ph=ph, rank=rank):
                    x = (W - pw) // 2; d.rounded_rectangle((x, y, x + pw, y + ph), ph // 2, fill=A)
                    d.text((W / 2, y + ph / 2), rank, font=fr, fill=on_accent, anchor="mm")
                blocks.append((ph, _pill))
            blocks.append(("VISUAL", None))
            if f.get("team"):
                ft = fit(f["team"], "black", 78 * k, CW); tl = wrap(f["team"], ft, CW)[:2]
                blocks.append((int(ft.size * 1.15 * len(tl)), lambda img, d, y, ft=ft, tl=tl: [d.text((W / 2, y + i * ft.size * 1.15), ln, font=ft, fill=A, anchor="mt") for i, ln in enumerate(tl)]))
            if f.get("college"):
                fc = fit(f["college"], "semi", 44 * k, CW)
                blocks.append((int(fc.size * 1.3), lambda img, d, y, fc=fc: d.text((W / 2, y), f["college"], font=fc, fill=WHITE, anchor="mt")))
            if f.get("event"):
                fe = fit(f["event"], "reg", 36 * k, CW)
                blocks.append((int(fe.size * 1.3), lambda img, d, y, fe=fe: d.text((W / 2, y), f["event"], font=fe, fill=tint(S, 0.75), anchor="mt")))
        else:
            if cp.get("message"):
                fm = font("semi", 38 * k); ml = wrap(cp["message"], fm, CW)[:3]
                blocks.append((int(fm.size * 1.3 * len(ml)), lambda img, d, y, fm=fm, ml=ml: [d.text((W / 2, y + i * fm.size * 1.3), ln, font=fm, fill=tint(S, 0.8), anchor="mt") for i, ln in enumerate(ml)]))
            dates = f.get("dates") or {}
            if isinstance(dates, dict) and dates:
                fl, fv = font("semi", 30 * k), font("black", 32 * k); rh = int(78 * k)
                def _dates(img, d, y, fl=fl, fv=fv, rh=rh):
                    for i, (lab, val) in enumerate(dates.items()):
                        yy = y + i * (rh + int(14 * k)); row = Image.new("RGBA", (CW, rh), WHITE + (34,))
                        img.alpha_composite(Image.composite(row, Image.new("RGBA", (CW, rh), (0, 0, 0, 0)), rmask(CW, rh, rh // 2)), (M, yy))
                        d.text((M + 34, yy + rh / 2), str(lab), font=fl, fill=WHITE, anchor="lm")
                        d.text((M + CW - 34, yy + rh / 2), str(val), font=fv, fill=A, anchor="rm")
                blocks.append((len(dates) * (rh + int(14 * k)) - int(14 * k), _dates))
            if f.get("fee"):
                ff = fit(f["fee"], "bold", 34 * k, CW)
                blocks.append((int(ff.size * 1.3), lambda img, d, y, ff=ff: d.text((W / 2, y), f["fee"], font=ff, fill=WHITE, anchor="mt")))
            blocks.append(("VISUAL", None))
            if cp.get("cta"):
                fcta = fit(cp["cta"].upper(), "black", 40 * k, CW - 120); cw2 = int(fcta.getlength(cp["cta"].upper()) + 110 * k); chh = int(fcta.size * 1.8)
                def _cta(img, d, y, fcta=fcta, cw2=cw2, chh=chh):
                    x = (W - cw2) // 2; d.rounded_rectangle((x, y, x + cw2, y + chh), chh // 2, fill=A)
                    d.text((W / 2, y + chh / 2), cp["cta"].upper(), font=fcta, fill=on_accent, anchor="mm")
                blocks.append((chh, _cta))

        if tpl == "winner" and cp.get("message"):
            fm = font("light", 32 * k); ml = balanced(cp["message"], fm, CW * 0.92)
            blocks.append((int(fm.size * 1.3 * len(ml)), lambda img, d, y, fm=fm, ml=ml: [d.text((W / 2, y + i * fm.size * 1.3), ln, font=fm, fill=WHITE, anchor="mt") for i, ln in enumerate(ml)]))
        foot = "   |   ".join(x for x in (f.get("website"), f.get("email"), ("WhatsApp " + f["whatsapp"]) if f.get("whatsapp") else "") if x)
        if foot:
            ffo = fit(foot, "reg", 26 * k, CW)
            blocks.append((int(ffo.size * 1.4), lambda img, d, y, ffo=ffo: d.text((W / 2, y), foot, font=ffo, fill=tint(S, 0.7), anchor="mt")))

        gap = int(26 * k) if fmt != "story" else int(40 * k)
        fixed = sum(h for h, _ in blocks if h != "VISUAL") + gap * (len(blocks) - 1)
        top = int(H * 0.055); bottom = int(H * 0.05)
        visual_h = H - top - bottom - fixed
        need_qr = tpl == "event" and f.get("qr")
        min_v = int(H * (0.13 if need_qr else 0.17))
        if visual_h >= min_v or k <= 0.6: break

    img = background(W, H, P, S, A, seed=len(f.get("team", "") + f.get("event", ""))); d = ImageDraw.Draw(img)
    y = top
    for h, fn in blocks:
        if h == "VISUAL":
            vh = max(visual_h, 60)
            if tpl == "event" and need_qr:
                qs = min(int(vh * 0.78), int(W * 0.40)); lab = (cp.get("qr_label") or "Scan for details").upper()
                fq = fit(lab, "bold", 26 * k, CW * 0.6); cardw = int(max(qs, fq.getlength(lab)) + 48)       # card fits the label too
                cardh = qs + 40 + int(fq.size * 1.5); cx0 = (W - cardw) // 2; cy0 = y + (vh - cardh) // 2
                d.rounded_rectangle((cx0, cy0, cx0 + cardw, cy0 + cardh), 26, fill=WHITE)
                img.paste(make_qr(f["qr"], qs), ((W - qs) // 2, cy0 + 20))
                d.text((W / 2, cy0 + qs + 28), lab, font=fq, fill=P, anchor="mt")
            elif photo:
                ph_h = vh - 16; ph_w = min(CW, int(ph_h * 1.35)); fr = photo_block(photo, ph_w, ph_h, A)
                img.alpha_composite(fr, ((W - fr.width) // 2, y))
            elif tpl == "winner":
                t = trophy(int(vh * 0.98), A, P); img.alpha_composite(t, ((W - t.width) // 2, y + (vh - t.height) // 2))
            y += vh + gap; d = ImageDraw.Draw(img); continue
        fn(img, d, y); y += h + gap
    return img.convert("RGB")


def slug(text):
    return re.sub(r"[^A-Za-z0-9]+", "_", str(text)).strip("_")[:50] or "poster"


# ---------------------------------------------------------------- main
if __name__ == "__main__":
    ap = argparse.ArgumentParser(description="Instagram / WhatsApp poster in your brand: result announcement (winner) or event promotion (event).")
    g = ap.add_argument_group("what to make")
    g.add_argument("--template", choices=["winner", "event"], default="winner", help="winner = result announcement; event = promotion (default winner)")
    g.add_argument("--format", choices=list(FORMATS) + ["all"], default="portrait", help="square 1080x1080, portrait 1080x1350, story 1080x1920, or all (default portrait)")
    g = ap.add_argument_group("facts (printed exactly as typed)")
    g.add_argument("--team"); g.add_argument("--college"); g.add_argument("--rank", help='e.g. "Winner", "Runner-up"')
    g.add_argument("--position", help='e.g. "1st Position"'); g.add_argument("--event", help='e.g. "Business Case Competition"')
    g.add_argument("--facts", help="JSON file: event, dates, fee, email, whatsapp, website, qr (see data\\facts_bizathon.json)")
    g.add_argument("--photo", help="optional team or event photo (.jpg/.png); replaces the trophy / sits in the middle")
    g = ap.add_argument_group("wording (optional: type it yourself, or let Kimi write it with --ask)")
    g.add_argument("--kicker", help='small line at the top, e.g. "RESULTS ANNOUNCED"'); g.add_argument("--headline", help='e.g. "CONGRATULATIONS"')
    g.add_argument("--message", help="one short line under the team / event"); g.add_argument("--cta", help='event button, e.g. "Register now"')
    g.add_argument("--input", help="sample poster or brief for Kimi to follow (.png .jpg .pdf .docx .txt)")
    g.add_argument("--notes", default="", help="extra instructions for Kimi")
    g = ap.add_argument_group("brand, Kimi and output")
    g.add_argument("--brand", help="brand from config.json: " + ", ".join(cfg.CFG.get("brands", {})))
    g.add_argument("--ask", action="store_true", help="ask Kimi for the wording (default key from config.json)")
    g.add_argument("--key-file", help="key file to use (implies --ask)")
    g.add_argument("--from-json", help="redraw a saved data\\poster_*.json (no API call)")
    g.add_argument("--out", help="output name without size suffix (default output\\posters\\<team or event>)")
    a = ap.parse_args()

    if a.from_json:
        with open(a.from_json, encoding="utf8") as fh: spec = json.load(fh)
        b = cfg.brand(a.brand or spec.get("_meta", {}).get("brand"))
    else:
        b = cfg.brand(a.brand)
        fields = {k: v for k, v in kc.read_facts(a.facts).items() if isinstance(v, (str, dict))}
        for k in ("team", "college", "rank", "position", "event"):
            if getattr(a, k): fields[k] = getattr(a, k)
        for k in ("website", "email", "whatsapp"):                      # winner posters: website only unless given in --facts
            if k not in fields and (k == "website" or a.template == "event") and b.get(k): fields[k] = b[k]
        if a.template == "winner" and not fields.get("team"): sys.exit("A winner poster needs --team (and usually --college, --rank, --event)")
        if a.template == "event" and not fields.get("event"): sys.exit("An event poster needs --event or a --facts file with an \"event\" entry")
        if a.ask or a.key_file:
            copy = ask_copy(a.template, fields, a.format, kc.read_input(a.input), a.notes, b, kc.read_key(cfg.key_file(a.key_file)))
        else:
            copy = default_copy(a.template, fields)
        spec = {"template": a.template, "fields": fields, "copy": copy, "_meta": {"brand": b["id"], "kimi": bool(a.ask or a.key_file)}}

    for k in ("kicker", "headline", "message", "cta"):                   # typed wording always wins
        if getattr(a, k): spec["copy"][k] = getattr(a, k)
    if a.photo and not os.path.exists(a.photo): sys.exit(f"Photo not found: {a.photo}")

    name = slug(spec["fields"].get("team") or spec["fields"].get("event"))
    base = a.out or os.path.join(cfg.folder("output_posters"), name)
    if not a.from_json:
        saved = cfg.saved_json(f"poster_{name}.json")
        with open(saved, "w", encoding="utf8") as fh: json.dump(spec, fh, indent=2, ensure_ascii=False)
        print("Saved wording to", saved, "(edit it and redraw with --from-json)")

    for fmt in (FORMATS if a.format == "all" else [a.format]):
        out = f"{base}_{fmt}.png"
        try:
            render(spec, fmt, b, a.photo).save(out, optimize=True)
        except PermissionError:
            sys.exit(f"Cannot write {out}. Is it open in another program?")
        print(f"Saved {out} ({FORMATS[fmt][0]}x{FORMATS[fmt][1]})")
    cap = spec["copy"].get("caption", ""); tags = " ".join(spec["copy"].get("hashtags", []))
    if cap or tags:
        with open(base + "_caption.txt", "w", encoding="utf8") as fh: fh.write((cap + "\n\n" + tags).strip() + "\n")
        print("Saved caption", base + "_caption.txt")
