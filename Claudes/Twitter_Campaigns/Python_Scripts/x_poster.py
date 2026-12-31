"""Selenium helpers for posting on X (Twitter) through an already-logged-in Firefox.
Attaches over Marionette, composes in a new tab, and closes only that tab afterwards.
"""
import os
import re
import time
import glob
import socket
import datetime
import tempfile
import subprocess
from typing import Optional

from selenium import webdriver
from selenium.webdriver.firefox.service import Service
from selenium.webdriver.firefox.options import Options
from selenium.webdriver.common.by import By
from selenium.webdriver.common.keys import Keys
from selenium.webdriver.common.action_chains import ActionChains
from selenium.webdriver.support.ui import WebDriverWait
from selenium.webdriver.support import expected_conditions as EC
from selenium.common.exceptions import (
    StaleElementReferenceException,
    NoSuchElementException,
    TimeoutException,
)

from campaign_paths import LOGS_DIR, SCREENSHOTS_DIR, MARIONETTE_PORT, IS_MAC, FIREFOX_PROFILE_DIR
import sys
# Select-all / paste modifier: Cmd on Mac, Ctrl on Windows
MOD_KEY = Keys.COMMAND if IS_MAC else Keys.CONTROL

LOG_NAME = "campaign"

# Full-page compose is more reliable than /compose/tweet for some sessions.
COMPOSE_URL = "https://x.com/compose/post"
MENTION_SETTLE_SEC = 0.5
MENTION_DISMISS_ROUNDS = 3
PASTE_SETTLE_SEC = 2.0
CLIPBOARD_ATTEMPTS = 10
CLIPBOARD_RETRY_SEC = 0.7

# X posts the text held in its Draft.js editor state, which can differ from what the page shows
# (text inserted with execCommand appears on screen but is never posted). Read the state itself.
EDITOR_STATE_JS = """
let el = arguments[0];
while (el) {
  const key = Object.keys(el).find(k => k.startsWith('__reactFiber$') || k.startsWith('__reactInternalInstance$'));
  if (key) {
    let fiber = el[key];
    while (fiber) {
      const props = fiber.memoizedProps;
      if (props && props.editorState && props.editorState.getCurrentContent) {
        return props.editorState.getCurrentContent().getPlainText();
      }
      fiber = fiber.return;
    }
  }
  el = el.parentElement;
}
return null;
"""

COMPOSE_BOX_SELECTORS = (
    "div[role='textbox'][data-testid='tweetTextarea_0']",
    "div[role='textbox'][data-testid='tweetTextarea_1']",
    "div[role='textbox']",
)


# ── Logging and screenshots ─────────────────────────────────────────────────

def diag_log(message: str) -> None:
    """Append one line to logs/campaign.log (UTF-8)."""
    os.makedirs(LOGS_DIR, exist_ok=True)
    line = f"{datetime.datetime.now().isoformat(sep=' ', timespec='seconds')} | {message}\n"
    with open(os.path.join(LOGS_DIR, f"{LOG_NAME}.log"), "a", encoding="utf-8") as f:
        f.write(line)


def save_screenshot(driver, slug: str, label: str) -> Optional[str]:
    """Save PNG under logs/screenshots/; log path or failure. Returns file path or None."""
    if driver is None:
        return None
    os.makedirs(SCREENSHOTS_DIR, exist_ok=True)
    ts = datetime.datetime.now().strftime("%Y%m%d_%H%M%S_%f")
    safe_slug = re.sub(r"[^\w\-.]+", "_", str(slug))[:80] or "run"
    path = os.path.join(SCREENSHOTS_DIR, f"{safe_slug}_{ts}_{label}.png")
    try:
        driver.save_screenshot(path)
        diag_log(f"screenshot saved: {path}")
        return path
    except Exception as ex:
        diag_log(f"screenshot FAILED label={label!r}: {ex}")
        return None


def diag_paths_hint() -> str:
    return f"Logs: {LOGS_DIR} - screenshots: {SCREENSHOTS_DIR}"


# ── Composer ────────────────────────────────────────────────────────────────

def find_compose_box(driver, short_wait: WebDriverWait):
    """Focus the real composer (tweetTextarea_*) when present."""
    last_err: Optional[Exception] = None
    for css in COMPOSE_BOX_SELECTORS:
        try:
            b = short_wait.until(EC.visibility_of_element_located((By.CSS_SELECTOR, css)))
            driver.execute_script(
                "arguments[0].scrollIntoView({block:'center'}); arguments[0].click(); arguments[0].focus();",
                b,
            )
            return b
        except Exception as e:
            last_err = e
            continue
    raise TimeoutException(f"No compose textbox found: {last_err}")


class ClipboardError(RuntimeError):
    pass


def _set_clipboard(text: str) -> None:
    """Put text on the Windows clipboard (UTF-8 via a temp file, so dashes and line breaks survive).
    Another program (e.g. screen sharing) can hold the clipboard for a moment, so busy errors are retried."""
    if IS_MAC:
        # Mac clipboard via pbcopy (UTF-8 locale so dashes / emoji survive)
        env = dict(os.environ, LANG="en_US.UTF-8", LC_ALL="en_US.UTF-8")
        result = subprocess.run(["pbcopy"], input=text.encode("utf-8"), env=env, capture_output=True, timeout=20)
        if result.returncode != 0:
            raise ClipboardError(f"pbcopy failed: exit {result.returncode}")
        return
    path = os.path.join(tempfile.gettempdir(), "x_campaign_clipboard.txt")
    with open(path, "w", encoding="utf-8") as f:
        f.write(text)
    error = ""
    for attempt in range(1, CLIPBOARD_ATTEMPTS + 1):
        result = subprocess.run(
            ["powershell", "-NoProfile", "-Command", f"Get-Content -Raw -Encoding UTF8 '{path}' | Set-Clipboard"],
            capture_output=True, text=True, timeout=20, encoding="utf-8", errors="replace",
        )
        if result.returncode == 0:
            if attempt > 1:
                diag_log(f"clipboard set on attempt {attempt}")
            return
        error = (result.stderr or "").strip().splitlines()[0] if (result.stderr or "").strip() else f"exit {result.returncode}"
        diag_log(f"clipboard busy (attempt {attempt}/{CLIPBOARD_ATTEMPTS}): {error}")
        time.sleep(CLIPBOARD_RETRY_SEC)
    raise ClipboardError(f"Windows clipboard stayed busy after {CLIPBOARD_ATTEMPTS} tries: {error}")


def _paste_text(driver, short_wait: WebDriverWait, text: str) -> None:
    """Clear the composer and paste text with a real Ctrl+V. X's editor records pasted text fully;
    typed keys get scrambled after an @mention and execCommand text is shown but never posted."""
    box = find_compose_box(driver, short_wait)
    ActionChains(driver).key_down(MOD_KEY).send_keys("a").key_up(MOD_KEY).perform()
    time.sleep(0.15)
    box.send_keys(Keys.DELETE)
    time.sleep(0.15)
    _set_clipboard(text)
    find_compose_box(driver, short_wait)
    ActionChains(driver).key_down(MOD_KEY).send_keys("v").key_up(MOD_KEY).perform()
    time.sleep(PASTE_SETTLE_SEC)


def _find_enabled_post_button(driver):
    """Return Post control when X marks it usable (aria-disabled is the usual gate)."""
    for testid in ("tweetButton", "tweetButtonInline"):
        try:
            btn = driver.find_element(By.CSS_SELECTOR, f'[data-testid="{testid}"]')
            if not btn.is_displayed():
                continue
            if (btn.get_attribute("aria-disabled") or "").strip().lower() == "true":
                continue
            if btn.get_attribute("disabled") is not None:
                continue
            return btn
        except (NoSuchElementException, StaleElementReferenceException):
            continue
    return None


def dismiss_mention_dropdowns(driver, short_wait: WebDriverWait, rounds: int = MENTION_DISMISS_ROUNDS) -> None:
    """Space+backspace wiggle with fresh compose ref - clears @mention typeahead."""
    for _ in range(rounds):
        try:
            box = find_compose_box(driver, short_wait)
            box.send_keys(" ")
            time.sleep(0.05)
            box = find_compose_box(driver, short_wait)
            box.send_keys(Keys.BACKSPACE)
            time.sleep(0.15)
        except StaleElementReferenceException:
            time.sleep(0.1)
        except TimeoutException:
            break


def full_tweet_text(body_text: str, tail_text: str) -> str:
    return f"{body_text}\n\n{tail_text}" if tail_text else body_text


def fill_compose(driver, short_wait: WebDriverWait, body_text: str, tail_text: str) -> None:
    """Paste the whole tweet (body + hashtags) in one go, then close any mention/hashtag typeahead."""
    _paste_text(driver, short_wait, full_tweet_text(body_text, tail_text))
    dismiss_mention_dropdowns(driver, short_wait)
    time.sleep(MENTION_SETTLE_SEC)


def wait_until_post_enabled(driver, max_sec: float, slug: str):
    deadline = time.time() + max_sec
    last_log = 0.0
    while time.time() < deadline:
        btn = _find_enabled_post_button(driver)
        if btn is not None:
            return btn
        now = time.time()
        if now - last_log >= 15:
            diag_log(f"Post button still disabled slug={slug!r} (~{int(deadline - now)}s left)")
            last_log = now
        time.sleep(0.35)
    raise TimeoutException("Post button stayed disabled (timeout)")


def draft_contains(draft: str, text: str) -> bool:
    """Case-insensitive; an @mention must not run on into a longer handle (@abc vs @abc_official)."""
    if text.startswith("@"):
        return re.search(re.escape(text) + r"(?!\w)", draft, re.IGNORECASE) is not None
    return text.lower() in draft.lower()


def read_draft_text(driver) -> str:
    box = find_compose_box(driver, WebDriverWait(driver, 10))
    return driver.execute_script("return arguments[0].innerText || arguments[0].textContent || '';", box) or ""


def read_editor_text(driver) -> Optional[str]:
    """Text X will actually post (its editor state); None when the editor state cannot be read."""
    box = find_compose_box(driver, WebDriverWait(driver, 10))
    return driver.execute_script(EDITOR_STATE_JS, box)


def _norm_draft(text: str) -> str:
    return re.sub(r"[ \t]+\n", "\n", (text or "").replace("\r\n", "\n")).strip()


def draft_matches(editor_text: Optional[str], expected: str) -> bool:
    return editor_text is not None and _norm_draft(editor_text) == _norm_draft(expected)


# ── Firefox attach / tabs ───────────────────────────────────────────────────

def detect_marionette_port() -> Optional[int]:
    """Find the port Firefox's Marionette server listens on (prefers 2828)."""
    if IS_MAC:
        return None  # Mac: the dedicated profile always uses MARIONETTE_PORT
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
            diag_log("  No Firefox process found via Get-Process")
            return None

        candidate_ports = []
        for line in result.stdout.splitlines():
            parts = line.strip().split()
            if len(parts) < 5 or parts[-1].strip() not in firefox_pids:
                continue
            addr = parts[1]
            if ":" in addr:
                try:
                    port_num = int(addr.rsplit(":", 1)[-1])
                    if 1024 <= port_num <= 65535:
                        candidate_ports.append(port_num)
                except ValueError:
                    pass

        if not candidate_ports:
            diag_log("  No candidate Marionette ports found in netstat output")
            return None
        if 2828 in candidate_ports:
            return 2828
        return sorted(candidate_ports)[0]
    except Exception as e:
        diag_log(f"  Port auto-detect failed: {e}")
        return None


def open_firefox_via_shortcut() -> bool:
    """Launch Firefox using the desktop shortcut or fallback executable."""
    if IS_MAC:
        return open_mac_firefox_profile()
    desktop = os.path.join(os.environ.get("USERPROFILE", "C:\\Users\\HP"), "Desktop")
    possible_paths = [
        os.path.join(desktop, "firefox - Shortcut.lnk"),
        os.path.join(desktop, "firefox.lnk"),
        r"C:\Users\HP\Desktop\firefox - Shortcut.lnk",
        r"C:\Users\HP\Desktop\firefox.lnk",
    ]
    launched = False
    for path in possible_paths:
        if os.path.exists(path):
            try:
                diag_log(f"Launching Firefox via shortcut: {path}")
                os.startfile(path)
                launched = True
                break
            except Exception as e:
                diag_log(f"Failed to start shortcut {path}: {e}")

    if not launched:
        for exe in (r"C:\Program Files\Mozilla Firefox\firefox.exe",
                    r"C:\Program Files (x86)\Mozilla Firefox\firefox.exe"):
            if os.path.exists(exe):
                try:
                    diag_log(f"Fallback: launching Firefox exe: {exe} --marionette")
                    subprocess.Popen([exe, "--marionette"])
                    launched = True
                    break
                except Exception as e:
                    diag_log(f"Failed to start exe {exe}: {e}")

    if launched:
        time.sleep(3)  # Give it 3 seconds to start up
    return launched


def open_mac_firefox_profile() -> bool:
    """Mac: open the project's dedicated Firefox profile with Marionette on MARIONETTE_PORT."""
    exe = "/Applications/Firefox.app/Contents/MacOS/firefox"
    if not os.path.exists(exe):
        diag_log(f"Firefox not found at {exe}")
        return False
    os.makedirs(FIREFOX_PROFILE_DIR, exist_ok=True)
    user_js = os.path.join(FIREFOX_PROFILE_DIR, "user.js")
    line = f'user_pref("marionette.port", {MARIONETTE_PORT});'
    existing = open(user_js, encoding="utf-8").read() if os.path.isfile(user_js) else ""
    if line not in existing:
        kept = [l for l in existing.splitlines() if "marionette.port" not in l]
        with open(user_js, "w", encoding="utf-8") as f:
            f.write("\n".join(kept + [line]) + "\n")
    diag_log(f"Launching Firefox profile {FIREFOX_PROFILE_DIR} (Marionette {MARIONETTE_PORT})")
    # 2026-12-31: Firefox can restart itself right after launch (e.g. after a forced close) and the restarted copy
    # drops "-marionette"; the environment variable survives the restart, so the automation port still opens.
    subprocess.Popen([exe, "-marionette", "-no-remote", "-profile", FIREFOX_PROFILE_DIR, "https://x.com/home"],
                     env={**os.environ, "MOZ_MARIONETTE": "1"})
    time.sleep(3)
    return True


_cached_gecko_path = None


def get_gecko_path():
    global _cached_gecko_path
    if _cached_gecko_path:
        return _cached_gecko_path
    wdm_path = os.path.join(os.environ.get("USERPROFILE") or (os.path.expanduser("~") if IS_MAC else "C:\\Users\\HP"), ".wdm")
    if os.path.exists(wdm_path):
        candidates = sorted(
            [g for g in glob.glob(os.path.join(wdm_path, "**", "geckodriver" if IS_MAC else "geckodriver.exe"), recursive=True)
             if os.path.isfile(g)],  # the .wdm cache also has a folder named geckodriver
            key=os.path.getmtime,
            reverse=True,
        )
        if candidates:
            _cached_gecko_path = candidates[0]
            return _cached_gecko_path
    try:
        from webdriver_manager.firefox import GeckoDriverManager
        _cached_gecko_path = GeckoDriverManager().install()
    except Exception:
        _cached_gecko_path = "geckodriver"
    return _cached_gecko_path


def connect_to_existing_firefox(port: int = MARIONETTE_PORT):
    """Attach Selenium to the running Firefox via geckodriver --connect-existing.
    If Marionette is unreachable, restarts Firefox via the desktop shortcut and retries."""
    gecko = get_gecko_path()

    def _is_port_open(p):
        try:
            with socket.create_connection(("127.0.0.1", p), timeout=1.0) as sock:
                # Marionette replies instantly with JSON; a frozen Firefox keeps the port open but silent.
                sock.settimeout(1.5)
                data = sock.recv(128)
                return bool(data and b"applicationType" in data)
        except Exception:
            return False

    def _try_connect(p):
        if not _is_port_open(p):
            diag_log(f"  Port {p} is closed. Skipping geckodriver hang.")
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
            diag_log(f"  Attached to existing Firefox (port {p})")
            return driver
        except Exception as e:
            diag_log(f"  connect on port {p} failed: {e}")
            return None

    driver = _try_connect(port)
    if driver:
        return driver
    detected = detect_marionette_port()
    if detected and detected != port:
        driver = _try_connect(detected)
        if driver:
            return driver

    diag_log("Firefox not responding on Marionette port. Cleaning up and launching via shortcut...")
    ff_running = False
    if IS_MAC:
        # Only ever touch this project's own Firefox profile, never LinkedIn/Naukri Firefox.
        subprocess.run(["pkill", "-f", f"-profile {FIREFOX_PROFILE_DIR}"], capture_output=True)
        subprocess.run(["pkill", "-f", f"geckodriver.*--marionette-port {MARIONETTE_PORT}"], capture_output=True)
        time.sleep(2)
    try:
        if IS_MAC:
            raise RuntimeError("skip Windows process checks")
        pid_result = subprocess.run(
            ["powershell", "-Command",
             "Get-Process firefox -ErrorAction SilentlyContinue | Select-Object -ExpandProperty Id"],
            capture_output=True, text=True, timeout=10
        )
        ff_running = bool(pid_result.stdout.strip())
    except Exception:
        pass

    if ff_running:
        diag_log("Firefox is running but Marionette is unreachable. Terminating existing Firefox...")
        try:
            subprocess.run(["taskkill", "/F", "/IM", "firefox.exe", "/T"], capture_output=True)
            time.sleep(2)
        except Exception as e:
            diag_log(f"Failed to terminate Firefox: {e}")
    try:
        if not IS_MAC:
            subprocess.run(["taskkill", "/F", "/IM", "geckodriver.exe"], capture_output=True)
    except Exception:
        pass

    if open_firefox_via_shortcut():
        for _ in range(6):
            time.sleep(2)
            driver = _try_connect(port)
            if driver:
                return driver
            detected = detect_marionette_port()
            if detected and detected != port:
                driver = _try_connect(detected)
                if driver:
                    return driver
    return None


_driver = None


def get_driver():
    """One Selenium session per run. Marionette accepts a single client, so attaching again while the
    previous session is still open looks like a frozen Firefox and would restart it for every tweet."""
    global _driver
    if _driver is not None:
        try:
            _driver.window_handles
            return _driver
        except Exception as e:
            diag_log(f"Previous Firefox session no longer usable ({str(e)[:120]}) - reconnecting")
            _driver = None
    _driver = connect_to_existing_firefox()
    return _driver


def open_new_tab(driver, url=None):
    """Open a new browser tab, switch to it, optionally navigate to url (JS navigation avoids X's SPA load timeout)."""
    driver.execute_script("window.open('about:blank', '_blank');")
    driver.switch_to.window(driver.window_handles[-1])
    if url:
        try:
            driver.execute_script("window.location.href = arguments[0];", url)
            time.sleep(2.0)  # Let X's SPA bootstrap
        except Exception as e:
            diag_log(f"JS navigation failed ({e}), falling back to driver.get()...")
            try:
                driver.set_page_load_timeout(30)
                driver.get(url)
            except Exception:
                pass  # Even if it times out, the compose page may still appear
            finally:
                try:
                    driver.set_page_load_timeout(60)
                except Exception:
                    pass
        time.sleep(0.5)


def close_compose_tab(driver) -> None:
    """Close only the compose tab, leaving Firefox and other tabs open."""
    if driver is None:
        return
    try:
        current = driver.current_window_handle
        if len(driver.window_handles) > 1:
            driver.close()
            remaining = [h for h in driver.window_handles if h != current]
            driver.switch_to.window(remaining[0] if remaining else driver.window_handles[0])
            diag_log("Compose tab closed; Firefox remains open.")
        else:
            driver.get("about:blank")
            diag_log("Compose tab navigated to about:blank (only tab); Firefox remains open.")
    except Exception as e:
        diag_log(f"close_compose_tab warning: {e}")


# ── Sound ───────────────────────────────────────────────────────────────────

def speak_text(text: str) -> None:
    """Speak text in the background with Windows SpeechSynthesizer."""
    if IS_MAC:
        try:
            subprocess.Popen(["say", text], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        except Exception as e:
            diag_log(f"  say failed: {e}")
        return
    safe_text = text.replace("'", "''")
    ps_cmd = (
        "Add-Type -AssemblyName System.Speech; "
        "$s = New-Object System.Speech.Synthesis.SpeechSynthesizer; "
        f"$s.Speak('{safe_text}')"
    )
    try:
        subprocess.Popen(["powershell", "-NoProfile", "-Command", ps_cmd],
                         stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    except Exception as e:
        diag_log(f"  speak_text Popen failed: {e}")


def beep_success():
    """3-tone success beep, plus Windows system message beep for loudness."""
    if IS_MAC:
        subprocess.Popen(["afplay", "/System/Library/Sounds/Glass.aiff"], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        return
    try:
        import winsound
        winsound.MessageBeep(winsound.MB_OK)
        time.sleep(0.1)
        winsound.Beep(800, 400)
        winsound.Beep(1200, 400)
        winsound.Beep(1600, 800)
    except Exception:
        pass


# ── One post ────────────────────────────────────────────────────────────────

# ── 2026-12-16: X's new composer ────────────────────────────────────────────
# Since about 15 Dec X shows a plain <textarea placeholder="What's happening?"> with a <button>Post</button> in the
# same form (no data-testid, no draft-js editor), so the paste helpers above find no box ("No compose textbox found").
# New path: x.com/home composer, type key by key, check the box holds exactly the tweet, pause, Post, confirm the box
# cleared. If the old editor is shown instead, post_tweet falls back to the paste path.
HOME_URL = "https://x.com/home"
TEXTAREA_JS = """
    const tas = [...document.querySelectorAll('textarea')].filter(t => (t.offsetWidth || t.offsetHeight) &&
        /what.s happening|post your reply|add another/i.test(t.getAttribute('placeholder') || t.getAttribute('aria-label') || ''));
    return tas[0] || null;"""
TEXTAREA_POST_JS = """
    const ta = arguments[0];
    const scope = (ta && (ta.form || ta.closest('form'))) || document;
    const b = [...scope.querySelectorAll('button')].filter(b => (b.innerText || '').trim() === 'Post' && (b.offsetWidth || b.offsetHeight));
    return b[0] || null;"""
TEXTAREA_CLEAR_JS = """const el = arguments[0];
    const set = Object.getOwnPropertyDescriptor(HTMLTextAreaElement.prototype, 'value').set;
    set.call(el, ''); el.dispatchEvent(new Event('input', {bubbles: true})); return el.value;"""


def _find_textarea(driver, tries: int = 10):
    for _ in range(tries):
        try:
            box = driver.execute_script(TEXTAREA_JS)
        except Exception:
            box = None
        if box:
            return box
        time.sleep(1.5)
    return None


def _post_via_textarea(driver, expected: str, must_contain: list, slug: str):
    """(success, error, count_attempt), or None when this page has no plain textarea composer (old editor)."""
    import random
    driver.execute_script("window.location.href = arguments[0];", HOME_URL)
    time.sleep(random.uniform(8, 12))                          # page load, human pace
    box = _find_textarea(driver)
    if box is None:
        return None
    save_screenshot(driver, slug, "01_home_loaded")
    driver.execute_script("arguments[0].scrollIntoView({block:'center'}); arguments[0].focus();", box)
    box.click()
    time.sleep(random.uniform(0.6, 1.8))
    for _ in range(3):                                         # X can keep an unsent draft in the box
        if not (driver.execute_script("return arguments[0].value", box) or ""):
            break
        driver.execute_script(TEXTAREA_CLEAR_JS, box)
        time.sleep(0.5)
        if driver.execute_script("return arguments[0].value", box):
            ActionChains(driver).key_down(MOD_KEY).send_keys("a").key_up(MOD_KEY).perform()
            box.send_keys(Keys.BACKSPACE)
            time.sleep(0.5)
    if driver.execute_script("return arguments[0].value", box):
        save_screenshot(driver, slug, "ERROR_box_not_empty")
        return False, "the composer held text that could not be cleared - not posted", True
    for ch in expected:                                        # human typing, 60-140 ms per key
        box.send_keys(ch)
        time.sleep(random.uniform(0.06, 0.14))
    time.sleep(random.uniform(1.5, 3))
    value = driver.execute_script("return arguments[0].value", box) or ""
    save_screenshot(driver, slug, "02_typed")
    missing = [s for s in must_contain if not draft_contains(value, s)]
    if missing or _norm_draft(value) != _norm_draft(expected):
        return False, (f"box holds {len(value)}/{len(expected)} chars"
                       + (f", missing {missing}" if missing else "") + ", not the exact tweet - not posted"), True
    btn = None
    for _ in range(20):
        btn = driver.execute_script(TEXTAREA_POST_JS, box)
        if btn is not None and btn.is_enabled():
            break
        time.sleep(0.5)
    if btn is None or not btn.is_enabled():
        save_screenshot(driver, slug, "ERROR_post_disabled")
        return False, "Post button stayed disabled - not posted", True
    time.sleep(random.uniform(0.6, 1.8))                       # pause before the click
    btn.click()
    for _ in range(20):                                        # posted = X empties the box
        time.sleep(1)
        try:
            if not (driver.execute_script("return arguments[0].value", box) or "").strip():
                save_screenshot(driver, slug, "03_posted")
                return True, "", True
        except Exception:
            again = _find_textarea(driver, tries=2)
            if again is not None and not (driver.execute_script("return arguments[0].value", again) or "").strip():
                save_screenshot(driver, slug, "03_posted")
                return True, "", True
    save_screenshot(driver, slug, "ERROR_not_cleared")
    return False, "clicked Post but the box did not clear within 20 s - check the account before posting again", True


def post_tweet(body_text: str, tail_text: str, must_contain: list, slug: str):
    """Post one tweet in a new tab. Returns (success, error, count_attempt).
    Post is clicked only when X's editor holds the whole tweet (body + tail) and every must_contain string
    (e.g. the @handle and URL).
    count_attempt is False when Firefox could not be attached or the draft could not be read (not the target's fault)."""
    import traceback

    driver = get_driver()
    if not driver:
        return False, "Could not attach Selenium to the existing Firefox.", False
    try:
        open_new_tab(driver, None)
        result = _post_via_textarea(driver, full_tweet_text(body_text, tail_text), must_contain, slug)
        if result is not None:
            return result
        diag_log(f"no plain textarea composer slug={slug!r} - using the old editor path")
        driver.execute_script("window.location.href = arguments[0];", COMPOSE_URL)
        time.sleep(2.5)
        save_screenshot(driver, slug, "01_compose_loaded")

        short_wait = WebDriverWait(driver, 15)

        expected = full_tweet_text(body_text, tail_text)
        fill_compose(driver, short_wait, body_text, tail_text)
        save_screenshot(driver, slug, "02_after_insert")

        editor_text = read_editor_text(driver)
        if not draft_matches(editor_text, expected):
            diag_log(f"Draft incomplete after paste ({len(editor_text or '')}/{len(expected)} chars) "
                     f"- pasting again slug={slug!r}")
            save_screenshot(driver, slug, "03_repaste_pre")
            fill_compose(driver, short_wait, body_text, tail_text)

        post_button = wait_until_post_enabled(driver, 30.0, slug)

        editor_text = read_editor_text(driver)
        if editor_text is None:
            save_screenshot(driver, slug, "ERROR_draft_check")
            return False, "could not read X's editor text, so the draft could not be verified (not posted)", False
        missing = [s for s in must_contain if not draft_contains(editor_text, s)]
        if missing or not draft_matches(editor_text, expected):
            save_screenshot(driver, slug, "ERROR_draft_check")
            return False, (f"draft in X's editor does not match the tweet ({len(editor_text)}/{len(expected)} chars"
                           + (f", missing {missing}" if missing else "") + ") - not posted"), True

        save_screenshot(driver, slug, "04_before_post_click")
        try:
            post_button.click()
        except Exception:
            driver.execute_script("arguments[0].click();", post_button)
        time.sleep(2)
        save_screenshot(driver, slug, "05_after_post_click")
        time.sleep(5)  # Let it post
        save_screenshot(driver, slug, "06_after_wait")
        return True, "", True
    except ClipboardError as e:
        diag_log(f"CLIPBOARD ERROR slug={slug!r}: {e}")
        save_screenshot(driver, slug, "ERROR")
        return False, f"{e} (not posted; close any app holding the clipboard, e.g. screen sharing, and rerun)", False
    except Exception as e:
        diag_log(f"SELENIUM ERROR slug={slug!r}: {e}\n{traceback.format_exc()}")
        save_screenshot(driver, slug, "ERROR")
        return False, f"Selenium error: {str(e)[:300]}", True
    finally:
        close_compose_tab(driver)
