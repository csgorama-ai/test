"""Script 1: build an HTML dashboard of Google searches that surface Workday career sites.

You open each card, then save the Google result page as  Workday-Search (n).html  in the project root.
Queries already generated are remembered, so each run only produces NEW ones.

  python 01_Generate_Workday_Searches\\generate_workday_searches.py [--limit 12] [--all] [--by-server] [--no-open] [--dry-run]
"""
import argparse
import html
import itertools
import subprocess
import sys
import urllib.parse
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))  # ATS root (shared/, config/, data/)
from shared import common as C  # noqa: E402

OUT = C.WORKDAY / "workday_searches.html"


BROWSER_PATHS = {
    "firefox": [r"C:\Program Files\Mozilla Firefox\firefox.exe", r"C:\Program Files (x86)\Mozilla Firefox\firefox.exe"],
    "edge": [r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe",
             r"C:\Program Files\Microsoft\Edge\Application\msedge.exe"],
    "chrome": [r"C:\Program Files\Google\Chrome\Application\chrome.exe"],
}
# Mac app names for `open -a`
MAC_APPS = {"firefox": "Firefox", "edge": "Microsoft Edge", "chrome": "Google Chrome"}


def open_dashboard(path: Path, browser: str):
    """Open the dashboard in the configured browser (settings.json 'search_browser'); fall back to the default."""
    import os
    if sys.platform == "darwin":
        app = MAC_APPS.get(browser)
        if app and Path(f"/Applications/{app}.app").exists():
            subprocess.Popen(["open", "-a", app, str(path)])
            print(f"Opened in {browser}.")
        else:
            print(f"{browser} not found in /Applications; opening in the default browser.")
            subprocess.Popen(["open", str(path)])
        return
    exe = next((p for p in BROWSER_PATHS.get(browser, []) if os.path.exists(p)), None)
    if exe:
        subprocess.Popen([exe, str(path)])
        print(f"Opened in {browser}.")
    else:
        print(f"{browser} not found in standard locations; opening in the default browser.")
        os.startfile(path)


def build_queries(terms: dict, by_server: bool) -> list[str]:
    qs = [f'site:myworkdayjobs.com "{t}" "{loc}"' for t, loc in itertools.product(terms["titles"], terms["locations"])]
    qs += [f'site:myworkdaysite.com/recruiting "{t}" "India"' for t in terms["titles"][:3]]
    if by_server:
        qs += [f'site:{s}.myworkdayjobs.com "{t}" India' for s in terms["servers"] for t in terms["titles"][:2]]
    return qs


def render(queries: list[str], recency: str) -> str:
    cards = []
    for i, q in enumerate(queries, 1):
        url = "https://www.google.com/search?" + urllib.parse.urlencode({"q": q, "tbs": f"qdr:{recency}", "num": 50})
        cards.append(
            f'<div class="card"><div class="n">{i}</div><div class="q">{html.escape(q)}</div>'
            f'<a href="{html.escape(url)}" target="_blank" rel="noopener">Open in Google</a>'
            f'<div class="hint">Save as: Workday-Search ({i}).html</div></div>')
    return f"""<!doctype html><html lang="en"><meta charset="utf-8"><title>Workday site searches</title>
<style>body{{font:15px Segoe UI,sans-serif;margin:24px;background:#f5f6f8;color:#1b1f24}}
.card{{background:#fff;border:1px solid #d8dce1;border-radius:8px;padding:12px 16px;margin:10px 0;display:grid;
grid-template-columns:36px 1fr auto;gap:4px 14px;align-items:center}}
.n{{font-weight:700;color:#64707d}}.q{{font-family:Consolas,monospace}}
a{{background:#1a5fd0;color:#fff;padding:7px 14px;border-radius:6px;text-decoration:none}}
.hint{{grid-column:2/4;color:#64707d;font-size:13px}}</style>
<h1>Workday site searches ({len(queries)} new)</h1>
<p>Open a card, wait for results, then <b>Ctrl+S</b> (Webpage, HTML only is fine) into the project folder using the
suggested file name. Then run Script 2.</p>{''.join(cards)}</html>"""


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--limit", type=int, default=12)
    ap.add_argument("--all", action="store_true", help="include queries generated before")
    ap.add_argument("--by-server", action="store_true", help="add wd1/wd3/wd5/... server-specific queries")
    ap.add_argument("--no-open", action="store_true")
    ap.add_argument("--dry-run", action="store_true")
    a = ap.parse_args()

    terms = C.load_json("search_terms.json")
    con = C.db()
    done = {r[0] for r in con.execute("SELECT query FROM queries_done")}
    queries = [q for q in build_queries(terms, a.by_server) if a.all or q not in done][: a.limit]
    if not queries:
        print("No new queries. Use --all to regenerate, or edit config\\search_terms.json.")
        return
    print(f"{len(queries)} queries:")
    for q in queries:
        print("  ", q)
    if a.dry_run:
        return
    OUT.write_text(render(queries, terms.get("recency", "m")), encoding="utf8")
    con.executemany("INSERT OR REPLACE INTO queries_done VALUES (?,?)", [(q, C.now()) for q in queries])
    con.commit()
    print("Wrote", OUT)
    if not a.no_open:
        open_dashboard(OUT, C.load_json("settings.json").get("search_browser", "firefox"))


if __name__ == "__main__":
    main()
