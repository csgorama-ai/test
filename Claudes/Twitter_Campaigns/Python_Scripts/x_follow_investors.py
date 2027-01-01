#!/usr/bin/env python3
"""Follow the investors found on X (user 2026-12-31) - @bangles65, human pace, like the special like run.

Who: Database/x_investors.db, accounts DeepSeek rated investor 'yes' or 'maybe', best first (yes before maybe,
high confidence first, then the accounts seen in more searches). Each account is followed at most once
(column followed_at); a new run continues where the last one stopped.

Per account: open the profile (6-15 s), a short look (3-6 s), click its own Follow button (aria-label
"Follow @<handle>"), check it turned into "Following", then ~2 min pause (100-140 s, the screen still).
Every 30 min Firefox is closed for a 10-min break. ANY X warning stops the run at once; two follows in a row that
are not confirmed also stop it (X may be limiting follows). Telegram: start, every hour, end.

    python3 x_follow_investors.py [--max N] [--until HH:MM] [--only-yes]
"""
from __future__ import annotations

import datetime as dt
import os
import random
import sqlite3
import subprocess
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import like_founders as lf
import x_poster

DB = os.path.join(lf.ROOT_DIR, "Database", "x_investors.db")
PROFILE = os.path.join(lf.ROOT_DIR, "firefox_profile")
LOG = os.path.join(lf.LOGS_DIR, f"x_follow_investors_{time.strftime('%Y%m%d_%H%M')}.log")
SESSION_S, BREAK_S = 30 * 60, 10 * 60
MAX = int(sys.argv[sys.argv.index("--max") + 1]) if "--max" in sys.argv else 10 ** 6
UNTIL = sys.argv[sys.argv.index("--until") + 1] if "--until" in sys.argv else ""
ONLY_YES = "--only-yes" in sys.argv

FOLLOW_JS = r"""
const want = arguments[0].toLowerCase();
const bs = [...document.querySelectorAll('button, [role=button]')].filter(b => b.offsetWidth || b.offsetHeight);
const lab = b => (b.getAttribute('aria-label') || '').trim().toLowerCase();
const f = bs.find(b => lab(b) === 'follow @' + want || lab(b) === 'follow back @' + want);
const already = bs.some(b => lab(b) === 'following @' + want || lab(b) === 'unfollow @' + want
                         || lab(b) === 'pending @' + want || lab(b) === 'cancel follow request to @' + want);
const missing = /this account doesn.t exist|account suspended|these posts are protected/i.test(document.body.innerText.slice(0, 3000));
return {btn: f || null, already: already, missing: missing};"""


def log(*a):
    line = time.strftime("%H:%M:%S ") + " ".join(str(x) for x in a)
    print(line, flush=True)
    with open(LOG, "a", encoding="utf-8") as f:
        f.write(line + "\n")


def db():
    c = sqlite3.connect(DB)
    cols = {r[1] for r in c.execute("pragma table_info(accounts)")}
    for col in ("followed_at", "follow_result"):
        if col not in cols:
            c.execute(f"alter table accounts add column {col} text")
    c.commit()
    return c


def todo(con):
    kinds = "('yes')" if ONLY_YES else "('yes','maybe')"
    return con.execute(f"select handle, name, is_investor, confidence from accounts where is_investor in {kinds} "
                       "and followed_at is null order by case is_investor when 'yes' then 0 else 1 end, "
                       "case confidence when 'high' then 0 when 'medium' then 1 else 2 end, seen desc, handle").fetchall()


def close_browser(d):
    try:
        d.quit()
    except Exception:  # noqa: BLE001
        pass
    x_poster._driver = None
    time.sleep(2)
    subprocess.run(["pkill", "-f", "--", f"-profile {PROFILE}"], capture_output=True)
    subprocess.run(["pkill", "-f", "geckodriver.*--marionette-port 2830"], capture_output=True)


def open_browser():
    d = x_poster.get_driver()
    if d is None:
        return None
    try:
        d.switch_to.window(d.window_handles[-1])
    except Exception:  # noqa: BLE001
        pass
    lf.goto(d, "https://x.com/home")
    me = lf.logged_in_handle(d)
    if me.lower() != lf.ACCOUNT:
        log(f"[STOP] logged-in account is {me or 'none'}, expected @{lf.ACCOUNT}")
        return None
    return d


def follow_one(d, handle) -> str:
    """FOLLOWED / ALREADY / GONE / NO_BUTTON / UNCONFIRMED / 'WARNING: ...'"""
    from selenium.webdriver.common.action_chains import ActionChains
    lf.goto(d, f"https://x.com/{handle}")
    w = lf.blocked(d)
    if w:
        return "WARNING: " + w
    lf.pause(3, 6)                                          # a short look at the profile
    r = d.execute_script(FOLLOW_JS, handle) or {}
    if r.get("missing"):
        return "GONE"
    if r.get("already"):
        return "ALREADY"
    if not r.get("btn"):
        return "NO_BUTTON"
    d.execute_script("arguments[0].scrollIntoView({block: 'center'});", r["btn"])
    lf.pause(0.8, 1.6)
    try:
        ActionChains(d).move_to_element(r["btn"]).pause(random.uniform(0.6, 1.8)).click().perform()
    except Exception:  # noqa: BLE001
        r["btn"].click()
    for _ in range(3):
        lf.pause(2, 3)
        w = lf.blocked(d)
        if w:
            return "WARNING: " + w
        if (d.execute_script(FOLLOW_JS, handle) or {}).get("already"):
            return "FOLLOWED"
    return "UNCONFIRMED"


def main() -> int:
    con = db()
    rows = todo(con)[:MAX]
    end_ts = None
    if UNTIL:
        h, m = map(int, UNTIL.split(":"))
        e = dt.datetime.now().replace(hour=h, minute=m, second=0, microsecond=0)
        end_ts = (e if e > dt.datetime.now() else e + dt.timedelta(days=1)).timestamp()
    t0 = time.time()
    lf.telegram("X follow run started (@bangles65)",
                f"Following {len(rows)} investor account(s) found on X (yes first, then maybe), ~2 min apart, "
                f"10-min break every 30 min. Any X warning stops it.{(' Ends by ' + UNTIL + '.') if UNTIL else ''}")
    d = open_browser()
    if d is None:
        lf.telegram("X follow run NOT started", "The @bangles65 Firefox did not open or is not signed in."); return 1
    counts = {"FOLLOWED": 0, "ALREADY": 0, "GONE": 0, "NO_BUTTON": 0, "UNCONFIRMED": 0}
    unconf_row, stop, last_report, session_start = 0, "", time.time(), time.time()
    try:
        for i, (handle, _name, inv, conf) in enumerate(rows, start=1):
            if end_ts and time.time() > end_ts - 180:
                stop = f"time window ends {UNTIL}"; break
            if time.time() - session_start >= SESSION_S:
                log(f"--- 30 min session over: Firefox closed for a {BREAK_S // 60}-min break")
                close_browser(d); time.sleep(BREAK_S)
                d = open_browser()
                if d is None:
                    stop = "Firefox did not reopen after the break"; break
                session_start = time.time()
            log(f"[{i}/{len(rows)}] @{handle} ({inv}, {conf})")
            try:
                res = follow_one(d, handle)
            except Exception as e:  # noqa: BLE001
                log(f"   error: {str(e).splitlines()[0][:100]} - reopening Firefox")
                close_browser(d); lf.pause(20, 40); d = open_browser(); session_start = time.time()
                if d is None:
                    stop = "Firefox could not be reopened"; break
                continue
            if res.startswith("WARNING"):
                stop = res; log(f"[STOP] {res}"); break
            counts[res] = counts.get(res, 0) + 1
            if res != "UNCONFIRMED":
                con.execute("update accounts set followed_at=?, follow_result=? where handle=?",
                            (dt.datetime.now().isoformat(timespec="seconds"), res, handle))
                con.commit()
            log(f"   {res}")
            if res == "UNCONFIRMED":
                unconf_row += 1
                if unconf_row >= 2:
                    stop = "two follows in a row not confirmed (X may be limiting follows)"; log(f"[STOP] {stop}"); break
            else:
                unconf_row = 0
            if time.time() - last_report >= 3600:
                lf.telegram("X follow run - progress", f"{counts['FOLLOWED']} followed so far ({i} of {len(rows)} done).")
                last_report = time.time()
            if res in ("FOLLOWED", "UNCONFIRMED"):
                lf.pause(100, 140)                          # ~2 min between follows, the screen still
            else:
                lf.pause(15, 30)                            # nothing clicked - a shorter pause
    finally:
        try:
            close_browser(d)
        except Exception:  # noqa: BLE001
            pass
        left = len(todo(con))
        summary = (f"@bangles65: {counts['FOLLOWED']} followed, {counts['ALREADY']} already followed, "
                   f"{counts['GONE']} gone / protected, {counts['NO_BUTTON']} without a Follow button, "
                   f"{counts['UNCONFIRMED']} not confirmed. {left} left. {(time.time() - t0) / 60:.0f} min.")
        lf.telegram("X follow run STOPPED" if stop and not stop.startswith("time window") else "X follow run - done",
                    summary + (f"\nReason: {stop}" if stop else ""))
        log("DONE: " + summary + (f" STOP: {stop}" if stop else ""))
    return 0


if __name__ == "__main__":
    sys.exit(main())
