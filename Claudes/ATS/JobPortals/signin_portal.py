"""Sign in to a job portal once (saved in its own Chrome profile, reused by the apply runs).
Human speed: one sign-in attempt per call, at most 4 per portal per hour (shared/human.signin_allowed),
key-by-key typing. A captcha / bot check is never solved: the portal is reported and left.
Usage: python3 signin_portal.py <key> [<key> ...]
Result per portal (JobPortals/data/signin_status.json): signed_in | already_signed_in | no_account |
  wrong_password | needs_code | captcha | blocked | form_not_found | unknown
"""
from __future__ import annotations
import json
import random
import re
import sys
import time
from playwright.sync_api import sync_playwright
import portal_common as P

STATUS = P.ROOT / "data" / "signin_status.json"
NO_ACCOUNT_RE = re.compile(r"no account|not registered|isn.t registered|doesn.t exist|does not exist|"
                           r"couldn.t find (an|your) account|create (an|your) account|email (is )?not found", re.I)
WRONG_PW_RE = re.compile(r"(incorrect|invalid|wrong) (email or )?password|password (is )?(incorrect|invalid)|"
                         r"invalid (credentials|login)|(email|username) or password", re.I)
CODE_RE = re.compile(r"verification code|one.time (password|code)|enter (the )?code|\bOTP\b|check your (email|inbox)", re.I)


def typed(loc, text: str):
    """Key by key (60-140 ms per key), after a short think pause."""
    P.think()
    loc.click()
    loc.fill("")
    loc.press_sequentially(text, delay=random.uniform(60, 140))


def visible(pg, sels: list[str]):
    for s in sels:
        loc = pg.locator(s)
        for i in range(min(loc.count(), 6)):
            try:
                if loc.nth(i).is_visible():
                    return loc.nth(i)
            except Exception:
                pass
    return None


EMAIL_SELS = ["input[type=email]", "input[name*=email i]", "input[id*=email i]", "input[autocomplete=username]",
              "input[name*=user i]", "input[id*=user i]", "input[placeholder*=mail i]"]
PW_SELS = ["input[type=password]"]
SUBMIT_RE = re.compile(r"^\s*(sign ?in|log ?in|login|continue|next|submit|anmelden|weiter)\b", re.I)


def click_submit(pg) -> bool:
    for b in pg.locator("button:visible, input[type=submit]:visible, [role=button]:visible").all()[:40]:
        try:
            t = (b.inner_text() or b.get_attribute("value") or "").strip()
            if SUBMIT_RE.search(t) and b.is_enabled():
                P.think()
                b.click(timeout=8000)
                return True
        except Exception:
            pass
    return False


def logged_in(pg) -> bool:
    """Signed-in pages show a profile / logout / dashboard control and no 'Log in' link."""
    try:
        body = pg.locator("body").inner_text(timeout=5000)[:6000]
    except Exception:
        return False
    url = pg.url.lower()
    if re.search(r"/(dashboard|myprofile|my-profile|profile|account|home)(/|$|\?)", url) and "login" not in url:
        return True
    return bool(re.search(r"\b(log ?out|sign ?out|my profile|my applications|my jobs)\b", body, re.I)) and \
        not re.search(r"\b(log ?in|sign ?in)\b", body[:400], re.I)


def signin(pw, key: str, ctx=None, pg=None) -> str:
    """ctx/pg given: sign in inside that open session and leave it open (portals whose sign-in is lost
    when the browser closes, e.g. Bayt)."""
    own = ctx is None
    run = P.Run(key)
    p = run.p
    if p.get("excluded"):
        return "excluded"
    site = P.site_of(p)
    if P.site_blocked(site):
        return "blocked"
    if own:
        ctx, pg = P.open_portal(pw, key)
    try:
        why = P.goto(run, pg, p["login"], "sign-in page")
        run.snapshot(pg, "login_page")
        if why:
            run.log("STOP:", why)
            return "captcha" if "captcha" in why or "bot" in why else "blocked"
        if logged_in(pg) or "login" not in pg.url.lower() and "signin" not in pg.url.lower():
            if logged_in(pg):
                run.log("already signed in (saved session)")
                return "already_signed_in"
        email_box = visible(pg, EMAIL_SELS)
        if not email_box:
            run.log("no email field on the sign-in page")
            return "form_not_found"
        if not P.signin_allowed(site, run.log):
            return "blocked"
        email, password = P.credentials(p)
        if not password:
            run.log("no password configured")
            return "unknown"
        typed(email_box, email)
        pw_box = visible(pg, PW_SELS)
        if not pw_box:                       # two-step form: email first, then the password page
            click_submit(pg) or email_box.press("Enter")
            pg.wait_for_timeout(random.uniform(4000, 7000))
            run.snapshot(pg, "after_email")
            why = P.bot_check(pg)
            if why:
                run.log("STOP:", why)
                return "captcha"
            pw_box = visible(pg, PW_SELS)
        if not pw_box:
            body = pg.locator("body").inner_text(timeout=5000)[:3000]
            if NO_ACCOUNT_RE.search(body):
                return "no_account"
            if CODE_RE.search(body):
                return "needs_code"
            return "form_not_found"
        typed(pw_box, password)
        click_submit(pg) or pw_box.press("Enter")
        pg.wait_for_timeout(random.uniform(7000, 10000))
        run.snapshot(pg, "after_signin")
        why = P.bot_check(pg)
        if why:
            run.log("STOP:", why)
            return "captcha"
        if logged_in(pg):
            return "signed_in"
        body = pg.locator("body").inner_text(timeout=5000)[:4000]
        if WRONG_PW_RE.search(body):
            return "wrong_password"
        if NO_ACCOUNT_RE.search(body):
            return "no_account"
        if CODE_RE.search(body):
            return "needs_code"
        return "unknown"
    except Exception as e:
        run.log("ERROR:", str(e).splitlines()[0][:150])
        return "unknown"
    finally:
        run.log("log folder:", run.dir)
        if own:
            try:
                ctx.close()
            except Exception:
                pass


def main() -> int:
    STATUS.parent.mkdir(exist_ok=True)
    st = json.loads(STATUS.read_text(encoding="utf-8")) if STATUS.exists() else {}
    with sync_playwright() as pw:
        for n, key in enumerate(sys.argv[1:]):
            if n:
                time.sleep(random.uniform(20, 40))
            res = signin(pw, key)
            st[key] = {"status": res, "at": time.strftime("%Y-%m-%d %H:%M")}
            STATUS.write_text(json.dumps(st, indent=1), encoding="utf-8")
            print(f"RESULT {key}: {res}", flush=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
