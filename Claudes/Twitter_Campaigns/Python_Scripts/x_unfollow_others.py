#!/usr/bin/env python3
"""Unfollow everyone @bangles65 follows who is NOT on the investor list (user 2026-12-31), human pace.

Goal: the home feed should be driven by investor accounts, so news channels, politicians, YouTubers etc. go.

KEEP (never unfollowed): every account in Database/x_investors.db rated investor 'yes' or 'maybe', plus every handle
in Database/x_unfollow_keep.txt (one per line, # comments allowed - add anyone else you want to keep).

Step 1 SCAN  : opens x.com/bangles65/following, scrolls slowly, stores handle + name + bio of everyone followed in
               Database/x_following.db (table following). Done once; --rescan repeats it (new accounts are added).
Step 2 FEED SAMPLE: scrolls the home 'Following' tab ~70 screens and counts posts per account (column feed_count).
Step 3 UNFOLLOW: accounts not in KEEP, biggest posters in the feed first, then by bio guess: news / media / politics / party / YouTube / meme / sports accounts first, then
               the rest in the order X lists them. Each account: open the profile (6-15 s), short look (3-6 s), click
               its "Following @handle" button, click "Unfollow" in the confirmation, check it turned into "Follow",
               then a 60-80 s pause (your 60 s minimum). Firefox is closed for a 5-min break every 40 min. ANY X warning stops the run;
               two unfollows in a row not confirmed also stop it. Telegram: start, every hour, end.
Resume-safe: a new run (daily) continues with the accounts not yet unfollowed.

    python3 x_unfollow_others.py [--max N] [--until HH:MM] [--scan-only] [--rescan] [--dry-run] [--status]

--dry-run / --status never open X: they only read the databases and show what would happen.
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

INV_DB = os.path.join(lf.ROOT_DIR, "Database", "x_investors.db")
DB = os.path.join(lf.ROOT_DIR, "Database", "x_following.db")
KEEP_FILE = os.path.join(lf.ROOT_DIR, "Database", "x_unfollow_keep.txt")
PROFILE = os.path.join(lf.ROOT_DIR, "firefox_profile")
LOG = os.path.join(lf.LOGS_DIR, f"x_unfollow_others_{time.strftime('%Y%m%d_%H%M')}.log")
SESSION_S, BREAK_S = 40 * 60, 5 * 60


def _arg(name, default):
    return sys.argv[sys.argv.index(name) + 1] if name in sys.argv else default


MAX = int(_arg("--max", 10 ** 6))
UNTIL = _arg("--until", "")
SCAN_ONLY, RESCAN, DRY, STATUS = ("--scan-only" in sys.argv, "--rescan" in sys.argv,
                                  "--dry-run" in sys.argv, "--status" in sys.argv)
NO_SAMPLE = "--no-sample" in sys.argv
# Following list is newest first. The marker and everything above it is kept; everything BELOW it is unfollowed.
MARKER = _arg("--marker", "AAPKarnataka").lstrip("@").lower()

# bio words of high-volume accounts; each hit adds to the priority (higher = unfollowed earlier)
NOISY = re.compile(
    r"\b(news|breaking|headlines?|media|journalist|reporter|anchor|editor|channel|tv|live|politic\w*|party|mla|mp|"
    r"minister|bjp|inc|congress|aap|official|govt|government|youtuber|youtube|subscribe|creator|influencer|memes?|"
    r"comedy|cricket|ipl|sports?|football|bollywood|movies?|film|actor|actress|celebrity|gossip|viral|trending|"
    r"updates|daily|astrology|motivation|quotes|jokes|gaming|gamer|streamer)\b", re.I)

SCAN_JS = r"""
const out = [];
const re = /^(following|unfollow) @/i;
const isF = b => re.test((b.getAttribute('aria-label')||'').trim());
const primary = document.querySelector('[data-testid=primaryColumn]') || document.querySelector('main') || document;
const bs = [...primary.querySelectorAll('button, [role=button]')].filter(isF);
for (const b of bs) {
  const handle = b.getAttribute('aria-label').trim().split('@')[1].toLowerCase();
  let node = b;
  while (node.parentElement && [...node.parentElement.querySelectorAll('button, [role=button]')].filter(isF).length === 1) node = node.parentElement;
  out.push({handle: handle, text: (node.innerText || '').slice(0, 600)});
}
return out;"""

PROFILE_JS = r"""
const want = arguments[0].toLowerCase();
const bs = [...document.querySelectorAll('button, [role=button]')].filter(b => b.offsetWidth || b.offsetHeight);
const lab = b => (b.getAttribute('aria-label') || '').trim().toLowerCase();
const f = bs.find(b => lab(b) === 'following @' + want || lab(b) === 'unfollow @' + want);
const notFollowing = bs.some(b => lab(b) === 'follow @' + want || lab(b) === 'follow back @' + want);
const missing = /this account doesn.t exist|account suspended/i.test(document.body.innerText.slice(0, 3000));
return {btn: f || null, notFollowing: notFollowing, missing: missing};"""

CONFIRM_JS = r"""
const bs = [...document.querySelectorAll('button, [role=button]')].filter(b => b.offsetWidth || b.offsetHeight);
return bs.find(b => (b.innerText || '').trim().toLowerCase() === 'unfollow'
                    && (b.closest('[role=dialog]') || b.closest('[role=alertdialog]') || b.closest('[data-testid=sheetDialog]'))) || null;"""


def log(*a):
    line = time.strftime("%H:%M:%S ") + " ".join(str(x) for x in a)
    print(line, flush=True)
    os.makedirs(os.path.dirname(LOG), exist_ok=True)
    with open(LOG, "a", encoding="utf-8") as f:
        f.write(line + "\n")


def db():
    c = sqlite3.connect(DB)
    c.execute("""create table if not exists following (
        handle text primary key, name text, bio text, priority integer, scanned_at text,
        unfollowed_at text, result text)""")
    if "feed_count" not in {r[1] for r in c.execute("pragma table_info(following)")}:
        c.execute("alter table following add column feed_count integer default 0")
    if "position" not in {r[1] for r in c.execute("pragma table_info(following)")}:
        c.execute("alter table following add column position integer")
    c.commit()
    return c


def keep_set() -> set[str]:
    keep: set[str] = set()
    if os.path.isfile(INV_DB):
        ic = sqlite3.connect(INV_DB)
        keep |= {r[0].lower() for r in ic.execute("select handle from accounts where is_investor in ('yes','maybe')")}
        ic.close()
    if os.path.isfile(KEEP_FILE):
        for line in open(KEEP_FILE, encoding="utf-8"):
            line = line.split("#")[0].strip().lstrip("@").lower()
            if line:
                keep.add(line)
    keep.add(lf.ACCOUNT)
    keep.add(MARKER)
    return keep


def priority(text: str) -> int:
    return min(len(set(m.lower() for m in NOISY.findall(text))), 5)


def marker_pos(con):
    r = con.execute("select position from following where lower(handle)=?", (MARKER,)).fetchone()
    return r[0] if r and r[0] is not None else None


def todo(con, keep):
    """Accounts listed below the marker (followed before it), not kept, not done yet.
    Order: most posts in the feed sample first, then bio noise, then oldest follow first."""
    mp = marker_pos(con)
    if mp is None:
        return []
    rows = con.execute("select handle, name, priority, feed_count from following where unfollowed_at is null "
                       "and position > ? order by feed_count desc, priority desc, position desc", (mp,)).fetchall()
    return [r for r in rows if r[0].lower() not in keep]


def status(con, keep):
    n = con.execute("select count(*) from following").fetchone()[0]
    done = con.execute("select count(*) from following where unfollowed_at is not null").fetchone()[0]
    left = todo(con, keep)
    mp = marker_pos(con)
    print(f"marker @{MARKER}: " + (f"position {mp} of {n} (newest = 1)" if mp else "NOT FOUND in the scanned list - nothing will be unfollowed"))
    kept = n - done - len(left)
    print(f"keep list: {len(keep)} handles | scanned: {n} followed accounts | unfollowed so far: {done} | "
          f"kept (investors / keep file): {kept} | still to unfollow: {len(left)}")
    return left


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


def scan(d, con) -> str:
    """Scroll x.com/<me>/following and store everyone. Returns '' or a warning text."""
    lf.goto(d, f"https://x.com/{lf.ACCOUNT}/following")
    w = lf.blocked(d)
    if w:
        return w
    seen_before, still, n_new = con.execute("select count(*) from following").fetchone()[0], 0, 0
    order: dict[str, int] = {}
    while still < 6:
        found = 0
        for item in d.execute_script(SCAN_JS) or []:
            h = item["handle"]
            if h in order:
                continue
            order[h] = len(order) + 1
            found += 1
            lines = [x.strip() for x in item["text"].splitlines() if x.strip()]
            name = lines[0] if lines else ""
            bio = " ".join(x for x in lines[1:] if x.lower() not in ("following", "follows you") and not x.startswith("@"))
            cur = con.execute("insert or ignore into following(handle, name, bio, priority, scanned_at) values (?,?,?,?,?)",
                              (h, name, bio, priority(name + " " + bio), dt.datetime.now().isoformat(timespec="seconds")))
            con.execute("update following set position=? where handle=?", (order[h], h))
            if cur.rowcount:
                n_new += 1
        con.commit()
        still = 0 if found else still + 1
        if len(order) and len(order) % 100 < 6:
            log(f"   scan: {len(order)} accounts so far")
        d.execute_script("window.scrollBy(0, Math.round(window.innerHeight * arguments[0]));", random.uniform(0.6, 0.85))
        lf.pause(3, 7)
        w = lf.blocked(d)
        if w:
            return w
    total = con.execute("select count(*) from following").fetchone()[0]
    log(f"scan done: {len(order)} accounts in the list, {n_new} new, {total} stored (before: {seen_before}); "
        f"marker @{MARKER} " + (f"at position {order[MARKER]}" if MARKER in order else "NOT FOUND"))
    return ""


FEED_JS = r"""
const out = [];
document.querySelectorAll('article').forEach(a => {
  const l = [...a.querySelectorAll('a[href*="/status/"]')].map(x => x.getAttribute('href')).find(h => /^\/[^\/]+\/status\/\d+$/.test(h));
  if (l) { const m = l.split('/'); out.push([m[1].toLowerCase(), m[3]]); }
});
return out;"""


def sample_feed(d, con, screens=70) -> str:
    """Scroll the home 'Following' tab and count posts per account: the real measure of who floods the feed."""
    lf.goto(d, "https://x.com/home")
    w = lf.blocked(d)
    if w:
        return w
    tab = d.execute_script(
        "return [...document.querySelectorAll('[role=tab]')].find(t => (t.innerText||'').trim().toLowerCase() === 'following') || null;")
    if tab:
        tab.click(); lf.pause(4, 7)
    else:
        log("   'Following' tab not found - sampling the feed that is shown")
    posts: dict[str, str] = {}
    for _ in range(screens):
        for h, tid in d.execute_script(FEED_JS) or []:
            posts[tid] = h
        d.execute_script("window.scrollBy(0, Math.round(window.innerHeight * arguments[0]));", random.uniform(0.7, 0.9))
        lf.pause(3, 7)
        w = lf.blocked(d)
        if w:
            return w
    counts: dict[str, int] = {}
    for h in posts.values():
        counts[h] = counts.get(h, 0) + 1
    con.execute("update following set feed_count = 0")
    for h, n in counts.items():
        con.execute("update following set feed_count = ? where handle = ?", (n, h))
    con.commit()
    top = sorted(counts.items(), key=lambda x: -x[1])[:10]
    log(f"feed sample: {len(posts)} posts from {len(counts)} accounts; top: " + ", ".join(f"@{h} {n}" for h, n in top))
    return ""


def unfollow_one(d, handle) -> str:
    """UNFOLLOWED / ALREADY / GONE / NO_BUTTON / NO_CONFIRM / UNCONFIRMED / 'WARNING: ...'"""
    from selenium.webdriver.common.action_chains import ActionChains
    lf.goto(d, f"https://x.com/{handle}")
    w = lf.blocked(d)
    if w:
        return "WARNING: " + w
    lf.pause(3, 6)
    r = d.execute_script(PROFILE_JS, handle) or {}
    if r.get("missing"):
        return "GONE"
    if r.get("notFollowing"):
        return "ALREADY"
    if not r.get("btn"):
        return "NO_BUTTON"
    d.execute_script("arguments[0].scrollIntoView({block: 'center'});", r["btn"])
    lf.pause(0.8, 1.6)
    try:
        ActionChains(d).move_to_element(r["btn"]).pause(random.uniform(0.6, 1.8)).click().perform()
    except Exception:  # noqa: BLE001
        r["btn"].click()
    lf.pause(1.5, 3)
    confirm = d.execute_script(CONFIRM_JS)
    if not confirm:
        return "NO_CONFIRM"
    lf.pause(0.8, 1.8)
    try:
        ActionChains(d).move_to_element(confirm).pause(random.uniform(0.6, 1.8)).click().perform()
    except Exception:  # noqa: BLE001
        confirm.click()
    for _ in range(3):
        lf.pause(2, 3)
        w = lf.blocked(d)
        if w:
            return "WARNING: " + w
        if (d.execute_script(PROFILE_JS, handle) or {}).get("notFollowing"):
            return "UNFOLLOWED"
    return "UNCONFIRMED"


def main() -> int:
    con = db()
    keep = keep_set()
    if len(keep) < 20:
        print(f"[STOP] keep list has only {len(keep)} handles - the investor database looks empty, refusing to run.")
        return 1
    if STATUS or DRY:
        left = status(con, keep)
        if DRY:
            print("next 25 to be unfollowed (priority, handle, name):")
            for h, n, p, fc in left[:25]:
                print(f"  feed {fc} noise {p}  @{h}  {n}")
        return 0

    end_ts = None
    if UNTIL:
        h, m = map(int, UNTIL.split(":"))
        e = dt.datetime.now().replace(hour=h, minute=m, second=0, microsecond=0)
        end_ts = (e if e > dt.datetime.now() else e + dt.timedelta(days=1)).timestamp()
    if subprocess.run(["pgrep", "-f", "x_follow_investors.py|x_find_investors.py|x_investor_likes_special.py"],
                      capture_output=True).returncode == 0:
        print("[STOP] another @bangles65 X job (follow / find / likes) is running - it shares the Firefox. Try later.")
        return 1

    t0 = time.time()
    need_scan = RESCAN or marker_pos(con) is None
    lf.telegram("X unfollow run started (@bangles65)",
                f"{'Scanning the following list, then unfollowing' if need_scan else 'Unfollowing'} accounts that are not "
                f"investors (keep list {len(keep)}), ~2 min apart, 10-min break every 30 min.{(' Ends by ' + UNTIL + '.') if UNTIL else ''}")
    d = open_browser()
    if d is None:
        lf.telegram("X unfollow run NOT started", "The @bangles65 Firefox did not open or is not signed in."); return 1
    counts = {"UNFOLLOWED": 0, "ALREADY": 0, "GONE": 0, "NO_BUTTON": 0, "NO_CONFIRM": 0, "UNCONFIRMED": 0}
    bad_row, stop, last_report, session_start = 0, "", time.time(), time.time()
    rows: list = []
    try:
        if need_scan:
            w = scan(d, con)
            if w:
                stop = "WARNING: " + w; log(f"[STOP] {stop}"); return 0
            if SCAN_ONLY:
                stop = "scan only"; return 0
            lf.pause(15, 30)
        elif SCAN_ONLY:
            stop = "scan only (already scanned, use --rescan)"; return 0
        if not NO_SAMPLE:
            w = sample_feed(d, con)
            if w:
                stop = "WARNING: " + w; log(f"[STOP] {stop}"); return 0
            lf.pause(15, 30)
        if marker_pos(con) is None:
            stop = f"marker @{MARKER} not found in the following list - nothing unfollowed"; log(f"[STOP] {stop}"); return 0
        keep.add(MARKER)
        rows = todo(con, keep)[:MAX]
        log(f"{len(rows)} account(s) to unfollow this run (all below @{MARKER}, position {marker_pos(con)})")
        for i, (handle, name, prio, fc) in enumerate(rows, start=1):
            if handle.lower() in keep:                      # belt and braces
                continue
            if end_ts and time.time() > end_ts - 240:
                stop = f"time window ends {UNTIL}"; break
            if time.time() - session_start >= SESSION_S:
                log(f"--- 30 min session over: Firefox closed for a {BREAK_S // 60}-min break")
                close_browser(d); time.sleep(BREAK_S)
                d = open_browser()
                if d is None:
                    stop = "Firefox did not reopen after the break"; break
                session_start = time.time()
            log(f"[{i}/{len(rows)}] @{handle} ({name}; noise {prio}, feed posts {fc})")
            try:
                res = unfollow_one(d, handle)
            except Exception as e:  # noqa: BLE001
                log(f"   error: {str(e).splitlines()[0][:100]} - reopening Firefox")
                close_browser(d); lf.pause(20, 40); d = open_browser(); session_start = time.time()
                if d is None:
                    stop = "Firefox could not be reopened"; break
                continue
            if res.startswith("WARNING"):
                stop = res; log(f"[STOP] {res}"); break
            counts[res] = counts.get(res, 0) + 1
            if res in ("UNFOLLOWED", "ALREADY", "GONE"):
                con.execute("update following set unfollowed_at=?, result=? where handle=?",
                            (dt.datetime.now().isoformat(timespec="seconds"), res, handle))
                con.commit()
            log(f"   {res}")
            if res in ("UNCONFIRMED", "NO_CONFIRM"):
                bad_row += 1
                if bad_row >= 2:
                    stop = "two unfollows in a row not confirmed (X may be limiting actions, or its page changed)"
                    log(f"[STOP] {stop}"); break
            else:
                bad_row = 0
            if time.time() - last_report >= 3600:
                lf.telegram("X unfollow run - progress", f"{counts['UNFOLLOWED']} unfollowed so far ({i} of {len(rows)} done).")
                last_report = time.time()
            if res in ("UNFOLLOWED", "UNCONFIRMED", "NO_CONFIRM"):
                lf.pause(60, 80)
            else:
                lf.pause(8, 14)
    finally:
        try:
            close_browser(d)
        except Exception:  # noqa: BLE001
            pass
        left = len(todo(con, keep))
        summary = (f"@bangles65: {counts['UNFOLLOWED']} unfollowed, {counts['ALREADY']} were not followed, "
                   f"{counts['GONE']} gone, {counts['NO_BUTTON']} without a button, {counts['NO_CONFIRM'] + counts['UNCONFIRMED']} "
                   f"not confirmed. {left} left to unfollow. {(time.time() - t0) / 60:.0f} min.")
        quiet = stop.startswith(("time window", "scan only"))
        lf.telegram("X unfollow run STOPPED" if stop and not quiet else "X unfollow run - done",
                    summary + (f"\nReason: {stop}" if stop else ""))
        log("DONE: " + summary + (f" STOP: {stop}" if stop else ""))
    return 0


if __name__ == "__main__":
    sys.exit(main())
