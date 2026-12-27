#!/usr/bin/env python3
"""LinkedIn: like at most 2 posts about investment / founders / builders / grants / startups / incubation /
accelerators (user 2026-12-26). Same LinkedIn account and Firefox profile as Easy Apply.

LinkedIn is the most sensitive site, so: ONE run a day (night), at most --max 2 likes, HARD STOP after 5 minutes
(signal.alarm here + the wrapper's watchdog), human pace (6-15 s page loads, 3-7 s scrolls, 0.6-1.8 s before a
click, 60-150 s between the two likes). Search words are picked at random each day (1-2 words from WORDS).
A like counts only when LinkedIn shows the button as pressed; one unconfirmed like ends the run.
Never likes the same post twice (data/linkedin_likes.db). Telegram: one status line; FAILED / NOT run on problems.
    python3 src/like_founder_posts.py [--max 2] [--dry-run]
"""
from __future__ import annotations

import datetime as dt
import os
import random
import re
import signal
import sqlite3
import sys
import time
import urllib.parse

HERE = os.path.dirname(os.path.abspath(__file__))
PROJECT_DIR = os.path.dirname(HERE)
sys.path.insert(0, HERE)
os.environ.setdefault("LINKEDIN_ACCOUNT_JSON", os.path.join(PROJECT_DIR, "config", "account_firefox.json"))
from firefox_session import load_account, start_firefox, close_automation_firefox, _linkedin_has_session_cookie, _is_linkedin_login_wall  # noqa: E402

DRY = "--dry-run" in sys.argv
MAX_LIKES = int(sys.argv[sys.argv.index("--max") + 1]) if "--max" in sys.argv else 2
HARD_STOP_SECONDS = 5 * 60
DB = os.path.join(PROJECT_DIR, "data", "linkedin_likes.db")
LOG = os.path.join(PROJECT_DIR, "logs", "like_founder_posts.log")
TITLE = "LinkedIn likes (Sandeep Jain)"

WORDS = ["investment", "investors", "angel investor", "venture capital", "founder", "founders", "co-founder",
         "builders", "build in public", "grants", "startup grant", "startup", "startups", "startup funding",
         "seed funding", "incubation", "incubator", "accelerator", "startup accelerator", "entrepreneurship"]
KEYWORD_RE = re.compile(r"\b(invest(ment|ments|or|ors|ing)?|angel|venture|vc|founder(s)?|co-?founder(s)?|builder(s)?|"
                        r"build(ing)? in public|grant(s)?|startup(s)?|start-up(s)?|funding|fund(ed|raise|raising)|seed|"
                        r"pre-?seed|series [abc]|incubat(ion|or|ors)|accelerator(s)?|entrepreneur(s|ship)?)\b", re.I)
SKIP_RE = re.compile(r"crypto|bitcoin|forex|trading signals|nft|airdrop|giveaway|casino|betting|politic|election|"
                     r"condolence|rip\b|passed away|tragedy|hiring scam", re.I)

POSTS_JS = r"""
const out = [], seen = new Set();
for (const b of document.querySelectorAll('button')) {
  const label = (b.getAttribute('aria-label') || '').trim();
  if (!/^React Like\b|^Like\b/.test(label)) continue;
  const r = b.getBoundingClientRect();
  if (r.bottom < 0 || r.top > innerHeight || (!r.width && !r.height)) continue;
  let box = b, urn = '';
  for (let i = 0; box && i < 25; i++, box = box.parentElement) {
    urn = box.getAttribute && (box.getAttribute('data-urn') || box.getAttribute('data-id') || '');
    if (urn && /activity|ugcPost|share/.test(urn)) break;
  }
  if (!box || !urn || seen.has(urn)) continue;
  seen.add(urn);
  const head = (box.innerText || '').slice(0, 250);
  out.push({urn: urn, pressed: b.getAttribute('aria-pressed') === 'true', text: (box.innerText || '').slice(0, 1500),
            promoted: /\bPromoted\b/.test(head), btn: b});
}
return out;"""
PRESSED_JS = r"""
const box = document.querySelector('[data-urn="' + arguments[0] + '"], [data-id="' + arguments[0] + '"]');
if (!box) return false;
return [...box.querySelectorAll('button')].some(b =>
  /^React Like\b|^Like\b|^Unlike\b/.test((b.getAttribute('aria-label') || '').trim()) && b.getAttribute('aria-pressed') === 'true');"""
BLOCK_RE = re.compile(r"you.ve reached the (weekly|commercial use) limit|unusual activity|restricted|"
                      r"let.s do a quick security check|we.ve restricted your account|too many requests", re.I)


class HardStop(Exception):
    pass


def log(*a):
    line = time.strftime("%Y-%m-%d %H:%M:%S ") + " ".join(str(x) for x in a)
    print(line, flush=True)
    os.makedirs(os.path.dirname(LOG), exist_ok=True)
    with open(LOG, "a", encoding="utf-8") as f:
        f.write(line + "\n")


def pause(a, b):
    time.sleep(random.uniform(a, b))


def telegram(title, body):
    try:
        sys.path.insert(0, "/Volumes/Seagate/Claudes/shared")
        from ntfy_gate import _telegram
        _telegram(title, body)
    except Exception as e:  # noqa: BLE001
        log("Telegram not sent:", e)


def db():
    os.makedirs(os.path.dirname(DB), exist_ok=True)
    con = sqlite3.connect(DB)
    con.execute("create table if not exists likes (id integer primary key, at text, urn text unique, query text, "
                "text text, result text)")
    return con


def click(d, btn):
    from selenium.webdriver.common.action_chains import ActionChains
    d.execute_script("arguments[0].scrollIntoView({block: 'center'});", btn)
    pause(0.8, 1.6)
    try:
        ActionChains(d).move_to_element(btn).pause(random.uniform(0.6, 1.8)).click().perform()
    except Exception:  # noqa: BLE001
        btn.click()


def run(con, liked_box: list) -> str:
    words = random.sample(WORDS, random.choice([1, 2]))
    query = " ".join(words)
    url = ("https://www.linkedin.com/search/results/content/?keywords=" + urllib.parse.quote(query)
           + "&sortBy=%22date_posted%22")
    log(f"=== run (max {MAX_LIKES}{', DRY RUN' if DRY else ''}) search: {query!r}")
    account = load_account()
    d = start_firefox(account, url, wait_for_login=False)
    liked_box.append(("driver", d, account))
    pause(6, 15)
    cur = d.current_url or ""
    if _is_linkedin_login_wall(cur) or not _linkedin_has_session_cookie(d):
        telegram(f"{TITLE}: NOT run", "LinkedIn is not signed in in the Easy Apply Firefox.\nACTION - sign in once (Easy Apply login)")
        return "not signed in"
    if "/search/results/content" not in cur:
        d.get(url); pause(6, 15)
    seen = set()
    liked = 0
    for _ in range(8):
        body = d.execute_script("return document.body.innerText || ''")[:5000]
        m = BLOCK_RE.search(body)
        if m:
            return f"LinkedIn notice: {m.group(0)}"
        for p in d.execute_script(POSTS_JS) or []:
            urn = p["urn"]
            if urn in seen:
                continue
            seen.add(urn)
            txt = " ".join((p.get("text") or "").split())
            if p["pressed"] or p["promoted"] or not KEYWORD_RE.search(txt) or SKIP_RE.search(txt):
                continue
            if con.execute("select 1 from likes where urn=?", (urn,)).fetchone():
                continue
            log(f"  candidate {urn}: {txt[:110]!r}")
            if DRY:
                liked += 1
            else:
                if liked:
                    pause(60, 150)
                click(d, p["btn"])
                pause(2, 4)
                ok = bool(d.execute_script(PRESSED_JS, urn))
                con.execute("insert or ignore into likes (at, urn, query, text, result) values (?,?,?,?,?)",
                            (dt.datetime.now().isoformat(timespec="seconds"), urn, query, txt[:500],
                             "liked" if ok else "not confirmed"))
                con.commit()
                if not ok:
                    log(f"  like NOT confirmed on {urn} - stopping")
                    liked_box.append(("liked", liked))
                    return "like not confirmed"
                liked += 1
                log(f"  LIKED {urn}")
            liked_box.append(("liked", liked))
            if liked >= MAX_LIKES:
                return ""
        d.execute_script("window.scrollBy({top: arguments[0], behavior: 'smooth'});", random.randint(500, 900))
        pause(3, 7)
    return ""


def main() -> int:
    con = db()
    box: list = []

    def _alarm(*_):
        raise HardStop()
    signal.signal(signal.SIGALRM, _alarm)
    signal.alarm(HARD_STOP_SECONDS)
    stop, rc = "", 0
    try:
        stop = run(con, box)
    except HardStop:
        stop = "hard stop (5 min) reached"
    except Exception as e:  # noqa: BLE001
        stop = f"error: {type(e).__name__}: {str(e)[:150]}"
        rc = 1
    finally:
        signal.alarm(0)
        for item in box:
            if item[0] == "driver":
                try:
                    close_automation_firefox(item[2], item[1])
                except Exception:  # noqa: BLE001
                    pass
    liked = max([x[1] for x in box if x[0] == "liked"] or [0])
    log(f"DONE: {liked} like(s)" + (f"; stopped: {stop}" if stop else ""))
    if DRY or stop == "not signed in":
        return rc
    if rc:
        telegram(f"{TITLE}: FAILED", f"{liked} like(s); {stop}\nACTION - see Firefox LinkedIn_JobsAutomation_Sandeep_79/logs/like_founder_posts.log")
    elif stop and stop.startswith("LinkedIn notice"):
        telegram(f"{TITLE}: STOPPED", f"{liked} like(s); {stop}\nACTION - check the LinkedIn account")
    else:
        telegram(TITLE, f"{liked} like(s) - " + ("OK" if not stop else stop))
    return rc


if __name__ == "__main__":
    sys.exit(main())
