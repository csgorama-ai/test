"""Probe a Zoho Recruit careers site: open first job, click Apply, report captcha + fields. Never submits."""
import re, sys, time
from pathlib import Path
from playwright.sync_api import sync_playwright

OUT = Path(__file__).resolve().parent
URL = sys.argv[1]


def log(*a):
    print(time.strftime("%H:%M:%S"), *a, flush=True)


def captcha(pg):
    frames = [f.url[:80] for f in pg.frames if re.search(r"captcha|turnstile|challenges\.cloudflare", f.url, re.I)]
    vis = []
    for fr in pg.frames:
        if re.search(r"recaptcha|hcaptcha|turnstile", fr.url, re.I):
            try:
                bb = fr.frame_element().bounding_box()
                if bb and bb["width"] > 40 and bb["height"] > 40:
                    vis.append(f"{fr.url[:40]} {int(bb['width'])}x{int(bb['height'])}")
            except Exception:
                pass
    fields = pg.locator("input[name*=captcha i]:visible, input[id*=captcha i]:visible, img[src*=captcha i]:visible").count()
    return {"frames": frames, "visible": vis, "captcha_fields": fields}


FIELDS = """() => [...document.querySelectorAll('input,select,textarea,button')]
  .filter(e => e.type === 'file' || e.getBoundingClientRect().width > 0)
  .map(e => { const l = e.labels && e.labels[0] ? e.labels[0].innerText.trim() : '';
     return [e.tagName, e.type || '', e.id || '', e.name || '', (l || e.getAttribute('aria-label') || e.placeholder || e.innerText || '').trim().replace(/\\s+/g,' ').slice(0,50), e.required ? 'REQ' : ''].join(' | '); })"""

with sync_playwright() as p:
    b = p.chromium.launch(channel="chrome", headless=False, timeout=60000)
    pg = b.new_page(viewport={"width": 1280, "height": 1000})
    pg.set_default_timeout(20000)
    pg.goto(URL, wait_until="domcontentloaded", timeout=60000)
    pg.wait_for_timeout(7000)
    log("list url:", pg.url, "| captcha:", captcha(pg))
    jobs = pg.evaluate("""() => [...document.querySelectorAll('a')].map(a => [a.innerText.trim().replace(/\\s+/g,' '), a.href])
        .filter(x => x[0] && /jobs\\/Careers\\/\\d+|\\/jobs\\/|JobId|jobdetails/i.test(x[1]))""")
    log("job links:", len(jobs))
    for t, h in jobs[:8]:
        print("   ", t[:70], "|", h, flush=True)
    if jobs:
        pg.goto(jobs[0][1], wait_until="domcontentloaded", timeout=60000)
        pg.wait_for_timeout(6000)
    log("job url:", pg.url, "| captcha:", captcha(pg))
    vals = pg.evaluate("() => [...document.querySelectorAll('input[type=button],button,a')].filter(e => /apply/i.test(e.id + ' ' + (e.value||'') + ' ' + (e.innerText||''))).map(e => [e.id, e.value || e.innerText, e.getBoundingClientRect().width > 0])")
    log("apply controls (id, value, visible):", vals)
    # plain Apply (not 'smart apply', which parses the resume into the profile)
    ap = pg.locator("#zr-detail-view-applybtn:visible")
    if not ap.count():
        ap = pg.locator("input[type=button]:visible, button:visible, a:visible").filter(has_text=re.compile(r"^\s*apply( now)?\s*$", re.I))
    if ap.count():
        ap.first.click()
        pg.wait_for_timeout(8000)
        if len(pg.context.pages) > 1:
            pg = pg.context.pages[-1]; pg.wait_for_timeout(4000)
        log("after apply url:", pg.url)
        log("captcha after apply:", captcha(pg))
        for r in pg.evaluate(FIELDS)[:50]:
            print("     ", r, flush=True)
        log("text:", pg.inner_text("body")[:700].replace("\n", " / "))
    pg.screenshot(path=str(OUT / "zoho_after_apply.png"), full_page=True)
    b.close()
