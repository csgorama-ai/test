import sys, json, time
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "02_Apply_Jobs"))
import apply_adp_job as M
from playwright.sync_api import sync_playwright
with sync_playwright() as p:
    b = p.chromium.launch(channel="chrome", headless=False)
    pg = b.new_page(viewport={"width": 1280, "height": 1000})
    print("signin:", repr(M.sign_in(pg, sys.argv[1])))
    M.wait_ready(pg)
    pg.evaluate("""() => document.querySelectorAll('*').forEach(e => { if (e.scrollHeight > e.clientHeight + 50 && /auto|scroll/.test(getComputedStyle(e).overflowY)) e.scrollTop = e.scrollHeight; })""")
    pg.wait_for_timeout(1500)
    pg.screenshot(path=str(Path(__file__).resolve().parent / "out" / "step1_bottom.png"))
    print(pg.evaluate("""() => { let e = document.elementFromPoint(706, 808); const out = [];
        for (let k = 0; k < 6 && e; k++, e = e.parentElement) out.push(e.tagName + '|id=' + e.id + '|cls=' + (e.className||'').toString().slice(0,70) + '|role=' + e.getAttribute('role') + '|title=' + e.title + '|wid=' + e.getAttribute('widgetid'));
        return out; }"""))
    b.close()
