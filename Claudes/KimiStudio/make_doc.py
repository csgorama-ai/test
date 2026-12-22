"""Turn a plain-text letter / email / note into a fully styled Word document (.docx).

    python make_doc.py --input "Subject GPT Guru – An AI Problem-So.txt"
    python make_doc.py --input letter.txt --brand internsafar --font Calibri --out output\\docs\\letter.docx

No API call: the text is analysed locally and every part gets a real Word style (not just pasted text):
    Subject:/Title line  -> kicker + large title with an accent rule
    "Dear ..."           -> salutation
    "- " / "* " / "1. "  -> real Word bullet / numbered lists with brand-coloured markers
    short lines with no full stop after a blank line (e.g. "How it works") -> Heading 1 with accent bar
    "Label: text"        -> bold coloured label
    short line followed by a comma list -> highlighted callout box
    "Warm regards," + names -> signature block
    URLs and e-mail addresses -> clickable links
Header has the brand logo, footer has the website and "Page X of Y". Colours, font and logo come from config.json -> brands.
"""
import argparse, os, re, sys

from docx import Document
from docx.enum.section import WD_ORIENT
from docx.enum.style import WD_STYLE_TYPE
from docx.enum.table import WD_TABLE_ALIGNMENT
from docx.enum.text import WD_ALIGN_PARAGRAPH, WD_BREAK
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from docx.shared import Cm, Pt, RGBColor

import kimi_config as cfg
import kimi_common as kc

URL_RE = re.compile(r"((?:https?://|www\.)[^\s<>\"]+[^\s<>\".,;:!?)]|[\w.+-]+@[\w-]+(?:\.[\w-]+)+)")
BULLET_RE = re.compile(r"^\s*[-*•–]\s+(.*)$")
NUM_RE = re.compile(r"^\s*(\d{1,2})[.)]\s+(.*)$")
SUBJECT_RE = re.compile(r"^\s*(subject|title|re)\s*[:\-–]\s*(.+)$", re.I)
SALUTE_RE = re.compile(r"^\s*(dear|hello|hi|respected|greetings)\b", re.I)
CLOSING_RE = re.compile(r"^\s*(warm regards|best regards|kind regards|regards|sincerely|yours sincerely|yours faithfully|thanks|thank you|with thanks|best wishes|cheers)\b[\s,.!]*$", re.I)
LABEL_RE = re.compile(r"^([A-Z][\w &/'’-]{1,30}):\s+(\S.*)$")


# ---------------------------------------------------------------- helpers
def rgb(h):
    h = h.lstrip("#"); return RGBColor(int(h[0:2], 16), int(h[2:4], 16), int(h[4:6], 16))


def tint(h, f):
    """Mix a #hex colour with white; f=0 keeps the colour, f=1 is white. Returns hex without #."""
    h = h.lstrip("#"); c = [int(h[i:i + 2], 16) for i in (0, 2, 4)]
    return "".join(f"{round(v + (255 - v) * f):02X}" for v in c)


def set_font(style_or_run, name, size=None, bold=None, italic=None, color=None):
    f = style_or_run.font; f.name = name
    el = style_or_run.element if hasattr(style_or_run, "element") else style_or_run._element
    rpr = el.get_or_add_rPr() if hasattr(el, "get_or_add_rPr") else el.rPr
    rf = rpr.find(qn("w:rFonts"))
    if rf is None: rf = OxmlElement("w:rFonts"); rpr.insert(0, rf)
    for a in ("w:ascii", "w:hAnsi", "w:cs", "w:eastAsia"): rf.set(qn(a), name)
    if size is not None: f.size = Pt(size)
    if bold is not None: f.bold = bold
    if italic is not None: f.italic = italic
    if color is not None: f.color.rgb = rgb(color) if isinstance(color, str) else color


def para_border(p, side, color, sz=12, space=4):
    ppr = p._p.get_or_add_pPr(); b = ppr.find(qn("w:pBdr"))
    if b is None: b = OxmlElement("w:pBdr"); ppr.append(b)
    e = OxmlElement(f"w:{side}")
    for k, v in (("val", "single"), ("sz", str(sz)), ("space", str(space)), ("color", color.lstrip("#"))): e.set(qn(f"w:{k}"), v)
    b.append(e)


def shade(el_pr, fill):
    s = OxmlElement("w:shd"); s.set(qn("w:val"), "clear"); s.set(qn("w:color"), "auto"); s.set(qn("w:fill"), fill.lstrip("#")); el_pr.append(s)


def field(run, code):
    for t, txt in (("begin", None), (None, code), ("separate", None), (None, "1"), ("end", None)):
        if t:
            e = OxmlElement("w:fldChar"); e.set(qn("w:fldCharType"), t)
        elif txt == code:
            e = OxmlElement("w:instrText"); e.set(qn("xml:space"), "preserve"); e.text = f" {code} "
        else:
            e = OxmlElement("w:t"); e.text = txt
        run._r.append(e)


def add_hyperlink(p, url, text, font, size, color):
    rid = p.part.relate_to(url, "http://schemas.openxmlformats.org/officeDocument/2006/relationships/hyperlink", is_external=True)
    h = OxmlElement("w:hyperlink"); h.set(qn("r:id"), rid)
    r = OxmlElement("w:r"); rpr = OxmlElement("w:rPr")
    rf = OxmlElement("w:rFonts")
    for a in ("w:ascii", "w:hAnsi", "w:cs"): rf.set(qn(a), font)
    c = OxmlElement("w:color"); c.set(qn("w:val"), color.lstrip("#"))
    u = OxmlElement("w:u"); u.set(qn("w:val"), "single")
    sz = OxmlElement("w:sz"); sz.set(qn("w:val"), str(int(size * 2)))
    for e in (rf, c, u, sz): rpr.append(e)
    r.append(rpr); t = OxmlElement("w:t"); t.text = text; t.set(qn("xml:space"), "preserve"); r.append(t)
    h.append(r); p._p.append(h)


def add_text(p, text, font, link_color, size=None, bold=None, italic=None, color=None):
    """Add text to a paragraph, turning URLs / e-mail addresses into clickable links."""
    pos = 0
    for m in URL_RE.finditer(text):
        if m.start() > pos:
            r = p.add_run(text[pos:m.start()]); _fmt(r, font, size, bold, italic, color)
        raw = m.group(1)
        url = raw if raw.startswith("http") else ("mailto:" + raw if "@" in raw else "https://" + raw)
        add_hyperlink(p, url, raw, font, size or 10.5, link_color); pos = m.end()
    if pos < len(text):
        r = p.add_run(text[pos:]); _fmt(r, font, size, bold, italic, color)


def _fmt(r, font, size, bold, italic, color):
    set_font(r, font, size, bold, italic, color)


# ---------------------------------------------------------------- parsing
def parse(text):
    """Text -> list of blocks: dicts with 'type' = title | salute | h1 | para | bullets | numbers | label | callout | closing | sig."""
    lines = [l.rstrip() for l in text.replace("\r\n", "\n").replace("\r", "\n").split("\n")]
    while lines and not lines[0].strip(): lines.pop(0)
    blocks, i, n = [], 0, len(lines)

    def blank(k): return k >= n or not lines[k].strip()

    # title
    if lines:
        m = SUBJECT_RE.match(lines[0])
        if m: blocks.append({"type": "title", "kicker": m.group(1).upper(), "text": m.group(2).strip()}); i = 1
        elif len(lines[0]) <= 110 and not lines[0].rstrip().endswith((".", ",", ":")) and not SALUTE_RE.match(lines[0]) and blank(1):
            blocks.append({"type": "title", "kicker": "", "text": lines[0].strip()}); i = 1
    para_buf = []

    def flush():
        if para_buf:
            blocks.append({"type": "para", "text": " ".join(s.strip() for s in para_buf)}); para_buf.clear()

    first_para_seen = False
    while i < n:
        s = lines[i].strip()
        if not s: flush(); i += 1; continue
        if SALUTE_RE.match(s) and len(s) < 80 and not first_para_seen:
            flush(); blocks.append({"type": "salute", "text": s}); i += 1; first_para_seen = True; continue
        if BULLET_RE.match(s) or NUM_RE.match(s):
            flush(); numbered = bool(NUM_RE.match(s) and not BULLET_RE.match(s)); items = []
            while i < n and lines[i].strip() and (BULLET_RE.match(lines[i]) or NUM_RE.match(lines[i])):
                mm = BULLET_RE.match(lines[i]) or NUM_RE.match(lines[i]); items.append(mm.group(mm.lastindex).strip()); i += 1
            blocks.append({"type": "numbers" if numbered else "bullets", "items": items}); first_para_seen = True; continue
        if CLOSING_RE.match(s):
            flush(); blocks.append({"type": "closing", "text": s.rstrip(",.! ") + ","}); i += 1
            sig = []
            while i < n and (lines[i].strip() or (not sig and i + 1 < n)):
                if lines[i].strip(): sig.append(lines[i].strip())
                i += 1
            blocks.append({"type": "sig", "lines": sig}); continue
        # heading: short, no end punctuation, blank before and after, next block is not a bullet
        prev_blank = (i == 0) or not lines[i - 1].strip() or blocks and blocks[-1]["type"] == "title"
        if (len(s) <= 60 and not re.search(r"[.,;:!?]$", s) and blank(i + 1) and not URL_RE.fullmatch(s)
                and first_para_seen and prev_blank and not blank(i + 2)):
            flush(); blocks.append({"type": "h1", "text": s}); i += 1; continue
        # callout: a paragraph that is just a comma-separated list of short items (topics, tags)
        parts = [p.strip() for p in re.split(r",\s*|\s+and\s+", s.rstrip("."))]
        parts = [re.sub(r"^and\s+", "", p) for p in parts if p]
        if len(parts) >= 4 and all(1 <= len(p.split()) <= 4 for p in parts) and blank(i + 1) and (i == 0 or not lines[i - 1].strip()):
            flush(); blocks.append({"type": "callout", "items": [re.sub(r"^and\s+", "", p) for p in parts]}); i += 1; first_para_seen = True; continue
        # "Label: value" on its own line
        mm = LABEL_RE.match(s)
        if mm and blank(i + 1) and (i == 0 or not lines[i - 1].strip()) and len(mm.group(1).split()) <= 4:
            flush(); blocks.append({"type": "label", "label": mm.group(1), "text": mm.group(2)}); i += 1; first_para_seen = True; continue
        # normal paragraph: consecutive non-blank lines are one paragraph
        first_para_seen = True; para_buf.append(s); i += 1
    flush()
    return blocks


# ---------------------------------------------------------------- styles
def setup(doc, b, font, size, landscape=False):
    sec = doc.sections[0]
    sec.page_width, sec.page_height = Cm(21.0), Cm(29.7)
    sec.left_margin = sec.right_margin = Cm(2.3); sec.top_margin = Cm(2.6); sec.bottom_margin = Cm(2.2)
    sec.header_distance = Cm(1.1); sec.footer_distance = Cm(1.0)
    pri, sec_c, acc = b["primary"], b["secondary"], b["accent"]
    st = doc.styles
    n = st["Normal"]; set_font(n, font, size, color="#2B2B33")
    n.paragraph_format.space_after = Pt(8); n.paragraph_format.line_spacing = 1.3
    n.paragraph_format.widow_control = True

    t = st["Title"]; set_font(t, font, 26, bold=True, color=pri)
    t.paragraph_format.space_before = Pt(0); t.paragraph_format.space_after = Pt(10); t.paragraph_format.line_spacing = 1.1
    ppr = t.element.get_or_add_pPr(); old = ppr.find(qn("w:pBdr"))
    if old is not None: ppr.remove(old)          # the default template draws its own rule under the title

    h = st["Heading 1"]; set_font(h, font, 15, bold=True, color=pri)
    h.paragraph_format.space_before = Pt(16); h.paragraph_format.space_after = Pt(6); h.paragraph_format.keep_with_next = True
    h.paragraph_format.line_spacing = 1.1

    for name, kw in (("Kicker", dict(size=9, bold=True, color=sec_c)), ("Salutation", dict(size=size + 1, bold=True, color=pri)),
                     ("Closing", dict(size=size, color="#2B2B33")), ("Signature", dict(size=size, bold=True, color=pri)),
                     ("Callout", dict(size=size, bold=True, color=pri)), ("Label", dict(size=size, color="#2B2B33"))):
        s = st.add_style(name, WD_STYLE_TYPE.PARAGRAPH); s.base_style = n; set_font(s, font, **kw)
    st["Kicker"].paragraph_format.space_after = Pt(2)
    st["Salutation"].paragraph_format.space_before = Pt(6)
    st["Closing"].paragraph_format.space_before = Pt(14); st["Closing"].paragraph_format.space_after = Pt(2)
    st["Closing"].paragraph_format.keep_with_next = True
    st["Signature"].paragraph_format.space_after = Pt(0); st["Signature"].paragraph_format.line_spacing = 1.2

    for ls in ("List Bullet", "List Number"):
        s = st[ls]; set_font(s, font, size, color="#2B2B33")
        s.paragraph_format.space_after = Pt(4); s.paragraph_format.line_spacing = 1.3
        s.paragraph_format.left_indent = Cm(1.0); s.paragraph_format.first_line_indent = Cm(-0.6)   # same as numbering level
        s.paragraph_format.tab_stops.add_tab_stop(Cm(1.0))


def style_list_numbering(doc, b, font):
    """Re-colour the markers of the built-in bullet / number lists and give them a clean indent."""
    numbering = doc.part.numbering_part.element
    pri = b["secondary"].lstrip("#")
    for lvl in numbering.iter(qn("w:lvl")):
        if lvl.get(qn("w:ilvl")) != "0": continue
        rpr = lvl.find(qn("w:rPr"))
        if rpr is None: rpr = OxmlElement("w:rPr"); lvl.append(rpr)
        for tag in ("w:color", "w:b"):
            for e in rpr.findall(qn(tag)): rpr.remove(e)
        c = OxmlElement("w:color"); c.set(qn("w:val"), pri); rpr.append(c)
        for e in lvl.findall(qn("w:suff")): lvl.remove(e)
        sf = OxmlElement("w:suff"); sf.set(qn("w:val"), "tab")
        lvl.find(qn("w:lvlText")).addprevious(sf)            # schema order: numFmt, lvlRestart, pStyle, isLgl, suff, lvlText
        fmt = lvl.find(qn("w:numFmt"))
        if fmt is not None and fmt.get(qn("w:val")) == "bullet":
            txt = lvl.find(qn("w:lvlText")); txt.set(qn("w:val"), "\u25CF")
            rf = rpr.find(qn("w:rFonts"))
            if rf is None: rf = OxmlElement("w:rFonts"); rpr.insert(0, rf)
            for a in ("w:ascii", "w:hAnsi", "w:cs"): rf.set(qn(a), "Arial")
            sz = OxmlElement("w:sz"); sz.set(qn("w:val"), "16"); rpr.append(sz)
        else:
            b_ = OxmlElement("w:b"); rpr.append(b_)
        ppr = lvl.find(qn("w:pPr"))
        if ppr is None: ppr = OxmlElement("w:pPr"); lvl.append(ppr)
        for e in ppr.findall(qn("w:ind")) + ppr.findall(qn("w:tabs")): ppr.remove(e)    # drop the template's own tab stop
        ind = OxmlElement("w:ind"); ind.set(qn("w:left"), "567"); ind.set(qn("w:hanging"), "340"); ppr.append(ind)


def header_footer(doc, b, font, title):
    sec = doc.sections[0]
    sec.different_first_page_header_footer = False
    hp = sec.header.paragraphs[0]; hp.text = ""
    if b.get("logo_path"):
        try:
            logo = kc.trimmed_logo(b["logo_path"]) if b.get("logo_path") else None
            hp.add_run().add_picture(logo, height=Cm(1.1))
        except Exception as e:
            print(f"  logo skipped ({e})"); r = hp.add_run(b["name"]); set_font(r, font, 12, True, color=b["primary"])
    else:
        r = hp.add_run(b["name"]); set_font(r, font, 12, True, color=b["primary"])
    hp.paragraph_format.space_after = Pt(0)
    para_border(hp, "bottom", b["secondary"], sz=8, space=6)

    fp = sec.footer.paragraphs[0]; fp.text = ""
    para_border(fp, "top", "#" + tint(b["primary"], 0.75), sz=6, space=6)
    site = b.get("footer") or b.get("website") or ""
    r = fp.add_run((site + "    |    " if site else "") + b["name"]); set_font(r, font, 8.5, color="#6B6B78")
    fp.add_run("\t\t")
    # right-aligned page number via a right tab stop at the text width
    width = sec.page_width - sec.left_margin - sec.right_margin
    fp.paragraph_format.tab_stops.add_tab_stop(width, alignment=2)       # 2 = right
    r = fp.add_run("Page "); set_font(r, font, 8.5, color="#6B6B78")
    r = fp.add_run(); set_font(r, font, 8.5, color="#6B6B78"); field(r, "PAGE")
    r = fp.add_run(" of "); set_font(r, font, 8.5, color="#6B6B78")
    r = fp.add_run(); set_font(r, font, 8.5, color="#6B6B78"); field(r, "NUMPAGES")
    # one tab too many was added above; keep only the right-aligned one
    fp.runs[1].text = "\t"


# ---------------------------------------------------------------- build
def build(blocks, b, font, size, out):
    doc = Document(); setup(doc, b, font, size)
    link = b["secondary"]; title_text = next((x["text"] for x in blocks if x["type"] == "title"), "Document")
    for x in blocks:
        t = x["type"]
        if t == "title":
            if x["kicker"]:
                p = doc.add_paragraph(style="Kicker"); r = p.add_run(x["kicker"].title() if len(x["kicker"]) < 3 else x["kicker"]); r.font.all_caps = True
                rpr = r._r.get_or_add_rPr(); sp = OxmlElement("w:spacing"); sp.set(qn("w:val"), "40"); rpr.append(sp)
            p = doc.add_paragraph(style="Title"); p.add_run(x["text"])
            para_border(p, "bottom", b["accent"], sz=24, space=10); p.paragraph_format.space_after = Pt(16)
        elif t == "salute":
            doc.add_paragraph(x["text"], style="Salutation")
        elif t == "h1":
            p = doc.add_paragraph(style="Heading 1"); p.add_run(x["text"])
            para_border(p, "left", b["accent"], sz=36, space=8)
            p.paragraph_format.left_indent = Cm(0.1)
        elif t == "para":
            p = doc.add_paragraph(); add_text(p, x["text"], font, link)
            p.paragraph_format.alignment = WD_ALIGN_PARAGRAPH.LEFT
        elif t in ("bullets", "numbers"):
            for it in x["items"]:
                p = doc.add_paragraph(style="List Bullet" if t == "bullets" else "List Number")
                add_text(p, it, font, link)
            doc.paragraphs[-1].paragraph_format.space_after = Pt(10)
        elif t == "label":
            p = doc.add_paragraph(style="Label"); r = p.add_run(x["label"] + ": "); set_font(r, font, size, True, color=b["primary"])
            add_text(p, x["text"], font, link)
        elif t == "callout":
            tb = doc.add_table(rows=1, cols=1); tb.alignment = WD_TABLE_ALIGNMENT.CENTER
            cell = tb.rows[0].cells[0]; tcpr = cell._tc.get_or_add_tcPr(); shade(tcpr, tint(b["secondary"], 0.9))
            bd = OxmlElement("w:tcBorders")
            for side, col, sz in (("left", b["secondary"], 36), ("top", tint(b["secondary"], 0.8), 4),
                                  ("bottom", tint(b["secondary"], 0.8), 4), ("right", tint(b["secondary"], 0.8), 4)):
                e = OxmlElement(f"w:{side}"); e.set(qn("w:val"), "single"); e.set(qn("w:sz"), str(sz)); e.set(qn("w:color"), col.lstrip("#")); bd.append(e)
            tcpr.append(bd)
            mar = OxmlElement("w:tcMar")
            for side, w in (("top", 140), ("bottom", 140), ("left", 220), ("right", 220)):
                e = OxmlElement(f"w:{side}"); e.set(qn("w:w"), str(w)); e.set(qn("w:type"), "dxa"); mar.append(e)
            tcpr.append(mar)
            p = cell.paragraphs[0]; p.style = doc.styles["Callout"]; p.paragraph_format.space_after = Pt(0)
            for k, it in enumerate(x["items"]):
                if k:
                    r = p.add_run("   \u2022   "); set_font(r, font, size, color=b["accent"] if False else b["secondary"])
                r = p.add_run(it); set_font(r, font, size, True, color=b["primary"])
            sp = doc.add_paragraph(); sp.paragraph_format.space_after = Pt(4); sp.paragraph_format.line_spacing = 0.6
        elif t == "closing":
            doc.add_paragraph(x["text"], style="Closing")
        elif t == "sig":
            for k, ln in enumerate(x["lines"]):
                p = doc.add_paragraph(style="Signature")
                if URL_RE.fullmatch(ln): add_text(p, ln, font, link, size=size - 0.5)
                else: add_text(p, ln, font, link, bold=True if k == 0 else False, color=b["primary"] if k == 0 else "#2B2B33")
    style_list_numbering(doc, b, font)
    header_footer(doc, b, font, title_text)
    cp = doc.core_properties; cp.title = title_text; cp.author = b["name"]; cp.subject = title_text
    os.makedirs(os.path.dirname(os.path.abspath(out)), exist_ok=True)
    doc.save(out); return out


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--input", required=True, help="text file (.txt .md .docx); a bare name is looked up in the input folder")
    ap.add_argument("--brand", help="brand from config.json: " + ", ".join(cfg.CFG.get("brands", {})))
    ap.add_argument("--font", help="override the brand font (e.g. Calibri, Georgia, Cambria)")
    ap.add_argument("--size", type=float, default=10.5, help="body font size in pt (default 10.5)")
    ap.add_argument("--out", help="output .docx (default output\\docs\\<input name>.docx)")
    a = ap.parse_args()
    path = a.input if os.path.exists(a.input) else os.path.join(cfg.folder("input_dir"), a.input)
    inp = kc.read_input(path)
    if not inp["text"]: sys.exit("The input has no text.")
    b = cfg.brand(a.brand); font = a.font or b.get("font") or "Calibri"
    blocks = parse(inp["text"])
    print("  structure found: " + ", ".join(f"{k}={sum(1 for x in blocks if x['type'] == k)}" for k in dict.fromkeys(x["type"] for x in blocks)))
    base = re.sub(r"[^\w.-]+", "_", os.path.splitext(os.path.basename(path))[0]).strip("_")
    out = a.out or os.path.join(cfg.folder("output_docs"), base + ".docx")
    print("  saved: " + build(blocks, b, font, a.size, out))


if __name__ == "__main__":
    main()
