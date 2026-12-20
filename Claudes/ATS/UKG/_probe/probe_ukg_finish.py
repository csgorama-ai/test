"""UKG step 3: the sign-in account now exists (sign-up 2026-12-11 14:xx). Apply now -> Sign in -> the
'Almost there' page (first name, surname, phone, consent) -> Create account -> record the next screen.
Does NOT submit an application. One sign-in (counts toward the 4-per-hour limit).
Usage: python3 probe_ukg_finish.py <job_url>"""
from __future__ import annotations
import json
import re
import sys
from pathlib import Path
from playwright.sync_api import sync_playwright
ATS = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ATS))
from shared.dns_pin import UKG_HOSTS, chrome_dns_args  # noqa: E402
from shared.human import pause, think, check_block, signin_allowed, site_blocked  # noqa: E402
OUT = Path(__file__).resolve().parent / "out"
CREDS = json.loads((ATS / "data" / "ats_credentials.json").read_text(encoding="utf-8"))
A = json.loads((ATS / "config" / "applicant.json").read_text(encoding="utf-8"))
EMAIL, PW = CREDS["user_id"], CREDS["password"]
JOB = sys.argv[1]
PROFILE = ATS / "UKG" / "chrome_profile"      # keep the session for the apply script


def dump(pg, tag):
    pg.screenshot(path=str(OUT / f"{tag}.png"), full_page=True)
    print(f"\n== {tag}  url={pg.url[:120]}")
    print(pg.locator("body").inner_text()[:900].replace("\n", " | "))
    print("  inputs:", pg.evaluate("() => [...document.querySelectorAll('input, select, textarea')].filter(e => e.getClientRects().length)"
                                   ".map(e => e.type + '|' + (e.name || e.id) + '|' + (e.placeholder || ''))"))


if site_blocked("ultipro.com") or not signin_allowed("ultipro.com", print):
    sys.exit("UKG still blocked / sign-in limit reached - not touching the site")
with sync_playwright() as p:
    ctx = p.chromium.launch_persistent_context(str(PROFILE), channel="chrome", headless=False,
                                               viewport={"width": 1280, "height": 1000},
                                               args=chrome_dns_args(UKG_HOSTS + ["signin-us.ultipro.com"]))
    pg = ctx.pages[0] if ctx.pages else ctx.new_page()
    pg.goto(JOB, wait_until="domcontentloaded", timeout=60000)
    pause("between_pages")
    check_block(pg.locator("body").inner_text()[:2000], "ultipro.com", print)
    think(); pg.get_by_text(re.compile(r"^\s*apply now\s*$", re.I)).first.click()
    pause("between_pages")
    check_block(pg.locator("body").inner_text()[:2000], "ultipro.com", print)
    dump(pg, "f1_after_apply")
    if pg.locator("input[type=password]").count() or pg.locator("input[type=email], input[name=email]").count():
        e = pg.locator("input[name=email], input[type=email], input[name=username]").first
        if e.count() and not e.input_value():
            think(); e.press_sequentially(EMAIL, delay=100)
        if not pg.locator("input[type=password]:visible").count():
            pg.locator("button:visible").filter(has_text=re.compile(r"^\s*continue\s*$", re.I)).first.click()
            pause("between_steps")
        think(); pg.locator("input[type=password]").first.press_sequentially(PW, delay=110)
        pause("between_steps")
        pg.locator("button[type=submit]:visible, button:visible").filter(has_text=re.compile(r"^\s*(continue|sign in|log in)\s*$", re.I)).first.click()
        pause("between_pages")
        check_block(pg.locator("body").inner_text()[:2000], "ultipro.com", print)
    dump(pg, "f2_after_signin")
    if pg.locator("input[name=firstName]").count():
        for sel, val in (("input[name=firstName]", A["first_name"]), ("input[name=lastName]", A["last_name"]),
                         ("input[name=phoneNumber]", "+91" + "".join(c for c in A["phone"] if c.isdigit())[-10:])):
            loc = pg.locator(sel).first
            if not loc.input_value():
                think(); loc.press_sequentially(val, delay=100)
        box = pg.locator("input[type=checkbox]").first
        if box.count() and not box.is_checked():
            think()
            try:
                box.check(force=True)
            except Exception:
                pg.get_by_text(re.compile(r"By ticking this box", re.I)).first.click()
        pause("between_steps")
        dump(pg, "f3_almost_there_filled")
        pg.locator("button:visible").filter(has_text=re.compile(r"^\s*create account\s*$", re.I)).first.click()
        pause("between_pages")
        check_block(pg.locator("body").inner_text()[:2000], "ultipro.com", print)
    dump(pg, "f4_after_create")
    ctx.close()
