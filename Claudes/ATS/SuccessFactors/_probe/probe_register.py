"""Open the SuccessFactors 'Create an account' form for a job and list its fields + captcha. Never submits."""
import re, sys, time
from pathlib import Path
from playwright.sync_api import sync_playwright

OUT = Path(__file__).resolve().parent
JOB = sys.argv[1]

FIELDS = """() => [...document.querySelectorAll('input,select,textarea,button')]
  .filter(e => e.getBoundingClientRect().width > 0)
  .map(e => { const l = e.labels && e.labels[0] ? e.labels[0].innerText.trim() : '';
     return [e.tagName, e.type || '', e.id || '', e.name || '', (l || e.getAttribute('aria-label') || e.placeholder || e.innerText || '').trim().replace(/\\s+/g,' ').slice(0,60),
             e.required || e.getAttribute('aria-required') === 'true' ? 'REQ' : ''].join(' | '); })"""


def log(*a):
    print(time.strftime("%H:%M:%S"), *a, flush=True)


def captcha(pg):
    frames = [f.url[:80] for f in pg.frames if re.search(r"captcha|turnstile|challenges\.cloudflare|arkose", f.url, re.I)]
    return frames, pg.locator(".g-recaptcha, .h-captcha, .cf-turnstile, iframe[src*=captcha], img[src*=captcha i], [id*=captcha i]").count()


with sync_playwright() as p:
    b = p.chromium.launch(channel="chrome", headless=False, timeout=60000)
    pg = b.new_page(viewport={"width": 1280, "height": 1000})
    pg.set_default_timeout(20000)
    pg.goto(JOB, wait_until="domcontentloaded", timeout=60000)
    pg.wait_for_timeout(5000)
    for sel in ("#truste-consent-required", "button:has-text('Reject All')", "button:has-text('Decline')"):
        if pg.locator(sel).count() and pg.locator(sel).first.is_visible():
            pg.locator(sel).first.click(); pg.wait_for_timeout(1500); break
    pg.locator("a:visible, button:visible").filter(has_text=re.compile(r"\bapply now\b", re.I)).first.click()
    pg.wait_for_timeout(8000)
    if len(pg.context.pages) > 1:
        pg = pg.context.pages[-1]; pg.wait_for_timeout(4000)
    rej = pg.locator("#truste-consent-required")
    if rej.count():
        rej.click(); pg.wait_for_timeout(1000)
    log("sign-in url:", pg.url)
    log("sign-in page captcha:", captcha(pg))
    link = pg.locator("a:visible, button:visible").filter(has_text=re.compile(r"create an account|register|sign up", re.I))
    log("create-account links:", [t.strip()[:40] for t in link.all_inner_texts()])
    link.first.click()
    pg.wait_for_timeout(7000)
    log("register url:", pg.url)
    log("register page captcha:", captcha(pg))
    for line in pg.evaluate(FIELDS)[:60]:
        print("    ", line)
    log("text:", pg.inner_text("body")[:900].replace("\n", " / "))
    pg.screenshot(path=str(OUT / "3_register.png"), full_page=True)
    b.close()
