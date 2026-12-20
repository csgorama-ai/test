"""Open listing/search pages and collect job-detail links matching a regex. Writes <out>.txt (one per line)."""
import re, sys
from playwright.sync_api import sync_playwright

out, pattern, per_page, pages = sys.argv[1], re.compile(sys.argv[2], re.I), int(sys.argv[3]), sys.argv[4:]
links = []
with sync_playwright() as p:
    b = p.chromium.launch(channel="chrome", headless=False)
    pg = b.new_page(viewport={"width": 1280, "height": 1000})
    for u in pages:
        try:
            pg.goto(u, wait_until="domcontentloaded", timeout=45000)
            pg.wait_for_timeout(7000)
            hs = pg.evaluate("() => [...document.querySelectorAll('a[href]')].map(a => a.href)")
            got = []
            for h in hs:
                h = h.split("#")[0]
                if pattern.search(h) and h not in links and h not in got:
                    got.append(h)
            links += got[:per_page]
            print(f"{u[:80]} -> {len(got)} (kept {min(len(got), per_page)})", flush=True)
        except Exception as e:
            print(f"{u[:80]} ERR {str(e)[:60]}", flush=True)
    b.close()
open(out, "w", encoding="utf-8").write("\n".join(links))
print("saved", len(links), "to", out)
