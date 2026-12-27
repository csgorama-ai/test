#!/usr/bin/env python3
"""ONE appreciation comment a day on @soul__n__souk (designer: handmade jewellery, handmade articles, corporate gifts),
user 2026-12-24. Posted by jain35 (Firefox profile shared/firefox_profile_jain35, the PlacementHub lane).

Each run: open the profile, take the newest post / reel not commented yet (data/designer.db), read its caption and
picture, ask Kimi (DeepInfra, vision) for a short, warm comment that appreciates the item that is shown, post it with
the comment suite's own code (key-by-key typing), record it, close the browser. Never two comments on one post, never
more than one comment a day. No links, no hashtags, no promotion. Human pace (6-15 s page loads, 60-150 s rule).
Stories cannot take comments (a story reply is a private message), so stories are not used.
    python3 comment_designer.py [--dry-run]     # dry run: writes the comment, does not post it
"""
from __future__ import annotations
import datetime as dt, json, os, random, re, sqlite3, sys, time, urllib.request
from pathlib import Path

HERE = Path(__file__).resolve().parent
# 2026-12-26 (user): same daily pattern for @suneelcoach (Suneel Agarwal, communication-skills coach): --target suneelcoach
TARGETS = {
    "soul__n__souk": {"db": "designer.db", "title": "Designer comment (@soul__n__souk)",
        "about": "a small designer brand that makes handmade jewellery, handmade articles and corporate gifts",
        "focus": "sincerely appreciate the item that is shown or highlighted (name what it is and one specific detail: "
                 "colour, material, craft, finish, design, packaging...). Warm, natural, like a real customer or admirer",
        "extra": "no questions about price"},
    "suneelcoach": {"db": "suneelcoach.db", "title": "Daily comment (@suneelcoach)",
        "about": "Suneel Agarwal, a coach for communication skills, executive presence, listening and leadership",
        "focus": "respond to the idea, tip or message of THIS post: name the point it makes and why it is useful "
                 "(for students, professionals or leaders). Warm, thoughtful, like a reader who learned something",
        "extra": "no flattery-only comments, no questions asking for his services"},
}
_t = sys.argv[sys.argv.index("--target") + 1] if "--target" in sys.argv else "soul__n__souk"
if _t not in TARGETS:
    raise SystemExit(f"unknown --target {_t}; known: {', '.join(TARGETS)}")
TARGET, CFG = _t, TARGETS[_t]
DRY = "--dry-run" in sys.argv
DB = HERE / "data" / CFG["db"]
LOGS = HERE / "logs"
LOCK = Path("/Volumes/Seagate/Claudes/shared/ig_run.lock")
KEY_FILE = Path("/Volumes/Seagate/Claudes/KimiStudio/keys/deepinfra.json")
SUITE = Path("/Volumes/Seagate/Claudes/Instagram_College_Comments/src")
LOG = LOGS / f"{'designer' if TARGET == 'soul__n__souk' else TARGET}_{time.strftime('%Y%m%d_%H%M%S')}.log"

os.environ["COLLEGE_BROWSER"] = "brave"                 # jain35 lane (Mac Firefox), same as college_suite.py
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


def db():
    DB.parent.mkdir(exist_ok=True)
    con = sqlite3.connect(DB)
    con.execute("create table if not exists comments(id integer primary key, at text, day text, post text unique, "
                "comment text, status text)")
    return con


def ask_kimi(caption: str, image_url: str) -> str:
    k = json.load(open(KEY_FILE))
    prompt = (
        f"You write ONE short Instagram comment under a post of {CFG['about']}. Look at the picture and the caption and "
        f"{CFG['focus']}; 12-30 words; at most one emoji; "
        f"English; no hashtags, no @mentions, no links, no promotion of anything, {CFG['extra']}, do not "
        "invent details you cannot see. Output ONLY the comment text.\n\n"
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


def main() -> int:
    con = db()
    today = dt.date.today().isoformat()
    if not DRY and con.execute("select 1 from comments where day=? and status='posted'", (today,)).fetchone():
        log("already commented today - nothing to do"); return 0
    try:
        os.kill(int(LOCK.read_text().strip()), 0)
        log("another Instagram run holds the lock - not run"); return 0
    except Exception:
        pass
    LOCK.write_text(str(os.getpid()))
    driver = None
    try:
        import college_suite as cs
        from ig_human_pace import pace_action
        driver = cs.get_browser_for_task()
        if not driver:
            telegram(f"{CFG['title']}: NOT run", "jain35 Firefox / Instagram session not ready.\n"
                     "ACTION - check the jain35 Instagram login"); return 1
        me = cs.get_logged_in_username(driver)
        log("logged in as", me)
        driver.get(f"https://www.instagram.com/{TARGET}/"); time.sleep(random.uniform(8, 14))
        links = cs.ig_get_post_links(driver)
        done = {r[0] for r in con.execute("select post from comments where status in ('posted','skipped')")}
        todo = [u for u in links if u.split("?")[0] not in done]
        log(f"{len(links)} post(s) on the profile, {len(todo)} not commented yet")
        if not todo:
            log("no new post to comment on today"); return 0
        for post in todo[:3]:                       # newest first; skip posts that do not allow comments
            post = post.split("?")[0]
            driver.get(post); time.sleep(random.uniform(8, 14))
            caption = cs.ig_get_post_caption(driver) or ""
            image = driver.execute_script("const m = document.querySelector('meta[property=\"og:image\"]'); return m ? m.content : '';") or ""
            if not driver.execute_script("return !!document.querySelector('textarea[aria-label*=\"omment\"], textarea[placeholder*=\"omment\"], svg[aria-label=\"Comment\"]')"):
                log(f"comments not possible on {post} - next post")
                con.execute("insert or ignore into comments(at, day, post, comment, status) values (?,?,?,?,?)",
                            (dt.datetime.now().isoformat(timespec="seconds"), today, post, "", "skipped")); con.commit()
                continue
            text = ask_kimi(caption, image)
            log(f"post {post}\n   caption: {caption[:120]!r}\n   comment: {text}")
            if not 5 <= len(text.split()) <= 45:
                log("comment length out of range - not posted"); return 1
            if DRY:
                log("DRY RUN - not posted"); return 0
            pace_action("comment")
            ok = cs.ig_post_comment(driver, text, TARGET, 1)
            con.execute("insert or replace into comments(at, day, post, comment, status) values (?,?,?,?,?)",
                        (dt.datetime.now().isoformat(timespec="seconds"), today, post, text, "posted" if ok else "failed"))
            con.commit()
            log("POSTED" if ok else "comment NOT posted")
            link = post
            if ok:                                  # 2026-12-26: direct link to our comment when Instagram shows it
                try:
                    link = cs.find_my_comment_url(driver, me, text) or post
                except Exception:
                    pass
            telegram(CFG["title"], ("Posted: " if ok else "FAILED: ") + f"{text}\n{link}")
            return 0 if ok else 1
        log("no post in the newest 3 takes comments today"); return 0
    finally:
        try:
            if LOCK.read_text().strip() == str(os.getpid()):
                LOCK.unlink()
        except Exception:
            pass
        os.system('pkill -f -- "-profile /Volumes/Seagate/Claudes/shared/firefox_profile_jain35" 2>/dev/null')


if __name__ == "__main__":
    sys.exit(main())
