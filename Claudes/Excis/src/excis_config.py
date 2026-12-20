# excis_config.py
import os
import sys
import json
import logging
from datetime import datetime
from pathlib import Path

_claudes = next((p for p in Path(__file__).resolve().parents if p.name == "Claudes"), None)
if _claudes is None:
    raise ImportError("Claudes root not found (expected a parent folder named Claudes)")
sys.path.insert(0, str(_claudes))
sys.path.insert(0, str(_claudes / "scripts"))

_ai_keys_used = set()
_ai_key_stats = {}

IS_MAC = sys.platform == "darwin"
try:
    if IS_MAC:
        raise ImportError("pygetwindow is Windows-only; Mac uses osascript (ig_mac_firefox.py)")
    import pygetwindow as gw
    PYGETWINDOW_AVAILABLE = True
except ImportError:
    PYGETWINDOW_AVAILABLE = False

SCRIPT_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
LOG_DIR = os.path.join(SCRIPT_DIR, "logs_and_reports")
DATA_DIR = os.path.join(SCRIPT_DIR, "data")
os.makedirs(LOG_DIR, exist_ok=True)
os.makedirs(DATA_DIR, exist_ok=True)
SUITE_LOG = os.path.join(LOG_DIR, f"excis_comments_{datetime.now().strftime('%Y%m%d_%H%M%S')}.log")
COMMENTS_DB = os.path.join(DATA_DIR, "excis_comments.db")
HEYROUTE_KEY_PATH = os.path.join(str(_claudes), "nvidia_keys", "heyroute.json")
DEEPSEEK_KEY_PATH = os.path.join(str(_claudes), "keysai", "deepseek_key.json")

# Port Firefox must be listening on for Marionette (same as Instagram_Automation / jain35).
# Mac: 2831 (2829 = Naukri Gomathy, 2830 = Twitter). Windows used 2828.
MARIONETTE_PORT = 2831 if IS_MAC else 2828
# Mac: dedicated Firefox profile for jain35, shared with Instagram_Automation so you log in to Instagram only once.
FIREFOX_PROFILE_DIR = os.path.join(str(_claudes), "shared", "firefox_profile_jain35")

# ==================== RUN SETTINGS ====================
RUN_SETTINGS_PATH = os.path.join(SCRIPT_DIR, "config", "run_settings.json")
_RUN_SETTINGS_DEFAULTS = {
    "target_handle": "excis_compliance",
    "target_url": "https://www.instagram.com/excis_compliance/",
    "comments_per_run": 1,          # start with 1 for due diligence; raise later (e.g. 5)
    "recent_posts_window": 6,
    "max_post_attempts": 3,
    "like_before_comment": True,
    "follow_profile": False,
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

# ==================== INSTAGRAM ====================
IG_MY_USERNAME = "jain35"
IG_TARGET_HANDLE = str(RUN_SETTINGS.get("target_handle") or "excis_compliance").lstrip("@").strip()
IG_TARGET_URL = str(
    RUN_SETTINGS.get("target_url") or f"https://www.instagram.com/{IG_TARGET_HANDLE}/"
).rstrip("/") + "/"
IG_COMMENTS_PER_RUN = max(1, int(RUN_SETTINGS.get("comments_per_run") or 1))
IG_RECENT_POSTS_WINDOW = max(IG_COMMENTS_PER_RUN, int(RUN_SETTINGS.get("recent_posts_window") or 6))
IG_MAX_POST_ATTEMPTS = max(1, int(RUN_SETTINGS.get("max_post_attempts") or 3))
IG_LIKE_BEFORE_COMMENT = bool(RUN_SETTINGS.get("like_before_comment", True))
IG_FOLLOW_PROFILE = bool(RUN_SETTINGS.get("follow_profile", False))

IG_CAPTION_MAX_CHARS = 800
IG_CAPTION_MIN_WORDS = 3
IG_CONTEXT_COMMENTS_MAX = 6
IG_CONTEXT_COMMENT_MAX_CHARS = 200
IG_COMMENT_UI_PREFIXES = (
    "view all", "view replies", "view more", "hide replies", "see translation",
    "liked by", "add a comment", "reply", "load more", "start the conversation",
)
IG_COMMENT_MAX_CHARS = 2200
COMMENT_MIN_WORDS = 15
COMMENT_MAX_WORDS = 80
COMMENT_RECENT_VARIANTS_TO_AVOID = 5
BETWEEN_POSTS_DELAY = (60, 150)   # human-speed rule (AGENTS.md section 3): was (20, 45)

BRAND_NAME = "Excis"
BRAND_ABOUT = (
    "Excis Compliance — sharing practical insights on compliance, regulation and "
    "governance for professionals and organisations."
)
COMMENT_FALLBACKS = [
    "Clear and practical points — the kind of compliance guidance teams can actually apply day to day.",
    "Useful reminder that strong compliance habits protect both the organisation and the people behind it.",
    "Appreciate how this breaks a complex compliance topic into something actionable.",
]

SENSITIVE_CAPTION_KEYWORDS = (
    "condolence", "rest in peace", "r.i.p", " rip ", "passed away", "demise", "obituary", "mourn",
    "shraddhanjali", "homage", "tribute", "sad news", "no more with us", "punyatithi", "death anniversary",
    "om shanti",
)

# -- Summary email (Gmail SMTP via jain1001sandeep) ----------------------------
REPORT_EMAIL = {
    "enabled": True,
    "smtp_host": "smtp.gmail.com",
    "smtp_port": 587,
    "sender_email": "jain1001sandeep@gmail.com",
    "email_config_path": str(_claudes / "json" / "email1001.json"),
    "recipient_email": "jainsandeep729@gmail.com",
    "recipient_name": "Sandeep Jain",
}

HUMAN_DELAY_MIN = 0.6   # was 0.5 (AGENTS.md section 3: 0.6-1.8 s)
HUMAN_DELAY_MAX = 1.8   # was 2.0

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
        msg = f" 📊  PROGRESS{label_part}: {_COMPLETED_TASKS}/{_TOTAL_TASKS_TO_RUN} comments completed ({percentage}% complete) "
        banner = "." * 70
        logger.info("")
        logger.info(banner)
        logger.info(msg.center(70, "─"))
        logger.info(banner)
        logger.info("")


def increment_progress(amount=1):
    global _COMPLETED_TASKS
    _COMPLETED_TASKS += amount
    log_current_progress()


def setup_logging():
    fmt = logging.Formatter('%(asctime)s - %(levelname)s - %(message)s\n', datefmt='%Y-%m-%d %H:%M:%S')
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


def mark_run_date():
    """Record today's date in run_settings.json after a live run."""
    today = datetime.now().strftime('%Y-%m-%d')
    try:
        with open(RUN_SETTINGS_PATH, "r", encoding="utf-8-sig") as f:
            file_settings = json.load(f)
        file_settings["last_run_date"] = today
        with open(RUN_SETTINGS_PATH, "w", encoding="utf-8") as f:
            json.dump(file_settings, f, indent=2)
            f.write("\n")
        RUN_SETTINGS["last_run_date"] = today
    except Exception as e:
        logger.warning(f"⚠️ Could not update last_run_date in {RUN_SETTINGS_PATH}: {e}")
