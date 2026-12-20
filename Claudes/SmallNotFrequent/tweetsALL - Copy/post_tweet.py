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
TWITTER_CHAR_LIMIT = 280
MENTION_SETTLE_SEC = 35
MENTION_DISMISS_ROUNDS = 15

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
            time.sleep(0.12)
            box = _find_compose_box(driver, short_wait)
            box.send_keys(Keys.BACKSPACE)
            time.sleep(0.35)
        except StaleElementReferenceException:
            time.sleep(0.2)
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
        time.sleep(12)
        _dismiss_mention_dropdowns(driver, short_wait, rounds=8)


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
    for i in range(0, len(text), 40):
        seg = text[i : i + 40]
        if not seg:
            continue
        for attempt in range(4):
            try:
                box = _find_compose_box(driver, wait)
                box.send_keys(seg)
                time.sleep(0.03)
                break
            except StaleElementReferenceException:
                time.sleep(0.15)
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
    time.sleep(0.12)
    try:
        box.send_keys(Keys.DELETE)
    except StaleElementReferenceException:
        _find_compose_box(driver, wait).send_keys(Keys.DELETE)
    time.sleep(0.12)
    lines = body_text.split("\n")
    for idx, line in enumerate(lines):
        if idx > 0:
            ActionChains(driver).key_down(Keys.SHIFT).send_keys(Keys.ENTER).key_up(Keys.SHIFT).perform()
            time.sleep(0.08)
        _send_keys_chunk(driver, wait, line)
    if handles_str:
        ActionChains(driver).key_down(Keys.SHIFT).send_keys(Keys.ENTER).key_up(Keys.SHIFT).perform()
        time.sleep(0.08)
        ActionChains(driver).key_down(Keys.SHIFT).send_keys(Keys.ENTER).key_up(Keys.SHIFT).perform()
        time.sleep(0.08)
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
        "Rewrite the given text in a COMPLETELY different way each time. "
        "Vary the tone dramatically. "
        "RULES: "
        "1. Output MUST be in English only. "
        "2. If there are URLs, preserve them exactly. "
        f"3. Keep output under {max_chars} characters (strict). "
        "4. Do NOT include hashtags or @ handles — they will be added separately. "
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
            client = OpenAI(api_key=key["api_key"], base_url=key["base_url"])
            response = client.chat.completions.create(
                model=key["model"],
                messages=[
                    {"role": "system", "content": system_prompt},
                    {"role": "user", "content": f"Rewrite this for Twitter:\n{original}"},
                ],
                temperature=1.2,
                max_tokens=100,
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

    fallback = original if len(original) <= max_chars else original[: max_chars - 1].rsplit(" ", 1)[0].strip()
    tweet_diag_log(
        "post_tweet",
        f"LLM paraphrase exhausted keys, using trimmed original last_error={last_error}",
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


def connect_to_existing_firefox(port=2828):
    """
    Attach Selenium to an already-running Firefox instance via
    geckodriver's --connect-existing flag.
    """
    gecko = GeckoDriverManager().install()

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

    # Attempt 1: use the configured port
    driver = _try_connect(port)
    if driver:
        return driver

    # Attempt 2: auto-detect the actual port from netstat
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
        time.sleep(6)


def post_tweet_for_category(category: str) -> Tuple[bool, str]:
    """Posts a tweet for the given category. Returns (success_bool, log_string)"""
    driver = None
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
            return False, f"❌ Category '{category}' not found in database.\n\n{diag_paths_hint()}"
            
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
                post_button = _wait_until_post_enabled(driver, 75.0, category)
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
                post_button = _wait_until_post_enabled(driver, 60.0, category)

            tweet_save_screenshot(driver, "post_tweet", category, "04_before_post_click")
            try:
                post_button.click()
            except Exception:
                driver.execute_script("arguments[0].click();", post_button)
            time.sleep(2)
            tweet_save_screenshot(driver, "post_tweet", category, "05_after_post_click")

            time.sleep(10)  # Let it post
            tweet_save_screenshot(driver, "post_tweet", category, "06_after_wait")
            
            # Close the compose tab and detach session
            try:
                driver.close()
            except Exception:
                pass
            try:
                driver.quit()
            except Exception:
                pass
            driver = None

            log_preview = tweet_body
            tweet_diag_log(
                "post_tweet",
                f"DONE OK category={category!r} llm_key={llm_key_id!r}",
            )
            return True, (
                f"✅ Successfully posted for '{category}'.\n\n"
                f"**LLM key used:** `{llm_key_id}`\n\n"
                f"**Tweet Preview:**\n```\n{log_preview}\n```\n\n"
                f"**Diagnostics:** {diag_paths_hint()}"
            )

        except Exception as e:
            tb = traceback.format_exc()
            tweet_diag_log("post_tweet", f"SELENIUM ERROR category={category!r}: {e}\n{tb}")
            if driver:
                tweet_save_screenshot(driver, "post_tweet", category, "ERROR")
            try:
                if driver:
                    driver.close()
            except Exception:
                pass
            try:
                if driver:
                    driver.quit()
            except Exception:
                pass
            driver = None
            return False, (
                f"❌ Selenium Error for '{category}': {str(e)}\n\n"
                f"**Diagnostics:** {diag_paths_hint()}\n```\n{tb}\n```"
            )

    except Exception as e:
        tb = traceback.format_exc()
        tweet_diag_log("post_tweet", f"ERROR category={category!r}: {e}\n{tb}")
        if driver:
            try:
                tweet_save_screenshot(driver, "post_tweet", category, "ERROR_outer")
            except Exception:
                pass
            try:
                driver.close()
            except Exception:
                pass
            try:
                driver.quit()
            except Exception:
                pass
        return False, (
            f"❌ Error processing '{category}': {str(e)}\n\n"
            f"**Diagnostics:** {diag_paths_hint()}\n```\n{tb}\n```"
        )

if __name__ == "__main__":
    import sys
    if len(sys.argv) > 1:
        cat = sys.argv[1]
        print(f"Posting for {cat}...")
        success, msg = post_tweet_for_category(cat)
        print(msg)
    else:
        print("Usage: python post_tweet.py <Category>")
