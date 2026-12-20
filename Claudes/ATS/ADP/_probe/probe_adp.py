"""Probe an ADP (myjobs.adp.com) job: Apply -> sign-in / create-account screens. Dumps visible fields +
screenshots + body text at each step. Read-only: it never submits a password, an account or an application.
Usage: python3 probe_adp.py <job_url>"""
from __future__ import annotations

import json
import sys
from pathlib import Path

from playwright.sync_api import sync_playwright

OUT = Path(__file__).resolve().parent / "out"
OUT.mkdir(exist_ok=True)
JOB = sys.argv[1]

DUMP_JS = """() => [...document.querySelectorAll('input,select,textarea,button,a')]
 .filter(e => e.offsetParent !== null)
 .map(e => ({tag: e.tagName, type: e.type || '', id: e.id, name: e.name || '',
   aria: e.getAttribute('aria-label') || '', auto: e.getAttribute('data-automation-id') || e.getAttribute('data-test-id') || '',
   text: (e.innerText || e.value || e.placeholder || '').trim().slice(0, 60), href: (e.href || '').slice(0, 120)}))
 .filter(f => f.tag !== 'A' || /apply|sign|create|account|register|log ?in|continue|next/i.test(f.text + f.aria))"""


def dump(pg, tag):
    pg.screenshot(path=str(OUT / f"{tag}.png"), full_page=True)
    fields = pg.evaluate(DUMP_JS)
    (OUT / f"{tag}.json").write_text(json.dumps(fields, indent=1), encoding="utf-8")
    print(f"\n== {tag}  url={pg.url}")
    print(pg.locator("body").inner_text()[:700].replace("\n", " | "))
    for f in fields[:45]:
        print("  ", f)


with sync_playwright() as p:
    b = p.chromium.launch(channel="chrome", headless=False)
    ctx = b.new_context(viewport={"width": 1280, "height": 1000})
    pg = ctx.new_page()
    pg.goto(JOB, wait_until="domcontentloaded", timeout=60000)
    pg.wait_for_timeout(8000)
    dump(pg, "1_job")
    # ADP renders Apply as an <sdf-button> web component: match by role or exact text, any element
    btn = pg.get_by_role("button", name="Apply", exact=True)
    if not btn.count():
        btn = pg.get_by_text("Apply", exact=True)
    print("apply candidates:", btn.count(), [btn.nth(i).evaluate("e => e.tagName") for i in range(min(btn.count(), 4))])
    btn = btn.first
    if btn.count():
        n_before = len(ctx.pages)
        btn.click()
        pg.wait_for_timeout(4000)
        if len(ctx.pages) > n_before:          # Apply opened a new tab
            pg = ctx.pages[-1]
        pg.wait_for_timeout(9000)
        dump(pg, "2_after_apply")
        # follow a 'create account' / 'sign up' link if shown (look only, no data entered)
        reg = pg.locator("a:visible, button:visible").filter(has_text=__import__("re").compile(
            r"create (an )?account|sign up|register|new user", __import__("re").I)).first
        if reg.count():
            reg.click()
            pg.wait_for_timeout(8000)
            dump(pg, "3_create_account")
    b.close()
