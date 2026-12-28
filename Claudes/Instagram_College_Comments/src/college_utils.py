# college_utils.py
import os
import sys
import csv
import time
import random
import socket
import subprocess

from selenium import webdriver
from selenium.webdriver.chrome.options import Options
from selenium.webdriver.edge.options import Options as EdgeOptions
from selenium.webdriver.common.by import By

from college_config import (
    logger, HUMAN_DELAY_MIN, HUMAN_DELAY_MAX, REPORT_RECIPIENT, COLLEGES_CSV,
    CSV_PRIMARY_ONLY, CSV_MIN_MATCH_SCORE, BROWSER_KEY, BROWSER_NAME, BROWSER_PROCESS,
    BROWSER_EXE_CANDIDATES, BROWSER_DEBUG_PORT, BROWSER_PROFILE_DIR, LOGIN_WAIT_SECONDS, HUMAN_CHECK_WAIT_SECONDS,
    USE_FIREFOX
)

IS_MAC = sys.platform == "darwin"
if IS_MAC:
    import ig_mac_firefox as mac_ff   # shared/scripts/ig_mac_firefox.py (Claudes/scripts is on sys.path via college_config)
from ig_human_pace import click_pause, open_page, check_blocked

INSTAGRAM_HOME = "https://www.instagram.com/"
HUMAN_CHECKS = {"count": 0}   # captchas / human checks seen this run (for the summary)


# ==================== COLLEGE LIST ====================

def normalize_ig_handle(raw: str) -> str:
    """Turn '@handle', 'handle' or 'https://www.instagram.com/handle/?x=y' into 'handle'."""
    h = (raw or "").strip()
    if "instagram.com/" in h.lower():
        h = h.split("instagram.com/", 1)[-1]
        h = h.split("?", 1)[0].split("#", 1)[0]
        h = h.strip("/").split("/")[0]
    return h.lstrip("@").strip().lower()


# 2026-12-27 (user): handles that look run by students (memes, fun reels) instead of a proper social media team are
# BLOCKED for every campaign. One handle per line; "#" starts a note. Added by hand or automatically when a post
# fails the serious-post check for meme / fun reasons (block_handle()).
BLOCKED_HANDLES_FILE = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "data", "blocked_handles.txt")


def load_blocked_handles() -> set:
    try:
        with open(BLOCKED_HANDLES_FILE, encoding="utf-8") as f:
            return {normalize_ig_handle(ln.split("#", 1)[0]) for ln in f if ln.split("#", 1)[0].strip()}
    except FileNotFoundError:
        return set()


def block_handle(handle: str, reason: str) -> bool:
    """Add a handle to blocked_handles.txt (once). Never raises. True when newly added."""
    h = normalize_ig_handle(handle)
    if not h or h in load_blocked_handles():
        return False
    try:
        with open(BLOCKED_HANDLES_FILE, "a", encoding="utf-8") as f:
            f.write(f"{h}  # {time.strftime('%Y-%m-%d')} auto: {reason[:120]}\n")
        logger.info(f"  ⛔ @{h} added to the blocked handles (no more comments in any campaign): {reason[:80]}")
        return True
    except Exception as e:
        logger.warning(f"  ⚠  could not block @{h}: {e}")
        return False


def load_colleges(csv_path=COLLEGES_CSV):
    """
    Read the college list CSV. Returns a list of dicts:
    {'college_name', 'handle', 'city', 'profile_url'} — inactive / blank / duplicate handles are dropped.
    """
    if not os.path.exists(csv_path):
        logger.error(f"❌ College CSV not found: {csv_path}")
        return []

    try:
        f_csv = open(csv_path, 'r', encoding='utf-8-sig')
        f_csv.read()  # trigger decode error if any
        f_csv.seek(0)
    except UnicodeDecodeError:
        f_csv.close()
        f_csv = open(csv_path, 'r', encoding='cp1252')

    colleges, seen = [], set()
    blocked = load_blocked_handles()
    dropped = {"inactive": 0, "not primary": 0, "low match score": 0, "no handle": 0, "duplicate handle": 0,
               "blocked (student-run)": 0}
    with f_csv as f:
        reader = csv.DictReader(f)
        for row in reader:
            row = {(k or "").strip().lower(): (v or "").strip() for k, v in row.items()}
            if row.get("active", "").lower() in ("no", "n", "0", "false"):
                dropped["inactive"] += 1
                continue
            if CSV_PRIMARY_ONLY and "is_primary" in row and row["is_primary"] not in ("1", "true", "yes", "y"):
                dropped["not primary"] += 1
                continue
            if CSV_MIN_MATCH_SCORE > 0 and row.get("match_score"):
                try:
                    if float(row["match_score"]) < CSV_MIN_MATCH_SCORE:
                        dropped["low match score"] += 1
                        continue
                except ValueError:
                    pass
            handle = normalize_ig_handle(row.get("instagram_handle", "") or row.get("instagram_url", ""))
            if not handle:
                dropped["no handle"] += 1
                continue
            if handle in seen:
                dropped["duplicate handle"] += 1
                continue
            if handle in blocked:
                dropped["blocked (student-run)"] += 1
                continue
            seen.add(handle)
            colleges.append({
                "college_name": " ".join(row.get("college_name", "").split()) or handle,
                "handle": handle,
                "city": ", ".join(x for x in (row.get("city") or row.get("district", ""), row.get("state", "")) if x),
                "profile_url": f"{INSTAGRAM_HOME}{handle}/",
            })

    logger.info(f"  📄 Loaded {len(colleges)} college handle(s) from {csv_path}")
    filters = ", ".join(f"{k}: {v}" for k, v in dropped.items() if v)
    if filters:
        logger.info(f"  📄 Rows filtered out — {filters} "
                    f"(primary_handles_only={CSV_PRIMARY_ONLY}, min_match_score={CSV_MIN_MATCH_SCORE})")
    return colleges


# ==================== BROWSER (Brave / Edge) ====================

def speak_text(text: str) -> None:
    """Uses Windows built-in SpeechSynthesizer via PowerShell (Mac: `say`) to speak text asynchronously in background."""
    if IS_MAC:
        mac_ff.speak(text)
        return
    safe_text = text.replace("'", "''")
    ps_cmd = (
        f"Add-Type -AssemblyName System.Speech; "
        f"$s = New-Object System.Speech.Synthesis.SpeechSynthesizer; "
        f"$s.Speak('{safe_text}')"
    )
    try:
        subprocess.Popen(["powershell", "-NoProfile", "-Command", ps_cmd], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    except Exception:
        pass


def _browser_exe():
    for path in BROWSER_EXE_CANDIDATES:
        if path and os.path.exists(path):
            return path
    return None


def browser_port_open():
    if USE_FIREFOX:
        return mac_ff.marionette_port_open(BROWSER_DEBUG_PORT)
    try:
        with socket.create_connection(("127.0.0.1", BROWSER_DEBUG_PORT), timeout=2):
            return True
    except Exception:
        return False


def _automation_browser_pids(main_only=False):
    """PIDs of browser processes started with this suite's profile (never the user's personal Brave / Edge)."""
    if IS_MAC:
        return []   # Windows-only (UI Automation 'Save password?' bubble); Mac Firefox profile has password saving off
    profile = os.path.basename(BROWSER_PROFILE_DIR)
    ps_filter = f"$_.CommandLine -like '*{profile}*'"
    if main_only:
        ps_filter += " -and $_.CommandLine -notlike '*--type=*'"
    try:
        result = subprocess.run(
            ["powershell", "-NoProfile", "-Command",
             f"Get-CimInstance Win32_Process -Filter \"Name='{BROWSER_PROCESS}'\" | "
             f"Where-Object {{ {ps_filter} }} | Select-Object -ExpandProperty ProcessId"],
            capture_output=True, text=True, timeout=15, encoding="utf-8", errors="replace"
        )
        return [p for p in result.stdout.split() if p.isdigit()]
    except Exception:
        return []


def launch_browser(start_url=INSTAGRAM_HOME):
    """Start the browser normally with remote debugging on its own profile. Returns True when the port is up."""
    if browser_port_open():
        return True
    if USE_FIREFOX:
        if mac_ff.port_in_use_by_other(BROWSER_DEBUG_PORT):
            logger.error(f"  ❌ Port {BROWSER_DEBUG_PORT} is used by another program (not this project's Firefox).")
            return False
        return mac_ff.launch_profile(BROWSER_PROFILE_DIR, BROWSER_DEBUG_PORT, start_url)
    browser_exe = _browser_exe()
    if not browser_exe:
        logger.error(f"  ❌ {BROWSER_NAME} not found in: {BROWSER_EXE_CANDIDATES}")
        return False
    os.makedirs(BROWSER_PROFILE_DIR, exist_ok=True)
    logger.info(f"  🚀 Launching {BROWSER_NAME} with remote debugging on port {BROWSER_DEBUG_PORT}...")
    # 2026-12-16: profile on the internal disk - keep the cache small (50 MB); cleanup_bot_browser_cache.sh empties it
    subprocess.Popen([browser_exe, f"--remote-debugging-port={BROWSER_DEBUG_PORT}", "--no-first-run",
                      "--disk-cache-size=52428800", "--media-cache-size=10485760",
                      "--no-default-browser-check", f"--user-data-dir={BROWSER_PROFILE_DIR}", start_url])
    for _ in range(15):
        time.sleep(2)
        if browser_port_open():
            logger.info(f"  ✅ {BROWSER_NAME} remote debugging port is up")
            return True
    logger.error(f"  ❌ {BROWSER_NAME} remote debugging port {BROWSER_DEBUG_PORT} not reachable after launch.")
    return False



def _ensure_open_tab():
    """A browser left running after close_browser() has no tab, and the driver cannot attach to a browser
    with no pages ("unable to discover open pages", seen 2026-12-10). Open one blank tab via DevTools (local only)."""
    import json as _json
    import urllib.request as _rq
    base = f"http://127.0.0.1:{BROWSER_DEBUG_PORT}/json"
    try:
        with _rq.urlopen(base + "/list", timeout=5) as r:
            if any(t.get("type") == "page" for t in _json.loads(r.read().decode() or "[]")):
                return
        _rq.urlopen(_rq.Request(base + "/new?about:blank", method="PUT"), timeout=5).close()
        logger.info(f"  … {BROWSER_NAME} had no open tab - opened a blank one")
        time.sleep(1.5)
    except Exception:
        pass

def connect_to_browser():
    """
    Attach Selenium to the suite's browser (own profile in BROWSER_PROFILE_DIR, remote debugging port BROWSER_DEBUG_PORT).
    The browser is always started as a normal browser (here or by the .bat) — a browser started by Selenium
    itself is flagged as automated. Returns a WebDriver instance, or None on failure.
    """
    if not launch_browser():
        return None
    if USE_FIREFOX:
        mac_ff.focus_firefox()
        return mac_ff.attach(BROWSER_DEBUG_PORT)
    _exe = _browser_exe() or ""
    use_edge = ("Edge" in _exe) if IS_MAC else (BROWSER_KEY == "edge")   # Mac: by the browser actually used (Brave -> Chrome driver)
    options = EdgeOptions() if use_edge else Options()
    options.binary_location = _browser_exe()   # lets Selenium Manager pick the driver matching the browser's Chromium
    options.debugger_address = f"127.0.0.1:{BROWSER_DEBUG_PORT}"
    for attempt in range(1, 4):   # a just-started browser opens the port before DevTools is ready
        _ensure_open_tab()
        try:
            driver = webdriver.Edge(options=options) if use_edge else webdriver.Chrome(options=options)
            driver.set_page_load_timeout(60)
            logger.info(f"  ✓ Attached to {BROWSER_NAME} on port {BROWSER_DEBUG_PORT}")
            return driver
        except Exception as e:
            if attempt == 3:
                logger.error(f"  ❌ Failed to attach to {BROWSER_NAME} on port {BROWSER_DEBUG_PORT}: {e}")
                return None
            logger.info(f"  … {BROWSER_NAME} not ready yet (attempt {attempt}/3) - waiting 6s")
            time.sleep(6)


_SAVE_PASSWORD_PS = r"""
Add-Type -AssemblyName UIAutomationClient, UIAutomationTypes
$A = [System.Windows.Automation.AutomationElement]
$scope = [System.Windows.Automation.TreeScope]
$browserPids = @(__PIDS__)
foreach ($browserPid in $browserPids) {
  $wins = $A::RootElement.FindAll($scope::Children,
    (New-Object System.Windows.Automation.PropertyCondition($A::ProcessIdProperty, [int]$browserPid)))
  foreach ($w in $wins) {
    foreach ($pair in @(@('Save password?', 'Save'), @('Update password?', 'Update'))) {
      $title = $w.FindFirst($scope::Descendants,
        (New-Object System.Windows.Automation.PropertyCondition($A::NameProperty, $pair[0])))
      if (-not $title) { continue }
      $btnCond = New-Object System.Windows.Automation.AndCondition(
        (New-Object System.Windows.Automation.PropertyCondition($A::ControlTypeProperty, [System.Windows.Automation.ControlType]::Button)),
        (New-Object System.Windows.Automation.PropertyCondition($A::NameProperty, $pair[1])))
      $btn = $w.FindFirst($scope::Descendants, $btnCond)
      if ($btn) {
        $btn.GetCurrentPattern([System.Windows.Automation.InvokePattern]::Pattern).Invoke()
        Write-Output "CLICKED $($pair[1])"
        exit
      }
    }
  }
}
Write-Output "NONE"
"""


def browser_click_save_password() -> bool:
    """
    Click 'Save' on the browser's native 'Save password?' bubble (browser UI, not reachable from Selenium).
    Uses Windows UI Automation on the suite's browser process only. Returns True if a button was clicked.
    """
    pids = _automation_browser_pids(main_only=True)
    if not pids:
        return False
    try:
        result = subprocess.run(
            ["powershell", "-NoProfile", "-Command", _SAVE_PASSWORD_PS.replace("__PIDS__", ",".join(pids))],
            capture_output=True, text=True, timeout=30, encoding="utf-8", errors="replace"
        )
        out = (result.stdout or "").strip()
        if out.startswith("CLICKED"):
            logger.info(f"  🔑 {BROWSER_NAME} password prompt: clicked '{out.split(' ', 1)[-1]}'")
            return True
    except Exception as e:
        logger.debug(f"  browser_click_save_password error: {e}")
    return False


def is_instagram_onetap_page(driver) -> bool:
    try:
        return "/accounts/onetap" in (driver.current_url or "").lower()
    except Exception:
        return False


def ig_click_save_login_info(driver, wait_seconds=0) -> bool:
    """
    Instagram's own 'Save your login info?' (/accounts/onetap/ page or dialog) — click 'Save info'
    so the session is remembered. Polls up to wait_seconds for the button to render.
    """
    xpath = ("//*[(self::button or @role='button') and "
             "translate(normalize-space(.), 'SAVEINFO', 'saveinfo')='save info']")
    deadline = time.time() + wait_seconds
    while True:
        try:
            for btn in driver.find_elements(By.XPATH, xpath):
                if btn.is_displayed():
                    click_pause()
                    try:
                        btn.click()
                    except Exception:
                        driver.execute_script("arguments[0].click();", btn)
                    logger.info("  💾 Instagram 'Save your login info?' — clicked Save info")
                    human_delay(3.0, 4.5)
                    return True
        except Exception:
            pass
        if time.time() >= deadline:
            return False
        time.sleep(1)


def handle_post_login_prompts(driver, settle_seconds=20):
    """
    Accept prompts that appear right after a login: browser 'Save password?' bubble and
    Instagram 'Save your login info?' (onetap page shows up a few seconds after the sessionid cookie is set).
    """
    deadline = time.time() + settle_seconds
    quiet_checks = 0
    while time.time() < deadline:
        on_onetap = is_instagram_onetap_page(driver)
        clicked = browser_click_save_password()
        clicked = ig_click_save_login_info(driver, wait_seconds=10 if on_onetap else 0) or clicked
        if on_onetap and not clicked:
            logger.warning("  ⚠️  On 'Save your login info?' page but Save info button not found")
        quiet_checks = 0 if (clicked or on_onetap) else quiet_checks + 1
        if quiet_checks >= 3:
            break
        time.sleep(2)


def is_instagram_human_check(driver) -> bool:
    """Captcha / 'confirm you're human' / suspicious-login challenge pages."""
    try:
        url = (driver.current_url or "").lower()
        if any(x in url for x in ("/challenge", "auth_platform", "recaptcha", "/checkpoint")):
            return True
        if driver.find_elements(By.XPATH, "//iframe[contains(@src,'recaptcha') or contains(@src,'captcha')]"):
            return True
        body = (driver.find_element(By.TAG_NAME, "body").text or "").lower()
        return any(x in body for x in ("confirm you're human", "confirm that you're human", "help us confirm it's you"))
    except Exception:
        return False


def is_instagram_logged_in(driver) -> bool:
    """Logged in when the Instagram 'sessionid' cookie is present (must be on instagram.com)."""
    try:
        return bool(driver.get_cookie("sessionid"))
    except Exception:
        return False


def wait_for_human_check(driver) -> bool:
    """Captchas are never solved automatically — alert the user and wait for them to solve it in the browser window."""
    if not is_instagram_human_check(driver):
        return True
    HUMAN_CHECKS["count"] += 1
    logger.warning(f"  🤖 Instagram human check detected ({driver.current_url[:80]}) — please solve it in the "
                   f"{BROWSER_NAME} window (waiting up to {HUMAN_CHECK_WAIT_SECONDS}s)")
    speak_text(f"Instagram needs a human check. Please solve it in the {BROWSER_NAME} window.")
    deadline = time.time() + HUMAN_CHECK_WAIT_SECONDS
    while time.time() < deadline:
        time.sleep(5)
        browser_click_save_password()
        if not is_instagram_human_check(driver):
            logger.info("  ✅ Human check cleared")
            human_delay(3.0, 5.0)
            return True
    logger.error("  ❌ Human check was not solved in time")
    return False


def ensure_instagram_session(driver) -> bool:
    """
    Make sure the attached browser is logged in to Instagram:
    clears any human check (manual), waits for a manual login if the session is missing,
    and accepts the browser 'Save password?' and Instagram 'Save login info' prompts along the way.
    """
    logger.info("\n🔐 Verifying Instagram session...")
    try:
        if "instagram.com" not in (driver.current_url or ""):
            open_page(driver, INSTAGRAM_HOME, "session check")
            human_delay(4.0, 6.0)
    except Exception as e:
        logger.warning(f"  ⚠️  Could not open Instagram: {e}")

    if not wait_for_human_check(driver):
        return False

    if not is_instagram_logged_in(driver):
        logger.warning(f"  🔑 Not logged in — please log in to Instagram in the {BROWSER_NAME} window "
                       f"(waiting up to {LOGIN_WAIT_SECONDS}s). The login is kept in "
                       f"{os.path.basename(BROWSER_PROFILE_DIR)} for later runs.")
        speak_text(f"Please log in to Instagram in the {BROWSER_NAME} window.")
        deadline = time.time() + LOGIN_WAIT_SECONDS
        while time.time() < deadline and not is_instagram_logged_in(driver):
            time.sleep(5)
            browser_click_save_password()
            ig_click_save_login_info(driver)
            if is_instagram_human_check(driver) and not wait_for_human_check(driver):
                return False
        if not is_instagram_logged_in(driver):
            logger.error("❌ Instagram login not completed in time.")
            return False
        logger.info("  ✅ Logged in")
        human_delay(3.0, 5.0)

    handle_post_login_prompts(driver)

    logger.info(f"  ✓ Session OK — current page: {driver.current_url[:80]}")
    return True


def get_logged_in_username(driver):
    """Read the logged-in handle from the 'Profile' link in Instagram's side navigation. Returns '' if not found."""
    try:
        handle = driver.execute_script("""
            const skip = new Set(['explore', 'reels', 'direct', 'accounts', 'p', 'reel', 'stories']);
            for (const a of document.querySelectorAll('a[href]')) {
                const txt = (a.innerText || '').trim().toLowerCase();
                const img = a.querySelector('img[alt*="profile picture"]');
                if (txt !== 'profile' && !img) continue;
                const parts = (a.getAttribute('href') || '').split('/').filter(Boolean);
                if (parts.length === 1 && !skip.has(parts[0])) return parts[0];
            }
            return '';
        """)
        return (handle or "").lower()
    except Exception:
        return ""


def get_browser_for_task():
    """Launch/attach the suite's browser and make sure Instagram is logged in. Returns a driver or None."""
    driver = connect_to_browser()
    if not driver:
        return None
    if not ensure_instagram_session(driver):
        logger.error(f"  ❌ Instagram session not ready — leaving {BROWSER_NAME} open")
        try:
            driver.quit()
        except Exception:
            pass
        return None
    return driver


def close_extra_tabs(driver, keep: int = 1):
    """2026-12-21 (Sandeep, 8 GB Mac): the browser is closed hard at the end of a run, so on the next start Brave /
    Firefox restore every old tab (18 seen in the internsafar Brave). Keep `keep` tab(s), close the rest, at human
    pace. Returns how many were closed. Never raises."""
    closed = 0
    try:
        handles = list(driver.window_handles)
        for h in handles[keep:]:
            try:
                driver.switch_to.window(h)
                driver.close()
                closed += 1
                time.sleep(random.uniform(0.3, 0.8))
            except Exception:
                pass
        driver.switch_to.window(driver.window_handles[0])
        if closed:
            logger.info(f"  🧹 closed {closed} old tab(s) left from earlier runs (keeping {keep})")
    except Exception as e:
        logger.warning(f"  could not tidy tabs: {e}")
    return closed


def close_browser(driver, close_window=True):
    """
    Detach Selenium; with close_window=True also close the suite's browser.
    Only processes started with the suite's profile folder are terminated — the user's own Brave / Edge is untouched.
    """
    original_timeout = socket.getdefaulttimeout()
    socket.setdefaulttimeout(5.0)  # prevent hanging on dead driver sockets
    try:
        if driver is not None and close_window:
            try:
                for handle in list(driver.window_handles):
                    try:
                        driver.switch_to.window(handle)
                        driver.close()
                    except Exception:
                        pass
            except Exception:
                pass
        if driver is not None:
            try:
                driver.quit()
                logger.info("✓ Selenium session closed")
            except Exception as e:
                logger.warning(f"⚠️  driver.quit() failed: {e}")

        if not close_window:
            logger.info(f"✓ {BROWSER_NAME} left running")
            return

        if USE_FIREFOX:
            mac_ff.close_profile(BROWSER_PROFILE_DIR, BROWSER_DEBUG_PORT)   # only this project's Firefox profile
            logger.info("✓ Browser closed")
            return
        if IS_MAC:   # Mac Chromium lane (Edge): only the browser started with this project's profile folder
            subprocess.run(["pkill", "-f", f"--user-data-dir={BROWSER_PROFILE_DIR}"], capture_output=True)
            logger.info("✓ Browser closed")
            return
        time.sleep(2)
        pids = _automation_browser_pids(main_only=True)
        for pid in pids:
            try:
                subprocess.run(["taskkill", "/PID", pid, "/T", "/F"], capture_output=True, text=True, timeout=15)
                logger.info(f"✓ {BROWSER_NAME} process tree terminated (PID {pid})")
            except Exception as e:
                logger.warning(f"⚠️  taskkill failed: {e}")
        logger.info("✓ Browser closed")
    finally:
        socket.setdefaulttimeout(original_timeout)


def human_delay(min_s=HUMAN_DELAY_MIN, max_s=HUMAN_DELAY_MAX):
    time.sleep(random.uniform(min_s, max_s))


def send_report_email(summary_text, commented_count, log_path=None):
    # Kept as a no-op: Instagram College progress goes to ntfy only (no Gmail report).
    return
