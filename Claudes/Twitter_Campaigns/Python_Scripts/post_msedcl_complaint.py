"""Daily complaint tweets from @AppKiAawaz (Brave): @MSEDCL power rates (2026-12-15), then PMC Hadapsar roads (2026-12-16).

What it does (one tweet per day):
  1. Wording: a new draft every day from NVIDIA NIM. Keys are picked at RANDOM from the project's NVIDIA keys folder
     (config.json nvidia_keys_dir); a failed key -> wait 20-45 s -> next random key; at most 5 keys.
     If all 5 fail: DeepSeek, and the date is added at the end (so two similar drafts still differ).
     If DeepSeek fails too: one of the fixed drafts below, with the date.
     Every draft is checked: mentions @MSEDCL, fits in a tweet, English, and not too close to the last 30 tweets.
  2. Posting: Brave with the bot's own profile (brave_profile_appkiaawaz, remote debugging port 9230; the personal
     Brave is never touched). Checks the logged-in account is @AppKiAawaz, types the tweet key by key into the
     "What's happening?" box on x.com/home, checks the box holds exactly the tweet, pauses, clicks Post and confirms
     the box cleared (X's new plain-textarea composer; x_poster's draft-js paste helpers no longer fit, 2026-12-15).
  3. History: Database/msedcl_complaints.db (table tweets). A day with a posted tweet is not posted again (--force).
Human speed (Claudes/AGENTS.md section 3): one tweet a day, 6-15 s after page loads, pause before the click.
2026-12-16 (user): a SECOND complaint, posted right after MSEDCL (60-150 s later) from the same account:
  PMC - road and traffic conditions outside Hadapsar railway station (choked when a train arrives or a heavy truck
  passes; many complaints, not attended to), to @PMCPune and @CPPuneCity. Wording from DeepSeek only (a new draft
  every day, rotating angles), the date ALWAYS added at the end. Topics are in TOPICS below.
ONE schedule for all complaints (22:15): every enabled topic in TOPICS, in order, 60-150 s apart; add a topic there.
Usage: python3 post_msedcl_complaint.py [--topic <name>|all] [--dry-run] [--force]   (default: all)
"""
from __future__ import annotations

import argparse
import datetime as dt
import difflib
import glob
import json
import os
import random
import re
import socket
import sqlite3
import subprocess
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
from campaign_paths import ROOT_DIR, NVIDIA_KEYS_DIR, NVIDIA_BASE_URL, NVIDIA_MODEL, DEEPSEEK_KEY_PATH  # noqa: E402
import x_poster  # noqa: E402

ACCOUNT = "AppKiAawaz"
TARGET = "@MSEDCL"
# 2026-12-20 (user): posting moved from Brave to Edge - Brave ignored the script's typing every night since 19 Dec.
# Own Edge profile for @AppKiAawaz (internal disk), own port 9233 (no clash with Telegram Edge 9241).
BRAVE = "/Applications/Microsoft Edge.app/Contents/MacOS/Microsoft Edge"   # name kept: it is the browser binary
# 2026-12-15: on the Mac's internal disk. On the Seagate (exFAT) disk Brave froze / closed twice (DevTools stopped
# answering, "Operation not permitted" for its memory-mapped files). Old copy: Twitter_Campaigns/brave_profile_appkiaawaz.
PROFILE = os.path.expanduser("~/Downloads/Claudes/Twitter_AppKiAawaz/edge_profile")   # was .../brave_profile, port 9230
PORT = 9233
DB = os.path.join(ROOT_DIR, "Database", "msedcl_complaints.db")
MAX_NVIDIA_KEYS = 5
KEY_WAIT = (20, 45)          # seconds between two NVIDIA keys
MAX_CHARS = 270              # X counts 280; a small margin
SIMILAR = 0.72               # difflib ratio against earlier tweets: above = too similar
# 2026-12-15: the project's NVIDIA_MODEL (meta/llama-3.2-11b-vision-instruct) is end-of-life at NVIDIA (HTTP 410);
# this script uses a live instruct model from https://integrate.api.nvidia.com/v1/models instead.
NVIDIA_TWEET_MODEL = "google/gemma-3-12b-it"

ANGLES = [
    "household monthly bills for an ordinary family",
    "small shops and small businesses struggling with power costs",
    "farmers and agricultural pumps",
    "comparison with neighbouring states such as Gujarat, Karnataka, Madhya Pradesh and Goa",

    "high fixed charges and wheeling charges on every bill",
    "fuel adjustment charges added on top of the tariff",
    "students and people working from home",
    "senior citizens on fixed pensions",
    "small factories and MSMEs losing out to other states",
    "a request for a tariff review and relief for consumers",
    "industry moving to other states because power is cheaper there",
]
# 2026-12-15: a "summer bills" angle was picked in December. Season angles are now used only in their months.
SEASON_ANGLES = {
    "summer": (range(3, 7), "summer bills when fans and coolers run all day"),
    "monsoon": (range(6, 10), "bills during the monsoon months"),
    "winter": ((11, 12, 1, 2), "winter months, when bills stay high even though use is lower"),
}


def season(month: int) -> str:
    return "summer" if 3 <= month <= 5 else "monsoon" if 6 <= month <= 9 else "post-monsoon" if month == 10 else "winter"


def angles_for(day: dt.date) -> list[str]:
    if TOPICS[TOPIC]["angles"]:
        return TOPICS[TOPIC]["angles"]
    return ANGLES + [a for months, a in SEASON_ANGLES.values() if day.month in months]


FIXED = [
    f"{TARGET} Maharashtra pays the highest electricity rates in India. Families, shops and farmers are struggling "
    f"with every bill. Please review the tariff and give consumers relief. #Maharashtra #ElectricityBill",
    f"{TARGET} Why do Maharashtra consumers pay more for power than people in any other state? High tariffs and "
    f"extra charges hurt homes and small businesses. We request a tariff review. #Maharashtra #PowerTariff",
    f"{TARGET} Electricity in Maharashtra costs more than anywhere else in India. Please bring the rates in line "
    f"with other states and reduce the burden on ordinary consumers. #ElectricityBill #Maharashtra",
]
MSEDCL_PROMPT = (
    "You write one tweet for an ordinary electricity consumer in Maharashtra, India, addressed to MSEDCL (the state "
    "power distribution company). The complaint: Maharashtra's power rates are the highest in India compared with any "
    "other state. Rules: English only; polite but firm; no abuse, no threats, no personal attacks; do NOT invent "
    "numbers, percentages or tariff figures; do not mention the weather or a season unless today's angle asks for "
    "it, and never one that does not match today's date; start with @MSEDCL; at most 2 hashtags from #Maharashtra "
    "#ElectricityBill #PowerTariff #MSEDCL #Mahavitaran; no emojis; at most 240 characters in total. "
    "Reply with the tweet text only, no quotes, no explanation.")
PROMPT = MSEDCL_PROMPT

# ── 2026-12-16: second complaint, PMC (Hadapsar railway station roads) ──────────
PMC_TARGETS = ["@PMCPune", "@CPPuneCity"]
PMC_ANGLES = [
    "the road is choked every time a train arrives and passengers spill onto the road",
    "heavy trucks passing through jam the whole stretch",
    "autos, cabs and private cars parked on the road outside the station",
    "senior citizens, women and children struggling to cross or reach the station",
    "the poor road surface outside the station",
    "people missing trains because of the traffic jam outside the station",
    "ambulances and emergency vehicles getting stuck in the jam",
    "many complaints have been made but nothing has been done",
    "a request for traffic police deployment at train arrival times",
    "a request for a proper pick-up and drop zone and road repair",
    "a request to restrict heavy trucks during peak hours",
]
PMC_FIXED = [
    "@PMCPune @CPPuneCity The road outside Hadapsar railway station gets completely choked whenever a train arrives or a "
    "heavy truck passes. Many complaints have been made, but nothing has been done. Please act. #Pune #Hadapsar",
    "@PMCPune @CPPuneCity Traffic outside Hadapsar railway station is a daily ordeal: jams at every train arrival and "
    "when heavy trucks pass. Repeated complaints are still unattended. Please fix this. #PuneTraffic #Hadapsar",
]
PMC_PROMPT = (
    "You write one tweet for a resident of Pune, India, addressed to Pune Municipal Corporation (@PMCPune) and the Pune "
    "City Police Commissioner (@CPPuneCity). The complaint: the road and traffic conditions outside Hadapsar railway "
    "station are very bad; the road gets choked whenever a train arrives and whenever a heavy truck passes through; "
    "there have been many complaints but nothing has been done. Rules: English only; polite but firm; no abuse, no "
    "threats, no personal attacks; do NOT invent numbers, dates of incidents or names; do not mention the weather or a "
    "season; start with @PMCPune @CPPuneCity; at most 3 hashtags from #Pune #Hadapsar #PuneTraffic #HadapsarStation "
    "#PMC #RoadSafety (use 2 or 3 of them, at the end); no emojis; at most 200 characters in total including handles and hashtags. Reply with the tweet text only, no quotes, no "
    "explanation.")

# ── 2026-12-18 user: second PMC complaint - parking / vehicle encroachment at the Hadapsar station crossroad.
# Redrafted by DeepSeek for EVERY post (deepseek_only, angle rotates, compared with earlier tweets of this topic).
PARKING_TARGETS = ["@PMCPune", "@CPPuneCity"]
PARKING_ANGLES = [
    "cars and two-wheelers parked on both sides of the crossroad leave only a single narrow lane",
    "two cars coming from opposite sides get stuck face to face and neither can move",
    "a daily deadlock at the crossroad outside Hadapsar railway station because of parked vehicles",
    "autos and cabs waiting at the crossroad take up the road space",
    "pedestrians and station passengers squeezed between parked vehicles and moving traffic",
    "a request for no-parking enforcement and towing at the crossroad",
    "a request for traffic police at the crossroad during busy hours",
    "a request to mark a no-parking zone and keep the crossroad clear",
    "ambulances and emergency vehicles cannot pass through the narrowed crossroad",
]
PARKING_FIXED = [
    "@PMCPune @CPPuneCity Vehicles parked at the crossroad outside Hadapsar railway station leave just one narrow lane. "
    "When two cars meet, it becomes a deadlock. Please clear the encroachment. #Pune #Hadapsar",
]
PARKING_PROMPT = (
    "You write one tweet for a resident of Pune, India, addressed to Pune Municipal Corporation (@PMCPune) and the Pune "
    "City Police Commissioner (@CPPuneCity). The complaint: at the crossroad near Hadapsar railway station, vehicles "
    "are parked on the road and encroach on it, which makes the crossroad very narrow to pass through; when two cars "
    "want to cross each other, it becomes a deadlock and nobody can move. Ask for action against the parking and "
    "encroachment. Rules: English only; polite but firm; no abuse, no threats, no personal attacks; do NOT invent "
    "numbers, dates of incidents or names; do not mention the weather or a season; start with @PMCPune @CPPuneCity; "
    "at most 3 hashtags from #Pune #Hadapsar #PuneTraffic #HadapsarStation #PMC #NoParking (use 2 or 3, at the end); "
    "no emojis; at most 200 characters in total including handles and hashtags. Reply with the tweet text only, no "
    "quotes, no explanation.")
# ONE schedule for every complaint (user 2026-12-16): the 22:15 run posts every enabled topic below, in this order,
# one after the other with a human gap (60-150 s). A new complaint = one more entry here (label, handles, prompt,
# angles, fixed drafts); no new schedule, script or launcher. "enabled": False pauses a topic.
# ── 2026-12-16: third complaint, MyGate feature request (Venkatesh Flora society) ─────────
MYGATE_TARGETS = ["@MyGate_com"]
MYGATE_ANGLES = [
    "the safety risk when security approves a visitor the resident did not expect",
    "residents want full control over who enters their home",
    "a simple setting: approvals only by the resident, never by the guard",
    "it has already happened in our society more than once",
    "families with children and senior citizens at home",
    "deliveries and visitors let in without the resident's consent",
    "a request to the MyGate product team to add this option",
]
MYGATE_FIXED = [
    "@MyGate_com Feature request from Venkatesh Flora, Mundhwa, Pune 411036: please let a resident switch off entry "
    "approval by security on his behalf. Guards have approved entries the resident did not want. #MyGate",
    "@MyGate_com Our society, Venkatesh Flora (Mundhwa, Pune 411036), requests a setting so only the resident can "
    "approve entry - not security. There have been cases of unwanted entries approved by guards. #MyGate",
]
MYGATE_PROMPT = (
    "You write one tweet from a resident of the housing society Venkatesh Flora, Mundhwa, Pune 411036, India, to "
    "MyGate (@MyGate_com), the society-security app. It is a FEATURE REQUEST: a resident should be able to choose a "
    "setting so that security (the guard) can NOT approve entry on the resident's behalf - only the resident can. "
    "Reason: there have been cases where security approved an entry even though the resident did not want it. "
    "Rules: English only; polite, constructive, clearly a feature request (not abuse); mention the society name "
    "'Venkatesh Flora' and 'Pune 411036'; do NOT invent incidents, dates, names or numbers; start with @MyGate_com; "
    "at most 2 hashtags from #MyGate #FeatureRequest #SocietySecurity #Pune; no emojis; at most 210 characters in "
    "total. Reply with the tweet text only, no quotes, no explanation.")

TOPICS = {
    "msedcl": {"enabled": True, "label": "MSEDCL power-rates complaint", "targets": [TARGET], "prompt": MSEDCL_PROMPT,
               "angles": None, "fixed": None, "deepseek_only": False, "always_date": False, "max_tags": 2},
    "pmc": {"enabled": True, "label": "PMC Hadapsar station road complaint", "targets": PMC_TARGETS, "prompt": PMC_PROMPT,
            "angles": PMC_ANGLES, "fixed": PMC_FIXED, "deepseek_only": True, "always_date": True, "max_tags": 3},
    # 2026-12-18 user: second PMC complaint (parking / encroachment at the station crossroad), DeepSeek every time
    "pmc_parking": {"enabled": True, "label": "PMC Hadapsar station crossroad parking complaint",
                    "targets": PARKING_TARGETS, "prompt": PARKING_PROMPT, "angles": PARKING_ANGLES,
                    "fixed": PARKING_FIXED, "deepseek_only": True, "always_date": True, "max_tags": 3},
    # 2026-12-16 user: MyGate feature request (third tweet of the run)
    "mygate": {"enabled": True, "label": "MyGate feature request", "targets": MYGATE_TARGETS, "prompt": MYGATE_PROMPT,
               "angles": MYGATE_ANGLES, "fixed": MYGATE_FIXED, "deepseek_only": True, "always_date": True,
               "max_tags": 2},
}
TOPIC = "msedcl"
TARGETS = [TARGET]
MAX_TAGS = 2


def set_topic(name: str):
    """Switch the module settings (prompt, handles, angles, fixed drafts) to one topic."""
    global TOPIC, TARGETS, PROMPT, MAX_TAGS
    cfg = TOPICS[name]
    TOPIC, TARGETS, PROMPT, MAX_TAGS = name, cfg["targets"], cfg["prompt"], cfg["max_tags"]


def log(*a):
    x_poster.diag_log(f"[{TOPIC}] " + " ".join(str(x) for x in a))
    print(time.strftime("%H:%M:%S"), *a, flush=True)


def db() -> sqlite3.Connection:
    os.makedirs(os.path.dirname(DB), exist_ok=True)
    con = sqlite3.connect(DB)
    con.execute("""create table if not exists tweets (id integer primary key, day text, at text, text text,
                   provider text, key_id text, status text, error text)""")
    if "topic" not in [r[1] for r in con.execute("pragma table_info(tweets)")]:     # 2026-12-16: PMC added
        con.execute("alter table tweets add column topic text default 'msedcl'")
        con.commit()
    return con


# ── wording ──────────────────────────────────────────────────────────────────

def clean(text: str) -> str:
    t = (text or "").strip().strip('"').strip("'").strip()
    t = re.sub(r"^(tweet|here is the tweet)\s*:\s*", "", t, flags=re.I)
    t = re.sub(r"[ \t]+", " ", t)
    for h in reversed(TARGETS):                       # every handle at the start, in the right spelling
        if re.search(rf"{re.escape(h)}\b", t, re.I):
            t = re.sub(rf"{re.escape(h)}\b", h, t, flags=re.I)
        else:
            t = f"{h} {t}"
    return t


def fit(text: str, room: int) -> str:
    """Shorten to `room` characters without cutting a word or hashtag (2026-12-15: '#Po' was left at the end):
    drop trailing hashtags first, then end at the last full sentence, then at the last whole word."""
    t = text.strip()
    while len(t) > room and re.search(r"\s#\w+\s*$", t):
        t = re.sub(r"\s#\w+\s*$", "", t).rstrip()
    if len(t) <= room:
        return t
    cut = t[:room]
    end = max(cut.rfind(". "), cut.rfind("! "), cut.rfind("? "))
    if end > room // 2:
        return cut[:end + 1]
    return cut[:cut.rfind(" ")].rstrip(" ,;:-") + "."


def problem(text: str, earlier: list[str]) -> str:
    """Empty when the draft is usable, else the reason it is rejected."""
    if not text:
        return "empty"
    if len(text) > MAX_CHARS:
        return f"too long ({len(text)} chars)"
    if re.search(r"[^\x00-\x7F\u2010-\u2027\u20b9]", text):
        return "not plain English (non-ASCII characters)"
    if len(re.findall(r"#\w+", text)) > MAX_TAGS:
        return f"more than {MAX_TAGS} hashtags"
    missing = [h for h in TARGETS if not re.search(rf"{re.escape(h)}\b", text, re.I)]
    if missing:
        return f"does not mention {', '.join(missing)}"
    s = season(dt.date.today().month)
    wrong = {"summer": r"monsoon|winter|cold", "monsoon": r"summer|winter|heat ?wave",
             "post-monsoon": r"summer|monsoon|winter", "winter": r"summer|monsoon|heat ?wave|coolers?|scorching"}[s]
    if re.search(rf"\b({wrong})\b", text, re.I):
        return f"mentions a season that is not now ({s})"
    for e in earlier:
        r = difflib.SequenceMatcher(None, text.lower(), e.lower()).ratio()
        if r > SIMILAR:
            return f"too similar to an earlier tweet ({r:.2f})"
    return ""


def ask(client, model: str, earlier: list[str], angle: str, timeout: int) -> str:
    recent = "\n".join(f"- {e}" for e in earlier[:8]) or "- (none yet)"
    today = dt.date.today()
    user = (f"Today is {today:%d %B %Y} ({season(today.month)} in Maharashtra).\nToday's angle: {angle}.\n"
            f"It must read clearly differently from these earlier tweets:\n{recent}\nWrite today's tweet.")
    # one user message (Gemma on NVIDIA has no system role)
    r = client.chat.completions.create(model=model, temperature=0.9, max_tokens=200, timeout=timeout,
                                       messages=[{"role": "user", "content": f"{PROMPT}\n\n{user}"}])
    return clean(r.choices[0].message.content or "")


def nvidia_keys() -> list[dict]:
    out = []
    for path in glob.glob(os.path.join(NVIDIA_KEYS_DIR, "*.json")):
        name = os.path.basename(path)
        if name.startswith(("_", ".")) or "heyroute" in name.lower() or name == "expired_keys.json":
            continue
        try:
            d = json.load(open(path, encoding="utf-8-sig"))
            if str(d.get("api_key", "")).startswith("nvapi-"):
                out.append({"key_id": name, "api_key": d["api_key"].strip(),
                            "model": NVIDIA_TWEET_MODEL,
                            "base_url": (d.get("base_url") or NVIDIA_BASE_URL).strip()})
        except Exception:
            continue
    return out


def write_tweet(earlier: list[str], today: dt.date) -> tuple[str, str, str]:
    """(text, provider, key_id). NVIDIA (5 random keys) -> DeepSeek + date -> fixed draft + date.
    PMC (deepseek_only): DeepSeek + date -> fixed draft + date."""
    from openai import OpenAI
    angle = random.choice(angles_for(today))
    stamp = f" ({today:%d %b %Y})"
    keys = [] if TOPICS[TOPIC]["deepseek_only"] else nvidia_keys()
    picked = random.sample(keys, min(MAX_NVIDIA_KEYS, len(keys)))
    log(f"angle: {angle}; " + ("wording: DeepSeek" if TOPICS[TOPIC]["deepseek_only"]
                                 else f"NVIDIA keys available {len(keys)}, trying {len(picked)} at random"))
    for n, k in enumerate(picked, 1):
        if n > 1:
            w = random.uniform(*KEY_WAIT)
            log(f"  waiting {w:.0f} s before the next key")
            time.sleep(w)
        try:
            client = OpenAI(api_key=k["api_key"], base_url=k["base_url"], timeout=60, max_retries=0)
            text = ask(client, k["model"], earlier, angle, 60)
            why = problem(text, earlier)
            if why:
                raise ValueError(f"draft rejected: {why}")
            log(f"  NVIDIA key {n}/{len(picked)} ({k['key_id']}) OK")
            return text, "nvidia", k["key_id"]
        except Exception as e:
            log(f"  NVIDIA key {n}/{len(picked)} ({k['key_id']}) failed: {str(e)[:160]}")
    log("DeepSeek (wording rotates daily), date added" if TOPICS[TOPIC]["deepseek_only"]
        else "all NVIDIA keys tried failed - DeepSeek, date added")
    try:
        d = json.load(open(DEEPSEEK_KEY_PATH, encoding="utf-8-sig"))
        client = OpenAI(api_key=d["api_key"].strip(), base_url=(d.get("base_url") or "https://api.deepseek.com/v1").strip(),
                        timeout=60, max_retries=0)
        text = ask(client, (d.get("model") or "deepseek-chat").strip(), earlier, angle, 60)
        text = fit(text, MAX_CHARS - len(stamp)) + stamp
        why = problem(text, earlier)
        if why:
            raise ValueError(f"draft rejected: {why}")
        return text, "deepseek", "deepseek"
    except Exception as e:
        log(f"  DeepSeek failed: {str(e)[:160]} - using a fixed draft, date added")
    text = random.choice(TOPICS[TOPIC]["fixed"] or FIXED) + stamp
    return text, "fixed", ""


# ── Brave ────────────────────────────────────────────────────────────────────

def port_open() -> bool:
    try:
        with socket.create_connection(("127.0.0.1", PORT), timeout=1.5):
            return True
    except OSError:
        return False


def brave_driver():
    """Open the bot's Brave (own profile, port 9230) normally and attach Selenium; check the account."""
    from selenium import webdriver
    from selenium.webdriver.edge.options import Options
    if not port_open():
        log(f"launching Edge (profile {os.path.basename(PROFILE)}, port {PORT})")
        subprocess.Popen([BRAVE, f"--remote-debugging-port={PORT}", f"--user-data-dir={PROFILE}", "--no-first-run",
                          "--disk-cache-size=52428800", "--media-cache-size=10485760",   # small cache (internal disk)
                          "--no-default-browser-check", "--hide-crash-restore-bubble", "https://x.com/home"],
                         stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        for _ in range(20):
            time.sleep(2)
            if port_open():
                break
        else:
            log("Brave debugging port did not open")
            return None
        time.sleep(random.uniform(8, 12))          # page load, human pace
    opts = Options()
    opts.binary_location = BRAVE
    opts.add_experimental_option("debuggerAddress", f"127.0.0.1:{PORT}")
    driver = webdriver.Edge(options=opts)
    driver.set_page_load_timeout(60)
    # 2026-12-20: Brave restored ~20 old x.com tabs after each forced close, and the script typed into one that was
    # NOT the front tab - background tabs drop key input ("box holds 0 chars" every night since 19 Dec).
    # Keep one x.com tab, close the rest, and bring it to the front before anything is typed.
    keep = None
    for h in list(driver.window_handles):
        driver.switch_to.window(h)
        if keep is None and "x.com" in (driver.current_url or ""):
            keep = h
    for h in list(driver.window_handles):
        if h != keep and (keep is not None or h != driver.window_handles[0]):
            try:
                driver.switch_to.window(h); driver.close()
            except Exception:
                pass
    driver.switch_to.window(keep or driver.window_handles[0])
    try:
        driver.execute_cdp_cmd("Page.bringToFront", {})
    except Exception:
        pass
    if "x.com" not in (driver.current_url or ""):
        driver.get("https://x.com/home"); time.sleep(random.uniform(8, 12))
    # the logged-in handle: profile link in the side bar, else the account-switcher avatar
    # (data-testid "UserAvatar-Container-<handle>"); the narrow layout shows icons only (2026-12-15)
    # 2026-12-15: X removed most data-testid attributes; the side bar still has a link with aria-label "Profile"
    # and the avatar image's alt text "@handle"
    find_handle = """
        const pl = document.querySelector('header a[aria-label="Profile"], nav a[aria-label="Profile"]');
        if (pl && pl.getAttribute('href')) return pl.getAttribute('href');
        const im = [...document.querySelectorAll('header img[alt^="@"], nav img[alt^="@"]')][0];
        if (im) return im.getAttribute('alt').replace('@', '');
        const p = document.querySelector('[data-testid="AppTabBar_Profile_Link"]');
        if (p && p.getAttribute('href')) return p.getAttribute('href');
        const s = document.querySelector('[data-testid="SideNav_AccountSwitcher_Button"] [data-testid^="UserAvatar-Container-"]');
        if (s) return s.getAttribute('data-testid').replace('UserAvatar-Container-', '');
        const nav = document.querySelector('header [data-testid^="UserAvatar-Container-"]');
        return nav ? nav.getAttribute('data-testid').replace('UserAvatar-Container-', '') : '';"""
    handle = ""
    for _ in range(12):
        try:
            handle = driver.execute_script(find_handle) or ""
        except Exception:
            handle = ""
        if handle:
            break
        time.sleep(1.5)
    handle = handle.strip("/").split("/")[0].split("?")[0]
    if handle.lower() != ACCOUNT.lower():
        x_poster.save_screenshot(driver, "msedcl", "ERROR_account")
        log(f"logged-in account is {handle or 'none (not logged in?)'}, expected {ACCOUNT} - not posting")
        return None
    log(f"logged in as @{handle}")
    return driver


def close_brave(driver=None):
    """2026-12-21 (user): close the browser NORMALLY, never a sudden kill right after a post. Ask the browser to
    close; only if it is still open after 20 s, stop it."""
    if driver is not None:
        try:
            driver.execute_cdp_cmd("Browser.close", {})
        except Exception:
            pass
        for _ in range(20):
            if not port_open():
                return
            time.sleep(1)
    subprocess.run(["pkill", "-f", "--", f"--user-data-dir={PROFILE}"], capture_output=True)


NOTICE_JS = """
    const b = [...document.querySelectorAll('[role=dialog] button, [role=dialog] [role=button]')]
        .filter(x => /^(got it|not now|close|dismiss)$/i.test((x.innerText || x.getAttribute('aria-label') || '').trim())
                     && (x.offsetWidth || x.offsetHeight));
    return b[0] || null;"""


def dismiss_notice(driver):
    """X shows 'Unlock more on X ... Got it' (human check, 2026-12-21) and similar notices: click Got it / Not now."""
    try:
        b = driver.execute_script(NOTICE_JS)
        if b:
            time.sleep(random.uniform(0.6, 1.8))
            b.click()
            log("closed an X notice (Got it / Not now)")
            time.sleep(random.uniform(1.5, 3))
    except Exception:
        pass


def read_timeline(driver, seconds: float, why: str):
    """Spend time on the home timeline like a person: scroll a little, pause to read, sometimes scroll back.
    No likes, follows or replies."""
    log(f"reading the timeline for {seconds:.0f} s ({why})")
    try:
        if "x.com/home" not in (driver.current_url or ""):
            driver.execute_script("window.location.href = 'https://x.com/home';")
            time.sleep(random.uniform(6, 10))
        end = time.time() + seconds
        while time.time() < end:
            step = random.randint(250, 700) * (1 if random.random() < 0.85 else -1)
            driver.execute_script("window.scrollBy({top: arguments[0], behavior: 'smooth'});", step)
            time.sleep(min(random.uniform(4, 11), max(0.5, end - time.time())))
        driver.execute_script("window.scrollTo({top: 0, behavior: 'smooth'});")
        time.sleep(random.uniform(2, 4))
    except Exception as e:
        log(f"timeline reading stopped: {str(e)[:120]}")


# 2026-12-15: X's composer is now a plain <textarea placeholder="What's happening?"> with a <button>Post</button>
# in the same form (no data-testid, no draft-js editor), so x_poster's paste helpers find nothing. Own steps here.
BOX_JS = """
    const tas = [...document.querySelectorAll('textarea')].filter(t => (t.offsetWidth || t.offsetHeight) &&
        /what.s happening|post your reply|add another/i.test(t.getAttribute('placeholder') || t.getAttribute('aria-label') || ''));
    return tas[0] || null;"""
POST_BTN_JS = """
    const ta = arguments[0];
    const scope = (ta && (ta.form || ta.closest('form'))) || document;
    const b = [...scope.querySelectorAll('button')].filter(b => (b.innerText || '').trim() === 'Post' && (b.offsetWidth || b.offsetHeight));
    return b[0] || null;"""


def post_on_x(driver, text: str, slug: str) -> tuple[bool, str]:
    """Type the tweet key by key into the home composer, check it, click Post, confirm the box cleared."""
    from selenium.webdriver.common.keys import Keys
    # 2026-12-18: always load home fresh and let it settle. The 2nd-4th tweets of a run found the box while X was
    # still re-rendering it; the typing went into the replaced (dead) box -> "box holds 0 chars".
    driver.execute_script("window.location.href = 'https://x.com/home';")
    time.sleep(random.uniform(8, 12))
    box = None
    for _ in range(10):
        box = driver.execute_script(BOX_JS)
        if box:
            break
        time.sleep(1.5)
    if not box:
        x_poster.save_screenshot(driver, slug, "ERROR_no_box")
        return False, "no 'What's happening?' box on x.com/home"
    driver.execute_script("arguments[0].scrollIntoView({block:'center'}); arguments[0].focus();", box)
    box.click()
    time.sleep(random.uniform(0.6, 1.8))
    # 2026-12-15: the box can already hold text (X keeps an unsent draft); Cmd+A via send_keys did not clear it and
    # the new tweet got mixed in. Clear it the React way, then select-all + backspace, and only type into an empty box.
    clear_js = """const el = arguments[0];
        const set = Object.getOwnPropertyDescriptor(HTMLTextAreaElement.prototype, 'value').set;
        set.call(el, ''); el.dispatchEvent(new Event('input', {bubbles: true})); return el.value;"""
    from selenium.webdriver.common.action_chains import ActionChains
    for _ in range(3):
        if not (driver.execute_script("return arguments[0].value", box) or ""):
            break
        log("composer already holds text - clearing it")
        driver.execute_script(clear_js, box)
        time.sleep(0.5)
        if driver.execute_script("return arguments[0].value", box):
            ActionChains(driver).key_down(Keys.COMMAND).send_keys("a").key_up(Keys.COMMAND).perform()
            box.send_keys(Keys.BACKSPACE)
            time.sleep(0.5)
    if driver.execute_script("return arguments[0].value", box):
        x_poster.save_screenshot(driver, slug, "ERROR_box_not_empty")
        return False, "the composer already held text that could not be cleared - not posted"
    for attempt in (1, 2):
        box = driver.execute_script(BOX_JS) or box                # the live box, not a re-rendered old one
        driver.execute_script("arguments[0].focus();", box); box.click()
        time.sleep(random.uniform(0.6, 1.8))
        for ch in text:                                           # human typing, 60-140 ms per key
            box.send_keys(ch)
            time.sleep(random.uniform(0.06, 0.14))
        time.sleep(random.uniform(1.5, 3))
        live = driver.execute_script(BOX_JS) or box
        if (driver.execute_script("return arguments[0].value", live) or "").strip():
            box = live
            break
        log(f"typing did not reach the box (attempt {attempt}) - trying once more")
        time.sleep(random.uniform(3, 6))
    box.send_keys(Keys.ESCAPE) if driver.execute_script(
        "return !!document.querySelector('[role=\"listbox\"]')") else None   # close an @mention suggestion list
    value = driver.execute_script("return arguments[0].value", box) or ""
    x_poster.save_screenshot(driver, slug, "01_typed")
    if value.strip() != text.strip():
        return False, f"box holds {len(value)}/{len(text)} chars, not the exact tweet - not posted"
    btn = None
    for _ in range(20):
        btn = driver.execute_script(POST_BTN_JS, box)
        if btn and btn.is_enabled():
            break
        time.sleep(0.5)
    if not btn or not btn.is_enabled():
        x_poster.save_screenshot(driver, slug, "ERROR_post_disabled")
        return False, "Post button stayed disabled - not posted"
    time.sleep(random.uniform(0.6, 1.8))                       # pause before the click
    btn.click()
    for _ in range(20):                                       # posted = X empties the box
        time.sleep(1)
        try:
            if not (driver.execute_script("return arguments[0].value", box) or "").strip():
                x_poster.save_screenshot(driver, slug, "02_posted")
                return True, ""
        except Exception:
            box = driver.execute_script(BOX_JS)
            if box is not None and not (driver.execute_script("return arguments[0].value", box) or "").strip():
                x_poster.save_screenshot(driver, slug, "02_posted")
                return True, ""
    x_poster.save_screenshot(driver, slug, "ERROR_not_cleared")
    return False, "clicked Post but the box did not clear within 20 s - check the account before posting again"


def post_one(name: str, a) -> int:
    """Write and post today's tweet for one topic. 0 = posted or already posted today, 1 = not posted."""
    set_topic(name)
    con = db()
    today = dt.date.today()
    if not a.force and not a.dry_run and con.execute(
            "select 1 from tweets where day = ? and status = 'posted' and coalesce(topic, 'msedcl') = ?",
            (today.isoformat(), name)).fetchone():
        log(f"today's {name} tweet is already posted - nothing to do")
        return 0
    earlier = [r[0] for r in con.execute("select text from tweets where status = 'posted' and "
                                         "coalesce(topic, 'msedcl') = ? order by id desc limit 30", (name,))]
    text, provider, key_id = write_tweet(earlier, today)
    log(f"draft ({provider}, {len(text)} chars): {text}")
    if a.dry_run:
        return 0
    slug = f"{name}_{today:%Y%m%d}"
    ok, err = False, "could not open Edge / not logged in as @" + ACCOUNT
    driver = SESSION.get("driver")
    try:
        if driver:
            ok, err = post_on_x(driver, text, slug)
            # 2026-12-21 (user): after Post do NOTHING - no scroll, no click. X's 'Unlock more on X' notice stays
            # on screen to be read; it goes away by itself when the page is scrolled / reloaded later.
            if ok:
                time.sleep(5)                              # the notice appears a moment after the post
                shot = x_poster.save_screenshot(driver, slug, "03_after_post")   # a screenshot does not touch the page
                try:
                    sys.path.insert(0, os.path.join(os.path.dirname(ROOT_DIR), "shared"))
                    from ntfy_gate import telegram_photo
                    if shot:
                        telegram_photo(shot, f"@{ACCOUNT}: {name} tweet posted {time.strftime('%H:%M')} - screen after Post")
                except Exception as e:
                    log(f"screenshot to Telegram failed: {e}")
    except Exception as e:
        err = f"browser error: {str(e)[:300]}"
    con.execute("insert into tweets (day, at, text, provider, key_id, status, error, topic) values (?,?,?,?,?,?,?,?)",
                (today.isoformat(), dt.datetime.now().isoformat(timespec="seconds"), text, provider, key_id,
                 "posted" if ok else "failed", err[:500], name))
    con.commit()
    if not ok:
        log(f"ERROR: {name} tweet not posted: {err}")
        return 1
    log(f"{name} tweet posted")
    return 0


RUN_START = dt.datetime.now().isoformat(timespec="seconds")
SESSION: dict = {}      # the run's one browser session (2026-12-21)


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--topic", choices=[*TOPICS, "all"], default="all",
                    help="all (default) = every enabled topic in TOPICS order, 60-150 s apart")
    ap.add_argument("--dry-run", action="store_true", help="write the draft only: no Brave, no tweet, no DB row")
    ap.add_argument("--force", action="store_true", help="post even if today's tweet is already posted")
    a = ap.parse_args()
    names = [k for k, v in TOPICS.items() if v.get("enabled", True)] if a.topic == "all" else [a.topic]
    print(time.strftime("%H:%M:%S"), "topics this run:", ", ".join(names), flush=True)
    rc = 0
    results = {}
    # 2026-12-21 (user): ONE Edge session per run, opened once, time on the timeline before / between / after the
    # tweets, closed normally at the end (was: open, tweet, killed 6 s later - X then asked if a human is there).
    todo = [k for k in names if a.force or a.dry_run or not db().execute(
        "select 1 from tweets where day = ? and status = 'posted' and coalesce(topic, 'msedcl') = ?",
        (dt.date.today().isoformat(), k)).fetchone()]
    if not a.dry_run and todo:
        SESSION["driver"] = brave_driver()
        if SESSION["driver"]:
            read_timeline(SESSION["driver"], random.uniform(60, 120), "before the first tweet")
    try:
        first = True
        for name in names:
            if name in todo and not first and not a.dry_run and SESSION.get("driver"):
                w = random.uniform(60, 150)                  # human pace; screen left as it is after Post
                log(f"leaving the screen still for {w:.0f} s before the next tweet")
                time.sleep(w)
            r = post_one(name, a)
            if name in todo:
                first = False
            results[name] = r
            rc = max(rc, r)
        if SESSION.get("driver") and not a.dry_run:
            w = random.uniform(60, 90)
            log(f"leaving the screen still for {w:.0f} s after the last tweet")
            time.sleep(w)
    finally:
        if SESSION.get("driver"):
            log("closing Edge normally")
            close_brave(SESSION["driver"])
            SESSION["driver"] = None
    # 2026-12-16 user: ONE Telegram per run with the number posted (topics can grow to 5, 10 ...); status only
    if not a.dry_run:
        con = db()
        today = dt.date.today().isoformat()
        posted = [k for k in names if con.execute("select 1 from tweets where day = ? and status = 'posted' and "
                                                  "coalesce(topic, 'msedcl') = ? and at >= ?", (today, k, RUN_START)).fetchone()]
        already = [k for k in names if k not in posted and results.get(k) == 0]
        failed = [k for k in names if results.get(k) == 1]
        if posted or failed:
            try:
                sys.path.insert(0, os.path.join(os.path.dirname(ROOT_DIR), "shared"))
                from ntfy_gate import gate_send
                body = ("OK" if not failed else "FAILED: " + ", ".join(TOPICS[k]["label"] for k in failed))
                if already:
                    body += f" ({len(already)} already posted earlier today)"
                gate_send(f"Complaint tweets (@{ACCOUNT}): {len(posted)} posted, {len(failed)} failed", body,
                          lambda *x: False)
            except Exception as e:
                print("telegram:", e)
    return rc


if __name__ == "__main__":
    raise SystemExit(main())
