"""Probe a Darwinbox careers site: list jobs, open one, click Apply, report captcha + fields. Never submits."""
import re, sys, time
from pathlib import Path
from playwright.sync_api import sync_playwright

OUT = Path(__file__).resolve().parent
URL = sys.argv[1] if len(sys.argv) > 1 else "https://nextgen.darwinbox.in/ms/candidate/careers"


def log(*a):
    print(time.strftime("%H:%M:%S"), *a, flush=True)


def captcha(pg):
    frames = [f.url[:80] for f in pg.frames if re.search(r"captcha|turnstile|challenges\.cloudflare|arkose", f.url, re.I)]
    dom = pg.locator(".g-recaptcha, .h-captcha, .cf-turnstile, iframe[src*=captcha], [class*=captcha i], [id*=captcha i]").count()
    scripts = pg.evaluate("() => [...document.scripts].map(s => s.src).filter(s => /captcha|turnstile/i.test(s))")
    return {"frames": frames, "dom": dom, "scripts": scripts[:3]}


FIELDS = """() => [...document.querySelectorAll('input,select,textarea,button')]
  .filter(e => e.type === 'file' || e.getBoundingClientRect().width > 0)
  .map(e => [e.tagName, e.type || '', e.id || '', e.name || '',
     (e.getAttribute('aria-label') || e.placeholder || e.innerText || '').trim().replace(/\\s+/g,' ').slice(0,50),
     e.required ? 'REQ' : ''].join(' | '))"""

with sync_playwright() as p:
    b = p.chromium.launch(channel="chrome", headless=False, timeout=60000)
    pg = b.new_page(viewport={"width": 1280, "height": 1000})
    pg.set_default_timeout(20000)
    pg.goto(URL, wait_until="domcontentloaded", timeout=60000)
    pg.wait_for_timeout(8000)
    log("url:", pg.url)
    log("captcha on list:", captcha(pg))
    jobs = pg.evaluate("""() => [...document.querySelectorAll('a')].map(a => [a.innerText.trim().replace(/\\s+/g,' '), a.href])
        .filter(x => x[0] && /careers\\/[^/]+\\/(view|job|details)|jobDetails|\\/job\\//i.test(x[1]))""")
    log("job links:", len(jobs))
    for t, h in jobs[:10]:
        print("   ", t[:70], "|", h)
    if not jobs:
        log("text:", pg.inner_text("body")[:800].replace("\n", " / "))
        rows = pg.locator("[class*=job i]:visible, tr:visible, li:visible").filter(has_text=re.compile(r"\w{4,}"))
        log("job-ish rows:", rows.count())
        if rows.count():
            rows.first.click(); pg.wait_for_timeout(6000)
    else:
        pg.goto(jobs[0][1], wait_until="domcontentloaded", timeout=60000); pg.wait_for_timeout(6000)
    log("job url:", pg.url)
    log("captcha on job:", captcha(pg))
    ap = pg.locator("a:visible, button:visible").filter(has_text=re.compile(r"\bapply\b", re.I))
    log("apply buttons:", [t.strip()[:30] for t in ap.all_inner_texts()][:5])
    if ap.count():
        ap.first.click(); pg.wait_for_timeout(8000)
        if len(pg.context.pages) > 1:
            pg = pg.context.pages[-1]; pg.wait_for_timeout(4000)
        log("after apply url:", pg.url)
        log("captcha after apply:", captcha(pg))
        print("\n".join("     " + x for x in pg.evaluate(FIELDS)[:50]))
        log("text:", pg.inner_text("body")[:900].replace("\n", " / "))
    pg.screenshot(path=str(OUT / "db_after_apply.png"), full_page=True)
    b.close()
