"""ONE-TIME: delete the tweets of the "Bangles 65" X account (jain35 login), keep 10 (user 2026-12-17, task 36).

Keeps 10 of the account's OWN tweets that are about InternSafar / internships, each from a DIFFERENT date (the newest
such tweet of each date, newest dates first). Everything else on the profile is removed: own posts and replies are
deleted, reposts are undone.

    python3 delete_tweets_once.py              # DRY RUN: lists keep / delete, touches nothing
    python3 delete_tweets_once.py --live       # deletes
    (user 2026-12-17: the account = whatever the InternSafar campaign Firefox is logged in to - the account that posts
     the internship tweets to colleges / Chief Ministers / MPs / MLAs. --handle X only adds a check that it is X.)
    options: --max N (default 400 actions per run)   --hard-stop-minutes M (default 180)

Safety:
- Uses the campaign's own Firefox profile (Twitter_Campaigns/firefox_profile, Marionette, same as x_poster.py).
- Reads the logged-in account from the page and works only on that account's profile (stops if none is logged in).
- Human pace (user rule): 0.6-1.8 s before each click, 3-7 s after each step, 8-15 s between deletions, 6-15 s after
  page loads. On "rate limit" / "Something went wrong" / a block page it STOPS (wait >= 45 min, run again once).
- Running it again is safe: it re-reads the profile and keeps the same kind of 10 (already-kept tweets stay first).
- Not while another Twitter job uses this Firefox profile.
Log: Twitter_Campaigns/logs/delete_tweets_once_<time>.csv (time, action, date, tweet url, first 80 chars).
"""
from __future__ import annotations

import csv
import os
import random
import re
import subprocess
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from selenium.webdriver.common.by import By            # noqa: E402
import x_poster                                         # noqa: E402  (same Firefox session handling)
from campaign_paths import LOGS_DIR                     # noqa: E402

KEEP_COUNT = 10
KEEP_RE = re.compile(r"intern\s*safar|internship", re.I)
BLOCK_RE = re.compile(r"rate limit|something went wrong|try again later|too many requests|temporarily locked|"
                      r"account (is )?(locked|suspended)|unusual activity", re.I)

LIVE = "--live" in sys.argv
HANDLE = (sys.argv[sys.argv.index("--handle") + 1] if "--handle" in sys.argv else "").lstrip("@").strip()
MAX_ACTIONS = int(sys.argv[sys.argv.index("--max") + 1]) if "--max" in sys.argv else 400
STOP_AT = time.time() + 60 * float(sys.argv[sys.argv.index("--hard-stop-minutes") + 1] if "--hard-stop-minutes" in sys.argv else 180)


def pause(a, b):
    time.sleep(random.uniform(a, b))


_DRIVER = None


def human_click(el):
    """Click after a human pause; when X lays something over the button (click intercepted), click it by script."""
    pause(0.6, 1.8)
    try:
        el.click()
    except Exception:
        _DRIVER.execute_script("arguments[0].scrollIntoView({block: 'center'}); arguments[0].click();", el)


# One article on the profile timeline. 2026-12-17: X dropped data-testid and <time> on tweets; the date is plain text
# ("Dec 10", "Dec 10, 2025", "5h", "12m") and the tweet's own link is the first /<user>/status/<id> link.
ARTICLE_JS = """
const art = arguments[0];
const links = [...art.querySelectorAll('a[href]')].map(x => x.href.split('?')[0]);
const t = art.querySelector('time');
const btns = [...art.querySelectorAll('button[aria-label], [role=button][aria-label]')].map(b => b.getAttribute('aria-label'));
return {links: links, time: t ? t.getAttribute('datetime') : '', text: art.innerText || '', buttons: btns};
"""
MONTHS = "Jan Feb Mar Apr May Jun Jul Aug Sep Oct Nov Dec".split()
DATE_RE = re.compile(r"^(%s) (\d{1,2})(?:, (\d{4}))?$" % "|".join(MONTHS))
REL_RE = re.compile(r"^\d+[smh]$")


def parse_article(raw) -> dict:
    """url, date (YYYY-MM-DD), body (text after the date line), repost flag - from the raw page values."""
    url = next((l for l in raw["links"] if re.search(r"/[A-Za-z0-9_]+/status/\d+$", l)), "")
    lines = [l.strip() for l in raw["text"].splitlines() if l.strip()]
    day, body_from = raw.get("time", "")[:10], 0
    for i, l in enumerate(lines[:8]):
        m = DATE_RE.match(l)
        if m:
            day = f"{m.group(3) or time.strftime('%Y')}-{MONTHS.index(m.group(1)) + 1:02d}-{int(m.group(2)):02d}"
            body_from = i + 1; break
        if REL_RE.match(l):
            day = time.strftime("%Y-%m-%d"); body_from = i + 1; break
    body = "\n".join(lines[body_from:])
    repost = bool(lines) and lines[0].lower().endswith("reposted")
    return {"url": url, "date": day, "text": body, "repost": repost, "buttons": raw.get("buttons", [])}


def logged_in_handle(driver) -> str:
    """The @handle of the account Firefox is logged in as: the Profile link, else the account switcher (waits 30 s)."""
    for _ in range(15):
        try:
            el = driver.find_elements(By.CSS_SELECTOR, "a[data-testid='AppTabBar_Profile_Link']")
            if el and el[0].get_attribute("href"):
                return el[0].get_attribute("href").rstrip("/").rsplit("/", 1)[-1]
            sw = driver.find_elements(By.CSS_SELECTOR, "[data-testid='SideNav_AccountSwitcher_Button']")
            m = re.search(r"@([A-Za-z0-9_]{2,15})", sw[0].text) if sw else None
            if m:
                return m.group(1)
            # 2026-12-17: X renamed the test ids; the left menu (header) still shows "Name @handle" at the bottom
            hd = driver.find_elements(By.CSS_SELECTOR, "header[role='banner'], header")
            hs = re.findall(r"@([A-Za-z0-9_]{2,15})", hd[0].text) if hd else []
            if hs:
                return hs[-1]
            pl = driver.find_elements(By.CSS_SELECTOR, "a[aria-label='Profile']")
            if pl and pl[0].get_attribute("href"):
                return pl[0].get_attribute("href").rstrip("/").rsplit("/", 1)[-1]
        except Exception:
            pass
        time.sleep(2)
    try:
        driver.save_screenshot(os.path.join(LOGS_DIR, "delete_tweets_no_account.png"))
        print(f"  (page: {driver.current_url}; screenshot logs/delete_tweets_no_account.png)")
    except Exception:
        pass
    return ""


def blocked(driver) -> str:
    try:
        body = driver.find_element(By.TAG_NAME, "body").text[:4000]
    except Exception:
        return ""
    m = BLOCK_RE.search(body)
    return m.group(0) if m else ""


def is_own(info) -> bool:
    """Own post / reply: the status URL is under this handle."""
    return f"/{HANDLE.lower()}/status/" in info["url"].lower()


def _txt(el) -> str:
    """innerText (Selenium's .text is empty for X's menu / dialog elements)."""
    try:
        return (el.get_attribute("innerText") or "").strip()
    except Exception:
        return ""


def _menu_item(driver, label):
    hits = [i for i in driver.find_elements(By.CSS_SELECTOR, "[role='menuitem']") if _txt(i).lower().startswith(label)]
    return hits[-1] if hits else None                  # the newest menu is the last one in the page


def _confirm(driver, label):
    """The confirm button of X's dialog (by its text; test ids are gone)."""
    for sel in ("[role='dialog'] button", "[data-testid='confirmationSheetDialog'] button", "[role='alertdialog'] button"):
        hits = [b for b in driver.find_elements(By.CSS_SELECTOR, sel) if _txt(b).lower() == label]
        if hits:
            return hits[-1]
    return None


def _escape(driver):
    try:
        driver.find_element(By.TAG_NAME, "body").send_keys("\ue00c")
    except Exception:
        pass


def delete_own(driver, art) -> bool:
    more = [b for b in art.find_elements(By.CSS_SELECTOR, "button[aria-label], [role=button][aria-label]")
            if b.get_attribute("aria-label").strip().lower() == "more"]
    if not more:
        return False
    human_click(more[0])
    pause(1.5, 3)
    item = _menu_item(driver, "delete")
    if item is None:
        _escape(driver); return False
    human_click(item)
    pause(1.5, 3)
    ok = _confirm(driver, "delete")
    if ok is None:
        _escape(driver); return False
    human_click(ok)
    pause(3, 7)
    return True


def undo_repost(driver, art) -> bool:
    rb = [b for b in art.find_elements(By.CSS_SELECTOR, "button[aria-label], [role=button][aria-label]")
          if "reposted" in b.get_attribute("aria-label").lower()]
    if not rb:
        return False
    human_click(rb[0])
    pause(1.5, 3)
    item = _menu_item(driver, "undo repost")
    if item is None:
        _escape(driver); return False
    human_click(item)
    pause(3, 7)
    return True


def main() -> int:
    busy = subprocess.run(["pgrep", "-f", "run_other_states_campaign.py|run_state_campaign.py|run_campaign_tweet.py|"
                           "scheduled_twitter.sh"], capture_output=True, text=True).stdout.strip()
    if busy:
        print("A Twitter campaign job is using this Firefox profile right now - run this later.")
        return 2
    os.makedirs(LOGS_DIR, exist_ok=True)
    log_path = os.path.join(LOGS_DIR, f"delete_tweets_once_{time.strftime('%Y%m%d_%H%M%S')}.csv")
    log_f = open(log_path, "w", newline="", encoding="utf-8")
    log = csv.writer(log_f)
    log.writerow(["time", "action", "date", "url", "text"])
    print(f"{'LIVE' if LIVE else 'DRY RUN'}; log {log_path}")

    global _DRIVER
    driver = _DRIVER = x_poster.get_driver()
    if driver is None:
        print("Could not open / attach to the campaign Firefox.")
        return 1
    driver.get("https://x.com/home")
    pause(6, 15)
    global HANDLE
    me = logged_in_handle(driver)
    print(f"Logged in as @{me or '?'}")
    if not me:
        print("STOP: no X account is logged in in the campaign Firefox. Nothing was touched.")
        return 3
    if not HANDLE:
        HANDLE = me
    if me.lower() != HANDLE.lower():
        print(f"STOP: Firefox is logged in as @{me or '(nobody)'}, not @{HANDLE}. Nothing was touched.")
        print("Log in to the right account in that Firefox window (by hand), then run again.")
        return 3
    # JS navigation (driver.get can hang on X's single-page app, as in x_poster.open_new_tab)
    driver.execute_script("window.location.href = arguments[0];", f"https://x.com/{HANDLE}/with_replies")
    pause(6, 15)
    print(f"  on {driver.current_url}")

    kept_dates, kept, seen = set(), [], set()
    actions = deleted = undone = 0
    idle_scrolls = 0
    while idle_scrolls < 6:
        if time.time() > STOP_AT:
            print("[Hard stop] time limit reached - run again to continue."); break
        if actions >= MAX_ACTIONS:
            print(f"[Max] {MAX_ACTIONS} actions in this run - run again to continue."); break
        why = blocked(driver)
        if why:
            print(f"[STOP] X shows '{why}'. Stop all activity on X, wait at least 45 minutes, then run once more.")
            log.writerow([time.strftime("%H:%M:%S"), "STOP_BLOCK", "", "", why]); break
        progressed = False
        arts = driver.find_elements(By.CSS_SELECTOR, "article[data-testid='tweet'], article[role='article'], article")
        print(f"  [{time.strftime('%H:%M:%S')}] {len(arts)} tweets on screen, {len(seen)} read, kept {len(kept)}")
        for art in arts:
            try:
                info = parse_article(driver.execute_script(ARTICLE_JS, art))
            except Exception as e:
                if not seen:
                    print(f"    (could not read a tweet: {str(e).splitlines()[0][:120]})")
                continue
            key = info["url"] or info["text"][:60]
            if not key or key in seen:
                continue
            seen.add(key)
            day = info["date"][:10]
            own = is_own(info) and not info["repost"]
            repost = info["repost"]
            if own and KEEP_RE.search(info["text"]) and day and day not in kept_dates and len(kept) < KEEP_COUNT:
                kept_dates.add(day); kept.append(info)
                print(f"  KEEP   {day}  {info['url']}  {info['text'][:70]!r}")
                log.writerow([time.strftime("%H:%M:%S"), "keep", day, info["url"], info["text"][:80]])
                continue
            if not own and not repost:
                continue                                     # someone else's tweet in a thread: never touched
            action = "undo_repost" if repost else "delete"
            print(f"  {action.upper():<11} {day}  {info['url']}  {info['text'][:60]!r}")
            if LIVE:
                try:
                    driver.execute_script("arguments[0].scrollIntoView({block: 'center'});", art)
                    pause(1, 2)
                    ok = undo_repost(driver, art) if repost else delete_own(driver, art)
                except Exception as e:
                    ok = False
                    print(f"    could not {action}: {str(e).splitlines()[0][:90]}")
                log.writerow([time.strftime("%H:%M:%S"), action if ok else action + "_failed", day, info["url"], info["text"][:80]])
                log_f.flush()
                if ok:
                    actions += 1
                    deleted += action == "delete"; undone += action == "undo_repost"
                    progressed = True
                    pause(8, 15)                             # between deletions
                    break                                    # the timeline shifted: read it again
            else:
                log.writerow([time.strftime("%H:%M:%S"), "would_" + action, day, info["url"], info["text"][:80]])
                actions += 1
        if not progressed:
            before = driver.execute_script("return document.scrollingElement.scrollTop")
            driver.execute_script("window.scrollBy(0, window.innerHeight * 0.9);")
            pause(3, 7)
            after = driver.execute_script("return document.scrollingElement.scrollTop")
            idle_scrolls = idle_scrolls + 1 if after == before else 0
    log_f.close()
    print(f"\nKept {len(kept)} (dates: {', '.join(sorted(kept_dates))})")
    if LIVE:
        print(f"Deleted {deleted}, reposts undone {undone}. Log: {log_path}")
    else:
        print(f"DRY RUN: {actions} would be removed (as far as the page loaded). Nothing changed. Log: {log_path}")
    if len(kept) < KEEP_COUNT:
        print(f"Note: only {len(kept)} InternSafar / internship tweets on different dates were found so far.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
