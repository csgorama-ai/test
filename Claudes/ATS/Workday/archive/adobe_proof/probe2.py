"""Probe 2: reach My Information, dump labelled fields, check for account/captcha gates."""
import json
from playwright.sync_api import sync_playwright

JOB = "https://adobe.wd5.myworkdayjobs.com/en-US/external_experienced/job/Bangalore/Senior-Program-Manager_R173828-1"

with sync_playwright() as p:
    b = p.chromium.launch(channel="chrome", headless=False)
    pg = b.new_context(viewport={"width": 1280, "height": 1400}).new_page()
    pg.goto(JOB, wait_until="domcontentloaded")
    pg.wait_for_timeout(5000)
    pg.locator("[data-automation-id='adventureButton']").first.click()
    pg.wait_for_timeout(3000)
    m = pg.locator("[data-automation-id='applyManually']")
    if m.count():
        m.first.click()
    pg.wait_for_selector("[data-automation-id='pageFooterNextButton']", timeout=30000)
    pg.wait_for_timeout(3000)
    pg.screenshot(path="logs/probe2_myinfo.png", full_page=True)
    fields = pg.evaluate("""() => [...document.querySelectorAll('input,textarea,button[aria-haspopup],select')]
      .filter(e => e.offsetWidth || e.offsetHeight).map(e => {
        const w = e.closest('[data-automation-id^=formField]');
        const lab = w ? (w.querySelector('label')||{}).innerText : null;
        return {tag:e.tagName, type:e.type, auto:e.getAttribute('data-automation-id'),
                wrap: w && w.getAttribute('data-automation-id'), label: lab, val: (e.value||'').slice(0,20)};
      })""")
    print(json.dumps(fields, indent=1))
    print("body hints:", [t for t in ["Create Account", "Sign In", "password", "captcha", "Verify"] if t.lower() in pg.inner_text("body").lower()])
    b.close()
