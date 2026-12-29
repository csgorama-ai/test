# 2026-12-28: LIVE test in front of Sandeep - ONE like on @AppKiAawaz, slowly, so he can watch the Edge window.
# The chosen Like button gets a red frame for 8 s before the click. If X does not take the click, two other click
# ways are tried on the SAME post (5-8 s apart): 1 CDP mouse (scheduled script) -> 2 Selenium click -> 3 JS click.
# Prints the button label before / after each try. Edge stays open 60 s at the end, then closes.
import json, random, subprocess, sys, time
sys.path.insert(0, "/Volumes/Seagate/Claudes/Twitter_AppKiAawaz_Engage")
sys.path.insert(0, "/Volumes/Seagate/Claudes/Twitter_Campaigns/Python_Scripts")
import post_msedcl_complaint as xb
import engage_x as ex

LOGF = "/Volumes/Seagate/Claudes/Twitter_AppKiAawaz_Engage/logs/_test_like_visible.log"
BTN_JS = r"""const art = [...document.querySelectorAll('article')].find(x => x.querySelector('a[href="' + arguments[0] + '"]'));
if (!art) return null;
const b = [...art.querySelectorAll('button, [role=button]')].find(b => /like/i.test(b.getAttribute('aria-label') || ''));
return b ? {label: b.getAttribute('aria-label'), pressed: b.getAttribute('aria-pressed'), testid: b.getAttribute('data-testid')} : null;"""
FIND_JS = r"""const art = [...document.querySelectorAll('article')].find(x => x.querySelector('a[href="' + arguments[0] + '"]'));
return art ? [...art.querySelectorAll('button, [role=button]')].find(b => /(^|\. )Likes?\. Like$|(^|\. )Like$/.test((b.getAttribute('aria-label') || '').trim())) : null;"""


def p(*a):
    line = time.strftime("%H:%M:%S ") + " ".join(str(x) for x in a)
    print(line, flush=True)
    with open(LOGF, "a", encoding="utf-8") as f:
        f.write(line + "\n")


def liked(d, s):
    b = d.execute_script(BTN_JS, s) or {}
    return (b.get("label") or "").strip().endswith("Liked") or b.get("pressed") == "true", b


d = xb.brave_driver()
if not d:
    p("Edge / X not available"); sys.exit(1)
try:
    subprocess.run(["osascript", "-e", 'tell application "Microsoft Edge" to activate'], capture_output=True)
    ex.go(d, "https://x.com/home")
    p("state:", ex.state(d))
    post = None
    for _ in range(4):
        for x in d.execute_script(ex.POSTS_JS) or []:
            if not (x["liked"] or x["ad"] or not x["like"] or x["author"].lower() in ex.SKIP_HANDLES):
                post = x; break
        if post:
            break
        d.execute_script("window.scrollBy({top: 600, behavior: 'smooth'})"); time.sleep(random.uniform(3, 6))
    if not post:
        p("no post to like on the home timeline"); sys.exit(2)
    s = post["status"]
    p("post:", "https://x.com" + s)
    btn = d.execute_script(FIND_JS, s) or post["like"]
    d.execute_script("arguments[0].scrollIntoView({block: 'center'}); arguments[0].style.outline = '4px solid red';", btn)
    p("BEFORE:", json.dumps(liked(d, s)[1]), "- red frame on the Like button, click in 8 s")
    time.sleep(8)
    ways = [("1 CDP mouse (scheduled script)", lambda b: ex.human_click(d, b)),
            ("2 Selenium click", lambda b: b.click()),
            ("3 JavaScript click", lambda b: d.execute_script("arguments[0].click();", b))]
    for name, fn in ways:
        btn = d.execute_script(FIND_JS, s)
        if not btn:
            ok, info = liked(d, s)
            p(f"[{name}] no unliked Like button any more - liked: {ok} {json.dumps(info)}")
            break
        p(f"[{name}] clicking ...")
        try:
            fn(btn)
        except Exception as e:  # noqa: BLE001
            p(f"[{name}] click error: {str(e).splitlines()[0][:100]}")
        ok = False
        for _ in range(3):
            time.sleep(random.uniform(2, 3))
            ok, info = liked(d, s)
            if ok:
                break
        p(f"[{name}] AFTER: liked={ok} {json.dumps(info)} | page: {ex.state(d)}")
        d.save_screenshot(f"/Volumes/Seagate/Claudes/Twitter_AppKiAawaz_Engage/logs/_test_like_{name[0]}.png")
        if ok:
            p(f"RESULT: the like worked with way {name}")
            break
        time.sleep(random.uniform(5, 8))
    else:
        p("RESULT: none of the 3 ways was taken by X")
    if "--keep-open" in sys.argv:
        p("Edge is LEFT OPEN for Sandeep (user 2026-12-28) - close it by hand when done")
    else:
        p("Edge stays open 60 s so you can look, then closes")
        time.sleep(60)
finally:
    if "--keep-open" not in sys.argv:
        xb.close_brave(d)
