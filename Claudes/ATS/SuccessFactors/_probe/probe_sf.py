"""Probe a SuccessFactors career site: search, open a job, click Apply, report captcha + fields. Never submits."""
import re, sys, time
from pathlib import Path
from playwright.sync_api import sync_playwright

OUT = Path(__file__).resolve().parent
SEARCH = sys.argv[1] if len(sys.argv) > 1 else "https://jobs.sap.com/search/?q=program+manager&locationsearch=India"


def log(*a):
    print(time.strftime("%H:%M:%S"), *a, flush=True)


def captcha(pg):
    frames = [f.url[:80] for f in pg.frames if re.search(r"captcha|turnstile|challenges\.cloudflare|arkose|funcaptcha", f.url, re.I)]
    dom = pg.locator(".g-recaptcha, .h-captcha, .cf-turnstile, iframe[src*=captcha], iframe[title*=captcha i]").count()
    return frames, dom


FIELDS = """() => [...document.querySelectorAll('input,select,textarea,button')]
  .filter(e => e.getBoundingClientRect().width > 0)
  .map(e => [e.tagName, e.type || '', e.id || '', e.name || '',
             (e.getAttribute('aria-label') || e.placeholder || e.innerText || e.value || '').trim().replace(/\\s+/g,' ').slice(0,50)].join(' | '))"""

with sync_playwright() as p:
    b = p.chromium.launch(channel="chrome", headless=False, timeout=60000)
    pg = b.new_page(viewport={"width": 1280, "height": 1000})
    pg.set_default_timeout(20000)
    pg.goto(SEARCH, wait_until="domcontentloaded", timeout=60000)
    pg.wait_for_timeout(6000)
    for name in ("Accept All", "Accept all", "Accept", "Reject All", "Decline"):
        bt = pg.locator("button:visible").filter(has_text=re.compile(rf"^\s*{name}\s*$", re.I))
        if bt.count():
            bt.first.click(); pg.wait_for_timeout(1000); break
    pg.wait_for_timeout(4000)
    try:
        pg.wait_for_load_state("domcontentloaded", timeout=20000)
    except Exception:
        pass
    pg.wait_for_timeout(2000)
    log("search url:", pg.url)
    log("captcha on search:", captcha(pg))
    links = pg.evaluate("""() => [...document.querySelectorAll('a[href*="/job/"]')].map(a => [a.innerText.trim(), a.href]).filter(x => x[0])""")
    seen = []
    for t, h in links:
        if h not in [s[1] for s in seen]:
            seen.append((t, h))
    for t, h in seen[:12]:
        print("   ", t[:70], "|", h)
    pg.screenshot(path=str(OUT / "1_search.png"))
    if not seen:
        log("no job links found"); b.close(); sys.exit(0)
    job = next((s for s in seen if re.search(r"program|project|delivery", s[0], re.I)), seen[0])
    if len(sys.argv) > 2:
        job = ("(given)", sys.argv[2])
    log("opening:", job[0])
    pg.goto(job[1], wait_until="domcontentloaded", timeout=60000)
    pg.wait_for_timeout(5000)
    log("captcha on job page:", captcha(pg))
    apply = pg.locator("a:visible, button:visible, input[type=submit]:visible").filter(has_text=re.compile(r"\bapply\b", re.I))
    if not apply.count():
        apply = pg.locator("a.dialogApplyBtn, a[href*=apply i]:visible, [class*=apply i]:visible")
    log("apply buttons:", apply.count(), [x.strip()[:30] for x in apply.all_inner_texts()][:5])
    if apply.count():
        apply.first.click()
        pg.wait_for_timeout(8000)
        if len(pg.context.pages) > 1:
            pg = pg.context.pages[-1]; pg.wait_for_timeout(5000)
        log("after apply url:", pg.url)
        log("captcha after apply:", captcha(pg))
        print("\n".join("     " + x for x in pg.evaluate(FIELDS)[:40]))
        log("text:", pg.inner_text("body")[:700].replace("\n", " / "))
        pg.screenshot(path=str(OUT / "2_after_apply.png"), full_page=True)
    b.close()
