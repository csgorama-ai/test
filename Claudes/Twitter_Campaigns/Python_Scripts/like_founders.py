#!/usr/bin/env python3
"""@bangles65 likes up to 3 posts a day about builders, founders, investors, funding and grants (user 2026-12-26),
and replies to each liked post with ONE short appreciative DeepSeek comment (60-150 s apart).

One run a day (night). 2026-12-28: search X (Top tab) for ONE keyword of Sandeep's list config/x_com_search_keywords.txt
(177 keywords, the next one each day from 28 Dec) and like the TOP results (user
2026-12-27: trust the search, no own keyword check); skip ads, replies, already-liked posts and anything liked before
(Database/bangles_likes.db), and like at most --max (default 3). Human pace: 6-15 s page loads, 3-7 s scrolls,
0.6-1.8 s before a click, 60-150 s between likes. A like counts only when X shows the post as "Liked"; one unconfirmed
like goes on to the next post (2026-12-28). Same Firefox session as the MP replies (profile Twitter_Campaigns/firefox_profile, port 2830).
    python3 like_founders.py [--max 3] [--dry-run]     # dry run: finds the posts, likes nothing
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
import urllib.parse

from campaign_paths import ROOT_DIR, LOGS_DIR
import x_poster

ACCOUNT = "bangles65"
DRY = "--dry-run" in sys.argv
MAX_LIKES = int(sys.argv[sys.argv.index("--max") + 1]) if "--max" in sys.argv else 3
# 2026-12-30 (user): 6 likes a day, but the DeepSeek replies stay at 3 (under the first 3 liked posts)
MAX_REPLIES = int(sys.argv[sys.argv.index("--max-replies") + 1]) if "--max-replies" in sys.argv else 3
DB = os.path.join(ROOT_DIR, "Database", "bangles_likes.db")
LOG = os.path.join(LOGS_DIR, "like_founders.log")

# Search groups (one per day, rotating). X's own operators: OR, lang:en, -filter:replies, min_faves:N.
NOISE = "-crypto -airdrop -giveaway -nft -memecoin -presale -forex -casino -betting"
GROUPS = [
    "(founder OR founders OR cofounder OR \"co-founder\" OR \"solo founder\")",
    "(builders OR \"build in public\" OR buildinpublic OR indiehacker OR \"indie hacker\" OR bootstrapped)",
    "(investor OR investors OR VC OR \"venture capital\" OR \"angel investor\" OR angels)",
    "(funding OR fundraising OR \"raised\" OR \"seed round\" OR \"pre-seed\" OR \"Series A\")",
    "(grant OR grants OR \"startup grant\" OR \"research grant\" OR \"non-dilutive\")",
    "(accelerator OR incubator OR \"Y Combinator\" OR \"demo day\" OR \"startup program\")",
    "(startup OR startups OR entrepreneur OR entrepreneurs OR \"founder journey\")",
    # 2026-12-26 (user): more on pre-seed / seed / angel / VC
    "(\"pre-seed\" OR preseed OR \"pre seed\" OR \"seed round\" OR \"seed funding\" OR \"seed stage\")",
    "(\"angel investor\" OR \"angel investing\" OR \"angel round\" OR \"angel check\" OR \"business angel\")",
    "(VC OR VCs OR \"VC funding\" OR \"VC-backed\" OR \"venture capital\" OR \"venture fund\")",
]
KEYWORD_RE = re.compile(
    r"\b(build(er|ers|ing in public)|buildinpublic|founder(s)?|co-?founder(s)?|solo founder|indie ?hacker(s)?|"
    r"bootstrapp(ed|ing)|investor(s)?|vc(s)?|venture capital|angel(s| investor)?|fund(ing|raise|raising|ed)|"
    r"raised|seed( round| funding| stage)?|pre-? ?seed|preseed|series [abc]|grant(s)?|non-dilutive|accelerator(s)?|incubator(s)?|"
    r"angel (investor|investing|round|check)s?|business angel(s)?|vc-backed|venture (capital|fund|funding)|"
    r"y ?combinator|yc|demo day|startup(s)?|entrepreneur(s|ship)?)\b", re.I)
# 2026-12-28 (user): Sandeep's keyword list includes crypto / Web3 / token searches, so those words are no longer
# skipped. Still skipped (safety): adult, gambling, giveaways, politics, tragedy.
SKIP_RE = re.compile(r"giveaway|casino|betting|onlyfans|18\+|politic|senate|congress|"
                     r"trump|vance|modi|bjp|election|riot|war\b|killed|died|rip\b", re.I)

# 2026-12-28 (user): the search words are Sandeep's list (config/x_com_search_keywords.txt, sent on Telegram).
# One keyword per run, in list order, the next one each day. The keyword is searched exactly as written (Top tab,
# as Sandeep tested it) - no extra operators. "Even if it doesn't give the correct results, continue to use them."
KEYWORDS_FILE = os.path.join(ROOT_DIR, "config", "x_com_search_keywords.txt")


def load_keywords() -> list[str]:
    """Blocks separated by blank lines; the first line of each block is a section title (the very first block also
    has the file title), the rest are keywords. Duplicates are dropped, order is kept."""
    try:
        text = open(KEYWORDS_FILE, encoding="utf-8-sig").read()
    except OSError:
        return []
    out, seen = [], set()
    for i, block in enumerate(re.split(r"\n\s*\n", text.strip())):
        lines = [ln.strip() for ln in block.splitlines() if ln.strip()]
        for kw in lines[(2 if i == 0 else 1):]:
            if kw.lower() not in seen:
                seen.add(kw.lower()); out.append(kw)
    return out
BLOCK_RE = re.compile(r"rate limit|try again later|too many requests|temporarily locked|"
                      r"your account (is|has been) (locked|suspended|temporarily (locked|restricted))|"
                      r"we.ve temporarily limited|unusual activity (from|on) (this|your) account|automated (behavior|activity)", re.I)

POSTS_JS = r"""
const out = [];
for (const art of document.querySelectorAll('article')) {
  const r = art.getBoundingClientRect();
  if (r.bottom < 0 || r.top > innerHeight) continue;
  const a = [...art.querySelectorAll('a[href*="/status/"]')].map(x => x.getAttribute('href'))
              .find(h => /^\/[^/]+\/status\/\d+$/.test(h));
  if (!a) continue;
  const btns = [...art.querySelectorAll('button, [role=button]')];
  const label = b => (b.getAttribute('aria-label') || '');
  const like = btns.find(b => /(^|\. )Like$/.test(label(b)) || b.getAttribute('data-testid') === 'like');
  const liked = btns.some(b => /Liked$/.test(label(b)) || b.getAttribute('data-testid') === 'unlike');
  const txtEl = art.querySelector('[data-testid="tweetText"]');
  const head = (art.innerText || '').slice(0, 300);
  out.push({status: a, author: a.split('/')[1], text: (txtEl && txtEl.innerText.trim()) ? txtEl.innerText : (art.innerText || ''), liked: liked,
            ad: /\bAd\b|Promoted/.test(head), reply: /Replying to/.test(head), btn: like || null});
}
return out;"""
# 2026-12-28: the post is found as the ARTICLE that contains the link (X's new layout has the same link outside the
# post too, so document.querySelector found that one -> every like counted as "not confirmed" although X showed it).
# Liked = label ends with "Liked", testid "unlike", or aria-pressed=true on the like button.
CONFIRM_JS = r"""
const art = [...document.querySelectorAll('article')].find(x => x.querySelector('a[href="' + arguments[0] + '"]'));
if (!art) return false;
return [...art.querySelectorAll('button, [role=button]')].some(b => {
  const l = (b.getAttribute('aria-label') || '').trim(), t = b.getAttribute('data-testid') || '';
  return /Liked$/.test(l) || t === 'unlike' || (b.getAttribute('aria-pressed') === 'true' && /like/i.test(l + ' ' + t));
});"""
HANDLE_JS = r"""
const pl = document.querySelector('header a[aria-label="Profile"], nav a[aria-label="Profile"]');
if (pl && pl.getAttribute('href')) return pl.getAttribute('href');
const im = [...document.querySelectorAll('header img[alt^="@"], nav img[alt^="@"]')][0];
if (im) return im.getAttribute('alt').replace('@', '');
const p = document.querySelector('[data-testid="AppTabBar_Profile_Link"]');
return p && p.getAttribute('href') ? p.getAttribute('href') : '';"""


def log(*a):
    line = time.strftime("%Y-%m-%d %H:%M:%S ") + " ".join(str(x) for x in a)
    print(line, flush=True)
    os.makedirs(LOGS_DIR, exist_ok=True)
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


# 2026-12-26 (user): after each like, ONE short appreciative reply under the same post (DeepSeek), human pace.
COMMENT_PROMPT = (
    "Write ONE short reply on X (Twitter) under the post below, from a person who follows startups and founders. "
    "Appreciate the specific point of THIS post (the idea, milestone, lesson or advice) in your own words. "
    "6-22 words, English, warm and natural, at most one emoji; no hashtags, no @mentions, no links, no promotion, "
    "no questions, no flattery-only lines like 'great post'. If the post is about tragedy, politics or religion, "
    "answer only: SKIP. Output ONLY the reply text.")


def write_comment(client, model, post_text: str, earlier: list[str]) -> str:
    import difflib
    note = ""
    for _ in range(3):
        r = client.chat.completions.create(model=model, temperature=0.8, max_tokens=80, messages=[
            {"role": "user", "content": f"{COMMENT_PROMPT}{note}\n\nPost:\n{post_text[:1000]}"}])
        t = (r.choices[0].message.content or "").strip().strip('"').strip()
        if t.upper().startswith("SKIP"):
            return ""
        words = len(t.split())
        if re.search(r"https?://|www\.|@\w|#", t):
            note = "\n(The last draft had a link, mention or hashtag - remove it.)"
        elif not 6 <= words <= 24 or len(t) > 200:
            note = f"\n(The last draft had {words} words - use 6-22 words.)"
        elif any(ord(ch) > 0xFFFF for ch in t):
            note = "\n(Use no emoji outside the basic set, or none.)"
        elif any(difflib.SequenceMatcher(None, t.lower(), e.lower()).ratio() > 0.7 for e in earlier):
            note = "\n(Too similar to an earlier reply - write a different one.)"
        else:
            return t
    return ""


def db():
    os.makedirs(os.path.dirname(DB), exist_ok=True)
    con = sqlite3.connect(DB)
    con.execute("create table if not exists likes (id integer primary key, at text, status text unique, author text, "
                "query text, text text, result text)")
    cols = {r[1] for r in con.execute("pragma table_info(likes)")}
    for c in ("comment", "comment_result"):
        if c not in cols:
            con.execute(f"alter table likes add column {c} text")
    return con


def goto(d, url):
    d.execute_script("window.location.href = arguments[0];", url)
    pause(6, 15)


def blocked(d) -> str:
    try:
        m = BLOCK_RE.search(d.execute_script("return document.body.innerText || ''")[:4000])
        return m.group(0) if m else ""
    except Exception:  # noqa: BLE001
        return ""


def logged_in_handle(d) -> str:
    for _ in range(12):
        try:
            h = d.execute_script(HANDLE_JS) or ""
        except Exception:  # noqa: BLE001
            h = ""
        if h:
            return h.strip("/").split("/")[0].split("?")[0]
        time.sleep(1.5)
    return ""


def click_like(d, btn) -> None:
    """Firefox: a real pointer click via ActionChains, then the element's own click() if X ignored it."""
    from selenium.webdriver.common.action_chains import ActionChains
    d.execute_script("arguments[0].scrollIntoView({block: 'center'});", btn)
    pause(0.8, 1.6)
    try:
        ActionChains(d).move_to_element(btn).pause(random.uniform(0.6, 1.8)).click().perform()
    except Exception:  # noqa: BLE001
        btn.click()


def main() -> int:
    if subprocess.run(["pgrep", "-f", "reply_to_mps.py|run_other_states_campaign.py|delete_tweets_once.py"],
                      capture_output=True).returncode == 0:
        log("another @bangles65 job is running - not run"); return 0
    con = db()
    day = dt.date.today()
    keywords = load_keywords()
    if keywords:                                   # 2026-12-28 user: Sandeep's list, one keyword per day
        group = keywords[(day - dt.date(2026, 12, 28)).days % len(keywords)]   # 28 Dec = 1st keyword, then in order
        query = group
        search_url = "https://x.com/search?q=" + urllib.parse.quote(query) + "&src=typed_query"
    else:                                          # list missing: old groups (Latest tab)
        group = GROUPS[day.toordinal() % len(GROUPS)]
        query = f"{group} lang:en -filter:replies min_faves:5 {NOISE}"
        search_url = "https://x.com/search?q=" + urllib.parse.quote(query) + "&src=typed_query&f=live"
    log(f"=== run (max {MAX_LIKES}{', DRY RUN' if DRY else ''}) query: {query}")
    d = x_poster.get_driver()
    if d is None:
        log("[STOP] Firefox / X not available")
        if not DRY:
            telegram("X likes (@bangles65): NOT run", "The campaign Firefox did not open.\nACTION - check the @bangles65 X login")
        return 1
    liked = failed = commented = 0
    stop = ""
    to_comment: list[tuple[str, str]] = []
    try:
        goto(d, "https://x.com/home")
        me = logged_in_handle(d)
        if me.lower() != ACCOUNT:
            log(f"[STOP] logged-in account is {me or 'none'}, expected @{ACCOUNT}")
            telegram("X likes (@bangles65): NOT run", f"Logged-in account is {me or 'none'}.\nACTION - sign in as @bangles65 in the campaign Firefox")
            return 1
        log("logged in as @" + me)
        goto(d, search_url)
        seen = set()
        why = {"liked already": 0, "ad": 0, "reply": 0, "no like button": 0, "own post": 0, "no keyword": 0,
               "spam / sensitive": 0, "liked before": 0}  # (no "no keyword": the search decides)
        for _ in range(12):                                # screens to look at
            stop = blocked(d)
            if stop:
                break
            for p in d.execute_script(POSTS_JS) or []:
                s = p["status"]
                if s in seen:
                    continue
                seen.add(s)
                txt = " ".join((p.get("text") or "").split())
                reason = ("liked already" if p["liked"] else "ad" if p["ad"] else "reply" if p["reply"] else
                          "no like button" if not p.get("btn") else "own post" if p["author"].lower() == ACCOUNT else
                          # 2026-12-27 (user): trust X's search - like the top results; no own keyword check
                          "spam / sensitive" if SKIP_RE.search(txt) else
                          "liked before" if con.execute("select 1 from likes where status=?", (s,)).fetchone() else "")
                if reason:
                    why[reason] += 1
                    continue
                log(f"  candidate {s}: {txt[:110]!r}")
                if DRY:
                    liked += 1
                else:
                    if liked:
                        pause(60, 150)                     # human pace between two likes
                    # 2026-12-28: find the button again right before the click - during the 1-2 min pause X re-draws
                    # the timeline and the old button element can be gone (the click then misses or raises)
                    fresh = next((x for x in (d.execute_script(POSTS_JS) or []) if x["status"] == s), None)
                    if not fresh or fresh["liked"] or not fresh.get("btn"):
                        log(f"  {s} no longer on screen / already liked - next post")
                        continue
                    try:
                        click_like(d, fresh["btn"])
                    except Exception as e:  # noqa: BLE001
                        log(f"  click on {s} failed ({str(e).splitlines()[0][:80]}) - next post")
                        continue
                    ok = False
                    for _ in range(3):                     # X can take a few seconds to show the pink heart
                        pause(2, 3)
                        if d.execute_script(CONFIRM_JS, s):
                            ok = True
                            break
                    if not ok:
                        failed += 1
                        con.execute("insert or ignore into likes (at, status, author, query, text, result) values (?,?,?,?,?,?)",
                                    (dt.datetime.now().isoformat(timespec="seconds"), s, p["author"], group, txt[:500], "not confirmed"))
                        con.commit()
                        log(f"  like NOT confirmed on {s} - stopping likes here")
                        stop = "like not confirmed"
                        break
                    liked += 1
                    to_comment.append((s, txt))
                    con.execute("insert or ignore into likes (at, status, author, query, text, result) values (?,?,?,?,?,?)",
                                (dt.datetime.now().isoformat(timespec="seconds"), s, p["author"], group, txt[:500], "liked"))
                    con.commit()
                    log(f"  LIKED {s}")
                    stop = blocked(d)
                    if stop:
                        break
                if liked >= MAX_LIKES:
                    break
            if stop or liked >= MAX_LIKES:
                break
            d.execute_script("window.scrollBy({top: arguments[0], behavior: 'smooth'});", random.randint(500, 900))
            pause(3, 7)
        n_art = d.execute_script("return document.querySelectorAll('article').length")
        log(f"  looked at {len(seen)} post(s) ({n_art} on the page now); skipped: " +
            ", ".join(f"{k} {v}" for k, v in why.items() if v) + (f"; url {d.current_url[:90]}" if not seen else ""))
        if liked == 0:
            try:
                shot = os.path.join(LOGS_DIR, f"like_founders_nothing_{time.strftime('%Y%m%d_%H%M%S')}.png")
                d.save_screenshot(shot); log("  screenshot:", shot)
            except Exception:  # noqa: BLE001
                pass
        # 2026-12-26 (user): a short appreciative reply under each liked post (not after an X notice)
        if to_comment and not DRY and not (stop and stop != "like not confirmed"):
            try:
                import reply_to_mps as R
                client, model = R.deepseek()
            except Exception as e:  # noqa: BLE001
                client = None
                log(f"  DeepSeek not available - no replies ({str(e)[:80]})")
            earlier = [r[0] for r in con.execute("select comment from likes where comment is not null and comment != '' "
                                                 "order by id desc limit 10")]
            for s, txt in (to_comment[:MAX_REPLIES] if client else []):
                pause(60, 150)                         # human pace between two actions on X
                text = write_comment(client, model, txt, earlier)
                if not text:
                    con.execute("update likes set comment_result='skipped (no suitable reply)' where status=?", (s,)); con.commit()
                    log(f"  no reply for {s} (DeepSeek draft not usable / sensitive)")
                    continue
                ok, why = R.post_reply(d, "https://x.com" + s, text)
                con.execute("update likes set comment=?, comment_result=? where status=?",
                            (text, "posted" if ok else ("failed: " + why), s)); con.commit()
                log(f"  {'REPLIED' if ok else 'reply NOT posted'} on {s}: {text!r}" + ("" if ok else f" ({why})"))
                if ok:
                    commented += 1; earlier.insert(0, text)
                note = blocked(d)
                if note:
                    stop = note; break
    finally:
        subprocess.run(["pkill", "-f", "--", f"-profile {os.path.join(ROOT_DIR, 'firefox_profile')}"], capture_output=True)
    word = "found (dry run)" if DRY else "liked"
    log(f"DONE: {liked} post(s) {word}, {commented} reply(ies)" + (f"; stopped: {stop}" if stop else ""))
    if not DRY:
        status = "OK" if not stop else ("STOPPED (X notice: " + stop + ")" if stop != "like not confirmed" else "like not confirmed")
        telegram("X likes (@bangles65)" + ("" if not stop else ": STOPPED"), f"@bangles65: {liked} like(s), {commented} reply(ies) - {status}")
    return 0 if not stop or liked else 1


if __name__ == "__main__":
    try:
        rc = main()
    except Exception as e:  # noqa: BLE001 - 2026-12-26 user: any failure -> Telegram
        log(f"[ERROR] {type(e).__name__}: {str(e)[:200]}")
        if not DRY:
            telegram("X likes (@bangles65): FAILED", f"The 23:10 run stopped with an error: {type(e).__name__}: {str(e)[:150]}\n"
                     "ACTION - see Twitter_Campaigns/logs/like_founders.log")
        rc = 1
    sys.exit(rc)
