"""Script 1B: run the Workday site searches automatically in Brave and save each results page.

  python 01_Generate_Workday_Searches\\run_searches_in_brave.py [--max-queries 5] [--pages 1] [--engine bing|brave]
                                                               [--query "site:myworkdayjobs.com ..."] [--redo]

* Brave is driven with its own profile (data\\brave_profile) so your normal Brave windows are untouched.
* Each results page is saved as  downloaded\\Workday-Search - <query> - <engine> p<n> (<date time>).html,
  the same naming Script 2 picks up. The real result addresses are appended to the file, because Bing wraps
  its links in redirects.
* Pagination: up to --pages pages per query; stops early when there is no 'Next' or no Workday results.
* Pacing: random pause between pages/queries. Any captcha / "verify you are human" stops the whole run
  (captchas are never solved). Queries already run on the same engine within redo_after_days are skipped.
"""
import argparse
import base64
import html
import random
import re
import sys
import time
import urllib.parse
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))  # ATS root (shared/, config/, data/)
from playwright.sync_api import sync_playwright  # noqa: E402

from shared import common as C  # noqa: E402

BRAVE_PATHS = [r"C:\Program Files\BraveSoftware\Brave-Browser\Application\brave.exe",
               r"C:\Program Files (x86)\BraveSoftware\Brave-Browser\Application\brave.exe",
               "/Applications/Brave Browser.app/Contents/MacOS/Brave Browser"]  # macOS
PROFILE = C.DATA / "brave_profile"
ENGINES = ("bing", "brave")
CAPTCHA_RE = re.compile(r"verify (that )?you are (a )?human|unusual traffic|are you a robot|captcha|"
                        r"one last step|please solve|confirm you.re not a robot", re.I)

SCHEMA = """CREATE TABLE IF NOT EXISTS search_runs (
  query TEXT, engine TEXT, page INTEGER, saved_file TEXT, workday_links INTEGER, status TEXT, at TEXT)"""


def settings() -> dict:
    s = C.load_json("settings.json").get("search_automation", {})
    return {"engine": "bing", "pages_per_query": 1, "max_queries_per_run": 5, "pause_min_seconds": 25,
            "pause_max_seconds": 60, "redo_after_days": 7, **s}


def build_queries() -> list[str]:
    """Plain title queries first (worldwide), then title + location."""
    t = C.load_json("search_terms.json")
    qs = [f'site:myworkdayjobs.com "{title}"' for title in t["titles"]]
    qs += [f'site:myworkdayjobs.com "{title}" "{loc}"' for title in t["titles"] for loc in t.get("locations", [])]
    return qs


def recently_done(con, query: str, engine: str, days: int) -> bool:
    return con.execute("SELECT 1 FROM search_runs WHERE query=? AND engine=? AND status IN ('saved','no_results') "
                       "AND at > datetime('now', ?)", (query, engine, f"-{days} days")).fetchone() is not None


def _decode_bing(href: str) -> str:
    """Bing result links look like https://www.bing.com/ck/a?...&u=a1<base64url>... - recover the target."""
    m = re.search(r"[?&]u=a1([^&]+)", href)
    if not m:
        return href
    s = m.group(1)
    try:
        return base64.urlsafe_b64decode(s + "=" * (-len(s) % 4)).decode("utf8", "ignore")
    except Exception:
        return href


def result_links(pg) -> list[str]:
    hrefs = pg.evaluate("() => [...document.querySelectorAll('a[href]')].map(a => a.href)")
    out = []
    for h in hrefs:
        h = _decode_bing(h)
        if "myworkday" in h and h not in out:
            out.append(h)
    return out


def safe_name(text: str) -> str:
    text = re.sub(r'[<>:"/\\|?*]', "_", text)
    return re.sub(r"\s+", " ", text).strip()[:120]


def save_page(pg, query: str, engine: str, page_no: int, links: list[str]) -> Path:
    """Rendered HTML + an appended block of the decoded result addresses (what Script 2 reads)."""
    C.DOWNLOAD_DIR.mkdir(exist_ok=True)
    stamp = time.strftime("%d_%m_%Y %H_%M_%S")
    path = C.DOWNLOAD_DIR / f"Workday-Search - {safe_name(query)} - {engine} p{page_no} ({stamp}).html"
    block = ("\n<div id='ats-extracted-links'><h2>Result addresses (added by run_searches_in_brave.py)</h2>\n"
             + "\n".join(f"<a href='{html.escape(u)}'>{html.escape(u)}</a><br>" for u in links) + "\n</div>\n")
    content = pg.content()
    content = content.replace("</body>", block + "</body>") if "</body>" in content else content + block
    path.write_text(content, encoding="utf8")
    return path


def page_url(engine: str, query: str, page_no: int) -> str:
    """Address of result page N. Clicking 'Next' proved unreliable (Bing reloaded page 1), so the page
    number goes into the address: Bing first=1,11,21...  Brave Search offset=0,1,2..."""
    q = urllib.parse.quote_plus(query)
    if engine == "bing":
        return f"https://www.bing.com/search?q={q}&first={1 + 10 * (page_no - 1)}"
    return f"https://search.brave.com/search?q={q}&source=web&offset={page_no - 1}"


def has_next(pg, engine: str) -> bool:
    sel = {"bing": "a.sb_pagN, a[aria-label='Next page'], a[title='Next page']",
           "brave": "a:has-text('Next'), [data-testid*='next'], a[href*='offset=']"}[engine]
    loc = pg.locator(sel)
    return loc.count() > 0


def dismiss_consent(pg):
    for sel in ("#bnp_btn_accept", "button:has-text('Accept')", "button:has-text('Reject')", "#bnp_btn_reject"):
        b = pg.locator(sel)
        if b.count() and b.first.is_visible():
            try:
                b.first.click(timeout=2000)
                pg.wait_for_timeout(800)
                return
            except Exception:
                pass


def pause(s):
    secs = random.uniform(s["pause_min_seconds"], s["pause_max_seconds"])
    print(f"   pausing {secs:.0f}s")
    time.sleep(secs)


def main():
    s = settings()
    ap = argparse.ArgumentParser()
    ap.add_argument("--engine", default=s["engine"], choices=list(ENGINES))
    ap.add_argument("--pages", type=int, default=s["pages_per_query"])
    ap.add_argument("--max-queries", type=int, default=s["max_queries_per_run"])
    ap.add_argument("--query", action="append", help="run this query instead of the configured list (repeatable)")
    ap.add_argument("--redo", action="store_true", help="ignore redo_after_days")
    a = ap.parse_args()

    brave = next((p for p in BRAVE_PATHS if Path(p).exists()), None)
    if not brave:
        sys.exit("Brave not found (Program Files on Windows, /Applications on Mac).")
    con = C.db()
    con.execute(SCHEMA)
    queries = a.query or build_queries()
    todo = [q for q in queries if a.redo or a.query or not recently_done(con, q, a.engine, s["redo_after_days"])]
    todo = todo[: a.max_queries]
    if not todo:
        print("Nothing to search: every query ran recently. Use --redo or add titles/locations in search_terms.json.")
        return
    print(f"{len(todo)} queries on {a.engine}, up to {a.pages} page(s) each")
    C.notify("Workday job search started", f"{len(todo)} queries on {a.engine}, up to {a.pages} page(s) each", tags="mag")

    saved, captcha = [], False
    with sync_playwright() as p:
        ctx = p.chromium.launch_persistent_context(
            str(PROFILE), executable_path=brave, headless=False, no_viewport=True,
            # normal 100% scale: the 90% zoom setting is only for the application forms (Script 3)
            args=["--start-maximized", "--no-first-run", "--no-default-browser-check"])
        pg = ctx.pages[0] if ctx.pages else ctx.new_page()
        for qi, q in enumerate(todo):
            if qi:
                pause(s)
            print(f"\n>> {q}")
            prev_links: set = set()
            for page_no in range(1, a.pages + 1):
                if page_no > 1:
                    if not has_next(pg, a.engine):
                        print(f"   no 'Next' page - this query has only {page_no - 1} page(s)")
                        break
                    pause(s)
                pg.goto(page_url(a.engine, q, page_no), wait_until="domcontentloaded",
                        timeout=int(s.get("page_load_timeout_seconds", 30)) * 1000)
                pg.wait_for_timeout(int(s.get("page_settle_seconds", 4)) * 1000)
                dismiss_consent(pg)
                body = pg.inner_text("body")
                if CAPTCHA_RE.search(body) or pg.locator("iframe[src*='captcha'], iframe[src*='challenge']").count():
                    print("   CAPTCHA / bot check - stopping the whole run (not solved by policy)")
                    con.execute("INSERT INTO search_runs VALUES (?,?,?,?,?,?,?)", (q, a.engine, page_no, "", 0, "captcha", C.now()))
                    con.commit()
                    captcha = True
                    break
                links = result_links(pg)
                if not links:
                    status = "no_results" if page_no == 1 else "end"
                    print(f"   page {page_no}: no Workday results - {'query has none' if page_no == 1 else 'last page reached'}")
                    con.execute("INSERT INTO search_runs VALUES (?,?,?,?,?,?,?)", (q, a.engine, page_no, "", 0, status, C.now()))
                    con.commit()
                    break
                if set(links) == prev_links:          # engine served the same page again = no more results
                    print(f"   page {page_no}: same results as page {page_no - 1} - last page reached")
                    con.execute("INSERT INTO search_runs VALUES (?,?,?,?,?,?,?)", (q, a.engine, page_no, "", 0, "end", C.now()))
                    con.commit()
                    break
                prev_links = set(links)
                f = save_page(pg, q, a.engine, page_no, links)
                saved.append(f)
                print(f"   page {page_no}: {len(links)} Workday links -> {f.name}")
                con.execute("INSERT INTO search_runs VALUES (?,?,?,?,?,?,?)", (q, a.engine, page_no, f.name, len(links), "saved", C.now()))
                con.commit()
            if captcha:
                break
        ctx.close()

    msg = f"Saved {len(saved)} result page(s) to downloaded\\." + (" STOPPED at a captcha." if captcha else "")
    print("\n" + msg + "\nNext: run the pipeline (RUN_00 ... LIVE or DRY_RUN) to import and apply.")
    C.notify("Workday job search finished" + (" (captcha)" if captcha else ""), msg,
             tags="warning" if captcha else "white_check_mark", priority="high" if captcha else "default")


if __name__ == "__main__":
    main()
