#!/usr/bin/env python3
"""Unfollow every account BELOW a marker in @bangles65's Following list (user 2026-12-31).

X lists the accounts you follow newest first. The investor accounts were followed recently and sit at the top;
the old follows (politics, news, YouTube ...) sit below @AAPKarnataka. So: scroll x.com/bangles65/following until
the marker row appears, keep the marker and everything above it, and unfollow every row below it, straight from the
list (no profile is opened, nothing is checked against the investor list - the user's choice; re-follow if needed).

Per account: 0.6-1.8 s before each click, click its "Following" button, click "Unfollow" in the confirmation,
check the row shows "Follow", then 25-45 s before the next one (--gap-min/--gap-max). Scrolling 3-6 s per screen. A 3-min still pause
after every 15 unfollows (--batch). ANY X warning (rate limit, try again later, locked ...) stops the run at once; two
unfollows in a row that do not confirm also stop it. Telegram: start, end. Daily: launchd com.sandeep.twitter.bangles.unfollow.daily1600.
Resume-safe: rows below the marker that already show "Follow" are skipped. Done ones go to Database/x_following.db.

    python3 x_unfollow_below_marker.py [--max N] [--until HH:MM] [--marker HANDLE] [--find-only] [--batch N] [--gap-min S] [--gap-max S]
"""
from __future__ import annotations

import datetime as dt
import os
import random
import re
import sqlite3
import subprocess
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import like_founders as lf
import x_poster


def _arg(name, default):
    return sys.argv[sys.argv.index(name) + 1] if name in sys.argv else default


MAX = int(_arg("--max", 10 ** 6))
MARKER = _arg("--marker", "AAPKarnataka").lstrip("@").lower()
FIND_ONLY = "--find-only" in sys.argv
DB = os.path.join(lf.ROOT_DIR, "Database", "x_following.db")
KEEP_FILE = os.path.join(lf.ROOT_DIR, "Database", "x_unfollow_keep.txt")
PROFILE = os.path.join(lf.ROOT_DIR, "firefox_profile")
LOG = os.path.join(lf.LOGS_DIR, f"x_unfollow_below_marker_{time.strftime('%Y%m%d_%H%M')}.log")
# 31 Dec: 33 unfollows at 8-15 s, then X stopped confirming. Daily runs are slower and capped (--max).
BATCH, BATCH_PAUSE = int(_arg("--batch", 15)), 3 * 60
GAP = (float(_arg("--gap-min", 25)), float(_arg("--gap-max", 45)))
UNTIL = _arg("--until", "")

# rows of the Following list, top to bottom: handle + state of its button
ROWS_JS = r"""
const col = document.querySelector('[data-testid=primaryColumn]') || document.querySelector('main') || document;
const out = [];
for (const b of col.querySelectorAll('button, [role=button]')) {
  const l = (b.getAttribute('aria-label') || '').trim();
  const m = l.match(/^(following|unfollow|follow back|follow|pending|cancel follow request to) @(\w+)$/i);
  if (!m) continue;
  const k = m[1].toLowerCase();
  out.push({handle: m[2].toLowerCase(), followed: k === 'following' || k === 'unfollow',
            top: b.getBoundingClientRect().top});
}
return out;"""

BTN_JS = r"""
const want = arguments[0].toLowerCase();
const col = document.querySelector('[data-testid=primaryColumn]') || document.querySelector('main') || document;
return [...col.querySelectorAll('button, [role=button]')].find(b => {
  const l = (b.getAttribute('aria-label') || '').trim().toLowerCase();
  return l === 'following @' + want || l === 'unfollow @' + want; }) || null;"""

STATE_JS = r"""
const want = arguments[0].toLowerCase();
const col = document.querySelector('[data-testid=primaryColumn]') || document.querySelector('main') || document;
const ls = [...col.querySelectorAll('button, [role=button]')].map(b => (b.getAttribute('aria-label') || '').trim().toLowerCase());
if (ls.includes('follow @' + want) || ls.includes('follow back @' + want)) return 'off';
if (ls.includes('following @' + want) || ls.includes('unfollow @' + want)) return 'on';
return 'gone';"""

CONFIRM_JS = r"""
const bs = [...document.querySelectorAll('button, [role=button]')].filter(b => b.offsetWidth || b.offsetHeight);
return bs.find(b => (b.innerText || '').trim().toLowerCase() === 'unfollow'
                    && !/@/.test(b.getAttribute('aria-label') || '')) || null;"""

TOAST_JS = r"""
return [...document.querySelectorAll('[role=alert], [role=status], [data-testid=toast], [role=dialog], [role=alertdialog]')]
  .map(e => e.innerText || '').join(' ').slice(0, 3000);"""


def log(*a):
    line = time.strftime("%H:%M:%S ") + " ".join(str(x) for x in a)
    print(line, flush=True)
    os.makedirs(os.path.dirname(LOG), exist_ok=True)
    with open(LOG, "a", encoding="utf-8") as f:
        f.write(line + "\n")


def warning(d) -> str:
    w = lf.blocked(d)
    if w:
        return w
    try:
        m = lf.BLOCK_RE.search(d.execute_script(TOAST_JS) or "")
        return m.group(0) if m else ""
    except Exception:  # noqa: BLE001
        return ""


def db():
    c = sqlite3.connect(DB)
    c.execute("""create table if not exists following (
        handle text primary key, name text, bio text, priority integer, scanned_at text,
        unfollowed_at text, result text)""")
    c.commit()
    return c


def keep_set() -> set[str]:
    keep = {lf.ACCOUNT, MARKER}
    if os.path.isfile(KEEP_FILE):
        for line in open(KEEP_FILE, encoding="utf-8"):
            line = line.split("#")[0].strip().lstrip("@").lower()
            if line:
                keep.add(line)
    return keep


def close_browser(d):
    try:
        d.quit()
    except Exception:  # noqa: BLE001
        pass
    x_poster._driver = None
    time.sleep(2)
    subprocess.run(["pkill", "-f", "--", f"-profile {PROFILE}"], capture_output=True)
    subprocess.run(["pkill", "-f", "geckodriver.*--marionette-port 2830"], capture_output=True)


def click(d, el):
    from selenium.webdriver.common.action_chains import ActionChains
    try:
        ActionChains(d).move_to_element(el).pause(random.uniform(0.6, 1.8)).click().perform()
    except Exception:  # noqa: BLE001
        el.click()


def scroll(d):
    d.execute_script("window.scrollBy(0, Math.round(window.innerHeight * arguments[0]));", random.uniform(0.65, 0.85))
    lf.pause(3, 6)


def unfollow(d, handle) -> str:
    """UNFOLLOWED / ALREADY / NO_BUTTON / NO_CONFIRM / UNCONFIRMED / 'WARNING: ...'"""
    btn = d.execute_script(BTN_JS, handle)
    if not btn:
        return "ALREADY" if d.execute_script(STATE_JS, handle) == "off" else "NO_BUTTON"
    d.execute_script("arguments[0].scrollIntoView({block: 'center'});", btn)
    lf.pause(0.8, 1.6)
    click(d, btn)
    lf.pause(1.2, 2.2)
    conf = None
    for _ in range(3):
        conf = d.execute_script(CONFIRM_JS)
        if conf:
            break
        lf.pause(1, 1.5)
    if not conf:
        d.execute_script("document.dispatchEvent(new KeyboardEvent('keydown', {key: 'Escape'}));")
        return "NO_CONFIRM"
    click(d, conf)
    for _ in range(3):
        lf.pause(1.5, 2.5)
        w = warning(d)
        if w:
            return "WARNING: " + w
        if d.execute_script(STATE_JS, handle) == "off":
            return "UNFOLLOWED"
    return "UNCONFIRMED"


def main() -> int:
    if subprocess.run(["pgrep", "-f", "x_follow_investors.py|x_find_investors.py|x_investor_likes_special.py|"
                       "x_unfollow_others.py|like_founders.py"], capture_output=True).returncode == 0:
        print("[STOP] another @bangles65 X job is running - it shares the Firefox. Try later.")
        return 1
    con = db()
    keep = keep_set()
    t0 = time.time()
    lf.telegram("X unfollow run started (@bangles65)",
                f"Unfollowing accounts below @{MARKER} in the Following list, {GAP[0]:.0f}-{GAP[1]:.0f} s apart, "
                f"{BATCH_PAUSE // 60}-min pause every {BATCH}. Any X warning stops it." + (f" Max {MAX}." if MAX < 10 ** 6 else ""))
    d = x_poster.get_driver()
    if d is None:
        lf.telegram("X unfollow run NOT started", "The @bangles65 Firefox did not open."); return 1
    try:
        d.switch_to.window(d.window_handles[-1])
    except Exception:  # noqa: BLE001
        pass
    counts = {"UNFOLLOWED": 0, "ALREADY": 0, "NO_BUTTON": 0, "NO_CONFIRM": 0, "UNCONFIRMED": 0}
    stop, bad_row, seen, below = "", 0, [], False
    try:
        lf.goto(d, "https://x.com/home")
        me = lf.logged_in_handle(d)
        if me.lower() != lf.ACCOUNT:
            stop = f"logged-in account is {me or 'none'}, expected @{lf.ACCOUNT}"; return 1
        lf.goto(d, f"https://x.com/{lf.ACCOUNT}/following")
        idle, marker_at = 0, 0
        while True:
            w = warning(d)
            if w:
                stop = "WARNING: " + w; break
            rows = d.execute_script(ROWS_JS) or []
            fresh = [r for r in rows if r["handle"] not in seen]
            for r in fresh:
                seen.append(r["handle"])
            if not below:
                if MARKER in [r["handle"] for r in rows]:
                    below, marker_at = True, seen.index(MARKER) + 1
                    log(f"marker @{MARKER} found at position {marker_at}")
                    pass
                    if FIND_ONLY:
                        stop = "find only"; break
                    targets = [r for r in rows if r["top"] > next(x["top"] for x in rows if x["handle"] == MARKER)]
                else:
                    targets = []
                    if len(seen) and len(fresh):
                        log(f"   scrolling: {len(seen)} accounts passed, marker not yet seen")
            else:
                targets = fresh
            for r in targets:
                h = r["handle"]
                if h in keep or not r["followed"]:
                    continue
                if counts["UNFOLLOWED"] >= MAX:
                    break
                res = unfollow(d, h)
                if res.startswith("WARNING"):
                    stop = res; break
                counts[res] = counts.get(res, 0) + 1
                log(f"[{counts['UNFOLLOWED']}] @{h}: {res}")
                if res in ("UNFOLLOWED", "ALREADY"):
                    con.execute("insert into following(handle, scanned_at, unfollowed_at, result) values (?,?,?,?) "
                                "on conflict(handle) do update set unfollowed_at=excluded.unfollowed_at, result=excluded.result",
                                (h, dt.datetime.now().isoformat(timespec="seconds"),
                                 dt.datetime.now().isoformat(timespec="seconds"), res))
                    con.commit()
                if res in ("NO_CONFIRM", "UNCONFIRMED"):
                    bad_row += 1
                    if bad_row >= 2:
                        stop = "two unfollows in a row not confirmed (X may be limiting, or its page changed)"; break
                else:
                    bad_row = 0
                if res == "UNFOLLOWED":
                    if counts["UNFOLLOWED"] % BATCH == 0:
                        log(f"--- {counts['UNFOLLOWED']} done: {BATCH_PAUSE // 60}-min still pause")
                        time.sleep(BATCH_PAUSE)
                    else:
                        lf.pause(*GAP)
            if UNTIL and not stop:
                h_, m_ = map(int, UNTIL.split(":"))
                e_ = dt.datetime.now().replace(hour=h_, minute=m_, second=0, microsecond=0)
                if e_ < dt.datetime.now() + dt.timedelta(minutes=2):
                    stop = f"time window ends {UNTIL}"
            if stop or counts["UNFOLLOWED"] >= MAX:
                if not stop:
                    stop = f"max {MAX} reached"
                break
            idle = 0 if fresh else idle + 1
            if idle >= 6:
                stop = "end of the Following list" if below else f"end of the list - marker @{MARKER} NOT found"
                break
            scroll(d)
    finally:
        log(f"[STOP] {stop}" if stop else "end")
        try:
            close_browser(d)
        except Exception:  # noqa: BLE001
            pass
        summary = (f"@bangles65: {counts['UNFOLLOWED']} unfollowed, {counts['ALREADY']} already not followed, "
                   f"{counts['NO_BUTTON']} without a button, {counts['NO_CONFIRM'] + counts['UNCONFIRMED']} not confirmed. "
                   f"{len(seen)} rows passed. {(time.time() - t0) / 60:.0f} min.")
        ok = stop.startswith(("end of the Following", "max ", "find only", "time window"))
        lf.telegram("X unfollow run - done" if ok else "X unfollow run STOPPED", summary + f"\nReason: {stop}")
        log("DONE: " + summary)
    return 0


if __name__ == "__main__":
    sys.exit(main())
