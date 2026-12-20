"""Open an Oracle Recruiting job, click Apply, report captcha + fields. Never submits."""
import os, sys, time
from playwright.sync_api import sync_playwright

def log(*a):
    print(time.strftime("%H:%M:%S"), *a, flush=True)

CAPTCHA = "iframe[src*='recaptcha'], iframe[src*='hcaptcha'], iframe[src*='captcha'], .g-recaptcha, .h-captcha, [class*='captcha' i]"
FIELDS = """() => [...document.querySelectorAll('input,select,textarea,button')]
  .filter(e => e.getBoundingClientRect().width > 0)
  .map(e => [e.tagName, e.type || '', e.id || '', e.name || '',
             (e.getAttribute('aria-label') || e.placeholder || e.innerText || '').trim().replace(/\\s+/g,' ').slice(0,60)].join(' | '))"""

def report(pg, tag):
    caps = [f.url[:70] for f in pg.frames if "captcha" in f.url.lower()]
    log(f"[{tag}] url={pg.url[:110]}")
    log(f"[{tag}] captcha frames={caps} captcha dom={pg.locator(CAPTCHA).count()}")
    for line in pg.evaluate(FIELDS)[:30]:
        print("     ", line)
    pg.screenshot(path=f"_probe/{tag}.png", full_page=True)

url = sys.argv[1]
env = {**os.environ, "MOZ_DISABLE_CONTENT_SANDBOX": "1"}
with sync_playwright() as p:
    b = p.firefox.launch(headless=False, env=env, firefox_user_prefs={"security.sandbox.content.level": 0}, timeout=60000)
    pg = b.new_page(viewport={"width": 1280, "height": 1100})
    pg.set_default_timeout(20000)
    pg.goto(url, wait_until="domcontentloaded", timeout=60000)
    pg.wait_for_timeout(8000)
    report(pg, "1_job")
    try:
        pg.locator("button.apply-now-button:visible").first.click(force=True, timeout=5000)
        log("clicked Apply (force)")
    except Exception as e:
        log("click failed, going to apply URL directly:", str(e).splitlines()[0])
        pg.goto(url.rstrip("/") + "/apply/email", wait_until="domcontentloaded", timeout=60000)
    pg.wait_for_timeout(9000)
    report(pg, "2_after_apply")
    b.close()
log("done")
