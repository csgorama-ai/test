# Zinstagram_utils.py
import os
import sys
import time
import random
import subprocess
IS_MAC = sys.platform == "darwin"
if not IS_MAC:
    import ctypes
    from ctypes import wintypes
from selenium import webdriver
from selenium.webdriver.firefox.options import Options
from webdriver_manager.firefox import GeckoDriverManager
from selenium.webdriver.firefox.service import Service

from Zinstagram_config import (
    logger, MARIONETTE_PORT, HUMAN_DELAY_MIN, HUMAN_DELAY_MAX, PYGETWINDOW_AVAILABLE,
    BREVO_CONFIG_PATH, REPORT_RECIPIENT, FIREFOX_PROFILE_DIR
)
if IS_MAC:
    import ig_mac_firefox as mac_ff   # shared/scripts/ig_mac_firefox.py (Claudes/scripts is on sys.path via Zinstagram_config)
if PYGETWINDOW_AVAILABLE:
    import pygetwindow as gw

_WM_CLOSE = 0x0010

INSTAGRAM_HOME = "https://www.instagram.com/"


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
    """Close Firefox after the run finishes.

    With --connect-existing, driver.quit() only drops the automation session;
    the Firefox window often stays open. We also send WM_CLOSE and, if needed,
    terminate the window's process tree.
    """
    import socket
    original_timeout = socket.getdefaulttimeout()
    socket.setdefaulttimeout(5.0)  # prevent hanging on dead driver sockets
    closed = False
    try:
        if IS_MAC:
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
            mac_ff.close_profile(FIREFOX_PROFILE_DIR, MARIONETTE_PORT)   # only this project's Firefox profile
            logger.info("✓ Browser closed")
            return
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


def get_browser_for_task():
    """
    Ensure Firefox is running with Marionette enabled, find the Instagram window,
    bring it to front, connect Selenium, and verify the session.
    Returns (driver, browser_win) or (None, None).
    """
    if IS_MAC:
        # Mac: dedicated Firefox profile (shared jain35 profile) with Marionette on MARIONETTE_PORT.
        if mac_ff.port_in_use_by_other(MARIONETTE_PORT):
            logger.error(f"  ❌ Port {MARIONETTE_PORT} is used by another program (not this project's Firefox).")
            return None, None
        if not mac_ff.launch_profile(FIREFOX_PROFILE_DIR, MARIONETTE_PORT, INSTAGRAM_HOME):
            return None, None
        mac_ff.focus_firefox()
        logger.info(f"  🔌 Attaching Selenium to existing Firefox (Marionette port {MARIONETTE_PORT})...")
        driver = mac_ff.attach(MARIONETTE_PORT)
        if not driver:
            logger.error("  ❌ Could not attach Selenium to the existing Firefox.")
            return None, None
        if not verify_browser_session(driver):
            try:
                driver.quit()
            except Exception:
                pass
            return None, None
        return driver, None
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
            subprocess.Popen([ff_exe, "--marionette", INSTAGRAM_HOME])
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
    browser_win = find_instagram_browser_window()
    if not browser_win:
        time.sleep(2)
        browser_win = find_instagram_browser_window()

    if not browser_win:
        logger.warning("  ⚠️ No Firefox window with 'Instagram' or 'firefox' in the title was found (proceeding in background mode).")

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
    if not verify_browser_session(driver):
        try:
            driver.quit()
        except Exception:
            pass
        return None, None

    return driver, browser_win


def find_instagram_browser_window():
    """
    Find a Firefox window for automation.
    Prefers a window whose title contains 'Instagram'; otherwise any Firefox window.
    Requires 'firefox' in the title so File Explorer folders are never matched.
    Returns the window, or None.
    """
    if not PYGETWINDOW_AVAILABLE:
        logger.error("❌ pygetwindow is not installed.")
        logger.error("   Run:  pip install pygetwindow")
        return None
    try:
        all_wins = gw.getAllWindows()
        logger.info(f"  Scanning {len(all_wins)} open windows...")
        firefox_fallback_win = None
        for win in all_wins:
            title = win.title or ""
            tl = title.lower()
            if "firefox" not in tl:
                continue
            if "instagram" in tl:
                logger.info(f"  🔍 Found Instagram Firefox window: '{title}'")
                return win
            if firefox_fallback_win is None:
                firefox_fallback_win = win
        if firefox_fallback_win:
            title = firefox_fallback_win.title or ""
            logger.info(f"  🔍 Instagram not found in title — using fallback Firefox window: '{title}'")
            return firefox_fallback_win
        for win in all_wins:
            if win.title:
                logger.info(f"    Window: '{win.title}'")
    except Exception as e:
        logger.error(f"❌ pygetwindow scan failed: {e}")
    return None


def verify_browser_session(driver) -> bool:
    """Confirm the attached Firefox tab looks logged in to Instagram."""
    logger.info("\n🔐 Verifying Instagram session...")
    try:
        cur_url = driver.current_url.lower()
    except Exception:
        cur_url = ""

    if any(x in cur_url for x in ["accounts/login", "/login", "authwall", "challenge"]):
        logger.error("❌ The Firefox window is not logged in to Instagram.")
        logger.error("   Please log in at https://www.instagram.com then run again "
                     "(Mac: launchers/00_FIRST_TIME_LOGIN_jain35.command opens the profile for that).")
        return False
    if "instagram.com" in cur_url:
        try:
            if not driver.get_cookie("sessionid"):
                logger.error("❌ No Instagram login cookie in this Firefox profile.")
                logger.error("   Please log in at https://www.instagram.com then run again "
                             "(Mac: launchers/00_FIRST_TIME_LOGIN_jain35.command).")
                return False
        except Exception:
            pass
    if "instagram.com" not in cur_url:
        logger.warning("  ⚠️  Active tab is not instagram.com — continuing (task opens Instagram in a new tab)")

    logger.info(f"  ✓ Session OK — current page: {driver.current_url[:80]}")
    return True


def bring_window_to_front(win):
    """
    Focus a window using the ctypes ALT-key trick.
    This bypasses Windows' focus-steal prevention.
    """
    if IS_MAC:
        mac_ff.focus_firefox()
        return True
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
        logger.info("  ✅ Instagram window brought to front")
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
    if IS_MAC:
        return None   # Mac: the dedicated profile always uses MARIONETTE_PORT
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
    if IS_MAC:
        return mac_ff.attach(port)
    try:
        gecko = GeckoDriverManager().install()
    except Exception as e:
        logger.warning(f"  ⚠️ GeckoDriverManager().install() failed: {e}. Resolving from local cache...")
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

    def _is_port_open(p, timeout=1.0):
        import socket
        try:
            with socket.create_connection(("127.0.0.1", p), timeout=timeout):
                return True
        except Exception:
            return False

    def _try_connect(p):
        if not _is_port_open(p):
            logger.warning(f"  Port {p} is closed. Skipping geckodriver hang.")
            return None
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


def human_delay(min_s=HUMAN_DELAY_MIN, max_s=HUMAN_DELAY_MAX):
    time.sleep(random.uniform(min_s, max_s))


def send_report_email(profiles_processed, liked_count, commented_count, log_path=None):
    # Kept as a no-op: Instagram progress goes to ntfy only (no Brevo report).
    return


def send_first_comment_email(post_url: str, handle: str, emoji: str, ai_comment: str):
    # Kept as a no-op: first-comment alerts go to ntfy only (no Brevo email).
    return
