#!/usr/bin/env python3
"""Find INVESTORS on X (user 2026-12-31) - for Sandeep's startup funding outreach.

How: X's own People search (logged-in @bangles65 Firefox, port 2830) for every combination of an investor TERM and
a PLACE (plus each term alone). The People results already show name, @handle and bio, so profiles are not opened.
DeepSeek then reads the bios (25 per call) and decides: investor or not, the kind (angel / VC / fund / family office
/ accelerator ...), focus, location, confidence. Result: Database/x_investors.db and Database/x_investors.csv.
Google is not used: X's People search gives the bio at once, and Google blocks the home IP (it would need the hotspot).

Human pace: the search is typed into X's search box key by key, then the People tab; 3-5 slow screens per search;
20-40 s between searches; Firefox closed for 10 min every 30 min. ANY X warning stops the run (Telegram).
Resume-safe: finished searches are remembered, a new run continues with the next one.

    python3 x_find_investors.py [--max-searches N] [--until HH:MM] [--classify-only] [--status]
"""
from __future__ import annotations

import csv
import datetime as dt
import json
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

DB = os.path.join(lf.ROOT_DIR, "Database", "x_investors.db")
CSV = os.path.join(lf.ROOT_DIR, "Database", "x_investors.csv")
LOG = os.path.join(lf.LOGS_DIR, f"x_find_investors_{time.strftime('%Y%m%d_%H%M')}.log")
PROFILE = os.path.join(lf.ROOT_DIR, "firefox_profile")
SESSION_S, BREAK_S = 30 * 60, 10 * 60

TERMS = ["angel investor", "venture capitalist", "VC partner", "general partner", "managing partner venture",
         "seed investor", "pre-seed investor", "early stage investor", "micro VC", "solo GP", "family office",
         "limited partner LP", "angel syndicate", "startup investor", "impact investor", "edtech investor",
         "HR tech investor", "SaaS investor", "AI investor", "deep tech investor", "investing in founders",
         "venture scout", "operator angel", "accelerator partner", "investment director startups"]
PLACES = ["", "India", "Bengaluru", "Mumbai", "Delhi", "Gurugram", "Pune", "Hyderabad", "Chennai",
          "Singapore", "Dubai", "London", "San Francisco", "New York"]

USERS_JS = r"""
// 2026-12-31: X removed its data-testid labels - a result row is the largest block around ONE Follow button
const main = document.querySelector('main') || document.body;
const isFollow = b => /^(Follow|Following|Follow back|Pending)$/i.test((b.innerText || '').trim());
const out = [], seen = new Set();
for (const b of [...main.querySelectorAll('button, [role=button]')].filter(isFollow)) {
  let row = b;
  while (row.parentElement && row.parentElement !== main &&
         [...row.parentElement.querySelectorAll('button, [role=button]')].filter(isFollow).length === 1) row = row.parentElement;
  const lines = (row.innerText || '').split('\n').map(x => x.trim()).filter(Boolean);
  const hi = lines.findIndex(x => /^@[A-Za-z0-9_]{1,15}$/.test(x));
  if (hi < 0) continue;
  const handle = lines[hi].slice(1);
  if (seen.has(handle.toLowerCase())) continue;
  seen.add(handle.toLowerCase());
  const bio = lines.slice(hi + 1).filter(x => !/^(Follow|Following|Follow back|Pending|Follows you|Click to Follow.*)$/i.test(x)).join(' ');
  const verified = !!row.querySelector('svg[aria-label*="erified"], [aria-label*="Verified"]');
  out.push({handle, name: hi > 0 ? lines[hi - 1] : '', bio, verified});
}
return out;"""
SEARCH_BOX_JS = """return document.querySelector('input[data-testid="SearchBox_Search_Input"]')
    || document.querySelector('input[aria-label="Search query"]') || document.querySelector('input[placeholder="Search"]');"""


def log(*a):
    line = time.strftime("%H:%M:%S ") + " ".join(str(x) for x in a)
    print(line, flush=True)
    with open(LOG, "a", encoding="utf-8") as f:
        f.write(line + "\n")


def db():
    os.makedirs(os.path.dirname(DB), exist_ok=True)
    c = sqlite3.connect(DB)
    c.execute("create table if not exists queries (id integer primary key, query text unique, status text default 'pending', "
              "found integer default 0, new integer default 0, at text)")
    c.execute("create table if not exists accounts (handle text primary key, name text, bio text, verified integer, "
              "first_query text, seen integer default 1, first_at text, is_investor text, kind text, focus text, "
              "location text, confidence text, reason text, classified_at text)")
    for t in TERMS:
        for p in PLACES:
            c.execute("insert or ignore into queries (query) values (?)", (f"{t} {p}".strip(),))
    c.commit()
    return c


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


def people_search(d, q) -> bool:
    """Type the search into X's search box (key by key), Enter, then the People tab."""
    from selenium.webdriver.common.keys import Keys
    from selenium.webdriver.common.action_chains import ActionChains
    box = d.execute_script(SEARCH_BOX_JS)
    if not box:
        lf.goto(d, "https://x.com/explore")
        box = d.execute_script(SEARCH_BOX_JS)
    if not box:
        return False
    ActionChains(d).move_to_element(box).pause(random.uniform(0.4, 1.0)).click().perform()
    lf.pause(0.8, 1.5)
    box.send_keys(Keys.COMMAND, "a"); box.send_keys(Keys.DELETE)
    for ch in q:
        box.send_keys(ch)
        time.sleep(random.uniform(0.06, 0.14))
    lf.pause(0.8, 1.8)
    box.send_keys(Keys.ENTER)
    lf.pause(6, 12)
    tab = d.execute_script("""return [...document.querySelectorAll('a[role="tab"], a[href*="f=user"]')]
        .find(a => /people/i.test(a.innerText || '') || /f=user/.test(a.getAttribute('href') || '')) || null;""")
    if not tab:
        return False
    lf.pause(0.6, 1.8)
    ActionChains(d).move_to_element(tab).pause(random.uniform(0.3, 0.8)).click().perform()
    lf.pause(6, 12)
    return "f=user" in (d.current_url or "")


def collect(d, con, q) -> tuple[int, int]:
    seen, new = set(), 0
    for _ in range(random.randint(3, 5)):
        for u in d.execute_script(USERS_JS) or []:
            h = u["handle"]
            if h.lower() in seen or h.lower() == lf.ACCOUNT:
                continue
            seen.add(h.lower())
            cur = con.execute("update accounts set seen = seen + 1 where lower(handle) = lower(?)", (h,))
            if cur.rowcount == 0:
                con.execute("insert into accounts (handle, name, bio, verified, first_query, first_at) values (?,?,?,?,?,?)",
                            (h, u["name"][:120], u["bio"][:600], 1 if u["verified"] else 0, q,
                             dt.datetime.now().isoformat(timespec="seconds")))
                new += 1
        con.commit()
        d.execute_script("window.scrollBy({top: arguments[0], behavior: 'smooth'});", random.randint(600, 900))
        lf.pause(4, 8)
    return len(seen), new


CLASSIFY_PROMPT = (
    "Below are X (Twitter) accounts with their bio. For EACH account decide if it is an INVESTOR who could fund an "
    "early-stage startup: angel investor, VC (partner, principal, associate), seed / pre-seed / micro VC fund, family "
    "office, angel network or syndicate, accelerator / incubator that invests, corporate VC, impact investor. "
    "NOT investors: founders who only raise money, journalists, recruiters, coaches, stock / crypto traders, "
    "financial advisers for retail, bots, news pages.\n"
    "Answer ONLY a JSON object: {\"<handle>\": {\"investor\": \"yes|no|maybe\", \"kind\": \"angel|vc|fund|family office|"
    "syndicate|accelerator|cvc|impact|other\", \"focus\": \"<sectors / stage, max 8 words>\", \"location\": \"<city/country "
    "or ''>\", \"confidence\": \"high|medium|low\", \"reason\": \"<max 10 words>\"}, ...}\n\nAccounts:\n")


def classify(con) -> int:
    import reply_to_mps as R
    client, model = R.deepseek()
    done = 0
    while True:
        rows = con.execute("select handle, name, bio from accounts where classified_at is null limit 25").fetchall()
        if not rows:
            break
        text = "\n".join(f"@{h} | {n} | {b.replace(chr(10), ' ')[:400]}" for h, n, b in rows)
        try:
            r = client.chat.completions.create(model=model, temperature=0, max_tokens=4000,
                                               messages=[{"role": "user", "content": CLASSIFY_PROMPT + text}])
            raw = r.choices[0].message.content or ""
            data = json.loads(re.search(r"\{.*\}", raw, re.S).group(0))
        except Exception as e:  # noqa: BLE001
            log(f"   DeepSeek error ({str(e)[:80]}) - classification paused")
            break
        now = dt.datetime.now().isoformat(timespec="seconds")
        lower = {k.lstrip("@").lower(): v for k, v in data.items()}
        for h, _n, _b in rows:
            v = lower.get(h.lower()) or {}
            con.execute("update accounts set is_investor=?, kind=?, focus=?, location=?, confidence=?, reason=?, "
                        "classified_at=? where handle=?",
                        (v.get("investor", "unknown"), v.get("kind", ""), v.get("focus", ""), v.get("location", ""),
                         v.get("confidence", ""), v.get("reason", ""), now, h))
        con.commit()
        done += len(rows)
        time.sleep(1)
    return done


def export(con) -> int:
    rows = con.execute("select handle, name, kind, focus, location, confidence, verified, bio, reason, first_query, seen "
                       "from accounts where is_investor in ('yes','maybe') order by is_investor desc, "
                       "case confidence when 'high' then 0 when 'medium' then 1 else 2 end, seen desc").fetchall()
    with open(CSV, "w", encoding="utf-8-sig", newline="") as f:
        w = csv.writer(f)
        w.writerow(["handle", "profile", "name", "kind", "focus", "location", "confidence", "verified", "bio", "reason",
                    "found by search", "seen in searches"])
        for h, n, k, fo, lo, co, ve, b, re_, q, s in rows:
            w.writerow([f"@{h}", f"https://x.com/{h}", n, k, fo, lo, co, "yes" if ve else "", b, re_, q, s])
    return len(rows)


def status(con) -> str:
    q = dict(con.execute("select status, count(*) from queries group by 1").fetchall())
    a = con.execute("select count(*) from accounts").fetchone()[0]
    inv = dict(con.execute("select is_investor, count(*) from accounts where classified_at is not null group by 1").fetchall())
    return (f"searches done {q.get('done', 0)} / {sum(q.values())}; accounts found {a}; "
            f"investors yes {inv.get('yes', 0)}, maybe {inv.get('maybe', 0)}, no {inv.get('no', 0)}")


def main() -> int:
    con = db()
    if "--status" in sys.argv:
        print(status(con)); return 0
    if "--classify-only" in sys.argv:
        n = classify(con); log(f"classified {n}; {export(con)} investors in {CSV}"); print(status(con)); return 0
    max_s = int(sys.argv[sys.argv.index("--max-searches") + 1]) if "--max-searches" in sys.argv else 10 ** 6
    until = sys.argv[sys.argv.index("--until") + 1] if "--until" in sys.argv else ""
    end_ts = None
    if until:
        h, m = map(int, until.split(":"))
        e = dt.datetime.now().replace(hour=h, minute=m, second=0, microsecond=0)
        if e <= dt.datetime.now():
            e += dt.timedelta(days=1)
        end_ts = e.timestamp()
    t0 = time.time()
    lf.telegram("X investor finder started (@bangles65)", f"People search on X, human pace. {status(con)}"
                + (f". Stops by {until}." if until else ""))
    d = open_browser()
    if d is None:
        lf.telegram("X investor finder NOT started", "The @bangles65 Firefox did not open or is not signed in."); return 1
    session_start, n, stop, last_report = time.time(), 0, "", time.time()
    try:
        while n < max_s:
            if end_ts and time.time() > end_ts - 120:
                stop = f"time window ends {until}"; break
            # 2026-12-31: each term ALONE first (People search narrows a lot when a place is added), then term + place
            row = con.execute("select id, query from queries where status != 'done' order by "
                              "case when query in (%s) then 0 else 1 end, id limit 1" % ",".join("?" * len(TERMS)), TERMS).fetchone()
            if not row:
                break
            qid, q = row
            if time.time() - session_start >= SESSION_S:
                log(f"--- 30 min session over: Firefox closed for a {BREAK_S // 60}-min break")
                close_browser(d); time.sleep(BREAK_S)
                if end_ts and time.time() > end_ts - 300:
                    stop = f"time window ends {until}"; d = None; break
                d = open_browser()
                if d is None:
                    stop = "Firefox did not reopen after the break"; break
                session_start = time.time()
            log(f"[{qid}] search: {q}")
            try:
                if not people_search(d, q):
                    log("   People tab not reached - opening the People search directly")
                    lf.goto(d, "https://x.com/search?q=" + __import__("urllib.parse").parse.quote(q) + "&src=typed_query&f=user")
                w = lf.blocked(d)
                if w:
                    stop = "X warning: " + w; break
                found, new = collect(d, con, q)
            except Exception as e:  # noqa: BLE001
                log(f"   error: {str(e).splitlines()[0][:100]} - reopening Firefox")
                close_browser(d); lf.pause(20, 40); d = open_browser(); session_start = time.time()
                if d is None:
                    stop = "Firefox could not be reopened"; break
                continue
            w = lf.blocked(d)
            if w:
                stop = "X warning: " + w; break
            con.execute("update queries set status='done', found=?, new=?, at=? where id=?",
                        (found, new, dt.datetime.now().isoformat(timespec="seconds"), qid))
            con.commit()
            n += 1
            log(f"   {found} account(s), {new} new")
            if time.time() - last_report >= 3600:
                classify(con)
                lf.telegram("X investor finder - progress", status(con)); last_report = time.time()
            lf.pause(20, 40)
    finally:
        if d is not None:
            close_browser(d)
        classify(con)
        k = export(con)
        lf.telegram("X investor finder STOPPED" if stop and not stop.startswith("time window") else "X investor finder - run over",
                    f"{n} search(es) this run, {(time.time() - t0) / 60:.0f} min. {status(con)}. "
                    f"{k} investor(s) (yes / maybe) in Database/x_investors.csv.{(' Reason: ' + stop) if stop else ''}")
        log(f"DONE: {n} searches. {status(con)}. {k} in CSV.{(' ' + stop) if stop else ''}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
