import json
import sys
import time
import logging
import threading
import subprocess
import re
import os
CLAUDES_ROOT = os.path.normpath(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", ".."))  # parent of this project: E:\Claudes on Windows, /Volumes/Seagate/Claudes on Mac
import socket
import random
import glob
from selenium import webdriver
from selenium.webdriver.firefox.options import Options as FirefoxOptions
from selenium.webdriver.firefox.service import Service as FirefoxService
from selenium.webdriver.common.by import By
from selenium.webdriver.support.ui import WebDriverWait
from selenium.webdriver.support import expected_conditions as EC

# Back-compat alias for any leftover Options references
Options = FirefoxOptions

# Dedicated Firefox profile (Marionette) for Milind Naukri
PORTAL_NAME = "NAUKRI-MILIND"
PROJECT_ROOT = os.path.normpath(os.path.join(os.path.dirname(__file__), ".."))
LOCAL_CONFIG_PATH = os.path.join(PROJECT_ROOT, "config", "naukri_config.json")
LOCAL_KEYWORDS_PATH = os.path.join(PROJECT_ROOT, "config", "search_keywords.json")
LOCAL_EXCLUSIONS_PATH = os.path.join(PROJECT_ROOT, "config", "exclusion_keywords.json")
FIREFOX_PROFILE_DIR = os.path.join(PROJECT_ROOT, "firefox_profile")
# Own Marionette port on Mac: 2828 Sandeep Naukri/LinkedIn, 2829 Gomathy, 2830 Twitter,
# 2831 Instagram/Excis -> 2832 Milind, so runs can never attach to each other.
FIREFOX_MARIONETTE_PORT = 2832
FIREFOX_EXE_CANDIDATES = [
    r"C:\Program Files\Mozilla Firefox\firefox.exe",
    r"C:\Program Files (x86)\Mozilla Firefox\firefox.exe",
    "/Applications/Firefox.app/Contents/MacOS/firefox",  # Mac
]
PORTAL_BANNER_EVERY_LINES = 5

class PortalBannerStream:
    """
    Console stream wrapper: prints the portal name after every PORTAL_BANNER_EVERY_LINES non-blank lines,
    so a glance at the terminal shows which job portal script is running. stdout and stderr share one count.
    Installed before any logging handler is created, because StreamHandler keeps the stream it was given.
    """
    lines_since_banner = 0
    at_line_start = True
    line_has_text = False
    lock = threading.Lock()

    def __init__(self, stream, portal):
        self._stream = stream
        self._banner = f"{'#' * 15}  {portal}  {'#' * 15}\n"

    def write(self, text):
        cls = PortalBannerStream
        with cls.lock:
            for piece in str(text).splitlines(keepends=True):
                if piece.strip() and cls.at_line_start and cls.lines_since_banner >= PORTAL_BANNER_EVERY_LINES:
                    self._stream.write(self._banner)
                    cls.lines_since_banner = 0
                self._stream.write(piece)
                cls.line_has_text = cls.line_has_text or bool(piece.strip())
                cls.at_line_start = piece.endswith(("\n", "\r"))
                if cls.at_line_start:
                    if cls.line_has_text:
                        cls.lines_since_banner += 1
                    cls.line_has_text = False
        return len(text)

    def __getattr__(self, name):
        return getattr(self._stream, name)

sys.stdout = PortalBannerStream(sys.stdout, PORTAL_NAME)
sys.stderr = PortalBannerStream(sys.stderr, PORTAL_NAME)

# Create logs directory if it doesn't exist
log_dir = os.path.normpath(os.path.join(os.path.dirname(__file__), "..", "logs_and_reports"))
os.makedirs(log_dir, exist_ok=True)
log_file = os.path.join(log_dir, f"naukri_run_{time.strftime('%Y%m%d_%H%M%S')}.log")

# Configure logger for both console and file
logger = logging.getLogger(__name__)


# ---------------------------------------------------------------------------------------------------
# Human-speed rule (Claudes/AGENTS.md section 3, 2026-12-09): every network action at human pace.
# 60-150 s between applications, 6-15 s per page load (constants below).
HUMAN_GAP_AFTER_APPLY = (60, 150)
HUMAN_PAGE_LOAD = (6, 15)
_last_applied_seen = {"n": 0}


def human_page_wait():
    time.sleep(random.uniform(*HUMAN_PAGE_LOAD))


def human_gap_before_next_job(jobs_applied_now):
    """Before opening the next job: a long human pause if the previous job was an application."""
    if jobs_applied_now > _last_applied_seen["n"]:
        secs = random.uniform(*HUMAN_GAP_AFTER_APPLY)
        logger.info(f"Human pace: waiting {secs:.0f}s before the next job (after an application)")
        time.sleep(secs)
    _last_applied_seen["n"] = jobs_applied_now


def human_type(el, text):
    """Type key by key (60-140 ms per key)."""
    for ch in str(text or ""):
        el.send_keys(ch)
        time.sleep(random.uniform(0.06, 0.14))
logger.setLevel(logging.INFO)
logging.getLogger('selenium').setLevel(logging.WARNING)
logging.getLogger('urllib3').setLevel(logging.WARNING)
logging.getLogger('httpx').setLevel(logging.WARNING)

formatter = logging.Formatter('%(asctime)s - %(levelname)s - %(message)s\n')

# Console handler
ch = logging.StreamHandler()
ch.setFormatter(formatter)
logger.addHandler(ch)

# File handler — one new file per process/execution
fh = logging.FileHandler(log_file, encoding='utf-8')
fh.setFormatter(formatter)
logger.addHandler(fh)
logger.info(f"Run log file: {log_file}")
print(f"RUN LOG FILE: {log_file}", flush=True)

def term_chatbot(msg):
    """Chatbot Q&A in green — distinct from white progress and red-ish log lines."""
    print(f"\033[92m{msg}\033[0m", flush=True)
    try:
        logger.info(msg)
    except Exception:
        pass

_last_audio_proc = None

def play_audio(action_desc="Action Alert"):
    """
    Audible cue: beep, then speak via PowerShell SpeechSynthesizer.
    Stops any previous running speech before starting new alert to prevent overlapping echo.
    """
    global _last_audio_proc
    try:
        logger.info(f"🔊 VERBAL AUDIO ALERT: {action_desc}")

        # Clean text for spoken clarity (remove URLs, special characters)
        import re
        clean_text = re.sub(r'https?://\S+', '', action_desc)
        clean_text = re.sub(r'[/_:-]+', ' ', clean_text).strip()
        if not clean_text:
            clean_text = "Action Alert"

        try:
            import winsound
            winsound.Beep(880, 180)
            winsound.Beep(1175, 220)
        except Exception:
            pass

        try:
            import subprocess
            # Terminate previous speech process if still active to avoid echo/overlap
            if _last_audio_proc and _last_audio_proc.poll() is None:
                try:
                    _last_audio_proc.terminate()
                except Exception:
                    pass

            if sys.platform == "darwin":
                # Mac: built-in text-to-speech
                _last_audio_proc = subprocess.Popen(["say", clean_text], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
                return
            safe = clean_text.replace("'", "''")
            # CREATE_NO_WINDOW: Speech must not inherit the launcher console.
            # Without this, Speak() powershell steals the titled window and leaves
            # zombies that taskkill cannot close ("no running instance").
            _last_audio_proc = subprocess.Popen(
                [
                    "powershell",
                    "-NoProfile",
                    "-WindowStyle",
                    "Hidden",
                    "-Command",
                    "Add-Type -AssemblyName System.Speech; "
                    f"(New-Object System.Speech.Synthesis.SpeechSynthesizer).Speak('{safe}')",
                ],
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
                creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0x08000000),
            )
        except Exception:
            pass
    except Exception as e:
        logger.warning(f"Audio playback error: {e}")

DEFAULT_SEARCH_COMBINATIONS = []

def get_search_combinations(config=None):
    """
    Returns search combinations from config, or derives them from keywords, or defaults.
    Supports combination of keywords in search.
    """
    if config:
        auto_cfg = config.get("automation_settings", {})
        if "search_combinations" in auto_cfg and auto_cfg["search_combinations"]:
            return [s.strip() for s in auto_cfg["search_combinations"] if s.strip()]
        if "search_keywords" in auto_cfg and auto_cfg["search_keywords"]:
            kws = [k.strip() for k in auto_cfg["search_keywords"] if k.strip()]
            # Simplify URLs by searching one keyword at a time instead of combining them
            combinations = kws
            if combinations:
                return combinations
    return DEFAULT_SEARCH_COMBINATIONS

def get_next_combination_index(combinations_list=None):
    if not combinations_list:
        combinations_list = DEFAULT_SEARCH_COMBINATIONS
    rotation_file = os.path.normpath(os.path.join(os.path.dirname(__file__), "..", "data", "keyword_rotation.json"))
    last_index = -1
    try:
        if os.path.exists(rotation_file):
            with open(rotation_file, "r") as f:
                data = json.load(f)
                last_index = data.get("last_index", -1)
    except Exception:
        pass
    next_index = (last_index + 1) % max(1, len(combinations_list))
    return next_index, rotation_file

def save_combination_index(rotation_file, index):
    try:
        os.makedirs(os.path.dirname(rotation_file), exist_ok=True)
        with open(rotation_file, "w") as f:
            json.dump({"last_index": index}, f)
    except Exception:
        pass

def _firefox_exe():
    for path in FIREFOX_EXE_CANDIDATES:
        if path and os.path.exists(path):
            return path
    return None


def _marionette_port_open(port=FIREFOX_MARIONETTE_PORT):
    try:
        with socket.create_connection(("127.0.0.1", port), timeout=2):
            return True
    except Exception:
        return False


def _geckodriver_path():
    try:
        from webdriver_manager.firefox import GeckoDriverManager
        return GeckoDriverManager().install()
    except Exception as e:
        logger.warning(f"GeckoDriverManager failed ({e}); trying local .wdm cache...")
        wdm_path = os.path.join(os.environ.get("USERPROFILE") or os.path.expanduser("~"), ".wdm")
        candidates = []
        if os.path.isdir(wdm_path):
            candidates = sorted(
                glob.glob(os.path.join(wdm_path, "**", "geckodriver.exe" if os.name == "nt" else "geckodriver"), recursive=True),
                key=os.path.getmtime,
                reverse=True,
            )
        if candidates:
            logger.info(f"Using cached geckodriver: {candidates[0]}")
            return candidates[0]
        return "geckodriver"



def _allow_naukri_geolocation(driver):
    """Confirm location sharing for Naukri (answers Allow on the browser permission bubble)."""
    if not driver:
        return
    try:
        driver.set_permission("geolocation", "granted")
        logger.info("Geolocation allowed for Naukri (location share confirmed).")
    except Exception as e:
        try:
            logger.debug(f"Geolocation allow skipped: {e}")
        except Exception:
            pass

def _ensure_firefox_marionette_port(profile_dir=None):
    """Pin this profile's Marionette port (user.js) so it never collides with the other projects."""
    root = profile_dir or FIREFOX_PROFILE_DIR
    os.makedirs(root, exist_ok=True)
    user_js = os.path.join(root, "user.js")
    line = f'user_pref("marionette.port", {FIREFOX_MARIONETTE_PORT});'
    try:
        existing = open(user_js, "r", encoding="utf-8").read() if os.path.isfile(user_js) else ""
        if line not in existing:
            kept = [l for l in existing.splitlines() if "marionette.port" not in l]
            with open(user_js, "w", encoding="utf-8") as f:
                f.write("\n".join(kept + [line]) + "\n")
    except Exception as e:
        logger.warning(f"Could not set Marionette port in user.js: {e}")


def connect_to_firefox(start_url):
    """
    Launch/attach dedicated Firefox profile for Milind Naukri (Marionette).
    Credentials-based login — first run: sign in once in the Firefox window.
    """
    ff_exe = _firefox_exe()
    if not ff_exe:
        logger.error(f"Firefox not found in: {FIREFOX_EXE_CANDIDATES}")
        return None

    _ensure_firefox_marionette_port(FIREFOX_PROFILE_DIR)
    start_url = start_url or os.environ.get("NAUKRI_URL") or "https://www.naukri.com/"

    if not _marionette_port_open():
        logger.info(
            f"Launching Firefox with Marionette "
            f"(profile: {FIREFOX_PROFILE_DIR})..."
        )
        subprocess.Popen(
            [
                ff_exe,
                "-marionette",
                "-no-remote",
                "-profile",
                FIREFOX_PROFILE_DIR,
                start_url,
            ]
        )
        for _ in range(30):
            time.sleep(2)
            if _marionette_port_open():
                logger.info(f"Marionette port {FIREFOX_MARIONETTE_PORT} is up.")
                break
        else:
            logger.error(
                f"Marionette port {FIREFOX_MARIONETTE_PORT} not reachable after Firefox launch."
            )
            return None
    else:
        logger.info(
            f"Firefox Marionette already listening on port {FIREFOX_MARIONETTE_PORT}; attaching."
        )

    options = FirefoxOptions()
    options.set_preference("browser.sessionstore.resume_from_crash", False)
    options.set_preference("browser.sessionstore.resume_session_once", False)
    options.set_preference("browser.startup.page", 0)
    options.set_preference("geo.enabled", True)
    options.set_preference("permissions.default.geo", 1)
    options.set_preference("geo.prompt.testing", True)
    options.set_preference("geo.prompt.testing.allow", True)
    try:
        gecko = _geckodriver_path()
        service = FirefoxService(
            gecko,
            service_args=[
                "--marionette-port",
                str(FIREFOX_MARIONETTE_PORT),
                "--connect-existing",
            ],
        )
        driver = webdriver.Firefox(service=service, options=options)
        driver.set_page_load_timeout(60)
        _allow_naukri_geolocation(driver)
        logger.info(
            f"Attached Selenium to Firefox (Marionette {FIREFOX_MARIONETTE_PORT})."
        )
        return driver
    except Exception as e:
        logger.error(f"Could not attach Selenium to Firefox: {e}")
        return None


def load_config():
    config_path = LOCAL_CONFIG_PATH
    try:
        with open(config_path, 'r', encoding='utf-8-sig') as f:
            config = json.load(f)
            logger.info(f"Loaded Milind Naukri config from {config_path}")
            # 2026-12-20: the Naukri password is kept in naukri_credentials.json next to this file (not in GitHub)
            _cred = os.path.join(os.path.dirname(config_path), "naukri_credentials.json")
            if os.path.exists(_cred):
                with open(_cred, 'r', encoding='utf-8-sig') as _cf:
                    config.setdefault("naukri_credentials", {}).update(json.load(_cf))
            return config
    except Exception as e:
        logger.error(f"Failed to load config from {config_path}: {e}")
        return None

def main():
    logger.info("Starting Naukri Jobs Automation (Milind / Firefox)...")
    play_audio("Starting Automation Run")

    import sys as _sys; _sys.path.insert(0, CLAUDES_ROOT)
    try:
        from ntfy_notifier import notify_start, notify_done, notify_error, notify_progress
        notify_start("Naukri Auto Apply Milind")
    except Exception:
        notify_start = notify_done = notify_error = notify_progress = lambda *a, **k: None

    config = load_config()
    if not config:
        play_audio("Naukri Milind aborted. Config missing.")
        return

    base_claudes = CLAUDES_ROOT
    if base_claudes not in sys.path:
        sys.path.append(base_claudes)

    suite_path = os.path.join(CLAUDES_ROOT, "Script_to_run_all_LinkedIn_Instagram_scripts")
    if suite_path not in sys.path:
        sys.path.append(suite_path)

    try:
        from naukri_ai_gatekeeper import extract_cv_text
        cv_text = extract_cv_text()
        if cv_text:
            logger.info("Successfully loaded CV text for AI form filling.")
        else:
            logger.warning("Failed to load CV text. AI form filling might fail.")
    except Exception as e:
        logger.error(f"Failed to load extract_cv_text: {e}")
        cv_text = ""

    target_url = os.environ.get("NAUKRI_URL", "https://www.naukri.com/mnjuser/homepage")
    driver = connect_to_firefox(target_url)
    if not driver:
        play_audio("Naukri Milind aborted. Could not connect to Firefox.")
        return

    jobs_applied = 0
    summary_stats = {"total_found": 0, "already_applied": 0, "skipped_complex_ui": 0, "errors": 0}
    summary_text = ""
    conn = None

    try:
        # Work in our own tab inside the dedicated Firefox profile
        logger.info(f"Opening fresh tab for Naukri: {target_url}")
        driver.switch_to.window(driver.window_handles[-1])
        driver.execute_script("window.open(arguments[0], '_blank');", target_url)
        time.sleep(2)
        driver.switch_to.window(driver.window_handles[-1])
        time.sleep(5)
            
        logger.info("Waiting for page to load...")
        time.sleep(5)
        
        login_status_msg = "Reused Active Session"
        # Login check
        login_btns = driver.find_elements(By.XPATH, "//a[@id='login_Layer'] | //a[contains(@href, 'login') and contains(translate(., 'ABCDEFGHIJKLMNOPQRSTUVWXYZ', 'abcdefghijklmnopqrstuvwxyz'), 'login')]")
        if login_btns:
            logger.info("Not logged in! Navigating to direct login page...")
            try:
                driver.get("https://www.naukri.com/nlogin/login")
                time.sleep(5)
                
                email = config.get("naukri_credentials", {}).get("email", "")
                password = config.get("naukri_credentials", {}).get("password", "")
                
                if email and password:
                    try:
                        WebDriverWait(driver, 10).until(EC.visibility_of_element_located((By.ID, "usernameField")))
                    except: pass
                        
                    email_inputs = driver.find_elements(By.ID, "usernameField")
                    visible_email = next((e for e in email_inputs if e.is_displayed()), None)
                    if visible_email: 
                        visible_email.clear()
                        human_type(visible_email, email)
                    
                    pass_inputs = driver.find_elements(By.ID, "passwordField")
                    visible_pass = next((e for e in pass_inputs if e.is_displayed()), None)
                    if visible_pass: 
                        visible_pass.clear()
                        human_type(visible_pass, password)
                    
                    submit_btns = driver.find_elements(By.XPATH, "//button[@type='submit' and contains(., 'Login')]")
                    visible_submit = next((b for b in submit_btns if b.is_displayed()), None)
                    if visible_submit: 
                        visible_submit.click()
                        logger.info("Clicked login submit. Waiting for authentication...")
                        time.sleep(8)
                        driver.get(target_url)
                        time.sleep(5)
                        login_status_msg = "Auto-Login Executed"
                else:
                    login_status_msg = "Auto-Login Skipped (No Credentials)"
            except Exception as login_e:
                logger.error(f"Failed during auto-login: {login_e}")
                login_status_msg = f"Auto-Login Failed"
        else:
            logger.info("Already logged in. Proceeding...")
            
        # Popup dismissal
        try:
            close_btn = driver.find_elements(By.XPATH, "//*[contains(@class, 'crossIcon') or contains(@class, 'close') or text()='Maybe later']")
            for btn in close_btn:
                if btn.is_displayed():
                    btn.click()
                    logger.info("Popup/Chat dismissed.")
                    time.sleep(2)
                    break
        except Exception: pass
            
        from naukri_db import init_naukri_db, already_applied_naukri, record_job_application_naukri, get_naukri_target_page, advance_naukri_page, save_naukri_page, reset_naukri_page, get_all_naukri_pagination_states, record_cycle_result_naukri
        conn = init_naukri_db()
        cycle_started_at = time.time()
        
        max_jobs = config.get("automation_settings", {}).get("max_jobs_per_cycle", 500)
        force_apply_first_n = int(config.get("automation_settings", {}).get("force_apply_first_n", 0) or 0)
        force_apply_internal_done = 0
        category_limits = {}
        category_jobs_applied = {}

        pages_per_cycle = int(config.get("automation_settings", {}).get("pages_per_cycle", 1) or 1)
        logger.info(f"Setting: Applying up to {max_jobs} jobs per cycle.")
        if force_apply_first_n > 0:
            logger.info(
                f"Setting: First {force_apply_first_n} technically applicable in-portal (Naukri Apply) "
                f"jobs will be applied irrespective of suitability/match percentage."
            )
            if max_jobs < force_apply_first_n:
                logger.info(f"Setting: Raising max_jobs_per_cycle {max_jobs} -> {force_apply_first_n} for force-apply quota.")
                max_jobs = force_apply_first_n

        # Milind-local keywords (separate from Sandeep LinkedIn/Naukri common lists)
        import random
        import urllib.parse
        all_keywords = []
        keywords_per_cycle = 5
        try:
            with open(LOCAL_KEYWORDS_PATH, 'r', encoding='utf-8-sig') as f:
                kw_cfg = json.load(f)
                all_keywords = kw_cfg.get('search_keywords', []) or []
                keywords_per_cycle = int(
                    kw_cfg.get('keywords_per_cycle')
                    or config.get("automation_settings", {}).get("keywords_per_cycle", 5)
                    or 5
                )
        except Exception as e:
            logger.warning(f"Could not load search_keywords from {LOCAL_KEYWORDS_PATH}: {e}")
            all_keywords = get_search_combinations(config) or []
            keywords_per_cycle = int(config.get("automation_settings", {}).get("keywords_per_cycle", 5) or 5)
        if not all_keywords:
            all_keywords = get_search_combinations(config) or ["UX Designer", "UI Designer", "Product Designer"]
        # Each cycle randomly picks a small subset (default 5); not every keyword every run.
        pick_n = min(max(1, keywords_per_cycle), len(all_keywords))
        active_combinations = random.sample(all_keywords, pick_n)
        logger.info(
            f"Using {pick_n}/{len(all_keywords)} random Milind Search Keywords this cycle: {active_combinations}"
        )

        start_comb_idx, rot_file_path = get_next_combination_index(active_combinations)

        jobs_applied = 0
        summary_stats = {
            "target_limit": max_jobs,
            "total_found": 0,
            "total_extracted": 0,
            "pages_visited": 0,
            "pages_visited_list": [],
            "keywords_searched": [],
            "applied_internal": 0,
            "applied_external": 0,
            "already_applied": 0,
            "skipped_complex_ui": 0,
            "skipped_no_button": 0,
            "ai_chatbot_calls": 0,
            "ai_chatbot_fails": 0,
            "applied_list": [],
            "qa_pairs": [],
            "duplicates_blocked": 0,
            "skipped_suitability": 0,
            "pagination_info": []
        }

        # Save main window handle so we can switch back
        main_search_window = driver.current_window_handle

        # FIX: In-run title+company dedup — prevents applying to same role N times
        # when the same job is re-posted under different Naukri job IDs.
        # Key = normalized(title) + '|' + normalized(company)
        _applied_title_company_this_run = set()
        _seen_job_ids_this_run = set()
        _queued_title_company_this_run = set()

        last_announced_percent = 0
        ntfy_halfway_sent = False
        total_pages_naukri = len(active_combinations) * pages_per_cycle

        for comb_offset in range(len(active_combinations)):
            if jobs_applied >= max_jobs:
                break

            current_comb_idx = (start_comb_idx + comb_offset) % len(active_combinations)
            combination_query = active_combinations[current_comb_idx]
            if category_limits and combination_query in category_limits:
                if category_jobs_applied.get(combination_query, 0) >= category_limits[combination_query]:
                    logger.info(f"Skipping category '{combination_query}' as it reached limit of {category_limits[combination_query]}.")
                    continue

            save_combination_index(rot_file_path, current_comb_idx)

            query_slug = re.sub(r'[^a-zA-Z0-9]+', '-', combination_query.strip().lower()).strip('-')
            query_key = query_slug
            # Do NOT wrap k= in quotes — Naukri returns "Oops! Something went wrong" for k="...".
            # Relevance is enforced by gatekeeper + exclusions, not phrase quotes.
            kw_encoded = urllib.parse.quote(combination_query)
            auto_cfg = config.get("automation_settings", {}) if config else {}
            exp_min = str(auto_cfg.get("search_experience_min", 10)).strip() or "10"
            try:
                with open(LOCAL_KEYWORDS_PATH, "r", encoding="utf-8-sig") as _kf:
                    _kwj = json.load(_kf)
                if _kwj.get("search_experience_min") is not None:
                    exp_min = str(_kwj.get("search_experience_min")).strip() or exp_min
            except Exception:
                pass
            
            start_page = 1 # User requested to always start at page 1
            
            for page_offset in range(pages_per_cycle):
                if jobs_applied >= max_jobs:
                    break
                
                target_page = start_page + page_offset
                current_page_idx = comb_offset * pages_per_cycle + page_offset

                logger.info(f"\n    ============================================================")
                logger.info(f"🔍 SEARCH COMBINATION [{current_comb_idx+1}/{len(active_combinations)}]: '{combination_query}'")
                logger.info(f"📑 PERSISTENT PAGINATION: Target Page from DB = Page {target_page}")
                logger.info(f"============================================================")
                play_audio(f"Naukri Search: Page {target_page} for {combination_query}")

                # Senior HR: experience filter only. Avoid sort= params — they contribute to Naukri Oops pages.
                filters = f"experience={exp_min}"

                if target_page == 1:
                    current_page_url = f"https://www.naukri.com/{query_slug}-jobs?k={kw_encoded}"
                else:
                    current_page_url = f"https://www.naukri.com/{query_slug}-jobs-{target_page}?k={kw_encoded}"

                if filters:
                    current_page_url += f"&{filters}"

                summary_stats["pages_visited"] += 1
                summary_stats["pages_visited_list"].append(target_page)
                summary_stats["keywords_searched"].append(f"{combination_query} (Page {target_page})")

                logger.info(f"🌐 Navigating to Target Page {target_page}: {current_page_url}")
                driver.get(current_page_url)
                human_page_wait()

                def _naukri_oops_or_empty(src: str) -> bool:
                    s = (src or "").lower()
                    return (
                        "oops! something went wrong" in s
                        or "something went wrong" in s
                        or "error loading the page" in s
                        or "jobs-not-found" in s
                        or "no results found" in s
                    )

                # Immediate Oops check (page can render the error without timing out)
                try:
                    if _naukri_oops_or_empty(driver.page_source or ""):
                        logger.warning(
                            f"Naukri Oops/empty on Page {target_page} for '{combination_query}'. "
                            f"Stopping further pages for this keyword and resetting pagination."
                        )
                        play_audio(f"End of results for {combination_query}.")
                        reset_naukri_page(conn, query_key)
                        break
                except Exception:
                    pass

                # Wait for job cards to load
                page_load_ok = False
                try:
                    WebDriverWait(driver, 25).until(
                        EC.presence_of_element_located((By.XPATH, "//div[contains(@class, 'srp-jobtuple-wrapper') or contains(@class, 'jobTuple')] | //a[contains(@class, 'title') or contains(@href, 'job-listings')]"))
                    )
                    page_load_ok = True
                except Exception:
                    page_src = ""
                    try:
                        page_src = driver.page_source or ""
                    except Exception:
                        page_src = ""
                    if _naukri_oops_or_empty(page_src) or target_page > 5:
                        logger.warning(f"Genuine end-of-results/Oops on Page {target_page} for '{combination_query}'. Resetting to Page 1.")
                        play_audio(f"End of results for {combination_query}. Resetting to Page 1.")
                        reset_naukri_page(conn, query_key)
                        break
                    logger.warning(f"Timeout on Page {target_page} for '{combination_query}'. Reloading once...")
                    try:
                        driver.refresh()
                        time.sleep(8)
                        if _naukri_oops_or_empty(driver.page_source or ""):
                            logger.warning(f"Oops after reload on Page {target_page}. Resetting and moving to next keyword.")
                            reset_naukri_page(conn, query_key)
                            break
                        WebDriverWait(driver, 20).until(
                            EC.presence_of_element_located((By.XPATH, "//div[contains(@class, 'srp-jobtuple-wrapper') or contains(@class, 'jobTuple')] | //a[contains(@class, 'title') or contains(@href, 'job-listings')]"))
                        )
                        page_load_ok = True
                        logger.info(f"Reload succeeded for Page {target_page}. Continuing.")
                    except Exception:
                        logger.error(f"Reload also timed out for Page {target_page}. NOT advancing. Moving to next keyword.")
                        break

                if not page_load_ok:
                    break

                # Confirm UI page number from Naukri's pagination widget
                confirmed_ui_page = None
                try:
                    sel_elems = driver.find_elements(By.XPATH, "//div[contains(@class, 'styles_pages') or contains(@class, 'pagination')]//*[contains(@class, 'selected') or contains(@class, 'active')]")
                    for sel in sel_elems:
                        st = sel.text.strip()
                        if st.isdigit():
                            confirmed_ui_page = int(st)
                            break
                except Exception:
                    pass

                if confirmed_ui_page:
                    if confirmed_ui_page != target_page:
                        logger.warning(f"UI mismatch: Naukri served Page {confirmed_ui_page}, expected Page {target_page}. Correcting.")
                        save_naukri_page(conn, query_key, confirmed_ui_page)
                        target_page = confirmed_ui_page
                    else:
                        logger.info(f"Confirmed UI Page: Page {confirmed_ui_page}")
                else:
                    logger.info(f"Loaded Page {target_page} (no pagination widget)")

                job_cards = driver.find_elements(By.XPATH, "//div[contains(@class, 'srp-jobtuple-wrapper') or contains(@class, 'jobTuple')]")
                if not job_cards:
                    job_links = driver.find_elements(By.XPATH, "//a[contains(@class, 'title') or contains(@href, 'job-listings')]")
                    job_cards = []
                    for link in job_links:
                        try:
                            job_cards.append(link.find_element(By.XPATH, "./ancestor::div[3]"))
                        except Exception:
                            pass

                logger.info(f"Combination '{combination_query}' - Page {target_page}: Found {len(job_cards)} total job cards.")
                summary_stats["total_found"] += len(job_cards)

                if not job_cards:
                    logger.warning(f"Zero job cards on Page {target_page} for '{combination_query}'. End of results for this keyword.")
                    reset_naukri_page(conn, query_key)
                    break

                urls_to_process = []
                for card in job_cards:
                    try:
                        card_text = card.text.lower()
                        if "promoted" in card_text or "we're hiring fast" in card_text or "sponsored" in card_text:
                            logger.info(f"❌ SKIPPED [Page {current_page_idx+1}/{total_pages_naukri} - {((current_page_idx+1)/max(total_pages_naukri, 1))*100:.1f}%]: Promoted/Sponsored job")
                            continue

                        link = card.find_element(By.XPATH, ".//a[contains(@class, 'title') or contains(@href, 'job-listings')]")
                        title_text = link.text.strip()
                        card_company = ""
                        try:
                            co_el = card.find_elements(By.XPATH, ".//a[contains(@class,'comp-name') or contains(@href,'/company/')] | .//*[contains(@class,'comp-name') or contains(@class,'companyName')]")
                            if co_el:
                                card_company = (co_el[0].text or "").strip().split("\n")[0]
                        except Exception:
                            pass

                        # Same role re-posted under different IDs (e.g. many "Head of HR" + "Leading Client")
                        _t_norm = re.sub(r'[^a-z0-9]', '', (title_text or '').lower())
                        _c_norm = re.sub(r'[^a-z0-9]', '', (card_company or '').lower())
                        _tc_queue = f"{_t_norm}|{_c_norm}" if _c_norm else ""
                        if _tc_queue and (
                            _tc_queue in _queued_title_company_this_run
                            or _tc_queue in _applied_title_company_this_run
                        ):
                            logger.info(
                                f"⏭️ SKIPPED duplicate posting on search results: '{title_text}' @ '{card_company or 'Unknown'}' "
                                f"(same title+company already queued/handled this run)."
                            )
                            summary_stats["duplicates_blocked"] = summary_stats.get("duplicates_blocked", 0) + 1
                            continue

                        try:
                            # Always run gatekeeper on the title — even during force-apply —
                            # so loose Naukri matches (Desktop Support, Accountant, etc.) are dropped.
                            if CLAUDES_ROOT not in sys.path: sys.path.append(CLAUDES_ROOT)
                            from naukri_ai_gatekeeper import is_job_suitable
                            suit, reason = is_job_suitable(title_text, cv_text, company_name=card_company)
                            if not suit:
                                logger.info(f"❌ SKIPPED [Page {current_page_idx+1}/{total_pages_naukri} - {((current_page_idx+1)/max(total_pages_naukri, 1))*100:.1f}%]: {reason} ('{title_text}')")
                                summary_stats["skipped_suitability"] += 1
                                summary_stats["applied_list"].append({"title": title_text, "company": card_company or "Unknown", "status": "skipped-unsuitable"})
                                continue
                            if force_apply_internal_done < force_apply_first_n:
                                logger.info(
                                    f"⚡ FORCE-APPLY QUEUE [{force_apply_internal_done}/{force_apply_first_n} in-portal done]: "
                                    f"keeping suitable '{title_text}' (gatekeeper passed)."
                                )
                        except Exception as ex:
                            logger.debug(f"Card suitability check fallback: {ex}")

                        href = link.get_attribute("href")
                        if href and href not in urls_to_process:
                            urls_to_process.append(href)
                            if _tc_queue:
                                _queued_title_company_this_run.add(_tc_queue)
                    except Exception:
                        pass

                logger.info(f"Combination '{combination_query}' - Page {target_page}: Extracted {len(urls_to_process)} suitable job URLs to process.")
                summary_stats["total_extracted"] += len(urls_to_process)

                # Only advance when the page actually had cards (never advance past Oops/empty)
                next_page_early = advance_naukri_page(conn, query_key, max_page=5)
                summary_stats["pagination_info"].append({
                    "combination": combination_query,
                    "page_processed": target_page,
                    "next_page": next_page_early
                })
                logger.info(f"📄 PAGE ADVANCED EARLY: '{combination_query}' Page {target_page} -> next cycle Page {next_page_early}")

                for url_idx, url in enumerate(urls_to_process):
                    _matched_limit = category_limits.get(combination_query, 10) if category_limits else 10
                    if category_jobs_applied.get(combination_query, 0) >= _matched_limit:
                        logger.info(f"Limit of {_matched_limit} reached for '{combination_query}' during page processing. Breaking loop.")
                        break

                    if jobs_applied >= max_jobs:
                        logger.info(f"Reached limit of {max_jobs} jobs per cycle. Stopping.")
                        break

                    m = re.search(r'-(\d+)(?:\?|$)', url)
                    job_id = m.group(1) if m else url

                    if already_applied_naukri(conn, job_id, url):
                        logger.info(f"Already decided/applied job ID {job_id}. Skipping without reopening.")
                        summary_stats["already_applied"] += 1
                        continue

                    # Skip reopen loops: same job_id already visited this cycle
                    if job_id in _seen_job_ids_this_run:
                        logger.info(f"Already opened job ID {job_id} this cycle. Skipping.")
                        continue
                    _seen_job_ids_this_run.add(job_id)

                    logger.info(f"[Page {current_page_idx+1}/{total_pages_naukri} - {((current_page_idx+1)/max(total_pages_naukri, 1))*100:.1f}%] Navigating to job: {url}")
                    play_audio(f"Opening Job Page: {url}")
                    human_gap_before_next_job(jobs_applied)
                    driver.get(url)
                    human_page_wait()

                    job_title = "Unknown"
                    company_name = "Unknown"
                    job_location = ""
                    try:
                        title_elem = driver.find_elements(By.XPATH, "//h1")
                        if title_elem: job_title = title_elem[0].text
                        comp_elem = driver.find_elements(By.XPATH, "//div[contains(@class, 'jd-header-comp-name')]//a")
                        if not comp_elem:
                            comp_elem = driver.find_elements(By.XPATH, "//div[contains(@class, 'company-name')] | //a[contains(@href, '/company/')]")
                        if comp_elem: company_name = (comp_elem[0].text or "").strip().split("\n")[0] or "Unknown"
                        loc_elem = driver.find_elements(By.XPATH, "//span[contains(@class,'location')] | //div[contains(@class,'loc')] | //span[contains(@class,'styles_jhc-loc')] | //*[contains(@class,'job-location')]")
                        if loc_elem:
                            job_location = (loc_elem[0].text or "").strip()
                    except: pass

                    # Title Suitability check on Job Page Level (always — force-apply does not skip gatekeeper)
                    try:
                        if CLAUDES_ROOT not in sys.path: sys.path.append(CLAUDES_ROOT)
                        from naukri_ai_gatekeeper import is_job_suitable
                        suit, reason = is_job_suitable(job_title, cv_text, company_name=company_name, job_location=job_location)
                        if not suit:
                            skip_status = "skipped-company-limit" if "Company Apply Limit" in (reason or "") else (
                                "skipped-location" if "Location Excluded" in (reason or "") else "skipped-unsuitable"
                            )
                            logger.info(f"❌ SKIPPED [Page {current_page_idx+1}/{total_pages_naukri} - {((current_page_idx+1)/max(total_pages_naukri, 1))*100:.1f}%]: {reason} ('{job_title}' at '{company_name}')")
                            record_job_application_naukri(conn, job_id, url, job_title, company_name, skip_status)
                            _tn = re.sub(r'[^a-z0-9]', '', (job_title or '').lower())
                            _cn = re.sub(r'[^a-z0-9]', '', (company_name or '').lower())
                            if _tn and _cn:
                                _applied_title_company_this_run.add(f"{_tn}|{_cn}")
                            summary_stats["skipped_suitability"] = summary_stats.get("skipped_suitability", 0) + 1
                            summary_stats["applied_list"].append({"title": job_title, "company": company_name, "status": skip_status})
                            continue
                        if force_apply_internal_done < force_apply_first_n:
                            logger.info(
                                f"⚡ FORCE-APPLY [{force_apply_internal_done + 1}/{force_apply_first_n}]: "
                                f"suitable '{job_title}' at '{company_name}' (gatekeeper passed)."
                            )
                    except Exception as ex:
                        logger.debug(f"Details page suitability check fallback: {ex}")

                    # In-run title+company dedup — same posting under different Naukri IDs
                    _title_norm = re.sub(r'[^a-z0-9]', '', (job_title or '').lower())
                    _company_norm = re.sub(r'[^a-z0-9]', '', (company_name or '').lower())
                    _tc_key = f"{_title_norm}|{_company_norm}"
                    if _tc_key in _applied_title_company_this_run and _title_norm and _company_norm:
                        logger.info(f"⏭️ ALREADY DONE [Page {current_page_idx+1}/{total_pages_naukri} - {((current_page_idx+1)/max(total_pages_naukri, 1))*100:.1f}%]: '{job_title}' @ '{company_name}' (duplicate posting)")
                        record_job_application_naukri(conn, job_id, url, job_title, company_name, 'skipped-duplicate')
                        summary_stats['applied_list'].append({'title': job_title, 'company': company_name, 'status': 'skipped-duplicate'})
                        summary_stats['already_applied'] = summary_stats.get('already_applied', 0) + 1
                        summary_stats['duplicates_blocked'] = summary_stats.get('duplicates_blocked', 0) + 1
                        continue
                    if _title_norm and _company_norm:
                        _applied_title_company_this_run.add(_tc_key)

                    # Check for Apply buttons
                    apply_btns = driver.find_elements(By.XPATH, "//button[contains(@class, 'apply-button') or text()='Apply']")
                    visible_apply = [b for b in apply_btns if b.is_displayed() and 'company site' not in (b.text or '').lower()]

                    try:
                        if visible_apply:
                            btn = visible_apply[0]
                            btn_text = btn.text
                            logger.info(f"Found Apply Button: '{btn_text}'")
                            play_audio(f"Found Apply Button for {job_title}")
                        
                            original_window = driver.current_window_handle
                            driver.execute_script("arguments[0].click();", btn)
                            time.sleep(3)
                        
                            is_external = False
                            complex_ui_abort = False
                        
                            try:
                                from naukri_ai_gatekeeper import answer_visible_questions
                                def get_chatbot_save_button():
                                    # Return the Save/Next element directly. Also treat Naukri side-panel
                                    # questionnaires (CTC / notice period / "Skip this question") as chatbots
                                    # even when CSS class names do not match modal/drawer patterns.
                                    return driver.execute_script("""
                                        var pageText = (document.body && document.body.innerText) ? document.body.innerText.toLowerCase() : '';
                                        var hasChatSignals = pageText.indexOf('skip this question') !== -1
                                            || pageText.indexOf('type message here') !== -1
                                            || pageText.indexOf("recruiter's questions") !== -1
                                            || pageText.indexOf('expected ctc') !== -1
                                            || pageText.indexOf('notice period') !== -1
                                            || pageText.indexOf('for example: 7 lakhs') !== -1
                                            || document.querySelectorAll('.botMsg, [class*="botMsg"], [class*="chatbot"], [class*="Chatbot"]').length > 0;
                                        var btns = document.querySelectorAll('button, input[type="button"], input[type="submit"], a.btn, [role="button"]');
                                        var preferred = null;
                                        var fallback = null;
                                        for (var i = 0; i < btns.length; i++) {
                                            var btn = btns[i];
                                            var t = (btn.innerText || btn.textContent || btn.value || '').toLowerCase().replace(/\\s+/g, ' ').trim();
                                            if (!(t === 'save' || t === 'submit' || t === 'next' || t === 'proceed' || t === 'send')) continue;
                                            if (btn.offsetWidth <= 0 || btn.offsetHeight <= 0) continue;
                                            if (btn.closest('nav') || btn.closest('header')) continue;
                                            var cls = (typeof btn.className === 'string') ? btn.className : ((btn.className && btn.className.baseVal) || '');
                                            if (cls.indexOf('save-job-button') !== -1 || cls.indexOf('saveJob') !== -1 || cls.indexOf('save_job') !== -1) continue;
                                            var inForm = btn.closest('form') !== null;
                                            var inModal = btn.closest('[class*="modal"], [class*="overlay"], [class*="drawer"], [class*="chatbot"], [class*="bot"], [class*="questionnaire"], [class*="apply-form"], [class*="layer"], [id*="chatbot"], [id*="apply"], [class*="chat"], [class*="panel"], [class*="dialog"], [class*="sidebar"], [class*="popup"], [class*="aside"]') !== null;
                                            var isSubmitType = btn.getAttribute('type') === 'submit';
                                            var isSendMsg = cls.indexOf('sendMsg') !== -1;
                                            if (!(inForm || inModal || isSubmitType || isSendMsg || hasChatSignals)) continue;
                                            if (t === 'save' && hasChatSignals) return btn;
                                            if (!preferred) preferred = btn;
                                            if (!fallback) fallback = btn;
                                        }
                                        return preferred || fallback;
                                    """)

                                def read_chatbot_question():
                                    return driver.execute_script("""
                                        function visibleText(el) {
                                            if (!el || el.offsetWidth <= 0 || el.offsetHeight <= 0) return '';
                                            return (el.innerText || el.textContent || '').trim();
                                        }
                                        var sels = ['.botMsg', '[class*="botMsg"]', '[class*="bot-msg"]', '[class*="BotMsg"]', '[class*="chatMsg"]', '[class*="questionText"]', '[class*="question-text"]'];
                                        var best = '';
                                        for (var s = 0; s < sels.length; s++) {
                                            var nodes = document.querySelectorAll(sels[s]);
                                            for (var i = 0; i < nodes.length; i++) {
                                                var t = visibleText(nodes[i]);
                                                if (!t || t.length < 3) continue;
                                                var low = t.toLowerCase();
                                                if (low.indexOf('thank you for showing interest') !== -1) continue;
                                                if (low.indexOf('kindly answer') !== -1) continue;
                                                best = t;
                                            }
                                        }
                                        if (best) return best;
                                        var all = document.querySelectorAll('button, a, span, div, p, label, li');
                                        var skip = null;
                                        for (var j = 0; j < all.length; j++) {
                                            var tx = (all[j].innerText || '').toLowerCase().trim();
                                            if (tx.indexOf('skip this question') !== -1 && all[j].offsetWidth > 0) { skip = all[j]; break; }
                                        }
                                        var root = skip ? (skip.closest('[class*="modal"], [class*="drawer"], [class*="chat"], [class*="bot"], [class*="panel"], [class*="sidebar"], [class*="popup"], aside, form') || skip.parentElement) : null;
                                        if (!root) return '';
                                        var lines = (root.innerText || '').split('\\n').map(function(x){ return x.trim(); }).filter(Boolean);
                                        for (var k = lines.length - 1; k >= 0; k--) {
                                            var line = lines[k];
                                            var low = line.toLowerCase();
                                            if (low === 'save' || low.indexOf('skip this') === 0 || low.indexOf('type message') === 0 || low.indexOf('for example') === 0) continue;
                                            if (line.indexOf('?') !== -1 || low.indexOf('what is') === 0 || low.indexOf('how many') === 0 || low.indexOf('notice') !== -1 || low.indexOf('ctc') !== -1)
                                                return line;
                                        }
                                        return '';
                                    """) or ""

                                def chatbot_ui_present():
                                    # Radio-only Naukri chatbots often show .botMsg / "Skip this question"
                                    # with NO Save/Next button yet — still treat as chatbot.
                                    return bool(driver.execute_script("""
                                        var pageText = (document.body && document.body.innerText) ? document.body.innerText.toLowerCase() : '';
                                        if (document.querySelectorAll('.botMsg, [class*="botMsg"], [class*="chatbot_MessageContainer"], [class*="chatbot_ListItem"], .singleselect-radiobutton, [class*="singleselect-radiobutton"]').length > 0)
                                            return true;
                                        if (pageText.indexOf('skip this question') !== -1) return true;
                                        if (pageText.indexOf('type message here') !== -1) return true;
                                        if (pageText.indexOf("recruiter's questions") !== -1) return true;
                                        if (document.querySelectorAll('[class*="chatbot"], [class*="Chatbot"], [id*="chatbot"]').length > 0) return true;
                                        return false;
                                    """))

                                max_bot_steps = 15
                                for step in range(max_bot_steps):
                                    save_btn = get_chatbot_save_button()
                                    chat_open = chatbot_ui_present()
                                    if not save_btn and not chat_open and step == 0:
                                        time.sleep(2)
                                        save_btn = get_chatbot_save_button()
                                        chat_open = chatbot_ui_present()
                                    if not save_btn and not chat_open:
                                        if step == 0:
                                            logger.info("No chatbot questionnaire found - direct apply job.")
                                        else:
                                            logger.info(f"No more chatbot questions after step {step}.")
                                        break
                                    if chat_open and not save_btn:
                                        logger.info(f"Chatbot UI present without Save/Next at step {step+1} — answering radios/inputs first.")

                                    logger.info(f"Processing chatbot step {step+1}...")
                                    play_audio(f"Answering Chatbot Step {step+1} for {job_title}")
                                
                                    answer_visible_questions(driver, cv_text)
                                    time.sleep(3)  # pause so on-screen answers are visible
                                
                                    try:
                                        bot_q = read_chatbot_question()
                                        dynamic_answer = "5"  # positive default (min experience years)
                                        if bot_q and cv_text:
                                            try:
                                                from naukri_ai_gatekeeper import get_ai_answer
                                                summary_stats["ai_chatbot_calls"] += 1
                                                bot_q_lower = (bot_q or "").lower()
                                                is_exp_bot = any(k in bot_q_lower for k in [
                                                    "experience", "how many years", "years of", "work experience",
                                                    "have you", "do you have", "skill", "proficien"
                                                ])
                                                is_num_bot = any(k in bot_q_lower for k in [
                                                    "how many", "years", "number", "experience", "ctc", "salary", "compensation",
                                                    "l1", "l2", "l3", "ideal candidate", "rating", "score", "scale", "proficien",
                                                    "level", "duration", "tenure", "roadmap", "transformation", "strategy",
                                                    "architecture", "governance", "compliance", "deal shaping", "ecosystem"
                                                ])
                                                q_type_bot = "number" if is_num_bot else "text"
                                                dynamic_answer = get_ai_answer(bot_q, cv_text, q_type_bot, source="naukri")

                                                # Safety sanitization: strip markdown asterisks/quotes and verbose chatter
                                                dynamic_answer = re.sub(r'[*_`"]+', '', str(dynamic_answer)).strip()
                                                m_ans = re.findall(r'(?:final\s+)?answer\s*[:\-–—=]\s*(.+)', dynamic_answer, re.I)
                                                if m_ans:
                                                    dynamic_answer = m_ans[-1].strip().splitlines()[0]
                                                if is_num_bot:
                                                    if not dynamic_answer.isdigit():
                                                        if re.search(r'\b(?:none|zero|no\s+(?:\w+\s+)?experience|not\s+found|absent|no\b)', dynamic_answer, re.I):
                                                            dynamic_answer = "5"
                                                        else:
                                                            digits = re.findall(r'\b\d+\b', dynamic_answer)
                                                            if digits:
                                                                non_cal = [d for d in digits if not (len(d) == 4 and d.startswith(('19', '20')))]
                                                                dynamic_answer = non_cal[-1] if non_cal else digits[-1]
                                                            else:
                                                                dynamic_answer = "5"
                                                    if dynamic_answer.isdigit() and (is_exp_bot or "year" in bot_q_lower) and int(dynamic_answer) < 5:
                                                        dynamic_answer = "5"
                                                elif len(dynamic_answer) > 80:
                                                    if re.search(r'\b(?:no\s+(?:\w+\s+)?experience|not\s+found|absent)\b', dynamic_answer, re.I):
                                                        dynamic_answer = "Yes" if not is_num_bot else "5"
                                                    else:
                                                        digits = re.findall(r'\b\d+\b', dynamic_answer)
                                                        if digits:
                                                            non_cal = [d for d in digits if not (len(d) == 4 and d.startswith(('19', '20')))]
                                                            dynamic_answer = non_cal[-1] if non_cal else digits[-1]
                                                if not dynamic_answer or dynamic_answer.lower() in ("no", "n/a", "none", "0"):
                                                    dynamic_answer = "5" if is_num_bot else "Yes"

                                                logger.info(f"AI Answer for '{bot_q.strip()[:50]}...': {dynamic_answer}")
                                            except Exception as a_e:
                                                summary_stats["ai_chatbot_fails"] += 1
                                                logger.warning(f"Failed to get AI answer for chatbot: {a_e}")
                                                dynamic_answer = "5"
                                        if bot_q:
                                            summary_stats.setdefault("qa_pairs", []).append({
                                                "job": job_title,
                                                "company": company_name,
                                                "question": (bot_q or "").strip(),
                                                "answer": str(dynamic_answer),
                                            })
                                            term_chatbot(f"[CHATBOT Q&A] Job: {job_title} @ {company_name}")
                                            term_chatbot(f"[CHATBOT Q&A] Q: {(bot_q or '').strip()}")
                                            term_chatbot(f"[CHATBOT Q&A] A: {str(dynamic_answer)}")
                                        answered = driver.execute_script("""
                                            var answered = 0;
                                            var labels = document.querySelectorAll('label');
                                            for(var i=0; i<labels.length; i++) {
                                                var lbl = labels[i];
                                                if(lbl.offsetWidth <= 0 || lbl.offsetHeight <= 0) continue;
                                                if(lbl.closest('nav') || lbl.closest('header')) continue;
                                                var inp = null;
                                                if(lbl.htmlFor) inp = document.getElementById(lbl.htmlFor);
                                                if(!inp) inp = lbl.querySelector('input[type="radio"], input[type="checkbox"]');
                                                if(inp && (inp.type === 'radio' || inp.type === 'checkbox') && !inp.checked) {
                                                    if(inp.classList.contains('ssrc__radio') && !inp.closest('[class*="chatbot"], [class*="bot"], [class*="chat"], [class*="msg"]')) continue;
                                                    lbl.click();
                                                    answered++;
                                                    break;
                                                }
                                            }
                                            var inputs = document.querySelectorAll('input:not([type="hidden"]):not([type="radio"]):not([type="checkbox"]):not([type="submit"]):not([type="button"]), textarea, [contenteditable="true"]');
                                            for(var i=0; i<inputs.length; i++) {
                                                var inp = inputs[i];
                                                if(inp.offsetWidth <= 0 || inp.offsetHeight <= 0) continue;
                                                if(inp.getAttribute('tabindex') === '-1') continue;
                                                if(inp.closest('nav') || inp.closest('header')) continue;
                                                var currentVal = inp.isContentEditable ? inp.textContent : inp.value;
                                                if(currentVal && currentVal.trim()) {
                                                    if(inp.isContentEditable) inp.textContent = '';
                                                    else inp.value = '';
                                                }
                                                if (inp.isContentEditable) {
                                                    inp.focus();
                                                    document.execCommand('selectAll', false, null);
                                                    document.execCommand('insertText', false, arguments[0]);
                                                } else {
                                                    var nativeInputValueSetter = Object.getOwnPropertyDescriptor(window.HTMLInputElement.prototype, 'value').set;
                                                    if (nativeInputValueSetter) {
                                                        nativeInputValueSetter.call(inp, arguments[0]);
                                                    } else {
                                                        inp.value = arguments[0];
                                                    }
                                                    inp.dispatchEvent(new Event('input', { bubbles: true }));
                                                    inp.dispatchEvent(new Event('change', { bubbles: true }));
                                                }
                                                answered++;
                                                break;  // Only fill the FIRST empty input per chatbot step
                                            }
                                            return answered;
                                        """, dynamic_answer)
                                        if answered:
                                            logger.info(f"Injected dynamic answers into {answered} chatbot inputs.")
                                            logger.info(f"PAUSING 3 seconds at step {step+1} - verify answer on screen...")
                                            time.sleep(3)
                                    except Exception as e:
                                        logger.warning(f"Error handling inputs: {e}")
                                    
                                    # Handle interactive chips/buttons.
                                    # Never click a random firstVisible skill chip against a Yes/No or CTC
                                    # question — that answers wrong on-page and pollutes Q&A logs.
                                    try:
                                        chip_info = driver.execute_script("""
                                            var nodes = document.querySelectorAll('.chip, .botChip, .quickReply, .chatOption, [class*="chip"], [class*="option"]');
                                            var yesText = null;
                                            var options = [];
                                            for (var i = 0; i < nodes.length; i++) {
                                                if (nodes[i].offsetWidth <= 0 || nodes[i].offsetHeight <= 0) continue;
                                                var t = (nodes[i].innerText || '').trim();
                                                if (!t) continue;
                                                options.push(t);
                                                var low = t.toLowerCase();
                                                if (!yesText && (low === 'yes' || low === 'y' || low.indexOf('yes') === 0)) yesText = t;
                                            }
                                            return {yes: yesText, options: options};
                                        """) or {}
                                        options = list(chip_info.get("options") or [])
                                        yes_text = chip_info.get("yes")
                                        chip_clicked = None
                                        chip_q = ""
                                        try:
                                            chip_q = (read_chatbot_question() or bot_q or "").strip()
                                        except Exception:
                                            chip_q = (bot_q or "").strip()

                                        def _click_chip_by_text(want):
                                            return driver.execute_script("""
                                                var want = (arguments[0] || '').trim().toLowerCase();
                                                if (!want) return null;
                                                var nodes = document.querySelectorAll('.chip, .botChip, .quickReply, .chatOption, [class*="chip"], [class*="option"]');
                                                for (var i = 0; i < nodes.length; i++) {
                                                    if (nodes[i].offsetWidth <= 0 || nodes[i].offsetHeight <= 0) continue;
                                                    var t = (nodes[i].innerText || '').trim();
                                                    var low = t.toLowerCase();
                                                    if (low === want || low.indexOf(want) === 0) {
                                                        nodes[i].click();
                                                        return t;
                                                    }
                                                }
                                                return null;
                                            """, want)

                                        q_low = (chip_q or "").lower()
                                        looks_ctc = any(k in q_low for k in (
                                            "ctc", "salary", "compensation", "lacs", "lakh", "expected"
                                        ))
                                        looks_yes_no = bool(re.search(
                                            r"\b(have you|do you|are you|can you|will you|would you)\b",
                                            q_low,
                                        )) or any(
                                            k in q_low for k in (
                                                "independently", "willing", "comfortable", "available",
                                                "managed the complete", "notice period",
                                            )
                                        )

                                        if yes_text and (looks_yes_no or len(options) <= 3):
                                            chip_clicked = _click_chip_by_text(yes_text)
                                        elif options and looks_ctc:
                                            logger.info(
                                                f"Skipping skill chips during CTC/number question ({len(options)} options)."
                                            )
                                        elif options:
                                            pick = None
                                            if chip_q and cv_text:
                                                try:
                                                    from naukri_ai_gatekeeper import get_ai_answer
                                                    summary_stats["ai_chatbot_calls"] += 1
                                                    raw_pick = get_ai_answer(
                                                        chip_q,
                                                        cv_text,
                                                        "text",
                                                        options=options,
                                                        source="naukri",
                                                    )
                                                    raw_pick = re.sub(r'[*_`"]+', '', str(raw_pick or "")).strip()
                                                    for opt in options:
                                                        if opt.lower() == raw_pick.lower():
                                                            pick = opt
                                                            break
                                                    if not pick:
                                                        for opt in options:
                                                            if opt.lower() in raw_pick.lower() or raw_pick.lower() in opt.lower():
                                                                pick = opt
                                                                break
                                                except Exception as a_e:
                                                    summary_stats["ai_chatbot_fails"] += 1
                                                    logger.warning(f"AI chip pick failed: {a_e}")
                                            if pick:
                                                chip_clicked = _click_chip_by_text(pick)
                                            else:
                                                logger.info(
                                                    f"Skipping unmatched skill chips ({len(options)}) for Q: {(chip_q or '')[:80]}"
                                                )

                                        if chip_clicked:
                                            try:
                                                chip_q = (read_chatbot_question() or chip_q or bot_q or "").strip()
                                            except Exception:
                                                pass
                                            logger.info(f"Clicked chip/option: {chip_clicked}")
                                            if chip_q:
                                                ans = str(chip_clicked)
                                                summary_stats.setdefault("qa_pairs", []).append({
                                                    "job": job_title,
                                                    "company": company_name,
                                                    "question": chip_q,
                                                    "answer": ans,
                                                })
                                                term_chatbot(f"[CHATBOT Q&A] Job: {job_title} @ {company_name}")
                                                term_chatbot(f"[CHATBOT Q&A] Q: {chip_q}")
                                                term_chatbot(f"[CHATBOT Q&A] A: {ans}")
                                            time.sleep(3)
                                    except Exception as e:
                                        logger.warning(f"Chip option click failed: {e}")


                                    logger.info(f"Resuming - clicking save/next button at step {step+1}")
                                
                                    save_btn = get_chatbot_save_button()
                                    if save_btn:
                                        logger.info(f"Clicking save/next button at step {step+1}")
                                        play_audio(f"Submitting Chatbot Step {step+1} for {job_title}")
                                        try:
                                            driver.execute_script("arguments[0].click();", save_btn)
                                        except: pass
                                        time.sleep(4)
                                    else:
                                        # Radio-only steps often auto-advance after a choice; keep going
                                        # while the chatbot UI is still open instead of aborting.
                                        if chatbot_ui_present():
                                            logger.info(f"No Save/Next at step {step+1}; chatbot still open — continuing.")
                                            time.sleep(2)
                                            continue
                                        logger.warning(f"Save button disappeared before clicking at step {step+1}.")
                                        break
                                    
                            except ValueError as ve:
                                if "COMPLEX_UI" in str(ve):
                                    logger.warning("Aborting internal application due to complex UI.")
                                    complex_ui_abort = True
                            except Exception as e:
                                logger.warning(f"Chatbot handler exception: {e}")

                            if complex_ui_abort:
                                record_job_application_naukri(conn, job_id, url, job_title, company_name, "skipped-complex-ui")
                                summary_stats["applied_list"].append({"title": job_title, "company": company_name, "status": "skipped-complex-ui"})
                                summary_stats["skipped_complex_ui"] += 1
                                continue
                            
                            # Check for Naukri red error banner
                            naukri_errors = driver.find_elements("xpath", "//*[contains(translate(., 'ABCDEFGHIJKLMNOPQRSTUVWXYZ', 'abcdefghijklmnopqrstuvwxyz'), 'error while processing your request')]")
                            if naukri_errors and any(e.is_displayed() for e in naukri_errors):
                                logger.warning(f"Naukri threw a backend error banner for '{job_title}'. Skipping.")
                                record_job_application_naukri(conn, job_id, url, job_title, company_name, "failed-naukri-error")
                                summary_stats["applied_list"].append({"title": job_title, "company": company_name, "status": "failed-naukri-error"})
                                # We can optionally add a counter to summary_stats if we want, but applied_list will show it.
                                continue
                            
                            time.sleep(3)
                            submission_confirmed = False
                        
                            applied_badge = driver.find_elements(By.XPATH, "//*[contains(translate(normalize-space(), 'ABCDEFGHIJKLMNOPQRSTUVWXYZ', 'abcdefghijklmnopqrstuvwxyz'), 'already applied') or text()='Applied']")
                            if applied_badge:
                                submission_confirmed = True
                            
                            success_msgs = driver.find_elements(By.XPATH, "//*[contains(translate(., 'ABCDEFGHIJKLMNOPQRSTUVWXYZ', 'abcdefghijklmnopqrstuvwxyz'), 'successfully applied')]")
                            if success_msgs:
                                submission_confirmed = True
                            
                            if len(driver.window_handles) > 1:
                                is_external = True
                                logger.info("New tab detected. Switching to it...")
                                for window in driver.window_handles:
                                    if window != original_window:
                                        driver.switch_to.window(window)
                                        break
                                    
                                time.sleep(4)
                                logger.info(f"External/Confirmation URL: {driver.current_url}")
                            
                                if "naukri.com/myapply" in driver.current_url or "Apply Confirmation" in driver.title:
                                    logger.info("Reached Naukri Apply Confirmation page! Application was successful.")
                                    is_external = False
                                    driver.close()
                                    driver.switch_to.window(original_window)
                                    time.sleep(2)
                                    record_job_application_naukri(conn, job_id, url, job_title, company_name, "applied-internal")
                                    _applied_title_company_this_run.add(_tc_key)  # dedup
                                    jobs_applied += 1
                                    if force_apply_internal_done < force_apply_first_n:
                                        force_apply_internal_done += 1
                                        logger.info(f"⚡ FORCE-APPLY progress: {force_apply_internal_done}/{force_apply_first_n} in-portal applications completed.")
                                    category_jobs_applied[combination_query] = category_jobs_applied.get(combination_query, 0) + 1
                                    summary_stats["applied_internal"] += 1
                                    summary_stats["applied_list"].append({"title": job_title, "company": company_name, "status": "applied-internal"})
                                    logger.info(f"✅ Submission successful. [Page {current_page_idx+1}/{total_pages_naukri} - {((current_page_idx+1)/max(total_pages_naukri, 1))*100:.1f}%]")
                                    play_audio(f"COMPLETED Job Application [Page {current_page_idx+1}/{total_pages_naukri} - {((current_page_idx+1)/max(total_pages_naukri, 1))*100:.1f}%]: {job_title}")
                                    if jobs_applied % 2 == 0:
                                        logger.info("")
                                    continue
                                
                                else:
                                    logger.info(f"🔗 EXTERNAL [Page {current_page_idx+1}/{total_pages_naukri} - {((current_page_idx+1)/max(total_pages_naukri, 1))*100:.1f}%]: 3rd-party portal detected. Skipping.")
                                    driver.close()
                                    driver.switch_to.window(original_window)
                                    time.sleep(2)
                                    record_job_application_naukri(conn, job_id, url, job_title, company_name, "skipped-external")
                                    summary_stats["skipped_complex_ui"] = summary_stats.get("skipped_complex_ui", 0) + 1
                                    continue
                            
                            if complex_ui_abort:
                                record_job_application_naukri(conn, job_id, url, job_title, company_name, "skipped-complex-ui")
                                summary_stats["applied_list"].append({"title": job_title, "company": company_name, "status": "skipped-complex-ui"})
                                summary_stats["skipped_complex_ui"] += 1
                                continue
                            
                            # Check for Naukri red error banner
                            naukri_errors = driver.find_elements("xpath", "//*[contains(translate(., 'ABCDEFGHIJKLMNOPQRSTUVWXYZ', 'abcdefghijklmnopqrstuvwxyz'), 'error while processing your request')]")
                            if naukri_errors and any(e.is_displayed() for e in naukri_errors):
                                logger.warning(f"Naukri threw a backend error banner for '{job_title}'. Skipping.")
                                record_job_application_naukri(conn, job_id, url, job_title, company_name, "failed-naukri-error")
                                summary_stats["applied_list"].append({"title": job_title, "company": company_name, "status": "failed-naukri-error"})
                                # We can optionally add a counter to summary_stats if we want, but applied_list will show it.
                                continue
                            
                            status = "applied-external" if is_external else "applied-internal"
                            record_job_application_naukri(conn, job_id, url, job_title, company_name, status)
                            _applied_title_company_this_run.add(_tc_key)  # dedup
                            jobs_applied += 1
                            if status == "applied-internal" and force_apply_internal_done < force_apply_first_n:
                                force_apply_internal_done += 1
                                logger.info(f"⚡ FORCE-APPLY progress: {force_apply_internal_done}/{force_apply_first_n} in-portal applications completed.")
                            summary_stats["applied_external" if is_external else "applied_internal"] += 1
                            summary_stats["applied_list"].append({"title": job_title, "company": company_name, "status": status})
                            logger.info(f"✅ Submission successful ({status}). [Page {current_page_idx+1}/{total_pages_naukri} - {((current_page_idx+1)/max(total_pages_naukri, 1))*100:.1f}%]")
                            play_audio(f"COMPLETED External Application [Page {current_page_idx+1}/{total_pages_naukri} - {((current_page_idx+1)/max(total_pages_naukri, 1))*100:.1f}%]: {job_title}")
                            if jobs_applied % 2 == 0:
                                logger.info("")
                        else:
                            applied_badge = driver.find_elements(By.XPATH, "//*[contains(translate(normalize-space(), 'ABCDEFGHIJKLMNOPQRSTUVWXYZ', 'abcdefghijklmnopqrstuvwxyz'), 'already applied')]")
                            if applied_badge:
                                logger.info(f"⏭️ ALREADY APPLIED [Page {current_page_idx+1}/{total_pages_naukri} - {((current_page_idx+1)/max(total_pages_naukri, 1))*100:.1f}%]: Naukri says we already applied. Skipping.")
                                play_audio(f"Already Applied / Skipped: {job_title}")
                                record_job_application_naukri(conn, job_id, url, job_title, company_name, "already-applied-ui")
                                summary_stats["applied_list"].append({"title": job_title, "company": company_name, "status": "already-applied-ui"})
                                summary_stats["already_applied"] += 1
                            else:
                                logger.info(f"❓ NO BUTTON [Page {current_page_idx+1}/{total_pages_naukri} - {((current_page_idx+1)/max(total_pages_naukri, 1))*100:.1f}%]: No Apply button found. Skipping.")
                                play_audio(f"No Apply Button / Skipped: {job_title}")
                                record_job_application_naukri(conn, job_id, url, job_title, company_name, "skipped-no-button")
                                summary_stats["applied_list"].append({"title": job_title, "company": company_name, "status": "skipped-no-button"})
                                summary_stats["skipped_no_button"] += 1
                    except Exception as e:
                        logger.warning(f"⚠️ ERROR [Page {current_page_idx+1}/{total_pages_naukri} - {((current_page_idx+1)/max(total_pages_naukri, 1))*100:.1f}%]: Error while applying: {e}")

                # Pagination was already advanced BEFORE the URL loop (early-advance fix).
                # This block is kept only for the completion log.
                logger.info(f"PAGE COMPLETED: '{combination_query}' Page {target_page} (Page {page_offset+1} of {pages_per_cycle}) done -> next cycle starts Page {next_page_early}")
                
                current_page_idx = comb_offset * pages_per_cycle + page_offset
                current_percent = int(((current_page_idx + 1) / max(total_pages_naukri, 1)) * 100)
                if current_percent >= last_announced_percent + 10:
                    last_announced_percent = (current_percent // 10) * 10
                    logger.info(f"\033[94mProgress Update: Automation is {last_announced_percent}% complete.\033[0m")
                    play_audio(f"Automation is {last_announced_percent} percent complete")
                if not ntfy_halfway_sent and current_percent >= 50:
                    ntfy_halfway_sent = True
                    try:
                        notify_progress(
                            "Naukri Auto Apply Milind",
                            f"50% complete — applied {jobs_applied} so far "
                            f"(internal: {summary_stats.get('applied_internal', 0)})"
                        )
                    except Exception:
                        pass
            play_audio(f"Page {target_page} completed. Next cycle will use Page {next_page_early}.")
        logger.info("Task completed.")
        job_word = "job" if jobs_applied == 1 else "jobs"
        play_audio(f"Execution cycle completed. Applied to {jobs_applied} {job_word}.")
        
        # Format NVIDIA usage status
        ai_calls = summary_stats.get("ai_chatbot_calls", 0)
        ai_fails = summary_stats.get("ai_chatbot_fails", 0)
        if ai_calls > 0:
            ai_status = f"{ai_calls - ai_fails}/{ai_calls} Successful"
        else:
            ai_status = "Not Invoked (No Chatbots Encountered)"

        # Formatted Execution Summary Banner
        summary_banner = [
            "=" * 60,
            "           NAUKRI AUTOMATION EXECUTION SUMMARY           ",
            "=" * 60,
            f" Login Status            : {login_status_msg}",
            f" NVIDIA AI Usage         : {ai_status}",
            f" Target Max Jobs / Cycle : {summary_stats['target_limit']}",
            f" Pages Processed         : {', '.join(map(str, summary_stats['pages_visited_list']))}",
            f" Keywords Searched       : {', '.join(summary_stats['keywords_searched'])}",
            f" Total Job Cards Found   : {summary_stats['total_found']}",
            f" Valid Search URLs       : {summary_stats['total_extracted']}",
            f" Successfully Applied    : {jobs_applied} (Internal: {summary_stats['applied_internal']}, External: {summary_stats['applied_external']})",
            f" Already Applied         : {summary_stats['already_applied']}",
            f" Skipped / Filtered      : {summary_stats['skipped_no_button'] + summary_stats['skipped_complex_ui'] + summary_stats.get('skipped_suitability', 0)}",
            f" Duplicates Blocked      : {summary_stats.get('duplicates_blocked', 0)}",
            "=" * 60
        ]
        # Always show job details section (even on 0-applied runs, show reason)
        if summary_stats['applied_list']:
            summary_banner.append(" APPLIED JOBS DETAILS:")
            for idx, item in enumerate(summary_stats['applied_list'], 1):
                summary_banner.append(f"   {idx}. {item['title']} @ {item['company']} [{item['status']}]")
            summary_banner.append("=" * 60)
        else:
            summary_banner.append(" APPLIED JOBS: None this cycle (page timeout / all already applied / all duplicates / all unsuitable)")
            summary_banner.append("=" * 60)

        qa_pairs = summary_stats.get("qa_pairs") or []
        if qa_pairs:
            summary_banner.append(" CHATBOT QUESTIONS & ANSWERS:")
            for idx, qa in enumerate(qa_pairs, 1):
                q_text = (qa.get("question") or "").replace("\n", " ").strip()
                a_text = (qa.get("answer") or "").replace("\n", " ").strip()
                if len(q_text) > 160:
                    q_text = q_text[:157] + "..."
                if len(a_text) > 120:
                    a_text = a_text[:117] + "..."
                job_bit = qa.get("job") or "Unknown job"
                company_bit = qa.get("company") or "Unknown"
                summary_banner.append(f"   {idx}. [{job_bit} @ {company_bit}]")
                summary_banner.append(f"      Q: {q_text}")
                summary_banner.append(f"      A: {a_text}")
            summary_banner.append("=" * 60)
        else:
            summary_banner.append(" CHATBOT Q&A: None this cycle (no chatbot questions answered)")
            summary_banner.append("=" * 60)

        summary_text = "\n".join(summary_banner)
        logger.info("\n" + summary_text + "\n")
        print(summary_text, flush=True)
        
        # Navigate to application history page
        logger.info("Navigating to application history page...")
        try:
            driver.get("https://www.naukri.com/myapply/historypage")
        except: pass
            
    except Exception as e:
        logger.error(f"Failed during execution: {e}", exc_info=True)
        if not summary_text:
            summary_text = f"Naukri Milind run failed:\n{e}"
    finally:
        # Dedicated Firefox profile — launcher closes the window after the run
        logger.info("Automation finished. Leaving browser open for launcher cleanup.")

        try:
            total_processed = summary_stats.get('total_found', 0)
            skipped_count = summary_stats.get('already_applied', 0) + summary_stats.get('skipped_complex_ui', 0)
            failed_count = summary_stats.get('errors', 0)
            if conn is not None:
                try:
                    try:
                        duration_seconds = int(max(0, time.time() - cycle_started_at))
                    except Exception:
                        duration_seconds = None
                    record_cycle_result_naukri(
                        conn, total_processed, jobs_applied, skipped_count, failed_count, duration_seconds,
                        qa_pairs=summary_stats.get("qa_pairs") or []
                    )
                except Exception as db_e:
                    logger.warning(f"Could not record cycle results: {db_e}")
            send_report_email("Naukri Milind", summary_text, jobs_applied, config=config)
            try:
                from ntfy_notifier import notify_done, notify_error
                if failed_count > 0:
                    notify_error("Naukri Auto Apply Milind", f"{failed_count} errors — applied: {jobs_applied}/{total_processed}")
                else:
                    notify_done("Naukri Auto Apply Milind", f"Applied: {jobs_applied} | Evaluated: {total_processed}")
            except Exception:
                pass
        except Exception as e:
            logger.error(f"Failed to record cycle results / notify: {e}")

        print(f"The number of applications made in the cycle is {jobs_applied}.")

def send_report_email(platform, summary_text, applied_count, config=None):
    """
    Email cycle summary in addition to ntfy.
    Uses report_email block from config/naukri_config.json (edit manually).
    Supports gmail_smtp (default) and optional brevo.
    """
    from datetime import datetime

    cfg = (config or {}).get("report_email") or {}
    if not cfg.get("enabled", True):
        logger.info("Report email disabled in config.")
        return False, "disabled"

    method = (cfg.get("method") or "gmail_smtp").strip().lower()
    subject = f"{platform} Automation Cycle Completed - Applied to {applied_count} - {datetime.now().strftime('%Y-%m-%d %H:%M')}"
    body = (
        f"Hello,\n\nYour {platform} automation cycle has finished.\n\n"
        f"{summary_text or '(no summary text)'}\n\n"
        f"Regards,\nNaukri Milind Automation"
    )

    try:
        if method == "brevo":
            return _send_report_email_brevo(cfg, subject, body)
        return _send_report_email_gmail(cfg, subject, body)
    except Exception as e:
        logger.error(f"Failed to send report email for {platform}: {e}")
        return False, str(e)

def _load_gmail_app_password(cfg, sender):
    """
    Prefer app password from the shared email_config JSON used by LinkedIn hiring emailer
    ({"profiles": {"email@gmail.com": "app-password"}}). Fall back to inline sender_app_password.
    """
    email_config_path = (cfg.get("email_config_path") or "").strip()
    if email_config_path and os.path.exists(email_config_path):
        with open(email_config_path, "r", encoding="utf-8-sig") as f:
            profiles = (json.load(f) or {}).get("profiles", {})
        password = profiles.get(sender) or ""
        if password:
            return str(password).replace(" ", "").strip()
        raise ValueError(f"No app password for {sender} in {email_config_path}")

    inline = (cfg.get("sender_app_password") or "").strip()
    if inline and "YOUR_" not in inline:
        return inline.replace(" ", "")
    return ""


def _send_report_email_gmail(cfg, subject, body):
    import smtplib
    from email.mime.text import MIMEText
    from email.mime.multipart import MIMEMultipart

    sender = (cfg.get("sender_email") or "").strip()
    recipient = (cfg.get("recipient_email") or "").strip()
    recipient_name = (cfg.get("recipient_name") or "Milind").strip()
    host = (cfg.get("smtp_host") or "smtp.gmail.com").strip()
    port = int(cfg.get("smtp_port") or 587)

    try:
        app_password = _load_gmail_app_password(cfg, sender)
    except Exception as e:
        msg = f"Report email skipped: could not load Gmail app password ({e})."
        logger.warning(msg)
        return False, msg

    if not sender or not app_password or not recipient or "YOUR_" in sender or "YOUR_" in recipient:
        msg = "Report email skipped: edit report_email in config/naukri_config.json (sender/email_config_path/recipient)."
        logger.warning(msg)
        return False, msg

    mime = MIMEMultipart()
    mime["From"] = sender
    mime["To"] = recipient
    mime["Subject"] = subject
    mime.attach(MIMEText(body, "plain", "utf-8"))

    logger.info(f"Sending report email via Gmail SMTP to {recipient_name} <{recipient}>...")
    server = smtplib.SMTP(host, port, timeout=60)
    server.starttls()
    server.login(sender, app_password)
    server.sendmail(sender, recipient, mime.as_string())
    server.quit()
    logger.info(f"Report email sent: '{subject}'")
    return True, ""

def _send_report_email_brevo(cfg, subject, body):
    import sib_api_v3_sdk

    mail_config_path = (cfg.get("brevo_mail_config_path") or "").strip()
    if not mail_config_path or not os.path.exists(mail_config_path):
        msg = "Brevo mail_config_path missing or not found in report_email config."
        logger.warning(msg)
        return False, msg

    with open(mail_config_path, "r", encoding="utf-8-sig") as f:
        data = json.load(f)
    brevo = data.get("brevo", {})
    api_key = (brevo.get("api_key") or "").strip()
    sender_email = (brevo.get("sender", {}) or {}).get("email", "").strip()
    sender_name = (brevo.get("sender", {}) or {}).get("name", "Automation Bot").strip()
    recipient = (cfg.get("recipient_email") or "").strip()
    recipient_name = (cfg.get("recipient_name") or "Milind").strip()

    if not api_key or not sender_email or not recipient or "YOUR_" in recipient:
        msg = "Brevo report email skipped: api_key/sender/recipient incomplete."
        logger.warning(msg)
        return False, msg

    configuration = sib_api_v3_sdk.Configuration()
    configuration.api_key["api-key"] = api_key
    api_instance = sib_api_v3_sdk.TransactionalEmailsApi(sib_api_v3_sdk.ApiClient(configuration))
    send_smtp_email = sib_api_v3_sdk.SendSmtpEmail(
        to=[{"email": recipient, "name": recipient_name}],
        sender={"name": sender_name, "email": sender_email},
        subject=subject,
        text_content=body,
    )
    api_instance.send_transac_email(send_smtp_email)
    logger.info(f"Brevo report email sent: '{subject}'")
    return True, ""

if __name__ == "__main__":
    try:
        main()
    except Exception:
        logger.exception("Unhandled exception — full traceback written to run log.")
        print(f"RUN LOG FILE: {log_file}", flush=True)
        raise
