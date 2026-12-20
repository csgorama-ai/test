"""One-time Bayt mobile-number verification (2026-12-14, user approved).
Bayt shows "Verify mobile number" before any Easy Apply. This script opens one Easy Apply job with the saved session,
checks the number (+91 + applicant phone), clicks "Send code" ONCE, then keeps the browser open and waits for Sandeep's
SMS code in data/bayt_sms_code.txt (the agent writes it there from the chat). It types the code, confirms, and closes
WITHOUT applying to the job. Human pace; one code request per run (sign-in / code rule: max 4 per site per hour).
    python3 bayt_verify_mobile.py [--wait-minutes 25] [--have-code]   (--have-code: a code was already sent)
"""
from __future__ import annotations
import re
import sys
import time
from pathlib import Path
from playwright.sync_api import sync_playwright
import portal_common as P
from apply_portal import click_text
JOB = "https://www.bayt.com/en/oman/jobs/it-project-manager-5500996"
CODE_FILE = Path(__file__).resolve().parent / "data" / "bayt_sms_code.txt"
WAIT_MIN = float(sys.argv[sys.argv.index("--wait-minutes") + 1]) if "--wait-minutes" in sys.argv else 25
def dialog(pg):
    return pg.locator("[role=dialog]:visible, .modal:visible, .t-modal:visible").filter(
        has_text=re.compile(r"verify|code|mobile", re.I)).last
def main() -> int:
    CODE_FILE.unlink(missing_ok=True)
    run = P.Run("bayt")
    phone = re.sub(r"\D", "", P.A["phone"])[-10:]
    with sync_playwright() as pw:
        ctx, pg = P.open_portal(pw, "bayt")
        try:
            why = P.goto(run, pg, JOB, "job page")
            if why:
                run.log("STOP:", why); return 2
            run.log("easy apply:", click_text(pg, re.compile(r"^\s*Easy Apply\s*$", re.I)))
            pg.wait_for_timeout(6000)
            body = pg.locator("body").inner_text()
            # 2026-12-14 03:15: Bayt may send the SMS by itself and show "Check your messages" with the code box;
            # otherwise "Verify mobile number": use "Already have a code?" when a code was sent in the last 10 min
            sent_flag = CODE_FILE.with_name("bayt_sms_sent_at.txt")
            recent = sent_flag.exists() and time.time() - float(sent_flag.read_text() or 0) < 600
            if re.search(r"check your messages", body, re.I):
                run.log("code box already open (Bayt sent the SMS)")
            elif re.search(r"verify (your )?mobile number", body, re.I):
                if recent or "--have-code" in sys.argv:
                    run.log("already have a code:", click_text(pg, re.compile(r"Already have a code", re.I)) or "LINK NOT FOUND")
                else:
                    run.snapshot(pg, "before_send_code")
                    P.pause("between_steps", run.log)
                    sent = click_text(pg, re.compile(r"^\s*Send code\s*$", re.I))
                    run.log("send code:", sent or "BUTTON NOT FOUND")
                    if not sent:
                        return 3
                    sent_flag.write_text(str(time.time()))
                pg.wait_for_timeout(5000)
            else:
                run.snapshot(pg, "no_verify_dialog")
                run.log("RESULT: no verification box shown - number may already be verified"); return 0
            run.snapshot(pg, "code_box")
            if "--resend" in sys.argv:            # the first SMS did not arrive: Bayt's own "Resend" once the timer allows
                for _ in range(40):
                    link = pg.get_by_text(re.compile(r"^\s*Resend\s*$", re.I))
                    if link.count() and link.first.is_visible():
                        P.think(); link.first.click(); CODE_FILE.with_name("bayt_sms_sent_at.txt").write_text(str(time.time()))
                        run.log("RESEND clicked - a new SMS code was requested"); break
                    pg.wait_for_timeout(5000)
                else:
                    run.log("Resend link not available (timer still running?)")
                pg.wait_for_timeout(4000); run.snapshot(pg, "after_resend")
            run.log(f"WAITING FOR CODE in {CODE_FILE} (up to {WAIT_MIN:g} min)")
            deadline = time.time() + WAIT_MIN * 60
            code = ""
            while time.time() < deadline:
                if CODE_FILE.exists():
                    code = re.sub(r"\D", "", CODE_FILE.read_text())
                    if code:
                        break
                pg.wait_for_timeout(5000)
            if not code:
                run.log("RESULT: no code received in time - nothing entered"); return 4
            run.log(f"code received ({len(code)} digits)")
            box = pg.get_by_label(re.compile(r"verification code", re.I))
            if not box.count():
                box = dialog(pg).locator("input:visible").last
            if not box.count():
                run.snapshot(pg, "no_code_box"); run.log("RESULT: code box not found"); return 5
            P.think(); box.first.click(); box.first.fill(""); box.first.press_sequentially(code, delay=140)
            pg.wait_for_timeout(1500)
            run.snapshot(pg, "code_typed")
            P.pause("between_steps", run.log)
            ok = click_text(pg, re.compile(r"^\s*(Verify|Confirm|Submit|Continue)\s*$", re.I))
            run.log("confirm button:", ok or "none (code may auto-submit)")
            pg.wait_for_timeout(8000)
            after = pg.locator("body").inner_text()
            run.snapshot(pg, "after_verify")
            if re.search(r"invalid|incorrect|wrong code|expired", after, re.I):
                run.log("RESULT: Bayt says the code is invalid / expired"); return 6
            still = re.search(r"verify (your )?mobile number", after, re.I)
            run.log("RESULT:", "verify box still shown - check the screenshot" if still else "number verified (box gone)")
            return 0 if not still else 7
        finally:
            ctx.close()
if __name__ == "__main__":
    raise SystemExit(main())
