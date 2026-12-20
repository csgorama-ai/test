"""Search careers.sap.com for India roles that fit a program/project/delivery profile."""
import re, time
from playwright.sync_api import sync_playwright

QUERIES = ["program manager", "project manager", "delivery manager", "programme", "transformation", "engagement manager", "operations manager"]
FIT = re.compile(r"program|programme|project|delivery|transformation|engagement manager|operations", re.I)
EX = re.compile(r"developer|engineer|architect|intern|working student|sales expert|account executive|scientist", re.I)

with sync_playwright() as p:
    b = p.chromium.launch(channel="chrome", headless=False, timeout=60000)
    pg = b.new_page(viewport={"width": 1280, "height": 1000})
    found = {}
    for q in QUERIES:
        pg.goto(f"https://careers.sap.com/search/?q={q.replace(' ', '+')}&locationsearch=India&sortColumn=referencedate&sortDirection=desc",
                wait_until="domcontentloaded", timeout=60000)
        pg.wait_for_timeout(4000)
        rej = pg.locator("#truste-consent-required")
        if rej.count() and rej.first.is_visible():
            rej.first.click(); pg.wait_for_timeout(1000)
        rows = pg.evaluate("""() => [...document.querySelectorAll('tr.data-row, .job-tile, li.job')].map(r => {
             const a = r.querySelector('a[href*="/job/"]'); return a ? [a.innerText.trim(), a.href, (r.innerText||'').replace(/\\s+/g,' ').slice(0,160)] : null; }).filter(Boolean)""")
        if not rows:
            rows = pg.evaluate("""() => [...document.querySelectorAll('a[href*="/job/"]')].map(a => [a.innerText.trim(), a.href, ''])""")
        for t, h, ctx in rows:
            if t and FIT.search(t) and not EX.search(t):
                found[h] = (t, ctx)
        print(time.strftime("%H:%M:%S"), q, "->", len(rows), "rows", flush=True)
    for h, (t, ctx) in found.items():
        print(" ", t[:80], "|", h, "|", ctx[-70:])
    b.close()
