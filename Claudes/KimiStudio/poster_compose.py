"""Composed poster renderer for make_design_poster.py.

Instead of one fixed template, the poster is built from an ordered list of SECTIONS chosen to fit the content:

    text     big hook line or paragraph          steps    2-4 icon + label items in a row
    prize    trophy banner (label / amount)      facts    dates / details with icons (calendar, clock ...)
    cards    2-4 icon cards                      stats    big numbers with small labels
    chips    wrapped topic pills                 pill     [TAG] short sentence
    cta      button                              contact  e-mail / phone row
    qr       QR card                             photo    optional photo (--photo)

plus a header style (banner | centered | left) and a theme (light | sunny | dark).
Everything is drawn at 2x and scaled down, so edges are smooth. Nothing is clipped: boxes grow to fit their text and
the whole stack is scaled down until it fits the poster.
"""
import math, os, re
from functools import lru_cache
from types import SimpleNamespace as NS

import numpy as np
from PIL import Image, ImageDraw, ImageFilter, ImageFont, ImageOps

import kimi_config as cfg
import kimi_common as kc

SS = 2
SIZES = {"square": (1080, 1080), "portrait": (1080, 1350), "story": (1080, 1920)}
FONT_FILES = {"black": "seguibl.ttf", "blackit": "seguibli.ttf", "bold": "segoeuib.ttf", "boldit": "segoeuiz.ttf",
              "semi": "seguisb.ttf", "semiit": "seguisbi.ttf", "reg": "segoeui.ttf", "light": "segoeuil.ttf"}
WHITE, INK = (255, 255, 255), (28, 20, 48)
SECTION_TYPES = ("logos", "text", "steps", "prize", "facts", "cards", "stats", "chips", "pill", "cta", "contact", "qr", "photo", "image")
THEMES = ("light", "sunny", "dark")
HEADERS = ("banner", "centered", "left", "none")      # "none": no title drawn (the poster brings its own title picture)


# ---------------------------------------------------------------- colour + text helpers
def hexrgb(h, fallback="#3D0066"):
    h = h if isinstance(h, str) and re.fullmatch(r"#[0-9A-Fa-f]{6}", h.strip()) else fallback
    return tuple(int(h.strip()[i:i + 2], 16) for i in (1, 3, 5))


def tint(c, t): return tuple(int(v + (255 - v) * t) for v in c)
def shade(c, t): return tuple(int(v * (1 - t)) for v in c)
def light(c): return 0.299 * c[0] + 0.587 * c[1] + 0.114 * c[2] > 165


@lru_cache(maxsize=None)
def _font(kind, px):
    for f in (FONT_FILES.get(kind, "segoeui.ttf"), "segoeuib.ttf", "arial.ttf"):
        p = os.path.join(cfg.asset("fonts_dir"), f)
        if os.path.exists(p): return ImageFont.truetype(p, px)
    return ImageFont.load_default()


def font(kind, size): return _font(kind, max(8, int(round(size * SS))))
def tw(s, kind, size): return font(kind, size).getlength(s) / SS


def wrap(text, kind, size, maxw):
    f = font(kind, size); out = []
    for para in str(text).split("\n"):
        cur = ""
        for w in para.split():
            t = (cur + " " + w).strip()
            if f.getlength(t) / SS <= maxw or not cur: cur = t
            else: out.append(cur); cur = w
        if cur: out.append(cur)
    return out


def balanced(text, kind, size, maxw):
    """Wrap to the fewest lines, then even the lines out."""
    lines = wrap(text, kind, size, maxw); n = len(lines)
    if n < 2 or n > 3: return lines
    words = str(text).split()
    if n == 2:
        best = min(range(1, len(words)), key=lambda i: max(tw(" ".join(words[:i]), kind, size), tw(" ".join(words[i:]), kind, size)))
        a, b = " ".join(words[:best]), " ".join(words[best:])
        if max(tw(a, kind, size), tw(b, kind, size)) <= maxw: return [a, b]
    return lines


def fit_size(text, kind, size, maxw, minsize=16):
    while size > minsize and tw(text, kind, size) > maxw: size -= 2
    return size


def T(d, x, y, s, kind, size, fill, anchor="la"):
    d.text((x * SS, y * SS), s, font=font(kind, size), fill=fill, anchor=anchor)


def spaced(d, cx, y, s, kind, size, fill, sp, anchor="c"):
    f = font(kind, size); w = sum(f.getlength(ch) for ch in s) / SS + sp * max(0, len(s) - 1)
    x = cx - w / 2 if anchor == "c" else cx
    for ch in s:
        d.text((x * SS, y * SS), ch, font=f, fill=fill); x += f.getlength(ch) / SS + sp
    return w


def spaced_w(s, kind, size, sp): return sum(font(kind, size).getlength(ch) for ch in s) / SS + sp * max(0, len(s) - 1)


# ---------------------------------------------------------------- drawing primitives (design units, drawn at SS x)
def rr(img, box, r, fill=None, outline=None, width=0):
    x0, y0, x1, y1 = [int(round(v * SS)) for v in box]; w, h = max(2, x1 - x0), max(2, y1 - y0)
    layer = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    ImageDraw.Draw(layer).rounded_rectangle((0, 0, w - 1, h - 1), int(r * SS), fill=fill, outline=outline, width=int(width * SS))
    img.alpha_composite(layer, (x0, y0))


def grad_rr(img, box, r, c0, c1, border=None, bw=0):
    x0, y0, x1, y1 = [int(round(v * SS)) for v in box]; w, h = max(2, x1 - x0), max(2, y1 - y0)
    xx, yy = np.meshgrid(np.linspace(0, 1, w), np.linspace(0, 1, h)); t = (xx * 0.75 + yy * 0.25)[..., None]
    arr = (np.array(c0) * (1 - t) + np.array(c1) * t).astype(np.uint8)
    layer = Image.fromarray(arr, "RGB").convert("RGBA")
    m = Image.new("L", (w, h), 0); ImageDraw.Draw(m).rounded_rectangle((0, 0, w - 1, h - 1), int(r * SS), fill=255)
    layer.putalpha(m)
    if border: ImageDraw.Draw(layer).rounded_rectangle((0, 0, w - 1, h - 1), int(r * SS), outline=border, width=int(bw * SS))
    img.alpha_composite(layer, (x0, y0))


def vline(img, x, y0, y1, color, w=2):
    ImageDraw.Draw(img).line((x * SS, y0 * SS, x * SS, y1 * SS), fill=color, width=int(w * SS))


def wave(img, W, H, y0, amp, phase, fill, freq=1.1):
    pts = [(x * SS, (y0 + amp * math.sin(x / W * 2 * math.pi * freq + phase)) * SS) for x in range(0, W + 1, 6)]
    pts += [(W * SS, H * SS), (0, H * SS)]
    ImageDraw.Draw(img).polygon(pts, fill=fill)


# ---------------------------------------------------------------- icons (vector, drawn 4x then scaled)
ICON_ALIASES = {
    "lightbulb": "idea", "bulb": "idea", "thinking": "idea", "innovation": "idea", "rocket": "rocket", "launch": "rocket", "start": "rocket",
    "team": "people", "group": "people", "users": "people", "students": "people", "community": "people", "compete": "people",
    "prize": "trophy", "winner": "trophy", "award": "medal", "badge": "medal", "certificate": "medal",
    "date": "calendar", "deadline": "calendar", "schedule": "calendar", "event": "calendar", "time": "clock", "duration": "clock",
    "tick": "check", "done": "check", "free": "check", "goal": "target", "aim": "target", "focus": "target",
    "message": "chat", "discussion": "chat", "ai": "chat", "chatgpt": "chat", "question": "chat", "talk": "chat",
    "research": "search", "investigate": "search", "explore": "search", "find": "search",
    "learn": "book", "study": "book", "read": "book", "education": "book", "money": "rupee", "cash": "rupee", "fee": "rupee", "price": "rupee",
    "location": "pin", "place": "pin", "venue": "pin", "web": "globe", "website": "globe", "online": "globe", "email": "mail",
    "call": "phone", "mobile": "phone", "energy": "bolt", "power": "bolt", "fast": "bolt", "computer": "laptop", "code": "laptop",
    "tech": "laptop", "graduate": "cap", "college": "cap", "career": "cap", "degree": "cap",
}
ICONS = ("idea", "rocket", "people", "trophy", "medal", "calendar", "clock", "check", "target", "chat", "search", "star", "book",
         "rupee", "pin", "globe", "mail", "phone", "whatsapp", "bolt", "laptop", "cap")


def _icon_tile(name, t, c, c2):
    Tt = t * 4; im = Image.new("RGBA", (Tt, Tt), (0, 0, 0, 0)); d = ImageDraw.Draw(im)
    u = lambda *v: [x * Tt for x in v]
    lw = max(2, int(Tt * 0.075)); c2 = c2 or c; W_ = WHITE
    if name == "idea":
        d.ellipse(u(.2, .04, .8, .64), outline=c, width=lw)
        d.rounded_rectangle(u(.36, .68, .64, .78), Tt * .03, fill=c); d.rounded_rectangle(u(.41, .82, .59, .92), Tt * .03, fill=c)
        d.line(u(.4, .42, .5, .28, .6, .42), fill=c2, width=lw)
        for a in (-160, -125, -90, -55, -20):
            ca, sa = math.cos(math.radians(a)), math.sin(math.radians(a))
            d.line(u(.5 + .38 * ca, .34 + .38 * sa, .5 + .49 * ca, .34 + .49 * sa), fill=c2, width=lw)
    elif name == "rocket":
        d.ellipse(u(.34, .06, .66, .74), fill=c)
        d.polygon(u(.36, .5, .14, .76, .38, .7), fill=c2); d.polygon(u(.64, .5, .86, .76, .62, .7), fill=c2)
        d.ellipse(u(.42, .26, .58, .42), fill=W_); d.polygon(u(.41, .74, .5, .97, .59, .74), fill=c2)
    elif name == "people":
        for (cx, cy, r) in ((.5, .26, .12), (.15, .38, .09), (.85, .38, .09)):
            d.ellipse(u(cx - r, cy - r, cx + r, cy + r), fill=c)
        d.pieslice(u(.26, .44, .74, 1.0), 180, 360, fill=c)
        d.pieslice(u(-.06, .52, .36, .98), 180, 360, fill=c2); d.pieslice(u(.64, .52, 1.06, .98), 180, 360, fill=c2)
    elif name == "trophy":
        d.polygon(u(.26, .08, .74, .08, .71, .42, .62, .58, .38, .58, .29, .42), fill=c)
        d.arc(u(.04, .14, .34, .46), 90, 270, fill=c, width=lw); d.arc(u(.66, .14, .96, .46), 270, 90, fill=c, width=lw)
        d.rectangle(u(.44, .58, .56, .74), fill=c); d.rounded_rectangle(u(.28, .74, .72, .92), Tt * .04, fill=c)
        d.polygon(u(.5, .16, .54, .27, .66, .27, .56, .34, .6, .45, .5, .38, .4, .45, .44, .34, .34, .27, .46, .27), fill=c2)
    elif name == "medal":
        d.polygon(u(.24, .02, .46, .02, .56, .48, .4, .48), fill=c2); d.polygon(u(.76, .02, .54, .02, .44, .48, .6, .48), fill=c)
        d.ellipse(u(.2, .4, .8, .98), fill=c); d.ellipse(u(.32, .52, .68, .86), outline=W_, width=lw)
    elif name == "calendar":
        d.rounded_rectangle(u(.08, .14, .92, .92), Tt * .1, outline=c, width=lw); d.line(u(.08, .38, .92, .38), fill=c, width=lw)
        d.rounded_rectangle(u(.28, .04, .35, .24), Tt * .03, fill=c); d.rounded_rectangle(u(.65, .04, .72, .24), Tt * .03, fill=c)
        for yy in (.54, .74):
            for xx in (.28, .5, .72): d.ellipse(u(xx - .04, yy - .04, xx + .04, yy + .04), fill=c2)
    elif name == "clock":
        d.ellipse(u(.06, .06, .94, .94), outline=c, width=lw); d.line(u(.5, .24, .5, .52, .72, .62), fill=c2, width=lw)
    elif name == "check":
        d.ellipse(u(.04, .04, .96, .96), fill=c); d.line(u(.27, .52, .44, .68, .74, .34), fill=W_, width=int(lw * 1.3), joint="curve")
    elif name == "target":
        d.ellipse(u(.04, .04, .96, .96), outline=c, width=lw); d.ellipse(u(.25, .25, .75, .75), outline=c, width=lw)
        d.ellipse(u(.42, .42, .58, .58), fill=c2)
    elif name == "chat":
        d.rounded_rectangle(u(.06, .12, .94, .72), Tt * .16, fill=c); d.polygon(u(.24, .68, .22, .93, .5, .7), fill=c)
        for xx in (.32, .5, .68): d.ellipse(u(xx - .05, .37, xx + .05, .47), fill=W_)
    elif name == "search":
        d.ellipse(u(.08, .08, .66, .66), outline=c, width=int(lw * 1.4)); d.line(u(.58, .58, .9, .9), fill=c2, width=int(lw * 1.9))
    elif name == "star":
        pts = []
        for i in range(10):
            r = .48 if i % 2 == 0 else .21; a = math.radians(-90 + i * 36); pts += [.5 + r * math.cos(a), .54 + r * math.sin(a)]
        d.polygon(u(*pts), fill=c)
    elif name == "book":
        d.polygon(u(.06, .2, .48, .3, .48, .9, .06, .8), fill=c); d.polygon(u(.52, .3, .94, .2, .94, .8, .52, .9), fill=c2)
    elif name == "rupee":
        d.ellipse(u(.04, .04, .96, .96), fill=c); f = _font("bold", int(Tt * .6))
        d.text((Tt * .5, Tt * .52), "\u20b9", font=f, fill=W_, anchor="mm")
    elif name == "pin":
        d.ellipse(u(.2, .04, .8, .64), fill=c); d.polygon(u(.24, .5, .76, .5, .5, .97), fill=c); d.ellipse(u(.39, .22, .61, .44), fill=W_)
    elif name == "globe":
        d.ellipse(u(.06, .06, .94, .94), outline=c, width=lw); d.ellipse(u(.32, .06, .68, .94), outline=c, width=lw)
        d.line(u(.06, .5, .94, .5), fill=c, width=lw); d.line(u(.14, .28, .86, .28), fill=c2, width=max(2, lw // 2)); d.line(u(.14, .72, .86, .72), fill=c2, width=max(2, lw // 2))
    elif name == "mail":
        d.rounded_rectangle(u(.04, .2, .96, .8), Tt * .07, outline=c, width=lw); d.line(u(.06, .24, .5, .56, .94, .24), fill=c2, width=lw)
    elif name == "phone":
        d.rounded_rectangle(u(.26, .04, .74, .96), Tt * .09, outline=c, width=lw); d.ellipse(u(.45, .82, .55, .9), fill=c2); d.line(u(.4, .13, .6, .13), fill=c2, width=lw)
    elif name == "whatsapp":                                   # WhatsApp green bubble with a white handset
        g = (37, 211, 102, 255)
        d.ellipse(u(.04, .04, .96, .94), fill=g); d.polygon(u(.06, .98, .12, .66, .34, .84), fill=g)
        d.arc(u(.27, .27, .73, .73), 105, 255, fill=W_, width=int(lw * 1.7))
        for ang in (105, 255):
            cx, cy = .5 + .23 * math.cos(math.radians(ang)), .5 + .23 * math.sin(math.radians(ang)); r = .065
            d.ellipse(u(cx - r, cy - r, cx + r, cy + r), fill=W_)
    elif name == "bolt":
        d.polygon(u(.58, .03, .2, .56, .46, .56, .38, .97, .8, .4, .52, .4), fill=c)
    elif name == "laptop":
        d.rounded_rectangle(u(.16, .14, .84, .64), Tt * .05, outline=c, width=lw); d.polygon(u(.04, .72, .96, .72, .88, .86, .12, .86), fill=c2)
    elif name == "cap":
        d.polygon(u(.5, .16, .98, .4, .5, .64, .02, .4), fill=c); d.polygon(u(.24, .54, .24, .76, .5, .88, .76, .76, .76, .54, .5, .68), fill=c2)
        d.line(u(.92, .44, .92, .74), fill=c, width=lw)
    else:
        return _icon_tile("star", t, c, c2)
    return im.resize((t, t), Image.LANCZOS)


@lru_cache(maxsize=None)
def brand_img(key):
    """OpenAI / ChatGPT brand artwork from config.json -> assets, cropped to its visible area."""
    im = Image.open(cfg.asset(key)).convert("RGBA"); box = im.getchannel("A").getbbox()
    return im.crop(box) if box else im


def icon(img, name, x, y, size, c, c2=None):
    if str(name).lower().strip() in ("openai", "chatgpt-logo"):          # white OpenAI blossom on a coloured disc
        t = max(8, int(size * SS)); disc = Image.new("RGBA", (t * 4, t * 4), (0, 0, 0, 0))
        ImageDraw.Draw(disc).ellipse((0, 0, t * 4 - 1, t * 4 - 1), fill=tuple(c[:3]) + (255,)); disc = disc.resize((t, t), Image.LANCZOS)
        bl = brand_img("openai_blossom_white"); bs = int(t * .56); bl = bl.resize((bs, int(bs * bl.height / bl.width)), Image.LANCZOS)
        disc.alpha_composite(bl, ((t - bl.width) // 2, (t - bl.height) // 2))
        img.alpha_composite(disc, (int(round(x * SS)), int(round(y * SS)))); return
    name = ICON_ALIASES.get(str(name).lower().strip(), str(name).lower().strip())
    if name not in ICONS: name = "star"
    t = max(8, int(size * SS)); img.alpha_composite(_icon_tile(name, t, c, c2), (int(round(x * SS)), int(round(y * SS))))


# ---------------------------------------------------------------- themes and backgrounds
def make_theme(name, P, S, A):
    on_a = INK if light(A) else WHITE
    if name == "dark":
        return NS(name=name, dark=True, ink=WHITE, head=WHITE, sub=tint(S, .8), kicker=A, panel=WHITE + (38,), line=WHITE + (80,),
                  icon=A, icon2=WHITE, chip_bg=WHITE + (40,), chip_fg=WHITE, num=A, pill_bg=WHITE + (36,), tag_bg=A, tag_fg=on_a,
                  card_title=A, foot_bg=WHITE + (40,), foot_fg=WHITE, banner0=shade(P, .25), banner1=shade(S, .05), banner_border=A + (255,),
                  on_accent=on_a, circle=S)
    if name == "sunny":
        return NS(name=name, dark=False, ink=INK, head=P, sub=shade(P, .05), kicker=P, panel=WHITE + (235,), line=P + (70,),
                  icon=P, icon2=S, chip_bg=WHITE + (255,), chip_fg=P, num=P, pill_bg=WHITE + (255,), tag_bg=P, tag_fg=WHITE,
                  card_title=P, foot_bg=P + (255,), foot_fg=WHITE, banner0=P, banner1=S, banner_border=None, on_accent=on_a, circle=WHITE)
    return NS(name="light", dark=False, ink=(40, 32, 60), head=P, sub=S, kicker=S, panel=tint(S, .9) + (255,), line=tint(S, .6) + (255,),
              icon=S, icon2=A, chip_bg=tint(S, .88) + (255,), chip_fg=P, num=S, pill_bg=tint(S, .85) + (255,), tag_bg=P, tag_fg=WHITE,
              card_title=P, foot_bg=P + (255,), foot_fg=WHITE, banner0=shade(P, .08), banner1=S, banner_border=None, on_accent=on_a, circle=tint(S, .82))


def bg_light(W, H, th, P, S, A):
    t = np.linspace(0, 1, H)[:, None]
    if th.name == "sunny": top, bot = np.array(tint(A, .72)), np.array(tint(A, .9))
    else: top, bot = np.array((255, 255, 255)), np.array(tint(S, .93))
    arr = (top + (bot - top) * t)[:, None, :].repeat(W, 1).astype(np.uint8)
    img = Image.fromarray(arr, "RGB").convert("RGBA"); lay = Image.new("RGBA", (W * SS, H * SS), (0, 0, 0, 0)); d = ImageDraw.Draw(lay)
    d.ellipse(((W * .62) * SS, (-W * .30) * SS, (W * 1.25) * SS, (W * .33) * SS), fill=th.circle + (170,))
    d.ellipse(((W * .78) * SS, (-W * .12) * SS, (W * 1.15) * SS, (W * .22) * SS), fill=(A + (60,) if th.name != "sunny" else WHITE + (110,)))
    d.ellipse(((-W * .25) * SS, (H * .52) * SS, (W * .22) * SS, (H * .52 + W * .47) * SS), fill=th.circle + (110,))
    big = Image.new("RGBA", (W * SS, H * SS), (255, 255, 255, 0)); big.alpha_composite(img.resize((W * SS, H * SS), Image.BILINEAR))
    big.alpha_composite(lay)
    wave(big, W, H, H - 112, 14, 0.4, (tint(S, .7) if th.name != "sunny" else tint(P, .55)) + (255,))
    wave(big, W, H, H - 84, 11, 2.2, (S if th.name != "sunny" else shade(P, .0)) + (255,), freq=1.4)
    wave(big, W, H, H - 60, 8, 4.0, (P if th.name != "sunny" else shade(P, .25)) + (255,), freq=1.0)
    return big


# ---------------------------------------------------------------- section builders: each returns (height, draw_fn(img, d, y)) or None
def b_logo(c):
    if not c.logo: return None
    lh = 56 * c.k; lw = c.logo.width * lh / c.logo.height
    if lw > c.CW * .55: lw = c.CW * .55; lh = c.logo.height * lw / c.logo.width
    im = c.logo.resize((max(2, int(lw * SS)), max(2, int(lh * SS))), Image.LANCZOS)
    if c.th.dark:
        cw_, ch_ = lw + 52, lh + 30
        def fn(img, d, y):
            x = (c.W - cw_) / 2; rr(img, (x, y, x + cw_, y + ch_), ch_ / 2, fill=WHITE + (255,)); img.alpha_composite(im, (int((x + 26) * SS), int((y + 15) * SS)))
        return ch_, fn
    def fn(img, d, y):
        x = c.M if c.header != "centered" else (c.W - lw) / 2; img.alpha_composite(im, (int(x * SS), int(y * SS)))
    return lh, fn


def h_banner(c):
    cp, th, k, CW, M = c.cp, c.th, c.k, c.CW, c.M
    pad = 30 * k; mw = CW - 2 * pad - (230 * k if getattr(c, "badge", None) is not None else 0)
    head = (cp.get("headline") or "").upper(); size = 128 * k; lines = [head]
    while True:
        lines = wrap(head, "blackit", size, mw)
        if (len(lines) == 1 and tw(lines[0], "blackit", size) <= mw) or size <= 70 * k: break
        size -= 4
    if len(lines) > 1:
        size = 100 * k
        while True:
            lines = balanced(head, "blackit", size, mw)
            if (len(lines) <= 2 and all(tw(x, "blackit", size) <= mw for x in lines)) or size <= 46 * k: break
            size -= 3
    lh = size * 1.08; head_h = lh * len(lines)
    kick = (cp.get("kicker") or "").upper(); ks = fit_size(kick, "bold", 31 * k, mw - 150 * k, 16) if kick else 0
    kick_h = ks * 1.5 if kick else 0
    tag = cp.get("subhead") or ""; tsz = 36 * k; tlines = wrap(tag, "boldit", tsz, mw - 56 * k) if tag else []
    while tlines and len(tlines) > 2 and tsz > 22 * k: tsz -= 2; tlines = wrap(tag, "boldit", tsz, mw - 56 * k)
    strip_h = (len(tlines) * tsz * 1.25 + 24 * k) if tlines else 0
    h = pad * .8 + head_h + (8 * k + kick_h if kick else 0) + (14 * k + strip_h if tlines else 0) + pad * (.7 if tlines else .9)
    def fn(img, d, y):
        grad_rr(img, (M, y, M + CW, y + h), 30 * k, th.banner0, th.banner1, th.banner_border, 3)
        bd = getattr(c, "badge", None)
        yy = y + pad * .8
        for ln in lines: T(d, c.W / 2, yy, ln, "blackit", size, c.A, "ma"); yy += lh
        if kick:
            yy += 8 * k; cx = c.W / 2; w = spaced_w(kick, "bold", ks, 3 * k)
            spaced(d, cx, yy, kick, "bold", ks, WHITE, 3 * k)
            ly = yy + ks * .72; x0 = M + pad; x1 = cx - w / 2 - 18 * k
            if x1 - x0 > 24: d.line((x0 * SS, ly * SS, x1 * SS, ly * SS), fill=WHITE + (200,), width=int(2 * SS))
            x0 = cx + w / 2 + 18 * k; x1 = M + CW - pad
            if x1 - x0 > 24: d.line((x0 * SS, ly * SS, x1 * SS, ly * SS), fill=WHITE + (200,), width=int(2 * SS))
            yy += kick_h
        if tlines:
            yy += 14 * k - 8 * k if kick else 14 * k
            rr(img, (M + 22 * k, yy, M + CW - 22 * k, yy + strip_h), strip_h / 2 if len(tlines) == 1 else 22 * k, fill=c.A + (255,))
            ty = yy + 12 * k
            for ln in tlines: T(d, c.W / 2, ty, ln, "boldit", tsz, th.on_accent if light(c.A) else WHITE, "ma"); ty += tsz * 1.25
        if bd is not None:                              # round seal overlapping the top-right corner of the banner
            bs = 196 * k; bi = bd.resize((int(bs * SS), int(bs * SS)), Image.LANCZOS)
            sh = Image.new("RGBA", bi.size, (0, 0, 0, 0)); sh.putalpha(bi.getchannel("A").point(lambda v: v * 90 // 255)); sh = sh.filter(ImageFilter.GaussianBlur(6 * k * SS))
            bx = M + CW - bs * .80; by = y - bs * .30
            img.alpha_composite(sh, (int(bx * SS), int((by + 7 * k) * SS))); img.alpha_composite(bi, (int(bx * SS), int(by * SS)))
    return h, fn


def h_centered(c):
    cp, th, k, CW = c.cp, c.th, c.k, c.CW
    head = (cp.get("headline") or "")
    if c.hcase == "upper": head = head.upper()
    size = 112 * k
    while True:
        lines = balanced(head, "black", size, CW)
        if (len(lines) <= 2 and all(tw(x, "black", size) <= CW for x in lines)) or size <= 40 * k: break
        size -= 3
    lh = size * 1.1
    kick = (cp.get("kicker") or "").upper(); ks = 28 * k
    while kick and spaced_w(kick, "bold", ks, 6 * k) > CW and ks > 14: ks -= 2
    sub = cp.get("subhead") or ""; ssz = 36 * k; slines = wrap(sub, "semi", ssz, CW) if sub else []
    h = (ks * 1.7 if kick else 0) + lh * len(lines) + (14 * k + len(slines) * ssz * 1.25 if slines else 0)
    def fn(img, d, y):
        if kick: spaced(d, c.W / 2, y, kick, "bold", ks, th.kicker, 6 * k); y += ks * 1.7
        for ln in lines: T(d, c.W / 2, y, ln, "black", size, th.head, "ma"); y += lh
        y += 14 * k
        for ln in slines: T(d, c.W / 2, y, ln, "semi", ssz, th.sub, "ma"); y += ssz * 1.25
    return h, fn


def h_left(c):
    cp, th, k, CW, M = c.cp, c.th, c.k, c.CW, c.M
    head = (cp.get("headline") or "")
    if c.hcase == "upper": head = head.upper()
    size = 108 * k
    while True:
        lines = wrap(head, "black", size, CW)
        if (len(lines) <= 3 and all(tw(x, "black", size) <= CW for x in lines)) or size <= 44 * k: break
        size -= 3
    lh = size * 1.08
    kick = (cp.get("kicker") or "").upper(); ks = fit_size(kick, "bold", 28 * k, CW - 40 * k, 14) if kick else 0
    sub = cp.get("subhead") or ""; ssz = 36 * k; slines = balanced(sub, "semi", ssz, CW) if sub else []     # balanced: no one-word last line
    h = (ks * 1.7 if kick else 0) + lh * len(lines) + 22 * k + (len(slines) * ssz * 1.25 + 4 * k if slines else 0)
    def fn(img, d, y):
        if kick:
            rr(img, (M, y + ks * .15, M + 12 * k, y + ks * 1.05), 4 * k, fill=c.A + (255,)); spaced(d, M + 24 * k, y, kick, "bold", ks, th.kicker, 5 * k, anchor="l"); y += ks * 1.7
        for ln in lines: T(d, M, y, ln, "black", size, th.head); y += lh
        rr(img, (M, y + 4 * k, M + 130 * k, y + 14 * k), 5 * k, fill=c.A + (255,)); y += 22 * k
        for ln in slines: T(d, M, y, ln, "semi", ssz, th.sub); y += ssz * 1.25
    return h, fn


def s_text(c, s):
    txt = str(s.get("text") or "").strip()
    if not txt: return None
    style = s.get("style", "normal"); k, th = c.k, c.th
    kind, size, col = ("bold", 40 * k, th.head) if style == "big" else (("semiit", 34 * k, th.head) if style == "quote" else ("reg", 29 * k, th.ink))
    maxw = c.CW * (.96 if style != "quote" else .88)
    if style == "quote": txt = "\u201c" + txt.strip("\"\u201c\u201d") + "\u201d"
    lines = wrap(txt, kind, size, maxw); lh = size * 1.32; left = c.header == "left"
    def fn(img, d, y):
        for ln in lines:
            if left: T(d, c.M, y, ln, kind, size, col)
            else: T(d, c.W / 2, y, ln, kind, size, col, "ma")
            y += lh
    return lh * len(lines), fn


def s_steps(c, s):
    items = [i for i in (s.get("items") or []) if isinstance(i, dict) and str(i.get("label", "")).strip()][:4]
    if len(items) < 2: return None
    k, th, n = c.k, c.th, len(items); cw = c.CW / n; stacked = cw < 250
    isz = 46 * k; lsz = 27 * k if not stacked else 25 * k
    if getattr(c, "cap", None): lsz = min(lsz, c.cap)           # step labels and one-row topics share one text size
    c.lbl_size = lsz
    wraps = [wrap(i["label"], "semi", lsz, (cw - 28 * k) if stacked else (cw - isz - 34 * k)) for i in items]
    nl = max(len(w) for w in wraps); lh = lsz * 1.25
    h = (isz + 8 * k + nl * lh) if stacked else max(isz + 8 * k, nl * lh)
    def fn(img, d, y):
        for i, it in enumerate(items):
            x0 = c.M + i * cw
            if i: vline(img, x0, y + 2, y + h - 2, th.line)
            if stacked:
                icon(img, it.get("icon", "star"), x0 + cw / 2 - isz / 2, y, isz, th.icon, th.icon2); ty = y + isz + 8 * k
                for ln in wraps[i]: T(d, x0 + cw / 2, ty, ln, "semi", lsz, th.ink, "ma"); ty += lh
            else:
                icon(img, it.get("icon", "star"), x0 + 18 * k, y + (h - isz) / 2, isz, th.icon, th.icon2)
                ty = y + (h - len(wraps[i]) * lh) / 2
                for ln in wraps[i]: T(d, x0 + 18 * k + isz + 14 * k, ty, ln, "semi", lsz, th.ink); ty += lh
    return h, fn


def s_prize(c, s):
    """One prize: trophy on the left, label + big amount centred, a faded medal on the right (the box never looks empty).
    Several prizes: give "tiers": [{"label": "FIRST PRIZE", "amount": "..."}, ...] and each tier gets its own column."""
    tiers = [t for t in (s.get("tiers") or []) if isinstance(t, dict) and str(t.get("amount", "")).strip()][:3]
    if not tiers:
        label = str(s.get("label") or "").strip(); amount = str(s.get("amount") or s.get("title") or "").strip()
        if not (label or amount): return None
        tiers = [{"label": label, "amount": amount}]
    sub = str(s.get("sub") or "").strip()
    k, th, CW, M = c.k, c.th, c.CW, c.M; pad = 26 * k; isz = 104 * k
    # Rule: the first prize is shown alone when it fills the banner; if the banner would look empty
    # (the amount takes less than ~55% of the free width), the next prize(s) from the material are added as columns.
    free = CW - 2 * pad - isz * 1.8 - 24 * k
    first_w = tw(tiers[0]["amount"].upper(), "black", fit_size(tiers[0]["amount"].upper(), "black", 92 * k, free, 28 * k))
    n = len(tiers) if (len(tiers) > 1 and first_w < .55 * free) else 1; tiers = tiers[:n]
    x0 = M + pad + isz + 12 * k; x1 = M + CW - pad - (isz + 12 * k if n == 1 else 0); cw = (x1 - x0) / n
    lsz = float(s.get("label_size") or 40) * k; ssz = 27 * k                       # "FIRST PRIZE" label: large and readable
    big = float(s.get("amount_size") or (122 if n == 1 else 78))                   # single prize: use the empty width, not just 92px
    asz = min(fit_size(t["amount"].upper(), "black", big * k, cw - 24 * k, 28 * k) for t in tiers)
    slines = wrap(sub, "semi", ssz, x1 - x0) if sub else []
    inner = lsz * 1.5 + asz * 1.1 + (len(slines) * ssz * 1.28 + 8 * k if slines else 0)
    h = max(inner, isz) + 2 * pad * .85
    def fn(img, d, y):
        grad_rr(img, (M, y, M + CW, y + h), 28 * k, th.banner0, th.banner1, th.banner_border, 3)
        yy = y + (h - inner) / 2
        bb = font("black", asz).getbbox("0", anchor="la"); acy = yy + lsz * 1.5 + (bb[1] + bb[3]) / 2 / SS      # visual centre of the digits
        icon(img, "trophy", M + pad, acy - isz / 2, isz, c.A, WHITE)                                          # trophies sit at the amount's mid-level
        if n == 1: icon(img, "trophy", M + CW - pad - isz, acy - isz / 2, isz, c.A, WHITE)
        for i, t in enumerate(tiers):
            cx = x0 + cw * i + cw / 2
            if i: vline(img, x0 + cw * i, yy + 4, yy + lsz * 1.5 + asz * 1.1 - 4, WHITE + (110,))
            if t.get("label"): spaced(d, cx, yy, str(t["label"]).upper(), "bold", lsz, WHITE, 4 * k)
            T(d, cx, yy + lsz * 1.5, t["amount"].upper(), "black", asz, c.A, "ma")
        yy += lsz * 1.5 + asz * 1.1 + 8 * k
        for ln in slines: T(d, (x0 + x1) / 2, yy, ln, "semi", ssz, WHITE, "ma"); yy += ssz * 1.28
    return h, fn


def s_facts(c, s):
    items = [i for i in (s.get("items") or []) if isinstance(i, dict) and (str(i.get("value", "")).strip() or str(i.get("label", "")).strip())][:6]
    if not items: return None
    k, th, n = c.k, c.th, len(items); cols = 3 if n in (3, 6) else (2 if n in (2, 4, 5) else 1)
    cols = min(cols, n); cw = c.CW / cols; isz = 48 * k; lsz, vsz = 22 * k, 28 * k
    cells = []
    for it in items:
        mw = cw - isz - 36 * k
        lab = wrap(str(it.get("label", "")), "reg", lsz, mw); val = wrap(str(it.get("value", "")), "bold", vsz, mw)
        cells.append((it, lab, val, len(lab) * lsz * 1.25 + len(val) * vsz * 1.22))
    rows = [cells[i:i + cols] for i in range(0, n, cols)]; rh = [max(isz, max(x[3] for x in r)) for r in rows]; rg = 20 * k
    h = sum(rh) + rg * (len(rows) - 1)
    def fn(img, d, y):
        for r, row in enumerate(rows):
            for i, (it, lab, val, th_) in enumerate(row):
                x0 = c.M + i * cw
                if i: vline(img, x0, y + 2, y + rh[r] - 2, th.line)
                icon(img, it.get("icon", "calendar"), x0 + 16 * k, y + (rh[r] - isz) / 2, isz, th.icon, th.icon2)
                ty = y + (rh[r] - th_) / 2
                for ln in lab: T(d, x0 + 16 * k + isz + 14 * k, ty, ln, "reg", lsz, th.sub if th.dark else th.ink); ty += lsz * 1.25
                for ln in val: T(d, x0 + 16 * k + isz + 14 * k, ty, ln, "bold", vsz, th.head if not th.dark else WHITE); ty += vsz * 1.22
            y += rh[r] + rg
    return h, fn


def s_cards(c, s):
    items = [i for i in (s.get("items") or []) if isinstance(i, dict) and (str(i.get("title", "")).strip() or str(i.get("text", "")).strip())][:4]
    if not items: return None
    k, th, n = c.k, c.th, len(items); CW, M = c.CW, c.M; gx, gy = 18 * k, 16 * k; pad = 20 * k
    if n == 3 or n == 1:                                    # full-width horizontal cards
        isz = 54 * k; mw = CW - 2 * pad - isz - 20 * k; tsz, bsz = 29 * k, 23 * k; rows = []
        for it in items:
            tl = wrap(it.get("title", ""), "black", tsz, mw); bl = wrap(it.get("text", ""), "reg", bsz, mw)
            rows.append((it, tl, bl, max(isz, len(tl) * tsz * 1.15 + len(bl) * bsz * 1.28 + 4 * k) + 2 * pad * .8))
        h = sum(r[3] for r in rows) + gy * (n - 1)
        def fn(img, d, y):
            for it, tl, bl, rh in rows:
                rr(img, (M, y, M + CW, y + rh), 24 * k, fill=th.panel)
                icon(img, it.get("icon", "star"), M + pad, y + (rh - isz) / 2, isz, th.icon, th.icon2)
                ty = y + (rh - (len(tl) * tsz * 1.15 + len(bl) * bsz * 1.28 + 4 * k)) / 2
                for ln in tl: T(d, M + pad + isz + 20 * k, ty, ln, "black", tsz, th.card_title); ty += tsz * 1.15
                ty += 4 * k
                for ln in bl: T(d, M + pad + isz + 20 * k, ty, ln, "reg", bsz, th.ink); ty += bsz * 1.28
                y += rh + gy
        return h, fn
    cols = 2; cw = (CW - gx) / 2; isz = 44 * k; tsz, bsz = 28 * k, 22.5 * k; cells = []
    for it in items:
        tl = wrap(it.get("title", ""), "black", tsz, cw - 2 * pad); bl = wrap(it.get("text", ""), "reg", bsz, cw - 2 * pad)
        cells.append((it, tl, bl, pad + isz + 10 * k + len(tl) * tsz * 1.15 + len(bl) * bsz * 1.28 + pad * .8))
    rws = [cells[i:i + cols] for i in range(0, n, cols)]; rh = [max(x[3] for x in r) for r in rws]; h = sum(rh) + gy * (len(rws) - 1)
    def fn(img, d, y):
        for r, row in enumerate(rws):
            for i, (it, tl, bl, _) in enumerate(row):
                x = M + i * (cw + gx); rr(img, (x, y, x + cw, y + rh[r]), 24 * k, fill=th.panel)
                icon(img, it.get("icon", "star"), x + pad, y + pad * .9, isz, th.icon, th.icon2); ty = y + pad * .9 + isz + 10 * k
                for ln in tl: T(d, x + pad, ty, ln, "black", tsz, th.card_title); ty += tsz * 1.15
                for ln in bl: T(d, x + pad, ty, ln, "reg", bsz, th.ink); ty += bsz * 1.28
            y += rh[r] + gy
    return h, fn


def s_stats(c, s):
    items = [i for i in (s.get("items") or []) if isinstance(i, dict) and str(i.get("value", "")).strip()][:4]
    if not items: return None
    k, th, n = c.k, c.th, len(items); cw = c.CW / n; vsz = 66 * k; lsz = 22 * k
    vs = [fit_size(str(i["value"]), "black", vsz, cw - 24 * k, 28) for i in items]
    ls = [wrap(i.get("label", ""), "semi", lsz, cw - 28 * k) for i in items]; nl = max([len(x) for x in ls] + [0])
    h = max(vs) * 1.1 + nl * lsz * 1.25 + 4 * k
    def fn(img, d, y):
        for i, it in enumerate(items):
            x0 = c.M + i * cw
            if i: vline(img, x0, y + 6, y + h - 6, th.line)
            T(d, x0 + cw / 2, y, str(it["value"]), "black", vs[i], th.num, "ma"); ty = y + max(vs) * 1.1
            for ln in ls[i]: T(d, x0 + cw / 2, ty, ln, "semi", lsz, th.ink, "ma"); ty += lsz * 1.25
    return h, fn


def chip_fit_size(items, k, CW, start):
    """Largest font size (<= start) at which all chips fit on one row."""
    sz, pad_x, gx = start, 22 * k, 8 * k
    while sz > 14 * k and sum(tw(it, "semi", sz) + pad_x for it in items) + gx * (len(items) - 1) > CW: sz -= .5 * k
    return sz


def s_chips(c, s):
    items = [str(x).strip() for x in (s.get("items") or []) if str(x).strip()]
    if not items: return None
    k, th, CW = c.k, c.th, c.CW; title = str(s.get("title") or "").strip(); tsz = 30 * k; csz = 25 * k; ch = 46 * k; gx, gy = 12 * k, 12 * k
    pad_x = 40 * k
    if str(s.get("one_line", "")).lower() in ("1", "true", "yes"):      # tight chips, font shrinks only as much as needed to fit one row
        pad_x, gx = 22 * k, 8 * k
        csz = getattr(c, "cap", None) or chip_fit_size(items, k, CW, 25 * k)      # same size as the step labels ("Choose a real problem")
        ch = max(34 * k, csz * 1.9)
    tl = wrap(title, "black", tsz, CW) if title else []
    rows, cur, curw = [], [], 0
    for it in items:
        w = tw(it, "semi", csz) + pad_x
        if cur and curw + gx + w > CW: rows.append((cur, curw)); cur, curw = [], 0
        cur.append((it, w)); curw += w + (gx if len(cur) > 1 else 0)
    if cur: rows.append((cur, curw))
    h = (len(tl) * tsz * 1.2 + 12 * k if tl else 0) + len(rows) * ch + gy * (len(rows) - 1)
    def fn(img, d, y):
        for ln in tl: T(d, c.W / 2, y, ln, "black", tsz, th.head, "ma"); y += tsz * 1.2
        if tl: y += 12 * k
        for row, rw in rows:
            x = (c.W - rw) / 2
            for it, w in row:
                if it.startswith("+"):          # "+ more": accent-filled chip so it reads as "and more", not as another topic
                    rr(img, (x, y, x + w, y + ch), ch / 2, fill=c.A + (255,)); T(d, x + w / 2, y + ch / 2, it, "black", csz, th.on_accent, "mm")
                else:
                    rr(img, (x, y, x + w, y + ch), ch / 2, fill=th.chip_bg); T(d, x + w / 2, y + ch / 2, it, "semi", csz, th.chip_fg, "mm")
                x += w + gx
            y += ch + gy
    return h, fn


def s_pill(c, s):
    tag = str(s.get("tag") or "").strip().upper(); txt = str(s.get("text") or "").strip()
    if not (tag or txt): return None
    k, th, CW = c.k, c.th, c.CW; sz = 30 * k
    while sz > 18 and tw(tag, "black", sz) + tw(txt, "semi", sz) + 120 * k > CW: sz -= 2
    tgw = tw(tag, "black", sz) + 44 * k if tag else 0; txw = tw(txt, "semi", sz) + 36 * k if txt else 0; w = tgw + txw + 12 * k; ph = sz * 2.1
    def fn(img, d, y):
        x = (c.W - w) / 2; rr(img, (x, y, x + w, y + ph), ph / 2, fill=th.pill_bg)
        if tag:
            rr(img, (x + 6 * k, y + 6 * k, x + 6 * k + tgw, y + ph - 6 * k), (ph - 12 * k) / 2, fill=th.tag_bg + (255,)); T(d, x + 6 * k + tgw / 2, y + ph / 2, tag, "black", sz, th.tag_fg, "mm")
        if txt: T(d, x + 6 * k + tgw + txw / 2, y + ph / 2, txt, "semi", sz, th.ink, "mm")
    return ph, fn


def s_cta(c, s):
    label = str(s.get("text") or s.get("label") or "").strip().upper()
    if not label: return None
    k, th = c.k, c.th; sub = str(s.get("sub") or "").strip(); sz = fit_size(label, "black", 42 * k, c.CW - 150 * k, 20)
    w = tw(label, "black", sz) + 120 * k; bh = sz * 1.95; ssz = 24 * k; sl = wrap(sub, "semi", ssz, c.CW) if sub else []
    on = INK if light(c.A) else WHITE
    def fn(img, d, y):
        x = (c.W - w) / 2
        sh = Image.new("RGBA", (int(w * SS) + 80, int(bh * SS) + 80), (0, 0, 0, 0)); ImageDraw.Draw(sh).rounded_rectangle((40, 52, 40 + int(w * SS), 52 + int(bh * SS)), int(bh * SS / 2), fill=(0, 0, 0, 70))
        img.alpha_composite(sh.filter(ImageFilter.GaussianBlur(10)), (int(x * SS) - 40, int(y * SS) - 40))
        rr(img, (x, y, x + w, y + bh), bh / 2, fill=c.A + (255,), outline=(255, 255, 255, 120) if th.dark else None, width=2)
        T(d, c.W / 2, y + bh / 2, label, "black", sz, on, "mm"); yy = y + bh + 8 * k
        for ln in sl: T(d, c.W / 2, yy, ln, "semi", ssz, th.sub if th.dark else th.ink, "ma"); yy += ssz * 1.25
    return bh + (8 * k + len(sl) * ssz * 1.25 if sl else 0), fn


def s_contact(c, s):
    f = c.f; k, th = c.k, c.th; items = []
    if f.get("email"): items.append(("mail", f["email"]))
    if f.get("whatsapp"): items.append(("whatsapp", f["whatsapp"]))
    if not items: return None
    sz = float(s.get("size") or 35) * k                                  # big and readable; shrinks only if one row would not fit
    while True:
        isz = sz * 1.3; widths = [isz + 12 * k + tw(t, "bold", sz) for _, t in items]; total = sum(widths) + 44 * k * (len(items) - 1)
        if total <= c.CW or sz <= 28 * k: break
        sz -= 1
    stacked = total > c.CW; h = len(items) * (isz + 8 * k) - 8 * k if stacked else isz
    def fn(img, d, y):
        if stacked:
            for (ic, t), w in zip(items, widths):
                x = (c.W - w) / 2; icon(img, ic, x, y, isz, th.icon, th.icon2); T(d, x + isz + 12 * k, y + isz / 2, t, "bold", sz, th.ink, "lm"); y += isz + 8 * k
        else:
            x = (c.W - total) / 2
            for i, ((ic, t), w) in enumerate(zip(items, widths)):
                if i: vline(img, x - 22 * k, y + 2, y + isz - 2, th.line)
                icon(img, ic, x, y, isz, th.icon, th.icon2); T(d, x + isz + 12 * k, y + isz / 2, t, "bold", sz, th.ink, "lm"); x += w + 44 * k
    return h, fn


def s_qr(c, s):
    qr = c.f.get("qr")
    if not qr: return None
    from make_design_poster import make_qr
    k, th = c.k, c.th; qs = int(190 * k); lab = (str(s.get("label") or "").strip() or "Scan for details").upper(); lsz = 22 * k
    cw_ = max(qs, tw(lab, "bold", lsz)) + 44 * k; ch_ = qs + 30 * k + lsz * 1.6; qi = make_qr(qr, qs * SS).convert("RGBA")
    def fn(img, d, y):
        x = (c.W - cw_) / 2; rr(img, (x, y, x + cw_, y + ch_), 22 * k, fill=WHITE + (255,))
        img.alpha_composite(qi, (int((c.W - qs) / 2 * SS), int((y + 15 * k) * SS))); T(d, c.W / 2, y + qs + 22 * k, lab, "bold", lsz, c.P, "ma")
    return ch_, fn


def s_photo(c, s):
    if not c.photo: return None
    k = c.k; ph = int(min(c.CW * .52, 380) * k); im = ImageOps.fit(Image.open(c.photo).convert("RGB"), (int(c.CW * SS), int(ph * SS)), Image.LANCZOS, centering=(.5, .4)).convert("RGBA")
    m = Image.new("L", im.size, 0); ImageDraw.Draw(m).rounded_rectangle((0, 0, im.width - 1, im.height - 1), int(28 * k * SS), fill=255); im.putalpha(m)
    def fn(img, d, y): img.alpha_composite(im, (int(c.M * SS), int(y * SS)))
    return ph, fn


ASSETS = {"cadra_wordmark": "data/_cache/cadra_wordmark.png", "cadra_badge": "data/_cache/cadra_badge.png", "cadra_terminal": "data/_cache/cadra_terminal.png", "cadra_header": "data/_cache/cadra_header.png"}


def asset_path(s):
    p = s.get("path") or ASSETS.get(str(s.get("name", "")).strip())
    if p and not os.path.isabs(p): p = os.path.join(os.path.dirname(os.path.abspath(__file__)), p)
    return p if p and os.path.exists(p) else None


def s_image(c, s):
    """Any picture from a file path, centred, rounded corners. s["path"], s["width"] = share of the content width (0.2 to 1)."""
    p = asset_path(s)
    if not p: return None
    k = c.k; fr = min(1.0, max(.2, float(s.get("width") or .8)))
    src = Image.open(p).convert("RGBA"); w = c.CW * fr; h = w * src.height / src.width
    im = src.resize((int(w * SS), int(h * SS)), Image.LANCZOS)
    m = Image.new("L", im.size, 0); ImageDraw.Draw(m).rounded_rectangle((0, 0, im.width - 1, im.height - 1), int(20 * k * SS), fill=255); im.putalpha(m)
    bd = getattr(c, "badge", None) if s.get("name") == "cadra_wordmark" else None
    def fn(img, d, y):
        x0 = (c.W - w) / 2; img.alpha_composite(im, (int(x0 * SS), int(y * SS)))
        if bd is not None:                               # the round seal sits on the right end of the title picture
            bs = 168 * k; paste_badge(img, bd, x0 + w - bs * .55, y - bs * .34, bs, k)
    return h, fn


def paste_badge(img, bd, bx, by, bs, k):
    bi = bd.resize((int(bs * SS), int(bs * SS)), Image.LANCZOS)
    sh = Image.new("RGBA", bi.size, (0, 0, 0, 0)); sh.putalpha(bi.getchannel("A").point(lambda v: v * 90 // 255)); sh = sh.filter(ImageFilter.GaussianBlur(6 * k * SS))
    img.alpha_composite(sh, (int(bx * SS), int((by + 7 * k) * SS))); img.alpha_composite(bi, (int(bx * SS), int(by * SS)))


def b_footer(c):
    """Bottom sign-off pill: [brand logo | globe + website]. With design.logo_position = "footer" the logo lives here."""
    site = (c.f.get("website") or "").strip(); lg = getattr(c, "footer_logo", None)
    if not site and lg is None: return None
    k, th = c.k, c.th; sz = fit_size(site, "bold", 28 * k, c.CW - 120 * k - (250 * k if lg is not None else 0), 16) if site else 26 * k
    isz = sz * 1.2; ph = sz * 2.2 if lg is None else sz * 2.5
    fg, bg = th.foot_fg, th.foot_bg
    if th.name == "sunny": bg, fg = c.A + (255,), (INK if light(c.A) else WHITE)
    if th.name == "light": bg = (255, 255, 255, 255); fg = c.P
    lw = lh = 0
    if lg is not None:
        bg, fg = (255, 255, 255, 255), c.P                          # the logo is dark artwork: always sits on a white pill
        lh = ph - 18 * k; lw = lg.width * lh / lg.height
        lgi = lg.resize((max(2, int(lw * SS)), max(2, int(lh * SS))), Image.LANCZOS)
    wtxt = (isz + 14 * k + tw(site, "bold", sz)) if site else 0
    w = 26 * k + (lw + (28 * k + 2 + 28 * k if site else 0) if lg is not None else 0) + wtxt + 26 * k
    def fn(img, d, y):
        x = (c.W - w) / 2; rr(img, (x, y, x + w, y + ph), ph / 2, fill=bg); cx = x + 26 * k
        if lg is not None:
            img.alpha_composite(lgi, (int(cx * SS), int((y + (ph - lh) / 2) * SS))); cx += lw
            if site: vline(img, cx + 28 * k, y + ph * .22, y + ph * .78, th.line if th.name != "dark" else c.P + (90,)); cx += 28 * k + 2 + 28 * k
        if site:
            col = fg[:3] if th.name != "dark" or lg is not None else WHITE
            icon(img, "globe", cx, y + (ph - isz) / 2, isz, col, col); T(d, cx + isz + 14 * k, y + ph / 2, site, "bold", sz, fg, "lm")
    return ph, fn


def s_logos(c, s):
    """Small dark pill with the OpenAI blossom and wordmark (the white artwork needs a dark background)."""
    sc = float(s.get("scale") or 1); k = c.k; bh = 36 * k * sc; wh = 24 * k * sc
    bl = brand_img("openai_blossom_white"); wm = brand_img("openai_wordmark_white")
    bw = bh * bl.width / bl.height; ww = wh * wm.width / wm.height; padx, gap_ = 26 * k * sc, 14 * k * sc; ph = bh + 24 * k * sc; w = padx * 2 + bw + gap_ + ww
    bli = bl.resize((int(bw * SS), int(bh * SS)), Image.LANCZOS); wmi = wm.resize((int(ww * SS), int(wh * SS)), Image.LANCZOS)
    def fn(img, d, y):
        x = (c.W - w) / 2; grad_rr(img, (x, y, x + w, y + ph), ph / 2, c.th.banner0, c.th.banner1, c.th.banner_border, 3)
        img.alpha_composite(bli, (int((x + padx) * SS), int((y + (ph - bh) / 2) * SS)))
        img.alpha_composite(wmi, (int((x + padx + bw + gap_) * SS), int((y + (ph - wh) / 2) * SS)))
    return ph, fn


BUILD = {"logos": s_logos, "text": s_text, "steps": s_steps, "prize": s_prize, "facts": s_facts, "cards": s_cards, "stats": s_stats, "chips": s_chips,
         "pill": s_pill, "cta": s_cta, "contact": s_contact, "qr": s_qr, "photo": s_photo, "image": s_image}


# ---------------------------------------------------------------- render
def render_composed(spec, fmt, brand, photo=None, dark_bg=None):
    W, H = SIZES[fmt]; f, cp, des = spec["fields"], spec["copy"], spec.get("design") or {}
    P, S, A = hexrgb(brand["primary"]), hexrgb(brand["secondary"]), hexrgb(brand["accent"])
    th = make_theme(des.get("theme", "light"), P, S, A); header = des.get("header", "banner")
    if header not in HEADERS: header = "banner"
    logo = None
    if des.get("show_logo", True) and brand.get("logo_path"): logo = Image.open(kc.trimmed_logo(brand["logo_path"])).convert("RGBA")
    secs = [s for s in spec.get("sections", []) if s.get("type") in BUILD]
    if f.get("qr") and not any(s["type"] == "qr" for s in secs):
        pos = next((i for i, s in enumerate(secs) if s["type"] == "cta"), len(secs)); secs.insert(pos, {"type": "qr", "label": cp.get("qr_label", "")})
    if photo and not any(s["type"] == "photo" for s in secs): secs.insert(0, {"type": "photo"})
    badge = None
    for s_ in [s for s in secs if s["type"] == "image" and s.get("name") == "cadra_badge"]:
        secs.remove(s_); bp = asset_path(s_)
        if bp and (header == "banner" or any(x["type"] == "image" and x.get("name") == "cadra_wordmark" for x in secs)): badge = Image.open(bp).convert("RGBA")
    M = 64; CW = W - 2 * M; bottom_reserve = 150 if th.name != "dark" else 40
    for k in [x / 100 for x in range(118, 49, -4)]:
        c = NS(W=W, H=H, M=M, CW=CW, k=k, th=th, P=P, S=S, A=A, f=f, cp=cp, logo=logo, header=header, photo=photo, badge=badge, hcase=des.get("headline_case", "title"))
        c.cap = None
        for s_ in secs:
            if s_["type"] == "chips" and str(s_.get("one_line", "")).lower() in ("1", "true", "yes"):
                its = [str(x).strip() for x in (s_.get("items") or []) if str(x).strip()]
                if its: c.cap = chip_fit_size(its, k, CW, 27 * k)
        hb = {"banner": h_banner, "centered": h_centered, "left": h_left, "none": lambda c_: None}[header](c)
        c.footer_logo = logo if des.get("logo_position") == "footer" else None      # logo moves into the bottom website pill
        blocks = [b for b in [None if c.footer_logo is not None else b_logo(c), hb] + [BUILD[s["type"]](c, s) for s in secs] if b]
        foot = b_footer(c); gap = 26 * k
        top = 46; region_bottom = H - (bottom_reserve * min(1, k + .1) if th.name != "dark" else 44) - 4
        foot_h = foot[0] if foot else 0
        if th.name != "dark": avail = (H - 124) - top          # content stays above the waves; the footer pill sits on them
        else: avail = (H - 44 - foot_h - 20) - top if foot else region_bottom - top
        total = sum(b[0] for b in blocks) + gap * (len(blocks) - 1)
        if total <= avail: break
    if th.dark and dark_bg: img = dark_bg(W, H, P, S, A, des.get("mood", "bold"), len(cp.get("headline", ""))).resize((W * SS, H * SS), Image.LANCZOS)
    else: img = bg_light(W, H, th, P, S, A)
    d = ImageDraw.Draw(img)
    n = len(blocks); g = gap; extra = avail - total
    if n > 1 and extra > 0:
        add = min(extra / (n - 1), gap * 1.5); g = gap + add; y = top + (extra - add * (n - 1)) / 2
    else: y = top
    for hgt, fn in blocks:
        fn(img, d, y); d = ImageDraw.Draw(img); y += hgt + g
    if foot:
        fy = H - (34 if th.name != "dark" else 40) - foot[0]
        if th.name == "dark": fy = H - 44 - foot[0]
        foot[1](img, d, fy)
    return img.convert("RGB").resize((W, H), Image.LANCZOS)
