# Zhiring_utils.py
import os
import re
import json
import time
import random
import sys
import ctypes
try:
    import winsound
except ImportError:  # Mac
    winsound = None
import smtplib
import subprocess
from ctypes import wintypes
from datetime import datetime
from email.mime.multipart import MIMEMultipart
from email.mime.text import MIMEText
from email.mime.application import MIMEApplication
from email.utils import formataddr, make_msgid, formatdate

from selenium import webdriver
from selenium.webdriver.firefox.options import Options
from selenium.webdriver.firefox.service import Service
from webdriver_manager.firefox import GeckoDriverManager

from Zhiring_config import (
    logger, MARIONETTE_PORT, HUMAN_DELAY_MIN, HUMAN_DELAY_MAX, SCROLL_PX,
    PYGETWINDOW_AVAILABLE, SENDER_EMAIL, SENDER_NAME, EMAIL_CONFIG_PATH,
    CV_PATH, CV_ATTACHMENT_NAME, REPLY_TO, SIGNATURE_LINES, SUMMARY_EMAIL_TO,
    BREVO_MAIL_CONFIG_PATH, SOURCES_JSON, load_json_config
)

if PYGETWINDOW_AVAILABLE:
    import pygetwindow as gw

_WM_CLOSE = 0x0010


def speak_text(text: str) -> None:
    """Uses Windows built-in SpeechSynthesizer via PowerShell to speak text asynchronously in background."""
    if sys.platform == "darwin":
        # Mac: built-in text-to-speech
        try:
            subprocess.Popen(["say", text], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        except Exception:
            pass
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


# ==================== PROFILE SOURCES ====================
def _profile_slug(url: str) -> str:
    m = re.search(r"linkedin\.com/in/([^/?#]+)", url or "", re.I)
    return m.group(1).lower() if m else ""


def add_profile_to_sources(name: str, url: str, note: str = "") -> bool:
    """Append a LinkedIn profile (enabled) to config/hiring_sources.json unless it is already
    listed — enabled or not, so a profile switched off by hand stays off. True if added."""
    slug = _profile_slug(url)
    if not slug:
        return False
    sources = load_json_config(SOURCES_JSON)
    if not sources:
        logger.warning("  ⚠️ hiring_sources.json missing or unreadable — profile not added")
        return False
    profiles = sources.setdefault("profiles", [])
    if any(_profile_slug(p.get("url")) == slug for p in profiles):
        logger.info(f"  👥 Profile already in hiring_sources.json: {url}")
        return False
    profiles.append({
        "name": name or slug,
        "url": f"https://www.linkedin.com/in/{slug}/",
        "enabled": True,
        "added_on": datetime.now().strftime("%Y-%m-%d"),
        "added_for": note,
    })
    try:
        tmp = SOURCES_JSON + ".tmp"
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump(sources, f, indent=2, ensure_ascii=False)
            f.write("\n")
        os.replace(tmp, SOURCES_JSON)
    except Exception as e:
        logger.warning(f"  ⚠️ Could not update hiring_sources.json: {e}")
        return False
    logger.info(f"  👥 Profile added to hiring_sources.json for future cycles: {name or slug} ({url})")
    return True


# ==================== BROWSER ====================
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
    """Close Firefox after the run.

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


def is_fatal_driver_error(driver, exception) -> bool:
    """Check if the exception or driver state indicates a fatal session failure."""
    if not driver:
        return True
    ex_msg = str(exception).lower()
    fatal_indicators = [
        "invalid session id", "no such session", "session not created",
        "failed to establish a new connection", "connection refused", "broken pipe",
        "max retries exceeded", "read timed out", "unreachablebrowsersexception",
    ]
    if any(ind in ex_msg for ind in fatal_indicators):
        return True
    try:
        driver.current_url
        return False
    except Exception:
        return True


def find_suite_browser_window():
    """
    Find a Firefox window for automation.
    Prefers a window whose title contains 'LinkedIn'; otherwise any Firefox window.
    Requires 'firefox' in the title so File Explorer folders are never matched.
    Returns (window, mode) or (None, None).
    """
    if not PYGETWINDOW_AVAILABLE:
        logger.error("❌ pygetwindow is not installed.")
        logger.error("   Run:  pip install pygetwindow")
        return None, None
    try:
        all_wins = gw.getAllWindows()
        logger.info(f"  Scanning {len(all_wins)} open windows...")
        firefox_fallback_win = None
        for win in all_wins:
            title = win.title or ""
            tl = title.lower()
            if "firefox" not in tl:
                continue
            if "linkedin" in tl:
                logger.info(f"  🔍 Found LinkedIn Firefox window: '{title}'")
                return win, "linkedin"
            if firefox_fallback_win is None:
                firefox_fallback_win = win
        if firefox_fallback_win:
            logger.info(f"  🔍 LinkedIn not found in title — using fallback Firefox window: '{firefox_fallback_win.title}'")
            return firefox_fallback_win, "firefox"
    except Exception as e:
        logger.error(f"❌ pygetwindow scan failed: {e}")
    return None, None


def cleanup_leftover_browsers():
    """Find and close any leftover Firefox browser window used by the run."""
    if sys.platform == "darwin":
        # Mac: the public browser is closed by the suite itself; never touch other Firefox windows.
        return
    try:
        browser_win, _ = find_suite_browser_window()
        if browser_win:
            logger.info("🧹 Closing remaining Firefox browser window...")
            close_browser(None, browser_win)
    except Exception as e:
        logger.warning(f"⚠️  Error during leftover browser cleanup: {e}")


def verify_browser_session(driver) -> bool:
    """Confirm the attached Firefox tab looks logged in to LinkedIn."""
    logger.info("\n🔐 Verifying LinkedIn session...")
    try:
        cur_url = driver.current_url.lower()
    except Exception:
        cur_url = ""
    if any(x in cur_url for x in ["login", "authwall", "signup", "checkpoint"]):
        logger.error("❌ The Firefox window is not logged in to LinkedIn.")
        logger.error("   Please log in at https://www.linkedin.com then run again.")
        return False
    logger.info(f"  ✓ Session OK — current page: {driver.current_url[:80]}")
    return True


def bring_window_to_front(win):
    """Focus a window using the ctypes ALT-key trick (bypasses Windows' focus-steal prevention)."""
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
    Ask Windows which port Firefox's Marionette server is listening on
    (netstat LISTENING ports owned by firefox.exe, preferring 2828).
    Returns an int port number, or None if not found.
    """
    try:
        result = subprocess.run(
            ["powershell", "-Command", "netstat -ano | Select-String 'LISTENING'"],
            capture_output=True, text=True, timeout=10, encoding="utf-8", errors="replace"
        )
        pid_result = subprocess.run(
            ["powershell", "-Command",
             "Get-Process firefox -ErrorAction SilentlyContinue | Select-Object -ExpandProperty Id"],
            capture_output=True, text=True, timeout=10, encoding="utf-8", errors="replace"
        )
        firefox_pids = set(pid_result.stdout.strip().split())
        if not firefox_pids:
            logger.warning("  ⚠️  No Firefox process found via Get-Process")
            return None

        candidate_ports = []
        for line in result.stdout.splitlines():
            parts = line.strip().split()
            if len(parts) < 5:
                continue
            if parts[-1].strip() not in firefox_pids:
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
    """
    Attach Selenium to an already-running Firefox (started with --marionette)
    via geckodriver's --connect-existing flag. Returns a WebDriver or None.
    """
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
                key=os.path.getmtime, reverse=True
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
            service = Service(gecko, service_args=['--marionette-port', str(p), '--connect-existing'])
            driver = webdriver.Firefox(service=service, options=options)
            driver.set_page_load_timeout(60)
            try:
                driver.execute_script("Object.defineProperty(navigator, 'webdriver', {get: () => undefined})")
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


def get_browser_for_task():
    """
    Ensure Firefox is running with Marionette enabled, find the window,
    bring it to front, connect Selenium, and verify the LinkedIn session.
    Returns (driver, browser_win) or (None, None).
    """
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
            subprocess.Popen([ff_exe, "--marionette", "https://www.linkedin.com"])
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

    browser_win, _ = find_suite_browser_window()
    if not browser_win:
        time.sleep(2)
        browser_win, _ = find_suite_browser_window()
    if not browser_win:
        logger.warning("  ⚠️ No Firefox window found (proceeding in background mode).")
    if browser_win:
        bring_window_to_front(browser_win)

    actual_port = detect_marionette_port() or MARIONETTE_PORT
    logger.info(f"  🔌 Attaching Selenium to existing Firefox (Marionette port {actual_port})...")
    driver = connect_to_existing_firefox(actual_port)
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


# ==================== SHARED HELPERS ====================
def js(driver, script, *args):
    try:
        return driver.execute_script(script, *args)
    except Exception as e:
        logger.debug(f"JS exec failed: {e}")
        return None


def human_delay(min_s=HUMAN_DELAY_MIN, max_s=HUMAN_DELAY_MAX):
    time.sleep(random.uniform(min_s, max_s))


def scroll_down(driver, px=SCROLL_PX):
    driver.execute_script(f"window.scrollBy({{top: {px}, left: 0, behavior: 'smooth'}});")
    human_delay(0.8, 1.5)   # wait for smooth scroll animation to finish


def _read_clipboard():
    if sys.platform == "darwin":
        try:
            return (subprocess.run(["pbpaste"], capture_output=True, text=True, timeout=5).stdout or "").strip()
        except Exception:
            return ""
    try:
        result = subprocess.run(
            ["powershell", "-Command", "Get-Clipboard"],
            capture_output=True, text=True, timeout=5, encoding="utf-8", errors="replace"
        )
        return (result.stdout or "").strip()
    except Exception:
        return ""


# ==================== EMAIL (Gmail SMTP + app password) ====================
def _load_app_password() -> str:
    """App password for SENDER_EMAIL from email_config729.json ({"profiles": {email: password}})."""
    with open(EMAIL_CONFIG_PATH, "r", encoding="utf-8-sig") as f:
        config = json.load(f)
    profiles = config.get("profiles", {})
    password = profiles.get(SENDER_EMAIL)
    if not password:
        raise ValueError(f"No app password for {SENDER_EMAIL} in {EMAIL_CONFIG_PATH}")
    return password.replace(" ", "")


def build_signature() -> str:
    return "Best regards,\n" + "\n".join(SIGNATURE_LINES)


def check_smtp_login() -> bool:
    """Log in to Gmail SMTP without sending anything (validates the app password)."""
    try:
        password = _load_app_password()
        server = smtplib.SMTP("smtp.gmail.com", 587, timeout=30)
        server.starttls()
        server.login(SENDER_EMAIL, password)
        server.quit()
        logger.info(f"  ✅ Gmail SMTP login OK for {SENDER_EMAIL}")
        return True
    except Exception as e:
        logger.error(f"  ❌ Gmail SMTP login failed for {SENDER_EMAIL}: {e}")
        return False


def _pdf_attachment_name(name: str | None, fallback_path: str) -> str:
    """Force the email attachment filename to end in .pdf."""
    base = (name or "").strip() or os.path.basename(fallback_path) or "CV.pdf"
    stem, _ext = os.path.splitext(base)
    return f"{stem or 'CV'}.pdf"


def ensure_cv_pdf(source_path: str) -> str | None:
    """
    Return a PDF path for attaching. Word/docx sources are converted via Word COM
    (sibling .pdf next to the source). Existing PDFs are reused when still fresh.
    """
    path = os.path.abspath(source_path or "")
    if not path or not os.path.exists(path):
        logger.error(f"❌ CV not found: {source_path}")
        return None
    ext = os.path.splitext(path)[1].lower()
    if ext == ".pdf":
        return path
    if ext not in (".docx", ".doc"):
        logger.error(f"❌ CV must be .docx/.doc/.pdf to attach as PDF: {path}")
        return None

    pdf_path = os.path.splitext(path)[0] + ".pdf"
    try:
        if os.path.exists(pdf_path) and os.path.getmtime(pdf_path) >= os.path.getmtime(path):
            logger.info(f"  📄 Reusing existing CV PDF: {pdf_path}")
            return pdf_path
    except OSError:
        pass

    if sys.platform == "darwin":
        return _mac_word_to_pdf(path, pdf_path)

    word = None
    doc = None
    try:
        import win32com.client  # type: ignore

        logger.info(f"  📄 Converting CV to PDF via Word: {os.path.basename(path)}")
        word = win32com.client.Dispatch("Word.Application")
        word.Visible = False
        try:
            word.DisplayAlerts = 0
        except Exception:
            pass
        doc = word.Documents.Open(path, ReadOnly=True)
        # 17 = wdExportFormatPDF
        doc.ExportAsFixedFormat(pdf_path, 17)
        if not os.path.exists(pdf_path) or os.path.getsize(pdf_path) < 100:
            logger.error(f"❌ PDF conversion produced no usable file: {pdf_path}")
            return None
        logger.info(f"  ✓ CV PDF ready: {pdf_path}")
        return pdf_path
    except Exception as e:
        logger.error(f"❌ Failed to convert CV to PDF: {e}")
        return None
    finally:
        try:
            if doc is not None:
                doc.Close(False)
        except Exception:
            pass
        try:
            if word is not None:
                word.Quit()
        except Exception:
            pass


def _mac_word_to_pdf(path: str, pdf_path: str) -> str | None:
    """Mac: headless LibreOffice converts the .docx to PDF next to the source (no GUI, no dialogs)."""
    soffice = "/Applications/LibreOffice.app/Contents/MacOS/soffice"
    if not os.path.exists(soffice):
        logger.error("❌ LibreOffice not installed (brew install --cask libreoffice) — cannot make CV PDF")
        return None
    logger.info(f"  📄 Converting CV to PDF via LibreOffice (Mac): {os.path.basename(path)}")
    out_dir = os.path.dirname(pdf_path)
    # Own profile dir so a running LibreOffice window never blocks the headless run.
    profile = "file://" + os.path.expanduser("~/.cache/hiring_lo_profile")
    cmd = [soffice, f"-env:UserInstallation={profile}", "--headless", "--norestore",
           "--convert-to", "pdf", "--outdir", out_dir, path]
    try:
        res = subprocess.run(cmd, capture_output=True, text=True, timeout=180)
        produced = os.path.join(out_dir, os.path.splitext(os.path.basename(path))[0] + ".pdf")
        if produced != pdf_path and os.path.exists(produced):
            os.replace(produced, pdf_path)
        if res.returncode == 0 and os.path.exists(pdf_path) and os.path.getsize(pdf_path) >= 100:
            logger.info(f"  ✓ CV PDF ready: {pdf_path}")
            return pdf_path
        logger.error(f"❌ PDF conversion failed: {(res.stderr or res.stdout).strip()[:300]}")
        return None
    except Exception as e:
        logger.error(f"❌ Failed to convert CV to PDF: {e}")
        return None


def _attach_cv(msg: MIMEMultipart, cv_path: str | None = None, attachment_name: str | None = None) -> bool:
    """Attach the CV as PDF (converts .docx/.doc via Word when needed)."""
    path = cv_path or CV_PATH
    pdf_path = ensure_cv_pdf(path)
    if not pdf_path:
        return False
    name = _pdf_attachment_name(attachment_name or CV_ATTACHMENT_NAME, pdf_path)
    with open(pdf_path, "rb") as f:
        part = MIMEApplication(f.read(), _subtype="pdf", Name=name)
    part["Content-Disposition"] = f'attachment; filename="{name}"'
    msg.attach(part)
    return True


def send_application_email(
    to_email: str,
    subject: str,
    body: str,
    cv_path: str | None = None,
    attachment_name: str | None = None,
) -> bool:
    """Send a single-job application from Gmail (SENDER_EMAIL) with the CV attached."""
    try:
        password = _load_app_password()
    except Exception as e:
        logger.error(f"❌ Error reading email config: {e}")
        return False

    full_body = f"{body.rstrip()}\n\n{build_signature()}\n"
    display = _pdf_attachment_name(attachment_name or CV_ATTACHMENT_NAME, cv_path or CV_PATH)
    try:
        msg = MIMEMultipart()
        msg['From'] = formataddr((SENDER_NAME, SENDER_EMAIL))
        msg['To'] = to_email
        msg['Subject'] = subject
        msg['Date'] = formatdate(localtime=True)
        msg['Message-ID'] = make_msgid(domain=SENDER_EMAIL.split("@", 1)[-1])
        if REPLY_TO:
            msg['Reply-To'] = REPLY_TO
        msg.attach(MIMEText(full_body, 'plain', 'utf-8'))
        if not _attach_cv(msg, cv_path=cv_path, attachment_name=display):
            return False

        logger.info(f"📨 Sending application email from {SENDER_EMAIL} to {to_email}...")
        server = smtplib.SMTP("smtp.gmail.com", 587, timeout=60)
        server.starttls()
        server.login(SENDER_EMAIL, password)
        server.sendmail(SENDER_EMAIL, [to_email], msg.as_string())
        server.quit()
        logger.info(f"🎉 Application email sent to {to_email} (CV attached: {display})")
        return True
    except Exception as e:
        logger.error(f"❌ Failed to send application email to {to_email}: {e}")
        return False


def send_application_email_brevo(
    to_email: str,
    subject: str,
    body: str,
    cv_path: str | None = None,
    attachment_name: str | None = None,
) -> bool:
    """
    Send via Brevo SMTP (bulk / email-collection posts only) with the CV attached.
    From = Brevo verified sender (quizsandeep); Reply-To = SENDER_EMAIL so replies land in Gmail.
    Single-email hiring posts must keep using send_application_email (Gmail).
    """
    cfg = load_json_config(BREVO_MAIL_CONFIG_PATH)
    smtp = cfg.get("smtp") or {}
    brevo = cfg.get("brevo") or {}
    sender = brevo.get("sender") or {}
    host = (smtp.get("host") or "").strip()
    port = int(smtp.get("port") or 587)
    login = (smtp.get("login") or "").strip()
    password = (smtp.get("password") or "").strip()
    from_email = (sender.get("email") or "").strip()
    from_name = (sender.get("name") or SENDER_NAME).strip() or from_email
    if not all([host, login, password, from_email]):
        logger.error(f"❌ Brevo mail config incomplete: {BREVO_MAIL_CONFIG_PATH}")
        return False

    full_body = f"{body.rstrip()}\n\n{build_signature()}\n"
    reply_to = REPLY_TO or SENDER_EMAIL
    display = _pdf_attachment_name(attachment_name or CV_ATTACHMENT_NAME, cv_path or CV_PATH)
    try:
        msg = MIMEMultipart()
        msg['From'] = formataddr((from_name, from_email))
        msg['To'] = to_email
        msg['Subject'] = subject
        msg['Date'] = formatdate(localtime=True)
        msg['Message-ID'] = make_msgid(domain=from_email.split("@", 1)[-1])
        if reply_to:
            msg['Reply-To'] = reply_to
        msg.attach(MIMEText(full_body, 'plain', 'utf-8'))
        if not _attach_cv(msg, cv_path=cv_path, attachment_name=display):
            return False

        logger.info(f"📨 Brevo send from {from_email} to {to_email} (Reply-To: {reply_to})...")
        server = smtplib.SMTP(host, port, timeout=60)
        if smtp.get("use_tls", True):
            server.starttls()
        server.login(login, password)
        server.sendmail(from_email, [to_email], msg.as_string())
        server.quit()
        logger.info(f"🎉 Brevo email sent to {to_email} (CV attached: {display})")
        return True
    except Exception as e:
        logger.error(f"❌ Brevo send failed for {to_email}: {e}")
        return False


def send_summary_email(subject: str, summary_text: str, log_path: str | None = None) -> bool:
    """Email the run summary to SUMMARY_EMAIL_TO from SENDER_EMAIL, log file attached. Returns True on success."""
    if not SUMMARY_EMAIL_TO:
        return False
    try:
        password = _load_app_password()
    except Exception as e:
        logger.error(f"❌ Error reading email config for the summary email: {e}")
        return False

    try:
        msg = MIMEMultipart()
        msg['From'] = formataddr((SENDER_NAME, SENDER_EMAIL))
        msg['To'] = SUMMARY_EMAIL_TO
        msg['Subject'] = subject
        msg['Date'] = formatdate(localtime=True)
        msg['Message-ID'] = make_msgid(domain=SENDER_EMAIL.split("@", 1)[-1])
        msg.attach(MIMEText(summary_text, 'plain', 'utf-8'))

        if log_path and os.path.exists(log_path):
            filename = os.path.basename(log_path)
            try:
                with open(log_path, "rb") as f:
                    part = MIMEApplication(f.read(), Name=filename)
                part['Content-Disposition'] = f'attachment; filename="{filename}"'
                msg.attach(part)
            except Exception as e:
                logger.warning(f"⚠️ Could not attach log file to the summary email: {e}")

        logger.info(f"📨 Sending summary email to {SUMMARY_EMAIL_TO}...")
        server = smtplib.SMTP("smtp.gmail.com", 587, timeout=60)
        server.starttls()
        server.login(SENDER_EMAIL, password)
        server.sendmail(SENDER_EMAIL, [SUMMARY_EMAIL_TO], msg.as_string())
        server.quit()
        logger.info(f"🎉 Summary email sent to {SUMMARY_EMAIL_TO}")
        return True
    except Exception as e:
        logger.error(f"❌ Failed to send summary email to {SUMMARY_EMAIL_TO}: {e}")
        return False
