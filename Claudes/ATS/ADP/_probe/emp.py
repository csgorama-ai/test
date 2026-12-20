import sys, json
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
    print("STEP:", M.step_title(pg))
    for f in pg.evaluate(M.FIELDS_JS):
        print("F", f["type"], "|", f["label"][:70], "|", "<set>" if f["value"] else "", "| req" if f["req"] else "")
    for s in pg.evaluate(M.DIJIT_JS):
        opts = M.dijit_options(pg, s["k"]); pg.keyboard.press("Escape"); pg.wait_for_timeout(400)
        print("D", s["label"][:50], "| cur:", s["current"][:30], "| opts:", opts[:12])
    print("TILES:", pg.evaluate("() => [...document.querySelectorAll('*')].filter(e => /^(Current|Previous) Employer/.test((e.innerText||'').trim()) && e.children.length < 4 && e.getClientRects().length).map(e => e.innerText.trim().replace(/\\n/g,' ')).slice(0, 14)"))
    b.close()
