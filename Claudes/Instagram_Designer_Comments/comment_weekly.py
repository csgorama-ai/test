#!/usr/bin/env python3
"""WEEKLY: one comment per account on the people / small businesses in weekly_accounts.txt (user 2026-12-24; the list
Sandeep sent on Telegram = the Instagram_Automation list). Posted by jain35 (Firefox lane, like comment_designer.py).

For each account: open the profile, take the newest post / reel not commented yet (data/weekly.db), read caption +
picture, Kimi (DeepInfra, vision) writes a short warm comment about what the post shows, post it, record it.
At most ONE comment per account per ISO week. Accounts that are private, empty or do not allow comments are skipped.
Human pace: 6-15 s page loads, 60-150 s between comments (ig_human_pace). Stories cannot take comments (a reply is a
private message), so stories are not used. Telegram summary at the end.
    python3 comment_weekly.py [--dry-run] [--only handle]
"""
from __future__ import annotations
import datetime as dt, json, os, random, re, sqlite3, sys, time, urllib.request
from pathlib import Path

HERE = Path(__file__).resolve().parent
ACCOUNTS = HERE / "weekly_accounts.txt"
DRY = "--dry-run" in sys.argv
ONLY = sys.argv[sys.argv.index("--only") + 1].lower() if "--only" in sys.argv else ""
DB = HERE / "data" / "weekly.db"
LOGS = HERE / "logs"
LOCK = Path("/Volumes/Seagate/Claudes/shared/ig_run.lock")
KEY_FILE = Path("/Volumes/Seagate/Claudes/KimiStudio/keys/deepinfra.json")
SUITE = Path("/Volumes/Seagate/Claudes/Instagram_College_Comments/src")
LOG = LOGS / f"weekly_{time.strftime('%Y%m%d_%H%M%S')}.log"

os.environ["COLLEGE_BROWSER"] = "brave"                 # jain35 lane (Mac Firefox)
os.environ["COLLEGE_RUN_SETTINGS"] = "run_settings.json"
sys.path.insert(0, str(SUITE))


def log(*a):
    line = time.strftime("%H:%M:%S ") + " ".join(str(x) for x in a)
    print(line, flush=True)
    LOGS.mkdir(exist_ok=True)
    with open(LOG, "a", encoding="utf-8") as f:
        f.write(line + "\n")


def telegram(title, body):
    try:
        sys.path.insert(0, "/Volumes/Seagate/Claudes/shared")
        from ntfy_gate import _telegram
        _telegram(title, body)
    except Exception as e:  # noqa: BLE001
        log("Telegram not sent:", e)


def week_id(d: dt.date) -> str:
    y, w, _ = d.isocalendar()
    return f"{y}-W{w:02d}"


def db():
    DB.parent.mkdir(exist_ok=True)
    con = sqlite3.connect(DB)
    con.execute("create table if not exists comments(id integer primary key, at text, week text, account text, "
                "post text, comment text, status text, unique(post))")
    return con


def ask_kimi(account: str, caption: str, image_url: str) -> str:
    k = json.load(open(KEY_FILE))
    prompt = (
        f"You write ONE short Instagram comment from a friendly acquaintance under a post of @{account}. Look at the "
        "picture and the caption and react warmly and specifically to what the post shows (the person, the moment, "
        "the place, the product, the food, the photo or the craft) - mention one concrete detail you can actually "
        "see or read. Natural and kind, like a real friend; 20-56 words (2-3 sentences; user 2026-12-30: twice as long as before); at most one emoji; English; no hashtags, no "
        "@mentions, no links, no promotion, no questions about price. If the post is sad (loss, illness, tribute) "
        "write a short respectful line instead. Do not invent details. Output ONLY the comment text.\n\n"
        f"Caption: {caption[:800] or '(no caption)'}")
    content = [{"type": "text", "text": prompt}]
    if image_url:
        content.append({"type": "image_url", "image_url": {"url": image_url}})
    body = json.dumps({"model": k["model"], "max_tokens": 4000, "temperature": 0.8,
                       "messages": [{"role": "user", "content": content}]}).encode()
    req = urllib.request.Request(k["api_url"], data=body, headers={"Authorization": "Bearer " + k["api_key"],
                                                                   "Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=180) as r:
        txt = json.load(r)["choices"][0]["message"]["content"] or ""
    txt = re.sub(r"<think>.*?</think>", "", txt, flags=re.S).strip().strip('"“”')
    txt = re.sub(r"#\w+|@\w+|https?://\S+", "", txt).strip()
    return re.sub(r"\s+", " ", txt)


def one_account(cs, pace_action, driver, con, account: str, week: str) -> tuple[str, str]:
    """Returns (status, detail): posted / failed / skipped / done_this_week / dry."""
    if con.execute("select 1 from comments where account=? and week=? and status='posted'", (account, week)).fetchone():
        return "done_this_week", ""
    driver.get(f"https://www.instagram.com/{account}/"); time.sleep(random.uniform(8, 14))
    links = [u.split("?")[0] for u in cs.ig_get_post_links(driver)]
    if not links:
        return "skipped", "no posts visible (private, empty or not loaded)"
    done = {r[0] for r in con.execute("select post from comments where status in ('posted','skipped')")}
    todo = [u for u in links if u not in done]
    if not todo:
        return "skipped", "every recent post already commented"
    for post in todo[:3]:
        driver.get(post); time.sleep(random.uniform(8, 14))
        if not driver.execute_script("return !!document.querySelector('textarea[aria-label*=\"omment\"], "
                                     "textarea[placeholder*=\"omment\"], svg[aria-label=\"Comment\"]')"):
            con.execute("insert or ignore into comments(at, week, account, post, comment, status) values (?,?,?,?,?,?)",
                        (dt.datetime.now().isoformat(timespec="seconds"), week, account, post, "", "skipped"))
            con.commit()
            continue
        caption = cs.ig_get_post_caption(driver) or ""
        image = driver.execute_script("const m = document.querySelector('meta[property=\"og:image\"]'); "
                                      "return m ? m.content : '';") or ""
        text = ask_kimi(account, caption, image)
        log(f"   {post}\n      caption: {caption[:100]!r}\n      comment: {text}")
        if not 12 <= len(text.split()) <= 70:   # 2026-12-30: doubled (was 4-40)
            return "failed", "comment length out of range"
        if DRY:
            return "dry", text
        pace_action("comment")                                   # 60-150 s since the previous comment
        ok = cs.ig_post_comment(driver, text, account, 1)
        con.execute("insert or replace into comments(at, week, account, post, comment, status) values (?,?,?,?,?,?)",
                    (dt.datetime.now().isoformat(timespec="seconds"), week, account, post, text,
                     "posted" if ok else "failed"))
        con.commit()
        return ("posted", text) if ok else ("failed", "comment not posted")
    return "skipped", "comments not possible on the newest posts"


def main() -> int:
    accounts = [a.strip().lstrip("@").lower() for a in ACCOUNTS.read_text().split() if a.strip()]
    if ONLY:
        accounts = [a for a in accounts if a == ONLY]
    week = week_id(dt.date.today())
    con = db()
    try:
        os.kill(int(LOCK.read_text().strip()), 0)
        log("another Instagram run holds the lock - not run"); return 0
    except Exception:
        pass
    LOCK.write_text(str(os.getpid()))
    res = {}
    try:
        import college_suite as cs
        from ig_human_pace import pace_action
        driver = cs.get_browser_for_task()
        if not driver:
            telegram("Weekly Instagram comments: NOT run", "jain35 Firefox / Instagram session not ready.\n"
                     "ACTION - check the jain35 Instagram login"); return 1
        log(f"logged in as {cs.get_logged_in_username(driver)} | week {week} | {len(accounts)} account(s)"
            + (" | DRY RUN" if DRY else ""))
        for n, acc in enumerate(accounts, 1):
            log(f"[{n}/{len(accounts)}] @{acc}")
            try:
                st, detail = one_account(cs, pace_action, driver, con, acc, week)
            except Exception as e:  # noqa: BLE001
                st, detail = "failed", str(e).splitlines()[0][:100]
            res[acc] = (st, detail)
            log(f"   {st}{': ' + detail if detail and st != 'posted' else ''}")
            if "block" in detail.lower():
                break
        posted = [a for a, (s, _) in res.items() if s == "posted"]
        other = [f"@{a}: {s}" for a, (s, _) in res.items() if s not in ("posted", "done_this_week", "dry")]
        if not DRY:
            telegram(f"Weekly Instagram comments {week}",
                     f"Posted on {len(posted)} of {len(accounts)} account(s)."
                     + (f"\nNot posted: {'; '.join(other)}" if other else ""))
        log(f"DONE: posted {len(posted)}, " + "; ".join(f"{a}={s}" for a, (s, _) in res.items()))
        return 0
    finally:
        try:
            if LOCK.read_text().strip() == str(os.getpid()):
                LOCK.unlink()
        except Exception:
            pass
        os.system('pkill -f -- "-profile /Volumes/Seagate/Claudes/shared/firefox_profile_jain35" 2>/dev/null')


if __name__ == "__main__":
    sys.exit(main())
