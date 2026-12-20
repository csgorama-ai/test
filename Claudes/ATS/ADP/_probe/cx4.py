import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "02_Apply_Jobs"))
sys.argv = ["x"]
import apply_adp_job as M
from playwright.sync_api import sync_playwright
STATE = """() => [...document.querySelectorAll('sdf-radio-group')].map(g => g.id + ' value=' + JSON.stringify(g.value) + ' cls=' + (g.className.includes('ng-valid') ? 'valid' : 'invalid') + ' checked=' + [...g.querySelectorAll('sdf-radio-button')].map(r => r.getAttribute('aria-checked')).join('/'))"""
with sync_playwright() as p:
    b = p.chromium.launch(channel="chrome", headless=False)
    pg = b.new_page(viewport={"width": 1280, "height": 1000})
    print("signin:", repr(M.sign_in(pg, "https://myjobs.adp.com/accesscorpcareers/cx/job-details?reqId=5001221212506")))
    pg.wait_for_timeout(3000)
    ck = pg.locator(".onetrust-close-btn-handler")
    if ck.count() and ck.first.is_visible(): ck.first.click()
    pg.locator("sdf-button:visible").filter(has_text="Next").first.click(); pg.wait_for_timeout(5000)
    print("start:", pg.evaluate(STATE))
    g0 = pg.locator("sdf-radio-group").nth(0).locator("sdf-radio-button").last
    g0.click(timeout=8000); pg.wait_for_timeout(2500)
    print("after real click q1:", pg.evaluate(STATE))
    g1 = pg.locator("sdf-radio-group").nth(1).locator("sdf-radio-button").last
    g1.scroll_into_view_if_needed(); g1.click(timeout=8000); pg.wait_for_timeout(3000)
    print("after real click q2:", pg.evaluate(STATE))
    print("selects:", pg.locator("sdf-select-simple").count(), pg.evaluate("() => document.querySelector('main, body').innerText.match(/What is your highest[^\\\\n]*/)"))
    pg.wait_for_timeout(2000)
    host = pg.locator("sdf-select-simple").first
    host.scroll_into_view_if_needed(); host.click(); pg.wait_for_timeout(2500)
    pg.screenshot(path=str(Path(__file__).resolve().parent / "out" / "edu_click.png"))
    print("SHADOW:", host.evaluate("e => e.shadowRoot ? e.shadowRoot.innerHTML.slice(0, 1500) : 'none'"))
    print("ROLES:", pg.evaluate("""() => { const out = []; const walk = (r, d) => r.querySelectorAll('*').forEach(e => {
        const role = e.getAttribute('role'); if (role && /option|listbox|menu/.test(role) && e.getClientRects().length) out.push(d + ' ' + e.tagName + ' role=' + role + ' txt=' + (e.textContent||'').trim().slice(0, 40));
        if (e.shadowRoot) walk(e.shadowRoot, d + 1); }); walk(document, 0); return out.slice(0, 15); }"""))
    print("PW options:", pg.get_by_role("option").count(), pg.locator("sdf-select-simple").first.get_by_role("option").count())
    print("ITEMS:", pg.evaluate("() => [...document.querySelectorAll('sdf-select-item, sdf-select-simple *')].slice(0,10).map(e => e.tagName + '|' + (e.textContent||'').trim().slice(0,30))"))
    b.close()
