"""ADP step 3 probe: Apply -> email -> security code from Gmail -> record the create-profile /
application screens (fields, buttons, text). Creates the ADP sign-in (email + code); does NOT submit
a profile form or an application.
Usage: python3 probe_adp_profile.py <job_url>"""
from __future__ import annotations

import json
import sys
import time
from pathlib import Path

from playwright.sync_api import sync_playwright

ATS = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ATS))
from shared.otp import find_code  # noqa: E402

OUT = Path(__file__).resolve().parent / "out"
OUT.mkdir(exist_ok=True)
EMAIL = json.loads((ATS / "data" / "ats_credentials.json").read_text(encoding="utf-8"))["user_id"]
JOB = sys.argv[1]

FIELDS = """() => { const out = [];
  const walk = root => root.querySelectorAll('*').forEach(e => {
    if (/^(INPUT|SELECT|TEXTAREA|SDF-BUTTON|BUTTON|SDF-INPUT|SDF-SELECT-SIMPLE|SDF-CHECKBOX|SDF-RADIO|SDF-DATE-PICKER|SDF-FILE-UPLOAD)$/.test(e.tagName) && e.getClientRects().length)
      out.push({tag: e.tagName, type: e.type || '', id: e.id, name: e.name || '',
                label: e.getAttribute('label') || e.getAttribute('aria-label') || '', req: e.hasAttribute('required') || e.getAttribute('aria-required') === 'true',
                text: (e.tagName === 'INPUT' ? (e.value ? '<filled>' : (e.placeholder || '')) : (e.innerText || '')).trim().slice(0, 50)});
    if (e.shadowRoot) walk(e.shadowRoot); });
  walk(document); return out; }"""


def dump(pg, tag):
    pg.screenshot(path=str(OUT / f"{tag}.png"), full_page=True)
    print(f"\n== {tag}  url={pg.url}")
    print(pg.locator("body").inner_text()[:1200].replace("\n", " | "))
    fields = [f for f in pg.evaluate(FIELDS) if "preferences" not in f["text"]]
    (OUT / f"{tag}.json").write_text(json.dumps(fields, indent=1), encoding="utf-8")
    for f in fields[:60]:
        print("  ", f)


with sync_playwright() as p:
    b = p.chromium.launch(channel="chrome", headless=False)
    pg = b.new_page(viewport={"width": 1280, "height": 1000})
    pg.goto(JOB, wait_until="domcontentloaded", timeout=60000)
    pg.wait_for_timeout(8000)
    pg.get_by_role("button", name="Apply", exact=True).first.click()
    pg.wait_for_timeout(8000)
    pg.locator("input:visible").first.fill(EMAIL)
    t0 = time.time()
    pg.get_by_role("button", name="Continue").first.click()
    pg.wait_for_timeout(6000)
    code = find_code(t0, sender=r"adp", timeout=180)
    print("code received:", bool(code))
    if code:
        pg.locator("input:visible").first.fill(code)
        pg.wait_for_timeout(1000)
        for name in ("Verify", "Continue", "Submit"):
            btn = pg.get_by_role("button", name=name)
            if btn.count():
                btn.first.click(); break
        pg.wait_for_timeout(8000)
        agree = pg.locator("#accept-button")
        if agree.count():
            agree.first.click()                 # Employer Privacy Policy: Agree (required to apply)
            print("  privacy policy: agreed")
        for _ in range(20):                     # recruiting.adp.com shows a spinner for a while
            pg.wait_for_timeout(5000)
            if "recruiting.adp.com" in pg.url and len(pg.locator("body").inner_text().strip()) > 80:
                break
        pg.wait_for_timeout(5000)
        dump(pg, "p2_application")
        for i, fr in enumerate(pg.frames[1:], 1):
            try:
                print(f"-- frame {i} {fr.url[:100]}:", fr.locator("body").inner_text()[:500].replace("\n", " | "))
            except Exception:
                pass
    b.close()
