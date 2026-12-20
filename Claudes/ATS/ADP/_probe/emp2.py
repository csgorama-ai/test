import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "02_Apply_Jobs"))
sys.argv = ["x"]
import apply_adp_job as M
from playwright.sync_api import sync_playwright
with sync_playwright() as p:
    b = p.chromium.launch(channel="chrome", headless=False)
    pg = b.new_page(viewport={"width": 1280, "height": 1000})
    print("signin:", repr(M.sign_in(pg, "https://myjobs.adp.com/leachcorp/cx/job-details?reqId=5001236031606")))
    M.wait_ready(pg)
    for _ in range(3):
        t = M.step_title(pg); print("STEP:", t)
        if "Employment" in t:
            break
        pg.locator(".appGo:visible").first.click(); pg.wait_for_timeout(5000); M.wait_ready(pg)
        print("errors:", M.page_errors(pg))
    for sdef in pg.evaluate(M.DIJIT_JS):
        if sdef["label"] == "Type":
            print("TYPE OPTIONS:", M.dijit_options(pg, sdef["k"])); pg.keyboard.press("Escape")
    rm = pg.get_by_text("Remove Last Previous Employer", exact=True)
    add = pg.get_by_text("Add Previous Employer", exact=True)
    print("remove ctl:", rm.count(), "add ctl:", add.count())
    if rm.count():
        print("remove el:", rm.first.evaluate("e => e.tagName + '|' + e.className + '|' + (e.closest('[widgetid]')||{}).id"))
    print("employer tiles:", pg.evaluate("() => [...document.querySelectorAll('*')].filter(e => e.children.length <= 3 && /^(current|previous) employer\\s*\\d*$/i.test((e.innerText||'').replace(/\\s+/g,' ').trim()) && e.getClientRects().length).map(e => e.innerText.replace(/\\s+/g,' ').trim())"))
    b.close()
