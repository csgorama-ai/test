"""Build CV\\Cover_Letter_Sandeep_Jain.pdf from config\\cover_letter.md (one common letter for all jobs).

  python shared\\make_cover_letter.py      (re-run after editing config\\cover_letter.md)
"""
import html
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from playwright.sync_api import sync_playwright  # noqa: E402

from shared import common as C  # noqa: E402

SRC = C.CONFIG / "cover_letter.md"
OUT = C.ROOT / "CV" / "Cover_Letter_Sandeep_Jain.pdf"


def build() -> Path:
    paras = [p.strip() for p in SRC.read_text(encoding="utf8").split("\n\n") if p.strip()]
    head, body = paras[0].splitlines(), paras[1:]
    parts = [f"<div class=name>{html.escape(head[0])}</div>"]
    parts += [f"<div class=contact>{html.escape(line)}</div>" for line in head[1:]]
    parts += ["<p>" + "<br>".join(html.escape(x) for x in p.splitlines()) + "</p>" for p in body]
    page = ("<!doctype html><meta charset=utf-8><style>"
            "body{font:11pt Calibri,Arial,sans-serif;color:#222;line-height:1.45;margin:0}"
            ".name{font-size:18pt;font-weight:700;color:#1f3864}.contact{color:#555;margin-bottom:18pt}"
            "p{margin:0 0 10pt}</style>" + "".join(parts))
    OUT.parent.mkdir(exist_ok=True)
    with sync_playwright() as p:
        b = p.chromium.launch(channel="chrome", headless=True)
        pg = b.new_page()
        pg.set_content(page)
        pg.pdf(path=str(OUT), format="A4", margin={"top": "22mm", "bottom": "20mm", "left": "22mm", "right": "22mm"})
        b.close()
    return OUT


if __name__ == "__main__":
    print("written:", build())
