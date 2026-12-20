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
    res = {"job": "x", "company": "accesscorpcareers", "title": "t"}
    pg.wait_for_timeout(3000)
    # walk to the Documents step (Next until the page says 'Upload your documents')
    for _ in range(4):
        if "Upload your documents" in pg.locator("body").inner_text(): break
        M.cx_fill(pg, "x"); pg.wait_for_timeout(2000)
        M.cx_fill(pg, "x"); pg.wait_for_timeout(2000)
        M.cx_fill(pg, "x"); pg.wait_for_timeout(2000)
        pg.locator("sdf-button:visible").filter(has_text="Next").first.click(); pg.wait_for_timeout(5000)
    print("ON DOCS:", "Upload your documents" in pg.locator("body").inner_text())
    print(pg.evaluate("""() => { const out = []; const walk = (r, d) => r.querySelectorAll('*').forEach(e => {
        if ((e.tagName === 'INPUT' && e.type === 'file') || /UPLOAD|FILE|DOCUMENT/.test(e.tagName) || /upload/i.test(e.getAttribute('aria-label') || ''))
          out.push(d + ' ' + e.tagName + ' type=' + (e.type||'') + ' aria=' + (e.getAttribute('aria-label')||'') + ' accept=' + (e.getAttribute('accept')||'') + ' vis=' + e.getClientRects().length);
        if (e.shadowRoot) walk(e.shadowRoot, d + 1); }); walk(document, 0); return out; }"""))
    btn = pg.locator("sdf-button[aria-label='upload Resume']").first
    btn.click(); pg.wait_for_timeout(2000)
    print("MENU:", pg.evaluate("""() => { const out = []; const walk = (r) => r.querySelectorAll('*').forEach(e => {
        const t = (e.innerText || e.textContent || '').trim(); if (/^upload/i.test(t) && t.length < 40 && e.getClientRects().length) out.push(e.tagName + '|' + t + '|role=' + e.getAttribute('role'));
        if (e.shadowRoot) walk(e.shadowRoot); }); walk(document); return out.slice(0, 10); }"""))
    print("FILE INPUTS:", pg.evaluate("""() => { const out = []; const walk = (r, path) => r.querySelectorAll('*').forEach(e => {
        if (e.tagName === 'INPUT' && e.type === 'file') out.push(path + ' > ' + e.outerHTML.slice(0, 160));
        if (e.shadowRoot) walk(e.shadowRoot, path + ' > ' + e.tagName); }); walk(document, 'doc'); return out; }"""))
    fi = pg.locator("input[type=file]")
    print("PW file inputs:", fi.count())
    if fi.count():
        fi.last.set_input_files(str(M.CV)); print("SET via input")
    pg.wait_for_timeout(6000)
    print("PANEL TEXT:", pg.evaluate("""() => { const u = document.querySelector('sdf-file-uploader'); let t = ''; const walk = r => r.querySelectorAll('*').forEach(e => { if (e.children.length === 0 && e.textContent.trim()) t += e.textContent.trim() + ' | '; if (e.shadowRoot) walk(e.shadowRoot); }); walk(u); return t.slice(0, 500); }"""))
    print("BUTTONS:", pg.evaluate("""() => [...document.querySelectorAll('sdf-button, button')].filter(e => e.getClientRects().length).map(e => (e.innerText || e.getAttribute('aria-label') || '').trim()).filter(Boolean).slice(0, 20)"""))
    pg.screenshot(path=str(Path(__file__).resolve().parent / "out" / "upload_panel.png"))
    b.close()
