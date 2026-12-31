#!/usr/bin/env python3
"""SPECIAL RUN (user 2026-12-30): @bangles65 likes ONE post for each search keyword (keywords 1-100 of
config/x_com_search_keywords.txt) - to make X's algorithm show more investment posts. Likes only: no replies,
no reposts.

Human pace: per keyword the search (6-15 s) and the like (~1 min with pauses), then a ~2-min pause (no scrolling:
one like per keyword is the top result). The search is typed into X's search box. Every 30 min Firefox is closed for a 10-min break and opened again.
ANY X warning (rate limit, "try again later", locked, unusual activity ...) stops the run at once (Telegram).
Two unconfirmed likes in a row are treated as a warning too. Telegram: start, every hour, end.

    python3 x_investor_likes_special.py [--from 1] [--to 100]
"""
from __future__ import annotations

import datetime as dt
import os
import random
import subprocess
import sys
import time
import urllib.parse

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import like_founders as lf
import x_poster

FROM = int(sys.argv[sys.argv.index("--from") + 1]) if "--from" in sys.argv else 1
TO = int(sys.argv[sys.argv.index("--to") + 1]) if "--to" in sys.argv else 100
SESSION_S = 30 * 60
BREAK_S = 10 * 60
PROFILE = os.path.join(lf.ROOT_DIR, "firefox_profile")
LOG = os.path.join(lf.LOGS_DIR, f"x_investor_likes_special_{time.strftime('%Y%m%d_%H%M')}.log")


def log(*a):
    line = time.strftime("%H:%M:%S ") + " ".join(str(x) for x in a)
    print(line, flush=True)
    with open(LOG, "a", encoding="utf-8") as f:
        f.write(line + "\n")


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
    lf.goto(d, "https://x.com/home")
    me = lf.logged_in_handle(d)
    if me.lower() != lf.ACCOUNT:
        log(f"[STOP] logged-in account is {me or 'none'}, expected @{lf.ACCOUNT}")
        return None
    return d


def scroll_home(d, seconds):
    """Read the home timeline without liking: 2026-12-30 (user: too much scrolling) - only a few slow scrolls,
    15-30 s apart, reading in between."""
    lf.goto(d, "https://x.com/home")
    end = time.time() + seconds
    while time.time() < end:
        time.sleep(min(random.uniform(15, 30), max(0.5, end - time.time())))
        if time.time() >= end:
            break
        step = random.randint(350, 650) * (1 if random.random() < 0.85 else -1)
        d.execute_script("window.scrollBy({top: arguments[0], behavior: 'smooth'});", step)


SEARCH_BOX_JS = """return document.querySelector('input[data-testid="SearchBox_Search_Input"]')
    || document.querySelector('input[aria-label="Search query"]') || document.querySelector('input[placeholder="Search"]');"""


def typed_search(d, kw) -> bool:
    """2026-12-30 (user): search like a person - click X's search box, type the keyword key by key, Enter."""
    from selenium.webdriver.common.keys import Keys
    from selenium.webdriver.common.action_chains import ActionChains
    box = d.execute_script(SEARCH_BOX_JS)
    if not box:
        lf.goto(d, "https://x.com/explore")
        box = d.execute_script(SEARCH_BOX_JS)
    if not box:
        return False
    d.execute_script("arguments[0].scrollIntoView({block: 'center'});", box)
    lf.pause(0.6, 1.8)
    ActionChains(d).move_to_element(box).pause(random.uniform(0.4, 1.0)).click().perform()
    lf.pause(0.8, 1.5)
    box.send_keys(Keys.COMMAND, "a"); box.send_keys(Keys.DELETE)          # empty an old search text
    for ch in kw:
        box.send_keys(ch)
        time.sleep(random.uniform(0.06, 0.14))
    lf.pause(0.8, 1.8)
    box.send_keys(Keys.ENTER)
    lf.pause(6, 12)
    return "/search" in (d.current_url or "")


def like_top(d, con, kw) -> str:
    """'liked', 'none' (no suitable post), 'unconfirmed', or 'WARNING: <text>'."""
    if not typed_search(d, kw):                            # fallback: the search page directly
        log("   search box not found - opening the search page")
        lf.goto(d, "https://x.com/search?q=" + urllib.parse.quote(kw) + "&src=typed_query")
    w = lf.blocked(d)
    if w:
        return "WARNING: " + w
    for _ in range(4):                                     # a few screens of the Top results
        for p in d.execute_script(lf.POSTS_JS) or []:
            s = p["status"]
            # 2026-12-30 (user): do not read the post - like the TOPMOST post on the page. Skipped only when it
            # cannot be liked (already liked / no Like button) or is the account's own post.
            if p["liked"] or not p.get("btn") or p["author"].lower() == lf.ACCOUNT:
                continue
            fresh = next((x for x in (d.execute_script(lf.POSTS_JS) or []) if x["status"] == s and x.get("btn")), None)
            if not fresh:
                continue
            lf.click_like(d, fresh["btn"])
            ok = False
            for _ in range(3):
                lf.pause(2, 3)
                if d.execute_script(lf.CONFIRM_JS, s):
                    ok = True
                    break
            w = lf.blocked(d)
            con.execute("insert or ignore into likes (at, status, author, query, text, result) values (?,?,?,?,?,?)",
                        (dt.datetime.now().isoformat(timespec="seconds"), s, p["author"], kw,
                         " ".join((p.get("text") or "").split())[:500], "liked" if ok else "not confirmed"))
            con.commit()
            if w:
                return "WARNING: " + w
            if not ok:
                log(f"   like NOT confirmed on {s}")
                return "unconfirmed"
            log(f"   LIKED https://x.com{s}")
            return "liked"
        d.execute_script("window.scrollBy({top: 700, behavior: 'smooth'});")
        lf.pause(3, 6)
    return "none"


def main() -> int:
    kws = lf.load_keywords()[FROM - 1:TO]
    con = lf.db()
    t0 = time.time()
    lf.telegram("X special run started (@bangles65)",
                f"Likes only: 1 post for each of keywords {FROM}-{FROM + len(kws) - 1} ({len(kws)}). Human pace, "
                f"2 min scrolling between likes, 10-min break every 30 min. Any X warning stops it. Other jobs paused.")
    liked = none = 0
    unconf_row = 0
    stop = ""
    last_report = time.time()
    d = open_browser()
    if d is None:
        lf.telegram("X special run NOT started", "The @bangles65 Firefox did not open or is not signed in.")
        return 1
    session_start = time.time()
    try:
        for i, kw in enumerate(kws, start=FROM):
            if time.time() - session_start >= SESSION_S:
                log(f"--- 30 min session over: closing Firefox for a {BREAK_S // 60}-min break")
                close_browser(d)
                time.sleep(BREAK_S)
                d = open_browser()
                if d is None:
                    stop = "Firefox did not reopen after the break"
                    break
                session_start = time.time()
            log(f"[{i}] keyword: {kw}")
            try:
                r = like_top(d, con, kw)
            except Exception as e:  # noqa: BLE001
                log(f"   error: {str(e).splitlines()[0][:100]} - reopening Firefox")
                close_browser(d)
                lf.pause(20, 40)
                d = open_browser()
                if d is None:
                    stop = "Firefox could not be reopened after an error"
                    break
                session_start = time.time()
                continue
            if r.startswith("WARNING"):
                stop = r
                log(f"[STOP] {r}")
                break
            if r == "liked":
                liked += 1
                unconf_row = 0
            elif r == "unconfirmed":
                unconf_row += 1
                if unconf_row >= 2:
                    stop = "two likes in a row were not confirmed (X may be limiting likes)"
                    log(f"[STOP] {stop}")
                    break
            else:
                none += 1
                log("   no suitable post for this keyword")
            if time.time() - last_report >= 3600:
                lf.telegram("X special run - progress", f"{liked} liked so far, keyword {i} of {FROM + len(kws) - 1}.")
                last_report = time.time()
            lf.pause(100, 140)                              # 2026-12-30 (user): gap ~2 min, NO scrolling (1 like per keyword)
    finally:
        try:
            close_browser(d)
        except Exception:  # noqa: BLE001
            pass
        mins = (time.time() - t0) / 60
        title = "X special run STOPPED" if stop else "X special run finished"
        lf.telegram(title, f"@bangles65: {liked} post(s) liked, {none} keyword(s) without a suitable post, "
                           f"{mins:.0f} min.{(' Stop reason: ' + stop) if stop else ''}\nLog: {LOG}")
        log(f"DONE: liked {liked}, none {none}, {mins:.0f} min{', STOP: ' + stop if stop else ''}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
