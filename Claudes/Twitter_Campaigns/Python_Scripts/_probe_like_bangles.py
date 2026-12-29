# 2026-12-28 diagnosis on @bangles65 (user: verified paid account; test here).
# Test A: ONE like WITHOUT a search (first suitable post on the home timeline).
# Test B: search (founder words, as like_founders.py) and like the TOP 3 results.
# For every like: button attributes before / after, script check, toast / block text, screenshot.
# At the end: which test posts are in the account's Likes list. Human pace (60-150 s between likes), no replies.
import json, os, random, subprocess, sys, time, urllib.parse
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import x_poster
import like_founders as lf

OUT = os.path.join(lf.LOGS_DIR, "_probe_like_bangles")
os.makedirs(OUT, exist_ok=True)
BTN_JS = r"""
const art = [...document.querySelectorAll('article')].find(x => x.querySelector('a[href="' + arguments[0] + '"]'));
if (!art) return null;
return [...art.querySelectorAll('button, [role=button]')].map(b => ({
   label: b.getAttribute('aria-label'), testid: b.getAttribute('data-testid'), pressed: b.getAttribute('aria-pressed')}))
  .filter(b => /like|heart/i.test((b.label || '') + ' ' + (b.testid || '')) || b.pressed !== null);"""
HREFS_JS = "return [...document.querySelectorAll('article a[href*=\"/status/\"]')].map(a => a.getAttribute('href'))"
TOAST_JS = "const t = document.querySelector('[data-testid=\"toast\"], [role=alert]'); return t ? t.innerText : ''"
results = []


LOGF = os.path.join(OUT, "probe.log")
def p(*a):
    line = time.strftime("%H:%M:%S ") + " ".join(str(x) for x in a)
    with open(LOGF, "a", encoding="utf-8") as f:
        f.write(line + "\n")


def shot(d, name):
    f = os.path.join(OUT, time.strftime("%Y%m%d_%H%M%S_") + name + ".png")
    d.save_screenshot(f); p("screenshot", f)


def candidates(d, want):
    out, seen = [], set()
    for _ in range(5):
        for post in d.execute_script(lf.POSTS_JS) or []:
            s = post["status"]
            if s in seen:
                continue
            seen.add(s)
            if post["liked"] or post["ad"] or post["reply"] or not post.get("btn") \
                    or post["author"].lower() == lf.ACCOUNT or lf.SKIP_RE.search(post.get("text") or ""):
                continue
            out.append(post)
            if len(out) >= want:
                return out
        d.execute_script("window.scrollBy(0, 700)"); time.sleep(random.uniform(3, 6))
    return out


def like_one(d, post, tag):
    s = post["status"]
    p(f"[{tag}] candidate {s}: {(post.get('text') or '')[:90]!r}")
    p(f"[{tag}] BEFORE:", json.dumps(d.execute_script(BTN_JS, s)))
    # buttons are re-found right before the click (the page may have re-rendered while we waited)
    fresh = next((x for x in (d.execute_script(lf.POSTS_JS) or []) if x["status"] == s and x.get("btn")), None)
    lf.click_like(d, (fresh or post)["btn"])
    time.sleep(random.uniform(3, 5))
    after = d.execute_script(BTN_JS, s)
    ok = bool(d.execute_script(lf.CONFIRM_JS, s))
    toast = d.execute_script(TOAST_JS) or ""
    p(f"[{tag}] AFTER:", json.dumps(after))
    p(f"[{tag}] script check confirmed: {ok} | toast: {toast or 'none'} | block text: {lf.blocked(d) or 'none'}")
    shot(d, f"{tag}_after")
    results.append({"test": tag, "status": s, "confirmed": ok, "toast": toast})


d = x_poster.get_driver()
if d is None:
    p("Firefox / X not available"); sys.exit(1)
try:
    lf.goto(d, "https://x.com/home")
    me = lf.logged_in_handle(d); p("logged in as", me)
    if me.lower() != lf.ACCOUNT:
        sys.exit(2)
    # --- Test A: no search, home timeline (done 20:40, liked: pink heart; skipped with --skip-a) ---
    if "--skip-a" not in sys.argv:
        c = candidates(d, 1)
        if c:
            like_one(d, c[0], "A_home")
        else:
            p("[A_home] no suitable post on the home timeline")
    lf.pause(60, 150)
    # --- Test B: search, top 3 ---
    q = f"{lf.GROUPS[0]} lang:en -filter:replies min_faves:5 {lf.NOISE}"
    p("[B] query:", q)
    lf.goto(d, "https://x.com/search?q=" + urllib.parse.quote(q) + "&src=typed_query&f=live")
    top = candidates(d, int(sys.argv[sys.argv.index("--n") + 1]) if "--n" in sys.argv else 3)
    p(f"[B] {len(top)} candidate(s)")
    for i, post in enumerate(top, 1):
        if i > 1:
            lf.pause(60, 150)
        like_one(d, post, f"B_search{i}")
        if lf.blocked(d):
            p("block text seen - stopping"); break
    # --- Likes list ---
    lf.pause(8, 14)
    lf.goto(d, "https://x.com/bangles65/likes")
    hrefs = set(d.execute_script(HREFS_JS) or [])
    shot(d, "Z_likes_list")
    for r in results:
        r["in_likes_list"] = r["status"] in hrefs
    p("RESULTS:", json.dumps(results))
finally:
    time.sleep(random.uniform(2, 4))
    subprocess.run(["pkill", "-f", "--", f"-profile {os.path.join(lf.ROOT_DIR, 'firefox_profile')}"], capture_output=True)
