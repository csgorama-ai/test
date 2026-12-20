import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "02_Apply_Jobs"))
sys.argv = ["x"]
import apply_adp_job as M
from playwright.sync_api import sync_playwright
with sync_playwright() as p:
    b = p.chromium.launch(channel="chrome", headless=False)
    pg = b.new_page(viewport={"width": 1280, "height": 1000})
    print("signin:", repr(M.sign_in(pg, sys.argv[1] if len(sys.argv) > 1 else "https://myjobs.adp.com/leachcorp/cx/job-details?reqId=5001236031606")))
    M.wait_ready(pg)
    print(pg.evaluate("""() => [...document.querySelectorAll('*')].filter(e => /^\\s*\\d+\\.\\s+\\S/.test(e.innerText || '') && (e.innerText||'').length < 60 && e.children.length <= 2 && e.getClientRects().length)
        .map(e => e.tagName + '|' + e.innerText.trim() + '|id=' + e.id + '|cls=' + (e.className||'').toString().slice(0,60) + '|onclick=' + !!e.onclick + '|cursor=' + getComputedStyle(e).cursor).slice(0, 20)"""))
    b.close()
