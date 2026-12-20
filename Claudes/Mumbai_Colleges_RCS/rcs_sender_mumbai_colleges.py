import os
import random
import re
import sys
import time
import json
import sqlite3
import subprocess
from playwright.sync_api import sync_playwright

def speak(text):
    """Voice announcement with the Mac 'say' command (2026-12-14 Mac port; was Windows PowerShell)."""
    print(f"[Voice] Announcement: {text}")
    try:
        subprocess.Popen(["say", text], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    except Exception as e:
        print(f"[Voice Error] Could not announce: {e}")
class NoRCS(Exception):
    """2026-12-14 user: the contact's phone has no RCS ("Text message" chat) -> skipped, never sent as SMS."""
# Configuration

DB_FILE = os.path.join(os.path.dirname(os.path.abspath(__file__)), "mumbai_colleges_tracker.db")
CAMPAIGN_NAME = None   # Set at startup to MESSAGE_CAMPAIGN_NAME
TEST_MODE = True       # Set dynamically at startup via mode selection
HARD_STOP_AT = (time.time() + float(sys.argv[sys.argv.index("--hard-stop-minutes") + 1]) * 60
                if "--hard-stop-minutes" in sys.argv else 0)   # 2026-12-14: per-run time limit
RCS_ONLY = True     # 2026-12-14 user: send only to RCS chats (no SMS fallback)
PERSONALIZE = True  # Replace "[Name]" in the message with the college name

SMS_CONFIG_FILE = os.path.join(os.path.dirname(os.path.abspath(__file__)), "sms_config.json")
LOG_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), "logs_and_reports")

# End-of-run summary email via Gmail SMTP and the app password in email1001.json
GMAIL_APP_CONFIG = "/Volumes/Seagate/Claudes/json/email1001.json"   # Mac (2026-12-14)
REPORT_RECIPIENT = {"email": "jainsandeep729@gmail.com", "name": "Sandeep Jain"}
RUN_RESULTS = []   # One entry per contact attempted in this run, used for the report email
# 2026-12-17 user: when a run ends, check the chats of the LAST 10 numbers sent in that run; where the chat shows
# neither a failure nor an image, attach and send the poster again (some chats had the text but no image).
RECHECK = False          # True during that end-of-run pass
RECHECK_LAST = 10
RECHECK_IDS = []         # candidate ids sent in this run, in order
RECHECK_STATS = {"checked": 0, "has_image": 0, "failed_chat": 0, "poster_sent": 0, "poster_failed": 0}
# 2026-12-17 user: on-demand RERUN (--rerun): the last 10 numbers this phone attempted today for this campaign; where
# the chat lacks the message and/or the image (incl. numbers skipped as "no RCS"), send what is missing again.
RERUN = "--rerun" in sys.argv
RERUN_LAST = 20          # user 2026-12-17: the rerun looks at the last 20 numbers (end-of-run recheck stays at 10)
if "--rerun-last" in sys.argv:   # 2026-12-17: after a long run, check more of today's chats, e.g. --rerun-last 200
    RERUN = True
    RERUN_LAST = int(sys.argv[sys.argv.index("--rerun-last") + 1])
RERUN_STATS = {"checked": 0, "complete": 0, "still_no_rcs": 0, "text_sent": 0, "poster_sent": 0, "now_delivered": 0,
               "tick_double": 0, "tick_single": 0}
# 2026-12-17 user: EXPERIMENT (--plan "id:mode,id:mode,..."): phone 1 chats did not show the text / image on the phone.
# Each listed number is sent with one approach so Sandeep can see on phone 1 which one shows. Modes:
#   text_image  = current way (text, then the image)      image_text = image first, then the text
#   caption     = text typed + image staged, ONE send      text_wait  = page reloaded first, 60 s between text and image
#   text_only   = text alone                               image_only = image alone (2nd pass of text_only numbers)
# A number may appear twice (text_only, later image_only). No end-of-run recheck in this mode. Duplicates are accepted.
# 2026-12-17 user: --start-id N = this run only takes candidates from record N up (GPT GURU on phone 2 jumps to the
# colleges Bizathon attempted today, for the phone 1 / phone 2 comparison). The skipped records stay pending.
START_ID = int(sys.argv[sys.argv.index("--start-id") + 1]) if "--start-id" in sys.argv else 0
EXP_PLAN = []
if "--plan" in sys.argv:
    for _p in sys.argv[sys.argv.index("--plan") + 1].split(","):
        _i, _m = _p.split(":")
        assert _m in ("text_image", "image_text", "caption", "text_wait", "text_only", "image_only"), _m
        EXP_PLAN.append((int(_i), _m))
EXP_MODE = None
EXP_LOG = []             # (time, phone, college, mode, result)
# 2026-12-17 user: after sending the poster, wait until the chat shows it went through (not just clicked).
POSTER_CONFIRM_WAIT = 60   # s; not confirmed by then -> sent again in the end-of-run recheck
POSTER_UNCONFIRMED = []    # candidate ids whose poster was not confirmed in this run
POSTER_STATS = {"confirmed": 0, "not_confirmed": 0, "failed": 0}
POSTER_STATE_JS = """() => {
    const list = document.querySelector('mws-messages-list') || document.body;
    const msgs = [...list.querySelectorAll('mws-message-wrapper, mws-message-part-router, [data-e2e-message-wrapper]')];
    const last = msgs.length ? msgs[msgs.length - 1] : list;
    const txt = (last.innerText || '') + ' ' + (last.getAttribute('aria-label') || '');
    const img = [...last.querySelectorAll('img')].some(i => (i.naturalWidth || i.width) > 80)
                || last.querySelectorAll('mws-image-part, mws-media-part, [class*="image-part"]').length > 0;
    return {img: img,
            failed: /not sent|failed to send|click to try again|couldn.t send/i.test(txt),
            sending: /sending|uploading|\\b0%|\\d{1,2}%/i.test(txt),
            done: /\\b(sent|delivered|read|seen)\\b/i.test(txt)};
}"""


# 2026-12-17 user step 3: the browser's "RCS message" label is not proof that the number is really on RCS (12
# colleges showed nothing on phone 1). Watch the TEXT bubble's status for "Delivered" / "Read" after sending.
# Phase 1 = OBSERVE ONLY (TEXT_DELIVERED_GATE False): the status is logged + counted, nothing is skipped. After
# Sandeep compares it with phone 1, the gate can be switched on: no "Delivered" -> no image, status no_delivery.
TEXT_DELIVERED_WAIT = 0       # s; 2026-12-17 19:16 user: no wait between text and image (was 45, observe-only)
TEXT_DELIVERED_GATE = False
TEXT_STATUS_STATS = {"delivered": 0, "sent_only": 0, "unknown": 0}
TEXT_STATUS_JS = """() => {
    const list = document.querySelector('mws-messages-list') || document.body;
    const msgs = [...list.querySelectorAll('mws-message-wrapper, [data-e2e-message-wrapper]')];
    const tail = msgs.slice(-2).map(m => (m.innerText || '') + ' ' + (m.getAttribute('aria-label') || '')).join(' ');
    const st = [...list.querySelectorAll('mws-message-status, [class*="status"]')].slice(-2)
               .map(e => (e.innerText || '') + ' ' + (e.getAttribute('aria-label') || '')).join(' ');
    const t = (tail + ' ' + st);
    return {delivered: /\\b(delivered|read|seen)\\b/i.test(t), sent: /\\bsent\\b/i.test(t), raw: st.slice(-120)};
}"""


def _human_pause():
    """2026-12-17 user: more human - 0.6-1.8 s before every click (global human-speed rule)."""
    time.sleep(random.uniform(0.6, 1.8))


def _type_human(loc, text):
    """2026-12-17 user: type key by key, 60-140 ms per key (no instant fill)."""
    loc.click(timeout=5000)
    for ch in text:
        if ch == "\n":                 # 2026-12-17 19:12: Enter SENDS in Google Messages - a new line is Shift+Enter
            loc.press("Shift+Enter")
        elif ch != "\r":
            loc.press_sequentially(ch)
        time.sleep(random.uniform(0.06, 0.14))


def wait_text_delivered(page, seconds=TEXT_DELIVERED_WAIT):
    """'delivered' when the newest text shows Delivered / Read, 'sent_only' when it stays at Sent, else 'unknown'."""
    end = time.time() + seconds
    state = {}
    while time.time() < end:
        time.sleep(3)
        try:
            state = page.evaluate(TEXT_STATUS_JS)
        except Exception:
            continue
        if state.get("delivered"):
            return "delivered", state.get("raw", "")
    return ("sent_only" if state.get("sent") else "unknown"), state.get("raw", "")


def wait_poster_delivered(page, seconds=POSTER_CONFIRM_WAIT):
    """'confirmed' when the newest message is an image that is no longer sending (or says sent / delivered),
    'failed' when Google Messages shows a send failure, 'not_confirmed' after `seconds`."""
    end = time.time() + seconds
    state = {}
    while time.time() < end:
        time.sleep(3)
        try:
            state = page.evaluate(POSTER_STATE_JS)
        except Exception:
            continue
        if state.get("failed"):
            return "failed"
        if state.get("img") and (state.get("done") or not state.get("sending")):
            return "confirmed"
    return "not_confirmed"
RUN_LOG_PATH = None  # Per-run record-level log (sent/failed), set in init_run_log()

def load_config():
    """Loads timing and sender settings from sms_config.json."""
    if not os.path.exists(SMS_CONFIG_FILE):
        print(f"[Warning] Config file not found: {SMS_CONFIG_FILE}. Using defaults.")
        return {
            "delay": {"min_seconds": 20, "max_seconds": 40},
            "batch": {"size": 15, "long_break_min_seconds": 180, "long_break_max_seconds": 300},
            "senders": [
                {"number": "7249072620", "daily_limit": 250, "profile_folder": "/Volumes/Seagate/Claudes/Mumbai_Colleges_RCS/user_data_sms", "label": "7249072620"}
            ],
            "test_numbers": [
                {"number": "9860090620", "name": "TEST - Sandeep (9860090620)"}
            ]
        }
    with open(SMS_CONFIG_FILE, "r", encoding="utf-8") as f:
        cfg = json.load(f)
    print(f"[Config] Loaded settings from {SMS_CONFIG_FILE}")
    return cfg

CONFIG = load_config()

# Timing constants — loaded from sms_config.json
RANDOM_DELAY_MIN = CONFIG["delay"]["min_seconds"]
RANDOM_DELAY_MAX = CONFIG["delay"]["max_seconds"]
BATCH_SIZE       = CONFIG["batch"]["size"]
LONG_BREAK_MIN   = CONFIG["batch"]["long_break_min_seconds"]
LONG_BREAK_MAX   = CONFIG["batch"]["long_break_max_seconds"]

# Global variables set at startup via sender selection
SENDER_NUMBER = CONFIG["senders"][0]["number"]
USER_DATA_DIR = os.path.join(os.getcwd(), CONFIG["senders"][0]["profile_folder"])
TOTAL_LIMIT   = CONFIG["senders"][0]["daily_limit"]

# Campaign message is still to be provided — sending is blocked while this placeholder is present
MESSAGE_PLACEHOLDER = "[CAMPAIGN MESSAGE TO BE PROVIDED]"
MESSAGE_TEMPLATE = """🏆 PlacementHub BIZATHON: free online business plan competition for UG/PG teams, Jan 2027. Cash prizes.
Register: https://placementhub.online/competition/"""
# 2026-12-14 user: shortened (was 6 lines: Free | Online | UG/PG | Teams of 3 | Cash prizes / Next round / Call / Team).
# Same campaign name kept on purpose: colleges already sent this campaign are not messaged twice.
# File attachment to send along with the message (None = no attachment; PDF/JPG/PNG supported)
MESSAGE_ATTACHMENT_PDF = os.path.join(
    os.path.dirname(os.path.abspath(__file__)),
    "shared", "assets", "Bizathon_Poster.jpg",
)
# Campaign tied to MESSAGE_TEMPLATE — change both together when the message changes
MESSAGE_CAMPAIGN_NAME = "bizathon_jan27"
MESSAGE_CAMPAIGN_DESCRIPTION = "PlacementHub BIZATHON Inter-College Business Plan Competition Jan 2027 invite to TPOs"
# Live mode only targets candidates imported with this source tag (None = all candidates)
MESSAGE_CAMPAIGN_SOURCE = "india_college_phones_all_2026-10-15"

# 2026-12-16 user: a second campaign (GPT GURU poster) sent from the second phone 8275472153 (Edge).
# Chosen with --campaign <name>; without it everything stays Bizathon (the scheduled runs are unchanged).
CAMPAIGNS = {
    "gpt_guru_2027": {
        # user 2026-12-17: send BOTH - the text below (seen and approved by Sandeep), then the poster as the next message
        # (was image only on 16 Dec). The end-of-run recheck still sends only a missing poster.
        "poster_only": False,
        # 2026-12-17 user: register by email to support@placementhub.online; registration + participation completely free
        "template": ("PlacementHub invites your students to GPT GURU, an AI problem-solving contest using ChatGPT. "
                     "150+ real-world topics. First prize Rs 10,000. Individual participation. "
                     "Registration and participation are completely free. "
                     "To register, send an email to support@placementhub.online by 2 January 2027. "
                     "www.placementhub.online"),
        "attachment": os.path.join(os.path.dirname(os.path.abspath(__file__)), "shared", "assets",
                                   "GPT_Guru_light_v5_footer_portrait.png"),
        "description": "PlacementHub GPT GURU AI problem-solving contest invite to TPOs (phone 8275472153)",
    },
}
if "--campaign" in sys.argv:
    _c = sys.argv[sys.argv.index("--campaign") + 1]
    if _c not in CAMPAIGNS:
        sys.exit(f"Unknown --campaign {_c!r}; known: {', '.join(CAMPAIGNS)}")
    MESSAGE_TEMPLATE = CAMPAIGNS[_c]["template"]
    MESSAGE_ATTACHMENT_PDF = CAMPAIGNS[_c]["attachment"]
    MESSAGE_CAMPAIGN_NAME = _c
    MESSAGE_CAMPAIGN_DESCRIPTION = CAMPAIGNS[_c]["description"]
CAMPAIGN_POSTER_ONLY = "--campaign" in sys.argv and CAMPAIGNS[sys.argv[sys.argv.index("--campaign") + 1]].get("poster_only", False)
# 2026-12-16: errors that are NOT the number's fault (Google Messages not usable, mostly the phone unreachable /
# asleep). They are recorded as 'failed_technical' (retried later), never put on the failed_numbers block list, and
# TECH_STOP_AFTER of them in a row stop the run ("phone not reachable?") instead of using up the list.
TECHNICAL_RE = re.compile(r"Could not find message input text box|Locator\.\w+: Timeout|Timeout \d+ms exceeded|"
                          r"strict mode violation|Message still in compose box|reach (your )?phone|phone (is )?not connected|"
                          r"Target page, context or browser has been closed", re.I)
TECH_STOP_AFTER = 3
RCS_LABEL_WAIT = 12   # s to wait for 'RCS message' before a chat counts as no RCS (set per sender: rcs_label_wait)
PHONE_OFFLINE_RE = re.compile(r"trying to reach (your )?phone|phone (is )?(not connected|offline|unreachable)|"
                              r"reconnect(ing)? to (your )?phone|check your phone", re.I)
# 2026-12-16 user: both phones run together (phone 2 15 min after phone 1). Each phone writes when its sends start
# and when the next is planned (SEND_CLOCK); before a send it waits (at most SYNC_MAX_WAIT s) so that its send starts
# at least SYNC_MIN_APART s away from the other phone's sends, i.e. in the other phone's gap. Only while the other
# phone is active (clock updated in the last 5 min). Off: RCS_NO_SYNC=1. Experimental (decide after 17 Dec).
SEND_CLOCK = os.path.join(LOG_DIR, "rcs_send_clock.json")
SYNC_MIN_APART = 40
SYNC_MAX_WAIT = 60


def _clock_update(sender, **fields):
    import fcntl
    try:
        os.makedirs(LOG_DIR, exist_ok=True)
        with open(SEND_CLOCK, "a+", encoding="utf-8") as f:
            fcntl.flock(f, fcntl.LOCK_EX)
            f.seek(0)
            try:
                data = json.loads(f.read() or "{}")
            except ValueError:
                data = {}
            data.setdefault(sender, {}).update(fields, updated=time.time())
            f.seek(0); f.truncate(); f.write(json.dumps(data))
            fcntl.flock(f, fcntl.LOCK_UN)
    except Exception as e:
        print(f"  [Sync] clock not written: {e}")


def wait_for_other_phone_gap(sender):
    """Shift this send into the other phone's gap; returns the seconds waited."""
    if os.environ.get("RCS_NO_SYNC") == "1":
        return 0
    try:
        data = json.loads(open(SEND_CLOCK, encoding="utf-8").read() or "{}")
    except (OSError, ValueError):
        return 0
    now = time.time()
    marks = []
    for other, v in data.items():
        if other == sender or now - v.get("updated", 0) > 300:
            continue                                   # not running now
        marks += [m for m in (v.get("last_send_start"), v.get("next_send_at")) if m]
    wait = 0.0
    for m in sorted(marks):                            # push past every other-phone send closer than SYNC_MIN_APART
        if abs((now + wait) - m) < SYNC_MIN_APART - 1:      # 1 s tolerance for clock noise
            wait = m + SYNC_MIN_APART - now
    wait = max(0.0, min(wait, SYNC_MAX_WAIT))
    if wait >= 1:
        print(f"  [{time.strftime('%H:%M:%S')}] [Sync] other phone is sending - waiting {wait:.0f} s to send in its gap")
        time.sleep(wait)
    return wait


BROWSER_CHANNEL = "chrome"   # set per sender at start-up (sms_config.json "channel"; phone 2 = "msedge")

def init_db():
    """Initializes the database and creates all required tables if they don't exist."""
    conn = sqlite3.connect(DB_FILE, timeout=30.0)
    cursor = conn.cursor()
    
    cursor.execute("""
        CREATE TABLE IF NOT EXISTS candidates (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            timestamp TEXT,
            username TEXT,
            name TEXT,
            mobile_raw TEXT,
            mobile_formatted TEXT UNIQUE,
            status TEXT DEFAULT 'pending',
            sent_time TEXT,
            error_message TEXT,
            sr_no TEXT,
            college_name TEXT,
            remarks TEXT,
            is_landline INTEGER DEFAULT 0,
            is_test INTEGER DEFAULT 0
        )
    """)
    
    # Campaigns table — each campaign is a named outreach run
    cursor.execute("""
        CREATE TABLE IF NOT EXISTS campaigns (
            id          INTEGER PRIMARY KEY AUTOINCREMENT,
            name        TEXT UNIQUE NOT NULL,
            description TEXT,
            created_at  TEXT,
            status      TEXT DEFAULT 'active'
        )
    """)
    
    # campaign_deliveries — one row per candidate × campaign × channel
    cursor.execute("""
        CREATE TABLE IF NOT EXISTS campaign_deliveries (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            candidate_id INTEGER,
            campaign_name TEXT,
            channel TEXT DEFAULT 'sms',
            sender_number TEXT,
            status TEXT,
            sent_time TEXT,
            error_message TEXT,
            FOREIGN KEY(candidate_id) REFERENCES candidates(id)
        )
    """)
    
    # Ignore list table
    cursor.execute("""
        CREATE TABLE IF NOT EXISTS ignore_list (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            name TEXT,
            email TEXT,
            phone TEXT,
            added_at TEXT DEFAULT CURRENT_TIMESTAMP
        )
    """)
    # 2026-12-14 user: a number whose message failed (or has no RCS) is never tried again in any later campaign
    cursor.execute("""
        CREATE TABLE IF NOT EXISTS failed_numbers (
            phone TEXT PRIMARY KEY,
            first_failed TEXT,
            last_failed TEXT,
            campaign_name TEXT,
            reason TEXT,
            fail_count INTEGER DEFAULT 1
        )
    """)
    cursor.execute("""
        INSERT OR IGNORE INTO failed_numbers (phone, first_failed, last_failed, campaign_name, reason, fail_count)
        SELECT TRIM(k.mobile_formatted), COALESCE(d.sent_time, datetime('now', 'localtime')),
               COALESCE(d.sent_time, datetime('now', 'localtime')), d.campaign_name,
               COALESCE(d.error_message, d.status), 1
        FROM campaign_deliveries d JOIN candidates k ON k.id = d.candidate_id
        WHERE d.status IN ('failed_sms', 'no_rcs') AND k.is_test = 0 AND k.mobile_formatted IS NOT NULL
    """)


    # Replies already emailed (dedupe across India Colleges / Business Case runs same day)
    cursor.execute("""
        CREATE TABLE IF NOT EXISTS emailed_replies (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            reply_date TEXT NOT NULL,
            contact_name TEXT,
            contact_key TEXT,
            message_text TEXT,
            fingerprint TEXT UNIQUE NOT NULL,
            emailed_at TEXT
        )
    """)
    
    # Migrations: add college/landline/test columns to older DBs
    for column_def in ["sr_no TEXT", "college_name TEXT", "remarks TEXT",
                       "is_landline INTEGER DEFAULT 0", "is_test INTEGER DEFAULT 0", "source TEXT"]:
        try:
            cursor.execute(f"ALTER TABLE candidates ADD COLUMN {column_def}")
        except Exception:
            pass
    
    conn.commit()
    conn.close()

def list_campaigns_with_stats():
    """Returns all campaigns with per-channel delivery counts and remaining targets (excludes landlines and test numbers)."""
    conn = sqlite3.connect(DB_FILE, timeout=30.0)
    conn.row_factory = sqlite3.Row
    cursor = conn.cursor()
    
    cursor.execute("SELECT * FROM campaigns ORDER BY created_at DESC")
    campaigns = cursor.fetchall()
    
    total_candidates = cursor.execute("""
        SELECT COUNT(*) FROM candidates
        WHERE status NOT IN ('invalid_number', 'failed_sms') AND is_landline = 0 AND is_test = 0
          AND (? IS NULL OR source = ?)
    """, (MESSAGE_CAMPAIGN_SOURCE, MESSAGE_CAMPAIGN_SOURCE)).fetchone()[0]
    landline_count = cursor.execute("SELECT COUNT(*) FROM candidates WHERE is_landline = 1").fetchone()[0]
    
    result = []
    for c in campaigns:
        name = c['name']
        sms_sent = cursor.execute("""
            SELECT COUNT(*) FROM campaign_deliveries
            WHERE campaign_name = ? AND channel = 'sms' AND status IN ('sent_sms', 'sent')
              AND candidate_id IN (SELECT id FROM candidates WHERE is_test = 0)
        """, (name,)).fetchone()[0]
        sms_failed = cursor.execute("""
            SELECT COUNT(*) FROM campaign_deliveries
            WHERE campaign_name = ? AND channel = 'sms' AND status = 'failed_sms'
              AND candidate_id IN (SELECT id FROM candidates WHERE is_test = 0)
        """, (name,)).fetchone()[0]
        email_sent = cursor.execute("""
            SELECT COUNT(*) FROM campaign_deliveries
            WHERE campaign_name = ? AND channel = 'email' AND status = 'sent_email'
        """, (name,)).fetchone()[0]
        remaining = total_candidates - sms_sent
        result.append({
            'id': c['id'], 'name': name, 'description': c['description'],
            'status': c['status'], 'created_at': c['created_at'],
            'sms_sent': sms_sent, 'sms_failed': sms_failed, 'email_sent': email_sent,
            'total': total_candidates, 'remaining_sms': remaining,
            'landlines': landline_count
        })
    conn.close()
    return result

def select_or_create_campaign():
    """Interactive campaign selector. Returns the chosen campaign name."""
    campaigns = list_campaigns_with_stats()
    
    print("\n" + "=" * 65)
    print(" CAMPAIGN SELECTION")
    print("=" * 65)
    
    if campaigns:
        for i, c in enumerate(campaigns, 1):
            status_tag = f"[{c['status'].upper()}]"
            print(f"  {i}. {c['name']} {status_tag}")
            print(f"       {c['description'] or ''}")
            print(f"       SMS: {c['sms_sent']} sent | {c['sms_failed']} failed | Email: {c['email_sent']} sent | Remaining SMS: {c['remaining_sms']} | Landlines skipped: {c['landlines']}")
    else:
        print("  (No campaigns found)")
    
    new_opt = len(campaigns) + 1
    print(f"  {new_opt}. [Create new campaign]")
    print("=" * 65)
    
    try:
        choice = input(f"Select campaign (1-{new_opt}): ").strip()
    except KeyboardInterrupt:
        print("\nExiting.")
        sys.exit(0)
    
    try:
        idx = int(choice)
    except ValueError:
        idx = 1  # default to first
    
    if 1 <= idx <= len(campaigns):
        selected = campaigns[idx - 1]
        print(f"\n[✓] Selected campaign: {selected['name']}")
        print(f"    Remaining to SMS: {selected['remaining_sms']}")
        return selected['name']
    else:
        # Create new campaign
        try:
            name = input("Enter new campaign name (e.g. mumbai_colleges_outreach): ").strip()
            if not name:
                print("[Error] Name cannot be empty. Exiting.")
                sys.exit(1)
            desc = input("Enter description (optional): ").strip()
        except KeyboardInterrupt:
            print("\nExiting.")
            sys.exit(0)
        
        conn = sqlite3.connect(DB_FILE, timeout=30.0)
        cursor = conn.cursor()
        cursor.execute("""
            INSERT OR IGNORE INTO campaigns (name, description, created_at, status)
            VALUES (?, ?, ?, 'active')
        """, (name, desc, time.strftime("%Y-%m-%d")))
        conn.commit()
        conn.close()
        print(f"\n[✓] Created new campaign: {name}")
        return name

def ensure_message_campaign():
    """Creates the campaign tied to MESSAGE_TEMPLATE if missing and returns its name."""
    conn = sqlite3.connect(DB_FILE, timeout=30.0)
    cursor = conn.cursor()
    cursor.execute("""
        INSERT OR IGNORE INTO campaigns (name, description, created_at, status)
        VALUES (?, ?, ?, 'active')
    """, (MESSAGE_CAMPAIGN_NAME, MESSAGE_CAMPAIGN_DESCRIPTION, time.strftime("%Y-%m-%d")))
    conn.commit()
    conn.close()
    
    for c in list_campaigns_with_stats():
        if c['name'] == MESSAGE_CAMPAIGN_NAME:
            print(f"\n[✓] Campaign: {c['name']}")
            print(f"    {c['description'] or ''}")
            print(f"    SMS: {c['sms_sent']} sent | Remaining SMS: {c['remaining_sms']} | Landlines skipped: {c['landlines']}")
            break
    return MESSAGE_CAMPAIGN_NAME

def launcher_chose_mode():
    """True when a .bat already chose test or live, so later prompts use defaults."""
    return "--test" in sys.argv or "--live" in sys.argv


def select_run_mode():
    """Interactive mode selector. Returns True for Test mode, False for Live campaign.
    --test and --live skip the menu and do not ask for YES."""
    test_list = ", ".join(t["number"] for t in CONFIG.get("test_numbers", []))
    
    if "--test" in sys.argv:
        print("\n[✓] TEST mode selected (--test).")
        return True
    if "--live" in sys.argv:
        print("\n[✓] LIVE mode selected (--live).")
        return False
    else:
        print("\n" + "=" * 65)
        print(" RUN MODE")
        print("=" * 65)
        print(f"  1. TEST  - send only to test number(s): {test_list} [Default]")
        print(f"  2. LIVE  - send to college contacts (landlines are skipped)")
        print("=" * 65)
        
        try:
            choice = input("Select mode (1-2, default 1): ").strip()
        except KeyboardInterrupt:
            print("\nExiting.")
            sys.exit(0)
    
    if choice != "2":
        print("\n[✓] TEST mode selected.")
        return True
    
    try:
        confirm = input("LIVE mode will message real college contacts. Have you tested on your number? Type YES to continue: ").strip()
    except KeyboardInterrupt:
        print("\nExiting.")
        sys.exit(0)
    
    if confirm != "YES":
        print("[Exit] Live run not confirmed. Exiting.")
        sys.exit(0)
    
    print("\n[✓] LIVE mode selected.")
    return False

def get_sent_today_count(sender_number):
    """Counts how many SMS messages have been successfully sent by this sender today (local time)."""
    conn = sqlite3.connect(DB_FILE, timeout=30.0)
    cursor = conn.cursor()
    cursor.execute("""
        SELECT COUNT(*) FROM campaign_deliveries 
        WHERE sender_number = ?
          AND channel = 'sms'
          AND status IN ('sent_sms', 'sent')
          AND date(sent_time) = date('now', 'localtime')
    """, (sender_number,))
    count = cursor.fetchone()[0]
    conn.close()
    return count

CONTROL_PHONE = "919860090620"
TRIM_DIGITS = lambda v: re.sub(r"\D", "", v or "")   # 2026-12-17 user: every live batch also goes to Sandeep's own number (control)


def get_target_candidates(campaign_name, test_mode):
    rows = _get_target_candidates_inner(campaign_name, test_mode)
    if test_mode or RECHECK:
        return rows
    if CONTROL_PHONE.endswith(SENDER_NUMBER):     # 2026-12-17: phone 3 IS 9860090620 - no copy to itself
        return [r for r in rows if TRIM_DIGITS(r["mobile_formatted"]) != CONTROL_PHONE]
    conn = sqlite3.connect(DB_FILE, timeout=30.0)
    conn.row_factory = sqlite3.Row
    ctl = conn.execute("SELECT * FROM candidates WHERE TRIM(mobile_formatted) = ? AND is_test = 1 ORDER BY id LIMIT 1",
                       (CONTROL_PHONE,)).fetchone()
    conn.close()
    if ctl is None:
        print(f"[Control] {CONTROL_PHONE} not found in candidates - batch runs without it")
        return rows
    print(f"[Control] {CONTROL_PHONE[2:]} gets this batch first (Sandeep's control copy)")
    if EXP_PLAN:
        EXP_PLAN.insert(0, (ctl["id"], "text_image"))
    return [ctl] + [r for r in rows if r["id"] != ctl["id"]]


def _get_target_candidates_inner(campaign_name, test_mode):
    if EXP_PLAN and not RECHECK:                  # 2026-12-17 experiment: exactly the planned numbers, in plan order
        conn = sqlite3.connect(DB_FILE, timeout=30.0)
        conn.row_factory = sqlite3.Row
        rows = [conn.execute("SELECT * FROM candidates WHERE id = ?", (i,)).fetchone() for i, _m in EXP_PLAN]
        conn.close()
        return rows
    if RECHECK:                                   # 2026-12-17: the end-of-run poster check
        conn = sqlite3.connect(DB_FILE, timeout=30.0)
        conn.row_factory = sqlite3.Row
        # unconfirmed posters of this run first, then the last RECHECK_LAST numbers (each once)
        ids = list(dict.fromkeys(POSTER_UNCONFIRMED + RECHECK_IDS[-RECHECK_LAST:]))
        if RERUN:                                 # last 10 attempted today (sent, no RCS, technical), oldest first
            ids = [r[0] for r in conn.execute(
                "SELECT candidate_id FROM campaign_deliveries WHERE sender_number = ? AND campaign_name = ? "
                "AND status IN ('sent_sms', 'no_rcs', 'failed_technical') AND date(sent_time) = date('now','localtime') "
                "ORDER BY sent_time DESC LIMIT ?", (SENDER_NUMBER, campaign_name, RERUN_LAST)).fetchall()][::-1]
        if not ids:                               # --recheck-only: the last N sent today by this phone + campaign
            ids = [r[0] for r in conn.execute(
                "SELECT candidate_id FROM campaign_deliveries WHERE sender_number = ? AND campaign_name = ? "
                "AND status = 'sent_sms' AND date(sent_time) = date('now','localtime') ORDER BY sent_time DESC LIMIT ?",
                (SENDER_NUMBER, campaign_name, RECHECK_LAST)).fetchall()][::-1]
        rows = [conn.execute("SELECT * FROM candidates WHERE id = ?", (i,)).fetchone() for i in ids]
        conn.close()
        return [r for r in rows if r is not None]
    return _get_target_candidates(campaign_name, test_mode)


def _get_target_candidates(campaign_name, test_mode):
    """Test mode: all test numbers (re-sendable). Live mode: mobile college contacts not yet SMS'd for this campaign."""
    conn = sqlite3.connect(DB_FILE, timeout=30.0)
    conn.row_factory = sqlite3.Row
    cursor = conn.cursor()
    if test_mode:
        cursor.execute("SELECT * FROM candidates WHERE is_test = 1 ORDER BY id ASC")
    else:
        cursor.execute("""
            SELECT * FROM candidates 
            WHERE status NOT IN ('invalid_number', 'failed_sms')
              AND is_landline = 0
              AND is_test = 0
              AND (? IS NULL OR source = ?)
              AND id >= ?
              -- 2026-12-17: a number that already gave a technical error TODAY waits for tomorrow; otherwise the same
              -- 3 numbers are first in every restart and stop the run again ("3 technical errors in a row")
              AND id NOT IN (SELECT candidate_id FROM campaign_deliveries WHERE campaign_name = ?
                               AND status = 'failed_technical' AND date(sent_time) = date('now','localtime'))
              AND TRIM(mobile_formatted) NOT IN (SELECT TRIM(phone) FROM ignore_list WHERE phone IS NOT NULL)
              AND TRIM(mobile_formatted) NOT IN (SELECT phone FROM failed_numbers)
              AND id NOT IN (
                  SELECT candidate_id FROM campaign_deliveries 
                  WHERE campaign_name = ?
                    AND channel = 'sms'
                    AND status IN ('sent_sms', 'sent', 'failed_sms', 'no_rcs')
              )
            ORDER BY id ASC
        """, (MESSAGE_CAMPAIGN_SOURCE, MESSAGE_CAMPAIGN_SOURCE, START_ID, campaign_name, campaign_name))
    rows = cursor.fetchall()
    if not test_mode and START_ID and not rows:   # 2026-12-17 user: complete the WHOLE list -> after the end, go back
        conn.close()                               # to the records before --start-id
        print(f"[Status] Nothing left from record {START_ID} on - continuing with the earlier records.")
        globals()["START_ID"] = 0
        return _get_target_candidates_inner(campaign_name, test_mode)
    conn.close()
    return rows

def remember_failed_number(candidate_id, campaign_name, reason):
    """2026-12-14 user: keep failed numbers so no later campaign tries them again (test numbers excluded)."""
    try:
        conn = sqlite3.connect(DB_FILE, timeout=30.0)
        row = conn.execute("SELECT TRIM(mobile_formatted), is_test FROM candidates WHERE id = ?", (candidate_id,)).fetchone()
        if row and row[0] and not row[1]:
            now = time.strftime("%Y-%m-%d %H:%M:%S")
            conn.execute("""
                INSERT INTO failed_numbers (phone, first_failed, last_failed, campaign_name, reason, fail_count)
                VALUES (?, ?, ?, ?, ?, 1)
                ON CONFLICT(phone) DO UPDATE SET last_failed = excluded.last_failed,
                    campaign_name = excluded.campaign_name, reason = excluded.reason, fail_count = fail_count + 1
            """, (row[0], now, now, campaign_name, (reason or "")[:300]))
            conn.commit()
        conn.close()
    except Exception as e:
        print(f"  [Warning] could not record failed number: {e}")
def update_campaign_delivery(candidate_id, campaign_name, sender_number, status, error_msg=None):
    """Logs/updates SMS delivery for this campaign+channel='sms'. Never touches email rows."""
    conn = sqlite3.connect(DB_FILE, timeout=30.0)
    try:
        cursor = conn.cursor()
        # 2026-12-14: time of EVERY attempt (sent / failed / no RCS) - used by delete_campaign_messages.py
        sent_time = time.strftime("%Y-%m-%d %H:%M:%S")
        
        # Look for an existing SMS delivery row for this candidate+campaign
        cursor.execute("""
            SELECT id FROM campaign_deliveries 
            WHERE candidate_id = ? AND campaign_name = ? AND channel = 'sms'
        """, (candidate_id, campaign_name))
        row = cursor.fetchone()
        
        if row:
            cursor.execute("""
                UPDATE campaign_deliveries 
                SET sender_number = ?, status = ?, sent_time = ?, error_message = ? 
                WHERE id = ?
            """, (sender_number, status, sent_time, error_msg, row[0]))
        else:
            cursor.execute("""
                INSERT INTO campaign_deliveries (candidate_id, campaign_name, channel, sender_number, status, sent_time, error_message)
                VALUES (?, ?, 'sms', ?, ?, ?, ?)
            """, (candidate_id, campaign_name, sender_number, status, sent_time, error_msg))
        
        # Update candidates table status — never downgrade from sent_sms
        if status == 'sent_sms':
            cursor.execute("""
                UPDATE candidates 
                SET status = 'sent_sms', sent_time = ?, error_message = NULL 
                WHERE id = ?
            """, (sent_time, candidate_id))
        elif status == 'failed_sms':
            cursor.execute("""
                UPDATE candidates 
                SET status = 'failed_sms', error_message = ? 
                WHERE id = ? AND status NOT IN ('sent', 'sent_sms')
            """, (error_msg, candidate_id))
            
        conn.commit()
    finally:
        # A failed commit leaves a pending write lock — close so the next write isn't blocked
        conn.close()

def ensure_log_dir():
    os.makedirs(LOG_DIR, exist_ok=True)

def init_run_log(run_started):
    """Create a new record-level run log under logs_and_reports/."""
    global RUN_LOG_PATH
    ensure_log_dir()
    stamp = time.strftime("%Y%m%d_%H%M%S")
    mode = "TEST" if TEST_MODE else "LIVE"
    safe_campaign = re.sub(r"[^\w\-]+", "_", CAMPAIGN_NAME or "campaign")
    RUN_LOG_PATH = os.path.join(LOG_DIR, f"{safe_campaign}_{mode}_{stamp}.log")
    with open(RUN_LOG_PATH, "a", encoding="utf-8") as f:
        f.write("=== Colleges RCS run log ===\n")
        f.write(f"Started   : {run_started}\n")
        f.write(f"Mode      : {mode}\n")
        f.write(f"Campaign  : {CAMPAIGN_NAME}\n")
        f.write(f"Sender    : {SENDER_NUMBER}\n")
        f.write("Columns   : TIME  STATUS  NAME (PHONE) [- ERROR]\n")
        f.write("-" * 60 + "\n")
    print(f"[Log] Record-level log: {RUN_LOG_PATH}")
    return RUN_LOG_PATH

def append_run_log(line):
    if not RUN_LOG_PATH:
        return
    try:
        with open(RUN_LOG_PATH, "a", encoding="utf-8") as f:
            f.write(line.rstrip() + "\n")
    except Exception as e:
        print(f"[Log] Could not write log: {e}")

def record_result(name, phone, status, error=""):
    """Append to RUN_RESULTS and the on-disk run log (same detail the email uses)."""
    row = {
        "name": name,
        "phone": phone,
        "status": status,
        "time": time.strftime("%H:%M:%S"),
        "error": error or "",
    }
    RUN_RESULTS.append(row)
    err_bit = f" - {row['error']}" if row["error"] else ""
    append_run_log(f"{row['time']}  {status.upper():7}  {name} ({phone}){err_bit}")
    return row

def save_report_copy(text_content, batch_no=None):
    """Write the email body to logs_and_reports so fail lists survive beyond Gmail."""
    try:
        ensure_log_dir()
        stamp = time.strftime("%Y%m%d_%H%M%S")
        mode = "TEST" if TEST_MODE else "LIVE"
        safe_campaign = re.sub(r"[^\w\-]+", "_", CAMPAIGN_NAME or "campaign")
        if batch_no:
            name = f"report_{safe_campaign}_{mode}_batch{batch_no}_{stamp}.txt"
        else:
            name = f"report_{safe_campaign}_{mode}_{stamp}.txt"
        path = os.path.join(LOG_DIR, name)
        with open(path, "w", encoding="utf-8") as f:
            f.write(text_content)
        print(f"[Report] Saved copy: {path}")
        append_run_log(f"[Report] Saved copy: {path}")
        return path
    except Exception as e:
        print(f"[Report] Could not save report copy: {e}")
        return None

def detect_send_failure(page, expected_msg=None, settle_sec=4):
    """After Send is clicked, look for Google Messages failure cues.

    Returns a short reason string when a failure is visible, else None.
    Checks several signals because the UI wording and placement vary:
      - 'Not sent, click to try again' (and close variants)
      - aria-label / status on the latest message bubble
      - compose box still holding the message (send never left the box)
    """
    time.sleep(settle_sec)

    fail_text_patterns = [
        "Not sent, click to try again",
        "Not sent. Click to try again",
        "Not sent. Check options",
        "Couldn't send",
        "Could not send",
        "Can't send",
        "Cannot send",
        "Message not sent",
        "Failed to send",
        "Unable to send",
    ]

    # 1) Visible failure copy in the conversation (prefer the last match)
    for phrase in fail_text_patterns:
        try:
            loc = page.get_by_text(phrase, exact=False)
            if loc.count() > 0 and loc.last.is_visible():
                return phrase
        except Exception:
            continue

    # 2) aria-label / status on recent message parts (outgoing bubble status)
    try:
        parts = page.locator(
            "mws-text-message-part, mws-message-status, [aria-label*='Not sent' i], [aria-label*='not sent' i]"
        )
        n = parts.count()
        start = max(0, n - 6)
        for i in range(n - 1, start - 1, -1):
            el = parts.nth(i)
            label = ""
            text = ""
            try:
                label = el.get_attribute("aria-label") or ""
            except Exception:
                pass
            try:
                text = el.inner_text(timeout=500) or ""
            except Exception:
                pass
            combined = f"{label} {text}".lower()
            if "not sent" in combined or "try again" in combined:
                return "Not sent, click to try again"
            if "couldn't send" in combined or "could not send" in combined:
                return "Couldn't send"
            if "failed to send" in combined or "unable to send" in combined:
                return "Failed to send"
    except Exception:
        pass

    # 3) Compose box still holds the message → click likely did not send
    if expected_msg:
        try:
            text_box = page.locator("mws-message-compose div[contenteditable='true']")
            if not text_box.is_visible():
                text_box = page.locator("mws-message-compose textarea")
            if text_box.is_visible():
                leftover = text_box.evaluate(
                    "el => el.value !== undefined ? el.value : el.innerText"
                ) or ""
                left_norm = " ".join(leftover.split())
                expect_norm = " ".join(expected_msg.split())
                if left_norm and expect_norm and left_norm == expect_norm:
                    return "Message still in compose box after send"
        except Exception:
            pass

    return None

def build_message(name):
    """Builds the message, optionally personalizing with the college name."""
    if PERSONALIZE and name:
        return MESSAGE_TEMPLATE.replace("[Name]", f"{name}")
    return MESSAGE_TEMPLATE

def send_report_email(run_started, interrupted=False, batch_no=None, batch_results=None):
    """2026-12-17 user: "I don't need emails. Telegram is sufficient." -> no report email. The run status goes to
    Telegram from the scheduled wrapper; the record-level log stays in logs_and_reports/."""
    print("[Report] Email report off (Telegram only, user 2026-12-17); details in the run log.")
    return


def _send_report_email_unused(run_started, interrupted=False, batch_no=None, batch_results=None):
    """Emails a summary of this run via Gmail SMTP. With batch_no, reports just that batch."""
    import smtplib
    from email.mime.text import MIMEText

    try:
        with open(GMAIL_APP_CONFIG, "r", encoding="utf-8-sig") as f:
            profiles = json.load(f).get("profiles") or {}
        if not profiles:
            print("[Report] Gmail app password file has no profiles — summary email not sent")
            return
        sender_email, app_password = next(iter(profiles.items()))
        app_password = app_password.replace(" ", "")

        results = batch_results if batch_no else RUN_RESULTS
        sent = [r for r in results if r["status"] == "sent"]
        failed = [r for r in results if r["status"] == "failed"]
        run_sent = sum(1 for r in RUN_RESULTS if r["status"] == "sent")
        run_failed = sum(1 for r in RUN_RESULTS if r["status"] == "failed")
        remaining = next((c['remaining_sms'] for c in list_campaigns_with_stats() if c['name'] == CAMPAIGN_NAME), "?")
        mode = "TEST" if TEST_MODE else "LIVE"

        if batch_no:
            subject = f"[{mode}] Colleges RCS Campaign '{CAMPAIGN_NAME}' - Batch {batch_no}: {len(sent)} sent, {len(failed)} failed"
            status_line = f"Batch {batch_no} of your Colleges RCS campaign is complete (long break started)."
        else:
            subject = f"[{mode}] Colleges RCS Campaign '{CAMPAIGN_NAME}' - {len(sent)} sent, {len(failed)} failed"
            status_line = f"Your Colleges RCS campaign run has {'been interrupted' if interrupted else 'finished'}."
        text_content = (
            f"Hello,\n\n{status_line}\n\n"
            f"Mode: {mode}\n"
            f"Campaign: {CAMPAIGN_NAME}\n"
            f"Sender: {SENDER_NUMBER}\n"
            f"Started: {run_started}\n"
            f"{'Batch finished' if batch_no else 'Finished'}: {time.strftime('%Y-%m-%d %H:%M:%S')}\n\n"
            f"Sent: {len(sent)}\n"
            f"Failed: {len(failed)}\n"
        )
        if batch_no:
            text_content += f"Run total so far: {run_sent} sent, {run_failed} failed\n"
        text_content += f"Remaining in campaign (live contacts): {remaining}\n"
        if sent:
            text_content += "\nSent:\n" + "\n".join(f"  {r['time']}  {r['name']} ({r['phone']})" for r in sent) + "\n"
        if failed:
            text_content += "\nFailed:\n" + "\n".join(f"  {r['time']}  {r['name']} ({r['phone']}) - {r['error']}" for r in failed) + "\n"
        text_content += f"\nMessage sent:\n--------------------------------------------------\n{MESSAGE_TEMPLATE.strip()}\n--------------------------------------------------\n"
        if MESSAGE_ATTACHMENT_PDF:
            text_content += f"PDF attached: {os.path.basename(MESSAGE_ATTACHMENT_PDF)}\n"
        if RUN_LOG_PATH:
            text_content += f"\nRun log: {RUN_LOG_PATH}\n"
        text_content += "\nRegards,\nYour Automation Bot"

        # Keep the same record-level fail/sent lists on disk (email alone is not enough).
        save_report_copy(text_content, batch_no=batch_no)

        recipient = REPORT_RECIPIENT["email"]
        msg = MIMEText(text_content, "plain", "utf-8")
        msg["From"] = sender_email
        msg["To"] = recipient
        msg["Subject"] = subject
        server = smtplib.SMTP("smtp.gmail.com", 587, timeout=60)
        server.starttls()
        server.login(sender_email, app_password)
        server.sendmail(sender_email, [recipient], msg.as_string())
        server.quit()
        print(f"[Report] Summary email sent to {recipient}")
    except Exception as e:
        print(f"[Report] Failed to send Gmail report email: {e}")

def _timestamp_looks_like_today(ts):
    """True when a Google Messages list/bubble timestamp is for the run date (today only)."""
    t = (ts or "").strip().lower()
    if not t:
        return True
    if t in ("today", "just now") or "just now" in t:
        return True
    if re.search(r"\b\d+\s*(min|mins|minute|minutes|hr|hrs|hour|hours)\b", t):
        return True
    if re.match(r"^\d{1,2}:\d{2}(\s*[ap]m)?$", t):
        return True
    older = (
        "yesterday", "monday", "tuesday", "wednesday", "thursday", "friday", "saturday", "sunday",
        "jan", "feb", "mar", "apr", "may", "jun", "jul", "aug", "sep", "oct", "nov", "dec",
    )
    if any(m in t for m in older):
        return False
    if re.search(r"\d{1,2}/\d{1,2}", t) or re.search(r"\b20\d{2}\b", t):
        return False
    return True

def _reply_fingerprint(reply_date, contact_key, message_text):
    import hashlib
    raw = f"{reply_date}|{(contact_key or '').strip().lower()}|{(message_text or '').strip()}"
    return hashlib.sha1(raw.encode("utf-8")).hexdigest()

def _reply_already_emailed(fingerprint):
    conn = sqlite3.connect(DB_FILE, timeout=30.0)
    try:
        row = conn.execute(
            "SELECT 1 FROM emailed_replies WHERE fingerprint = ? LIMIT 1", (fingerprint,)
        ).fetchone()
        return row is not None
    finally:
        conn.close()

def _mark_reply_emailed(reply_date, contact_name, contact_key, message_text, fingerprint):
    conn = sqlite3.connect(DB_FILE, timeout=30.0)
    try:
        conn.execute(
            """
            INSERT OR IGNORE INTO emailed_replies
            (reply_date, contact_name, contact_key, message_text, fingerprint, emailed_at)
            VALUES (?, ?, ?, ?, ?, ?)
            """,
            (
                reply_date,
                contact_name or "",
                contact_key or "",
                message_text or "",
                fingerprint,
                time.strftime("%Y-%m-%d %H:%M:%S"),
            ),
        )
        conn.commit()
    finally:
        conn.close()

def _send_replies_email(replies, reply_date):
    """2026-12-17 user: Telegram, not email. College replies are an ACTION for Sandeep -> ONE Telegram line with the
    count and the phone to look at (no names / texts: status + action only). Returns True when sent."""
    # network / service senders (BZ-BSNLWZ-S, BZ-VOWIFI-S, "VM-..." ...) are not college replies
    replies = [r for r in replies if not re.match(r"^[A-Z]{2}-[A-Z0-9]{3,}(-[A-Z])?$", str(r.get("name", "")).strip())]
    if not replies:
        return True        # nothing to tell Sandeep; mark these as handled so they are not counted again
    try:
        sys.path.insert(0, "/Volumes/Seagate/Claudes/shared")
        from ntfy_gate import _telegram
        n = len(replies)
        return bool(_telegram(f"RCS: {n} new repl{'y' if n == 1 else 'ies'} on phone {SENDER_NUMBER}",
                              "ACTION: open Google Messages on that phone and answer them."))
    except Exception as e:
        print(f"[Replies] Telegram not sent: {e}")
        return False


def _send_replies_email_unused(replies, reply_date):
    """(old) Email today's RCS replies to REPORT_RECIPIENT."""
    import smtplib
    from email.mime.text import MIMEText

    if not replies:
        return False
    try:
        with open(GMAIL_APP_CONFIG, "r", encoding="utf-8-sig") as f:
            profiles = json.load(f).get("profiles") or {}
        if not profiles:
            print("[Replies] Gmail app password file has no profiles — reply email not sent")
            return False
        sender_email, app_password = next(iter(profiles.items()))
        app_password = app_password.replace(" ", "")

        lines = []
        for r in replies:
            lines.append(
                f"From: {r.get('name') or '(unknown)'}\n"
                f"Key/id: {r.get('contact_key') or ''}\n"
                f"List time: {r.get('list_time') or ''}\n"
                f"Message time: {r.get('msg_time') or ''}\n"
                f"Text:\n{(r.get('text') or '').strip()}\n"
                f"{'-' * 40}"
            )
        body = (
            f"Hello,\n\n"
            f"{len(replies)} RCS reply(ies) found for {reply_date} on sender {SENDER_NUMBER}.\n"
            f"Only replies from today's date were included.\n\n"
            + "\n\n".join(lines)
            + "\n\nRegards,\nYour Automation Bot"
        )
        subject = f"[RCS] {len(replies)} reply(ies) today ({reply_date}) — {SENDER_NUMBER}"
        recipient = REPORT_RECIPIENT["email"]
        msg = MIMEText(body, "plain", "utf-8")
        msg["From"] = sender_email
        msg["To"] = recipient
        msg["Subject"] = subject
        server = smtplib.SMTP("smtp.gmail.com", 587, timeout=60)
        server.starttls()
        server.login(sender_email, app_password)
        server.sendmail(sender_email, [recipient], msg.as_string())
        server.quit()
        print(f"[Replies] Email sent to {recipient} ({len(replies)} reply(ies))")
        try:
            ensure_log_dir()
            path = os.path.join(
                LOG_DIR, f"replies_{reply_date.replace('-', '')}_{time.strftime('%H%M%S')}.txt"
            )
            with open(path, "w", encoding="utf-8") as f:
                f.write(body)
            print(f"[Replies] Saved copy: {path}")
        except Exception as e:
            print(f"[Replies] Could not save reply copy: {e}")
        return True
    except Exception as e:
        print(f"[Replies] Failed to email replies: {e}")
        return False

def check_and_email_todays_replies(page, max_conversations=40):
    """Scan Google Messages for today's replies only; email new ones to REPORT_RECIPIENT.

    Looks at unread conversation rows whose list timestamp looks like today, opens each,
    and collects incoming (non-outgoing) bubbles that also look like today.
    """
    if SENDER_NUMBER == "9860090620":   # 2026-12-17: phone 3 is Sandeep's personal phone - never read its chats
        print("[Replies] Skipped on phone 3 (personal phone).")
        return
    reply_date = time.strftime("%Y-%m-%d")
    print(f"\n[Replies] Checking Google Messages for replies on {reply_date} only...")
    try:
        page.goto("https://messages.google.com/web/conversations")
        time.sleep(3)
        try:
            page.locator("mws-conversation-list-item").first.wait_for(timeout=15000)
        except Exception:
            print("[Replies] No conversation list visible — skipping reply check.")
            return []

        # Collect unread today-candidates from the list (JS for stable data-e2e attrs)
        candidates = page.evaluate(
            """(limit) => {
                const out = [];
                const links = Array.from(document.querySelectorAll('a[data-e2e-conversation]'));
                for (const a of links) {
                    if (out.length >= limit) break;
                    if (a.getAttribute('data-e2e-is-unread') !== 'true') continue;
                    const href = a.getAttribute('href') || '';
                    const m = /\\/web\\/conversations\\/([A-Za-z0-9_-]+)/.exec(href);
                    if (!m) continue;
                    const t = (sel) => {
                        const el = a.querySelector(sel);
                        return el ? (el.textContent || '').replace(/\\s+/g, ' ').trim() : '';
                    };
                    out.push({
                        id: m[1],
                        name: t('[data-e2e-conversation-name]'),
                        snippet: t('mws-conversation-snippet'),
                        time: t('mws-relative-timestamp'),
                    });
                }
                return out;
            }""",
            max_conversations,
        ) or []

        today_unread = [c for c in candidates if _timestamp_looks_like_today(c.get("time"))]
        skipped_old = len(candidates) - len(today_unread)
        print(
            f"[Replies] Unread threads: {len(candidates)} | today's date: {len(today_unread)}"
            + (f" | skipped older: {skipped_old}" if skipped_old else "")
        )
        if not today_unread:
            print("[Replies] No replies for today.")
            return []

        new_replies = []
        for conv in today_unread:
            conv_id = conv.get("id") or ""
            conv_name = conv.get("name") or "(unknown)"
            try:
                link = page.locator(f'a[data-e2e-conversation][href="/web/conversations/{conv_id}"]').first
                if not link.count():
                    link = page.locator(f'a[href="/web/conversations/{conv_id}"]').first
                link.click(timeout=8000)
                time.sleep(2.5)

                thread = page.evaluate(
                    """() => {
                        const header = (document.querySelector('mw-conversation-header') || {}).innerText || '';
                        const name = (header.split('\\n')[0] || '').trim();
                        const messages = [];
                        for (const w of Array.from(document.querySelectorAll('mws-message-wrapper'))) {
                            const textEl = w.querySelector('[data-e2e-text-message-content]');
                            const timeEl = w.querySelector('mws-absolute-timestamp, [data-e2e-message-status], mws-relative-timestamp');
                            const text = textEl
                                ? (textEl.innerText || textEl.textContent || '').trim()
                                : '';
                            messages.push({
                                outgoing: w.getAttribute('is-outgoing') === 'true',
                                text: text,
                                time: timeEl
                                    ? (timeEl.textContent || '').replace(/\\s+/g, ' ').trim()
                                    : '',
                            });
                        }
                        return { name, messages };
                    }"""
                ) or {"name": conv_name, "messages": []}

                display_name = (thread.get("name") or conv_name or "").strip() or conv_name
                incoming = [
                    m for m in (thread.get("messages") or [])
                    if not m.get("outgoing")
                    and (m.get("text") or "").strip()
                    and _timestamp_looks_like_today(m.get("time"))
                ]
                # Unread today thread with no per-bubble time: fall back to last incoming text
                if not incoming:
                    last_in = [
                        m for m in (thread.get("messages") or [])
                        if not m.get("outgoing") and (m.get("text") or "").strip()
                    ]
                    if last_in and _timestamp_looks_like_today(conv.get("time")):
                        incoming = [last_in[-1]]

                for m in incoming:
                    text = (m.get("text") or "").strip()
                    fp = _reply_fingerprint(reply_date, conv_id or display_name, text)
                    if _reply_already_emailed(fp):
                        continue
                    new_replies.append({
                        "name": display_name,
                        "contact_key": conv_id,
                        "list_time": conv.get("time") or "",
                        "msg_time": m.get("time") or "",
                        "text": text,
                        "fingerprint": fp,
                    })
                print(f"  [Replies] {display_name}: {len(incoming)} today incoming message(s)")
            except Exception as e:
                print(f"  [Replies] Could not open '{conv_name}': {e}")
            finally:
                try:
                    page.goto("https://messages.google.com/web/conversations")
                    time.sleep(1.5)
                except Exception:
                    pass

        if not new_replies:
            print("[Replies] No new today-replies to email (none, or already emailed).")
            return []

        if _send_replies_email(new_replies, reply_date):
            for r in new_replies:
                _mark_reply_emailed(
                    reply_date, r["name"], r["contact_key"], r["text"], r["fingerprint"]
                )
        return new_replies
    except Exception as e:
        print(f"[Replies] Reply check failed: {e}")
        return []

def send_sms():
    """Main execution loop for sending SMS via Google Messages for Web."""
    targets = get_target_candidates(CAMPAIGN_NAME, TEST_MODE)
    total_targets = len(targets)
    
    if total_targets == 0:
        print("[Status] No pending candidates left to message for this campaign!")
        speak("No pending candidates left to message.")
        print("[Status] Will still open Google Messages to check today's replies.")

    # Fetch counts for real-time progress logging
    total_db_records = 0
    already_sent_sms = 0
    if total_targets > 0:
        conn = sqlite3.connect(DB_FILE, timeout=30.0)
        cursor = conn.cursor()
        cursor.execute("""
            SELECT COUNT(*) FROM candidates
            WHERE status NOT IN ('invalid_number', 'failed_sms') AND is_landline = 0 AND is_test = ?
              AND (is_test = 1 OR ? IS NULL OR source = ?)
        """, (1 if TEST_MODE else 0, MESSAGE_CAMPAIGN_SOURCE, MESSAGE_CAMPAIGN_SOURCE))
        total_db_records = cursor.fetchone()[0]
        cursor.execute("""
            SELECT COUNT(*) FROM campaign_deliveries 
            WHERE campaign_name = ? AND channel = 'sms' AND status IN ('sent_sms', 'sent')
              AND candidate_id IN (SELECT id FROM candidates WHERE is_test = ?)
        """, (CAMPAIGN_NAME, 1 if TEST_MODE else 0))
        # Always fetch — an unread result keeps the DB read-locked for the whole run
        sent_sms_count = cursor.fetchone()[0]
        already_sent_sms = 0 if TEST_MODE else sent_sms_count
        conn.close()
        
    print(f"[Status] Found {total_targets} candidates to send SMS to.")
    speak(f"Starting SMS automation. Found {total_targets} candidates to send messages to.")
    
    with sync_playwright() as p:
        # Profile is shared with Chrome (open_messages_ui.py) — launching the older bundled
        # Chromium on it triggers Chrome's downgrade cleanup and wipes the paired session.
        print(f"[Browser] Launching Chrome with persistent session in {USER_DATA_DIR}...")
        try:
            context = p.chromium.launch_persistent_context(
                user_data_dir=USER_DATA_DIR,
                channel=BROWSER_CHANNEL,
                headless=False,
                args=[
                    "--start-maximized",
                    "--disable-blink-features=AutomationControlled"
                ],
                no_viewport=True
            )
        except Exception:
            if BROWSER_CHANNEL != "chrome":      # 2026-12-16: never open another browser on phone 2's paired Edge profile
                raise
            print("[Browser] Chrome not found, falling back to Chromium...")
            context = p.chromium.launch_persistent_context(
                user_data_dir=USER_DATA_DIR,
                headless=False,
                args=[
                    "--start-maximized",
                    "--disable-blink-features=AutomationControlled"
                ],
                no_viewport=True
            )
        
        page = context.pages[0] if context.pages else context.new_page()
        
        # 1. Login/Initialization check
        print("[Google Messages] Opening Messages for Web...")
        page.goto("https://messages.google.com/web")
        
        # Check login automatically
        print("[Google Messages] Checking login/pairing status...")
        logged_in = False
        try:
            # Check if conversation list item is visible
            page.locator("mws-conversation-list-item").first.wait_for(timeout=10000)
            logged_in = True
            print("[✓] Login/pairing detected automatically.")
        except Exception:
            print("[!] Conversation list not detected automatically yet.")

        if logged_in:
            if launcher_chose_mode():
                print("[✓] Login detected. Pausing 8 seconds, then continuing.")
                time.sleep(8)
            else:
                confirm = input("Login detected! Press Enter to proceed, or type 'c' to close script: ").strip().lower()
                if confirm == 'c':
                    print("[Exit] Closing script.")
                    context.close()
                    sys.exit(0)
        elif launcher_chose_mode():
            speak("Google Messages opened. Please scan the QR code to pair your device.")
            print("[Wait] Conversation list is not visible yet. Checking for up to 3 minutes. No keypress is required.")
            paired = False
            for attempt in range(1, 37):
                print(f"[Wait] Looking for the conversation list ({attempt}/36)...")
                try:
                    page.locator("mws-conversation-list-item").first.wait_for(timeout=5000)
                    paired = True
                    break
                except Exception:
                    pass
            if not paired:
                print("[Exit] Conversation list did not appear. Closing.")
                context.close()
                sys.exit(1)
            print("[✓] Conversation list is visible. Pausing 8 seconds, then continuing.")
            time.sleep(8)
        else:
            speak("Google Messages opened. Please scan the QR code to pair your device.")
            while True:
                print("\n=========================================================================")
                print(" ACTION REQUIRED: Please scan the QR code in the browser window with your phone.")
                print(" Once you are paired and see your conversation list on screen, ")
                print("=========================================================================")
                ans = input("Is the login successful? (y / n - retry detection / c - close script): ").strip().lower()
                if ans == 'y':
                    try:
                        page.locator("mws-conversation-list-item").first.wait_for(timeout=5000)
                        print("[✓] Confirmed conversation list is visible.")
                        break
                    except Exception:
                        print("[Warning] Conversation list still not visible on screen. Are you sure?")
                        confirm_anyway = input("Proceed anyway? (y/n): ").strip().lower()
                        if confirm_anyway == 'y':
                            break
                elif ans == 'c':
                    print("[Exit] Closing script.")
                    context.close()
                    sys.exit(0)
                else:
                    print("[Retry] Checking login status again...")
        
        print("[Google Messages] Resuming...")
        speak("Device paired successfully. Beginning message delivery.")
        time.sleep(3)  # Let it stabilize

        # Check today's replies (this calendar date only) before sending; email if any.
        check_and_email_todays_replies(page)

        if total_targets == 0:
            print("[Status] Reply check finished. No messages to send — closing.")
            if not TEST_MODE:
                context.close()
            return
        
        # 2. Main processing loop
        sent_count = 0
        failed_count = 0
        tech_in_row = 0          # 2026-12-16: technical errors in a row (phone unreachable?)
        skipped_count = 0
        short_skip = False
        
        for idx, candidate in enumerate(targets, 1):
            if HARD_STOP_AT and time.time() > HARD_STOP_AT:   # 2026-12-14: a run never runs into the next one
                print(f"\n[Hard stop] time limit reached - the rest goes to the next run.")
                break
            if not RECHECK and idx - skipped_count > TOTAL_LIMIT:
                print(f"\n[Limit Reached] Reached daily limit constraint ({TOTAL_LIMIT} messages left for today). Exiting.")
                speak(f"Reached daily limit constraint. Exiting script.")
                break
                
            # Check for long break
            if not RECHECK and idx > 1 and (idx - 1) % BATCH_SIZE == 0:
                batch_no = (idx - 1) // BATCH_SIZE
                send_report_email(run_started, batch_no=batch_no, batch_results=RUN_RESULTS[-BATCH_SIZE:])
                break_duration = int(time.time() % (LONG_BREAK_MAX - LONG_BREAK_MIN + 1)) + LONG_BREAK_MIN
                print(f"\n[Long Break] Sent {idx - 1} messages in this session. Keeping browser open...")
                print(f"[Long Break] Pausing for {break_duration // 60} minutes and {break_duration % 60} seconds before starting the next batch...")
                speak(f"Batch complete. Sent {idx - 1} messages in total. Taking a {break_duration // 60} minute break.")
                for remaining in range(break_duration, 0, -10):
                    if remaining % 60 == 0 or remaining <= 30:
                        print(f"  [Break Timer] {remaining} seconds remaining...")
                    time.sleep(min(10, remaining))
                print("[Long Break] Break complete. Resuming next batch...\n")
                speak("Break complete. Resuming next batch.")
            
            exp_mode = EXP_PLAN[idx - 1][1] if (EXP_PLAN and not RECHECK) else None
            candidate_id = candidate['id']
            name = candidate['name']
            phone = candidate['mobile_formatted']
            college = candidate['college_name'] or name
            
            # Format phone number for typing
            local_phone = phone
            if phone.startswith('91') and len(phone) == 12:
                local_phone = phone[2:]
                
            msg = build_message(college)
            
            current_sent = already_sent_sms + sent_count
            total_pending = total_targets - (idx - 1)
            cycle_pending = min(total_targets, TOTAL_LIMIT) - (idx - 1)
            cycle_sent = idx - 1
            
            if not TEST_MODE:
                wait_for_other_phone_gap(SENDER_NUMBER)
                _clock_update(SENDER_NUMBER, last_send_start=time.time())
            print(f"\n[{time.strftime('%H:%M:%S')}] [DB Total: {total_db_records} | Sent: {current_sent} | Pending: {total_pending} | Cycle Limit: {TOTAL_LIMIT} | Cycle Sent: {cycle_sent} | Cycle Pending: {cycle_pending}] Sending SMS to {name} ({local_phone})...")
            
            if exp_mode:
                print(f"  [Experiment] approach for {local_phone}: {exp_mode}")
            try:
                if exp_mode == "text_wait":           # experiment: fresh page before this chat
                    page.goto("https://messages.google.com/web/conversations")
                    page.locator("mws-conversation-list-item").first.wait_for(timeout=30000)
                    time.sleep(random.uniform(6, 9))
                # 1. Click "Start chat"
                start_chat_btn = page.get_by_role("button", name="Start chat")
                if not start_chat_btn.is_visible():
                    start_chat_btn = page.locator("text=Start chat")
                if not start_chat_btn.is_visible():
                    start_chat_btn = page.locator("a[href*='conversations/new']")
                    
                _human_pause()
                start_chat_btn.click()
                time.sleep(2)
                
                # 2. Wait for contact input field
                input_box = page.locator("input[placeholder*='Type a name']")
                if not input_box.is_visible():
                    input_box = page.locator("input[placeholder*='phone number']")
                if not input_box.is_visible():
                    input_box = page.locator("input[aria-label*='Contact search']")
                if not input_box.is_visible():
                    input_box = page.locator("input[type='text']")
                    
                # Type phone number
                input_box.fill("")
                _type_human(input_box, local_phone)
                time.sleep(2) # Wait for suggestion list to populate
                
                # In Google Messages Web, typing a new number shows a dropdown list item "Send to [number]"
                send_to_option = page.locator(f"text='Send to {local_phone}'")
                send_to_option_alt = page.locator("text='Send to'")
                # 2026-12-17: by hand (Sandeep) the chat opens; the script often clicked a GENERIC "Send to" after 2 s,
                # before the exact row for this number was there -> number as a chip in "To:", no chat. Wait up to 8 s more.
                for _sw in range(8):
                    if send_to_option.is_visible():
                        break
                    time.sleep(1)
                
                if send_to_option.is_visible():
                    _human_pause()
                    send_to_option.click()
                    print("  [✓] Selected 'Send to' suggestion option.")
                elif send_to_option_alt.is_visible():
                    _human_pause()
                    send_to_option_alt.first.click()
                    print("  [✓] Selected generic 'Send to' suggestion option.")
                else:
                    # Fallback to pressing Enter key
                    page.keyboard.press("Enter")
                    print("  [✓] Pressed Enter as fallback.")
                    
                time.sleep(3) # Wait for conversation thread to load
                # 2026-12-17: phone 1 runs kept stopping on "Could not find message input text box" 7 s after the
                # click. Give a slow phone up to 20 s more for the chat to open; if it still does not, keep one
                # screenshot + the visible page text so the cause can be read later (no extra page loads).
                # 2026-12-17 17:06: NO key presses or clicks while waiting. A recovery "Enter" here went to the previous
                # chat's smart-reply chip and sent "Thanks" to 9470940816. Only wait (up to ~23 s) for the chat.
                for _cw in range(10):
                    if page.locator("mws-message-compose div[contenteditable='true'], mws-message-compose textarea").first.is_visible():
                        break
                    time.sleep(2)
                else:
                    try:
                        page.screenshot(path=os.path.join(LOG_DIR, f"no_compose_{SENDER_NUMBER}_{time.strftime('%H%M%S')}.png"))
                        print(f"  [Debug] no compose box after 23 s; page says: "
                              f"{' '.join((page.locator('body').inner_text(timeout=3000) or '').split())[:300]!r}")
                    except Exception:
                        pass
                
                # 3. Locate text composition box
                text_box = page.locator("mws-message-compose div[contenteditable='true']")
                if not text_box.is_visible():
                    text_box = page.locator("mws-message-compose textarea")
                if not text_box.is_visible():
                    text_box = page.locator("[placeholder*='message' i]")
                if not text_box.is_visible():
                    text_box = page.locator("[aria-label*='message' i]")
                    
                if not text_box.is_visible():
                    raise Exception("Could not find message input text box")
                    
                # Google Messages labels the compose box/send button with the channel (RCS or SMS)
                compose_label = text_box.get_attribute("placeholder") or text_box.get_attribute("aria-label") or ""
                # 2026-12-17: on the slow phone (8275472153) a new chat shows "Text message" for a while before
                # Google Messages confirms RCS; 91 of 100 were wrongly skipped as "no RCS" although phone 1 had
                # reached all of them by RCS. Wait up to RCS_LABEL_WAIT s for the label to turn to RCS before deciding.
                waited_rcs = 0
                label_wait = max(RCS_LABEL_WAIT, 30) if RERUN else RCS_LABEL_WAIT   # rerun: give RCS more time
                while RCS_ONLY and "rcs" not in compose_label.lower() and waited_rcs < label_wait:
                    time.sleep(2)
                    waited_rcs += 2
                    try:
                        compose_label = (text_box.get_attribute("placeholder") or text_box.get_attribute("aria-label")
                                         or "")
                    except Exception:
                        break
                print(f"  [Info] Compose box label: '{compose_label}'" + (f" (after {waited_rcs} s)" if waited_rcs else ""))
                if RCS_ONLY and "rcs" not in compose_label.lower():
                    try:
                        text_box.fill("")
                    except Exception:
                        pass
                    raise NoRCS(compose_label or "no RCS label")
                # 2026-12-17 user (gaps of 8 min): the RCS label is read FIRST on the empty box; the message is typed
                # key by key only when the chat is RCS. A 'no RCS' number now costs ~35 s, not ~90 s of typing.
                # Type the message - 2026-12-17 user: NOT in image-only campaigns / the poster recheck (the text was typed
                # and erased again, which looked odd and is not needed: the RCS label is read from the empty box)
                if CAMPAIGN_POSTER_ONLY or RECHECK or exp_mode in ("image_only", "image_text"):
                    msg = ""
                else:
                    text_box.fill("")
                    _type_human(text_box, msg)
                    time.sleep(1.5)
                
                # Confirm the full message is in the compose box before sending
                typed_text = text_box.evaluate("el => el.value !== undefined ? el.value : el.innerText") or ""
                if not msg:
                    pass
                elif " ".join(typed_text.split()) == " ".join(msg.split()):
                    print(f"  [✓] Full message typed in compose box ({len(msg)} chars).")
                else:
                    typed_lines = typed_text.strip().splitlines()
                    print(f"  [Warning] Compose box has {len(typed_text)} chars, expected {len(msg)}. Last line typed: {typed_lines[-1] if typed_lines else ''}")
                
                
                rerun_text = rerun_image = False
                if RERUN:
                    RERUN_STATS["checked"] += 1
                    want = re.sub(r"[^A-Za-z0-9 ]+", " ", MESSAGE_TEMPLATE)
                    want = " ".join(want.split()[:6]).lower()
                    chat = page.evaluate("""() => {
                        const list = document.querySelector('mws-messages-list') || document.body;
                        const imgs = [...list.querySelectorAll('img')].filter(i => (i.naturalWidth || i.width) > 80);
                        const media = list.querySelectorAll('mws-image-part, mws-media-part, [class*="image-part"]');
                        // Tick = the status Google Messages shows on the LAST outgoing bubble / status element.
                        // RCS: "Read"/"Delivered" = double tick (received); "Sent"/"Sending"/"waiting to deliver"
                        // = single tick (on its way). We read the status text + aria-labels, not a tick glyph.
                        const stEls = [...list.querySelectorAll('mws-message-status, [class*="status"], [aria-label]')];
                        const stTxt = stEls.slice(-6).map(e => (e.getAttribute('aria-label')||'') + ' ' + (e.innerText||'')).join(' ');
                        let tick = 'none';
                        if (/\\b(read|seen|delivered)\\b/i.test(stTxt)) tick = 'double';
                        else if (/\\b(sent|sending|waiting to deliver)\\b/i.test(stTxt)) tick = 'single';
                        return {text: (list.innerText || ''), image: imgs.length + media.length > 0,
                                tick: tick, status_raw: stTxt.replace(/\\s+/g,' ').trim().slice(-140)};
                    }""")
                    print(f"  [Rerun] {name}: tick={chat.get('tick')} (status: {chat.get('status_raw','')[:70]!r})")
                    have = " ".join(re.sub(r"[^A-Za-z0-9 ]+", " ", chat.get("text", "")).split()).lower()
                    failed = bool(re.search(r"not sent|failed to send|click to try again|couldn.t send", chat.get("text", ""), re.I))
                    # 2026-12-17 user: the ticks are the real signal. A SINGLE tick ("sent" / "waiting to deliver")
                    # = already on its way, RCS will deliver it when the offline phone is back -> do NOT resend. Only a
                    # message that is MISSING from the chat or shows a failure is resent. A DOUBLE tick = received.
                    tick = chat.get("tick", "none")   # 'double' | 'single' | 'none'
                    text_present = (want in have) and not failed
                    image_present = bool(chat.get("image")) and not failed
                    if tick in ("single", "double") and not failed:
                        # it left our phone; leave it for RCS to deliver, whatever the phone's online state
                        RERUN_STATS["complete"] += 1
                        RERUN_STATS[f"tick_{tick}"] = RERUN_STATS.get(f"tick_{tick}", 0) + 1
                        print(f"  [Rerun] {name}: {tick} tick (already sent{' and received' if tick=='double' else ', waiting for the phone'}) - left as it is")
                        time.sleep(random.randint(8, 14))
                        continue
                    rerun_text = (not CAMPAIGN_POSTER_ONLY) and not text_present
                    rerun_image = bool(MESSAGE_ATTACHMENT_PDF) and not image_present
                    if not rerun_text and not rerun_image:
                        RERUN_STATS["complete"] += 1
                        print(f"  [Rerun] {name}: message and image both in the chat - left as it is")
                        time.sleep(random.randint(8, 14))
                        continue
                    print(f"  [Rerun] {name}: no tick; missing {' and '.join(x for x, y in (('message', rerun_text), ('image', rerun_image)) if y)} - sending again")
                    if rerun_text:
                        msg = build_message(college)
                        text_box.fill("")
                        _type_human(text_box, msg)
                        time.sleep(1.5)
                elif RECHECK:
                    RECHECK_STATS["checked"] += 1
                    state = page.evaluate("""() => {
                        const list = document.querySelector('mws-messages-list') || document.body;
                        const imgs = [...list.querySelectorAll('img')].filter(i => (i.naturalWidth || i.width) > 80);
                        const media = list.querySelectorAll('mws-image-part, mws-media-part, [class*="image-part"], [class*="media"]');
                        const txt = (list.innerText || '');
                        return {image: imgs.length + media.length > 0,
                                failed: /not sent|failed to send|click to try again|couldn.t send/i.test(txt)};
                    }""")
                    if state.get("image") or state.get("failed"):
                        RECHECK_STATS["has_image" if state.get("image") else "failed_chat"] += 1
                        print(f"  [Recheck] {name}: chat has {'an image' if state.get('image') else 'a failure'} - left as it is")
                        try:
                            text_box.fill("")
                        except Exception:
                            pass
                        time.sleep(random.randint(8, 14))   # human pace between chats
                        continue
                    print(f"  [Recheck] {name}: text but NO image in the chat - sending the poster again")
                def _click_send(clear_overlay=False):
                    _human_pause()   # 2026-12-17 user: more human
                    # 4. Click Send Button
                    # Clear any leftover attach/emoji overlay that blocks the send button
                    # 2026-12-14: Escape only after the poster step (without an overlay it closes the chat)
                    try:
                        if clear_overlay:   # menu backdrop only: Escape would close the chat (2026-12-14)
                            bd = page.locator(".cdk-overlay-backdrop:visible")
                            if bd.count():
                                bd.first.click(timeout=1500, force=True)
                        time.sleep(0.2)
                    except Exception:
                        pass
                    send_clicked = False
                    if RCS_ONLY:
                        # 2026-12-17 user: "the message goes only as RCS; if it cannot go as RCS it should not go - I don't
                        # want to use the SMS quota". Click ONLY a visible Send button whose label says RCS (e.g. "Send RCS
                        # message", "Send end-to-end encrypted RCS message"). No SMS / MMS button, no "last button", no
                        # Enter key. No RCS Send button -> nothing is sent (NoRCS; for the poster step: not attached/sent).
                        for _try in range(6):                     # the label can switch to RCS a moment later
                            btns = page.locator("mws-message-compose button:visible, button[data-e2e-send-text-button]:visible")
                            for i in range(btns.count()):
                                b = btns.nth(i)
                                lab = (b.get_attribute("aria-label") or "").strip()
                                if re.search(r"\bRCS\b", lab, re.I) and re.search(r"\bsend\b", lab, re.I):
                                    b.click(timeout=5000)
                                    print(f"  [✓] Sent as RCS (button: '{lab}')")
                                    return True
                            time.sleep(2)
                        labels = []
                        try:
                            bb = page.locator("mws-message-compose button:visible")
                            labels = [(bb.nth(i).get_attribute("aria-label") or "") for i in range(bb.count())]
                        except Exception:
                            pass
                        if any(re.search(r"\b(sms|mms|text message)\b", l, re.I) for l in labels):
                            raise NoRCS("send button is SMS / MMS, not RCS - not sent")
                        raise NoRCS("no RCS send button - not sent")
                    send_selectors = [
                        "button[data-e2e-send-text-button]",
                        "button[aria-label*='Send end-to-end encrypted RCS' i]",
                        "button[aria-label*='send' i]",
                        "button[aria-label*='sms' i]",
                        "button[aria-label*='mms' i]",
                        "button[aria-label*='rcs' i]",
                        "button[data-e2e*='send' i]",
                        "mws-message-compose button:has(mat-icon:has-text('send'))",
                        "mws-message-compose button:has(mat-icon:has-text('Send'))",
                        "mws-message-compose button.send-button",
                    ]
                
                    for selector in send_selectors:
                        try:
                            btn = page.locator(selector).first
                            if btn.is_visible():
                                btn_label = btn.get_attribute("aria-label") or ""
                                btn.click(timeout=5000)
                                print(f"  [✓] SMS sent successfully via button click! (button: '{btn_label}')")
                                send_clicked = True
                                break
                        except Exception:
                            continue
                        
                    if not send_clicked:
                        try:
                            compose_area = page.locator("mws-message-compose")
                            if compose_area.is_visible():
                                buttons = compose_area.locator("button")
                                btn_count = buttons.count()
                                if btn_count > 0:
                                    last_btn = buttons.nth(btn_count - 1)
                                    btn_label = last_btn.get_attribute("aria-label") or ""
                                    last_btn.click()
                                    print(f"  [✓] SMS sent via last button (5th icon) in compose area! (button: '{btn_label}')")
                                    send_clicked = True
                        except Exception as e:
                            print(f"  [Info] Failed relative button fallback: {e}")
                        
                    if not send_clicked:
                        # Fallback to pressing Enter key
                        text_box.focus()
                        page.keyboard.press("Enter")
                        print("  [✓] SMS sent via Enter key fallback!")

                    return send_clicked
                POSTER_ONLY = (RECHECK and not rerun_text) or CAMPAIGN_POSTER_ONLY or (TEST_MODE and os.environ.get("RCS_POSTER_ONLY") == "1") \
                              or exp_mode in ("image_only", "image_text", "caption")   # image only (caption: text stays typed)
                if exp_mode == "caption":
                    print("  [Experiment] caption: text stays in the box, sent together with the image")
                elif POSTER_ONLY:
                    text_box.fill("")
                    print("  [Info] Poster-only campaign: text not sent")
                else:
                    _click_send()
                    if RERUN:
                        RERUN_STATS["text_sent"] += 1
                # Click alone is not delivery proof — check the UI for failure states.
                fail_reason = None if POSTER_ONLY else detect_send_failure(page, expected_msg=msg, settle_sec=4)
                if fail_reason:
                    raise Exception(fail_reason)
                if TEXT_DELIVERED_WAIT and not POSTER_ONLY and not exp_mode:   # step 3: does the text reach the phone?
                    text_status, raw = wait_text_delivered(page)
                    TEXT_STATUS_STATS[text_status] += 1
                    print(f"  [Text status] {text_status} (status shown: {raw.strip()[:60]!r})")
                    append_run_log(f"[Text status] {local_phone} {text_status}")
                    if TEXT_DELIVERED_GATE and text_status != "delivered":
                        raise NoRCS(f"text not delivered after {TEXT_DELIVERED_WAIT} s")

                # 2026-12-14 user: the poster goes as the NEXT message, after the text
                attached = False
                if MESSAGE_ATTACHMENT_PDF and not (RERUN and not rerun_image) and exp_mode != "text_only":   # rerun: image only when missing
                    if exp_mode == "text_wait":
                        print("  [Experiment] waiting 60 s between the text and the image")
                        time.sleep(60)
                    time.sleep(4)
                    # after the first message of a new chat Google Messages re-renders the conversation:
                    # wait until the compose box is back, then focus it (2026-12-14)
                    for _w in range(20):
                        try:
                            cb = page.locator("mws-message-compose div[contenteditable='true'], mws-message-compose textarea").first
                            if cb.is_visible() and page.locator("mws-message-compose button").count() > 0:
                                cb.click(timeout=3000)
                                break
                        except Exception:
                            pass
                        time.sleep(1)
                    time.sleep(1.5)
                    if TEST_MODE:   # 2026-12-14 debug evidence for the poster step
                        try:
                            page.screenshot(path=os.path.join(LOG_DIR, "poster_step.png"))
                            info = page.evaluate("""() => ({url: location.href,
                                compose: [...document.querySelectorAll('*')].map(e => e.tagName.toLowerCase()).filter(n => n.includes('compose')).slice(0, 8),
                                buttons: [...document.querySelectorAll('button')].filter(b => b.getClientRects().length)
                                          .map(b => b.getAttribute('aria-label') || (b.innerText || '').trim()).filter(Boolean).slice(-25),
                                files: document.querySelectorAll('input[type=file]').length})""")
                            print(f"  [Debug] poster step: {info}")
                        except Exception as e:
                            print(f"  [Debug] poster dump failed: {e}")
                    # 3b. Attach file (poster/PDF/image) if configured
                    if MESSAGE_ATTACHMENT_PDF and os.path.exists(MESSAGE_ATTACHMENT_PDF):
                        try:
                            attached = False
                            attach_name = os.path.basename(MESSAGE_ATTACHMENT_PDF)

                            def _try_set_file_inputs(scope_label="page"):
                                inputs = page.locator("input[type='file']")
                                try:
                                    count = inputs.count()
                                except Exception:
                                    count = 0
                                for i in range(count):
                                    try:
                                        inputs.nth(i).set_input_files(MESSAGE_ATTACHMENT_PDF)
                                        time.sleep(3)
                                        print(f"  [✓] Attached via {scope_label} file input {i}: {attach_name}")
                                        return True
                                    except Exception as e:
                                        print(f"  [Info] file input {i} ({scope_label}) rejected: {e}")
                                return False

                            def _dismiss_attach_overlay():
                                # "Select attachments" opens a menu/backdrop that blocks Send
                                # 2026-12-14 Mac: no Escape (with the poster staged it closes the chat); backdrop click only
                                try:
                                    page.locator(".cdk-overlay-backdrop:visible").first.click(timeout=800, force=True)
                                except Exception:
                                    pass

                            # 1) Hidden file input already in DOM
                            attached = _try_set_file_inputs("pre-click")

                            # 2) Open "Select attachments" menu, then upload
                            if not attached:
                                # 2026-12-14: two picker-button sets exist (one hidden): take the VISIBLE one
                                attach_btn = page.locator("button[aria-label*='Select attachments' i]:visible").first
                                try:
                                    if attach_btn.count() == 0 or not attach_btn.is_visible():
                                        raise Exception("Select attachments button not visible")

                                    # Click may open a menu OR a native file chooser
                                    try:
                                        with page.expect_file_chooser(timeout=2500) as fc_info:
                                            attach_btn.click(timeout=5000)
                                        fc_info.value.set_files(MESSAGE_ATTACHMENT_PDF)
                                        time.sleep(3)
                                        print(f"  [✓] Attached via Select attachments file chooser: {attach_name}")
                                        attached = True
                                    except Exception:
                                        # Menu path: click opened overlay, look for upload item / new file input
                                        time.sleep(0.8)
                                        if _try_set_file_inputs("after-attach-click"):
                                            attached = True
                                        else:
                                            menu_item_selectors = [
                                                "[role='menuitem']:has-text('file')",
                                                "[role='menuitem']:has-text('File')",
                                                "[role='menuitem']:has-text('Upload')",
                                                "[role='menuitem']:has-text('Computer')",
                                                "[role='menuitem']:has-text('Device')",
                                                "[role='menuitem']:has-text('Photo')",
                                                "[role='menuitem']:has-text('Image')",
                                                "[role='menuitem']:has-text('Gallery')",
                                                "[role='menuitem']:has-text('Attach')",
                                                ".cdk-overlay-container button:has-text('file')",
                                                ".cdk-overlay-container button:has-text('Upload')",
                                                ".cdk-overlay-container [role='option']",
                                                ".cdk-overlay-container button",
                                                ".cdk-overlay-pane button",
                                                ".cdk-overlay-pane [role='menuitem']",
                                            ]
                                            # Log menu contents for debugging
                                            try:
                                                overlay_text = page.locator(".cdk-overlay-container").inner_text(timeout=1000)
                                                print(f"  [Info] Attach menu text: {overlay_text[:300]!r}")
                                            except Exception:
                                                print("  [Info] No attach menu text readable.")

                                            for sel in menu_item_selectors:
                                                if attached:
                                                    break
                                                items = page.locator(sel)
                                                try:
                                                    n = items.count()
                                                except Exception:
                                                    n = 0
                                                for i in range(n):
                                                    item = items.nth(i)
                                                    try:
                                                        label = (item.inner_text(timeout=500) or "").strip()
                                                    except Exception:
                                                        label = ""
                                                    try:
                                                        with page.expect_file_chooser(timeout=2500) as fc_info:
                                                            item.click(timeout=3000)
                                                        fc_info.value.set_files(MESSAGE_ATTACHMENT_PDF)
                                                        time.sleep(3)
                                                        print(f"  [✓] Attached via menu '{label or sel}': {attach_name}")
                                                        attached = True
                                                        break
                                                    except Exception:
                                                        if _try_set_file_inputs(f"menu-{label or i}"):
                                                            attached = True
                                                            break
                                                        continue
                                except Exception as e:
                                    print(f"  [Info] Select attachments flow error: {e}")

                            if not attached:
                                _dismiss_attach_overlay()
                                try:
                                    compose_area = page.locator("mws-message-compose")
                                    labels = []
                                    for btn_i in range(compose_area.locator("button").count()):
                                        b = compose_area.locator("button").nth(btn_i)
                                        labels.append((b.get_attribute("aria-label") or f"btn{btn_i}").strip())
                                    print(f"  [Warning] Could not attach poster. Compose buttons: {labels}")
                                except Exception:
                                    print("  [Warning] Could not attach poster.")
                            else:
                                # Give Messages a moment to show the staged image preview
                                time.sleep(2)
                                _dismiss_attach_overlay()
                        except Exception as attach_err:
                            print(f"  [Warning] Attachment failed: {attach_err}. Sending without attachment.")
                            try:
                                page.keyboard.press("Escape")
                            except Exception:
                                pass
                    elif MESSAGE_ATTACHMENT_PDF and not os.path.exists(MESSAGE_ATTACHMENT_PDF):
                        print(f"  [Warning] Attachment file not found at: {MESSAGE_ATTACHMENT_PDF}")

                    if attached:
                        _click_send(clear_overlay=True)
                        poster_state = wait_poster_delivered(page, POSTER_CONFIRM_WAIT)
                        POSTER_STATS[poster_state] += 1
                        if poster_state == "confirmed":
                            print("  [✓] Poster sent as a separate message (confirmed in the chat).")
                        else:
                            print(f"  [Warning] Poster {poster_state.replace('_', ' ')} after "
                                  f"{POSTER_CONFIRM_WAIT} s - it is sent again in the end-of-run recheck.")
                            if not RECHECK:
                                POSTER_UNCONFIRMED.append(candidate_id)
                        if RECHECK:
                            RECHECK_STATS["poster_sent"] += 1
                    else:
                        print("  [Warning] Poster not attached - only the text was sent.")
                        if RECHECK:
                            RECHECK_STATS["poster_failed"] += 1
                        if exp_mode == "caption":            # image did not attach: still send the typed text
                            _click_send()
                if exp_mode == "image_text":                 # experiment: the text AFTER the image
                    time.sleep(random.uniform(4, 7))
                    msg = build_message(college)
                    text_box.fill("")
                    _type_human(text_box, msg)
                    time.sleep(1.5)
                    _click_send()
                    fail_reason = detect_send_failure(page, expected_msg=msg, settle_sec=4)
                    if fail_reason:
                        raise Exception(fail_reason)
                if exp_mode:
                    EXP_LOG.append((time.strftime("%H:%M"), local_phone, college[:45], exp_mode,
                                    "image " + (poster_state.replace("_", " ") if attached else "not attached")
                                    if exp_mode != "text_only" else "text sent"))
                if RERUN:
                    if attached:
                        RERUN_STATS["poster_sent"] += 1
                    # it went through now: mark it sent and take it off the block list (it was "no RCS" wrongly)
                    conn_r = sqlite3.connect(DB_FILE, timeout=30.0)
                    was = conn_r.execute("SELECT status FROM campaign_deliveries WHERE candidate_id = ? AND campaign_name = ? "
                                         "AND sender_number = ? ORDER BY sent_time DESC LIMIT 1",
                                         (candidate_id, CAMPAIGN_NAME, SENDER_NUMBER)).fetchone()
                    conn_r.execute("DELETE FROM failed_numbers WHERE phone = TRIM(?)", (phone,))
                    conn_r.commit(); conn_r.close()
                    if was and was[0] != "sent_sms":
                        update_campaign_delivery(candidate_id, CAMPAIGN_NAME, SENDER_NUMBER, 'sent_sms')
                        RERUN_STATS["now_delivered"] += 1
                if RECHECK:
                    time.sleep(random.randint(RANDOM_DELAY_MIN, RANDOM_DELAY_MAX))   # same gap as normal sends
                    continue                              # already recorded as sent in the main run
                RECHECK_IDS.append(candidate_id)
                update_campaign_delivery(candidate_id, CAMPAIGN_NAME, SENDER_NUMBER, 'sent_sms')
                tech_in_row = 0
                sent_count += 1
                record_result(college, local_phone, "sent")

            except NoRCS as e:
                if RERUN:
                    RERUN_STATS["still_no_rcs"] += 1
                    print(f"  [Rerun] {name}: still '{e}' after the longer wait - left as it is (RCS only)")
                    time.sleep(random.randint(8, 14))
                    continue
                if RECHECK:                               # sent in the main run: never downgrade it here
                    print(f"  [Recheck] {name}: chat shows '{e}' now - left as it is")
                    continue
                print(f"  [{time.strftime('%H:%M:%S')}] [Skip] {name}: no RCS ('{e}') - not sent (RCS only)")
                record_result(college, local_phone, "no_rcs", f"no RCS: {e}")
                update_campaign_delivery(candidate_id, CAMPAIGN_NAME, SENDER_NUMBER, 'no_rcs', f"no RCS: {e}")
                remember_failed_number(candidate_id, CAMPAIGN_NAME, f"no RCS: {e}")
                skipped_count += 1
                short_skip = True
            except Exception as e:
                err_msg = str(e)
                if RECHECK and not re.search(r"has been closed|Target closed|Browser closed|Connection closed", err_msg, re.I):
                    print(f"  [Recheck] {name}: could not check the chat ({err_msg.splitlines()[0][:80]}) - left as it is")
                    continue
                if re.search(r"has been closed|Target closed|Browser closed|Connection closed", err_msg, re.I):
                    # 2026-12-14: Chrome was closed / restarted - NOT the number's fault: stop the run, mark nothing
                    print(f"  [{time.strftime('%H:%M:%S')}] [Stop] The browser was closed - run stopped; {name} stays pending.")
                    speak("The browser was closed. RCS run stopped.")
                    break
                print(f"  [{time.strftime('%H:%M:%S')}] [Error] Failed to send to {name}: {err_msg}")
                record_result(college, local_phone, "failed", err_msg.splitlines()[0] if err_msg else "")
                if TECHNICAL_RE.search(err_msg):
                    # not the number's fault: keep it retryable, do not block it for every campaign
                    update_campaign_delivery(candidate_id, CAMPAIGN_NAME, SENDER_NUMBER, 'failed_technical', err_msg)
                    tech_in_row += 1
                    banner = ""
                    try:
                        banner = page.inner_text("body", timeout=5000)[:4000]
                    except Exception:
                        pass
                    offline = bool(PHONE_OFFLINE_RE.search(banner))
                    if offline or tech_in_row >= TECH_STOP_AFTER:
                        why = ("Google Messages says the phone is not reachable" if offline
                               else f"{tech_in_row} technical errors in a row")
                        print(f"  [{time.strftime('%H:%M:%S')}] [Stop] {why} - is the phone {SENDER_NUMBER} awake, "
                              f"online and on the charger? Run stopped; the remaining colleges stay pending.")
                        append_run_log(f"[Stop] {why} (phone {SENDER_NUMBER} not reachable?)")
                        try:
                            page.screenshot(path=os.path.join(LOG_DIR, f"phone_unreachable_{SENDER_NUMBER}_{time.strftime('%Y%m%d_%H%M%S')}.png"))
                        except Exception:
                            pass
                        speak("The phone does not seem to be reachable. RCS run stopped.")
                        failed_count += 1
                        break
                else:
                    tech_in_row = 0
                    update_campaign_delivery(candidate_id, CAMPAIGN_NAME, SENDER_NUMBER, 'failed_sms', err_msg)
                    remember_failed_number(candidate_id, CAMPAIGN_NAME, err_msg)
                failed_count += 1
                
            # Inter-message delay
            if idx < total_targets:
                sleep_time = random.randint(RANDOM_DELAY_MIN, RANDOM_DELAY_MAX)   # 2026-12-16: real random gap
                if short_skip:
                    sleep_time = 8 + int(time.time() % 8)       # nothing sent: page-load pace only
                short_skip = False
                print(f"  [{time.strftime('%H:%M:%S')}] [Sleep] Waiting {sleep_time} seconds before next contact...")
                if not TEST_MODE:
                    _clock_update(SENDER_NUMBER, next_send_at=time.time() + sleep_time)
                time.sleep(sleep_time)
                
        print(f"\n[Run Complete] SMS Sent: {sent_count} | Failed: {failed_count} | Skipped (no RCS): {skipped_count}")
        append_run_log("-" * 60)
        append_run_log(f"Run complete. Sent: {sent_count} | Failed: {failed_count}")
        if RUN_LOG_PATH:
            print(f"[Log] Full run log: {RUN_LOG_PATH}")
        speak(f"Run complete. Sent a total of {sent_count} messages successfully.")

        # Re-check today's replies after the send cycle (new replies during the run).
        check_and_email_todays_replies(page)

        if TEST_MODE:
            # Keep Chrome / Google Messages open so the test thread can be inspected.
            # Exiting the Playwright block would tear the browser down, so wait here.
            print("[Test] Leaving Google Messages browser open.")
            print("[Test] Close the browser window or press Ctrl+C in this terminal when finished.")
            try:
                page.wait_for_timeout(43200000)  # 12 hours, same as open_messages_ui.py
            except (KeyboardInterrupt, Exception):
                pass
        else:
            context.close()

if __name__ == "__main__":
    print("=== PlacementHub Mumbai Colleges Google Messages RCS Automation ===")
    init_db()
    
    if MESSAGE_PLACEHOLDER in MESSAGE_TEMPLATE:
        print("\n[Blocked] MESSAGE_TEMPLATE still contains the placeholder text.")
        print("          Update MESSAGE_TEMPLATE in rcs_sender_mumbai_colleges.py with the campaign message first.")
        sys.exit(1)
    
    # Mode selection — Test (own number) or Live (college contacts)
    TEST_MODE = select_run_mode()
    
    # Campaign — fixed to the one tied to MESSAGE_TEMPLATE
    CAMPAIGN_NAME = ensure_message_campaign()
    
    # Message preview
    print(f"\n[Message Preview]")
    print("--------------------------------------------------")
    for line in MESSAGE_TEMPLATE.split("\n"):
        print(f"  {line}")
    print("--------------------------------------------------")
    if MESSAGE_ATTACHMENT_PDF:
        pdf_exists = os.path.exists(MESSAGE_ATTACHMENT_PDF)
        pdf_status = "FOUND" if pdf_exists else "NOT FOUND - will be skipped"
        print(f"[Attachment] PDF: {os.path.basename(MESSAGE_ATTACHMENT_PDF)} [{pdf_status}]")
    else:
        print("[Attachment] None")
    
    # Sender selection — options loaded from sms_config.json
    senders = CONFIG["senders"]
    print("\nSelect the mobile number to use for sending RCS messages:")
    for i, s in enumerate(senders, 1):
        default_tag = " [Default]" if i == 1 else ""
        print(f"  {i}. {s['label']}{default_tag}  (Daily Limit: {s['daily_limit']}, Profile: {s['profile_folder']})")
    
    if "--sender" in sys.argv:                       # 2026-12-16: --sender 2 = phone 8275472153 (Edge)
        choice = sys.argv[sys.argv.index("--sender") + 1]
        print(f"[✓] Using sender {choice} (--sender).")
    elif launcher_chose_mode():
        choice = "1"
        print("[✓] Using default sender 1.")
    else:
        try:
            choice = input(f"Enter choice (1-{len(senders)}, default 1): ").strip()
        except KeyboardInterrupt:
            print("\nExiting.")
            sys.exit(0)
    
    try:
        sender_idx = int(choice) - 1
        if sender_idx < 0 or sender_idx >= len(senders):
            sender_idx = 0
    except ValueError:
        sender_idx = 0
    
    selected_sender = senders[sender_idx]
    SENDER_NUMBER = selected_sender["number"]
    daily_limit   = selected_sender["daily_limit"]
    profile_folder = os.path.expanduser(selected_sender["profile_folder"])
        
    USER_DATA_DIR = os.path.join(os.getcwd(), profile_folder)
    BROWSER_CHANNEL = selected_sender.get("channel", "chrome")
    RCS_LABEL_WAIT = int(selected_sender.get("rcs_label_wait", RCS_LABEL_WAIT))   # 2026-12-17: slow phone waits longer
    POSTER_CONFIRM_WAIT = int(selected_sender.get("poster_confirm_wait", POSTER_CONFIRM_WAIT))
    if selected_sender.get("delay"):                 # 2026-12-16: per-phone pace (phone 2 is slow)
        RANDOM_DELAY_MIN = selected_sender["delay"]["min_seconds"]
        RANDOM_DELAY_MAX = selected_sender["delay"]["max_seconds"]
    print(f"[Status] Pace             : {RANDOM_DELAY_MIN}-{RANDOM_DELAY_MAX} s between messages")
    print(f"[Status] Browser          : {BROWSER_CHANNEL} ({profile_folder})")
    
    sent_today = get_sent_today_count(SENDER_NUMBER)
    print(f"\n[Status] Mode             : {'TEST' if TEST_MODE else 'LIVE'}")
    print(f"[Status] Selected sender  : {SENDER_NUMBER}")
    print(f"[Status] Campaign         : {CAMPAIGN_NAME}")
    print(f"[Status] Daily limit      : {daily_limit} messages")
    print(f"[Status] Already sent today: {sent_today} messages")
    
    remaining_limit = daily_limit - sent_today
    if "--recheck-only" in sys.argv or RERUN:    # 2026-12-17: checks today's last 10 numbers, not new sends
        remaining_limit = max(remaining_limit, RERUN_LAST)
    if remaining_limit <= 0:
        print(f"\n[Limit Reached] Daily limit of {daily_limit} messages for {SENDER_NUMBER} has already been reached today.")
        speak(f"Daily limit for {SENDER_NUMBER} reached. Exiting.")
        sys.exit(0)
        
    TOTAL_LIMIT = remaining_limit
    # 2026-12-14 user: 400 a day in 4 separate runs of 100 -> --limit N caps one run (the daily limit still applies)
    if "--limit" in sys.argv:
        try:
            TOTAL_LIMIT = min(TOTAL_LIMIT, int(sys.argv[sys.argv.index("--limit") + 1]))
        except (ValueError, IndexError):
            pass
    if not TEST_MODE and not RERUN and "--recheck-only" not in sys.argv and not CONTROL_PHONE.endswith(SENDER_NUMBER):
        TOTAL_LIMIT += 1          # the control copy to 9860090620 does not take a college's place in the batch
    print(f"[Status] Can send up to {TOTAL_LIMIT} messages in this run.")
    
    print("\nStarting SMS delivery...")
    run_started = time.strftime("%Y-%m-%d %H:%M:%S")
    init_run_log(run_started)
    interrupted = False
    try:
        if RERUN:
            RECHECK = True
            print(f"\n[Rerun] Last {RERUN_LAST} numbers attempted today by {SENDER_NUMBER} for {CAMPAIGN_NAME}...")
            send_sms()
            print(f"[Rerun] done: {RERUN_STATS}")
            append_run_log(f"[Rerun] {RERUN_STATS}")
        elif "--recheck-only" in sys.argv:
            RECHECK = True
            print(f"\n[Recheck] Checking the chats of today's last {RECHECK_LAST} numbers (no new sends)...")
            send_sms()
            print(f"[Recheck] done: {RECHECK_STATS}")
            append_run_log(f"[Recheck] {RECHECK_STATS}")
        else:
            send_sms()
        if EXP_PLAN:                                 # experiment: list per approach + one Telegram action for Sandeep
            lines = [f"{t}  {ph}  {m:<10}  {r}  {c}" for t, ph, c, m, r in EXP_LOG]
            print("\n[Experiment] results:\n" + "\n".join(lines))
            for l in lines:
                append_run_log(f"[Experiment] {l}")
            try:
                sys.path.insert(0, "/Volumes/Seagate/Claudes/shared")
                from ntfy_gate import _telegram
                names = {"text_image": "text then image (current way)", "image_text": "image first, then text",
                         "caption": "text and image as one message", "text_wait": "page reloaded, 60 seconds between text and image",
                         "text_only": "text alone", "image_only": "image alone, sent later"}
                by = {}
                for t, ph, c, m, r in EXP_LOG:
                    by.setdefault(names[m], []).append(ph)
                body = "\n".join(f"{k}: {', '.join(v)}" for k, v in by.items())
                _telegram(f"RCS phone {SENDER_NUMBER} test: {len(EXP_LOG)} sends done",
                          "ACTION: on phone 1 open these chats and tell me which ones show the text and the image.\n" + body)
            except Exception as e:
                print(f"[Experiment] Telegram not sent: {e}")
        if "--recheck-only" not in sys.argv and not RERUN and not TEST_MODE and not EXP_PLAN and RECHECK_IDS and not (HARD_STOP_AT and time.time() > HARD_STOP_AT):
            print(f"\n[Recheck] Checking the chats of the last {min(RECHECK_LAST, len(RECHECK_IDS))} numbers of this run...")
            RECHECK = True
            send_sms()
            print(f"[Recheck] done: {RECHECK_STATS}")
            append_run_log(f"[Recheck] {RECHECK_STATS}")
        print(f"[Poster] {POSTER_STATS}")
        append_run_log(f"[Poster] {POSTER_STATS}")
        print(f"[Text status] {TEXT_STATUS_STATS}")
        append_run_log(f"[Text status] {TEXT_STATUS_STATS}")
    except KeyboardInterrupt:
        interrupted = True
        append_run_log("[Terminated] Script interrupted by user.")
        print("\n[Terminated] Script interrupted by user. Progress saved in SQLite.")
    finally:
        if RUN_RESULTS:
            send_report_email(run_started, interrupted)
        if RUN_LOG_PATH:
            print(f"[Log] Record-level log kept at: {RUN_LOG_PATH}")
    print("==================================================")
