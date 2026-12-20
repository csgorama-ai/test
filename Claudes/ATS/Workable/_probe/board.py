"""Open a Workable board in Chrome, capture its jobs API call, list job links."""
import json, re, sys, time
from playwright.sync_api import sync_playwright

slug = sys.argv[1] if len(sys.argv) > 1 else "workable"
calls = []
with sync_playwright() as p:
    b = p.chromium.launch(channel="chrome", headless=False)
    pg = b.new_page()
    pg.on("request", lambda r: calls.append((r.method, r.url, r.post_data)) if "/api/" in r.url else None)
    pg.goto(f"https://apply.workable.com/{slug}/", wait_until="domcontentloaded", timeout=60000)
    pg.wait_for_timeout(8000)
    for m, u, d in calls[:12]:
        print(m, u[:120], (d or "")[:200])
    links = pg.evaluate("() => [...document.querySelectorAll('a[href*=\"/j/\"]')].map(a => [a.innerText.trim().replace(/\\s+/g,' ').slice(0,80), a.href])")
    print("job links:", len(links))
    for t, h in links[:10]:
        print("  ", t, "|", h)
    b.close()
