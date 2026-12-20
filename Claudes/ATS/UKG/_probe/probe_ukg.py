"""Probe a UKG (recruiting.ultipro.com) job: Apply -> sign-in / create-account screens.
Dumps visible fields, buttons and text at each step + screenshots. Read-only: types the email only
(to see whether UKG asks for a password, a code or a new account); never submits a password,
an account or an application.
Usage: python3 probe_ukg.py <job_url>"""
from __future__ import annotations

import json
import re
import sys
from pathlib import Path

import subprocess

from playwright.sync_api import sync_playwright

ATS = Path(__file__).resolve().parents[2]
OUT = Path(__file__).resolve().parent / "out"
OUT.mkdir(exist_ok=True)
EMAIL = json.loads((ATS / "data" / "ats_credentials.json").read_text(encoding="utf-8"))["user_id"]
JOB = sys.argv[1]

DUMP_JS = """() => [...document.querySelectorAll('input,select,textarea,button,a')]
 .filter(e => e.getClientRects().length)
 .map(e => ({tag: e.tagName, type: e.type || '', id: e.id, name: e.name || '',
   aria: e.getAttribute('aria-label') || '', auto: e.getAttribute('data-automation') || '',
   text: (e.tagName === 'INPUT' ? (e.placeholder || '') : (e.innerText || '')).trim().slice(0, 60)}))
 .filter(f => f.tag !== 'A' || /apply|sign|create|account|register|log ?in|continue|next|forgot/i.test(f.text + f.aria))"""


def dump(pg, tag):
    pg.screenshot(path=str(OUT / f"{tag}.png"), full_page=True)
    fields = pg.evaluate(DUMP_JS)
    (OUT / f"{tag}.json").write_text(json.dumps(fields, indent=1), encoding="utf-8")
    print(f"\n== {tag}  url={pg.url}")
    print(pg.locator("body").inner_text()[:900].replace("\n", " | "))
    for f in fields[:45]:
        print("  ", f)


def resolver_rules() -> list[str]:
    """The home router's DNS does not resolve recruiting.ultipro.com (2026-12-09): look it up via 1.1.1.1
    and map it in Chrome."""
    out = []
    for host in ("recruiting.ultipro.com", "recruiting2.ultipro.com"):
        try:
            ip = subprocess.run(["dig", "+short", host, "@1.1.1.1"], capture_output=True, text=True, timeout=15).stdout.split()
            ip = [x for x in ip if re.fullmatch(r"\d+\.\d+\.\d+\.\d+", x)]
            if ip:
                out.append(f"MAP {host} {ip[-1]}")
        except Exception:
            pass
    return [f"--host-resolver-rules={', '.join(out)}"] if out else []


with sync_playwright() as p:
    b = p.chromium.launch(channel="chrome", headless=False, args=resolver_rules())
    ctx = b.new_context(viewport={"width": 1280, "height": 1000})
    pg = ctx.new_page()
    pg.goto(JOB, wait_until="domcontentloaded", timeout=60000)
    pg.wait_for_timeout(8000)
    dump(pg, "1_job")
    btn = pg.get_by_text(re.compile(r"^\s*apply now\s*$", re.I)).first
    print("apply el:", btn.evaluate("e => e.tagName + '|' + e.className + '|' + (e.closest('a,button') ? e.closest('a,button').outerHTML.slice(0,200) : '')") if btn.count() else None)
    if btn.count():
        n = len(ctx.pages)
        btn.click()
        pg.wait_for_timeout(9000)
        if len(ctx.pages) > n:
            pg = ctx.pages[-1]; pg.wait_for_timeout(5000)
        dump(pg, "2_after_apply")
        em = pg.locator("input[type=email]:visible, input[name*=mail i]:visible, input[id*=mail i]:visible, "
                        "input[autocomplete=username]:visible").first
        if em.count():
            em.fill(EMAIL)
            nxt = pg.locator("button:visible").filter(has_text=re.compile(r"^\s*(next|continue|sign in|log in)\s*$", re.I)).first
            if nxt.count():
                nxt.click()
                pg.wait_for_timeout(9000)
                dump(pg, "3_after_email")
        reg = pg.locator("a:visible, button:visible").filter(has_text=re.compile(
            r"create (an )?account|sign up|register|new user|don.t have an account", re.I)).first
        if reg.count():
            reg.click()
            pg.wait_for_timeout(8000)
            dump(pg, "4_create_account")
    b.close()
