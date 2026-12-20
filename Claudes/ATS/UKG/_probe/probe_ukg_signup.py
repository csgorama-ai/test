"""UKG step 2 probe: Apply now -> Sign up with the shared ATS email + password (data/ats_credentials.json)
-> record the next screens (email verification? profile?). Creates the UKG sign-in account (approved by
the user); does NOT submit an application.  Usage: python3 probe_ukg_signup.py <job_url>"""
from __future__ import annotations

import json
import re
import sys
import time
from pathlib import Path

from playwright.sync_api import sync_playwright

ATS = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ATS))
from shared.dns_pin import UKG_HOSTS, chrome_dns_args  # noqa: E402
from shared.otp import find_code  # noqa: E402
from shared.human import pause, think, check_block, signin_allowed, site_blocked  # noqa: E402  human-speed rule

OUT = Path(__file__).resolve().parent / "out"
CREDS = json.loads((ATS / "data" / "ats_credentials.json").read_text(encoding="utf-8"))
EMAIL, PW = CREDS["user_id"], CREDS["password"]
JOB = sys.argv[1]


def dump(pg, tag):
    pg.screenshot(path=str(OUT / f"{tag}.png"), full_page=True)
    print(f"\n== {tag}  url={pg.url[:120]}")
    print(pg.locator("body").inner_text()[:900].replace("\n", " | "))
    print("  inputs:", pg.evaluate("() => [...document.querySelectorAll('input, select, textarea')].filter(e => e.getClientRects().length)"
                                   ".map(e => e.type + '|' + (e.name || e.id) + '|' + (e.placeholder || ''))"))


if site_blocked("ultipro.com") or not signin_allowed("ultipro.com", print):
    sys.exit("UKG still blocked / sign-in limit reached - not touching the site")

with sync_playwright() as p:
    b = p.chromium.launch(channel="chrome", headless=False, args=chrome_dns_args(UKG_HOSTS + ["signin-us.ultipro.com"]))
    pg = b.new_page(viewport={"width": 1280, "height": 1000})
    pg.goto(JOB, wait_until="domcontentloaded", timeout=60000)
    pause("between_pages")
    check_block(pg.locator("body").inner_text()[:2000], "ultipro.com", print)
    think(); pg.get_by_text(re.compile(r"^\s*apply now\s*$", re.I)).first.click()
    pause("between_pages")
    check_block(pg.locator("body").inner_text()[:2000], "ultipro.com", print)
    think(); pg.get_by_text(re.compile(r"^\s*sign up\s*$", re.I)).first.click()
    pause("between_steps")
    think(); pg.locator("input[name=email], input[type=email]").first.press_sequentially(EMAIL, delay=100)
    think(); pg.locator("input[type=password]").first.press_sequentially(PW, delay=110)
    pause("between_steps")
    dump(pg, "s1_signup_filled")
    t0 = time.time()
    pg.locator("button[type=submit]:visible, button:visible").filter(has_text=re.compile(r"^\s*continue\s*$", re.I)).first.click()
    pause("between_pages")
    dump(pg, "s2_after_continue")
    body = pg.locator("body").inner_text()
    check_block(body[:2000], "ultipro.com", print)
    if re.search(r"code|verify|verification", body, re.I):
        code = find_code(t0, sender=r"ukg|ultipro|no-?reply", timeout=180)
        print("code received:", bool(code))
        if code:
            think(); pg.locator("input:visible").first.press_sequentially(code, delay=110)
            pg.locator("button:visible").filter(has_text=re.compile(r"continue|verify|submit", re.I)).first.click()
            pg.wait_for_timeout(10000)
            dump(pg, "s3_after_code")
    pause("between_pages")
    if pg.locator("input[name=firstName]").count():        # 'Almost there' - finish the account in this session
        A = json.loads((ATS / "config" / "applicant.json").read_text(encoding="utf-8"))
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
        dump(pg, "s5_almost_there_filled")
        pg.locator("button:visible").filter(has_text=re.compile(r"^\s*create account\s*$", re.I)).first.click()
        pause("between_pages")
        check_block(pg.locator("body").inner_text()[:2000], "ultipro.com", print)
    dump(pg, "s6_landing")
    b.close()
