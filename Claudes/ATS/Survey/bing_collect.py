"""Small sample of job links from Bing (backup when Brave Search is captcha-limited). Applies to nothing.
    python Survey/bing_collect.py <ats> [--titles 2]
Uses Chrome (Playwright), one results page per query, 30-60 s between queries; a captcha stops it.
Links -> Survey/links_<ats>.txt (appended, de-duplicated, at most 4 per employer).
"""
import argparse
import base64
import random
import re
import sys
import time
import urllib.parse
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from playwright.sync_api import sync_playwright  # noqa: E402
from brave_collect import TARGETS, TITLES, employer  # same queries and job-link patterns  # noqa: E402

CAPTCHA_RE = re.compile(r"verify (that )?you are (a )?human|unusual traffic|are you a robot|solve the challenge", re.I)


def real_url(h: str) -> str:
    """Bing wraps results as bing.com/ck/a?...&u=a1<base64>: decode to the real address."""
    m = re.search(r"[?&]u=a1([^&]+)", h)
    if m:
        s = m.group(1)
        try:
            return base64.urlsafe_b64decode(s + "=" * (-len(s) % 4)).decode("utf-8", "replace")
        except Exception:
            return h
    return h


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("ats", choices=sorted(TARGETS))
    ap.add_argument("--titles", type=int, default=2)
    a = ap.parse_args()
    q_tpl, pat = TARGETS[a.ats]
    pat = re.compile(pat, re.I)
    out = HERE / f"links_{a.ats}.txt"
    links = [l.strip() for l in out.read_text().splitlines() if l.strip()] if out.exists() else []
    per = {}
    for l in links:
        per[employer(l)] = per.get(employer(l), 0) + 1
    added = 0
    with sync_playwright() as p:
        b = p.chromium.launch(channel="chrome", headless=False)
        pg = b.new_page(viewport={"width": 1280, "height": 1000})
        for i, title in enumerate(TITLES[: a.titles]):
            if i:
                time.sleep(random.uniform(30, 60))
            q = q_tpl.format(t=title).replace(" OR ", " OR ")
            pg.goto("https://www.bing.com/search?q=" + urllib.parse.quote(q) + "&count=30", wait_until="domcontentloaded", timeout=60000)
            pg.wait_for_timeout(6000)
            if CAPTCHA_RE.search(pg.inner_text("body")[:4000]):
                print("CAPTCHA on Bing - stopping (never solved).", flush=True)
                break
            hrefs = [real_url(h) for h in pg.evaluate("() => [...document.querySelectorAll('a[href]')].map(x => x.href)")]
            got = 0
            for h in hrefs:
                m = pat.search(urllib.parse.unquote(h))
                if not m:
                    continue
                link = m.group(0).rstrip(".,)")
                e = employer(link)
                if link in links or per.get(e, 0) >= 4:
                    continue
                links.append(link); per[e] = per.get(e, 0) + 1; got += 1; added += 1
            print(f"{a.ats} | {q} | +{got}", flush=True)
        b.close()
    out.write_text("\n".join(links) + "\n")
    print(f"{a.ats}: +{added} new, {len(links)} links from {len(per)} employers", flush=True)


if __name__ == "__main__":
    main()
