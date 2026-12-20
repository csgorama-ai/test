"""Dry walk of an Oracle Recruiting application: fill what we know, list every field per step, stop before Submit.

There is deliberately no code path that clicks a Submit button.
"""
import json, os, re, sys, time
from pathlib import Path
from playwright.sync_api import sync_playwright

def log(*a):
    print(time.strftime("%H:%M:%S"), *a, flush=True)

ATS = Path(__file__).resolve().parents[2]
A = json.loads((ATS / "config" / "applicant.json").read_text(encoding="utf-8"))
CV = str((ATS / A["cv_path"]).resolve())
digits = re.sub(r"\D", "", A["phone"])
PHONE = digits[-10:]

# label text, required flag, current value, kind for every visible question block
SCAN = """() => {
  const out = [];
  document.querySelectorAll('label, legend, .input-row__label, [class*=question] h3').forEach(l => {
    const r = l.getBoundingClientRect(); if (r.width === 0) return;
    const txt = (l.innerText || '').trim().replace(/\\s+/g, ' ');
    if (!txt || txt.length > 160) return;
    let ctl = l.htmlFor ? document.getElementById(l.htmlFor) : null;
    out.push({label: txt, req: /\\*/.test(txt) || !!(ctl && (ctl.required || ctl.getAttribute('aria-required') === 'true')),
              kind: ctl ? (ctl.tagName + ':' + (ctl.type || '')) : '', value: ctl && 'value' in ctl ? String(ctl.value).slice(0, 40) : ''});
  });
  return out;
}"""

def dump(pg, tag):
    log(f"===== {tag}  {pg.url[-40:]}")
    head = pg.locator("h1, h2").all_inner_texts()
    log("headings:", [h.strip() for h in head if h.strip()][:6])
    for q in pg.evaluate(SCAN):
        print(f"   {'REQ' if q['req'] else '   '} {q['kind']:16s} {q['label'][:90]!r:95s} = {q['value']!r}")
    caps = [f.url[:60] for f in pg.frames if "bframe" in f.url]
    errs = pg.locator("[class*=error]:visible, [role=alert]:visible").all_inner_texts()
    log("challenge frames:", caps, "| errors:", [e.strip()[:80] for e in errs if e.strip()][:6])
    pg.screenshot(path=f"_probe/{tag}.png", full_page=True)

def jsclick(loc):
    # dispatch the click from page JS; Playwright's own click hangs on navigation in this Firefox setup
    loc.evaluate("e => setTimeout(() => e.click(), 0)")

def fill(pg, sel, val):
    loc = pg.locator(sel)
    if loc.count() and not loc.first.input_value():
        loc.first.click(force=True)
        loc.first.fill(val)
        loc.first.press("Tab")

url = sys.argv[1].rstrip("/") + "/apply/email"
with sync_playwright() as p:
    # Microsoft Edge (separate automation window; does not touch the Workday Chrome run)
    b = p.chromium.launch(channel="chrome", headless=False, timeout=60000)
    pg = b.new_page(viewport={"width": 1280, "height": 1000})
    pg.set_default_timeout(15000)
    pg.goto(url, wait_until="domcontentloaded", timeout=60000)
    pg.wait_for_timeout(8000)
    log("landing url:", pg.url)
    if pg.locator("#primary-email-1").count():
        pg.locator("#primary-email-1").click()
        pg.keyboard.type(A["email"], delay=50)
        # tick the box itself; the label contains a "terms and conditions" link that opens a popup
        box = pg.locator("#legal-disclaimer-checkbox")
        if not box.is_checked():
            # the real input is visually hidden; a DOM click fires the knockout 'checked' binding
            box.evaluate("e => e.click()")
        log("terms checked:", box.is_checked())
        pg.wait_for_timeout(800)
        dump(pg, "s0_email")
        asked_at = time.time()
        pg.locator("button:has-text('Next'):visible").first.click()
    else:
        dump(pg, "s0_landing")
        asked_at = time.time()

    # wait for either the form or the "Confirm Your Identity" code screen
    for _ in range(20):
        pg.wait_for_timeout(2000)
        if "/apply/section/" in pg.url or pg.get_by_text("Confirm Your Identity").count():
            break

    if "/apply/section/" not in pg.url and pg.get_by_text("Confirm Your Identity").count():
        dump(pg, "s0_otp_screen")
        sys.path.insert(0, str(Path(__file__).resolve().parent))
        from otp import find_code
        log("waiting for the verification email...")
        code = find_code(asked_at, timeout=180)
        if not code:
            log("no code email arrived; stopping"); b.close(); sys.exit(0)
        boxes = pg.locator("input:visible:not([type=email]):not([type=checkbox]):not([name*=honey])")
        n = boxes.count()
        log(f"code inputs on screen: {n}")
        if n >= len(code):
            for i, d in enumerate(code):
                boxes.nth(i).click(); boxes.nth(i).type(d)
        else:
            boxes.first.click(); boxes.first.type(code, delay=80)
        pg.wait_for_timeout(1500)
        btn = pg.locator("button:visible").filter(has_text=re.compile(r"verify|confirm|next|continue", re.I))
        if btn.count():
            log("clicking:", btn.first.inner_text().strip())
            btn.first.click()
        try:
            pg.wait_for_url(re.compile(r"/apply/section/1"), timeout=40000)
        except Exception:
            dump(pg, "s0_after_code")
            log("code entered but section 1 not reached; stopping")
            b.close(); sys.exit(0)

    if "/apply/section/" not in pg.url:
        dump(pg, "s0_after_next")
        log("did not reach section 1; stopping")
        b.close(); sys.exit(0)
    pg.wait_for_timeout(5000)

    # ---- step 1: contact + whatever else is on it
    fill(pg, "input[name=firstName]", A["first_name"])
    fill(pg, "input[name=lastName]", A["last_name"])
    tel = pg.locator("input[type=tel]")
    if tel.count() and not tel.first.input_value():
        tel.first.click(force=True); tel.first.fill(PHONE); tel.first.press("Tab")
    cc = pg.locator("#country-codes-dropdownphoneNumber")
    if cc.count() and not cc.input_value():
        cc.click(force=True); cc.fill("+91"); pg.wait_for_timeout(1500)
        opt = pg.locator("[role=option]:has-text('India')")
        if opt.count(): opt.first.click(force=True)
    # resume upload if a plain file input for CV exists in the CV/RESUME block
    files = pg.locator("input[type=file]")
    log("file inputs on step 1:", files.count())
    pg.wait_for_timeout(1500)
    dump(pg, "s1_filled")

    for step in (2, 3):
        nxt = pg.locator("button.apply-flow-pagination__button:has-text('Next'):visible")
        if not nxt.count():
            log("no Next button; stopping"); break
        nxt.first.click()
        try:
            pg.wait_for_url(re.compile(rf"/apply/section/{step}"), timeout=20000)
        except Exception:
            dump(pg, f"s{step-1}_blocked")
            log(f"did not reach step {step} (required fields above)"); break
        pg.wait_for_timeout(5000)
        dump(pg, f"s{step}")

    submit = pg.get_by_role("button", name=re.compile("submit", re.I))
    log("Submit button visible on this step:", submit.count() > 0, "(NOT clicked)")
    pg.wait_for_timeout(3000)
    b.close()
log("done")
