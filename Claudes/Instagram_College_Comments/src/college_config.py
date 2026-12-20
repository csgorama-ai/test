# college_config.py
import os
import sys
import json
import logging
from datetime import datetime
from pathlib import Path

# Path to LLM keys
_claudes = next((p for p in Path(__file__).resolve().parents if p.name == "Claudes"), None)
if _claudes is None:
    raise ImportError("Claudes root not found (expected a parent folder named Claudes containing nvidia_keys)")
sys.path.insert(0, str(_claudes))
sys.path.insert(0, str(_claudes / 'scripts'))

_ai_keys_used = set()
_ai_key_stats = {}   # key_id -> {'success': int, 'fail': int}

IS_MAC = sys.platform == "darwin"

# Browser / Instagram account of this run — "brave" (college_suite.py) or "edge" (college_suite_edge.py sets it)
BROWSER_KEY  = os.environ.get("COLLEGE_BROWSER", "brave").lower()

SCRIPT_DIR   = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
LOG_DIR      = os.path.join(SCRIPT_DIR, "logs_and_reports")
DATA_DIR     = os.path.join(SCRIPT_DIR, "data")
os.makedirs(LOG_DIR, exist_ok=True)
os.makedirs(DATA_DIR, exist_ok=True)
_log_prefix  = (os.environ.get("COLLEGE_LOG_PREFIX") or "").strip() or (
    "college_comments" if BROWSER_KEY == "brave" else f"college_comments_{BROWSER_KEY}"
)
SUITE_LOG    = os.path.join(LOG_DIR, f"{_log_prefix}_{datetime.now().strftime('%Y%m%d_%H%M%S')}.log")
HEYROUTE_KEY_PATH = os.path.join(str(_claudes), "nvidia_keys", "heyroute.json")

_TOTAL_TASKS_TO_RUN = 0
_COMPLETED_TASKS = 0

def set_total_progress(total):
    global _TOTAL_TASKS_TO_RUN, _COMPLETED_TASKS
    _TOTAL_TASKS_TO_RUN = total
    _COMPLETED_TASKS = 0

def log_current_progress(label=""):
    global _COMPLETED_TASKS, _TOTAL_TASKS_TO_RUN
    if _TOTAL_TASKS_TO_RUN > 0:
        percentage = min(100, int((_COMPLETED_TASKS / _TOTAL_TASKS_TO_RUN) * 100))
        label_part = f" [{label}]" if label else ""
        msg = f" 📊  PROGRESS{label_part}: {_COMPLETED_TASKS}/{_TOTAL_TASKS_TO_RUN} colleges completed ({percentage}% complete) "
        banner = "." * 70
        logger.info("")
        logger.info(banner)
        logger.info(msg.center(70, "─"))
        logger.info(banner)
        logger.info("")

def increment_progress(amount=1):
    global _COMPLETED_TASKS, _TOTAL_TASKS_TO_RUN
    _COMPLETED_TASKS += amount
    log_current_progress()

# ==================== BROWSER ====================
# Brave (not Chrome/Firefox) so this suite can run in parallel with the other automations.
# A second Instagram account runs in Microsoft Edge (college_suite_edge.py) with its own profile, port and
# run settings file. Both share data/college_comments.db, so a college commented on by one account is skipped by the other.
# Chromium refuses remote debugging on the default profile, so each browser runs with its own profile here;
# log in to Instagram once in that window and the session is kept for later runs.
BROWSERS = {
    "brave": {
        "name": "Brave",
        "process": "brave.exe",
        "exe_candidates": [
            r"C:\Program Files\BraveSoftware\Brave-Browser\Application\brave.exe",
            r"C:\Program Files (x86)\BraveSoftware\Brave-Browser\Application\brave.exe",
            os.path.join(os.environ.get("LOCALAPPDATA", ""), r"BraveSoftware\Brave-Browser\Application\brave.exe"),
        ],
        "debug_port": 9226,   # 9222-9224 are used by the Chrome automations
        "profile_dir": os.path.join(SCRIPT_DIR, "brave_profile"),
        "run_settings": "run_settings.json",
        "ig_username": "jain35",
    },
    # Parallel suite lane 1 — Avast only (Brave reserved for Protocol lane 9)
    "avast": {
        "name": "Avast",
        "process": "AvastBrowser.exe",
        "exe_candidates": [
            r"C:\Program Files\AVAST Software\Browser\Application\AvastBrowser.exe",
            r"C:\Program Files (x86)\AVAST Software\Browser\Application\AvastBrowser.exe",
            os.path.join(os.environ.get("LOCALAPPDATA", ""), r"AVAST Software\Browser\Application\AvastBrowser.exe"),
        ],
        "debug_port": 9251,
        "profile_dir": os.path.join(SCRIPT_DIR, "avast_profile"),
        "run_settings": "run_settings.json",
        "ig_username": "jain35",
    },
    "edge": {
        "name": "Edge",
        "process": "msedge.exe",
        "exe_candidates": [
            r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe",
            r"C:\Program Files\Microsoft\Edge\Application\msedge.exe",
        ],
        "debug_port": 9227,
        "profile_dir": os.path.join(SCRIPT_DIR, "edge_profile"),
        "run_settings": "run_settings_edge.json",
        "ig_username": "internsafar2026",
    },
}
if IS_MAC:
    # Mac: Brave / Edge / Avast profiles were Windows-only and were not copied. Every lane runs in Firefox
    # (Marionette attach, same pattern as Twitter_Campaigns / Naukri) with its own fresh profile folder in this project.
    # brave + avast = PlacementHub account (the DM suite uses the 'avast' lane for PlacementHub), edge = Internsafar.
    # 2829 = Naukri Gomathy, 2830 = Twitter, 2831 = Excis / Instagram_Automation (jain35).
    # PlacementHub lane = the jain35 Instagram account (ig_username above), so it uses the jain35 Firefox profile
    # shared with Excis / Instagram_Automation (one login; the ig_run.lock keeps runs one at a time).
    _JAIN35_PROFILE = os.path.join(os.path.dirname(SCRIPT_DIR), "shared", "firefox_profile_jain35")
    for _key in ("brave",):
        BROWSERS[_key].update({
            "name": "Firefox (PlacementHub / jain35)",
            "process": "firefox",
            "exe_candidates": ["/Applications/Firefox.app/Contents/MacOS/firefox"],
            "debug_port": 2831,   # = Marionette port on Mac (jain35 profile)
            "profile_dir": _JAIN35_PROFILE,
            "engine": "firefox",
        })
    # Internsafar on Brave (user, 2026-12-10): jain35 is on Firefox, so the two accounts use different browsers.
    # Edge was dropped (its connection kept breaking during runs). Lane key stays "edge" so the existing
    # internsafar scripts / run settings keep working. Own profile, remote debugging port 9227 (Chromium attach).
    BROWSERS["edge"].update({
        "name": "Brave (Internsafar)",
        "process": "Brave Browser",
        "exe_candidates": ["/Applications/Brave Browser.app/Contents/MacOS/Brave Browser"],
        "debug_port": 9227,
        # 2026-12-16: internal disk (Brave crashed in its main process 3 times with profiles on the Seagate exFAT disk);
        # caches are deleted after each run by /Volumes/Seagate/Launchers/cleanup_bot_browser_cache.sh
        "profile_dir": os.path.expanduser("~/Downloads/Claudes/Instagram_Internsafar/brave_profile"),
        "engine": "chromium",
    })
    # DM lane ('avast' on Windows = Avast browser): the DMs were sent from the Internsafar account (user, 2026-12-09),
    # so on the Mac the DM suite uses the same Edge profile as Internsafar.
    BROWSERS["avast"].update({k: BROWSERS["edge"][k] for k in ("process", "exe_candidates", "debug_port", "profile_dir", "engine")})
    BROWSERS["avast"].update({"name": "Brave (Internsafar DMs)", "ig_username": "internsafar2026"})
BROWSER                = BROWSERS[BROWSER_KEY]
BROWSER_NAME           = BROWSER["name"]
BROWSER_PROCESS        = BROWSER["process"]
BROWSER_EXE_CANDIDATES = BROWSER["exe_candidates"]
BROWSER_DEBUG_PORT     = BROWSER["debug_port"]
BROWSER_PROFILE_DIR    = BROWSER["profile_dir"]
USE_FIREFOX            = IS_MAC and BROWSER.get("engine") == "firefox"   # Mac Firefox lane (Marionette) vs Chromium lane
LOGIN_WAIT_SECONDS       = 300   # time allowed to log in manually when the session is missing
HUMAN_CHECK_WAIT_SECONDS = 300   # time allowed to solve a captcha / "confirm you're human" check manually


# ==================== RUN SETTINGS (config/run_settings.json) ====================
# {
#   "input_csv": "college_instagram_2026-10-10.csv",   relative to the project folder, or an absolute path
#   "comments_per_run": 5,                               raised by COMMENTS_PER_RUN_DAILY_INCREASE on each new run day
#   "primary_handles_only": true,                        only rows with is_primary = 1 (when the column exists)
#   "min_match_score": 0.8,                              skip rows with a lower match_score (when the column exists)
#   "daily_increase": 0,                                 optional — overrides COMMENTS_PER_RUN_DAILY_INCREASE (0 = fixed count)
#   "comments_per_run_max": 10,                          optional — cap for that daily increase (default COMMENTS_PER_RUN_MAX)
#   "last_run_date": "2026-10-13"                        written by the suite — date of the last live run
# }
# COLLEGE_RUN_SETTINGS overrides the per-browser default (e.g. Edge competition runner uses
# run_settings_edge_competition.json while college_suite_edge / internsafar_43 keep run_settings_edge.json).
_run_settings_name = (os.environ.get("COLLEGE_RUN_SETTINGS") or "").strip() or BROWSER["run_settings"]
RUN_SETTINGS_PATH = os.path.join(SCRIPT_DIR, "config", _run_settings_name)   # run_settings_edge.json for Edge
_RUN_SETTINGS_DEFAULTS = {
    "input_csv": os.path.join("data", "colleges.csv"),
    "comments_per_run": 10,
    "primary_handles_only": True,
    "min_match_score": 0.0,
    "last_run_date": "",
}
_RUN_SETTINGS_ERROR = ""


def _load_run_settings():
    global _RUN_SETTINGS_ERROR
    settings = dict(_RUN_SETTINGS_DEFAULTS)
    try:
        with open(RUN_SETTINGS_PATH, "r", encoding="utf-8-sig") as f:
            settings.update({k: v for k, v in json.load(f).items() if v is not None})
    except Exception as e:
        _RUN_SETTINGS_ERROR = f"Error loading {RUN_SETTINGS_PATH}: {e} — using defaults"
    return settings


RUN_SETTINGS = _load_run_settings()


# ==================== CAMPAIGN (optional, per browser) ====================
# config/run_settings.json may set "campaign_dir" (e.g. "campaigns/placementhub_bcc_2026").
# When set, the run uses a self-contained campaign folder: its own campaign.json (comment content
# + run params), data/ (its own comments DB) and logs_and_reports/. A new campaign therefore starts
# fresh from the top of the college list, untouched by the default Internsafar data.
# With no campaign_dir (Edge), everything below is skipped and the default Internsafar AI flow runs.
CAMPAIGN = {
    "id": "internsafar", "name": "Internsafar", "mode": "ai", "body": "", "footer": "",
    "shuffle": True, "recomment_days": 30,
}
CAMPAIGN_DIR = ""
CAMPAIGN_CONFIG_PATH = ""
_campaign_dir_raw = str(RUN_SETTINGS.get("campaign_dir", "") or "").strip()
if _campaign_dir_raw:
    CAMPAIGN_DIR = _campaign_dir_raw if os.path.isabs(_campaign_dir_raw) else os.path.join(SCRIPT_DIR, _campaign_dir_raw)
    CAMPAIGN_CONFIG_PATH = os.path.join(CAMPAIGN_DIR, "campaign.json")
    if os.path.exists(CAMPAIGN_CONFIG_PATH):
        try:
            with open(CAMPAIGN_CONFIG_PATH, "r", encoding="utf-8-sig") as f:
                _campaign_data = {k: v for k, v in json.load(f).items() if v is not None}
            RUN_SETTINGS.update(_campaign_data)   # campaign.json run params override (comments_per_run, input_csv, ...)
            CAMPAIGN.update(_campaign_data)        # campaign content (id, mode, body, footer, shuffle, recomment_days)
            RUN_SETTINGS_PATH = CAMPAIGN_CONFIG_PATH   # daily-increase / last_run_date write back to the campaign file
        except Exception as e:
            _RUN_SETTINGS_ERROR = f"Error loading {CAMPAIGN_CONFIG_PATH}: {e} — using defaults"
    else:
        _RUN_SETTINGS_ERROR = f"Campaign dir set but campaign.json not found: {CAMPAIGN_CONFIG_PATH}"

    # Redirect this campaign's data + logs into the campaign folder (separate comments DB → fresh start)
    LOG_DIR = os.path.join(CAMPAIGN_DIR, "logs_and_reports")
    DATA_DIR = os.path.join(CAMPAIGN_DIR, "data")
    SUITE_LOG = os.path.join(LOG_DIR, f"{_log_prefix}_{datetime.now().strftime('%Y%m%d_%H%M%S')}.log")

os.makedirs(LOG_DIR, exist_ok=True)
os.makedirs(DATA_DIR, exist_ok=True)

CAMPAIGN_ID       = CAMPAIGN.get("id", "internsafar")
CAMPAIGN_NAME     = CAMPAIGN.get("name", "Internsafar")
CAMPAIGN_MODE     = (CAMPAIGN.get("mode", "ai") or "ai").lower()   # "ai" (varied Internsafar) or "fixed"
CAMPAIGN_BODY     = CAMPAIGN.get("body", "")
CAMPAIGN_FOOTER   = CAMPAIGN.get("footer", "")
# DM text (campaign.json "dm"): own body / footer; falls back to the comment body / footer
CAMPAIGN_DM_BODY   = (CAMPAIGN.get("dm") or {}).get("body") or CAMPAIGN_BODY
CAMPAIGN_DM_FOOTER = (CAMPAIGN.get("dm") or {}).get("footer") or CAMPAIGN_FOOTER
CAMPAIGN_DM_AI_INTRO = bool((CAMPAIGN.get("dm") or {}).get("ai_intro", True))   # False = no AI opening line
# 2-day DM cycle (campaign.json "dm_sequence"): day 1 appreciation of the latest post, day 2 competition + poster
_dm_seq = CAMPAIGN.get("dm_sequence") or {}
DM_SEQUENCE_ENABLED  = bool(_dm_seq.get("enabled"))
DM_CYCLE_SIZE        = int(_dm_seq.get("colleges_per_cycle", 20) or 20)
DM_POST_MAX_AGE_DAYS = int(_dm_seq.get("max_post_age_days", 120) or 120)
CAMPAIGN_SHUFFLE   = bool(CAMPAIGN.get("shuffle", True))
# Brand identity + AI brief used to drive the (shared) comment-generation engine for a custom campaign.
# Defaults keep the existing Internsafar wording when no campaign config is present (Edge profile).
CAMPAIGN_BRAND     = CAMPAIGN.get("brand", "Internsafar")
CAMPAIGN_ABOUT     = CAMPAIGN.get("about",
    "an Indian platform that helps students find internships, live industry projects and practical learning, "
    "built together with colleges and Training & Placement Officers.")
CAMPAIGN_FALLBACKS = list(CAMPAIGN.get("fallbacks", []) or [])
# Campaign poster (campaign.json -> "poster"): image posted together with the text. Nothing about the image is
# hard-coded: file path (relative to the campaign folder), on/off and where it goes all come from campaign.json.
_poster = CAMPAIGN.get("poster") or {}
CAMPAIGN_POSTER_ENABLED = bool(_poster.get("enabled")) and bool(_poster.get("file"))
CAMPAIGN_POSTER_FILE = ""
if CAMPAIGN_POSTER_ENABLED:
    _pf = str(_poster["file"])
    CAMPAIGN_POSTER_FILE = _pf if os.path.isabs(_pf) else os.path.join(CAMPAIGN_DIR if _campaign_dir_raw else SCRIPT_DIR, _pf)
    if not os.path.exists(CAMPAIGN_POSTER_FILE):
        logger.warning(f"⚠️ Campaign poster not found: {CAMPAIGN_POSTER_FILE} — posting text only")
        CAMPAIGN_POSTER_ENABLED = False
CAMPAIGN_POSTER_TARGETS = [t.lower() for t in (_poster.get("attach_to") or ["comment"])]
CAMPAIGN_POSTER_DM_WITH_TEXT = bool(_poster.get("dm_with_text", True))   # False = DM is the poster only
# DM suite (college_suite_dm.py) — how many Instagram direct messages to send per cycle
MESSAGES_PER_RUN = int(RUN_SETTINGS.get("messages_per_run", 5) or 5)


# ==================== COLLEGE LIST (CSV) ====================
# Columns used (header row required, extra columns are ignored):
#   college_name, instagram_handle (or instagram_url), district / city, state, is_primary, match_score, active
# instagram_handle may be "@handle", "handle" or a full https://www.instagram.com/handle/ URL.
# active (optional): "no" / "n" / "0" / "false" skips the row.
_input_csv = str(RUN_SETTINGS["input_csv"])
COLLEGES_CSV         = _input_csv if os.path.isabs(_input_csv) else os.path.join(SCRIPT_DIR, _input_csv)
CSV_PRIMARY_ONLY     = bool(RUN_SETTINGS["primary_handles_only"])
CSV_MIN_MATCH_SCORE  = float(RUN_SETTINGS["min_match_score"])
COMMENTS_DB          = os.path.join(DATA_DIR, "college_comments.db")


# ==================== INSTAGRAM CONFIG ====================
IG_MY_USERNAME          = BROWSER["ig_username"]   # used to detect our own earlier comments (replaced by the handle read after login)
IG_COLLEGES_PER_RUN     = int(RUN_SETTINGS["comments_per_run"])   # comments to post per run (one per college)
IG_MAX_COLLEGES_TO_VISIT = IG_COLLEGES_PER_RUN * 2   # colleges with a comment attempt per run (private / not found / no posts skips don't count)
COMMENTS_PER_RUN_DAILY_INCREASE = 1  # comments_per_run grows by this on the first run of each new day (days without a run don't count)
COMMENTS_PER_RUN_MAX    = 20         # the daily increase stops at this value
IG_RECENT_POSTS_WINDOW  = 6          # pick the post from the N most recent posts on the profile
IG_MAX_POST_ATTEMPTS    = 3          # posts to try per college before giving up
IG_LIKE_BEFORE_COMMENT  = True       # like the post first (skipped if already liked)
IG_FOLLOW_PROFILE       = True       # click Follow on the college profile before commenting (skipped if already following)
COLLEGE_RECOMMENT_DAYS  = int(CAMPAIGN.get("recomment_days", 30))   # do not comment on the same college again within this many days (per campaign DB)
COLLEGE_SKIP_RECHECK_DAYS = 7        # colleges with no posts / private are re-checked after this many days
COLLEGE_NOT_FOUND_RECHECK_DAYS = 90  # "Sorry, this page isn't available" (handle deleted / wrong in the CSV)
BETWEEN_COLLEGES_DELAY  = (60, 150)  # (was 45-120; AGENTS.md section 3: 60-150 s between comments/likes/follows/DMs) seconds to wait after a college we liked / commented on, so the run doesn't look bulk
SKIPPED_COLLEGE_DELAY   = (6, 15)    # (was 5-12; AGENTS.md section 3: 6-15 s between page loads) shorter wait after a college with no interaction (not found / private / no posts)
IG_CAPTION_MAX_CHARS    = 600        # post caption passed to AI so the comment matches the post
IG_CAPTION_MIN_WORDS    = 3          # fewer real words (hashtags / @mentions / emojis not counted) → treated as no caption
                                     # (video-only / hashtag-only posts get a generic comment)
IG_CONTEXT_COMMENTS_MAX = 8          # other people's comments on the post also passed to AI as context
IG_CONTEXT_COMMENT_MAX_CHARS = 200
# Instagram UI text that shows up next to comments and is not a comment
IG_COMMENT_UI_PREFIXES  = ("view all", "view replies", "view more", "hide replies", "see translation",
                           "liked by", "add a comment", "reply", "load more", "start the conversation")


# ==================== COMMENT CONTENT ====================
# Every comment is written fresh by AI from a randomly picked style plan (style + angle + opening +
# main subject + Internsafar reference + closing). The footer is always appended unchanged so the
# website / email stay consistent and never get mangled.
COMMENT_FOOTER = (
    "🌐 Website: https://internsafar.com\n"
    "📩 Contact: internsafar@gmail.com"
)
# One tagline is shown above COMMENT_FOOTER, rotated so consecutive comments use a different one
COMMENT_TAGLINES = [
    "✨ Internsafar — Bridging classrooms and careers",
    "✨ Internsafar — From campus to career, one opportunity at a time",
    "✨ Internsafar — Connecting students with internships and industry projects",
    "✨ Internsafar — Building career pathways together with colleges",
    "✨ Internsafar — Internships, live projects and practical learning for students across India",
]

# -- The four elements varied independently (each style lists which ones it may use) --
COMMENT_OPENINGS = {
    "observation":        "Start with an observation about the activity or theme of the post.",
    "question":           "Start with a genuine, relevant question that invites discussion (not a disguised advert).",
    "insight":            "Start with a short insight about employability, internships or career readiness.",
    "congratulations":    "Start by congratulating the students / institution on the achievement shown in the post.",
    "career_perspective": "Start with a career perspective — how this kind of experience shapes a student's professional journey.",
}
COMMENT_SUBJECTS = {
    "students":   "the students and their growth",
    "faculty":    "the faculty and educators who guide students",
    "industry":   "industry exposure and college–industry connections",
    "placements": "placements and the work of Training & Placement teams",
    "skills":     "practical, workplace-ready skills",
    "innovation": "innovation, problem-solving and emerging technology",
}
COMMENT_MENTIONS = {
    "direct":  "Name Internsafar and directly invite the reader to explore it.",
    "subtle":  "Mention Internsafar exactly once, briefly and naturally (e.g. 'at Internsafar we...'), with no sales pitch.",
    "website": "Do not pitch Internsafar in the text; you may name it once and point readers to the website / email shared below.",
    "none":    "Do NOT mention Internsafar at all — the comment must stand on its own (the website and email are added below automatically).",
}
COMMENT_CLOSINGS = {
    "student_encouragement": "End with a short line of encouragement to students.",
    "invite_explore":        "End by inviting students and placement teams to explore Internsafar.",
    "partnership":           "End by welcoming colleges and Training & Placement Officers to reach out by email for a conversation about collaborating.",
    "no_cta":                "Do not add any separate call to action — end naturally.",
}
# Closings that need Internsafar to be named / referenced (not allowed with mention "none")
COMMENT_PLATFORM_CLOSINGS = ("invite_explore", "partnership")

# -- Ways colleges can contribute. Only Level 1 (ideas) and Level 2 (reach) are asked in public comments;
#    Level 3 (sharing leads, connecting employers, pilots) is left for a follow-up email / DM.
CONTRIBUTION_ASKS = {
    "suggest":      "Invite suggestions on features or improvements that would make Internsafar more useful for students and placement teams.",
    "advise":       "Invite educators and placement officers to share the challenges their students face in finding internships.",
    "share":        "Invite the college to introduce Internsafar to their students.",
    "conversation": "Invite interested placement teams to reach out by email to start a conversation.",
}

# -- Style library. "weight" = share of comments (adds up to 100).
#    Angles carry the tone; an angle may override openings / subjects / mentions / closings,
#    and an angle with "caption_keywords" is only used (and preferred) when the post caption / comments match.
#    "fallbacks" are posted when AI is unavailable.
MILESTONE_CAPTION_KEYWORDS = (
    "congratulat", "award", "winner", " won ", "secured", "ranked", "rank ", "got placed", "placed in",
    "selected for", "accredit", "naac", "nirf", "milestone", "achievement", "felicitat", "medal",
    "champion", "convocation", "topper",
)
INNOVATION_CAPTION_KEYWORDS = (
    "hackathon", "ideathon", "innovation", "startup", "start-up", "entrepreneur", "incubat", "coding",
    "robotics", " ai ", "artificial intelligence", "machine learning", "tech fest", "techfest",
    "technical fest", "project expo", "prototype", "patent",
)
# Posts we never comment on (another post of the college is tried instead)
SENSITIVE_CAPTION_KEYWORDS = (
    "condolence", "rest in peace", "r.i.p", " rip ", "passed away", "demise", "obituary", "mourn",
    "shraddhanjali", "homage", "tribute", "sad news", "no more with us", "punyatithi", "death anniversary",
    "om shanti",
)

COMMENT_STYLES = {
    "contextual": {
        "label": "Contextual engagement with the college's post",
        "objective": "Engage naturally with what the post actually shows",
        "weight": 20,
        "needs_caption": True,
        "openings": ["observation", "insight"],
        "subjects": ["students", "faculty", "skills"],
        "mentions": ["none", "none", "subtle", "website"],
        "closings": ["no_cta", "student_encouragement"],
        "angles": [
            {"label": "Observational / contextual",
             "guidance": "Comment on the specific activity shown in the post, without automatically praising leadership.",
             "example": "Events that bring students and faculty together can create valuable opportunities for sharing ideas and learning from one another."},
            {"label": "Community-minded / student development",
             "guidance": "Focus on teamwork, leadership, confidence, communication and the wider student experience.",
             "example": "Opportunities to collaborate, take responsibility and learn beyond the classroom are an important part of a student's overall development."},
            {"label": "Innovation and future-readiness",
             "guidance": "Focus on innovation, entrepreneurship, emerging skills, technology and changing industry expectations.",
             "example": "Preparing students for a rapidly evolving workplace means giving them opportunities to experiment, build and solve real-world problems.",
             "caption_keywords": INNOVATION_CAPTION_KEYWORDS,
             "subjects": ["innovation", "skills", "students"],
             "mentions": ["subtle", "website", "none"]},
        ],
        "fallbacks": [
            "Opportunities to collaborate, take responsibility and learn beyond the classroom are an important part of a student's overall development. Moments like these often stay with students long after graduation.",
            "Events that bring students and faculty together create valuable opportunities for sharing ideas and learning from one another. Wishing everyone involved continued success.",
        ],
    },
    "student_career": {
        "label": "Student and career development",
        "objective": "Connect with student aspirations",
        "weight": 15,
        "openings": ["career_perspective", "insight", "observation"],
        "subjects": ["students", "skills", "placements"],
        "mentions": ["direct", "subtle", "website"],
        "closings": ["student_encouragement", "invite_explore"],
        "angles": [
            {"label": "Career-opportunity focused",
             "guidance": "Focus on helping students bridge the gap between academic learning and employment.",
             "example": "Connecting classroom learning with real-world experience is an important step in preparing students for their careers."},
            {"label": "Student-centric / aspirational",
             "guidance": "Speak directly to students about taking initiative, developing skills and exploring opportunities. Keep the focus on students, not the product.",
             "example": "Every project, internship and industry interaction can bring students one step closer to understanding their professional strengths."},
        ],
        "fallbacks": [
            "Every project, internship and industry interaction can bring students one step closer to understanding their professional strengths. At Internsafar, we hope to make those first opportunities easier to find. Keep exploring and keep building!",
        ],
    },
    "feedback": {
        "label": "Feedback and suggestions",
        "objective": "Learn from educators — invite ideas, not sales",
        "weight": 15,
        "openings": ["question", "insight", "observation"],
        "subjects": ["placements", "students", "faculty"],
        "mentions": ["direct", "subtle"],
        "closings": ["no_cta"],
        "asks": ["suggest", "advise"],
        "angles": [
            {"label": "The collaborator",
             "guidance": "Communicate as someone building an initiative who values the experience of people who work with students every day.",
             "example": "Building a platform that genuinely serves students requires insights from the people who work with them every day."},
            {"label": "Invite ideas from the academic community",
             "guidance": "Ask a genuine question that encourages participation rather than making a sales pitch.",
             "example": "What more can we do to help students gain meaningful industry exposure before graduation?"},
        ],
        "fallbacks": [
            "Building a platform that genuinely serves students requires insights from the people who work with them every day. We would welcome suggestions from educators and Training & Placement Officers on how Internsafar can better support students' career journeys.",
            "What more can we do to help students gain meaningful industry exposure before graduation? We are building Internsafar with this challenge in mind and would love to hear perspectives from educators, placement professionals and industry representatives.",
        ],
    },
    "industry_opportunities": {
        "label": "Industry opportunities",
        "objective": "Demonstrate relevance through industry exposure and practical learning",
        "weight": 15,
        "openings": ["insight", "observation", "career_perspective"],
        "subjects": ["industry", "skills", "placements"],
        "mentions": ["subtle", "direct", "website"],
        "closings": ["invite_explore", "no_cta"],
        "angles": [
            {"label": "Industry–academia collaboration",
             "guidance": "Emphasise industry projects, practical exposure and collaboration between educational institutions and employers.",
             "example": "Industry exposure adds a valuable dimension to academic learning, helping students understand how their knowledge translates into practice."},
            {"label": "The opportunity creator",
             "guidance": "Talk about making internships and industry projects more accessible to students across institutions.",
             "example": "Many valuable learning opportunities emerge through college–industry connections."},
            {"label": "Innovation and future-readiness",
             "guidance": "Focus on innovation, entrepreneurship, emerging skills, technology and changing industry expectations.",
             "example": "Preparing students for a rapidly evolving workplace means giving them opportunities to experiment, build and solve real-world problems.",
             "caption_keywords": INNOVATION_CAPTION_KEYWORDS,
             "subjects": ["innovation", "industry", "skills"]},
        ],
        "fallbacks": [
            "Many valuable learning opportunities emerge through college–industry connections. We would love to see more internships and industry projects made accessible to students across institutions — Internsafar aims to help make these connections easier.",
        ],
    },
    "institutional_collaboration": {
        "label": "Institutional collaboration",
        "objective": "Develop college partnerships — invite colleges to participate",
        "weight": 15,
        "openings": ["insight", "observation"],
        "subjects": ["placements", "faculty", "industry"],
        "mentions": ["direct", "subtle"],
        "closings": ["partnership", "no_cta"],
        "asks": ["advise", "conversation", "suggest"],
        "angles": [
            {"label": "The institutional partner",
             "guidance": "Express belief that stronger connections between institutions and industry create better pathways for students; welcome conversations with colleges and placement teams.",
             "example": "We believe stronger connections between educational institutions and industry can create better pathways for students."},
            {"label": "Collaboration with Training & Placement Officers",
             "guidance": "Position placement officers as partners whose experience can shape a more connected campus-placement ecosystem.",
             "example": "Training & Placement teams understand better than anyone what students need to become industry-ready."},
            {"label": "Collaborative / partnership-oriented",
             "guidance": "Position Internsafar as a potential resource for students, placement officers and institutions.",
             "example": "Creating stronger connections between campuses and industry can open up more avenues for students to gain practical experience."},
            {"label": "The community builder",
             "guidance": "Present making career opportunities accessible as a collective effort of colleges, placement professionals, employers and students.",
             "example": "Making career opportunities more accessible to students is a collective effort."},
        ],
        "fallbacks": [
            "We believe stronger connections between educational institutions and industry can create better pathways for students. Internsafar welcomes conversations with colleges and placement teams interested in collaborating on internships and career-development opportunities.",
            "Making career opportunities more accessible to students is a collective effort. Colleges, placement professionals, employers and students all have a role to play, and we hope to build Internsafar with inputs from this wider community.",
        ],
    },
    "student_registrations": {
        "label": "Student registrations",
        "objective": "Generate awareness and registrations",
        "weight": 10,
        "requires_cta": True,
        "openings": ["career_perspective", "observation", "question"],
        "subjects": ["students", "skills"],
        "mentions": ["direct"],
        "closings": ["invite_explore"],
        "asks": ["share"],
        "angles": [
            {"label": "The student advocate",
             "guidance": "Students need opportunities to put classroom learning into practice well before graduation; invite students to register and colleges to spread the word.",
             "example": "Students need opportunities to put their classroom learning into practice well before graduation."},
            {"label": "Community of participating colleges",
             "guidance": "Invite colleges to join the effort of making internships accessible across India by introducing Internsafar to their students.",
             "example": "Our aim is to make internship and industry-project opportunities more accessible to students across India."},
        ],
        "fallbacks": [
            "Students need opportunities to put their classroom learning into practice well before graduation. Internships, live projects and practical assignments can make a real difference. We invite students to register on Internsafar and colleges to help spread the word among their students.",
        ],
    },
    "thought_discussion": {
        "label": "Thought-provoking discussion",
        "objective": "Start a meaningful conversation without promoting the platform",
        "weight": 5,
        "openings": ["question", "insight"],
        "subjects": ["industry", "skills", "students", "faculty"],
        "mentions": ["none", "none", "subtle"],
        "closings": ["no_cta"],
        "angles": [
            {"label": "The thought leader",
             "guidance": "Contribute an idea about making industry exposure part of every student's education.",
             "example": "How can we make industry exposure a more accessible part of every student's educational journey?"},
            {"label": "Curious / discussion-oriented",
             "guidance": "Ask a genuine, relevant question that encourages discussion. Avoid questions that feel like disguised advertisements.",
             "example": "How can colleges create more opportunities for students to work on industry-sponsored projects while they are still studying?"},
            {"label": "Insight-driven",
             "guidance": "Introduce an observation about employability, internships or career readiness rather than praising the college.",
             "example": "One of the biggest challenges for graduates is translating academic knowledge into demonstrable workplace skills."},
        ],
        "fallbacks": [
            "How can we make industry exposure a more accessible part of every student's educational journey? Closer collaboration between colleges, employers and students could help bridge the gap between academic knowledge and workplace expectations.",
        ],
    },
    "milestone": {
        "label": "Milestone recognition",
        "objective": "Celebrate a genuine achievement — no sales pitch",
        "weight": 5,
        "caption_keywords": MILESTONE_CAPTION_KEYWORDS,
        "openings": ["congratulations"],
        "subjects": ["students", "faculty"],
        "mentions": ["none"],
        "closings": ["no_cta", "student_encouragement"],
        "angles": [
            {"label": "Milestone recognition",
             "guidance": "Congratulate genuinely and specifically on the achievement in the post (award, placement, accreditation, ranking, milestone).",
             "example": "A wonderful milestone for the institution and its students. Wishing the team continued success in its future endeavours."},
        ],
        "fallbacks": [
            "A wonderful milestone for the institution and its students. Wishing the team continued success in its future endeavours.",
        ],
    },
}
# A style whose caption_keywords match the post is boosted to at least this weight (e.g. congratulations on achievement posts)
CAPTION_MATCH_STYLE_WEIGHT = 40

# Phrases that make comments sound templated / like generic praise of management
COMMENT_BANNED_PHRASES = (
    "heartfelt appreciation", "kudos", "it is encouraging to see", "management and leadership",
)

COMMENT_RECENT_VARIANTS_TO_AVOID = 5    # recent posted bodies sent to AI as "do not repeat"
COMMENT_RECENT_STYLES_TO_AVOID   = 2    # the same style is not used again within this many comments
MAX_COMMENT_GENERATION_ATTEMPTS = 3
COMMENT_MIN_WORDS = 20
COMMENT_MAX_WORDS = 100
CTA_KEYWORDS = ("register", "sign up", "signup", "sign-up", "enrol", "enroll", "join")
IG_COMMENT_MAX_CHARS = 2200

# Captions used by --preview (no browser) so contextual / milestone styles can be checked too
PREVIEW_SAMPLE_CAPTIONS = [
    "",
    "Our students won first prize at the national level hackathon, building an AI-based crop monitoring prototype.",
    "Glimpses from the industrial visit of our Mechanical Engineering students to an automobile manufacturing plant.",
    "Congratulations to our 42 students placed in leading IT companies in this year's campus placement drive!",
    "Annual sports meet 2026 — students and faculty came together for a day full of energy and team spirit.",
    "",
    "Cecc⚡\n#trending #toptags #dronevideos #hyd",   # video-only reel with hashtags → generic comment
]


# -- Summary email (Brevo) ----------------------------------------------------
BREVO_CONFIG_PATH    = str(_claudes / "Brevo" / "Brevo" / "quizsandeep@gmail.com" / "mail_config.json") if _claudes else ""
REPORT_RECIPIENT     = {"email": "jainsandeep729@gmail.com", "name": "Sandeep Jain"}


# -- Shared timing ------------------------------------------------------------
HUMAN_DELAY_MIN         = 0.6   # was 0.5 (AGENTS.md section 3: 0.6-1.8 s)
HUMAN_DELAY_MAX         = 1.8   # was 2.0


def setup_logging():
    fmt  = logging.Formatter('%(asctime)s - %(levelname)s - %(message)s\n', datefmt='%Y-%m-%d %H:%M:%S')
    root = logging.getLogger()
    root.setLevel(logging.INFO)
    logging.getLogger('httpx').setLevel(logging.WARNING)
    logging.getLogger('urllib3').setLevel(logging.WARNING)
    logging.getLogger('openai').setLevel(logging.WARNING)
    ch = logging.StreamHandler()
    ch.setFormatter(fmt)
    root.addHandler(ch)
    fh = logging.FileHandler(SUITE_LOG, encoding='utf-8')
    fh.setFormatter(fmt)
    root.addHandler(fh)
    return logging.getLogger(__name__)

logger = setup_logging()
if _RUN_SETTINGS_ERROR:
    logger.warning(f"⚠️ {_RUN_SETTINGS_ERROR}")


def apply_daily_comments_increase():
    """
    On the first live run of a new day, raise comments_per_run by COMMENTS_PER_RUN_DAILY_INCREASE (up to
    COMMENTS_PER_RUN_MAX) and save it with today's date to run_settings.json. Later runs on the same day keep the
    value; days without a run don't count. The very first run (no last_run_date yet) only records the date.
    """
    global IG_COLLEGES_PER_RUN, IG_MAX_COLLEGES_TO_VISIT
    daily_increase = int(RUN_SETTINGS.get("daily_increase", COMMENTS_PER_RUN_DAILY_INCREASE))
    comments_cap = int(RUN_SETTINGS.get("comments_per_run_max", COMMENTS_PER_RUN_MAX))
    if daily_increase <= 0:
        return
    today = datetime.now().strftime('%Y-%m-%d')
    last_run_date = str(RUN_SETTINGS.get("last_run_date") or "")
    if last_run_date >= today:
        return
    raise_count = bool(last_run_date) and IG_COLLEGES_PER_RUN < comments_cap
    try:
        with open(RUN_SETTINGS_PATH, "r", encoding="utf-8-sig") as f:
            file_settings = json.load(f)
        if raise_count:
            file_settings["comments_per_run"] = min(IG_COLLEGES_PER_RUN + daily_increase, comments_cap)
        file_settings["last_run_date"] = today
        with open(RUN_SETTINGS_PATH, "w", encoding="utf-8") as f:
            json.dump(file_settings, f, indent=2)
            f.write("\n")
    except Exception as e:
        logger.warning(f"⚠️ Could not update {RUN_SETTINGS_PATH}: {e} — comments per run stays {IG_COLLEGES_PER_RUN}")
        return
    RUN_SETTINGS.update(file_settings)
    if raise_count:
        logger.info(f"  📈 New run day (last run {last_run_date}) — comments per run raised "
                    f"{IG_COLLEGES_PER_RUN} → {file_settings['comments_per_run']}")
    elif last_run_date:
        logger.info(f"  📈 New run day — comments per run stays {IG_COLLEGES_PER_RUN} (max {comments_cap})")
    IG_COLLEGES_PER_RUN = int(file_settings["comments_per_run"])
    IG_MAX_COLLEGES_TO_VISIT = IG_COLLEGES_PER_RUN * 2
