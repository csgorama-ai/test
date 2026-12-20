import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "02_Apply_Jobs"))
sys.argv = ["x"]
import apply_adp_job as M
from playwright.sync_api import sync_playwright
with sync_playwright() as p:
    b = p.chromium.launch(channel="chrome", headless=False)
    pg = b.new_page(viewport={"width": 1280, "height": 1000})
    print("signin:", repr(M.sign_in(pg, "https://myjobs.adp.com/accesscorpcareers/cx/job-details?reqId=5001221212506")))
    pg.wait_for_timeout(3000)
    c = pg.locator("#onetrust-close-btn-handler")
    if c.count() and c.first.is_visible(): c.first.click(); print("cookie banner closed")
    pg.locator("sdf-button:visible").filter(has_text="Next").first.click(); pg.wait_for_timeout(5000)
    pg.evaluate("""() => { const g = document.querySelector('sdf-radio-group'); }""")
    for q in range(2):
        g = pg.locator("sdf-radio-group").nth(q)
        rb = g.locator("sdf-radio-button").last
        rb.evaluate("r => { const inner = r.shadowRoot && r.shadowRoot.querySelector('input, [role=radio], label, div'); (inner || r).click(); }")
        pg.wait_for_timeout(1500)
    print("TAGS:", pg.evaluate("""() => [...new Set([...document.querySelectorAll('*')].filter(e => /^SDF-/.test(e.tagName) && e.getClientRects().length).map(e => e.tagName))]"""))
    print("SELECT-ish:", pg.evaluate("""() => [...document.querySelectorAll('*')].filter(e => /select|dropdown|combo/i.test(e.tagName) && e.getClientRects().length).map(e => e.tagName + ' name=' + e.getAttribute('name') + ' id=' + e.id + ' txt=' + (e.innerText||'').slice(0,60).replace(/\\n/g,'/'))"""))
    print("COOKIE:", pg.evaluate("""() => [...document.querySelectorAll('button, [role=button]')].filter(e => e.getClientRects().length && /close/i.test(e.getAttribute('aria-label')||'')).map(e => e.tagName + ' id=' + e.id + ' cls=' + (e.className||'').toString().slice(0,50) + ' aria=' + e.getAttribute('aria-label'))"""))
    pg.screenshot(path=str(Path(__file__).resolve().parent / "out" / "cx_step2.png"))
    b.close()
