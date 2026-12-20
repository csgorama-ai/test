# excis_utils.py
# Firefox / Marionette attach — same pattern as Instagram_Automation (jain35 account).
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

from excis_config import (
    logger, MARIONETTE_PORT, HUMAN_DELAY_MIN, HUMAN_DELAY_MAX, PYGETWINDOW_AVAILABLE,
    REPORT_EMAIL, IG_TARGET_HANDLE, IG_MY_USERNAME, IG_COMMENTS_PER_RUN, FIREFOX_PROFILE_DIR,
)
if IS_MAC:
    import ig_mac_firefox as mac_ff   # shared/scripts/ig_mac_firefox.py (Claudes/scripts is on sys.path via excis_config)

if PYGETWINDOW_AVAILABLE:
    import pygetwindow as gw

_WM_CLOSE = 0x0010
INSTAGRAM_HOME = "https://www.instagram.com/"


def speak_text(text: str) -> None:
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
        subprocess.Popen(
            ["powershell", "-NoProfile", "-Command", ps_cmd],
            stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
        )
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
    """Close Firefox after the run finishes."""
    import socket
    original_timeout = socket.getdefaulttimeout()
    socket.setdefaulttimeout(5.0)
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
                        capture_output=True, text=True, timeout=15,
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

    ff_pids = []
    try:
        pid_result = subprocess.run(
            ["powershell", "-Command",
             "Get-Process firefox -ErrorAction SilentlyContinue | Select-Object -ExpandProperty Id"],
            capture_output=True, text=True, timeout=10,
        )
        ff_pids = [p for p in pid_result.stdout.strip().split() if p]
    except Exception:
        pass

    marionette_ready = bool(detect_marionette_port())

    if ff_pids and not marionette_ready:
        logger.info("  ⏳ Firefox is running but Marionette port is not yet reachable. Waiting for startup...")
        for _ in range(6):
            time.sleep(3)
            marionette_ready = bool(detect_marionette_port())
            if marionette_ready:
                logger.info("  ✅ Marionette connected!")
                break

    if not ff_pids or not marionette_ready:
        if ff_pids:
            logger.warning("  ⚠️  Firefox is running but Marionette is not reachable. Killing existing instances to relaunch...")
            try:
                subprocess.run(["taskkill", "/IM", "firefox.exe", "/F"], capture_output=True)
                time.sleep(2)
            except Exception as e:
                logger.error(f"  ❌ Failed to kill firefox: {e}")

        ff_exe = r"C:\Program Files\Mozilla Firefox\firefox.exe"
        if not os.path.exists(ff_exe):
            ff_exe = r"C:\Program Files (x86)\Mozilla Firefox\firefox.exe"

        if os.path.exists(ff_exe):
            logger.info("  🚀 Launching Firefox with --marionette...")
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

    browser_win = find_instagram_browser_window()
    if not browser_win:
        time.sleep(2)
        browser_win = find_instagram_browser_window()

    if not browser_win:
        logger.warning("  ⚠️ No Firefox window with 'Instagram' or 'firefox' in the title was found (proceeding in background mode).")

    if browser_win:
        bring_window_to_front(browser_win)

    logger.info(f"  🔌 Attaching Selenium to existing Firefox (Marionette port {MARIONETTE_PORT})...")
    driver = connect_to_existing_firefox(MARIONETTE_PORT)
    if not driver:
        logger.error("  ❌ Could not attach Selenium to the existing Firefox.")
        return None, None

    if not verify_browser_session(driver):
        try:
            driver.quit()
        except Exception:
            pass
        return None, None

    return driver, browser_win


def find_instagram_browser_window():
    if not PYGETWINDOW_AVAILABLE:
        logger.error("❌ pygetwindow is not installed. Run: pip install pygetwindow")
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
    except Exception as e:
        logger.error(f"❌ pygetwindow scan failed: {e}")
    return None


def verify_browser_session(driver) -> bool:
    logger.info("\n🔐 Verifying Instagram session...")
    try:
        cur_url = driver.current_url.lower()
    except Exception:
        cur_url = ""

    if any(x in cur_url for x in ["accounts/login", "/login", "authwall", "challenge"]):
        logger.error("❌ The Firefox window is not logged in to Instagram.")
        logger.error("   Please log in as jain35 at https://www.instagram.com then run again "
                     "(Mac: launchers/00_FIRST_TIME_LOGIN_jain35.command opens the profile for that).")
        return False
    if "instagram.com" in cur_url:
        try:
            if not driver.get_cookie("sessionid"):
                logger.error("❌ No Instagram login cookie in this Firefox profile.")
                logger.error("   Please log in as jain35 at https://www.instagram.com then run again "
                             "(Mac: launchers/00_FIRST_TIME_LOGIN_jain35.command).")
                return False
        except Exception:
            pass
    if "instagram.com" not in cur_url:
        logger.warning("  ⚠️  Active tab is not instagram.com — continuing (task opens Instagram in a new tab)")

    logger.info(f"  ✓ Session OK — current page: {driver.current_url[:80]}")
    return True


def bring_window_to_front(win):
    if IS_MAC:
        mac_ff.focus_firefox()
        return True
    try:
        if win.isMinimized:
            win.restore()
            time.sleep(0.3)
        user32 = ctypes.windll.user32
        user32.keybd_event(0x12, 0, 0, 0)
        time.sleep(0.05)
        user32.SetForegroundWindow(win._hWnd)
        time.sleep(0.05)
        user32.keybd_event(0x12, 0, 2, 0)
        win.activate()
        time.sleep(1.0)
        logger.info("  ✅ Instagram window brought to front")
        return True
    except Exception as e:
        logger.warning(f"  ⚠️  Window focus warning: {e}")
        return False


def detect_marionette_port():
    if IS_MAC:
        return None   # Mac: the dedicated profile always uses MARIONETTE_PORT
    try:
        result = subprocess.run(
            ["powershell", "-Command", "netstat -ano | Select-String 'LISTENING'"],
            capture_output=True, text=True, timeout=10, encoding="utf-8", errors="replace",
        )
        pid_result = subprocess.run(
            ["powershell", "-Command",
             "Get-Process firefox -ErrorAction SilentlyContinue | Select-Object -ExpandProperty Id"],
            capture_output=True, text=True, timeout=10, encoding="utf-8", errors="replace",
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
        if 2828 in candidate_ports:
            return 2828
        return sorted(candidate_ports)[0]
    except Exception as e:
        logger.warning(f"  ⚠️  Port auto-detect failed: {e}")
        return None


def connect_to_existing_firefox(port=MARIONETTE_PORT):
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
                key=os.path.getmtime, reverse=True,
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
                service_args=['--marionette-port', str(p), '--connect-existing'],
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

    logger.info(f"  Trying port {port}...")
    driver = _try_connect(port)
    if driver:
        return driver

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


def _load_gmail_app_password(sender: str) -> str:
    """App password for sender from email1001.json ({"profiles": {email: password}})."""
    path = (REPORT_EMAIL.get("email_config_path") or "").strip()
    if not path or not os.path.exists(path):
        raise ValueError(f"email_config_path missing: {path}")
    import json
    with open(path, "r", encoding="utf-8-sig") as f:
        profiles = (json.load(f) or {}).get("profiles", {})
    password = profiles.get(sender) or ""
    if not password:
        raise ValueError(f"No app password for {sender} in {path}")
    return str(password).replace(" ", "").strip()


def send_report_email(summary: dict, log_path: str | None = None) -> bool:
    """
    Email cycle summary from jain1001sandeep@gmail.com → jainsandeep729@gmail.com.
    """
    import smtplib
    from datetime import datetime
    from email.mime.text import MIMEText
    from email.mime.multipart import MIMEMultipart

    cfg = REPORT_EMAIL or {}
    if not cfg.get("enabled", True):
        logger.info("  Report email disabled in config.")
        return False

    sender = (cfg.get("sender_email") or "").strip()
    recipient = (cfg.get("recipient_email") or "").strip()
    recipient_name = (cfg.get("recipient_name") or "Sandeep Jain").strip()
    host = (cfg.get("smtp_host") or "smtp.gmail.com").strip()
    port = int(cfg.get("smtp_port") or 587)

    commented = int((summary or {}).get("commented") or 0)
    liked = int((summary or {}).get("liked") or 0)
    results = list((summary or {}).get("results") or [])
    error = str((summary or {}).get("error") or "").strip()

    stamp = datetime.now().strftime("%Y-%m-%d %H:%M")
    subject = (
        f"Excis Instagram Comments — {commented}/{IG_COMMENTS_PER_RUN} "
        f"on @{IG_TARGET_HANDLE} — {stamp}"
    )

    lines = [
        "Hello,",
        "",
        "Excis Instagram Comments cycle finished.",
        "",
        f"Account   : @{IG_MY_USERNAME} (Firefox)",
        f"Target    : @{IG_TARGET_HANDLE}",
        f"Commented : {commented}/{IG_COMMENTS_PER_RUN}",
        f"Liked     : {liked}",
    ]
    if error:
        lines.append(f"Note      : {error}")
    if log_path:
        lines.append(f"Log       : {log_path}")
    lines.append("")

    if results:
        lines.append("Posts commented:")
        for i, item in enumerate(results, start=1):
            lines.append(f"  {i}. {item.get('post_url', '')}")
            ctx = item.get("context_source") or ""
            if ctx:
                lines.append(f"     context: {ctx}")
            comment = (item.get("comment") or "").strip()
            if comment:
                preview = comment if len(comment) <= 240 else comment[:240] + "..."
                lines.append(f"     comment: {preview}")
            lines.append("")
    else:
        lines.append("No new comments were posted this run.")
        lines.append("")

    lines.extend(["Regards,", "Excis Instagram Automation"])
    body = "\n".join(lines)

    try:
        app_password = _load_gmail_app_password(sender)
    except Exception as e:
        logger.warning(f"  ⚠️  Report email skipped: could not load Gmail app password ({e})")
        return False

    if not sender or not recipient or not app_password:
        logger.warning("  ⚠️  Report email skipped: sender/recipient/password incomplete")
        return False

    try:
        mime = MIMEMultipart()
        mime["From"] = sender
        mime["To"] = recipient
        mime["Subject"] = subject
        mime.attach(MIMEText(body, "plain", "utf-8"))

        logger.info(f"  📧 Sending report email via Gmail SMTP to {recipient_name} <{recipient}>...")
        server = smtplib.SMTP(host, port, timeout=60)
        server.starttls()
        server.login(sender, app_password)
        server.sendmail(sender, recipient, mime.as_string())
        server.quit()
        logger.info(f"  ✓ Report email sent: '{subject}'")
        return True
    except Exception as e:
        logger.error(f"  ❌ Failed to send report email: {e}")
        return False

