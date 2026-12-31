#!/usr/bin/env python3
"""@AppKiAawaz on x.com: engagement only (user 2026-12-23) - no tweets, no replies, no comments.
One cycle = read the home timeline (scroll up and down), like posts of other people, open a few profiles
(scroll their posts), follow ONE account. Per cycle about LIKES likes (default 3) and FOLLOWS follow (default 1).
Same browser as the paused complaint tweets: Microsoft Edge, profile ~/Downloads/Claudes/Twitter_AppKiAawaz/edge_profile,
port 9233 (opened normally, closed normally at the end).
Human speed: 6-15 s per page load, 0.6-1.8 s before a click, 20-60 s between likes, 60-150 s after a follow,
3-6 min between cycles. X block / limit / 'unusual activity' / login page -> stop at once, Telegram, 45-min pause.
Every action is recorded in data/engage.db (never likes the same post or follows the same account twice).
    python3 engage_x.py --cycles 3 [--likes 3] [--follows 1]
"""
from __future__ import annotations
import argparse, datetime as dt, os, random, re, sqlite3, sys, time
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, "/Volumes/Seagate/Claudes/Twitter_Campaigns/Python_Scripts")
import post_msedcl_complaint as xb          # Edge open / attach / account check / close / notices (shared, unchanged)

ACCOUNT = "AppKiAawaz"
DB = HERE / "data" / "engage.db"
LOGS = HERE / "logs"
BLOCK_FILE = LOGS / "block_until.txt"
LOG = LOGS / f"engage_{time.strftime('%Y%m%d_%H%M%S')}.log"
BLOCK_RE = re.compile(r"unusual activity|rate limit|try again later|temporarily (locked|restricted)|"
                      r"you are unable to|automated (behavior|activity)|your account (is|has been) (locked|suspended)|something went wrong\. try reloading", re.I)   # 2026-12-26: narrowed (other accounts' text matched)
SKIP_HANDLES = {"home", "explore", "notifications", "messages", "i", "settings", "search", "compose", ACCOUNT.lower()}


def log(*a):
    line = time.strftime("%H:%M:%S ") + " ".join(str(x) for x in a)
    print(line, flush=True)
    LOGS.mkdir(exist_ok=True)
    with LOG.open("a", encoding="utf-8") as f:
        f.write(line + "\n")


def pause(a, b):
    time.sleep(random.uniform(a, b))


def telegram(title, body, shot=""):
    try:
        sys.path.insert(0, "/Volumes/Seagate/Claudes/shared")
        from ntfy_gate import _telegram, telegram_photo
        if shot and os.path.exists(shot):
            telegram_photo(shot, f"{title}\n{body}"[:1000])
        else:
            _telegram(title, body)
    except Exception as e:
        log("Telegram not sent:", e)


def db():
    DB.parent.mkdir(exist_ok=True)
    con = sqlite3.connect(DB)
    con.execute("create table if not exists actions(id integer primary key, at text, kind text, target text, "
                "detail text)")
    return con


def done_before(con, kind, target) -> bool:
    return con.execute("select 1 from actions where kind=? and target=?", (kind, target)).fetchone() is not None


def record(con, kind, target, detail=""):
    con.execute("insert into actions(at, kind, target, detail) values (?,?,?,?)",
                (dt.datetime.now().isoformat(timespec="seconds"), kind, target, detail))
    con.commit()


def shot(d, name) -> str:
    p = str(LOGS / f"{time.strftime('%Y%m%d_%H%M%S')}_{name}.png")
    try:
        d.save_screenshot(p)
        return p
    except Exception:
        return ""


def state(d) -> str:
    """OK / BLOCK / LOGGED_OUT"""
    try:
        url = d.current_url or ""
        body = d.execute_script("return document.body ? document.body.innerText.slice(0, 4000) : ''") or ""
    except Exception:
        return "OK"
    if "/login" in url or "/i/flow/login" in url:
        return "LOGGED_OUT"
    if BLOCK_RE.search(body):
        return "BLOCK"
    return "OK"


def go(d, url):
    d.execute_script("window.location.href = arguments[0];", url)
    pause(6, 15)
    xb.dismiss_notice(d)
    return state(d)


# 2026-12-30 (user): @AppKiAawaz moved from Edge to its OWN Firefox profile (Edge kept losing the Selenium link).
# Marionette port 2833 (2830 = @bangles65 / LinkedIn, 2831 = Instagram @jain35). ENGAGE_BROWSER=edge = old Edge way.
USE_FIREFOX = os.environ.get("ENGAGE_BROWSER", "firefox").lower() != "edge"
FF_PROFILE = os.path.expanduser("~/Downloads/Claudes/Twitter_AppKiAawaz/firefox_profile")
FF_PORT = 2833
FF_EXE = "/Applications/Firefox.app/Contents/MacOS/firefox"
HANDLE_JS = r"""
const pl = document.querySelector('header a[aria-label="Profile"], nav a[aria-label="Profile"]');
if (pl && pl.getAttribute('href')) return pl.getAttribute('href');
const p = document.querySelector('[data-testid="AppTabBar_Profile_Link"]');
return p && p.getAttribute('href') ? p.getAttribute('href') : '';"""


def ff_driver():
    """Open (or attach to) the @AppKiAawaz Firefox; None when it does not open or the account is not signed in."""
    import socket, subprocess
    pass
    def port_open():
        try:
            with socket.create_connection(("127.0.0.1", FF_PORT), timeout=1):
                return True
        except OSError:
            return False
    if not port_open():
        log(f"launching Firefox (profile firefox_profile, port {FF_PORT})")
        subprocess.Popen([FF_EXE, "-marionette", "-no-remote", "-profile", FF_PROFILE, "https://x.com/home"],
                         stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                         env={**os.environ, "MOZ_MARIONETTE": "1"})   # 2026-12-31: survives a Firefox self-restart
        for _ in range(40):
            time.sleep(1)
            if port_open():
                break
        pause(6, 10)
    # own connect, ONLY port 2833 (x_poster's helper falls back to other ports / the @bangles65 Firefox)
    import glob
    from selenium import webdriver
    from selenium.webdriver.firefox.options import Options
    from selenium.webdriver.firefox.service import Service
    gecko = sorted(glob.glob(os.path.expanduser("~/.wdm/drivers/geckodriver/mac-arm64/*/geckodriver")))
    if not gecko or not port_open():
        log(f"[STOP] Firefox automation port {FF_PORT} not up or no geckodriver")
        return None
    try:
        d = webdriver.Firefox(service=Service(gecko[-1], service_args=["--marionette-port", str(FF_PORT), "--connect-existing"]),
                              options=Options())
    except Exception as e:
        log(f"[STOP] could not attach to the @AppKiAawaz Firefox: {str(e).splitlines()[0][:100]}")
        return None
    go(d, "https://x.com/home")
    h = ""
    for _ in range(12):
        h = (d.execute_script(HANDLE_JS) or "").strip("/").split("/")[0]
        if h:
            break
        time.sleep(1.5)
    if h.lower() != ACCOUNT.lower():
        log(f"[STOP] logged-in account is {h or 'none'}, expected @{ACCOUNT}")
        return None
    log(f"logged in as @{h}")
    return d


def open_driver():
    return ff_driver() if USE_FIREFOX else xb.brave_driver()


def close_driver(d):
    if not USE_FIREFOX:
        return xb.close_brave(d)
    import subprocess
    try:
        d.quit()
    except Exception:
        pass
    time.sleep(2)
    subprocess.run(["pkill", "-f", "--", f"-profile {FF_PROFILE}"], capture_output=True)


def human_click(d, el):
    if USE_FIREFOX:                          # Firefox: real pointer click (as @bangles65, works since 28 Dec)
        from selenium.webdriver.common.action_chains import ActionChains
        import subprocess
        try:
            subprocess.run(["osascript", "-e", 'tell application "Firefox" to activate'], capture_output=True, timeout=5)
        except Exception:
            pass
        d.execute_script("arguments[0].scrollIntoView({block: 'center'});", el)
        pause(0.8, 1.6)
        try:
            ActionChains(d).move_to_element(el).pause(random.uniform(0.6, 1.8)).click().perform()
        except Exception:
            el.click()
        return
    _edge_click(d, el)


def _edge_click(d, el):
    """Click like a person: tab in front, pointer moves to the button, press, release (CDP mouse events at the button's
    centre). 23 Dec: element.click() and Selenium ActionChains were ignored by X; this way the Like registered."""
    # 2026-12-28: the Edge APP to the front first (macOS). Test 21:12: the same click worked with Edge in front;
    # in the scheduled run (Edge behind other windows) X ignored the clicks ("like not confirmed").
    try:
        import subprocess
        subprocess.run(["osascript", "-e", 'tell application "Microsoft Edge" to activate'], capture_output=True, timeout=5)
        time.sleep(random.uniform(0.6, 1.2))
    except Exception:
        pass
    try:
        d.execute_cdp_cmd("Page.bringToFront", {})
    except Exception:
        pass
    d.execute_script("arguments[0].scrollIntoView({block: 'center'});", el)
    pause(0.8, 1.6)
    r = d.execute_script("const r = arguments[0].getBoundingClientRect(); return [r.left + r.width / 2, r.top + r.height / 2];", el)
    x, y = r[0] + random.uniform(-3, 3), r[1] + random.uniform(-2, 2)
    d.execute_cdp_cmd("Input.dispatchMouseEvent", {"type": "mouseMoved", "x": x, "y": y, "pointerType": "mouse"})
    pause(0.6, 1.8)
    for ev in ("mousePressed", "mouseReleased"):
        d.execute_cdp_cmd("Input.dispatchMouseEvent", {"type": ev, "x": x, "y": y, "button": "left", "clickCount": 1,
                                                       "pointerType": "mouse"})
        time.sleep(random.uniform(0.08, 0.16))


def scroll_around(d, seconds):
    """Scroll down to read, sometimes back up, like a person."""
    end = time.time() + seconds
    while time.time() < end:
        step = random.randint(250, 700) * (1 if random.random() < 0.8 else -1)
        d.execute_script("window.scrollBy({top: arguments[0], behavior: 'smooth'});", step)
        time.sleep(min(random.uniform(3, 9), max(0.5, end - time.time())))
    xb.dismiss_notice(d)


# visible posts: link to the post, author handle, Like button ("553 Likes. Like" / "... Liked" when already liked)
POSTS_JS = r"""
const out = [];
for (const a of document.querySelectorAll('article')) {
  const r = a.getBoundingClientRect();
  if (r.bottom < 80 || r.top > window.innerHeight - 80) continue;
  const st = [...a.querySelectorAll('a[href*="/status/"]')].map(l => l.getAttribute('href'))
              .find(h => /^\/[A-Za-z0-9_]+\/status\/\d+$/.test(h || ''));
  if (!st) continue;
  const btn = [...a.querySelectorAll('button, [role=button]')].find(b => /(^|\. )Like$/.test((b.getAttribute('aria-label') || '').trim()));
  const liked = [...a.querySelectorAll('button, [role=button]')].some(b => /Liked$/.test((b.getAttribute('aria-label') || '').trim())
                                                                       || b.getAttribute('aria-pressed') === 'true' && /like/i.test(b.getAttribute('aria-label') || ''));
  const ad = /\bAd\b|Promoted/.test(a.innerText.slice(0, 300));
  out.push({status: st, author: st.split('/')[1], like: btn || null, liked: liked, ad: ad});
}
return out;"""


def like_visible(d, con, want, where) -> int:
    got = 0
    for _ in range(6):                       # a few screens
        if got >= want:
            break
        for p in d.execute_script(POSTS_JS) or []:
            if got >= want:
                break
            if p["liked"] or p["ad"] or not p["like"] or p["author"].lower() in SKIP_HANDLES \
                    or done_before(con, "like", p["status"]):
                continue
            try:
                human_click(d, p["like"])
            except Exception as e:
                log(f"   like click failed ({str(e)[:60]})")
                continue
            pause(2, 4)
            if state(d) != "OK":
                return -1
            ok = d.execute_script("""const a = [...document.querySelectorAll('article')].find(x =>
                    x.querySelector('a[href="' + arguments[0] + '"]'));
                return !!(a && [...a.querySelectorAll('button, [role=button]')].some(b =>
                    /Liked$/.test((b.getAttribute('aria-label') || '').trim())));""", p["status"])
            if not ok:
                log(f"   like not confirmed on {p['status']} - stopping likes here")
                return got
            record(con, "like", p["status"], where)
            got += 1
            log(f"   liked https://x.com{p['status']} ({where})")
            if got < want:
                pause(20, 60)
        d.execute_script("window.scrollBy({top: arguments[0], behavior: 'smooth'});", random.randint(500, 800))
        pause(3, 6)                          # 2026-12-30: just bring new posts on screen; the reading scroll comes after
    return got


FOLLOW_JS = r"""
// only the profile's own button: aria-label exactly 'Follow @<handle>' / 'Follow back @<handle>'
// ('You might like' in the side panel has buttons for OTHER handles)
const want = arguments[0].toLowerCase();
const bs = [...document.querySelectorAll('button, [role=button]')].filter(b => b.offsetWidth || b.offsetHeight);
const lab = b => (b.getAttribute('aria-label') || '').trim().toLowerCase();
const f = bs.find(b => lab(b) === 'follow @' + want || lab(b) === 'follow back @' + want);
const already = bs.some(b => lab(b) === 'following @' + want || lab(b) === 'unfollow @' + want);
return {btn: f || null, already: already};"""


def follow_on_profile(d, con, handle) -> str:
    """FOLLOWED / ALREADY / NO_BUTTON / FAIL / BLOCK"""
    r = d.execute_script(FOLLOW_JS, handle) or {}
    if r.get("already"):
        record(con, "already_following", handle)
        return "ALREADY"
    if not r.get("btn"):
        return "NO_BUTTON"
    try:
        human_click(d, r["btn"])
    except Exception:
        return "FAIL"
    pause(3, 6)
    if state(d) != "OK":
        return "BLOCK"
    if (d.execute_script(FOLLOW_JS, handle) or {}).get("already"):
        record(con, "follow", handle)
        return "FOLLOWED"
    shot(d, f"follow_unsure_{handle}")
    return "FAIL"


def cycle(d, con, n, likes, follows) -> tuple[int, int, str]:
    log(f"--- cycle {n}: {likes} like(s), {follows} follow(s)")
    st = go(d, "https://x.com/home")
    if st != "OK":
        return 0, 0, st
    # 2026-12-30 (user): liking and scrolling SEPARATE - first ALL the cycle's likes straight away on the timeline
    # (no reading scroll before), THEN scroll / read for a while without liking, then the profiles for the follow.
    pause(3, 6)
    got = like_visible(d, con, likes, "timeline")
    if got < 0:
        return 0, 0, state(d) or "BLOCK"
    log(f"   {got} like(s) done - now scrolling the timeline without liking")
    scroll_around(d, random.uniform(60, 120))
    # authors seen on the timeline -> open a few profiles
    authors = []
    for p in d.execute_script(POSTS_JS.replace("if (r.bottom < 80 || r.top > window.innerHeight - 80) continue;", "")) or []:
        h = p["author"]
        if h.lower() not in SKIP_HANDLES and h not in authors and not p["ad"]:
            authors.append(h)
    random.shuffle(authors)
    followed = 0
    for h in authors[:4]:
        st = go(d, f"https://x.com/{h}")
        if st != "OK":
            return got, followed, st
        log(f"   opened profile @{h}")
        scroll_around(d, random.uniform(20, 45))
        if got < likes:
            g = like_visible(d, con, 1, f"profile @{h}")
            if g < 0:
                return got, followed, "BLOCK"
            got += g
        if followed < follows and not done_before(con, "follow", h):
            d.execute_script("window.scrollTo({top: 0, behavior: 'smooth'});"); pause(2, 4)
            res = follow_on_profile(d, con, h)
            log(f"   follow @{h}: {res}")
            if res == "BLOCK":
                return got, followed, "BLOCK"
            if res == "FOLLOWED":
                followed += 1
                pause(60, 150)
        if got >= likes and followed >= follows:
            break
        pause(6, 15)
    return got, followed, "OK"


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--cycles", type=int, default=3)
    ap.add_argument("--likes", type=int, default=3, help="likes per cycle")
    ap.add_argument("--follows", type=int, default=1, help="follows per cycle")
    a = ap.parse_args()
    try:
        if time.time() < float(BLOCK_FILE.read_text().strip()):
            log("not run: 45-min pause after an X block"); return 0
    except Exception:
        pass
    con = db()
    d = open_driver()
    if not d:
        telegram("X engagement (@AppKiAawaz): NOT run", "Firefox did not open or the account is not logged in.\n"
                 "ACTION - open the AppKiAawaz Firefox (~/Downloads/Claudes/Twitter_AppKiAawaz/firefox_profile) and sign in to x.com")
        return 1
    tl = tf = 0
    stop = ""
    try:
        reattach = 0
        for n in range(1, a.cycles + 1):
            while True:
                try:
                    l, f, st = cycle(d, con, n, a.likes, a.follows)
                    break
                except Exception as e:      # the Selenium link to the browser can drop; the browser itself stays open
                    if "invalid session id" not in str(e) or reattach >= 3:
                        raise
                    reattach += 1
                    log(f"   Selenium lost the Edge connection - re-attaching ({reattach}/3), cycle {n} again")
                    pause(6, 15)
                    d = open_driver()
                    if not d:
                        raise RuntimeError("could not re-attach to Edge")
            tl += l; tf += f
            log(f"cycle {n} done: {l} like(s), {f} follow(s) ({st})")
            if st != "OK":
                stop = st; break
            if n < a.cycles:
                w = random.uniform(180, 360)
                log(f"next cycle in {w / 60:.1f} min"); time.sleep(w)
    except Exception as e:
        stop = f"error: {str(e).splitlines()[0][:120]}"
        log(stop)
    last = shot(d, "end")
    close_driver(d)
    summary = f"{tl} like(s), {tf} follow(s) in {a.cycles} cycle(s)"
    if stop == "BLOCK":
        BLOCK_FILE.write_text(str(time.time() + 45 * 60))
        telegram("X engagement (@AppKiAawaz): STOPPED", f"{summary}. X showed a block / limit page - stopped at "
                 "once, no X from this script for 45 min.\nACTION - check the account on x.com", last)
    elif stop == "LOGGED_OUT":
        telegram("X engagement (@AppKiAawaz): STOPPED", f"{summary}. x.com is logged out.\n"
                 "ACTION - sign in again in the AppKiAawaz Firefox profile", last)
    elif stop:
        telegram("X engagement (@AppKiAawaz): FAILED", f"{summary}. {stop}", last)
    else:
        telegram("X engagement (@AppKiAawaz)", summary, last)
    log("DONE:", summary, stop or "")
    return 0 if not stop else 1


if __name__ == "__main__":
    sys.exit(main())
