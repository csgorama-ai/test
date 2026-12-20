# Zinstagram_config.py
import os
from pathlib import Path
import logging
from datetime import datetime

try:
    import pygetwindow as gw
    PYGETWINDOW_AVAILABLE = True
except ImportError:
    PYGETWINDOW_AVAILABLE = False

try:
    import cv2
    import pyautogui
    pyautogui.FAILSAFE = False   # prevent corner-of-screen crash during automation
    VISUAL_POST_AVAILABLE = True
except ImportError:
    VISUAL_POST_AVAILABLE = False

SCRIPT_DIR   = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
LOG_DIR      = os.path.join(SCRIPT_DIR, "logs_and_reports")
DATA_DIR     = os.path.join(SCRIPT_DIR, "data")
IMAGES_DIR   = os.path.join(SCRIPT_DIR, "Images")
COMMENTS_DB  = os.path.join(DATA_DIR, "instagram_comments.db")
os.makedirs(LOG_DIR, exist_ok=True)
os.makedirs(DATA_DIR, exist_ok=True)
SUITE_LOG    = os.path.join(LOG_DIR, f"instagram_suite_{datetime.now().strftime('%Y%m%d_%H%M%S')}.log")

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
        msg = f" ðŸ“Š  PROGRESS{label_part}: {_COMPLETED_TASKS}/{_TOTAL_TASKS_TO_RUN} profiles completed ({percentage}% complete) "
        banner = "." * 70
        logger.info("")
        logger.info(banner)
        logger.info(msg.center(70, "â”€"))
        logger.info(banner)
        logger.info("")

def increment_progress(amount=1):
    global _COMPLETED_TASKS, _TOTAL_TASKS_TO_RUN
    _COMPLETED_TASKS += amount
    log_current_progress()

# Port Firefox must be listening on for Marionette (default 2828)
MARIONETTE_PORT = 2828


# ==================== INSTAGRAM CONFIG ====================
IG_HEART_EMPTY_PNG   = os.path.join(IMAGES_DIR, "heart_empty.png")
IG_HEART_FILLED_PNG  = os.path.join(IMAGES_DIR, "heart_filled.png")
IG_MY_USERNAME       = "jain35"
IG_COMMENT_TEXT      = "âœ¨"
IG_TARGET_LIKES_PER_RUN = 10   # stop the run once this many posts are liked
IG_MAX_POST_ATTEMPTS    = 4    # posts to try per profile before giving up (if already liked)

IG_TARGET_PROFILES = [
    "https://www.instagram.com/sandhya_moses_/",
    "https://www.instagram.com/drsonalitholia/",
    "https://www.instagram.com/ajaysenjain8/",
    "https://www.instagram.com/serena.moses6/",
    "https://www.instagram.com/charu.bansal311/",
    "https://www.instagram.com/fabricjourneywithakshaytholia/",
    "https://www.instagram.com/saanyajain/",
    "https://www.instagram.com/ysimages_by_yuvraj/",
    "https://www.instagram.com/akshay.tholia/",
    "https://www.instagram.com/sparklebysalika/",
    "https://www.instagram.com/coolarchiek/",
    "https://www.instagram.com/bakingbros.co/",
    "https://www.instagram.com/zedekventures/",
]
IG_PROFILES_PER_RUN  = len(IG_TARGET_PROFILES)   # process every handle each run


# -- Summary email (Brevo) ----------------------------------------------------
_claudes_root = next((p for p in Path(__file__).resolve().parents if p.name == "Claudes"), None)
BREVO_CONFIG_PATH    = str((_claudes_root or Path(".")) / "Brevo" / "Brevo" / "quizsandeep@gmail.com" / "mail_config.json")
REPORT_RECIPIENT     = {"email": "jainsandeep729@gmail.com", "name": "Sandeep Jain"}


# -- Shared timing ------------------------------------------------------------
HUMAN_DELAY_MIN         = 0.5
HUMAN_DELAY_MAX         = 2.0


def setup_logging():
    fmt  = logging.Formatter('%(asctime)s - %(levelname)s - %(message)s\n', datefmt='%Y-%m-%d %H:%M:%S')
    root = logging.getLogger()
    root.setLevel(logging.INFO)
    logging.getLogger('httpx').setLevel(logging.WARNING)
    logging.getLogger('urllib3').setLevel(logging.WARNING)
    ch = logging.StreamHandler()
    ch.setFormatter(fmt)
    root.addHandler(ch)
    fh = logging.FileHandler(SUITE_LOG, encoding='utf-8')
    fh.setFormatter(fmt)
    root.addHandler(fh)
    return logging.getLogger(__name__)

logger = setup_logging()
