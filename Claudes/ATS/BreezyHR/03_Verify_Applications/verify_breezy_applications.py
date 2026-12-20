"""Complete Breezy HR applications that wait for email verification.

Some Breezy companies send "Complete your application for <job>": "One more step! ... use the following
code to verify your application: 1234  [Verify My Application]". Until the code is entered on that
page the application is not complete. This script finds those emails in Gmail (read-only IMAP, same
app-password file as shared/otp.py), opens each link, types the code and clicks Submit Responses.
Done links are remembered in BreezyHR/data/verified.jsonl (never verified twice).

Usage: python3 verify_breezy_applications.py [--days 14]
"""
from __future__ import annotations

import argparse
import datetime as dt
import email as em
import html
import imaplib
import json
import re
import sys
import time
from pathlib import Path

from playwright.sync_api import sync_playwright

ROOT = Path(__file__).resolve().parents[1]
ATS = ROOT.parent
sys.path.insert(0, str(ATS))
from shared.otp import _creds  # noqa: E402
from shared.human import pause, think, check_block, SiteBlocked  # noqa: E402  human-speed rule (AGENTS.md section 3)

DONE = ROOT / "data" / "verified.jsonl"


def log(*a):
    print(time.strftime("%H:%M:%S ") + " ".join(str(x) for x in a), flush=True)


def pending_emails(days: int) -> list[dict]:
    """[{subject, code, link, date}] from Breezy 'Complete your application' emails, newest first."""
    addr, pw = _creds()
    m = imaplib.IMAP4_SSL("imap.gmail.com")
    m.login(addr, pw)
    m.select('"[Gmail]/All Mail"', readonly=True)
    q = f'newer_than:{days}d from:breezy-mail.com subject:"Complete your application"'
    _, d = m.search(None, "X-GM-RAW", '"' + q.replace('"', '\\"') + '"')
    out = []
    for i in d[0].split()[::-1]:
        _, raw = m.fetch(i, "(BODY.PEEK[])")
        msg = em.message_from_bytes(raw[0][1])
        h = ""
        for part in msg.walk():
            if part.get_content_type() == "text/html":
                h = part.get_payload(decode=True).decode(part.get_content_charset() or "utf-8", "ignore")
                break
        h = re.sub(r"(?is)<(style|head|script)[^>]*>.*?</\1>", " ", h)
        text = re.sub(r"\s+", " ", html.unescape(re.sub(r"<[^>]+>", " ", h)))
        code = re.search(r"verify your application:?\s*(\d{4,8})\b", text, re.I)
        link = re.search(r'href="(https://[a-z0-9-]+\.breezy\.hr/q/[A-Za-z0-9]+)"', h)
        if code and link:
            out.append({"subject": re.sub(r"\s+", " ", msg["Subject"] or ""), "code": code.group(1),
                        "link": link.group(1), "date": msg["Date"]})
    m.logout()
    return out


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--days", type=int, default=14)
    a = ap.parse_args()
    done = set()
    if DONE.exists():
        done = {json.loads(l)["link"] for l in DONE.read_text(encoding="utf-8").splitlines() if l.strip()
                if json.loads(l).get("status") == "verified"}
    todo = [e for e in pending_emails(a.days) if e["link"] not in done]
    todo = list({e["link"]: e for e in todo}.values())          # one per link (resent emails)
    log(f"{len(todo)} Breezy application(s) waiting for verification")
    results = []
    with sync_playwright() as p:
        b = p.chromium.launch(channel="chrome", headless=True)
        pg = b.new_page()
        for n, e in enumerate(todo):
            if n:
                pause("between_jobs", log)                # human speed between submissions
            r = {"link": e["link"], "subject": e["subject"]}
            try:
                pg.goto(e["link"], wait_until="domcontentloaded", timeout=60000)
                pause("between_steps")
                check_block(pg.locator("body").inner_text()[:2000], "breezy.hr", log)
                box = pg.locator("input[type=text]:visible").first
                if not box.count():
                    body = pg.locator("body").inner_text()
                    r["status"] = "verified" if re.search(r"already|thank|received|submitted", body, re.I) else "no_code_box"
                    r["page"] = body[:150].replace("\n", " ")
                else:
                    think()
                    box.press_sequentially(e["code"], delay=110)
                    think()
                    pg.locator("button:visible").filter(has_text=re.compile(r"submit", re.I)).first.click()
                    pause("between_steps")
                    body = pg.locator("body").inner_text()
                    ok = re.search(r"thank|success|received|submitted|verified|complete", body, re.I) and \
                        not re.search(r"invalid|incorrect|wrong code", body, re.I)
                    r["status"] = "verified" if ok else "check"
                    r["page"] = body[:150].replace("\n", " ")
            except SiteBlocked as ex:
                r["status"] = "blocked"; r["error"] = str(ex)
                log("  stopping: Breezy blocked us"); results.append(r); break
            except Exception as ex:
                r["status"] = "failed"; r["error"] = str(ex).splitlines()[0][:150]
            r["at"] = dt.datetime.now().isoformat(timespec="seconds")
            log(f"  {r['status']:9} {e['subject'][27:95]} | {r.get('page', r.get('error', ''))[:80]}")
            results.append(r)
        b.close()
    with open(DONE, "a", encoding="utf-8") as f:
        for r in results:
            f.write(json.dumps(r, ensure_ascii=False) + "\n")
    log(f"DONE: {sum(r['status'] == 'verified' for r in results)} verified of {len(results)}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
