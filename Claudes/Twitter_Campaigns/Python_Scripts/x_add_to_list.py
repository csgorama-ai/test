#!/usr/bin/env python3
"""Add the investor accounts to @bangles65's X List "Investors" (user 2027-01-01) - instead of unfollowing for days,
the home feed can show the Investors list.

Who: Database/x_investors.db, accounts rated investor 'yes' or 'maybe' (the ones found by x_find_investors.py), followed
ones first, then best first. Each account is done once (columns listed_at, list_result); a new run continues.

Per account (the way Sandeep does it by hand): open the profile (6-15 s), short look (3-6 s), the "..." (More) menu of
their first OWN post (reposts skipped; if there is no post, the "..." on the profile itself), "Add/remove from Lists",
then in the list picker the row named "Investors": click Add, check the button turned into Remove, close the picker.
Human pace: 0.6-1.8 s before every click, 3-5 s for the picker, 60-100 s between accounts. ANY X warning stops the run;
two adds in a row that are not confirmed also stop it. Telegram: start and end.

    python3 x_add_to_list.py [--max 10] [--until HH:MM] [--list Investors] [--status]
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


def _arg(name, default):
    return sys.argv[sys.argv.index(name) + 1] if name in sys.argv else default


MAX = int(_arg("--max", 10))
UNTIL = _arg("--until", "")
LIST_NAME = _arg("--list", "Investors")
STATUS = "--status" in sys.argv
DB = os.path.join(lf.ROOT_DIR, "Database", "x_investors.db")
PROFILE = os.path.join(lf.ROOT_DIR, "firefox_profile")
LOG = os.path.join(lf.LOGS_DIR, f"x_add_to_list_{time.strftime('%Y%m%d_%H%M')}.log")

POST_MORE_JS = r"""
const want = arguments[0].toLowerCase();
for (const a of document.querySelectorAll('article')) {
  const own = [...a.querySelectorAll('a[href]')].some(x => (x.getAttribute('href') || '').toLowerCase() === '/' + want);
  if (!own || /reposted/i.test((a.innerText || '').slice(0, 120))) continue;
  const more = [...a.querySelectorAll('button, [role=button]')].find(b => (b.getAttribute('aria-label') || '').trim() === 'More');
  if (more) return more;
}
return null;"""

PROFILE_MORE_JS = r"""
const col = document.querySelector('[data-testid=primaryColumn]') || document;
const arts = new Set(col.querySelectorAll('article'));
return [...col.querySelectorAll('button, [role=button]')].find(b => (b.getAttribute('aria-label') || '').trim() === 'More'
        && ![...arts].some(a => a.contains(b))) || null;"""

MENU_ITEM_JS = r"""
return [...document.querySelectorAll('[role=menu] [role=menuitem]')]
  .find(i => /add\/remove .*lists|add\/remove from lists/i.test(i.innerText || '')) || null;"""

ROW_JS = r"""
const name = arguments[0];
const dl = [...document.querySelectorAll('[role=dialog]')].pop();
if (!dl) return {dialog: false};
const btns = [...dl.querySelectorAll('button, [role=button]')].filter(b => /^(add|remove)$/i.test((b.innerText || '').trim()));
for (const b of btns) {
  let row = b;
  while (row.parentElement && row.parentElement !== dl &&
         [...row.parentElement.querySelectorAll('button, [role=button]')].filter(x => /^(add|remove)$/i.test((x.innerText || '').trim())).length === 1)
    row = row.parentElement;
  const first = (row.innerText || '').split('\n').map(s => s.trim()).filter(Boolean)[0] || '';
  if (first === name) return {dialog: true, btn: b, state: (b.innerText || '').trim().toLowerCase()};
}
return {dialog: true, btn: null, lists: btns.length};"""

CLOSE_JS = r"""
const dl = [...document.querySelectorAll('[role=dialog]')].pop();
if (!dl) return true;
const b = [...dl.querySelectorAll('button, [role=button]')].find(x => /^close$/i.test(x.getAttribute('aria-label') || ''));
if (b) { b.click(); return true; } return false;"""


def log(*a):
    line = time.strftime("%H:%M:%S ") + " ".join(str(x) for x in a)
    print(line, flush=True)
    with open(LOG, "a", encoding="utf-8") as f:
        f.write(line + "\n")


def db():
    c = sqlite3.connect(DB)
    cols = {r[1] for r in c.execute("pragma table_info(accounts)")}
    for col in ("listed_at", "list_result"):
        if col not in cols:
            c.execute(f"alter table accounts add column {col} text")
    c.commit()
    return c


def todo(con):
    return con.execute("select handle, is_investor, confidence from accounts where is_investor in ('yes','maybe') "
                       "and listed_at is null and coalesce(follow_result,'') <> 'GONE' order by "
                       "case when follow_result in ('FOLLOWED','ALREADY') then 0 else 1 end, "
                       "case is_investor when 'yes' then 0 else 1 end, "
                       "case confidence when 'high' then 0 when 'medium' then 1 else 2 end, seen desc, handle").fetchall()


def click(d, el):
    from selenium.webdriver.common.action_chains import ActionChains
    try:
        d.execute_script("arguments[0].scrollIntoView({block: 'center'});", el)
        lf.pause(0.6, 1.2)
        ActionChains(d).move_to_element(el).pause(random.uniform(0.6, 1.8)).click().perform()
    except Exception:  # noqa: BLE001
        el.click()


def close_picker(d):
    from selenium.webdriver.common.action_chains import ActionChains
    from selenium.webdriver.common.keys import Keys
    try:
        lf.pause(0.6, 1.5)
        if not d.execute_script(CLOSE_JS):
            ActionChains(d).send_keys(Keys.ESCAPE).perform()
        lf.pause(1, 2)
    except Exception:  # noqa: BLE001
        pass


def add_one(d, handle) -> str:
    """LISTED / ALREADY / GONE / NO_MENU / NO_LIST / UNCONFIRMED / 'WARNING: ...'"""
    lf.goto(d, f"https://x.com/{handle}")
    w = lf.blocked(d)
    if w:
        return "WARNING: " + w
    lf.pause(3, 6)
    if "this account doesn" in (d.execute_script("return document.body.innerText.slice(0, 3000)") or "").lower():
        return "GONE"
    more = d.execute_script(POST_MORE_JS, handle)
    if not more:                                      # no own post loaded yet: one slow scroll, then the profile "..."
        d.execute_script("window.scrollBy(0, Math.round(window.innerHeight * 0.7));")
        lf.pause(3, 6)
        more = d.execute_script(POST_MORE_JS, handle) or d.execute_script(PROFILE_MORE_JS)
    if not more:
        return "NO_MENU"
    click(d, more)
    lf.pause(1.5, 2.5)
    item = d.execute_script(MENU_ITEM_JS)
    if not item:
        close_picker(d)
        return "NO_MENU"
    click(d, item)
    lf.pause(3, 5)                                    # the list picker loads
    r = d.execute_script(ROW_JS, LIST_NAME) or {}
    if not r.get("btn"):
        close_picker(d)
        return "NO_LIST"
    if r.get("state") == "remove":
        close_picker(d)
        return "ALREADY"
    click(d, r["btn"])
    for _ in range(3):
        lf.pause(1.5, 2.5)
        w = lf.blocked(d)
        if w:
            return "WARNING: " + w
        if (d.execute_script(ROW_JS, LIST_NAME) or {}).get("state") == "remove":
            close_picker(d)
            return "LISTED"
    close_picker(d)
    return "UNCONFIRMED"


def close_browser(d):
    try:
        d.quit()
    except Exception:  # noqa: BLE001
        pass
    x_poster._driver = None
    time.sleep(2)
    subprocess.run(["pkill", "-f", "--", f"-profile {PROFILE}"], capture_output=True)
    subprocess.run(["pkill", "-f", "geckodriver.*--marionette-port 2830"], capture_output=True)


# 2027-01-01 (user rule): after an X warning stop at once, wait at least 45 min, then ONE single retry.
# A second warning ends the list runs until Sandeep deletes this file.
BLOCK_FILE = os.path.join(lf.ROOT_DIR, "Database", "x_list_block.txt")
BLOCK_WAIT_S = 45 * 60


def block_state() -> tuple[int, float]:
    try:
        n, ts = open(BLOCK_FILE, encoding="utf-8").read().split()[:2]
        return int(n), float(ts)
    except (OSError, ValueError):
        return 0, 0.0


def main() -> int:
    con = db()
    if STATUS:
        n = con.execute("select list_result, count(*) from accounts where listed_at is not null group by 1").fetchall()
        print(f"added / done: {n} | still to add: {len(todo(con))}")
        return 0
    blocks, block_ts = block_state()
    if blocks >= 2:
        log(f"not run: X warned twice (file {BLOCK_FILE}) - delete the file to allow runs again")
        return 0
    if blocks == 1 and time.time() - block_ts < BLOCK_WAIT_S:
        log(f"not run: X warning {int((time.time() - block_ts) / 60)} min ago - waiting at least 45 min")
        return 0
    rows = todo(con)[:MAX]
    if not rows:
        log("nothing left to add")
        return 0
    end_ts = None
    if UNTIL:
        h, m = map(int, UNTIL.split(":"))
        e = dt.datetime.now().replace(hour=h, minute=m, second=0, microsecond=0)
        end_ts = (e if e > dt.datetime.now() else e + dt.timedelta(days=1)).timestamp()
    t0 = time.time()
    lf.telegram("X list run started (@bangles65)",
                f"Adding {len(rows)} investor account(s) to the List \"{LIST_NAME}\", about 1.5 min apart. Any X warning stops it.")
    d = x_poster.get_driver()
    if d is None:
        lf.telegram("X list run NOT started", "The @bangles65 Firefox did not open."); return 1
    try:
        d.switch_to.window(d.window_handles[-1])
    except Exception:  # noqa: BLE001
        pass
    counts: dict[str, int] = {}
    stop, bad = "", 0
    try:
        lf.goto(d, "https://x.com/home")
        me = lf.logged_in_handle(d)
        if me.lower() != lf.ACCOUNT:
            stop = f"logged-in account is {me or 'none'}, expected @{lf.ACCOUNT}"; return 1
        for i, (handle, inv, conf) in enumerate(rows, 1):
            if end_ts and time.time() > end_ts - 180:
                stop = f"time window ends {UNTIL}"; break
            log(f"[{i}/{len(rows)}] @{handle} ({inv}, {conf})")
            try:
                res = add_one(d, handle)
            except Exception as e:  # noqa: BLE001
                res = "ERROR"
                log(f"   error: {str(e).splitlines()[0][:120]}")
            if res.startswith("WARNING"):
                stop = res; log(f"   {res}"); break
            counts[res] = counts.get(res, 0) + 1
            log(f"   {res}")
            if res in ("LISTED", "ALREADY", "GONE"):
                con.execute("update accounts set listed_at=?, list_result=? where handle=?",
                            (dt.datetime.now().isoformat(timespec="seconds"), res, handle))
                con.commit()
            bad = bad + 1 if res in ("UNCONFIRMED", "ERROR", "NO_LIST") else 0
            if bad >= 2:
                stop = "two adds in a row not confirmed (X may be limiting, or its page changed)"; break
            if i < len(rows):
                lf.pause(60, 100) if res in ("LISTED", "UNCONFIRMED") else lf.pause(15, 30)
    finally:
        close_browser(d)
        left = len(todo(con))
        summary = (f"@bangles65 -> List \"{LIST_NAME}\": " + ", ".join(f"{v} {k.lower()}" for k, v in counts.items())
                   + f". {left} left. {(time.time() - t0) / 60:.0f} min.")
        ok = not stop or stop.startswith("time window")
        if stop.startswith("WARNING"):
            n_blocks = blocks + 1
            with open(BLOCK_FILE, "w", encoding="utf-8") as f:
                f.write(f"{n_blocks} {time.time()} {stop[:200]}\n")
            stop += (" - one retry after at least 45 min" if n_blocks == 1 else
                     " - SECOND warning: list runs stopped. ACTION - delete Database/x_list_block.txt to allow them again")
        elif counts.get("LISTED") and blocks:
            os.remove(BLOCK_FILE)                     # the retry worked - back to normal
        lf.telegram("X list run - done" if ok else "X list run STOPPED", summary + (f"\nReason: {stop}" if stop else ""))
        log("DONE: " + summary + (f" STOP: {stop}" if stop else ""))
    return 0


if __name__ == "__main__":
    sys.exit(main())
