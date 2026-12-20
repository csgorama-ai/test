# Zlinkedin_utils.py
import os
import time
import random
import ctypes
import winsound
import subprocess
import smtplib
from email.mime.multipart import MIMEMultipart
from email.mime.text import MIMEText
from email.mime.base import MIMEBase
from email import encoders
from datetime import datetime
from ctypes import wintypes

try:
    import pygetwindow as gw
    PYGETWINDOW_AVAILABLE = True
except ImportError:
    PYGETWINDOW_AVAILABLE = False

import re
import pyautogui

from selenium import webdriver
from selenium.webdriver.firefox.options import Options
from selenium.webdriver.common.by import By
from selenium.webdriver.common.keys import Keys
from selenium.webdriver.common.action_chains import ActionChains
from webdriver_manager.firefox import GeckoDriverManager
from selenium.webdriver.firefox.service import Service

from Zlinkedin_config import (
    logger, MARIONETTE_PORT, SUITE_LOG, SCRIPT_DIR, HUMAN_DELAY_MIN, HUMAN_DELAY_MAX,
    LEGAL_TOPICS, SCROLL_PX, VISUAL_POST_AVAILABLE, _TOTAL_TASKS_TO_RUN, log_current_progress
)
from Zlinkedin_db import init_comments_db
from Zlinkedin_prompts import suite_nvidia_chat

_WM_CLOSE = 0x0010

def speak_text(text: str) -> None:
    """Uses Windows built-in SpeechSynthesizer via PowerShell to speak text asynchronously in background."""
    import subprocess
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

# ==================== LOGGING ====================

def _hwnd_alive(hwnd) -> bool:
    try:
        return bool(hwnd) and bool(ctypes.windll.user32.IsWindow(hwnd))
    except Exception:
        return False


def _pid_for_hwnd(hwnd) -> int | None:
    try:
        pid = wintypes.DWORD()
        ctypes.windll.user32.GetWindowThreadProcessId(hwnd, ctypes.byref(pid))
        return int(pid.value) if pid.value else None
    except Exception:
        return None


def close_browser(driver, browser_win=None):
    """Close Firefox after the suite finishes.

    With --connect-existing, driver.quit() only drops the automation session;
    the Firefox window often stays open. We also send WM_CLOSE and, if needed,
    terminate the window's process tree.
    """
    import socket
    original_timeout = socket.getdefaulttimeout()
    socket.setdefaulttimeout(5.0)  # prevent hanging on dead driver sockets
    closed = False

    try:
        if driver is not None:
            try:
                for handle in list(driver.window_handles):
                    try:
                        driver.switch_to.window(handle)
                        driver.close()
                    except Exception:
                        pass
            except Exception:
                pass
            try:
                driver.quit()
                logger.info("✓ Selenium session closed")
            except Exception as e:
                logger.warning(f"⚠️  driver.quit() failed: {e}")
                try:
                    driver.service.stop()
                    logger.info("✓ geckodriver service stopped")
                except Exception as stop_err:
                    logger.warning(f"⚠️  Could not stop geckodriver service: {stop_err}")

        hwnd = getattr(browser_win, "_hWnd", None) if browser_win else None
        if hwnd and _hwnd_alive(hwnd):
            try:
                ctypes.windll.user32.PostMessageW(hwnd, _WM_CLOSE, 0, 0)
                logger.info("  Sent close signal to Firefox window")
            except Exception as e:
                logger.warning(f"⚠️  Could not send close signal to window: {e}")
            for _ in range(10):
                time.sleep(0.5)
                if not _hwnd_alive(hwnd):
                    closed = True
                    break

        if hwnd and _hwnd_alive(hwnd):
            pid = _pid_for_hwnd(hwnd)
            if pid:
                try:
                    result = subprocess.run(
                        ["taskkill", "/PID", str(pid), "/T", "/F"],
                        capture_output=True,
                        text=True,
                        timeout=15,
                    )
                    if result.returncode == 0:
                        logger.info(f"✓ Firefox process tree terminated (PID {pid})")
                        closed = True
                    else:
                        err = (result.stderr or result.stdout or "").strip()
                        logger.warning(f"⚠️  taskkill PID {pid} failed: {err}")
                except Exception as e:
                    logger.warning(f"⚠️  taskkill failed: {e}")
            time.sleep(0.5)
            if not _hwnd_alive(hwnd):
                closed = True
        elif hwnd:
            closed = True

        if closed:
            logger.info("✓ Browser closed")
        elif driver is None and not hwnd:
            pass
        else:
            logger.warning("⚠️  Browser may still be open — close Firefox manually if needed")
    finally:
        socket.setdefaulttimeout(original_timeout)


def is_fatal_driver_error(driver, exception) -> bool:
    """Check if the exception or driver state indicates a fatal session failure."""
    if not driver:
        return True
    ex_msg = str(exception).lower()
    fatal_indicators = [
        "invalid session id",
        "no such session",
        "session not created",
        "failed to establish a new connection",
        "connection refused",
        "broken pipe",
        "max retries exceeded",
        "read timed out",
        "unreachablebrowsersexception",
        "webdriverexception"
    ]
    if any(ind in ex_msg for ind in fatal_indicators):
        return True
    try:
        driver.current_url
        return False
    except Exception:
        return True


def get_browser_for_task(browser_mode: str):
    """
    Ensure Firefox is running with Marionette enabled, find the window,
    bring it to front, connect Selenium, and verify the session.
    Returns (driver, browser_win) or (None, None).
    """
    # 1. Detect if Firefox is running
    ff_pids = []
    try:
        pid_result = subprocess.run(
            ["powershell", "-Command",
             "Get-Process firefox -ErrorAction SilentlyContinue | Select-Object -ExpandProperty Id"],
            capture_output=True, text=True, timeout=10
        )
        ff_pids = [p for p in pid_result.stdout.strip().split() if p]
    except Exception:
        pass

    marionette_ready = bool(detect_marionette_port())

    if ff_pids and not marionette_ready:
        logger.info("  ⏳ Firefox is running but Marionette port is not yet reachable. Waiting for startup...")
        for attempt in range(6):
            time.sleep(3)
            marionette_ready = bool(detect_marionette_port())
            if marionette_ready:
                logger.info("  ✅ Marionette connected!")
                break

    # If still not ready, or not running, launch it
    if not ff_pids or not marionette_ready:
        if ff_pids:
            logger.warning("  ⚠️  Firefox is running but Marionette is not reachable. Killing existing instances to relaunch...")
            try:
                subprocess.run(["taskkill", "/IM", "firefox.exe", "/F"], capture_output=True)
                time.sleep(2)
            except Exception as e:
                logger.error(f"  ❌ Failed to kill firefox: {e}")
        
        # Auto-launch Firefox with --marionette
        ff_exe = r"C:\Program Files\Mozilla Firefox\firefox.exe"
        if not os.path.exists(ff_exe):
            ff_exe = r"C:\Program Files (x86)\Mozilla Firefox\firefox.exe"
        
        if os.path.exists(ff_exe):
            logger.info(f"  🚀 Launching Firefox with --marionette...")
            url = "https://www.linkedin.com" if browser_mode == "linkedin" else "https://www.instagram.com"
            subprocess.Popen([ff_exe, "--marionette", url])
            logger.info("  ⏳ Waiting 12 seconds for Firefox to start...")
            time.sleep(12)
            marionette_ready = bool(detect_marionette_port())
            if not marionette_ready:
                logger.info("  ⏳ Marionette not yet detected — giving it more time...")
                time.sleep(8)
                marionette_ready = bool(detect_marionette_port())
        else:
            logger.error(f"  ❌ Firefox not found at '{ff_exe}'. Cannot auto-launch.")
            return None, None

    if not marionette_ready:
        logger.error("  ❌ Marionette port not reachable after launch.")
        return None, None

    # Find window
    browser_win, win_mode = find_suite_browser_window()
    if not browser_win:
        time.sleep(2)
        browser_win, win_mode = find_suite_browser_window()
        
    if not browser_win:
        logger.warning("  ⚠️ No Firefox window with 'LinkedIn' or 'Instagram' or 'firefox' in the title was found (proceeding in background mode).")

    # Bring to front
    if browser_win:
        bring_window_to_front(browser_win)

    # Attach Selenium
    logger.info(f"  🔌 Attaching Selenium to existing Firefox (Marionette port {MARIONETTE_PORT})...")
    driver = connect_to_existing_firefox(MARIONETTE_PORT)
    if not driver:
        logger.error("  ❌ Could not attach Selenium to the existing Firefox.")
        return None, None

    # Verify session
    if not verify_browser_session(driver, browser_mode):
        try:
            driver.quit()
        except Exception:
            pass
        return None, None

    return driver, browser_win


def get_task_subtask_limit(task_name):
    # Mapping task labels to their respective subtask limits/targets
    fallback_limits = {
        "Task 1: AI Comment (Advocate)": 8,
        "Task 6: AI Comment (TPO)": 8,
        "Task 8: AI Comment (Fundraise)": 8,
        "Task 11: AI Comment (Seed)": 4,
        "Task 2: Congratulate": 2,
        "Task 3: Likes": 2,
        "Task 4: Post (db)": 1,
        "Task 12: Post (India Startups)": 1,
        "Task 13: Post (EdTech Startups)": 1,
        "Task 14: AI Comment (EdTech)": 1,
        "Task 15: AI Comment (HR)": 1,
        "Task 16: AI Comment (Product/SaaS)": 1,
        "Task 17: AI Comment (AI/Tech)": 1,
        "Task 18: AI Comment (Marketing)": 1,
        "Task 19: AI Comment (Indian Startup)": 1,
        "Task 20: AI Comment (Venture Debt)": 1,
        "Task 21: AI Comment (Remote/Staffing/PM)": 6,
        "Task 22: AI Comment (India Startup Ecosystem)": 2,
        "Task 23: AI Comment (Angel/Founder Networks)": 2,
        "Task 24: AI Comment (UAE/Gulf Startup)": 2,
        "Task 25: AI Comment (Exit Founders)": 2,
        "Task 27: AI Comment (USA Startup Media)": 2,
        "Task 28: AI Comment (USA Accelerators)": 2,
        "Task 29: AI Comment (Top VC Firms)": 2,
        "Task 30: AI Comment (Founder Communities)": 2,
        "Task 31: AI Comment (Indian Founders in US)": 2,
        "Task 32: Propose Connection (Placement Coordinator IIT)": 8,
        "Task 33: AI Comment (Legal)": 2,
        "Task 34: AI Comment (Placement Coordinators)": 2,
        "Task 35: AI Comment (Suneel Agarwal Profile)": 1,
        "Task 36: Send Daily Legal Post Email": 1,
        "Task 37: AI Comment (JK Business School)": 1,
        "Task 38: AI Comment (HNI - Angel Investors)": 2,
        "Task 7: Instagram Like & Comment": 10
    }
    
    try:
        import json
        json_path = os.path.join(SCRIPT_DIR, "comments_limits.json")
        if os.path.exists(json_path):
            with open(json_path, "r", encoding="utf-8") as f:
                data = json.load(f)
            
            # Extract ID from "Task X:" or "TASK X:"
            m = re.match(r"(?:Task|TASK)\s+(\d+)", task_name)
            if m:
                task_id = m.group(1)
                if task_id in data:
                    val = data[task_id].get("max_comments_per_execution")
                    if val is not None:
                        return int(val)
    except Exception as e:
        logger.warning(f"⚠️ Error loading comments_limits.json: {e}")
        
    return fallback_limits.get(task_name, 1)



def run_isolated_task(_isolated_task_label_: str, run_flag: bool, browser_mode: str, task_fn, *args, **kwargs):
    """
    Runs a selected task in its own isolated browser session.
    Launches Firefox, connects Selenium, runs task_fn, and closes Firefox.
    Implements a fail-fast mechanism: if the browser connection/launch fails,
    or if a fatal driver error occurs, raises a RuntimeError to abort subsequent tasks.
    """
    global _COMPLETED_TASKS, _TOTAL_TASKS_TO_RUN
    if not run_flag:
        return None

    subtask_limit = get_task_subtask_limit(_isolated_task_label_)
    subtasks_before = _COMPLETED_TASKS

    # Print clean header
    logger.info("\n" + "=" * 60)
    logger.info(f"🚀 RUNNING: {_isolated_task_label_}")
    logger.info("=" * 60)
    log_current_progress()

    driver = None
    browser_win = None
    try:
        if browser_mode == "none":
            result = task_fn(*args, **kwargs)
            return result
        
        # 1. Get browser session
        driver, browser_win = get_browser_for_task(browser_mode)
        if not driver:
            msg = f"Fatal: Could not launch or connect Firefox for {_isolated_task_label_}."
            logger.error(f"❌ {msg}")
            raise RuntimeError(msg)

        # 2. Run the task function
        result = task_fn(driver, *args, **kwargs)
        return result
    except Exception as e:
        logger.error(f"❌ Error in {_isolated_task_label_}: {e}")
        # Check if it's a fatal driver/session error
        if browser_mode != "none" and driver and is_fatal_driver_error(driver, e):
            msg = f"Fatal: Browser connection/session crashed during {_isolated_task_label_}."
            logger.error(f"❌ {msg}")
            raise RuntimeError(msg) from e
        if "instagram" in _isolated_task_label_.lower():
            return (0, 0)
        return False
    finally:
        # 3. Clean up browser session
        if driver or browser_win:
            logger.info(f"🧹 Cleaning up and closing browser for {_isolated_task_label_}...")
            close_browser(driver, browser_win)
        
        completed_during_task = _COMPLETED_TASKS - subtasks_before
        shortfall = subtask_limit - completed_during_task
        if shortfall > 0:
            _COMPLETED_TASKS += shortfall
            
        log_current_progress(label=_isolated_task_label_)
        
        if _TOTAL_TASKS_TO_RUN > 0:
            percentage = int((_COMPLETED_TASKS / _TOTAL_TASKS_TO_RUN) * 100)
            speak_msg = f"{_COMPLETED_TASKS} out of {_TOTAL_TASKS_TO_RUN} subtasks completed. {percentage} percent complete."
        else:
            speak_msg = f"{_COMPLETED_TASKS} subtasks completed."
        
        speak_text(speak_msg)
        
        # Settle delay
        human_delay(1.5, 3.0)


def pause_before_exit(seconds=30):
    """
    Give the user time to read the console before the window closes.
    Counts down visibly; also accepts Enter to close immediately.
    """
    import threading
    closed = threading.Event()

    def _wait_for_enter():
        try:
            input()
        except Exception:
            pass
        closed.set()

    t = threading.Thread(target=_wait_for_enter, daemon=True)
    t.start()

    print(f"\n  ⏳ Window closes in {seconds}s — press Enter to close now...")
    for i in range(seconds, 0, -1):
        if closed.is_set():
            break
        print(f"\r  ⏳ Closing in {i:2d}s (press Enter to close now)... ", end="", flush=True)
        time.sleep(1)
    print()


def cleanup_leftover_browsers():
    """Find and close/kill any leftover Firefox browser windows that were opened/used by the suite."""
    try:
        browser_win, _ = find_suite_browser_window()
        if browser_win:
            logger.info("🧹 Closing remaining Firefox browser window...")
            close_browser(None, browser_win)
    except Exception as e:
        logger.warning(f"⚠️  Error during leftover browser cleanup: {e}")


def find_suite_browser_window():
    """
    Find a Firefox window for automation.
    Prefers a window whose title contains 'LinkedIn'; if none, accepts 'Instagram'.
    Requires 'firefox' in the title so File Explorer folders are never matched.
    Returns (window, mode) where mode is 'linkedin' or 'instagram', or (None, None).
    """
    if not PYGETWINDOW_AVAILABLE:
        logger.error("❌ pygetwindow is not installed.")
        logger.error("   Run:  pip install pygetwindow")
        return None, None
    try:
        all_wins = gw.getAllWindows()
        logger.info(f"  Scanning {len(all_wins)} open windows...")
        instagram_win = None
        firefox_fallback_win = None
        for win in all_wins:
            title = win.title or ""
            tl = title.lower()
            if "firefox" not in tl:
                continue
            if "linkedin" in tl:
                logger.info(f"  🔍 Found LinkedIn Firefox window: '{title}'")
                return win, "linkedin"
            if "instagram" in tl and instagram_win is None:
                instagram_win = win
            if firefox_fallback_win is None:
                firefox_fallback_win = win
        if instagram_win:
            title = instagram_win.title or ""
            logger.info(f"  🔍 LinkedIn not found — using Instagram Firefox window: '{title}'")
            return instagram_win, "instagram"
        if firefox_fallback_win:
            title = firefox_fallback_win.title or ""
            logger.info(f"  🔍 LinkedIn/Instagram not found in title — using fallback Firefox window: '{title}'")
            return firefox_fallback_win, "firefox"
        for win in all_wins:
            if win.title:
                logger.info(f"    Window: '{win.title}'")
    except Exception as e:
        logger.error(f"❌ pygetwindow scan failed: {e}")
    return None, None


def verify_browser_session(driver, browser_mode: str) -> bool:
    """Confirm the attached Firefox tab looks logged in for the chosen mode."""
    label = "LinkedIn" if browser_mode == "linkedin" else "Instagram"
    logger.info(f"\n🔐 Verifying {label} session...")
    try:
        cur_url = driver.current_url.lower()
    except Exception:
        cur_url = ""

    if browser_mode == "linkedin":
        if any(x in cur_url for x in ["login", "authwall", "signup", "checkpoint"]):
            logger.error("❌ The Firefox window is not logged in to LinkedIn.")
            logger.error("   Please log in at https://www.linkedin.com then run again.")
            return False
    else:
        if any(x in cur_url for x in ["accounts/login", "/login", "authwall", "challenge"]):
            logger.error("❌ The Firefox window is not logged in to Instagram.")
            logger.error("   Please log in at https://www.instagram.com then run again.")
            return False
        if "instagram.com" not in cur_url:
            logger.warning("  ⚠️  Active tab is not instagram.com — continuing (window title matched Instagram)")

    logger.info(f"  ✓ Session OK — current page: {driver.current_url[:80]}")
    return True


def bring_window_to_front(win):
    """
    Focus a window using the ctypes ALT-key trick (same approach as Z.py).
    This bypasses Windows' focus-steal prevention.
    """
    try:
        if win.isMinimized:
            win.restore()
            time.sleep(0.3)
        user32 = ctypes.windll.user32
        user32.keybd_event(0x12, 0, 0, 0)      # ALT key down
        time.sleep(0.05)
        user32.SetForegroundWindow(win._hWnd)
        time.sleep(0.05)
        user32.keybd_event(0x12, 0, 2, 0)      # ALT key up
        win.activate()
        time.sleep(1.0)
        logger.info("  ✅ LinkedIn window brought to front")
        return True
    except Exception as e:
        logger.warning(f"  ⚠️  Window focus warning: {e}")
        return False


def detect_marionette_port():
    """
    Ask Windows which port Firefox's Marionette server is actually listening on.
    Uses netstat to find Firefox.exe TCP LISTENING ports, then filters to known
    Marionette range (2000–65535) preferring 2828 if present.
    Returns an int port number, or None if not found.
    """
    try:
        result = subprocess.run(
            ["powershell", "-Command",
             "netstat -ano | Select-String 'LISTENING'"],
            capture_output=True, text=True, timeout=10, encoding="utf-8", errors="replace"
        )
        # Get Firefox PIDs
        pid_result = subprocess.run(
            ["powershell", "-Command",
             "Get-Process firefox -ErrorAction SilentlyContinue | Select-Object -ExpandProperty Id"],
            capture_output=True, text=True, timeout=10, encoding="utf-8", errors="replace"
        )
        firefox_pids = set(pid_result.stdout.strip().split())
        if not firefox_pids:
            logger.warning("  ⚠️  No Firefox process found via Get-Process")
            return None

        logger.info(f"  Firefox PIDs: {firefox_pids}")
        candidate_ports = []
        for line in result.stdout.splitlines():
            parts = line.strip().split()
            if len(parts) < 5:
                continue
            pid = parts[-1].strip()
            if pid not in firefox_pids:
                continue
            # Extract port from local address  (e.g.  0.0.0.0:2828  or  127.0.0.1:57655)
            addr = parts[1] if len(parts) >= 2 else ""
            if ":" in addr:
                try:
                    port_num = int(addr.rsplit(":", 1)[-1])
                    if 1024 <= port_num <= 65535:
                        candidate_ports.append(port_num)
                except ValueError:
                    pass

        if not candidate_ports:
            logger.warning("  ⚠️  No candidate Marionette ports found in netstat output")
            return None

        logger.info(f"  Firefox listening ports: {candidate_ports}")
        # Prefer 2828 if present, otherwise take the lowest port
        if 2828 in candidate_ports:
            return 2828
        # Marionette typically uses higher ephemeral ports; pick the smallest
        return sorted(candidate_ports)[0]
    except Exception as e:
        logger.warning(f"  ⚠️  Port auto-detect failed: {e}")
        return None


def connect_to_existing_firefox(port=MARIONETTE_PORT):
    """
    Attach Selenium to an already-running Firefox instance via
    geckodriver's --connect-existing flag.

    First tries the supplied port; if that fails, auto-detects the actual
    Marionette port Firefox is using via netstat and retries.

    Firefox MUST have been started with --marionette flag.
    Returns a WebDriver instance, or None on failure.
    """
    try:
        gecko = GeckoDriverManager().install()
    except Exception as e:
        logger.warning(f"  ⚠️ GeckoDriverManager().install() failed: {e}. Resolving from local cache...")
        import os
        import glob
        wdm_path = os.path.join(os.environ.get("USERPROFILE", "C:\\Users\\HP"), ".wdm")
        candidates = []
        if os.path.exists(wdm_path):
            candidates = sorted(
                glob.glob(os.path.join(wdm_path, "**", "geckodriver.exe"), recursive=True),
                key=os.path.getmtime,
                reverse=True
            )
        if candidates:
            gecko = candidates[0]
            logger.info(f"  ✓ Resolved local geckodriver from cache: {gecko}")
        else:
            gecko = "geckodriver"
            logger.warning("  ⚠️ No local geckodriver found in .wdm cache. Using 'geckodriver' in PATH.")

    def _try_connect(p):
        try:
            options = Options()
            options.set_preference("dom.webdriver.enabled", False)
            options.set_preference("useAutomationExtension", False)
            service = Service(
                gecko,
                service_args=['--marionette-port', str(p), '--connect-existing']
            )
            driver = webdriver.Firefox(service=service, options=options)
            driver.set_page_load_timeout(60)
            try:
                driver.execute_script(
                    "Object.defineProperty(navigator, 'webdriver', {get: () => undefined})"
                )
            except Exception:
                pass
            logger.info(f"  ✓ Attached to existing Firefox (port {p})")
            return driver
        except Exception as e:
            logger.warning(f"  ⚠️  connect on port {p} failed: {e}")
            return None

    # Attempt 1: use the configured port
    logger.info(f"  Trying port {port}...")
    driver = _try_connect(port)
    if driver:
        return driver

    # Attempt 2: auto-detect the actual port from netstat
    logger.info("  Auto-detecting Marionette port via netstat...")
    detected = detect_marionette_port()
    if detected and detected != port:
        logger.info(f"  Retrying with detected port {detected}...")
        driver = _try_connect(detected)
        if driver:
            return driver

    logger.warning("  ⚠️  All connection attempts failed")
    return None


# ==================== SHARED HELPERS ====================
def open_new_tab(driver, url=None):
    """Open a new browser tab, switch to it, optionally navigate to url."""
    driver.execute_script("window.open('about:blank', '_blank');")
    driver.switch_to.window(driver.window_handles[-1])
    if url:
        try:
            import Zlinkedin_config
            if Zlinkedin_config.CURRENT_RUNNING_TASK_LABEL:
                lbl = Zlinkedin_config.CURRENT_RUNNING_TASK_LABEL
                if lbl not in Zlinkedin_config.TASK_SEARCH_URLS:
                    Zlinkedin_config.TASK_SEARCH_URLS[lbl] = []
                if url not in Zlinkedin_config.TASK_SEARCH_URLS[lbl]:
                    Zlinkedin_config.TASK_SEARCH_URLS[lbl].append(url)
        except Exception:
            pass

        driver.get(url)
        human_delay(3.0, 5.0)


def js(driver, script, *args):
    try:
        return driver.execute_script(script, *args)
    except Exception as e:
        logger.debug(f"JS exec failed: {e}")
        return None


def human_delay(min_s=HUMAN_DELAY_MIN, max_s=HUMAN_DELAY_MAX):
    time.sleep(random.uniform(min_s, max_s))


def human_mouse_click(driver, element):
    """Move the OS cursor visibly to *element* then click it.
    Uses pyautogui for real screen-level movement so it looks human.
    Falls back to ActionChains → JS click if pyautogui is unavailable."""
    try:
        driver.execute_script("arguments[0].scrollIntoView({block:'center'});", element)
        human_delay(0.3, 0.6)

        if VISUAL_POST_AVAILABLE:
            # Element centre in viewport coordinates
            loc = driver.execute_script("""
                var b = arguments[0].getBoundingClientRect();
                return {x: Math.round(b.left + b.width/2),
                        y: Math.round(b.top  + b.height/2)};
            """, element)
            # Browser window position and chrome (toolbar) height
            win_x    = driver.execute_script("return window.screenX;")
            win_y    = driver.execute_script("return window.screenY;")
            outer_h  = driver.execute_script("return window.outerHeight;")
            inner_h  = driver.execute_script("return window.innerHeight;")
            toolbar_h = outer_h - inner_h
            # Apply Windows DPI scaling so pyautogui lands in the right place
            try:
                hdc = ctypes.windll.user32.GetDC(0)
                dpi = ctypes.windll.gdi32.GetDeviceCaps(hdc, 88)  # LOGPIXELSX
                ctypes.windll.user32.ReleaseDC(0, hdc)
                scale = dpi / 96.0
            except Exception:
                scale = 1.0
            screen_x = int((win_x + loc['x']) * scale)
            screen_y = int((win_y + toolbar_h + loc['y']) * scale)
            # Smooth arc: move cursor visibly (for human appearance only)
            mid_x = screen_x + random.randint(-80, 80)
            mid_y = screen_y + random.randint(-60, 60)
            pyautogui.moveTo(mid_x, mid_y,
                             duration=random.uniform(0.25, 0.45),
                             tween=pyautogui.easeInOutQuad)
            human_delay(0.05, 0.15)
            pyautogui.moveTo(screen_x, screen_y,
                             duration=random.uniform(0.3, 0.6),
                             tween=pyautogui.easeInOutQuad)
            human_delay(0.15, 0.35)
        # Always use ActionChains for the actual click — reliable regardless of DPI
        ActionChains(driver)\
            .move_to_element(element)\
            .pause(random.uniform(0.1, 0.2))\
            .click()\
            .perform()
    except Exception as e:
        logger.debug(f"human_mouse_click fallback: {e}")
        try:
            ActionChains(driver).move_to_element(element).click().perform()
        except Exception:
            driver.execute_script("arguments[0].click();", element)


def scroll_down(driver, px=SCROLL_PX):
    driver.execute_script(f"window.scrollBy({{top: {px}, left: 0, behavior: 'smooth'}});")
    human_delay(0.8, 1.5)   # wait for smooth scroll animation to finish


def log_page_diagnostic(driver):
    logger.info(f"  URL  : {driver.current_url}")
    logger.info(f"  Title: {driver.title}")
    try:
        from Zlinkedin_config import JS_DIAGNOSTIC
        diag = driver.execute_script(JS_DIAGNOSTIC)
        logger.info(f"  Diagnostic: {diag}")
    except Exception as e:
        logger.debug(f"  Diagnostic error: {e}")


def save_debug_html(driver, filename):
    try:
        p = os.path.join(SCRIPT_DIR, filename)
        with open(p, "w", encoding="utf-8") as f:
            f.write(driver.page_source)
        logger.info(f"  🔍 Debug HTML: {p}")
    except Exception:
        pass


def beep_success(extra_tone=False):
    """3-tone success beep. Optional 4th tone for extra confirmation."""
    try:
        winsound.Beep(800,  400)
        winsound.Beep(1200, 400)
        winsound.Beep(1600, 800)
        if extra_tone:
            winsound.Beep(2000, 400)
    except Exception:
        pass


# ==================== CLIPBOARD HELPERS ====================
def _read_clipboard():
    try:
        result = subprocess.run(
            ["powershell", "-Command", "Get-Clipboard"],
            capture_output=True, text=True, timeout=5, encoding="utf-8", errors="replace"
        )
        return (result.stdout or "").strip()
    except Exception:
        return ""


def _write_clipboard(text: str) -> bool:
    try:
        user32   = ctypes.windll.user32
        kernel32 = ctypes.windll.kernel32
        user32.OpenClipboard.argtypes   = [wintypes.HWND];  user32.OpenClipboard.restype   = wintypes.BOOL
        user32.EmptyClipboard.argtypes  = [];                user32.EmptyClipboard.restype  = wintypes.BOOL
        user32.SetClipboardData.argtypes = [wintypes.UINT, wintypes.HANDLE]; user32.SetClipboardData.restype = wintypes.HANDLE
        user32.CloseClipboard.argtypes  = [];                user32.CloseClipboard.restype  = wintypes.BOOL
        kernel32.GlobalAlloc.argtypes   = [wintypes.UINT, ctypes.c_size_t]; kernel32.GlobalAlloc.restype = wintypes.HGLOBAL
        kernel32.GlobalLock.argtypes    = [wintypes.HGLOBAL]; kernel32.GlobalLock.restype  = wintypes.LPVOID
        kernel32.GlobalUnlock.argtypes  = [wintypes.HGLOBAL]; kernel32.GlobalUnlock.restype = wintypes.BOOL

        if not user32.OpenClipboard(0):
            return False
        user32.EmptyClipboard()
        encoded   = text.encode('utf-16le') + b'\0\0'
        hMem      = kernel32.GlobalAlloc(0x0002, len(encoded))
        pMem      = kernel32.GlobalLock(hMem)
        ctypes.memmove(pMem, encoded, len(encoded))
        kernel32.GlobalUnlock(hMem)
        user32.SetClipboardData(13, wintypes.HANDLE(hMem))
        user32.CloseClipboard()
        return True
    except Exception as e:
        logger.warning(f"  ⚠️  Clipboard write error: {e}")
        try:
            ctypes.windll.user32.CloseClipboard()
        except Exception:
            pass
        return False


# ==================== COMMENT BOX HELPERS (shared by Tasks 1 & 2) ====================
def open_comments(driver, post):
    """
    Open the LinkedIn comment editor on the current post page.
    Handles both search-result cards and single-post permalink pages.
    """
    def _find_visible_comment_box():
        """Return a visible, focusable comment editor div, or None."""
        for sel in [
            'div[contenteditable="true"][aria-label*="comment" i]',
            'div[contenteditable="true"][data-placeholder*="comment" i]',
            'div[contenteditable="true"][aria-label*="Add a comment" i]',
            'div[role="textbox"][aria-label*="comment" i]',
            'div[contenteditable="true"]',
            'div[role="textbox"]',
        ]:
            try:
                for box in driver.find_elements(By.CSS_SELECTOR, sel):
                    if not box.is_displayed():
                        continue
                    label = (box.get_attribute("aria-label") or "").lower()
                    ph    = (box.get_attribute("data-placeholder") or "").lower()
                    # On permalink pages the box has aria-label but no "comment" keyword —
                    # accept any visible contenteditable that is inside a comments section
                    if "comment" in label or "comment" in ph or "add a comment" in label:
                        return box
            except Exception:
                pass
        return None

    def _comments_disabled():
        """Return True if LinkedIn has disabled comments on this post."""
        try:
            # Text indicator in the page body
            page_text = driver.find_element(By.TAG_NAME, "body").text.lower()
            if "comments have been turned off" in page_text:
                return True
        except Exception:
            pass
        try:
            # Comment button may carry aria-disabled="true" or disabled attr
            for btn in driver.find_elements(By.CSS_SELECTOR,
                    "button[aria-label*='comment' i], button[aria-label*='Comment' i]"):
                if btn.is_displayed():
                    if (btn.get_attribute("aria-disabled") == "true" or
                            btn.get_attribute("disabled") is not None):
                        return True
        except Exception:
            pass
        return False

    try:
        # ── Pre-check: are comments disabled on this post? ───────────────────
        if _comments_disabled():
            logger.warning("  🚫 Comments are turned off on this post — skipping")
            return False

        # ── Phase 1: comment box already in DOM? ─────────────────────────────
        box = _find_visible_comment_box()
        if box:
            logger.info("  ✅ Comment box already visible — focusing")
            driver.execute_script("arguments[0].scrollIntoView({block:'center'});", box)
            human_delay(0.5, 1.0)
            driver.execute_script("arguments[0].click(); arguments[0].focus();", box)
            human_delay(0.8, 1.2)
            return True

        # ── Phase 2: scroll down to load comment section ──────────────────────
        # On post permalink pages the comment section is below the fold
        for scroll_step in range(4):
            driver.execute_script(
                f"window.scrollBy({{top: {random.randint(500, 900)}, left: 0, behavior: 'smooth'}});"
            )
            human_delay(1.2, 2.0)
            box = _find_visible_comment_box()
            if box:
                logger.info(f"  ✅ Comment box appeared after scroll step {scroll_step+1}")
                driver.execute_script("arguments[0].scrollIntoView({block:'center'});", box)
                human_delay(0.5, 1.0)
                driver.execute_script("arguments[0].click(); arguments[0].focus();", box)
                human_delay(0.8, 1.2)
                return True

        # ── Phase 3: click the Comment action button to activate the editor ───
        # LinkedIn shows a "Comment" button in the post action bar;
        # clicking it makes the contenteditable appear.
        comment_btn_selectors = [
            # Specific LinkedIn selectors
            "button[aria-label*='comment' i]",
            "button[aria-label*='Comment' i]",
            "[data-control-name='comment']",
            "button.comment-button",
            # Generic: button whose visible text is exactly "Comment"
            "//button[normalize-space(.)='Comment']",
            "//button[contains(@aria-label,'Comment')]",
            "//*[@role='button'][contains(@aria-label,'Comment')]",
            # SVG icon-based
            "button[data-test-icon*='comment']",
            "*[data-test-icon*='comment-medium']",
        ]

        # scroll back up to where the post action bar is
        if post:
            try:
                driver.execute_script("arguments[0].scrollIntoView({block:'center'});", post)
                human_delay(1.0, 1.5)
            except Exception:
                pass

        for sel in comment_btn_selectors:
            try:
                if sel.startswith("//") or sel.startswith(".//"):
                    btns = driver.find_elements(By.XPATH, sel)
                else:
                    btns = driver.find_elements(By.CSS_SELECTOR, sel)
                for btn in btns:
                    if not btn.is_displayed():
                        continue
                    label = (btn.get_attribute("aria-label") or "").lower()
                    text  = (btn.text or "").lower()
                    # skip the submit "Comment" button (it's near the editor, not the action bar)
                    if btn.get_attribute("aria-expanded") == "true":
                        # already open
                        break
                    if "comment" in label or "comment" in text:
                        logger.info(f"  🖱️  Clicking Comment action button (label='{label or text}')")
                        driver.execute_script(
                            "arguments[0].scrollIntoView({block:'center'});", btn
                        )
                        human_delay(0.4, 0.8)
                        try:
                            btn.click()
                        except Exception:
                            ActionChains(driver).move_to_element(btn).pause(0.2).click().perform()
                        human_delay(2.0, 3.5)

                        # Immediately check if comments are disabled (button click reveals the notice)
                        if _comments_disabled():
                            logger.warning("  🚫 Comments turned off — revealed after click, skipping")
                            return False

                        # Check if editor appeared
                        box = _find_visible_comment_box()
                        if box:
                            logger.info("  ✅ Comment editor appeared after clicking action button")
                            driver.execute_script(
                                "arguments[0].scrollIntoView({block:'center'});", box
                            )
                            human_delay(0.5, 1.0)
                            driver.execute_script(
                                "arguments[0].click(); arguments[0].focus();", box
                            )
                            human_delay(0.8, 1.2)
                            return True
                        break
            except Exception:
                continue

        # ── Phase 4: broad fallback — any visible contenteditable on page ─────
        try:
            for box in driver.find_elements(By.CSS_SELECTOR, 'div[contenteditable="true"]'):
                if box.is_displayed():
                    logger.info("  ✅ Fallback: using first visible contenteditable")
                    driver.execute_script("arguments[0].scrollIntoView({block:'center'});", box)
                    human_delay(0.5, 0.8)
                    driver.execute_script("arguments[0].click(); arguments[0].focus();", box)
                    human_delay(0.8, 1.2)
                    return True
        except Exception:
            pass

        logger.warning("  ⚠️  No comment box found after all strategies")
        return False
    except Exception as e:
        logger.debug(f"open_comments error: {e}")
        return False


def post_comment_to_box(driver, comment_text, manual_debug_pause=False):
    """
    Find the comment contenteditable, type comment_text via clipboard paste,
    fire React events, then click the submit button.
    """
    try:
        boxes = driver.find_elements(By.CSS_SELECTOR,
            'div[contenteditable="true"], div[role="textbox"]')
        comment_box = None
        for box in boxes:
            label = (box.get_attribute("aria-label") or "").lower()
            ph    = (box.get_attribute("data-placeholder") or "").lower()
            if "comment" in label or "comment" in ph or "add a comment" in label:
                comment_box = box
                break
        if not comment_box:
            for box in boxes:
                if box.is_displayed():
                    comment_box = box
                    break
        if not comment_box:
            logger.warning("  No comment box found on page")
            return False

        driver.execute_script("arguments[0].scrollIntoView({block:'center'});", comment_box)
        human_delay(0.5, 1.0)
        try:
            comment_box.click()
        except Exception:
            driver.execute_script("arguments[0].click();", comment_box)
        human_delay(0.6, 1.0)
        driver.execute_script("arguments[0].focus();", comment_box)
        human_delay(0.4, 0.6)

        # Strategy A: clipboard paste
        typed_ok = False
        if _write_clipboard(comment_text):
            human_delay(0.3, 0.5)
            ActionChains(driver).key_down(Keys.CONTROL).send_keys('v').key_up(Keys.CONTROL).perform()
            human_delay(1.0, 1.5)
            cur_text = (comment_box.text or comment_box.get_attribute("textContent") or "").strip()
            if len(cur_text) > 5:
                logger.info(f"  ✍️  Typed via clipboard paste ({len(cur_text)} chars)")
                typed_ok = True

        # Strategy B: execCommand
        if not typed_ok:
            try:
                driver.execute_script(
                    "arguments[0].focus(); document.execCommand('selectAll',false,null);"
                    "document.execCommand('insertText',false,arguments[1]);",
                    comment_box, comment_text
                )
                human_delay(1.0, 1.5)
                cur_text = (comment_box.text or comment_box.get_attribute("textContent") or "").strip()
                if len(cur_text) > 5:
                    typed_ok = True
            except Exception as e:
                logger.warning(f"  execCommand failed: {e}")

        # Strategy C: send_keys
        if not typed_ok:
            try:
                for word in comment_text.split(' '):
                    comment_box.send_keys(word + ' ')
                    human_delay(0.02, 0.05)
                human_delay(1.0, 1.5)
                typed_ok = True
            except Exception as e:
                logger.warning(f"  send_keys failed: {e}")

        if not typed_ok:
            logger.error("  ❌ All typing strategies failed")
            return False

        # Fire React events
        driver.execute_script("""
            const box = arguments[0];
            ['input','change','keyup','keydown'].forEach(ev =>
                box.dispatchEvent(new Event(ev, {bubbles:true,cancelable:true})));
            box.dispatchEvent(new InputEvent('input',{bubbles:true,data:box.textContent}));
        """, comment_box)
        human_delay(1.0, 1.5)

        # Force React dirty state via native keypress (Space + Backspace)
        try:
            comment_box.send_keys(Keys.SPACE)
            human_delay(0.2, 0.4)
            comment_box.send_keys(Keys.BACKSPACE)
            human_delay(0.5, 1.0)
        except Exception as e:
            logger.debug(f"React force dirty keys failed: {e}")

        # Debug option: pause for 60 seconds to allow manual clicks/inspection
        if manual_debug_pause:
            logger.info("\n" + "🛑" * 30)
            logger.info("   [DEBUG PAUSE] Pausing for 60 seconds after typing.")
            logger.info("   Please inspect the browser and try to click the Comment button manually!")
            logger.info("🛑" * 30 + "\n")
            for sec in range(60, 0, -1):
                if sec % 10 == 0 or sec <= 5:
                    logger.info(f"   ⏳ Debug pause: Resuming in {sec}s...")
                time.sleep(1)
            logger.info("   [DEBUG PAUSE] Pause finished. Proceeding with automated submission click...")

        # Find submit button — multiple strategies in priority order
        posted = False
        box_y = comment_box.location.get('y', 0)

        def _find_submit_btn():
            """Return the best visible submit button near the comment box, or None."""

            # Strategy S0: JS DOM traversal — walk UP from comment_box, find
            # a "Comment" button INSIDE the same container. This avoids matching
            # the action-bar "Comment" button elsewhere on the page.
            try:
                js_btn = driver.execute_script("""
                    const box = arguments[0];
                    // Walk up to 10 ancestor levels
                    let parent = box;
                    for (let i = 0; i < 10; i++) {
                        parent = parent.parentElement;
                        if (!parent) break;
                        const btns = Array.from(parent.querySelectorAll('button'));
                        for (const btn of btns) {
                            const text = (btn.textContent || '').trim();
                            if (text === 'Comment' || text === 'Submit' || text === 'Post') {
                                // Must be below the comment box
                                const boxRect = box.getBoundingClientRect();
                                const btnRect = btn.getBoundingClientRect();
                                // btn should be within 250px below the top of the box
                                if (btnRect.top > boxRect.top - 20 &&
                                    Math.abs(btnRect.top - boxRect.bottom) < 250) {
                                    return btn;
                                }
                            }
                        }
                    }
                    return null;
                """, comment_box)
                if js_btn and js_btn.is_displayed():
                    logger.info("  🎯 Submit btn found via DOM traversal (S0)")
                    return js_btn
                elif js_btn:
                    logger.debug("  S0: btn found but not displayed")
                else:
                    logger.debug("  S0: no btn found in DOM traversal")
            except Exception as _e:
                logger.debug(f"  S0 error: {_e}")

            candidates = []

            # Strategy S1: LinkedIn-specific submit selectors
            for sel in [
                "button.comments-comment-box__submit-button",
                "button[data-control-name='comment.submit']",
                "button[data-control-name='submit_comment']",
                "button.artdeco-button--primary",
                "button[type='submit']",
            ]:
                try:
                    for btn in driver.find_elements(By.CSS_SELECTOR, sel):
                        if btn.is_displayed():
                            candidates.append(btn)
                except Exception:
                    pass

            # Strategy S2: any button whose text is exactly "Comment" (the submit label)
            try:
                for btn in driver.find_elements(By.XPATH,
                        "//button[normalize-space(text())='Comment' or "
                        "normalize-space(.)='Comment']"):
                    if btn.is_displayed():
                        candidates.append(btn)
            except Exception:
                pass

            # Pick the candidate closest to the comment box (within 400px)
            # but BELOW the box (submit is below, action bar is above)
            best, min_dist = None, 999999
            for btn in candidates:
                btn_y = btn.location.get('y', 0)
                dist = abs(btn_y - box_y)
                if btn_y >= box_y and dist < 400 and dist < min_dist:
                    min_dist = dist
                    best = btn
            return best

        def _box_is_empty():
            try:
                # Try reading using the existing reference
                txt = (comment_box.text or
                       comment_box.get_attribute("textContent") or "").strip()
                return len(txt) <= 5
            except Exception:
                # Element is stale. Let's look up visible contenteditable editor fields again on the page
                try:
                    re_located = driver.find_elements(By.CSS_SELECTOR, ".ql-editor, div[contenteditable='true'], textarea")
                    for b in re_located:
                        if b.is_displayed():
                            t = (b.text or b.get_attribute("textContent") or "").strip()
                            if len(t) > 5:
                                return False
                    return True
                except Exception:
                    return True

        submit_btn = _find_submit_btn()
        if submit_btn:
            if submit_btn.get_attribute("disabled"):
                driver.execute_script(
                    "arguments[0].removeAttribute('disabled');"
                    "arguments[0].removeAttribute('aria-disabled');", submit_btn)
                human_delay(0.5, 0.8)
            try:
                human_mouse_click(driver, submit_btn)
                logger.info("  🖱️  Clicked submit button (human hover/click)")
                human_delay(1.0, 1.5)
                
                # Check if the box has cleared. If not, try a direct JavaScript click fallback
                if not _box_is_empty():
                    logger.warning("  ⚠️  Comment box not cleared after click — trying direct JS click fallback")
                    driver.execute_script("arguments[0].click();", submit_btn)
                    human_delay(1.0, 1.5)
                
                if _box_is_empty():
                    posted = True
            except Exception as e:
                logger.warning(f"  ⚠️  Submit button click failed: {e}")

        # Fallback: Ctrl+Enter in the comment box
        if not posted:
            try:
                comment_box.click()
                human_delay(0.3, 0.5)
                ActionChains(driver).key_down(Keys.CONTROL).send_keys(Keys.ENTER).key_up(Keys.CONTROL).perform()
                logger.info("  ⌨️  Submitted via Ctrl+Enter")
                human_delay(1.5, 2.5)
                if _box_is_empty():
                    posted = True
            except Exception:
                pass

        # ── Wait for LinkedIn to process the submission ───────────────────────
        # Group posts and some regular posts take longer to clear the box.
        # Wait up to ~8 seconds in two rounds before declaring failure, checking for error toasts.

        def _has_error_toast():
            try:
                return driver.execute_script("""
                    const text = document.body.innerText || "";
                    return text.includes("Your comment could not be created") || 
                           text.includes("could not be created at this time") ||
                           text.includes("comment could not be posted");
                """)
            except Exception:
                return False

        words = (comment_text or "").split()
        first_10 = " ".join(words[:10])
        speak_msg = f"Comment posted: {first_10}"

        # Wait up to 5 seconds for success or error toast
        start_wait = time.time()
        error_detected = False
        box_cleared = False
        while time.time() - start_wait < 5.0:
            if _has_error_toast():
                error_detected = True
                break
            if _box_is_empty():
                box_cleared = True
                break
            time.sleep(0.5)

        if error_detected:
            logger.error("  ❌ LinkedIn error detected: 'Your comment could not be created at this time.'")
            speak_text("Comment failed.")
            return False

        if box_cleared:
            logger.info("  ✅ Comment box cleared — submission confirmed")
            human_delay(2.0, 3.0)
            speak_text(speak_msg)
            return True

        # Box still has text — wait once more then retry with Ctrl+Enter
        logger.warning("  ⚠️  Box still has text after wait — retrying with Ctrl+Enter")
        human_delay(2.0, 3.0)

        if _has_error_toast():
            logger.error("  ❌ LinkedIn error detected: 'Your comment could not be created at this time.'")
            speak_text("Comment failed.")
            return False

        if _box_is_empty():
            logger.info("  ✅ Comment box cleared on second check")
            speak_text(speak_msg)
            return True

        # Genuine retry: Ctrl+Enter
        try:
            comment_box.click()
            human_delay(0.3, 0.6)
            ActionChains(driver).key_down(Keys.CONTROL).send_keys(Keys.ENTER).key_up(Keys.CONTROL).perform()
            logger.info("  ⌨️  Ctrl+Enter retry sent")
            
            # Wait up to 5 seconds again
            start_wait = time.time()
            error_detected = False
            box_cleared = False
            while time.time() - start_wait < 5.0:
                if _has_error_toast():
                    error_detected = True
                    break
                if _box_is_empty():
                    box_cleared = True
                    break
                time.sleep(0.5)
                
            if error_detected:
                logger.error("  ❌ LinkedIn error detected on retry: 'Your comment could not be created at this time.'")
                speak_text("Comment failed.")
                return False
                
            if box_cleared:
                logger.info("  ✅ Comment submitted via Ctrl+Enter retry")
                human_delay(1.5, 2.5)
                speak_text(speak_msg)
                return True
        except Exception as e:
            logger.warning(f"  ⚠️  Ctrl+Enter retry failed: {e}")

        logger.warning("  ⚠️  Could not submit comment after all attempts")
        return False
    except Exception as e:
        logger.error(f"post_comment_to_box error: {e}")
        return False


# ==================== TASK 1: AI COMMENT ====================

# --- Hiring detection signals ---


def send_suite_summary_email(summary_text, log_path=None, html_body=None):
    """
    Load sender credentials from /Users/sandeepjain/Downloads/Claudes/email1001.json and send execution results summary to sandeepjain200019@gmail.com.
    Optionally attach the log file and include an HTML body.
    """
    import os
    import json
    import smtplib
    from email.mime.text import MIMEText
    from email.mime.multipart import MIMEMultipart
    from email.mime.application import MIMEApplication
    from datetime import datetime

    email_config_path = r"/Users/sandeepjain/Downloads/Claudes/email1001.json"
    if not os.path.exists(email_config_path):
        logger.error(f"❌ Configuration file not found for summary email: {email_config_path}")
        return False
    try:
        with open(email_config_path, "r") as f:
            config = json.load(f)
        profiles = config.get("profiles", {})
        if not profiles:
            logger.error("❌ No profiles found in email1001.json")
            return False
        sender_email, app_password = list(profiles.items())[0]
    except Exception as e:
        logger.error(f"❌ Error reading email config: {e}")
        return False

    recipient_email = "sandeepjain200019@gmail.com"
    subject = f"LinkedIn Suite Run Summary - {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}"

    try:
        msg = MIMEMultipart()
        msg['From'] = sender_email
        msg['To'] = recipient_email
        msg['Subject'] = subject

        # Attach body
        if html_body:
            alt_container = MIMEMultipart('alternative')
            alt_container.attach(MIMEText(summary_text, 'plain', 'utf-8'))
            alt_container.attach(MIMEText(html_body, 'html', 'utf-8'))
            msg.attach(alt_container)
        else:
            msg.attach(MIMEText(summary_text, 'plain', 'utf-8'))

        # Attach log file if exists and is valid
        if log_path and os.path.exists(log_path):
            filename = os.path.basename(log_path)
            try:
                with open(log_path, "rb") as f:
                    part = MIMEApplication(f.read(), Name=filename)
                part['Content-Disposition'] = f'attachment; filename="{filename}"'
                msg.attach(part)
                logger.info(f"📎 Attached log file to email: {filename}")
            except Exception as attachment_err:
                logger.warning(f"⚠️ Could not attach log file to email: {attachment_err}")

        # Send the email
        logger.info(f"📨 Sending suite summary email from {sender_email} to {recipient_email}...")
        server = smtplib.SMTP("smtp.gmail.com", 587)
        server.starttls()
        server.login(sender_email, app_password)
        server.sendmail(sender_email, recipient_email, msg.as_string())
        server.quit()
        logger.info(f"🎉 Suite summary email sent successfully to {recipient_email}!")
        return True
    except Exception as e:
        logger.error(f"❌ Failed to send suite summary email: {e}")
        return False


def update_cumulative_nvidia_stats(run_key_stats: dict, script_dir: str) -> dict:
    """
    Merge this run's per-key stats into the cumulative nvidia_key_stats.json file.
    Returns the updated cumulative dict.
    run_key_stats: {key_id: {'success': int, 'fail': int}}
    """
    import json
    stats_path = os.path.join(script_dir, 'nvidia_key_stats.json')
    cumulative = {}
    if os.path.exists(stats_path):
        try:
            with open(stats_path, 'r', encoding='utf-8') as f:
                cumulative = json.load(f)
        except Exception:
            cumulative = {}
    for key_id, counts in run_key_stats.items():
        if key_id not in cumulative:
            cumulative[key_id] = {'success': 0, 'fail': 0, 'runs': 0}
        cumulative[key_id]['success'] += counts.get('success', 0)
        cumulative[key_id]['fail']    += counts.get('fail', 0)
        cumulative[key_id]['runs']    += counts.get('success', 0) + counts.get('fail', 0)
    try:
        with open(stats_path, 'w', encoding='utf-8') as f:
            json.dump(cumulative, f, indent=2)
    except Exception as e:
        logger.warning(f"Could not save nvidia_key_stats.json: {e}")
    return cumulative


def send_nvidia_key_report_email(run_key_stats: dict, cumulative_stats: dict, run_timestamp: str):
    """
    Send a separate styled HTML email showing per-key success/fail for this run
    and cumulative all-time performance.
    """
    import json
    import smtplib
    from email.mime.text import MIMEText
    from email.mime.multipart import MIMEMultipart

    email_config_path = r"/Users/sandeepjain/Downloads/Claudes/email1001.json"
    if not os.path.exists(email_config_path):
        logger.warning("NVIDIA key report email skipped — email1001.json not found")
        return False
    try:
        with open(email_config_path, 'r') as f:
            config = json.load(f)
        profiles = config.get('profiles', {})
        sender_email, app_password = list(profiles.items())[0]
    except Exception as e:
        logger.error(f"Could not read email config for NVIDIA report: {e}")
        return False

    recipient_email = "sandeepjain200019@gmail.com"
    subject = f"NVIDIA Key Performance Report — {run_timestamp}"

    def rate_color(rate):
        if rate >= 0.9: return '#16a34a'
        if rate >= 0.7: return '#d97706'
        return '#dc2626'

    def rate_badge(rate, s, f):
        pct = int(rate * 100)
        color = rate_color(rate)
        return f'<span style="font-weight:700;color:{color};">{pct}%</span> ({s}&#10003;/{f}&#10007;)'

    all_keys = sorted(set(list(run_key_stats.keys()) + list(cumulative_stats.keys())))
    run_rows = ''
    for key_id in all_keys:
        rs = run_key_stats.get(key_id, {})
        s, f = rs.get('success', 0), rs.get('fail', 0)
        total = s + f
        rate = s / total if total > 0 else None
        this_run_cell = rate_badge(rate, s, f) if total > 0 else '<span style="color:#94a3b8;">Not used</span>'

        cs = cumulative_stats.get(key_id, {})
        cs_s, cs_f = cs.get('success', 0), cs.get('fail', 0)
        cs_total = cs_s + cs_f
        cs_rate = cs_s / cs_total if cs_total > 0 else None
        cumul_cell = rate_badge(cs_rate, cs_s, cs_f) if cs_total > 0 else '<span style="color:#94a3b8;">No data</span>'

        bg = '#fef2f2' if (rate is not None and rate < 0.7) else 'white'
        run_rows += (
            f'<tr style="background:{bg};">'
            f'<td style="padding:10px 14px;border-bottom:1px solid #e2e8f0;font-weight:600;font-family:monospace;">{key_id}</td>'
            f'<td style="padding:10px 14px;border-bottom:1px solid #e2e8f0;">{this_run_cell}</td>'
            f'<td style="padding:10px 14px;border-bottom:1px solid #e2e8f0;">{cumul_cell}</td>'
            f'</tr>'
        )

    total_run_calls   = sum(v.get('success', 0) + v.get('fail', 0) for v in run_key_stats.values())
    total_run_success = sum(v.get('success', 0) for v in run_key_stats.values())
    total_run_fail    = total_run_calls - total_run_success
    run_rate_pct      = int(total_run_success / total_run_calls * 100) if total_run_calls else 0

    total_all_calls   = sum(v.get('runs', 0) for v in cumulative_stats.values())
    total_all_success = sum(v.get('success', 0) for v in cumulative_stats.values())
    total_all_fail    = total_all_calls - total_all_success
    all_rate_pct      = int(total_all_success / total_all_calls * 100) if total_all_calls else 0

    run_col  = rate_color(total_run_success / total_run_calls  if total_run_calls  else 1)
    all_col  = rate_color(total_all_success / total_all_calls  if total_all_calls  else 1)

    html_body = f"""<!DOCTYPE html>
<html><head><meta charset="utf-8"><style>
body{{font-family:'Inter',-apple-system,BlinkMacSystemFont,'Segoe UI',sans-serif;background:#f8fafc;color:#1e293b;padding:20px;margin:0;}}
.container{{max-width:700px;margin:0 auto;background:white;border-radius:12px;border:1px solid #e2e8f0;overflow:hidden;box-shadow:0 4px 10px rgba(0,0,0,.06);}}
.header{{background:linear-gradient(135deg,#1e3a8a,#7c3aed);color:white;padding:28px 20px;text-align:center;}}
.header h1{{margin:0;font-size:22px;font-weight:700;}}
.header p{{margin:6px 0 0;font-size:13px;opacity:.9;}}
.stats-bar{{display:grid;grid-template-columns:1fr 1fr;gap:0;border-bottom:1px solid #e2e8f0;}}
.stat-box{{padding:18px 24px;text-align:center;border-right:1px solid #e2e8f0;}}
.stat-box:last-child{{border-right:none;}}
.stat-label{{font-size:11px;text-transform:uppercase;font-weight:600;color:#64748b;margin-bottom:4px;}}
.stat-value{{font-size:28px;font-weight:700;}}
.stat-sub{{font-size:12px;color:#94a3b8;margin-top:2px;}}
.table-wrap{{padding:20px;overflow-x:auto;}}
table{{width:100%;border-collapse:collapse;font-size:13px;}}
th{{padding:10px 14px;font-weight:600;color:#475569;border-bottom:2px solid #e2e8f0;background:#f8fafc;text-align:left;}}
.footer{{padding:16px;text-align:center;font-size:12px;color:#64748b;background:#f8fafc;border-top:1px solid #e2e8f0;}}
</style></head><body>
<div class="container">
  <div class="header">
    <h1>&#128273; NVIDIA Key Performance Report</h1>
    <p>Run: {run_timestamp}</p>
  </div>
  <div class="stats-bar">
    <div class="stat-box">
      <div class="stat-label">This Run &mdash; Success Rate</div>
      <div class="stat-value" style="color:{run_col};">{run_rate_pct}%</div>
      <div class="stat-sub">{total_run_success} ok / {total_run_fail} fail / {total_run_calls} calls</div>
    </div>
    <div class="stat-box">
      <div class="stat-label">All-Time &mdash; Success Rate</div>
      <div class="stat-value" style="color:{all_col};">{all_rate_pct}%</div>
      <div class="stat-sub">{total_all_success} ok / {total_all_fail} fail / {total_all_calls} calls</div>
    </div>
  </div>
  <div class="table-wrap">
    <table>
      <thead><tr><th>Key File</th><th>This Run</th><th>All-Time (Cumulative)</th></tr></thead>
      <tbody>{run_rows}</tbody>
    </table>
    <p style="font-size:11px;color:#94a3b8;margin-top:12px;">Red rows = &lt;70% success rate this run. Cumulative data persists across all executions in nvidia_key_stats.json.</p>
  </div>
  <div class="footer">Automated NVIDIA Key Monitor &mdash; LinkedIn Suite</div>
</div>
</body></html>"""

    plain = (
        f"NVIDIA Key Report — {run_timestamp}\n"
        f"This Run : {run_rate_pct}% ({total_run_success}/{total_run_calls})\n"
        f"All-Time : {all_rate_pct}% ({total_all_success}/{total_all_calls})\n\n"
        + "\n".join(
            f"  {k}: {run_key_stats.get(k,{}).get('success',0)} ok "
            f"/ {run_key_stats.get(k,{}).get('fail',0)} fail this run"
            for k in all_keys
        )
    )

    try:
        msg = MIMEMultipart('alternative')
        msg['From'] = sender_email
        msg['To']   = recipient_email
        msg['Subject'] = subject
        msg.attach(MIMEText(plain, 'plain', 'utf-8'))
        msg.attach(MIMEText(html_body, 'html', 'utf-8'))
        server = smtplib.SMTP('smtp.gmail.com', 587)
        server.starttls()
        server.login(sender_email, app_password)
        server.sendmail(sender_email, recipient_email, msg.as_string())
        server.quit()
        logger.info(f"📊 NVIDIA key report email sent to {recipient_email}")
        return True
    except Exception as e:
        logger.error(f"Failed to send NVIDIA key report email: {e}")
        return False


def send_daily_legal_email(conn):

    """Option 36: Send at most one email per day with random AI-generated legal post content to yuvrajsamant@gmail.com."""
    import json
    import smtplib
    from email.mime.text import MIMEText
    from email.mime.multipart import MIMEMultipart
    
    # 1. Check if already sent today
    today_str = datetime.now().strftime("%Y-%m-%d")
    
    # Initialize table if not exists
    conn.execute("""CREATE TABLE IF NOT EXISTS sent_emails (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        recipient TEXT,
        subject TEXT,
        body TEXT,
        sent_date DATE UNIQUE,
        sent_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
    )""")
    conn.commit()
    
    cursor = conn.cursor()
    cursor.execute("SELECT id FROM sent_emails WHERE sent_date = ?", (today_str,))
    if cursor.fetchone():
        logger.info(f"⏭️ Daily legal email already sent for today ({today_str}). Skipping.")
        return True
        
    # 2. Pick a random topic from the list of 40 topics
    topic_data = random.choice(LEGAL_TOPICS)
    topic = topic_data["topic"]
    tags = topic_data["tags"]
    
    logger.info(f"📧 Selected legal topic: {topic}")
    
    # 3. Generate subject line and post content using LLM
    subj_prompt = f"Write an engaging, professional email subject line for a legal post about: '{topic}'. Make it direct, interesting, and clean. No quotes around the subject line. Output ONLY the subject line itself."
    try:
        subject, _ = suite_nvidia_chat(subj_prompt, max_tokens=60, temperature=0.7)
        subject = (subject or "").strip().strip('"').strip("'")
    except Exception as e:
        logger.error(f"Failed to generate subject line: {e}")
        subject = f"Legal Insight: {topic}"
        
    body_prompt = f"Write a comprehensive, professional, and highly educational LinkedIn post about: '{topic}'. Structure it with clean headings/bullet points and a value-adding summary. At the end, append these hashtags: {tags}. Do not include any placeholders, intro, greetings, or metadata. Output ONLY the post content."
    try:
        body, _ = suite_nvidia_chat(body_prompt, max_tokens=1000, temperature=0.7)
        body = (body or "").strip()
    except Exception as e:
        logger.error(f"Failed to generate post body: {e}")
        body = f"Please read about {topic}.\n\n{tags}"
        
    # 4. Load sender credentials from /Users/sandeepjain/Downloads/Claudes/email1001.json
    email_config_path = r"/Users/sandeepjain/Downloads/Claudes/email1001.json"
    if not os.path.exists(email_config_path):
        logger.error(f"❌ Configuration file not found: {email_config_path}")
        return False
        
    try:
        with open(email_config_path, "r") as f:
            config = json.load(f)
        profiles = config.get("profiles", {})
        if not profiles:
            logger.error("❌ No profiles found in email1001.json")
            return False
        sender_email, app_password = list(profiles.items())[0]
    except Exception as e:
        logger.error(f"❌ Error reading email config: {e}")
        return False
        
    recipient_email = "yuvrajsamant@gmail.com"
    
    # 5. Send the email
    logger.info(f"📨 Sending email from {sender_email} to {recipient_email}...")
    try:
        msg = MIMEMultipart()
        msg['From'] = sender_email
        msg['To'] = recipient_email
        msg['Subject'] = subject
        msg.attach(MIMEText(body, 'plain', 'utf-8'))
        
        server = smtplib.SMTP("smtp.gmail.com", 587)
        server.ehlo()
        server.starttls()
        server.ehlo()
        server.login(sender_email, app_password)
        server.sendmail(sender_email, recipient_email, msg.as_string())
        server.close()
        
        # 6. Log completion in SQLite database to prevent double sending
        conn.execute(
            "INSERT INTO sent_emails (recipient, subject, body, sent_date) VALUES (?, ?, ?, ?)",
            (recipient_email, subject, body, today_str)
        )
        conn.commit()
        logger.info(f"🎉 Daily legal email sent successfully to {recipient_email}!")
        beep_success()
        return True
    except Exception as e:
        logger.error(f"❌ Failed to send email: {e}")
        return False


# ==================== MAIN ORCHESTRATOR ====================

