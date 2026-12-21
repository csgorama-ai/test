"""Post the competition certificates on Instagram (user 2026-12-20, task 50) - for now on @internsafar2026 (Brave,
profile ~/Downloads/Claudes/Instagram_Internsafar/brave_profile, debug port 9227); later PlacementHub Official.

Runs UNATTENDED (user 2026-12-20): a fresh Brave for every post (opened, one post, closed).
Folders (Seagate):
  input/        certificates to post (PNG / JPG)
  processed/    moved here once Instagram confirms "post shared"
  needs_check/  moved here when the result is unclear (Share clicked, no confirmation) - NEVER reposted
                automatically; look at the profile, then move the file back to input/ only if it is not there.
Caption from the file name: PlacementHub_Certificate_<First>_<Last>_<Winner|Winner_2ND|Full_College>.png
Pace (user rule for posts): 60-150 s between posts, 3-7 s after each step, 0.6-1.8 s before clicks.
Safety:
  - max 10 posts per run (--max N to change);
  - not while another Instagram run uses this Brave (shared/ig_run.lock or the college comment scripts);
  - holds shared/ig_run.lock while running (one Instagram run at a time; the comment launchers respect it);
  - block / "try again later" -> stop, no Instagram for 45 min (logs/block_until.txt), Telegram;
  - logged out -> stop, Telegram with the login launcher to use;
  - 2 failures in a row -> stop.
Telegram at the end only when something was posted or needs action (counts + ACTION lines).
    python3 post_certificates.py [--dry-run] [--max N]      # dry run: goes up to the caption, does NOT share
Log: logs/post_certificates_<time>.log
"""
from __future__ import annotations
import os, random, re, shutil, subprocess, sys, time, urllib.request
from pathlib import Path
from playwright.sync_api import sync_playwright

HERE = Path(__file__).resolve().parent
INPUT, DONE, CHECK = HERE / "input", HERE / "processed", HERE / "needs_check"
PROFILE = Path.home() / "Downloads" / "Claudes" / "Instagram_Internsafar" / "brave_profile"
PORT = 9227
BRAVE = "/Applications/Brave Browser.app/Contents/MacOS/Brave Browser"
LOCK = Path("/Volumes/Seagate/Claudes/shared/ig_run.lock")
BLOCK_FILE = HERE / "logs" / "block_until.txt"
LOGIN_LAUNCHER = "/Volumes/Seagate/Claudes/Instagram_College_Comments/launchers/00_FIRST_TIME_LOGIN_Internsafar_Brave.command"
DRY = "--dry-run" in sys.argv
MAX = int(sys.argv[sys.argv.index("--max") + 1]) if "--max" in sys.argv else 10
LOG = HERE / "logs" / f"post_certificates_{time.strftime('%Y%m%d_%H%M%S')}.log"
BLOCK_RE = re.compile(r"try again later|action blocked|we restrict certain activity|suspicious activity|"
                      r"too many|temporarily blocked", re.I)
# caption details per batch: event.json next to this script (2026-12-20; first batch was iLEAD Kolkata)
import json as _json
_EV = _json.loads((HERE / "event.json").read_text(encoding="utf-8"))
EVENT, COLLEGE, DATES, TAGS = _EV["event"], _EV["college"], _EV["dates"], _EV["tags"]


def log(*a):
    line = time.strftime("%H:%M:%S ") + " ".join(str(x) for x in a)
    print(line, flush=True)
    LOG.parent.mkdir(exist_ok=True)
    with open(LOG, "a", encoding="utf-8") as f:
        f.write(line + "\n")


def pause(a, b):
    time.sleep(random.uniform(a, b))


def telegram(title: str, body: str):
    try:
        sys.path.insert(0, "/Volumes/Seagate/Claudes/shared")
        from ntfy_gate import _telegram
        _telegram(title, body)
    except Exception as e:
        log(f"    (Telegram not sent: {e})")


def caption_for(p: Path) -> str:
    stem = p.stem.replace("PlacementHub_Certificate_", "")
    kind = "participant"
    if stem.endswith("_Winner_2ND"):
        kind, stem = "second", stem[: -len("_Winner_2ND")]
    elif stem.endswith("_Winner"):
        kind, stem = "winner", stem[: -len("_Winner")]
    elif stem.endswith("_Full_College"):
        stem = stem[: -len("_Full_College")]
    name = stem.replace("_", " ").strip()
    if kind == "winner":
        head = f"Congratulations, {name}! Winner of the PlacementHub {EVENT}."
    elif kind == "second":
        head = f"Congratulations, {name}, on securing 2nd position in the PlacementHub {EVENT}!"
    else:
        head = f"Well done, {name}, for taking part in the PlacementHub {EVENT}."
    return (f"{head}\n\n{COLLEGE} | {DATES}.\n"
            f"Thank you for your creativity, teamwork and problem-solving.\n\n{TAGS}")


def lock_pid() -> int:
    try:
        pid = int(LOCK.read_text().strip()); os.kill(pid, 0); return pid
    except Exception:
        return 0           # no lock, or a stale one


def brave_busy() -> str:
    """Another Instagram run on this Brave? (the comment / DM launchers hold shared/ig_run.lock with their PID and
    refuse to start while it holds a live PID - so this run takes the same lock)."""
    pid = lock_pid()
    if pid and pid != os.getpid():
        return f"an Instagram run holds shared/ig_run.lock (PID {pid})"
    r = subprocess.run(["pgrep", "-f", "college_suite"], capture_output=True, text=True)
    return "an Instagram comment run is going" if r.stdout.strip() else ""


def cdp_up() -> bool:
    try:
        urllib.request.urlopen(f"http://127.0.0.1:{PORT}/json/version", timeout=3).read(); return True
    except Exception:
        return False


def close_brave():
    # "--" needed: the pattern starts with "--" and pkill would read it as an option
    subprocess.run(["pkill", "-f", "--", f"--user-data-dir={PROFILE}"], capture_output=True)
    for _ in range(15):
        if not cdp_up():
            break
        time.sleep(1)
    time.sleep(2)


def open_brave() -> bool:
    close_brave()          # always a fresh browser for each post
    subprocess.Popen([BRAVE, f"--user-data-dir={PROFILE}", f"--remote-debugging-port={PORT}", "--no-first-run",
                      "--hide-crash-restore-bubble", "about:blank"],
                     stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    for _ in range(40):
        if cdp_up():
            time.sleep(3); return True
        time.sleep(1)
    return False


def click_text(page, rx, scope="[role=dialog]") -> bool:
    loc = page.locator(f"{scope} div[role=button], {scope} button").filter(has_text=re.compile(rx, re.I))
    for i in range(loc.count()):
        el = loc.nth(i)
        try:
            if el.is_visible() and re.fullmatch(rx, (el.inner_text() or "").strip(), re.I):
                pause(0.6, 1.8); el.click(); return True
        except Exception:
            continue
    return False


def shot(page, name: str):
    try:
        page.screenshot(path=str(HERE / "logs" / name))
    except Exception:
        pass


def post_one(page, img: Path, caption: str) -> tuple[str, str]:
    """Returns (result, detail); result = POSTED | DRY | FAIL (nothing shared) | UNSURE (Share clicked) |
    BLOCK | LOGGED_OUT."""
    page.goto("https://www.instagram.com/", timeout=60000); pause(6, 12)
    body = page.inner_text("body")[:3000]
    if BLOCK_RE.search(body):
        return "BLOCK", "block page on load"
    if "accounts/login" in page.url or page.locator("input[name='username']").count():
        return "LOGGED_OUT", "login page shown"
    # left sidebar create icon: labelled "New post" / "Create" or (narrow layout, Dec 2026) "Post"
    create = None
    for lab in ("New post", "Create", "Post"):
        loc = page.locator(f"svg[aria-label='{lab}']")
        for i in range(loc.count()):
            bb = loc.nth(i).bounding_box()
            if bb and bb["x"] < 260:
                create = loc.nth(i); break
        if create:
            break
    if not create:
        shot(page, f"fail_create_{img.stem}.png")
        return "FAIL", "no Create / New post button"
    pause(0.6, 1.8); create.click(); pause(3, 7)
    fi = page.locator("[role=dialog] input[type=file], input[type=file][accept*='image']").first
    if not fi.count():
        # a small menu (Post / Live / AI) opened instead of the upload box
        sub = page.locator("a, div[role=button], span").filter(has_text=re.compile(r"^Post$"))
        for i in range(sub.count()):
            el = sub.nth(i); bb = el.bounding_box()
            if el.is_visible() and bb and bb["x"] > 60:
                pause(0.6, 1.8); el.click(); pause(3, 7); break
    fi = page.locator("[role=dialog] input[type=file], input[type=file][accept*='image']").first
    try:
        fi.set_input_files(str(img), timeout=15000)
    except Exception as e:
        shot(page, f"fail_upload_{img.stem}.png")
        return "FAIL", f"file upload box not found ({str(e).splitlines()[0][:60]})"
    pause(4, 7)
    # crop step: keep the whole certificate (aspect "Original" instead of the default square)
    crop = page.locator("[role=dialog] svg[aria-label='Select crop' i]")
    if crop.count():
        pause(0.6, 1.8); crop.first.click(); pause(1.5, 3)
        orig = page.locator("[role=dialog] span, [role=dialog] div[role=button]").filter(has_text=re.compile(r"^Original$"))
        if orig.count():
            pause(0.6, 1.8); orig.first.click(); pause(1.5, 3)
        else:
            log("    note: no 'Original' crop option - posting the default crop")
    else:
        log("    note: no crop button - posting the default crop")
    for step in ("crop", "edit"):
        if not click_text(page, r"Next"):
            shot(page, f"fail_{step}_{img.stem}.png")
            return "FAIL", f"no Next on the {step} step"
        pause(3, 7)
    box = page.locator("[role=dialog] div[aria-label^='Write a caption'], [role=dialog] div[contenteditable=true], "
                       "[role=dialog] textarea").first
    try:
        box.wait_for(state="visible", timeout=15000)
    except Exception:
        shot(page, f"fail_caption_{img.stem}.png")
        return "FAIL", "no caption box"
    pause(0.6, 1.8); box.click()
    for ch in caption:
        if ch == "\n":
            page.keyboard.press("Shift+Enter")
        else:
            page.keyboard.type(ch)
        time.sleep(random.uniform(0.06, 0.14))
    pause(3, 7)
    if DRY:
        shot(page, f"dry_{img.stem}.png")
        return "DRY", "dry run - not shared"
    if not click_text(page, r"Share"):
        shot(page, f"fail_share_{img.stem}.png")
        return "FAIL", "no Share button"
    # from here on the post may exist - any doubt means UNSURE (never reposted automatically)
    try:
        for _ in range(40):
            time.sleep(3)
            t = page.inner_text("body")[:4000]
            if re.search(r"your post has been shared|post shared", t, re.I):
                pause(2, 4)
                return "POSTED", ""
            if BLOCK_RE.search(t):
                shot(page, f"block_{img.stem}.png")
                return "BLOCK", "block message after Share"
    except Exception as e:
        return "UNSURE", f"browser lost after Share ({str(e).splitlines()[0][:60]})"
    shot(page, f"unsure_{img.stem}.png")
    return "UNSURE", "no 'post shared' confirmation within 2 min"


def main() -> int:
    for d in (INPUT, DONE, CHECK, HERE / "logs"):
        d.mkdir(exist_ok=True)
    files = sorted(p for p in INPUT.iterdir() if p.suffix.lower() in (".png", ".jpg", ".jpeg") and not p.name.startswith("._"))
    if not files:
        log("nothing in input/"); return 0
    if BLOCK_FILE.exists():
        try:
            until = float(BLOCK_FILE.read_text().strip())
        except Exception:
            until = 0
        if time.time() < until:
            log(f"not run: Instagram block cool-down until {time.strftime('%H:%M', time.localtime(until))}"); return 0
        BLOCK_FILE.unlink(missing_ok=True)
    why = brave_busy()
    if why:
        log(f"not run: {why}"); return 0
    LOCK.write_text(str(os.getpid()))      # comment / DM launchers wait for us
    posted = failed = unsure = 0
    actions: list[str] = []
    fails_in_row = 0
    todo = files[:MAX]
    log(f"{'DRY RUN' if DRY else 'LIVE'}: {len(files)} certificate(s) in input/, this run {len(todo)}")
    try:
        with sync_playwright() as p:
            for n, img in enumerate(todo, 1):
                why = brave_busy()
                if why:
                    log(f"[STOP] {why} - the rest waits for the next run"); break
                cap = caption_for(img)
                log(f"[{n}/{len(todo)}] {img.name}\n    caption: {cap.splitlines()[0]}")
                if not open_brave():
                    res, err = "FAIL", "Brave did not start"
                else:
                    try:
                        b = p.chromium.connect_over_cdp(f"http://127.0.0.1:{PORT}")
                        ctx = b.contexts[0] if b.contexts else b.new_context()
                        page = ctx.pages[0] if ctx.pages else ctx.new_page()
                        res, err = post_one(page, img, cap)
                    except Exception as e:
                        res, err = "FAIL", f"browser error before Share ({str(e).splitlines()[0][:80]})"
                    try:
                        b.close()
                    except Exception:
                        pass
                close_brave()                     # one post per browser session
                if res == "POSTED":
                    shutil.move(str(img), str(DONE / img.name)); posted += 1; fails_in_row = 0
                    log("    POSTED -> moved to processed/")
                elif res == "DRY":
                    posted += 1; fails_in_row = 0; log(f"    {err}")
                elif res == "UNSURE":
                    shutil.move(str(img), str(CHECK / img.name)); unsure += 1
                    log(f"    UNSURE: {err} -> moved to needs_check/ (not reposted)")
                    actions.append(f"check the profile for {img.stem.replace('PlacementHub_Certificate_', '')}; "
                                   f"if missing, move it from needs_check/ back to input/")
                    fails_in_row += 1
                elif res == "BLOCK":
                    BLOCK_FILE.write_text(str(time.time() + 45 * 60)); failed += 1
                    log("[STOP] Instagram block / 'try again later' - no posting for 45 min")
                    actions.append("Instagram showed a block - wait; the next run starts after 45 min at the earliest")
                    break
                elif res == "LOGGED_OUT":
                    failed += 1
                    log("[STOP] @internsafar2026 is logged out")
                    actions.append(f"log in to @internsafar2026: double-click {Path(LOGIN_LAUNCHER).name}")
                    break
                else:
                    failed += 1; fails_in_row += 1; log(f"    FAILED: {err} (left in input/)")
                if fails_in_row >= 2:
                    log("    2 failures in a row - stopping")
                    actions.append("2 failures in a row - see the log / logs/fail_*.png")
                    break
                if n < len(todo):
                    gap = random.uniform(60, 150) if not DRY else random.uniform(6, 15)
                    log(f"    waiting {gap:.0f} s"); time.sleep(gap)
    finally:
        close_brave()
        if lock_pid() == os.getpid():
            LOCK.unlink(missing_ok=True)
    left = len([f for f in INPUT.iterdir() if f.suffix.lower() in (".png", ".jpg", ".jpeg") and not f.name.startswith("._")])
    log(f"DONE: {'checked' if DRY else 'posted'} {posted}, failed {failed}, unclear {unsure}, left in input/ {left}")
    if not DRY and (posted or failed or unsure):
        body = f"{posted} posted, {failed} failed" + (f", {unsure} unclear" if unsure else "") + f", {left} left."
        if failed and not actions:
            actions.append(f"see {LOG.name}")
        body += "".join(f"\nACTION - {a}" for a in actions)
        telegram("Instagram certificates (@internsafar2026)", body)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
