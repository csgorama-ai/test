"""Search jobs.workable.com (Workable's cross-company job search) and collect apply.workable.com job URLs."""
import json, re, sys, time
from pathlib import Path
from urllib.parse import quote
from playwright.sync_api import sync_playwright

OUT = Path(__file__).resolve().parent
QUERIES = ["program manager", "project manager", "delivery manager", "operations manager", "transformation"]
found = {}
with sync_playwright() as p:
    b = p.chromium.launch(channel="chrome", headless=False)
    pg = b.new_page(viewport={"width": 1280, "height": 1000})
    api = []
    pg.on("response", lambda r: api.append(r) if "/api/" in r.url and "search" in r.url else None)
    for q in QUERIES:
        url = f"https://jobs.workable.com/search?location=India&query={quote(q)}"
        pg.goto(url, wait_until="domcontentloaded", timeout=60000)
        pg.wait_for_timeout(7000)
        for name in ("Accept all", "Accept All", "Reject all", "Decline"):
            bt = pg.locator("button:visible").filter(has_text=re.compile(rf"^\s*{name}\s*$", re.I))
            if bt.count():
                bt.first.click(); pg.wait_for_timeout(800); break
        links = pg.evaluate("""() => [...document.querySelectorAll('a')].map(a => [a.innerText.trim().replace(/\\s+/g,' ').slice(0,120), a.href])
            .filter(x => /workable\\.com\\/(view|[^/]+\\/j\\/)/.test(x[1]))""")
        for t, h in links:
            found.setdefault(h, t)
        print(time.strftime("%H:%M:%S"), q, "->", len(links), "links; page:", pg.url[:90], flush=True)
    print("api calls seen:", [r.url[:100] for r in api[:3]])
    b.close()
(OUT / "workable_search.json").write_text(json.dumps(found, indent=2), encoding="utf-8")
for h, t in list(found.items())[:40]:
    print(" ", t[:90], "|", h)
print("total:", len(found))
