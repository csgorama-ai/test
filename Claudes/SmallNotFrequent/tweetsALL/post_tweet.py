import sqlite3
import os
import json
import datetime
import time
import glob
import random
import re
import shutil
import tempfile
import traceback
from typing import Optional, Tuple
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
from webdriver_manager.firefox import GeckoDriverManager
from openai import OpenAI

from tweet_paths import (
    DB_PATH,
    LOGS_DIR,
    NVIDIA_BASE_URL,
    NVIDIA_KEYS_DIR,
    NVIDIA_MODEL,
    SCREENSHOTS_DIR,
    DEEPSEEK_KEY_PATH,
)

# ── Path diagnostic: printed to console + log at startup ──────────────────────
os.makedirs(LOGS_DIR, exist_ok=True)
_path_msg = (
    f"[tweet_paths] NVIDIA_KEYS_DIR = {NVIDIA_KEYS_DIR}  "
    f"(exists={os.path.isdir(NVIDIA_KEYS_DIR)})"
)
print(_path_msg)
with open(os.path.join(LOGS_DIR, "post_tweet.log"), "a", encoding="utf-8") as _f:
    import datetime as _dt
    _f.write(f"{_dt.datetime.now().isoformat(sep=' ', timespec='seconds')} | {_path_msg}\n")
# ──────────────────────────────────────────────────────────────────────────────


def _ensure_diag_dirs() -> None:
    os.makedirs(SCREENSHOTS_DIR, exist_ok=True)



def _slug_for_filename(s: str) -> str:
    return re.sub(r"[^\w\-.]+", "_", str(s))[:80] or "run"


def tweet_diag_log(log_basename: str, message: str) -> None:
    """Append one line to logs/<log_basename>.log (UTF-8)."""
    _ensure_diag_dirs()
    path = os.path.join(LOGS_DIR, f"{log_basename}.log")
    line = f"{datetime.datetime.now().isoformat(sep=' ', timespec='seconds')} | {message}\n"
    with open(path, "a", encoding="utf-8") as f:
        f.write(line)


def tweet_save_screenshot(
    driver: webdriver.Firefox, log_basename: str, slug: str, label: str
) -> Optional[str]:
    """Save PNG under logs/screenshots/; log path or failure. Returns file path or None."""
    _ensure_diag_dirs()
    ts = datetime.datetime.now().strftime("%Y%m%d_%H%M%S_%f")
    name = f"{log_basename}_{_slug_for_filename(slug)}_{ts}_{label}.png"
    path = os.path.join(SCREENSHOTS_DIR, name)
    try:
        driver.save_screenshot(path)
        tweet_diag_log(log_basename, f"screenshot saved: {path}")
        return path
    except Exception as ex:
        tweet_diag_log(log_basename, f"screenshot FAILED label={label!r}: {ex}")
        return None


def diag_paths_hint() -> str:
    return f"Logs: `{LOGS_DIR}` — screenshots: `{SCREENSHOTS_DIR}`"


# Full-page compose is more reliable than /compose/tweet for some sessions.
COMPOSE_URL = "https://x.com/compose/post"
TWITTER_CHAR_LIMIT = 25000
MENTION_SETTLE_SEC = 1.5
MENTION_DISMISS_ROUNDS = 3
NVIDIA_TIMEOUT = 15.0

COMPOSE_BOX_SELECTORS = (
    "div[role='textbox'][data-testid='tweetTextarea_0']",
    "div[role='textbox'][data-testid='tweetTextarea_1']",
    "div[role='textbox']",
)


def _find_compose_box(driver: webdriver.Firefox, short_wait: WebDriverWait):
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


def _insert_text_sync_react(driver: webdriver.Firefox, box, text: str) -> None:
    """insertText + synthetic input so X enables the Post button."""
    driver.execute_script(
        """
        const el = arguments[0];
        const t = arguments[1];
        el.focus();
        document.execCommand('selectAll', false, null);
        document.execCommand('insertText', false, t);
        try {
          el.dispatchEvent(new InputEvent('input', {
            bubbles: true, cancelable: true, inputType: 'insertText', data: t
          }));
        } catch (e) {
          el.dispatchEvent(new Event('input', { bubbles: true }));
        }
        el.dispatchEvent(new Event('change', { bubbles: true }));
        """,
        box,
        text,
    )


def _find_enabled_post_button(driver: webdriver.Firefox):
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


def _paraphrase_char_budget(handles_str: str, date_str: str) -> int:
    """Leave room for date line, handles, and newlines inside 280 chars."""
    footer = f"\n\n— {date_str}"
    if handles_str:
        footer += f"\n\n{handles_str}"
    overhead = len(footer) + 8
    return max(90, TWITTER_CHAR_LIMIT - overhead)


def _dismiss_mention_dropdowns(driver: webdriver.Firefox, short_wait: WebDriverWait, rounds: int = MENTION_DISMISS_ROUNDS) -> None:
    """Space+backspace wiggle with fresh compose ref — clears @mention typeahead."""
    for _ in range(rounds):
        try:
            box = _find_compose_box(driver, short_wait)
            box.send_keys(" ")
            time.sleep(0.05)
            box = _find_compose_box(driver, short_wait)
            box.send_keys(Keys.BACKSPACE)
            time.sleep(0.15)
        except StaleElementReferenceException:
            time.sleep(0.1)
        except TimeoutException:
            break


def _append_compose_text(driver: webdriver.Firefox, short_wait: WebDriverWait, text: str) -> None:
    """Append at end of composer (e.g. handles after main body)."""
    box = _find_compose_box(driver, short_wait)
    driver.execute_script(
        """
        const el = arguments[0];
        const t = arguments[1];
        el.focus();
        const sel = window.getSelection();
        const range = document.createRange();
        range.selectNodeContents(el);
        range.collapse(false);
        sel.removeAllRanges();
        sel.addRange(range);
        document.execCommand('insertText', false, t);
        try {
          el.dispatchEvent(new InputEvent('input', {
            bubbles: true, cancelable: true, inputType: 'insertText', data: t
          }));
        } catch (e) {
          el.dispatchEvent(new Event('input', { bubbles: true }));
        }
        """,
        box,
        text,
    )


def _fill_compose(
    driver: webdriver.Firefox,
    wait: WebDriverWait,
    short_wait: WebDriverWait,
    body_text: str,
    handles_str: str,
    category: str,
) -> None:
    """Insert main tweet body, settle mentions, then append handles separately."""
    box = _find_compose_box(driver, short_wait)
    ActionChains(driver).key_down(Keys.CONTROL).send_keys("a").key_up(Keys.CONTROL).perform()
    time.sleep(0.15)
    box.send_keys(Keys.DELETE)
    time.sleep(0.15)
    box = _find_compose_box(driver, short_wait)
    _insert_text_sync_react(driver, box, body_text)
    time.sleep(0.5)

    if handles_str:
        tweet_diag_log("post_tweet", f"mention settle {MENTION_SETTLE_SEC}s category={category!r}")
        time.sleep(MENTION_SETTLE_SEC)
        _dismiss_mention_dropdowns(driver, short_wait)
        _append_compose_text(driver, short_wait, f"\n\n{handles_str}")
        time.sleep(MENTION_SETTLE_SEC)
        _dismiss_mention_dropdowns(driver, short_wait)
    else:
        time.sleep(0.5)
        _dismiss_mention_dropdowns(driver, short_wait, rounds=1)


def _wait_until_post_enabled(driver: webdriver.Firefox, max_sec: float, category: str):
    deadline = time.time() + max_sec
    last_log = 0.0
    while time.time() < deadline:
        btn = _find_enabled_post_button(driver)
        if btn is not None:
            return btn
        now = time.time()
        if now - last_log >= 15:
            tweet_diag_log(
                "post_tweet",
                f"Post button still disabled category={category!r} (~{int(deadline - now)}s left)",
            )
            last_log = now
        time.sleep(0.35)
    raise TimeoutException("Post button stayed disabled (timeout)")


def _send_keys_chunk(driver: webdriver.Firefox, wait: WebDriverWait, text: str) -> None:
    for i in range(0, len(text), 200):
        seg = text[i : i + 200]
        if not seg:
            continue
        for attempt in range(4):
            try:
                box = _find_compose_box(driver, wait)
                box.send_keys(seg)
                time.sleep(0.01)
                break
            except StaleElementReferenceException:
                time.sleep(0.05)
                if attempt == 3:
                    raise


def _type_multiline_sendkeys(
    driver: webdriver.Firefox,
    wait: WebDriverWait,
    body_text: str,
    handles_str: str = "",
) -> None:
    """Fallback: real keystrokes (incl. Shift+Enter) so React picks up draft text."""
    box = _find_compose_box(driver, wait)
    ActionChains(driver).key_down(Keys.CONTROL).send_keys("a").key_up(Keys.CONTROL).perform()
    time.sleep(0.05)
    try:
        box.send_keys(Keys.DELETE)
    except StaleElementReferenceException:
        _find_compose_box(driver, wait).send_keys(Keys.DELETE)
    time.sleep(0.05)
    lines = body_text.split("\n")
    for idx, line in enumerate(lines):
        if idx > 0:
            ActionChains(driver).key_down(Keys.SHIFT).send_keys(Keys.ENTER).key_up(Keys.SHIFT).perform()
            time.sleep(0.02)
        _send_keys_chunk(driver, wait, line)
    if handles_str:
        ActionChains(driver).key_down(Keys.SHIFT).send_keys(Keys.ENTER).key_up(Keys.SHIFT).perform()
        time.sleep(0.02)
        ActionChains(driver).key_down(Keys.SHIFT).send_keys(Keys.ENTER).key_up(Keys.SHIFT).perform()
        time.sleep(0.02)
        _send_keys_chunk(driver, wait, handles_str)


def _discover_nvidia_key_files() -> list[str]:
    if not os.path.isdir(NVIDIA_KEYS_DIR):
        raise FileNotFoundError(f"NVIDIA keys directory not found at {NVIDIA_KEYS_DIR}")
    key_files = []
    for path in sorted(glob.glob(os.path.join(NVIDIA_KEYS_DIR, "*.json"))):
        name = os.path.basename(path)
        if name.startswith(("_", ".")) or ".example" in name.lower():
            continue
        if name == "expired_keys.json":
            continue
        key_files.append(path)
    if not key_files:
        raise FileNotFoundError(f"No NVIDIA key JSON files found in {NVIDIA_KEYS_DIR}")
    return key_files


def _load_nvidia_key(key_path: str) -> dict:
    with open(key_path, encoding="utf-8-sig") as f:
        data = json.load(f)
    if not isinstance(data, dict):
        raise ValueError(f"Invalid key file (not a JSON object): {key_path}")
    api_key = (data.get("api_key") or "").strip()
    if not api_key.startswith("nvapi-"):
        raise ValueError(f"Missing or invalid api_key in {key_path}")
    return {
        "key_id": os.path.basename(key_path),
        "api_key": api_key,
        "model": (data.get("model") or NVIDIA_MODEL).strip(),
        "base_url": (data.get("base_url") or NVIDIA_BASE_URL).strip(),
    }


def is_english(text: str) -> bool:
    non_latin = re.findall(
        r'[^\x00-\x7F\u00C0-\u024F\u1E00-\u1EFF\s\U0001F300-\U0001FAFF]', text
    )
    return len(non_latin) == 0

def paraphrase_via_llm(original: str, max_chars: int = 200) -> Tuple[str, str]:
    """Paraphrase via NVIDIA NIM. Returns (text, key_id e.g. key17.json)."""
    system_prompt = (
        "You are a creative tweet writer. "
        "Rewrite the given text in a different way to make it unique, but you MUST preserve all key details, specific questions, entities, and concerns (such as specific names, companies, ministries, and technical terms). "
        "Do NOT summarize or omit these core points. Vary the sentence structure and vocabulary creatively. "
        "RULES: "
        "1. Output MUST be in English only. "
        "2. If there are URLs, preserve them exactly. "
        f"3. Keep output under {max_chars} characters (strict). "
        "4. You MUST PRESERVE all #hashtags and @handles from the original text exactly as they are. Do NOT remove them. "
        "5. Return ONLY the rewritten text, no explanations or quotes."
    )

    key_files = _discover_nvidia_key_files()
    tried: set[str] = set()
    max_attempts = min(3, len(key_files))
    last_error: Optional[Exception] = None

    for attempt in range(1, max_attempts + 1):
        available = [p for p in key_files if p not in tried]
        if not available:
            break
        key_path = random.choice(available)
        tried.add(key_path)

        try:
            key = _load_nvidia_key(key_path)
        except (OSError, json.JSONDecodeError, ValueError) as e:
            last_error = e
            tweet_diag_log(
                "post_tweet",
                f"LLM key skipped file={os.path.basename(key_path)!r} error={e}",
            )
            continue

        tweet_diag_log(
            "post_tweet",
            f"LLM key selected file={key['key_id']!r} model={key['model']!r} attempt={attempt}/{max_attempts}",
        )

        try:
            client = OpenAI(api_key=key["api_key"], base_url=key["base_url"], timeout=NVIDIA_TIMEOUT, max_retries=0)
            response = client.chat.completions.create(
                model=key["model"],
                messages=[
                    {"role": "system", "content": system_prompt},
                    {"role": "user", "content": f"Rewrite this for Twitter:\n{original}"},
                ],
                temperature=1.2,
                max_tokens=100,
                timeout=NVIDIA_TIMEOUT,
            )
            result = (response.choices[0].message.content or "").strip()
            if not result:
                raise ValueError("empty LLM response")
            if not is_english(result):
                tweet_diag_log(
                    "post_tweet",
                    f"LLM non-English output key={key['key_id']!r}, retrying same key",
                )
                response = client.chat.completions.create(
                    model=key["model"],
                    messages=[
                        {"role": "system", "content": system_prompt},
                        {"role": "user", "content": f"Rewrite this for Twitter:\n{original}"},
                    ],
                    temperature=1.2,
                    max_tokens=100,
                    timeout=NVIDIA_TIMEOUT,
                )
                result = (response.choices[0].message.content or "").strip()
                if not is_english(result):
                    raise ValueError("non-English output after retry")

            tweet_diag_log(
                "post_tweet",
                f"LLM paraphrase OK key={key['key_id']!r} model={key['model']!r}",
            )
            if len(result) > max_chars:
                result = result[: max_chars - 1].rsplit(" ", 1)[0].strip() or result[:max_chars]
            return result, key["key_id"]
        except Exception as e:
            last_error = e
            tweet_diag_log(
                "post_tweet",
                f"LLM paraphrase FAIL key={key['key_id']!r} error={e}",
            )

    # Try DeepSeek fallback since NVIDIA failed
    tweet_diag_log(
        "post_tweet",
        "LLM paraphrase NVIDIA keys failed, attempting DeepSeek fallback...",
    )
    try:
        if os.path.isfile(DEEPSEEK_KEY_PATH):
            with open(DEEPSEEK_KEY_PATH, encoding="utf-8-sig") as f:
                ds_data = json.load(f)
            ds_api_key = (ds_data.get("api_key") or "").strip()
            ds_base_url = (ds_data.get("base_url") or "https://api.deepseek.com/v1").strip()
            ds_model = (ds_data.get("model") or "deepseek-chat").strip()
            
            if ds_api_key:
                tweet_diag_log(
                    "post_tweet",
                    f"LLM deepseek attempting model={ds_model!r} base_url={ds_base_url!r}",
                )
                client = OpenAI(api_key=ds_api_key, base_url=ds_base_url, timeout=10.0, max_retries=0)
                response = client.chat.completions.create(
                    model=ds_model,
                    messages=[
                        {"role": "system", "content": system_prompt},
                        {"role": "user", "content": f"Rewrite this for Twitter:\n{original}"},
                    ],
                    temperature=1.2,
                    max_tokens=100,
                    timeout=10.0,
                )
                result = (response.choices[0].message.content or "").strip()
                if result:
                    if not is_english(result):
                        tweet_diag_log(
                            "post_tweet",
                            "LLM non-English output from DeepSeek, retrying...",
                        )
                        response = client.chat.completions.create(
                            model=ds_model,
                            messages=[
                                {"role": "system", "content": system_prompt},
                                {"role": "user", "content": f"Rewrite this for Twitter:\n{original}"},
                            ],
                            temperature=1.2,
                            max_tokens=100,
                            timeout=10.0,
                        )
                        result = (response.choices[0].message.content or "").strip()
                    if is_english(result):
                        tweet_diag_log(
                            "post_tweet",
                            f"LLM paraphrase OK with DeepSeek model={ds_model!r}",
                        )
                        if len(result) > max_chars:
                            result = result[: max_chars - 1].rsplit(" ", 1)[0].strip() or result[:max_chars]
                        return result, "deepseek"
                    else:
                        raise ValueError("non-English output from DeepSeek after retry")
            else:
                tweet_diag_log("post_tweet", "DeepSeek API key is empty.")
        else:
            tweet_diag_log("post_tweet", f"DeepSeek key file not found at {DEEPSEEK_KEY_PATH}")
    except Exception as ds_err:
        tweet_diag_log(
            "post_tweet",
            f"LLM deepseek fallback FAIL: {ds_err}",
        )

    fallback = original if len(original) <= max_chars else original[: max_chars - 1].rsplit(" ", 1)[0].strip()
    tweet_diag_log(
        "post_tweet",
        f"LLM paraphrase exhausted all keys, using trimmed original last_error={last_error}",
    )
    return fallback, "none"

def detect_marionette_port() -> Optional[int]:
    """
    Ask Windows which port Firefox's Marionette server is actually listening on.
    Uses netstat to find Firefox.exe TCP LISTENING ports, then filters to known
    Marionette range (2000-65535) preferring 2828 if present.
    Returns an int port number, or None if not found.
    """
    import subprocess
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
            tweet_diag_log("post_tweet", "  ⚠️  No Firefox process found via Get-Process")
            return None

        candidate_ports = []
        for line in result.stdout.splitlines():
            parts = line.strip().split()
            if len(parts) < 5:
                continue
            pid = parts[-1].strip()
            if pid not in firefox_pids:
                continue
            # Extract port from local address
            addr = parts[1] if len(parts) >= 2 else ""
            if ":" in addr:
                try:
                    port_num = int(addr.rsplit(":", 1)[-1])
                    if 1024 <= port_num <= 65535:
                        candidate_ports.append(port_num)
                except ValueError:
                    pass

        if not candidate_ports:
            tweet_diag_log("post_tweet", "  ⚠️  No candidate Marionette ports found in netstat output")
            return None

        # Prefer 2828 if present, otherwise take the lowest port
        if 2828 in candidate_ports:
            return 2828
        return sorted(candidate_ports)[0]
    except Exception as e:
        tweet_diag_log("post_tweet", f"  ⚠️  Port auto-detect failed: {e}")
        return None


def open_firefox_via_shortcut():
    """Launch Firefox using the desktop shortcut or fallback executable."""
    import os
    import subprocess
    import time
    
    desktop = os.path.join(os.environ.get("USERPROFILE", "C:\\Users\\HP"), "Desktop")
    possible_paths = [
        os.path.join(desktop, "firefox - Shortcut.lnk"),
        os.path.join(desktop, "firefox.lnk"),
        r"C:\Users\HP\Desktop\firefox - Shortcut.lnk",
        r"C:\Users\HP\Desktop\firefox.lnk"
    ]
    
    launched = False
    for path in possible_paths:
        if os.path.exists(path):
            try:
                tweet_diag_log("post_tweet", f"Launching Firefox via shortcut: {path}")
                os.startfile(path)
                launched = True
                break
            except Exception as e:
                tweet_diag_log("post_tweet", f"Failed to start shortcut {path}: {e}")
                
    if not launched:
        # Fallback to direct executable if shortcut not found
        possible_exe_paths = [
            r"C:\Program Files\Mozilla Firefox\firefox.exe",
            r"C:\Program Files (x86)\Mozilla Firefox\firefox.exe"
        ]
        for exe in possible_exe_paths:
            if os.path.exists(exe):
                try:
                    tweet_diag_log("post_tweet", f"Fallback: launching Firefox exe: {exe} --marionette")
                    subprocess.Popen([exe, "--marionette"])
                    launched = True
                    break
                except Exception as e:
                    tweet_diag_log("post_tweet", f"Failed to start exe {exe}: {e}")
                    
    if launched:
        time.sleep(5) # Give it 5 seconds to start up
    return launched


def close_firefox(driver):
    """Close Firefox driver and the browser window itself (matching LinkedIn suite)."""
    import time
    import subprocess
    import ctypes
    from typing import Optional
    
    _WM_CLOSE = 0x0010
    
    def _hwnd_alive(hwnd) -> bool:
        try:
            return bool(hwnd) and bool(ctypes.windll.user32.IsWindow(hwnd))
        except Exception:
            return False
            
    def _pid_for_hwnd(hwnd) -> Optional[int]:
        try:
            import ctypes.wintypes as wintypes
            pid = wintypes.DWORD()
            ctypes.windll.user32.GetWindowThreadProcessId(hwnd, ctypes.byref(pid))
            return int(pid.value) if pid.value else None
        except Exception:
            return None

    # 1. Close driver session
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
            tweet_diag_log("post_tweet", "✓ Selenium session closed")
        except Exception as e:
            tweet_diag_log("post_tweet", f"⚠️ driver.quit() failed: {e}")
            try:
                driver.service.stop()
            except Exception:
                pass

    # 2. Find Firefox window and close it via OS APIs
    browser_win = None
    try:
        import pygetwindow as gw
        all_wins = gw.getAllWindows()
        for win in all_wins:
            title = win.title or ""
            tl = title.lower()
            if "firefox" in tl:
                browser_win = win
                break
    except Exception as e:
        tweet_diag_log("post_tweet", f"⚠️ pygetwindow scan failed: {e}")

    hwnd = getattr(browser_win, "_hWnd", None) if browser_win else None
    closed = False
    
    if hwnd and _hwnd_alive(hwnd):
        try:
            ctypes.windll.user32.PostMessageW(hwnd, _WM_CLOSE, 0, 0)
            tweet_diag_log("post_tweet", "Sent close signal to Firefox window")
        except Exception as e:
            tweet_diag_log("post_tweet", f"⚠️ Could not send close signal to window: {e}")
            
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
                    tweet_diag_log("post_tweet", f"✓ Firefox process tree terminated (PID {pid})")
                    closed = True
                else:
                    err = (result.stderr or result.stdout or "").strip()
                    tweet_diag_log("post_tweet", f"⚠️ taskkill PID {pid} failed: {err}")
            except Exception as e:
                tweet_diag_log("post_tweet", f"⚠️ taskkill failed: {e}")
        time.sleep(0.5)
        if not _hwnd_alive(hwnd):
            closed = True
    elif hwnd:
        closed = True

    if closed:
        tweet_diag_log("post_tweet", "✓ Browser closed")
    else:
        # Final fallback: taskkill firefox.exe by name
        try:
            subprocess.run(["taskkill", "/F", "/IM", "firefox.exe"], capture_output=True)
            tweet_diag_log("post_tweet", "✓ taskkill /F /IM firefox.exe executed as final fallback")
        except Exception as e:
            tweet_diag_log("post_tweet", f"⚠️ Final fallback taskkill failed: {e}")


def speak_text(text: str) -> None:
    """Uses Windows built-in SpeechSynthesizer via PowerShell to speak text asynchronously in background."""
    import subprocess
    import threading
    safe_text = text.replace("'", "''")
    ps_cmd = (
        f"Add-Type -AssemblyName System.Speech; "
        f"$s = New-Object System.Speech.Synthesis.SpeechSynthesizer; "
        f"$s.Speak('{safe_text}')"
    )
    try:
        p = subprocess.Popen(
            ["powershell", "-NoProfile", "-Command", ps_cmd],
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True
        )
        def _watch():
            stdout, stderr = p.communicate()
            if p.returncode != 0:
                tweet_diag_log("post_tweet", f"  ⚠️ speak_text command failed (code {p.returncode}): {stderr.strip()}")
        threading.Thread(target=_watch, daemon=True).start()
    except Exception as e:
        tweet_diag_log("post_tweet", f"  ⚠️ speak_text Popen failed: {e}")


def beep_success(extra_tone=False):
    """3-tone success beep, plus Windows system message beep for loudness."""
    import winsound
    import time
    try:
        # Play Windows system default chime (goes to speakers/headphones)
        winsound.MessageBeep(winsound.MB_OK)
        time.sleep(0.1)
    except Exception:
        pass
    try:
        # Also play standard motherboard beeps
        winsound.Beep(800,  400)
        winsound.Beep(1200, 400)
        winsound.Beep(1600, 800)
        if extra_tone:
            winsound.Beep(2000, 400)
    except Exception:
        pass


def connect_to_existing_firefox(port=2828):
    """
    Attach Selenium to an already-running Firefox instance via
    geckodriver's --connect-existing flag.
    If not running or not reachable via Marionette, terminates existing
    instances and starts a fresh one via the desktop shortcut.
    """
    try:
        gecko = GeckoDriverManager().install()
    except Exception as e:
        tweet_diag_log("post_tweet", f"  ⚠️ GeckoDriverManager().install() failed: {e}. Resolving from local cache...")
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
            tweet_diag_log("post_tweet", f"  ✓ Resolved local geckodriver from cache: {gecko}")
        else:
            gecko = "geckodriver"
            tweet_diag_log("post_tweet", "  ⚠️ No local geckodriver found in .wdm cache. Using 'geckodriver' in PATH.")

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
            tweet_diag_log("post_tweet", f"  ✓ Attached to existing Firefox (port {p})")
            return driver
        except Exception as e:
            tweet_diag_log("post_tweet", f"  ⚠️  connect on port {p} failed: {e}")
            return None

    # Attempt 1: try connecting to already open Firefox (it might already have Marionette active)
    driver = _try_connect(port)
    if driver:
        return driver

    detected = detect_marionette_port()
    if detected and detected != port:
        driver = _try_connect(detected)
        if driver:
            return driver

    # Attempt 2: If we couldn't connect, clean up non-marionette/stale instances and launch fresh via shortcut
    tweet_diag_log("post_tweet", "Firefox not responding on Marionette port. Cleaning up and launching via shortcut...")
    
    # Check if Firefox is running
    ff_running = False
    try:
        import subprocess
        pid_result = subprocess.run(
            ["powershell", "-Command",
             "Get-Process firefox -ErrorAction SilentlyContinue | Select-Object -ExpandProperty Id"],
            capture_output=True, text=True, timeout=10
        )
        ff_running = bool(pid_result.stdout.strip())
    except Exception:
        pass

    # If it was running but we couldn't connect, terminate it so we can launch a fresh marionette instance
    if ff_running:
        tweet_diag_log("post_tweet", "Firefox is running but Marionette is unreachable. Terminating existing Firefox...")
        try:
            import subprocess
            subprocess.run(["taskkill", "/F", "/IM", "firefox.exe", "/T"], capture_output=True)
            import time
            time.sleep(2)
        except Exception as e:
            tweet_diag_log("post_tweet", f"Failed to terminate Firefox: {e}")
            
    # Also clean up geckodriver to prevent conflicts
    try:
        import subprocess
        subprocess.run(["taskkill", "/F", "/IM", "geckodriver.exe"], capture_output=True)
    except Exception:
        pass

    # Launch fresh Firefox via shortcut
    if open_firefox_via_shortcut():
        # Wait and retry connection (6 retries with 3s sleep = up to 18 seconds total)
        import time
        for attempt in range(6):
            time.sleep(3)
            driver = _try_connect(port)
            if driver:
                return driver
            detected = detect_marionette_port()
            if detected and detected != port:
                driver = _try_connect(detected)
                if driver:
                    return driver

    return None


def open_new_tab(driver, url=None):
    """Open a new browser tab, switch to it, optionally navigate to url."""
    driver.execute_script("window.open('about:blank', '_blank');")
    driver.switch_to.window(driver.window_handles[-1])
    if url:
        driver.get(url)
        time.sleep(1.0)


def post_tweet_for_category(category: str) -> Tuple[bool, str, str]:
    """Posts a tweet for the given category. Returns (success_bool, log_string, llm_key_id)"""
    driver = None
    llm_key_id = "none"
    tmp_profile_dir = None
    try:
        # 1. Fetch from DB
        conn = sqlite3.connect(DB_PATH)
        cursor = conn.cursor()
        cursor.execute("SELECT * FROM tweets WHERE category=?", (category,))
        row = cursor.fetchone()
        
        if not row:
            conn.close()
            tweet_diag_log("post_tweet", f"FAIL category={category!r}: not in database")
            return False, f"❌ Category '{category}' not found in database.\n\n{diag_paths_hint()}", "none"
            
        keys = ["id", "category", "tweet_text", "daily_handle"] + [f"day_{i}" for i in range(1, 32)]
        data = dict(zip(keys, row))
        conn.close()
        
        # 2. Extract Data
        base_tweet = data["tweet_text"]
        daily_handle = data["daily_handle"] if data["daily_handle"] else ""
        
        datetime_now = datetime.datetime.now()
        day = datetime_now.day # 1-31
        
        day_handle = data[f"day_{day}"] if data[f"day_{day}"] else ""
        
        # 3. Construct handles + date (handles appended after body in composer)
        date_str = datetime_now.strftime("%d %B %Y %H:%M:%S")
        final_handles = []
        if daily_handle:
            final_handles.append(daily_handle)
        if day_handle:
            final_handles.append(day_handle)
        handles_str = " ".join(final_handles).strip()

        max_body_chars = _paraphrase_char_budget(handles_str, date_str)
        paraphrased_tweet, llm_key_id = paraphrase_via_llm(base_tweet, max_chars=max_body_chars)

        body_text = "\n".join([paraphrased_tweet.strip(), "", f"— {date_str}"]).rstrip("\n")
        tweet_body = body_text if not handles_str else f"{body_text}\n\n{handles_str}"

        if len(tweet_body) > TWITTER_CHAR_LIMIT:
            tweet_diag_log(
                "post_tweet",
                f"WARN over limit category={category!r} chars={len(tweet_body)} limit={TWITTER_CHAR_LIMIT}",
            )

        tweet_diag_log(
            "post_tweet",
            f"START category={category!r} llm_key={llm_key_id!r} "
            f"body_chars={len(body_text)} total_chars={len(tweet_body)} budget={max_body_chars}",
        )
        
        # 5. Selenium Post - Attach to existing Firefox
        tweet_diag_log("post_tweet", f"Attaching to existing Firefox for category={category!r}...")
        driver = connect_to_existing_firefox()
        if not driver:
            raise Exception(
                "Could not attach Selenium to the existing Firefox.\n"
                "Please make sure Firefox is open (and started with --marionette if needed)."
            )

        try:
            # Open x.com compose in a new tab so we don't overwrite user's open tabs
            open_new_tab(driver, COMPOSE_URL)
            tweet_save_screenshot(driver, "post_tweet", category, "01_compose_loaded")

            wait = WebDriverWait(driver, 30)
            short_wait = WebDriverWait(driver, 15)

            _fill_compose(driver, wait, short_wait, body_text, handles_str, category)
            tweet_save_screenshot(driver, "post_tweet", category, "02_after_insert")
            _dismiss_mention_dropdowns(driver, short_wait, rounds=6)

            try:
                post_button = _wait_until_post_enabled(driver, 5.0, category)
            except TimeoutException:
                tweet_diag_log(
                    "post_tweet",
                    f"Post still disabled after insert — keyboard fallback category={category!r}",
                )
                tweet_save_screenshot(driver, "post_tweet", category, "03_fallback_keyboard_pre")
                _type_multiline_sendkeys(driver, wait, body_text, handles_str)
                if handles_str:
                    time.sleep(MENTION_SETTLE_SEC)
                _dismiss_mention_dropdowns(driver, short_wait)
                post_button = _wait_until_post_enabled(driver, 30.0, category)

            tweet_save_screenshot(driver, "post_tweet", category, "04_before_post_click")
            try:
                post_button.click()
            except Exception:
                driver.execute_script("arguments[0].click();", post_button)
            time.sleep(2)
            tweet_save_screenshot(driver, "post_tweet", category, "05_after_post_click")

            time.sleep(10)  # Let it post
            tweet_save_screenshot(driver, "post_tweet", category, "06_after_wait")
            
            # Close the browser session and window
            close_firefox(driver)
            driver = None

            log_preview = tweet_body
            tweet_diag_log(
                "post_tweet",
                f"DONE OK category={category!r} llm_key={llm_key_id!r}",
            )
            beep_success()
            speak_text(f"Tweet posted for {category.replace('_', ' ')}.")
            return True, (
                f"✅ Successfully posted for '{category}'.\n\n"
                f"**LLM key used:** `{llm_key_id}`\n\n"
                f"**Tweet Preview:**\n```\n{log_preview}\n```\n\n"
                f"**Diagnostics:** {diag_paths_hint()}"
            ), llm_key_id

        except Exception as e:
            tb = traceback.format_exc()
            tweet_diag_log("post_tweet", f"SELENIUM ERROR category={category!r}: {e}\n{tb}")
            if driver:
                tweet_save_screenshot(driver, "post_tweet", category, "ERROR")
            close_firefox(driver)
            driver = None
            return False, (
                f"❌ Selenium Error for '{category}': {str(e)}\n\n"
                f"**Diagnostics:** {diag_paths_hint()}\n```\n{tb}\n```"
            ), llm_key_id

    except Exception as e:
        tb = traceback.format_exc()
        tweet_diag_log("post_tweet", f"ERROR category={category!r}: {e}\n{tb}")
        if driver:
            try:
                tweet_save_screenshot(driver, "post_tweet", category, "ERROR_outer")
            except Exception:
                pass
            close_firefox(driver)
        return False, (
            f"❌ Error processing '{category}': {str(e)}\n\n"
            f"**Diagnostics:** {diag_paths_hint()}\n```\n{tb}\n```"
        ), llm_key_id

if __name__ == "__main__":
    import sys
    if len(sys.argv) > 1:
        cat = sys.argv[1]
        print(f"Posting for {cat}...")
        success, msg, key_id = post_tweet_for_category(cat)
        print(msg)
    else:
        print("Usage: python post_tweet.py <Category>")
