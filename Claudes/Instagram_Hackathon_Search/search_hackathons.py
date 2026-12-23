#!/usr/bin/env python3
"""Instagram search: college hackathons (user 2026-12-22). READ ONLY - no likes, follows, comments or posts.
Uses the @internsafar2026 Brave profile (port 9227) like the other Instagram scripts, one page at a time at human pace
(6-15 s between page loads). Stops after MAX records, on a block page (45-min cool-down) or when logged out.
Output: data/hackathons_<date>.csv, sent on Telegram.
    python3 search_hackathons.py [--max 20]
"""
from __future__ import annotations
import csv, os, random, re, subprocess, sys, time, urllib.parse, urllib.request
from pathlib import Path
from playwright.sync_api import sync_playwright

HERE = Path(__file__).resolve().parent
PROFILE = Path.home() / "Downloads" / "Claudes" / "Instagram_Internsafar" / "brave_profile"
PORT = 9227
BRAVE = "/Applications/Brave Browser.app/Contents/MacOS/Brave Browser"
LOCK = Path("/Volumes/Seagate/Claudes/shared/ig_run.lock")
BLOCK_FILES = [HERE / "logs" / "block_until.txt",
               Path("/Volumes/Seagate/Claudes/Instagram_Certificates/logs/block_until.txt")]
MAX = int(sys.argv[sys.argv.index("--max") + 1]) if "--max" in sys.argv else 20
MAX_LOADS = 160
HARD_STOP_MIN = float(sys.argv[sys.argv.index("--hard-stop-min") + 1]) if "--hard-stop-min" in sys.argv else 60
DEADLINE = time.time() + HARD_STOP_MIN * 60
KEYWORDS = ["college hackathon", "hackathon 2026", "hackathon india", "national level hackathon",
            "hackathon registration open", "inter college hackathon", "hackathon 2027",
            "#collegehackathon", "#hackathon2026", "#hackathonindia", "#hackathon",
            "hackathon engineering college", "24 hour hackathon", "ideathon 2027", "codeathon college",
            "#hackathon2027", "#ideathon", "#nationallevelhackathon", "#techfest2027", "smart india hackathon",
            "hackathon january 2027", "hackathon february 2027"]    # '#' = hashtag page
BLOCK_RE = re.compile(r"try again later|action blocked|we restrict certain activity|suspicious activity|"
                      r"too many|temporarily blocked", re.I)
HACK_RE = re.compile(r"hack[\s-]?a?thon|hackfest|ideathon|codeathon|code[\s-]?a?thon|buildathon", re.I)
COLLEGE_RE = re.compile(r"college|universit|institut|iit\b|nit\b|iiit|engineering|campus|students?|"
                        r"school of|vidyapeeth|polytechnic|\bclub\b|ieee|gdsc|acm\b", re.I)
STAMP = time.strftime("%Y%m%d_%H%M")
LOG = HERE / "logs" / f"search_{STAMP}.log"
OUT = HERE / "data" / f"hackathons_{STAMP}.csv"
loads = 0


def log(*a):
    line = time.strftime("%H:%M:%S ") + " ".join(str(x) for x in a)
    print(line, flush=True)
    LOG.parent.mkdir(exist_ok=True)
    with open(LOG, "a", encoding="utf-8") as f:
        f.write(line + "\n")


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


def go(page, url: str) -> str:
    """One page load at human pace; returns OK / BLOCK / LOGGED_OUT / LIMIT."""
    global loads
    if loads >= MAX_LOADS:
        return "LIMIT"
    if time.time() >= DEADLINE:
        return "TIME"
    loads += 1
    page.goto(url, timeout=60000)
    time.sleep(random.uniform(6, 15))
    body = page.inner_text("body")[:4000]
    if BLOCK_RE.search(body):
        return "BLOCK"
    if "accounts/login" in page.url or page.locator("input[name='username']").count():
        return "LOGGED_OUT"
    return "OK"


def post_links(page) -> list[str]:
    for _ in range(2):                       # a little scrolling, like a person
        page.mouse.wheel(0, random.randint(500, 900)); time.sleep(random.uniform(2, 4))
    hrefs = page.eval_on_selector_all("a[href*='/p/'], a[href*='/reel/']", "els => els.map(e => e.href)")
    out = []
    for h in hrefs:
        m = re.search(r"instagram\.com/(?:[^/]+/)?(p|reel)/([\w-]+)", h)
        if m:
            u = f"https://www.instagram.com/{m.group(1)}/{m.group(2)}/"
            if u not in out:
                out.append(u)
    return out


def read_post(page) -> dict:
    meta = page.eval_on_selector_all("meta[property^='og:'], meta[name='description']",
                                     "els => els.map(e => [e.getAttribute('property') || e.getAttribute('name'), e.content])")
    m = {k: v for k, v in meta}
    desc = m.get("og:description") or m.get("description") or ""
    title = m.get("og:title") or ""
    # og:description: '123 likes, 4 comments - account on December 1, 2026: "caption..."'
    acc = re.search(r" - ([\w.]+) on ([A-Z][a-z]+ \d{1,2}, \d{4})", desc)
    cap = re.search(r':\s*"(.*)"\s*\.?$', desc, re.S)
    caption = (cap.group(1) if cap else desc).strip()
    try:
        h1 = page.locator("h1").first.inner_text(timeout=3000)
        if len(h1) > len(caption):
            caption = h1
    except Exception:
        pass
    when = ""
    try:
        when = page.locator("time[datetime]").first.get_attribute("datetime", timeout=3000)[:10]
    except Exception:
        when = ""
    return {"account": acc.group(1) if acc else re.sub(r" on Instagram.*", "", title).strip(),
            "posted": when or (acc.group(2) if acc else ""), "caption": re.sub(r"\s+", " ", caption)}


def details(cap: str) -> dict:
    links = re.findall(r"https?://\S+|\b[\w-]+\.(?:devfolio\.co|unstop\.com|com|org|io|app)(?:/\S*)?(?=\s|$)", cap)
    dates = re.findall(r"\b\d{1,2}(?:st|nd|rd|th)?[\s-]*(?:-|to|&)?[\s-]*\d{0,2}(?:st|nd|rd|th)?\s*"
                       r"(?:jan|feb|mar|apr|may|jun|jul|aug|sep|oct|nov|dec)[a-z]*\.?,?\s*(?:20\d\d)?", cap, re.I)
    prize = re.search(r"(?:₹|\brs\.?|\binr)\s?\d[\d,]*(?:\s?(?:k|lakh|lakhs|l))?|prize pool[^.|\n]{0,40}", cap, re.I)
    name = re.search(r"([A-Z][\w'&.-]*(?:\s+[A-Z0-9][\w'&.-]*){0,4}\s*(?:Hack[\w-]*|Ideathon|Codeathon|HackFest)"
                     r"(?:\s*['’]?\d{2,4})?)", cap)
    return {"event": name.group(1).strip() if name else "",
            "event_dates": "; ".join(d.strip() for d in dates[:3]),
            "prize": prize.group(0).strip() if prize else "",
            "registration_links": " ".join(dict.fromkeys(l.rstrip(".,)") for l in links))[:300]}


def telegram_csv(path: Path, caption: str) -> bool:
    try:
        sys.path.insert(0, "/Volumes/Seagate/Claudes/shared")
        from ntfy_gate import telegram_document
        return telegram_document(str(path), caption, "text/csv")
    except Exception as e:
        log("Telegram failed:", e); return False


def main() -> int:
    for bf in BLOCK_FILES:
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
    if subprocess.run(["pgrep", "-f", "college_suite|post_certificates|scheduled_instagram"], capture_output=True).stdout:
        log("not run: another Instagram job is running"); return 1
    LOCK.write_text(str(os.getpid()))
    rows, seen, stop = [], set(), ""
    for old in (HERE / "data").glob("hackathons_*.csv"):          # never report a post twice across runs
        try:
            seen |= {r["Post link"] for r in csv.DictReader(old.open(encoding="utf-8-sig"))}
        except Exception:
            pass
    log(f"{len(seen)} post(s) already in earlier files - skipped")
    try:
        if not open_brave():
            log("Brave did not start"); return 1
        with sync_playwright() as p:
            br = p.chromium.connect_over_cdp(f"http://127.0.0.1:{PORT}")
            ctx = br.contexts[0]
            def fresh():                       # Brave restores old tabs and may close pages[0]: own fresh tab
                time.sleep(4)
                pg = ctx.new_page()
                for old in list(ctx.pages):
                    if old != pg:
                        try:
                            old.close()
                        except Exception:
                            pass
                return pg
            page = fresh()
            recoveries = 0
            for kw in KEYWORDS:
                if len(rows) >= MAX or stop:
                    break
                url = (f"https://www.instagram.com/explore/tags/{kw[1:]}/" if kw.startswith("#") else
                       "https://www.instagram.com/explore/search/keyword/?q=" + urllib.parse.quote(kw))
                log(f"search: {kw}")
                try:
                    r = go(page, url)
                except Exception as e:
                    if "closed" in str(e) and recoveries < 3:
                        recoveries += 1; log(f"   tab closed - fresh tab ({recoveries}/3)"); page = fresh(); continue
                    raise
                if r != "OK":
                    stop = r; break
                if time.time() >= DEADLINE:
                    stop = "TIME"; break
                links = [l for l in post_links(page) if l not in seen]
                log(f"   {len(links)} new post links")
                for link in links[:15]:
                    if len(rows) >= MAX:
                        break
                    seen.add(link)
                    try:
                        r = go(page, link)
                        info = read_post(page) if r == "OK" else None
                    except Exception as e:
                        if "closed" in str(e) and recoveries < 3:
                            recoveries += 1; log(f"   tab closed - fresh tab ({recoveries}/3)"); page = fresh(); continue
                        raise
                    if r != "OK":
                        stop = r; break
                    cap = info["caption"]
                    if not HACK_RE.search(cap) or not COLLEGE_RE.search(cap):
                        log(f"   skip (not a college hackathon): {link}")
                        continue
                    yr = re.findall(r"20\d\d", info["posted"] or "")
                    if yr and int(yr[0]) < 2026:
                        log(f"   skip (old post {info['posted']}): {link}"); continue
                    d = details(cap)
                    acc = (info["account"] or "").strip()
                    if not re.fullmatch(r"[\w.]+", acc):
                        acc = acc.splitlines()[0].strip()[:60] + " (name shown on post)" if acc else ""
                    info["account"] = acc
                    dy = [int(x) for x in re.findall(r"20\d\d", d["event_dates"])]
                    note = "past event" if dy and max(dy) < 2026 else ""
                    if not d["registration_links"]:
                        note = (note + "; " if note else "") + "register via link in bio / post"
                    rows.append({"Note": note, "No": len(rows) + 1, "Event": d["event"], "Instagram account": info["account"],
                                 "Account link": f"https://www.instagram.com/{info['account']}/" if re.fullmatch(r"[\w.]+", info["account"] or "") else "",
                                 "Post link": link, "Posted on": info["posted"], "Event dates (from caption)": d["event_dates"],
                                 "Prize (from caption)": d["prize"], "Links in caption": d["registration_links"],
                                 "Found via search": kw, "Caption (first 400 chars)": cap[:400]})
                    save(rows)                         # written after every record: a crash loses nothing
                    log(f"   [{len(rows)}/{MAX}] {info['account']} | {d['event'] or '-'} | {link}")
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
        BLOCK_FILES[0].parent.mkdir(exist_ok=True)
        BLOCK_FILES[0].write_text(str(time.time() + 45 * 60))
        log("[STOP] Instagram block page - no Instagram from this script for 45 min")
    elif stop == "LOGGED_OUT":
        log("[STOP] Instagram is logged out in the internsafar Brave profile")
    save(rows)
    log(f"{len(rows)} record(s) -> {OUT} ({loads} page loads)")
    note = {"BLOCK": " Stopped early: Instagram block page (45-min pause).",
            "LOGGED_OUT": " Stopped early: ACTION - Instagram logged out (internsafar Brave).",
            "LIMIT": " Stopped at the page-load limit.",
            "TIME": f" Stopped at the {HARD_STOP_MIN:.0f}-min hard stop."}.get(stop, "")
    if rows or stop:
        ok = telegram_csv(OUT, f"Instagram college hackathons {time.strftime('%d %b')}: {len(rows)} record(s).{note}")
        log("Telegram:", "sent" if ok else "FAILED")
    return 0


def save(rows):
    OUT.parent.mkdir(exist_ok=True)
    fields = ["No", "Event", "Instagram account", "Account link", "Post link", "Posted on", "Event dates (from caption)",
              "Prize (from caption)", "Links in caption", "Note", "Found via search", "Caption (first 400 chars)"]
    with OUT.open("w", encoding="utf-8-sig", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=fields); w.writeheader(); w.writerows(rows)


if __name__ == "__main__":
    sys.exit(main())
