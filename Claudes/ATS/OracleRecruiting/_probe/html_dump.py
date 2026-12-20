"""Read-only: authenticate, then save trimmed HTML of every form row on steps 1-3. Never clicks Submit."""
import json, re, sys, time
from pathlib import Path
from playwright.sync_api import sync_playwright

sys.path.insert(0, str(Path(__file__).resolve().parent))
from otp import find_code

def log(*a):
    print(time.strftime("%H:%M:%S"), *a, flush=True)

A = json.loads((Path(__file__).resolve().parents[2] / "config" / "applicant.json").read_text(encoding="utf-8"))

ROWS = """() => {
  const rows = [...document.querySelectorAll('.input-row, fieldset, [class*=question]')]
    .filter(r => r.getBoundingClientRect().width > 0 && !r.querySelector('.input-row .input-row'));
  const seen = new Set(); const out = [];
  rows.forEach(r => {
    let h = r.outerHTML.replace(/<svg[\\s\\S]*?<\\/svg>/g, '<svg/>').replace(/\\s+/g, ' ')
      .replace(/ (data-bind|style|class)="[^"]{60,}"/g, ' $1="…"');
    if (seen.has(h)) return; seen.add(h);
    out.push(h.slice(0, 1400));
  });
  return out;
}"""

url = sys.argv[1].rstrip("/") + "/apply/email"
out = []
with sync_playwright() as p:
    b = p.chromium.launch(channel="chrome", headless=False, timeout=60000)
    pg = b.new_page(viewport={"width": 1280, "height": 1000})
    pg.set_default_timeout(15000)
    pg.goto(url, wait_until="domcontentloaded", timeout=60000)
    pg.wait_for_timeout(7000)
    pg.locator("#primary-email-1").click()
    pg.keyboard.type(A["email"], delay=40)
    pg.locator("#legal-disclaimer-checkbox").evaluate("e => { if (!e.checked) e.click() }")
    t0 = time.time()
    pg.locator("button:has-text('Next'):visible").first.click()
    for _ in range(20):
        pg.wait_for_timeout(1500)
        if "/apply/section/" in pg.url or pg.get_by_text("Confirm Your Identity").count():
            break
    if "/apply/section/" not in pg.url:
        code = find_code(t0, timeout=180, verbose=False)
        boxes = pg.locator("input:visible:not([type=email]):not([type=checkbox]):not([name*=honey])")
        for i, d in enumerate(code):
            boxes.nth(i).click(); boxes.nth(i).type(d)
        pg.locator("button:visible").filter(has_text=re.compile("verify", re.I)).first.click()
        pg.wait_for_url(re.compile(r"/apply/section/1"), timeout=40000)
    for step in (1, 2, 3):
        pg.wait_for_timeout(5000)
        rows = pg.evaluate(ROWS)
        out.append(f"\n\n######## STEP {step}  ({len(rows)} rows)\n")
        out.extend(f"\n--- row {i}\n{r}" for i, r in enumerate(rows))
        log(f"step {step}: {len(rows)} rows")
        if step < 3:
            pg.locator("button.apply-flow-pagination__button:has-text('Next'):visible").first.click()
            pg.wait_for_url(re.compile(rf"/apply/section/{step+1}"), timeout=20000)
    b.close()
Path("_probe/rows.html.txt").write_text("".join(out), encoding="utf-8")
log("saved _probe/rows.html.txt")
