"""Read-only Eightfold probe (2026-12-12): search one tenant for India programme roles, open the first matching job,
click Apply and list the form fields + captcha frames. Fills nothing, submits nothing.
    python3 Eightfold/_probe/probe_form.py paypal "program manager"
"""
import json, re, sys, time
from pathlib import Path
from playwright.sync_api import sync_playwright

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT.parent))
from shared.human import pause  # noqa: E402

tenant, query = sys.argv[1], (sys.argv[2] if len(sys.argv) > 2 else "program manager")
OUT = ROOT / "logs" / f"probe_{tenant}_{time.strftime('%Y%m%d_%H%M%S')}"
OUT.mkdir(parents=True, exist_ok=True)
FIELDS = r"""() => [...document.querySelectorAll('input, select, textarea')].filter(e => {
  const r = e.getBoundingClientRect(); return (r.width > 0 && r.height > 0) || e.type === 'file'; }).map(e => {
  let lab = (e.labels && e.labels[0] && e.labels[0].innerText) || e.getAttribute('aria-label') || e.placeholder || '';
  if (!lab) { const b = e.closest('div'); lab = b ? b.innerText.slice(0, 80) : ''; }
  return {tag: e.tagName, type: e.type, id: e.id, name: e.name, label: lab.replace(/\s+/g, ' ').trim().slice(0, 90),
          req: e.required || e.getAttribute('aria-required') === 'true'}; })"""


def frames(pg):
    return [f.url[:120] for f in pg.frames if re.search(r"captcha|recaptcha|hcaptcha|turnstile|challenge", f.url, re.I)]


with sync_playwright() as p:
    b = p.chromium.launch(channel="msedge", headless=False)   # Edge: Chrome crashed twice on Eightfold screenshots (2026-12-12)
    pg = b.new_page(viewport={"width": 1280, "height": 1000})
    url = f"https://{tenant}.eightfold.ai/careers?query={query.replace(' ', '%20')}&location=India"
    pg.goto(url, wait_until="domcontentloaded", timeout=90000)
    pg.wait_for_timeout(12000)
    links = pg.evaluate("""() => [...document.querySelectorAll('a[href*="/careers/job/"], a[href*="pid="], [data-test-id*=job] a')]
        .map(a => ({t: (a.innerText || '').trim().split('\\n')[0].slice(0, 90), h: a.href})).filter(x => x.t)""")
    print("search:", pg.url[:120], "| job links:", len(links))
    for x in links[:10]:
        print("  ", x["t"], "|", x["h"][:110])
    pass  # no screenshots: they crashed Chrome on Eightfold pages
    if not links:
        print("visible text:", pg.locator("body").inner_text()[:600].replace("\n", " | "))
        b.close(); sys.exit(0)
    pause("between_pages", print)
    pick = next((x for x in links if __import__("re").search(r"program manager|programme manager|delivery", x["t"], __import__("re").I)), links[0])
    print("opening:", pick["t"])
    pg.goto(pick["h"], wait_until="domcontentloaded", timeout=90000)
    pg.wait_for_timeout(9000)
    print("job page:", pg.url[:120], "| captcha frames:", frames(pg))
    btn = pg.locator("button:visible, a:visible").filter(has_text=re.compile(r"^\s*apply( now)?\s*$", re.I))
    print("apply buttons:", btn.count())
    href = btn.first.get_attribute("href") if btn.count() else None
    if href:                                      # the Apply button is a plain link to /careers/apply?pid=...
        pause("between_steps", print)
        pg.goto(href if href.startswith("http") else f"https://{tenant}.eightfold.ai{href}", wait_until="domcontentloaded", timeout=90000)
        pg.wait_for_timeout(12000)
    elif btn.count():
        pause("between_steps", print)
        btn.first.click(force=True)
        pg.wait_for_timeout(10000)
    f = pg.evaluate(FIELDS)
    print("form page:", pg.url[:140], "| captcha frames:", frames(pg))
    for x in f:
        print("   ", ("REQ " if x["req"] else "    ") + f"{x['tag']:8s} {x['type']:10s} {x['label'][:70]!r} [{x['id'] or x['name']}]")
    (OUT / "form.html").write_text(pg.evaluate("() => document.body.outerHTML"), encoding="utf-8")
    # open each custom dropdown once to read its options (no selection is made)
    opts = {}
    for i, x in enumerate(f):
        if x["label"] == "Select" and x["id"]:
            try:
                el = pg.locator(f'[id="{x["id"]}"]').first
                el.scroll_into_view_if_needed(timeout=5000); el.click(timeout=5000); pg.wait_for_timeout(1200)
                opts[x["id"]] = pg.evaluate("() => [...document.querySelectorAll('[role=option]')].filter(o => o.getBoundingClientRect().height > 0).map(o => o.innerText.trim()).slice(0, 12)")
                pg.keyboard.press("Escape"); pg.wait_for_timeout(600)
            except Exception as e:
                opts[x["id"]] = ["ERR " + str(e)[:60]]
    (OUT / "options.json").write_text(json.dumps(opts, indent=1, ensure_ascii=False), encoding="utf-8")
    (OUT / "fields.json").write_text(json.dumps({"url": pg.url, "fields": f, "frames": frames(pg)}, indent=1))
    pass  # no screenshots: they crashed Chrome on Eightfold pages
    b.close()
print("out:", OUT)
