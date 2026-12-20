"""Probe: open the Workday job, click Apply, dump what the registration screen looks like."""
import sys, json
from playwright.sync_api import sync_playwright

JOB = "https://adobe.wd5.myworkdayjobs.com/en-US/external_experienced/job/Bangalore/Senior-Program-Manager_R173828-1"

def main():
    with sync_playwright() as p:
        b = p.chromium.launch(channel="chrome", headless=False)
        pg = b.new_context(viewport={"width": 1280, "height": 900}).new_page()
        pg.goto(JOB, wait_until="domcontentloaded")
        pg.wait_for_timeout(5000)
        pg.screenshot(path="logs/probe_1_job.png")
        btn = pg.locator("[data-automation-id='adventureButton'], a:has-text('Apply')").first
        btn.click()
        pg.wait_for_timeout(3000)
        pg.screenshot(path="logs/probe_2_after_apply.png")
        man = pg.locator("[data-automation-id='applyManually']")
        if man.count():
            man.first.click()
            pg.wait_for_timeout(12000)
        pg.screenshot(path="logs/probe_3_signin.png")
        info = pg.evaluate("""() => [...document.querySelectorAll('input,button,[role=button]')].map(e => ({
            tag: e.tagName, id: e.getAttribute('data-automation-id'), type: e.type, name: e.name,
            text: (e.innerText||'').slice(0,40), vis: !!(e.offsetWidth||e.offsetHeight)})).filter(x => x.vis)""")
        print(json.dumps(info, indent=1))
        print("captcha iframes:", pg.locator("iframe[src*='recaptcha'], iframe[src*='hcaptcha'], iframe[src*='captcha']").count())
        print("URL:", pg.url)
        b.close()

if __name__ == "__main__":
    main()

