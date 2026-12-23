#!/usr/bin/env python3
"""GPT Guru comment campaign on college hackathon posts (user 2026-12-22), account @internsafar2026 (Brave, port 9227).
Input: the cleaned CSV from search_hackathons.py. One comment per account, past events skipped, a comment never
posted twice (data/comments_done.csv). Human speed: 6-15 s per page load, key-by-key typing (60-140 ms), 3-7 s after
the form step, 0.6-1.8 s before clicks, 60-150 s between comments. Block page -> stop + 45-min cool-down.
    python3 comment_gpt_guru.py --csv data/hackathons_..._clean.csv [--max N] [--dry-run]
"""
from __future__ import annotations
import csv, os, random, re, subprocess, sys, time, urllib.request
from pathlib import Path
from playwright.sync_api import sync_playwright

HERE = Path(__file__).resolve().parent
PROFILE = Path.home() / "Downloads" / "Claudes" / "Instagram_Internsafar" / "brave_profile"
PORT = 9227
BRAVE = "/Applications/Brave Browser.app/Contents/MacOS/Brave Browser"
LOCK = Path("/Volumes/Seagate/Claudes/shared/ig_run.lock")
BLOCK_FILE = HERE / "logs" / "block_until.txt"
OTHER_BLOCKS = [Path("/Volumes/Seagate/Claudes/Instagram_Certificates/logs/block_until.txt")]
DONE = HERE / "data" / "comments_done.csv"
ME = "internsafar2026"
CSV_IN = Path(sys.argv[sys.argv.index("--csv") + 1]) if "--csv" in sys.argv else None
MAX = int(sys.argv[sys.argv.index("--max") + 1]) if "--max" in sys.argv else 50
DRY = "--dry-run" in sys.argv
LOG = HERE / "logs" / f"comments_{time.strftime('%Y%m%d_%H%M%S')}.log"
BLOCK_RE = re.compile(r"try again later|action blocked|we restrict certain activity|suspicious activity|"
                      r"too many|temporarily blocked|couldn.t post comment", re.I)

OPENINGS = [
    "Wishing all the teams at {ev} the very best! 🚀",
    "Great initiative, {ev} looks exciting! 👏",
    "All the best to every participant of {ev}! 💡",
    "Love seeing students build at {ev}! 🔥",
]
BODIES = [
    "Students who enjoy solving problems with AI may also like GPT Guru, a FREE intercollegiate AI problem-solving "
    "contest by PlacementHub. Individual entry, first prize ₹10,000. Details: www.placementhub.online",
    "If your students like AI challenges, GPT Guru is a FREE intercollegiate AI problem-solving contest by "
    "PlacementHub: individual participation, first prize ₹10,000. More at www.placementhub.online",
    "For students keen on AI: GPT Guru, the intercollegiate AI problem-solving contest by PlacementHub, is 100% FREE "
    "with a ₹10,000 first prize (individual entry). Info: www.placementhub.online",
]


def log(*a):
    line = time.strftime("%H:%M:%S ") + " ".join(str(x) for x in a)
    print(line, flush=True)
    LOG.parent.mkdir(exist_ok=True)
    with open(LOG, "a", encoding="utf-8") as f:
        f.write(line + "\n")


def pause(a, b):
    time.sleep(random.uniform(a, b))


def telegram(title, body):
    try:
        sys.path.insert(0, "/Volumes/Seagate/Claudes/shared")
        from ntfy_gate import _telegram
        _telegram(title, body)
    except Exception as e:
        log("Telegram failed:", e)


def cdp_up() -> bool:
    try:
        urllib.request.urlopen(f"http://127.0.0.1:{PORT}/json/version", timeout=3).read(); return True
    except Exception:
        return False


def close_brave():
    subprocess.run(["pkill", "-f", "--", f"--user-data-dir={PROFILE}"], capture_output=True)
    for _ in range(15):
        if not cdp_up():
            break
        time.sleep(1)


def open_brave() -> bool:
    close_brave()
    subprocess.Popen([BRAVE, f"--user-data-dir={PROFILE}", f"--remote-debugging-port={PORT}", "--no-first-run",
                      "--hide-crash-restore-bubble", "about:blank"], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    for _ in range(40):
        if cdp_up():
            time.sleep(3); return True
        time.sleep(1)
    return False


def event_name(r: dict) -> str:
    ev = (r.get("Event") or "").strip()
    if not ev or len(ev) > 45 or ev.lower().startswith(("hour ", "a ", "introducing", "national", "one team")):
        return "this hackathon"
    return ev


def targets() -> list[dict]:
    done = set()
    if DONE.exists():
        done = {x["Post link"] for x in csv.DictReader(DONE.open(encoding="utf-8-sig")) if x["Result"] in ("POSTED", "ALREADY", "SKIP", "UNSURE")}
    out, accounts = [], set()
    if DONE.exists():                      # one comment per account across all runs
        accounts = {x["Account"] for x in csv.DictReader(DONE.open(encoding="utf-8-sig")) if x["Result"] in ("POSTED", "UNSURE")}
    for r in csv.DictReader(CSV_IN.open(encoding="utf-8-sig")):
        acc = (r.get("Instagram account") or "").strip()
        posted = (r.get("Posted on") or "")[:4]
        dy = [int(x) for x in re.findall(r"20\d\d", r.get("Event dates (from caption)") or "")]
        past = "past event" in (r.get("Note") or "") or (dy and max(dy) < 2026) or (posted.isdigit() and int(posted) < 2026) \
            or (r.get("Posted on") or "").startswith("2026-0")       # posts older than ~3 months: event most likely over
        if past or r["Post link"] in done or acc in accounts:
            continue
        accounts.add(acc)
        out.append(r)
    return out


def record(r, result, detail, text=""):
    new = not DONE.exists()
    DONE.parent.mkdir(exist_ok=True)
    with DONE.open("a", encoding="utf-8-sig" if new else "utf-8", newline="") as fh:
        w = csv.writer(fh)
        if new:
            w.writerow(["At", "Account", "Post link", "Result", "Detail", "Comment"])
        w.writerow([time.strftime("%Y-%m-%d %H:%M:%S"), r.get("Instagram account"), r["Post link"], result, detail, text])


def shot(page, name):
    try:
        page.screenshot(path=str(HERE / "logs" / name))
    except Exception:
        pass


def comment_one(page, r: dict, text: str) -> tuple[str, str]:
    page.goto(r["Post link"], timeout=60000); pause(6, 15)
    body = page.inner_text("body")[:6000]
    if BLOCK_RE.search(body):
        return "BLOCK", "block page on load"
    if "accounts/login" in page.url or page.locator("input[name='username']").count():
        return "LOGGED_OUT", "login page"
    if page.locator(f"main a[href='/{ME}/']").count() or page.locator(f"article a[href='/{ME}/']").count():
        return "ALREADY", f"@{ME} already commented"
    if re.search(r"comments on this post have been limited|commenting (has been|is) turned off|comments are turned off", body, re.I):
        return "SKIP", "comments limited / turned off by the account"
    box = page.locator("textarea[aria-label*='omment'], textarea[placeholder*='omment']").first
    if not box.count() or not box.is_visible():
        icon = page.locator("svg[aria-label='Comment']").first
        if icon.count():
            pause(0.6, 1.8); icon.click(); pause(2, 3)
        box = page.locator("textarea[aria-label*='omment'], textarea[placeholder*='omment']").first
    if not box.count() or not box.is_visible():
        return "FAIL", "comments turned off or no comment box"
    if DRY:
        return "DRY", "comment box found"
    pause(0.6, 1.8); box.click(); pause(1.5, 2.5)
    for i, line in enumerate(text.split("\n")):
        page.keyboard.type(line, delay=random.randint(60, 140))
        if i < len(text.split("\n")) - 1:
            page.keyboard.press("Shift+Enter"); pause(0.3, 0.9)
    pause(3, 7)
    typed = page.locator("textarea[aria-label*='omment'], textarea[placeholder*='omment']").first.input_value()
    if re.sub(r"\s", "", typed) != re.sub(r"\s", "", text):
        shot(page, f"mismatch_{int(time.time())}.png")
        page.keyboard.press("Meta+A"); page.keyboard.press("Backspace")
        return "FAIL", f"typed text did not match ({len(typed)}/{len(text)} chars) - not posted"
    btn = page.locator("div[role=button]:text-is('Post'), button:text-is('Post')").last
    if not btn.count():
        return "FAIL", "Post button not found"
    pause(0.6, 1.8); btn.click()
    time.sleep(6)
    body = page.inner_text("body")[:8000]
    if BLOCK_RE.search(body):
        shot(page, f"block_{int(time.time())}.png")
        return "BLOCK", "block message after Post"
    if text.split("\n")[-1][:40] in body or page.locator(f"a[href='/{ME}/']").count():
        return "POSTED", "comment visible"
    shot(page, f"unsure_{int(time.time())}.png")
    return "UNSURE", "Post clicked, comment not seen on the page"


def main() -> int:
    if not CSV_IN or not CSV_IN.exists():
        log("give --csv FILE"); return 1
    for bf in [BLOCK_FILE, *OTHER_BLOCKS]:
        try:
            if time.time() < float(bf.read_text().strip()):
                log(f"not run: Instagram cool-down after a block ({bf})"); return 1
        except Exception:
            pass
    try:
        pid = int(LOCK.read_text().strip()); os.kill(pid, 0)
        log(f"not run: another Instagram run holds the lock (pid {pid})"); return 1
    except Exception:
        pass
    todo = targets()[:MAX]
    log(f"{len(todo)} post(s) to comment on{' (DRY RUN)' if DRY else ''}")
    LOCK.write_text(str(os.getpid()))
    res = {"POSTED": 0, "ALREADY": 0, "SKIP": 0, "FAIL": 0, "UNSURE": 0, "DRY": 0}
    stop = ""
    try:
        if not open_brave():
            log("Brave did not start"); return 1
        with sync_playwright() as p:
            state = {"br": None, "page": None}

            def fresh_page(reopen: bool = False):
                if reopen or state["br"] is None or not state["br"].is_connected():
                    if reopen:
                        log("   reopening Brave")
                        if not open_brave():
                            raise RuntimeError("Brave did not start")
                    state["br"] = p.chromium.connect_over_cdp(f"http://127.0.0.1:{PORT}")
                ctx = state["br"].contexts[0]
                time.sleep(4)                           # Brave restores old tabs: work in a fresh one
                pg = ctx.new_page()
                for old in list(ctx.pages):
                    if old != pg:
                        try:
                            old.close()
                        except Exception:
                            pass
                pg.on("close", lambda *_: log("   (the tab was closed)"))
                state["page"] = pg
                return pg

            page = fresh_page()
            recoveries = 0
            for n, r in enumerate(todo, 1):
                text = random.choice(OPENINGS).format(ev=event_name(r)) + "\n" + BODIES[(n - 1) % len(BODIES)]
                log(f"[{n}/{len(todo)}] {r['Instagram account']} | {r['Post link']}")
                for attempt in (1, 2):
                    try:
                        result, detail = comment_one(page, r, text)
                    except Exception as e:
                        result, detail = "FAIL", str(e).splitlines()[0][:120]
                    if result == "FAIL" and "has been closed" in detail and recoveries < 3:
                        recoveries += 1
                        log(f"   {detail} - recovery {recoveries}/3, retrying this post once")
                        try:
                            page = fresh_page(reopen=not state["br"].is_connected())
                        except Exception as e:
                            page = fresh_page(reopen=True)
                        pause(6, 15)
                        if attempt == 1:
                            continue
                    break
                log(f"   {result}: {detail}")
                if result in ("BLOCK", "LOGGED_OUT"):
                    stop = result; break
                if result == "FAIL" and "has been closed" in detail:
                    stop = "BROWSER"; log("   browser keeps closing - stopping the run"); break
                res[result] = res.get(result, 0) + 1
                if result != "DRY":
                    record(r, result, detail, text if result in ("POSTED", "UNSURE") else "")
                if n < len(todo):
                    gap = random.uniform(60, 150) if result in ("POSTED", "UNSURE") else random.uniform(6, 15)
                    log(f"   next in {gap:.0f}s"); time.sleep(gap)
            try:
                page.goto("about:blank")
            except Exception:
                pass
    finally:
        try:
            if LOCK.read_text().strip() == str(os.getpid()):
                LOCK.unlink()
        except Exception:
            pass
        close_brave()
    if stop == "BLOCK":
        BLOCK_FILE.write_text(str(time.time() + 45 * 60))
        log("[STOP] Instagram block - no Instagram from this script for 45 min")
    summary = (f"posted {res['POSTED']}, already there {res['ALREADY']}, comments limited {res['SKIP']}, failed {res['FAIL']}, unsure {res['UNSURE']}"
               + (f", dry {res['DRY']}" if DRY else ""))
    log("DONE:", summary)
    if not DRY:
        extra = {"BLOCK": "\nACTION - Instagram showed a block; paused 45 min, no retry from me.",
                 "BROWSER": "\nACTION - the Brave tab kept closing; stopped (see logs).",
                 "LOGGED_OUT": "\nACTION - Instagram logged out: run 00_FIRST_TIME_LOGIN_Internsafar_Brave.command"}.get(stop, "")
        telegram("Instagram GPT Guru hackathon comments", f"@{ME}: {summary}. List: Instagram_Hackathon_Search/data/comments_done.csv{extra}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
