"""Dump the Workable apply form (label, required, type, name, options) for given job URLs. Never fills or submits."""
import json, re, sys
from pathlib import Path
from playwright.sync_api import sync_playwright

OUT = Path(__file__).resolve().parent
JS = r"""() => {
  const out = [];
  document.querySelectorAll('input,select,textarea,[role=combobox],[role=radiogroup],[role=listbox]').forEach(e => {
    if (e.type === 'hidden') return;
    const vis = e.type === 'file' || e.getBoundingClientRect().width > 0;
    if (!vis) return;
    let lab = (e.labels && e.labels[0] && e.labels[0].innerText) || '';
    const lb = e.getAttribute('aria-labelledby');
    if (!lab && lb) lab = lb.split(' ').map(i => (document.getElementById(i) || {}).innerText || '').join(' ');
    if (!lab) { let n = e; for (let k = 0; k < 5 && n && !lab; k++) { n = n.parentElement; const l = n && n.querySelector('label, legend'); if (l) lab = l.innerText; } }
    out.push({tag: e.tagName, type: e.type || e.getAttribute('role') || '', name: e.name || '', id: e.id || '',
              label: (lab || e.getAttribute('aria-label') || e.placeholder || '').replace(/\s+/g, ' ').trim().slice(0, 120),
              req: !!(e.required || e.getAttribute('aria-required') === 'true' || /\*/.test(lab)),
              value: e.type === 'checkbox' || e.type === 'radio' ? (e.checked ? 'on' : '') : (e.value || '').slice(0, 30),
              options: e.tagName === 'SELECT' ? [...e.options].map(o => o.text).slice(0, 12) : undefined});
  });
  return out;
}"""

res = {}
with sync_playwright() as p:
    b = p.chromium.launch(channel="chrome", headless=False)
    pg = b.new_page(viewport={"width": 1280, "height": 1000})
    for url in sys.argv[1:]:
        pg.goto(url, wait_until="domcontentloaded", timeout=60000)
        pg.wait_for_timeout(5000)
        for n in ("Accept all", "Accept All", "Decline"):
            bt = pg.locator("button:visible").filter(has_text=re.compile(rf"^\s*{n}\s*$", re.I))
            if bt.count():
                bt.first.click(); pg.wait_for_timeout(500); break
        ap = pg.locator("a:visible, button:visible").filter(has_text=re.compile(r"^\s*apply( now)?\s*$", re.I))
        if ap.count():
            ap.first.click(); pg.wait_for_timeout(6000)
        cur = pg.context.pages[-1]
        f = cur.evaluate(JS)
        res[url] = {"apply_url": cur.url, "fields": f}
        print("==", cur.url)
        for x in f:
            print(f"   {'REQ' if x['req'] else '   '} {x['type']:10s} {x['label'][:85]!r} name={x['name'][:30]} id={x['id'][:30]}"
                  + (f" opts={x['options']}" if x.get("options") else ""), flush=True)
        for extra in pg.context.pages[1:]:
            extra.close()
    b.close()
(OUT / "workable_forms.json").write_text(json.dumps(res, indent=2), encoding="utf-8")
