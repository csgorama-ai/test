"""Probe ADP's newer in-site application (myjobs.adp.com/<site>/cx/app?reqId=...): sign in like the
apply script, then dump every screen element (shadow DOM included) of the first application screen.
Does not click Next or Submit.  Usage: python3 probe_cxapp.py <job_url>"""
from __future__ import annotations

import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "02_Apply_Jobs"))
sys.argv = sys.argv[:2]
JOB = sys.argv[1]
sys.argv = ["x"]
import apply_adp_job as M  # noqa: E402
from playwright.sync_api import sync_playwright  # noqa: E402

OUT = Path(__file__).resolve().parent / "out"
DEEP = """() => { const out = [];
  const walk = (root, depth) => root.querySelectorAll('*').forEach(e => {
    const t = e.tagName;
    if ((/^(INPUT|SELECT|TEXTAREA|BUTTON)$/.test(t) || /^SDF-(INPUT|SELECT|SELECT-SIMPLE|CHECKBOX|RADIO|RADIO-GROUP|BUTTON|DATE-PICKER|FILE|TEXTAREA|DROPDOWN|COMBOBOX|AUTOCOMPLETE)/.test(t))
        && e.getClientRects().length)
      out.push({tag: t, depth, type: e.type || e.getAttribute('type') || '', id: e.id, name: e.name || e.getAttribute('name') || '',
                label: (e.getAttribute('label') || e.getAttribute('aria-label') || '').slice(0, 90),
                req: e.hasAttribute('required') || e.getAttribute('aria-required') === 'true',
                val: (e.value === undefined ? '' : String(e.value)).slice(0, 30),
                text: (t === 'INPUT' ? '' : (e.innerText || '')).trim().slice(0, 50)});
    if (e.shadowRoot) walk(e.shadowRoot, depth + 1); });
  walk(document, 0); return out; }"""

with sync_playwright() as p:
    b = p.chromium.launch(channel="chrome", headless=False)
    pg = b.new_page(viewport={"width": 1280, "height": 1000})
    print("sign_in:", repr(M.sign_in(pg, JOB)))
    print("URL:", pg.url)
    for _ in range(12):
        pg.wait_for_timeout(5000)
        if len(pg.locator("body").inner_text().strip()) > 200:
            break
    pg.screenshot(path=str(OUT / "cxapp_1.png"), full_page=True)
    print(pg.locator("body").inner_text()[:1500].replace("\n", " | "))
    els = [e for e in pg.evaluate(DEEP) if "preferences" not in e["text"]]
    (OUT / "cxapp_1.json").write_text(json.dumps(els, indent=1), encoding="utf-8")
    for e in els[:70]:
        print("  ", e)
    sel = pg.locator("#field_country")
    print("COUNTRY host:", sel.evaluate("e => e.outerHTML.slice(0, 400)"))
    print("COUNTRY label:", sel.evaluate("e => { let p = e.parentElement; for (let k=0;k<4&&p;k++,p=p.parentElement){ const t=(p.innerText||'').trim(); if (t) return t.slice(0,80);} return ''; }"))
    sel.click(); pg.wait_for_timeout(1500)
    opts = pg.get_by_role("option")
    print("options visible:", opts.count(), [opts.nth(i).inner_text()[:25] for i in range(min(opts.count(), 6))])
    pg.keyboard.press("Escape")
    pg.locator("sdf-button").filter(has_text="Next").first.click()
    pg.wait_for_timeout(6000)
    print("AFTER NEXT body:", pg.locator("body").inner_text()[:900].replace("\n", " | "))
    pg.screenshot(path=str(OUT / "cxapp_2.png"), full_page=True)
    for e in [e for e in pg.evaluate(DEEP) if "preferences" not in e["text"]][:50]:
        print("  ", e)
    b.close()
