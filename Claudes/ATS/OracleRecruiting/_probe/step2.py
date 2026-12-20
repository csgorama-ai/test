"""Email step only: enter email, accept T&C, click Next, report what appears. Does not submit an application."""
import json, os, sys, time
from pathlib import Path
from playwright.sync_api import sync_playwright

def log(*a):
    print(time.strftime("%H:%M:%S"), *a, flush=True)

APPLICANT = json.loads((Path(__file__).resolve().parents[2] / "config" / "applicant.json").read_text(encoding="utf-8"))
FIELDS = """() => [...document.querySelectorAll('input,select,textarea,button')]
  .filter(e => e.getBoundingClientRect().width > 0)
  .map(e => [e.tagName, e.type || '', e.id || '', e.name || '',
             (e.getAttribute('aria-label') || e.placeholder || e.innerText || '').trim().replace(/\\s+/g,' ').slice(0,60)].join(' | '))"""

def report(pg, tag):
    caps = [f.url[:70] for f in pg.frames if "captcha" in f.url.lower() and "anchor" not in f.url]
    bframe = [f.url[:70] for f in pg.frames if "bframe" in f.url]
    log(f"[{tag}] url={pg.url[:120]}")
    log(f"[{tag}] challenge frames={caps} bframe={bframe}")
    log(f"[{tag}] text: " + pg.inner_text("body")[:600].replace("\n", " / "))
    for line in pg.evaluate(FIELDS)[:30]:
        print("     ", line)
    pg.screenshot(path=f"_probe/{tag}.png", full_page=True)

url = sys.argv[1].rstrip("/") + "/apply/email"
env = {**os.environ, "MOZ_DISABLE_CONTENT_SANDBOX": "1"}
with sync_playwright() as p:
    b = p.firefox.launch(headless=False, env=env, firefox_user_prefs={"security.sandbox.content.level": 0}, timeout=60000)
    pg = b.new_page(viewport={"width": 1280, "height": 1100})
    pg.set_default_timeout(20000)
    pg.goto(url, wait_until="domcontentloaded", timeout=60000)
    pg.wait_for_timeout(8000)
    pg.locator("#primary-email-1").click(force=True)
    pg.keyboard.type(APPLICANT["email"], delay=60)
    # terms checkbox: click its label so the knockout binding updates
    box = pg.locator("input[type=checkbox]").first
    try:
        pg.locator("label:has-text('I agree')").first.click(force=True, timeout=5000)
    except Exception:
        box.check(force=True)
    log("terms checked:", box.is_checked())
    pg.wait_for_timeout(1500)
    pg.get_by_role("button", name="Next").click(force=True)
    for i in range(6):
        pg.wait_for_timeout(4000)
        if "/apply/email" not in pg.url or pg.locator("input[id*='pin' i], input[autocomplete='one-time-code'], input[maxlength='1']").count():
            break
    report(pg, "3_after_next")
    pg.wait_for_timeout(3000)
    b.close()
log("done")
