"""InternSafar replies under recent tweets of MPs (user 2026-12-18, task 39). Account: @bangles65, campaign Firefox.

Each reply (written by DeepSeek, always in English, different every time):
  1) praises the MP's stance and aligns with whatever the tweet is about;
  2) a new paragraph about InternSafar (free internship platform for students). NO website, no links: only the word
     "InternSafar" (user).
Rules (user 2026-12-18): 5 replies per run (06:00 + 12:30 = 10 a day); one reply per MP per 7 days; only tweets from
the last 2 days; tweets about condolences / deaths / accidents / disasters, attacks on a party or person, religion /
communal matters, court cases / allegations are skipped (keyword check + DeepSeek says SKIP). No Telegram unless the
run FAILS (no reply posted although tried, X block, browser / DeepSeek trouble).

    python3 reply_to_mps.py --dry-run        # picks tweets + writes replies, posts NOTHING
    python3 reply_to_mps.py [--max 5]        # live
Human pace: 6-15 s after page loads, typing 60-140 ms per key, 0.6-1.8 s before clicks, 8-14 min between replies.
Stops at once on an X rate limit / block page (wait >= 45 min before anything else on X).
DB: Twitter_Campaigns/Database/mp_replies.db (table replies). MP list: mp_mla_x_handles_2026-10-18.csv.
"""
from __future__ import annotations

import csv
import datetime as dt
import difflib
import json
import os
import random
import re
import sqlite3
import subprocess
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from selenium.webdriver.common.by import By                    # noqa: E402
import x_poster                                                 # noqa: E402
from campaign_paths import ROOT_DIR, LOGS_DIR, DEEPSEEK_KEY_PATH  # noqa: E402

DRY = "--dry-run" in sys.argv
MAX_REPLIES = int(sys.argv[sys.argv.index("--max") + 1]) if "--max" in sys.argv else 5
MP_CSV = os.path.join(ROOT_DIR, "mp_mla_x_handles_2026-10-18.csv")
DB = os.path.join(ROOT_DIR, "Database", "mp_replies.db")
DAYS_BETWEEN_SAME_MP = 7
MAX_TWEET_AGE_DAYS = 2
MAX_PROFILES_PER_RUN = 25          # human pace: at most this many MP profiles opened per run
MAX_CHARS = 320           # @bangles65 is verified (long posts allowed); keep replies short
SIMILAR = 0.70
GAP_MIN, GAP_MAX = 8 * 60, 14 * 60
# 2026-12-26: only X's notices about OUR account. "Account suspended" / "automated" also appear in other people's
# posts and in X's label for a suspended account's reply - that stopped the 25 Dec run although @bangles65 was fine.
BLOCK_RE = re.compile(r"rate limit|try again later|too many requests|temporarily locked|"
                      r"your account (is|has been) (locked|suspended|temporarily (locked|restricted))|"
                      r"we.ve temporarily limited|unusual activity (from|on) (this|your) account|automated (behavior|activity)", re.I)
SENSITIVE_RE = re.compile(
    r"condolence|rip\b|rest in peace|passed away|demise|death|died|killed|tragic|tragedy|accident|mishap|disaster|"
    r"flood|earthquake|cyclone|landslide|stampede|terror|attack|martyr|shraddhanjali|श्रद्धांजलि|निधन|"
    r"court|verdict|bail|fir\b|arrest|scam|corrupt|allegation|accused|riot|communal|temple|mosque|masjid|church|"
    r"religio|hindu|muslim|sikh|christian|caste", re.I)
MONTHS = "Jan Feb Mar Apr May Jun Jul Aug Sep Oct Nov Dec".split()
DATE_RE = re.compile(r"^(%s) (\d{1,2})(?:, (\d{4}))?$" % "|".join(MONTHS))
REL_RE = re.compile(r"^\d+[smh]$")

PROMPT = (
    "You write a short reply on X (Twitter) from the account of InternSafar, under a tweet by an Indian Member of "
    "Parliament. First decide: if the tweet is about a death, condolence, accident, disaster, an attack on another "
    "party or person, religion or communal matters, a court case or allegations, reply with exactly SKIP. Otherwise "
    "write the reply in ENGLISH (even when the tweet is in Hindi or another language), in two short paragraphs "
    "separated by one blank line: (1) warmly appreciate the MP's stance and agree with what the tweet says, in your "
    "own words, specific to the tweet; (2) one or two sentences about InternSafar, a free internship platform that "
    "connects students with internships, and why sharing it with students and colleges helps; word this paragraph "
    "DIFFERENTLY every time (vary the opening, the verbs and the benefit), ideally linking it to the tweet's theme. Rules: "
    "the word InternSafar must appear exactly as 'InternSafar'; NO website, NO link, NO email, NO '.com'; no hashtags; "
    "no emojis; no @mentions; polite and respectful; do not invent facts, numbers or names; at most 300 characters "
    "in total (aim for 220-280). Reply with the reply text only (or SKIP), no quotes, no explanation.")

ARTICLE_JS = """
const art = arguments[0];
const links = [...art.querySelectorAll('a[href]')].map(x => x.href.split('?')[0]);
const t = art.querySelector('time');
return {links: links, time: t ? t.getAttribute('datetime') : '', text: art.innerText || ''};
"""


def log(*a):
    line = time.strftime("%H:%M:%S ") + " ".join(str(x) for x in a)
    print(line, flush=True)
    os.makedirs(LOGS_DIR, exist_ok=True)
    with open(os.path.join(LOGS_DIR, "reply_to_mps.log"), "a", encoding="utf-8") as f:
        f.write(time.strftime("%Y-%m-%d ") + line + "\n")


def pause(a, b):
    time.sleep(random.uniform(a, b))


def db():
    os.makedirs(os.path.dirname(DB), exist_ok=True)
    con = sqlite3.connect(DB)
    con.execute("""create table if not exists replies (id integer primary key, at text, handle text, tweet_url text,
                   tweet_text text, reply text, status text, error text)""")
    return con


def mps(con):
    """MPs with a handle, not replied to (posted) in the last 7 days; least recently replied first, then shuffled."""
    rows = [r for r in csv.DictReader(open(MP_CSV, encoding="utf-8-sig")) if (r.get("handle") or "").strip()]
    last = dict(con.execute("select lower(handle), max(at) from replies where status = 'posted' group by lower(handle)"))
    cutoff = (dt.datetime.now() - dt.timedelta(days=DAYS_BETWEEN_SAME_MP)).strftime("%Y-%m-%d %H:%M:%S")
    ok = [r for r in rows if last.get(r["handle"].strip().lower(), "") < cutoff]
    random.shuffle(ok)
    ok.sort(key=lambda r: last.get(r["handle"].strip().lower(), ""))
    return ok


def parse(raw, handle):
    url = next((l for l in raw["links"] if re.search(r"/%s/status/\d+$" % re.escape(handle), l, re.I)), "")
    lines = [l.strip() for l in raw["text"].splitlines() if l.strip()]
    day, start = None, 0
    if raw.get("time"):
        try:
            day = dt.date.fromisoformat(raw["time"][:10]); start = 0
        except ValueError:
            pass
    for i, l in enumerate(lines[:8]):
        m = DATE_RE.match(l)
        if m:
            day = dt.date(int(m.group(3) or dt.date.today().year), MONTHS.index(m.group(1)) + 1, int(m.group(2)))
            start = i + 1; break
        if REL_RE.match(l):
            day = dt.date.today(); start = i + 1; break
    body = "\n".join(l for l in lines[start:] if l not in ("Show original",) and not l.startswith("Translated from "))
    body = re.sub(r"\n[\d.,KM]+(\n[\d.,KM]+)*$", "", body)          # trailing reply / like counters
    flags = " ".join(lines[:3]).lower()
    return {"url": url, "day": day, "text": body.strip(),
            "skip": ("reposted" in flags) or ("pinned" in flags) or body.lower().startswith("replying to")}


def blocked(driver):
    try:
        m = BLOCK_RE.search(driver.find_element(By.TAG_NAME, "body").text[:4000])
        return m.group(0) if m else ""
    except Exception:
        return ""


def goto(driver, url):
    driver.execute_script("window.location.href = arguments[0];", url)
    pause(6, 15)


def recent_tweet(driver, handle):
    """The newest own tweet of the MP from the last 2 days that is not on a sensitive topic, else None."""
    goto(driver, f"https://x.com/{handle}")
    oldest = dt.date.today() - dt.timedelta(days=MAX_TWEET_AGE_DAYS - 1)
    for _ in range(2):
        for art in driver.find_elements(By.CSS_SELECTOR, "article"):
            try:
                t = parse(driver.execute_script(ARTICLE_JS, art), handle)
            except Exception:
                continue
            if not t["url"] or t["skip"] or not t["day"] or len(t["text"]) < 25:
                continue
            if t["day"] < oldest:
                continue
            if SENSITIVE_RE.search(t["text"]):
                log(f"  @{handle}: sensitive topic - skipped ({t['text'][:50]!r})")
                continue
            return t
        driver.execute_script("window.scrollBy(0, window.innerHeight * 0.9);")
        pause(3, 7)
    return None


def deepseek():
    from openai import OpenAI
    d = json.load(open(DEEPSEEK_KEY_PATH, encoding="utf-8-sig"))
    return (OpenAI(api_key=d["api_key"].strip(), base_url=(d.get("base_url") or "https://api.deepseek.com/v1").strip(),
                   timeout=60, max_retries=0), (d.get("model") or "deepseek-chat").strip())


def write_reply(client, model, mp, tweet, earlier):
    recent = "\n".join(f"- {e}" for e in earlier[:8]) or "- (none yet)"
    user = (f"MP: {mp['name']} ({mp.get('state', '')}).\nTweet:\n{tweet['text'][:1200]}\n\n"
            f"Your reply must read clearly differently from these earlier replies:\n{recent}")
    why = ""
    for _ in range(3):
        r = client.chat.completions.create(model=model, temperature=0.9, max_tokens=220,
                                           messages=[{"role": "user", "content": f"{PROMPT}\n\n{user}"}])
        text = (r.choices[0].message.content or "").strip().strip('"').strip()
        if text.upper().startswith("SKIP"):
            return "", "DeepSeek: sensitive topic"
        why = problem(text, earlier)
        if not why:
            return text, ""
        user += f"\n\nThe last draft was rejected ({why}). Write a new one."
    return "", f"draft rejected: {why}"


def problem(text, earlier):
    if "InternSafar" not in text:
        return "no 'InternSafar'"
    if re.search(r"https?://|www\.|\.com\b|\.in\b|@\w", text, re.I):
        return "website / link / mention"
    if "#" in text:
        return "hashtag"
    if len(text) > MAX_CHARS:
        return f"too long ({len(text)})"
    if sum(ch.isascii() for ch in text) < 0.95 * len(text):
        return "not English"
    if "\n\n" not in text:
        return "not two paragraphs"
    second = text.split("\n\n", 1)[-1].lower()
    for e in earlier:
        if difflib.SequenceMatcher(None, text.lower(), e.lower()).ratio() > SIMILAR:
            return "too similar to an earlier reply"
        if difflib.SequenceMatcher(None, second, e.split("\n\n", 1)[-1].lower()).ratio() > 0.75:
            return "the InternSafar paragraph repeats an earlier one - reword it"
    return ""


REPLY_BOX_JS = """
const tas = [...document.querySelectorAll('textarea')].filter(t => (t.offsetWidth || t.offsetHeight) &&
    /post your reply|reply/i.test(t.getAttribute('placeholder') || t.getAttribute('aria-label') || ''));
return tas[0] || null;"""
REPLY_BTN_JS = """
const ta = arguments[0];
let scope = ta; for (let i = 0; i < 10 && scope && !scope.querySelector('button'); i++) scope = scope.parentElement;
for (let i = 0; i < 6 && scope; i++, scope = scope.parentElement) {
  const b = [...scope.querySelectorAll('button')].filter(b => /^(reply|post)$/i.test((b.innerText || '').trim()) &&
                                                      (b.offsetWidth || b.offsetHeight));
  if (b.length) return b[b.length - 1];
}
return null;"""


def post_reply(driver, tweet_url, text):
    goto(driver, tweet_url)
    box = None
    for _ in range(10):
        box = driver.execute_script(REPLY_BOX_JS)
        if box:
            break
        time.sleep(1.5)
    if box is None:
        return False, "no reply box on the tweet page"
    driver.execute_script("arguments[0].scrollIntoView({block:'center'}); arguments[0].focus();", box)
    pause(0.6, 1.8)
    box.click()
    for ch in text:
        if ch == "\n":
            box.send_keys("\ue008\ue007")              # Shift+Enter: new line, never send
        else:
            box.send_keys(ch)
        time.sleep(random.uniform(0.06, 0.14))
    pause(1.5, 3)
    value = driver.execute_script("return arguments[0].value", box) or ""
    if " ".join(value.split()) != " ".join(text.split()):
        return False, f"box holds {len(value)}/{len(text)} chars - not posted"
    btn = None
    for _ in range(20):
        btn = driver.execute_script(REPLY_BTN_JS, box)
        if btn is not None and btn.is_enabled():
            break
        time.sleep(0.5)
    if btn is None or not btn.is_enabled():
        return False, "Reply button not found / disabled - not posted"
    pause(0.6, 1.8)
    try:
        btn.click()
    except Exception:
        driver.execute_script("arguments[0].click();", btn)
    for _ in range(20):
        time.sleep(1)
        try:
            if not (driver.execute_script("return arguments[0].value", box) or "").strip():
                return True, ""
        except Exception:
            return True, ""                             # the composer was replaced after posting
    return False, "clicked Reply but the box did not clear - check the account"


def telegram_failure(msg):
    try:
        sys.path.insert(0, "/Volumes/Seagate/Claudes/shared")
        from ntfy_gate import _telegram
        _telegram("MP replies (@bangles65): FAILED", msg)
    except Exception as e:
        log(f"Telegram not sent: {e}")


def main() -> int:
    busy = subprocess.run(["pgrep", "-f", "run_other_states_campaign.py|delete_tweets_once.py"],
                          capture_output=True, text=True).stdout.strip()
    if busy:
        log("another job uses the campaign Firefox - not run"); return 0
    con = db()
    earlier = [r[0] for r in con.execute("select reply from replies where status in ('posted', 'dry_run') "
                                         "order by id desc limit 30")]
    try:
        client, model = deepseek()
    except Exception as e:
        log(f"DeepSeek key not usable: {e}")
        if not DRY:
            telegram_failure(f"DeepSeek could not be used ({str(e)[:120]}). No replies were posted.")
        return 1
    driver = x_poster.get_driver()
    if driver is None:
        log("campaign Firefox not available")
        if not DRY:
            telegram_failure("The campaign Firefox could not be opened. No replies were posted.")
        return 1
    log(f"{'DRY RUN' if DRY else 'LIVE'}: up to {MAX_REPLIES} replies")
    posted = failed = opened = 0
    errors = []
    for mp in mps(con):
        if posted >= MAX_REPLIES or opened >= MAX_PROFILES_PER_RUN:
            break
        handle = mp["handle"].strip().lstrip("@")
        opened += 1
        tweet = recent_tweet(driver, handle)
        why = blocked(driver)
        if why:
            log(f"[STOP] X shows '{why}' - stopping all activity on X")
            errors.append(f"X showed '{why}'"); failed += 1; break
        if tweet is None:
            log(f"  @{handle}: no suitable tweet in the last {MAX_TWEET_AGE_DAYS} days")
            continue
        try:
            reply, why = write_reply(client, model, mp, tweet, earlier)
        except Exception as e:
            reply, why = "", f"DeepSeek error: {str(e)[:100]}"
            errors.append(why)
        if not reply:
            log(f"  @{handle}: {why}")
            continue
        log(f"  @{handle} {tweet['day']} {tweet['url']}\n    TWEET: {tweet['text'][:140]!r}\n    REPLY: {reply!r}")
        now = time.strftime("%Y-%m-%d %H:%M:%S")
        if DRY:
            con.execute("insert into replies (at, handle, tweet_url, tweet_text, reply, status) values (?,?,?,?,?,?)",
                        (now, handle, tweet["url"], tweet["text"][:1000], reply, "dry_run"))
            con.commit(); earlier.insert(0, reply); posted += 1
            continue
        ok, err = post_reply(driver, tweet["url"], reply)
        con.execute("insert into replies (at, handle, tweet_url, tweet_text, reply, status, error) values (?,?,?,?,?,?,?)",
                    (now, handle, tweet["url"], tweet["text"][:1000], reply, "posted" if ok else "failed", err))
        con.commit()
        if ok:
            posted += 1; earlier.insert(0, reply)
            log(f"  POSTED under @{handle}")
            if posted < MAX_REPLIES:
                gap = random.uniform(GAP_MIN, GAP_MAX)
                log(f"  waiting {gap / 60:.0f} min before the next reply")
                time.sleep(gap)
        else:
            failed += 1; errors.append(f"@{handle}: {err}")
            log(f"  FAILED under @{handle}: {err}")
            if failed >= 3:
                log("  3 failures - run stopped"); break
    log(f"DONE: {'drafted' if DRY else 'posted'} {posted}, failed {failed}, MP profiles opened {opened}")
    if not DRY and (failed or (posted == 0 and errors)):
        telegram_failure(f"{posted} replies posted, {failed} failed. Reason: " + "; ".join(errors[:3]))
    try:
        subprocess.run(["pkill", "-f", f"-profile {os.path.join(ROOT_DIR, 'firefox_profile')}"], capture_output=True)
    except Exception:
        pass
    return 0 if (posted or DRY) else (1 if failed else 0)


if __name__ == "__main__":
    raise SystemExit(main())
