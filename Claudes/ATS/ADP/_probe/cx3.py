import sys, json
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
    pg.locator("sdf-button:visible").filter(has_text="Next").first.click(); pg.wait_for_timeout(5000)
    M.cx_fill(pg, "x"); pg.wait_for_timeout(2500)
    for f in pg.evaluate(M.CX_JS):
        print(json.dumps(f)[:250])
    print("selects in DOM:", pg.evaluate("() => [...document.querySelectorAll('sdf-select-simple')].map(e => ({vis: e.getClientRects().length, inGroup: !!(e.parentElement && e.parentElement.closest('sdf-select-simple, sdf-radio-group')), attr: e.getAttribute('data-cx-i'), val: String(e.value)}))"))
    b.close()
