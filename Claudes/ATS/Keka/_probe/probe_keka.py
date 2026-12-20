"""Open a Keka careers job, click Apply, report captcha + form fields. Never submits."""
import re, sys, time
from pathlib import Path
from playwright.sync_api import sync_playwright

OUT = Path(__file__).resolve().parent
JOB = sys.argv[1]


def log(*a):
    print(time.strftime("%H:%M:%S"), *a, flush=True)


def captcha(pg):
    frames = [f.url[:80] for f in pg.frames if re.search(r"captcha|turnstile|challenges\.cloudflare|arkose", f.url, re.I)]
    vis = []
    for fr in pg.frames:
        if re.search(r"recaptcha|hcaptcha|turnstile", fr.url, re.I):
            try:
                bb = fr.frame_element().bounding_box()
                if bb and bb["width"] > 40 and bb["height"] > 40:
                    vis.append(f"{fr.url[:40]} {int(bb['width'])}x{int(bb['height'])}")
            except Exception:
                pass
    scripts = pg.evaluate("() => [...document.scripts].map(s => s.src).filter(s => /captcha|turnstile/i.test(s)).map(s => s.slice(0, 70))")
    return {"frames": frames, "visible": vis, "scripts": scripts[:3]}


FIELDS = """() => [...document.querySelectorAll('input,select,textarea,button')]
  .filter(e => e.type === 'file' || e.getBoundingClientRect().width > 0)
  .map(e => { const l = e.labels && e.labels[0] ? e.labels[0].innerText.trim() : '';
     return [e.tagName, e.type || '', e.id || '', e.name || e.getAttribute('formcontrolname') || '',
       (l || e.getAttribute('aria-label') || e.placeholder || e.innerText || '').trim().replace(/\\s+/g,' ').slice(0,50),
       e.required ? 'REQ' : ''].join(' | '); })"""

with sync_playwright() as p:
    b = p.chromium.launch(channel="chrome", headless=False, timeout=60000)
    pg = b.new_page(viewport={"width": 1280, "height": 1000})
    pg.set_default_timeout(20000)
    pg.goto(JOB, wait_until="domcontentloaded", timeout=60000)
    pg.wait_for_timeout(7000)
    log("job url:", pg.url)
    log("captcha on job:", captcha(pg))
    ap = pg.locator("a:visible, button:visible").filter(has_text=re.compile(r"\bapply\b", re.I))
    log("apply buttons:", [t.strip()[:30] for t in ap.all_inner_texts()][:5])
    if ap.count():
        ap.first.click()
        pg.wait_for_timeout(7000)
        if len(pg.context.pages) > 1:
            pg = pg.context.pages[-1]; pg.wait_for_timeout(4000)
        log("after apply url:", pg.url)
        log("captcha after apply:", captcha(pg))
        for r in pg.evaluate(FIELDS)[:50]:
            print("     ", r, flush=True)
        log("text:", pg.inner_text("body")[:900].replace("\n", " / "))
    pg.screenshot(path=str(OUT / "keka_after_apply.png"), full_page=True)
    b.close()
