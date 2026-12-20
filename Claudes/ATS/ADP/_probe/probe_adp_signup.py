"""ADP step 2 probe: Apply -> enter the shared ATS email -> Continue -> record what ADP asks next
(password? one-time code? create-profile form?). Stops there: no password or profile is submitted.
Usage: python3 probe_adp_signup.py <job_url>"""
from __future__ import annotations

import json
import sys
from pathlib import Path

from playwright.sync_api import sync_playwright

ATS = Path(__file__).resolve().parents[2]
OUT = Path(__file__).resolve().parent / "out"
OUT.mkdir(exist_ok=True)
EMAIL = json.loads((ATS / "data" / "ats_credentials.json").read_text(encoding="utf-8"))["user_id"]
JOB = sys.argv[1]

# Playwright CSS pierces open shadow roots, so 'input' finds the inputs inside ADP's sdf-* components
FIELDS = """() => { const out = [];
  const walk = root => root.querySelectorAll('*').forEach(e => {
    if (/^(INPUT|SELECT|TEXTAREA|SDF-BUTTON|BUTTON)$/.test(e.tagName) && e.getClientRects().length)
      out.push({tag: e.tagName, type: e.type || '', id: e.id, name: e.name || '', label: e.getAttribute('label') || e.getAttribute('aria-label') || '',
                text: (e.innerText || e.value || e.placeholder || '').trim().slice(0, 50)});
    if (e.shadowRoot) walk(e.shadowRoot); });
  walk(document); return out; }"""


def dump(pg, tag):
    pg.screenshot(path=str(OUT / f"{tag}.png"), full_page=True)
    print(f"\n== {tag}  url={pg.url}")
    print(pg.locator("body").inner_text()[:800].replace("\n", " | "))
    for f in pg.evaluate(FIELDS)[:40]:
        if "preferences" not in f["text"]:
            print("  ", f)


with sync_playwright() as p:
    b = p.chromium.launch(channel="chrome", headless=False)
    pg = b.new_page(viewport={"width": 1280, "height": 1000})
    pg.goto(JOB, wait_until="domcontentloaded", timeout=60000)
    pg.wait_for_timeout(8000)
    pg.get_by_role("button", name="Apply", exact=True).first.click()
    pg.wait_for_timeout(8000)
    dump(pg, "s1_welcome")
    pg.locator("input:visible").first.fill(EMAIL)
    pg.wait_for_timeout(800)
    pg.get_by_role("button", name="Continue").first.click()
    pg.wait_for_timeout(10000)
    dump(pg, "s2_after_email")
    b.close()
