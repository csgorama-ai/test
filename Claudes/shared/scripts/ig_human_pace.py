# ig_human_pace.py
# Human-speed pacing + Instagram block guard shared by the Instagram automations
# (Excis, Instagram_Automation, Instagram_College_Comments).
# Implements section 3 of Claudes/AGENTS.md ("Network activity must be human speed"):
#   - 60-150 s between likes / comments / follows / DMs        -> pace_action()
#   - 6-15 s between page loads / API reads (profile scrolls)   -> open_page(), scroll_pause()
#   - 0.6-1.8 s think pause before every click                  -> click_pause()
#   - key-by-key typing, 60-140 ms per key                      -> type_human()
#   - stop at once on "Try again later" / "Action blocked" / "We restrict certain activity" /
#     "Too many requests" / HTTP 429, then wait >= 45 min before ONE retry -> check_blocked(), guard_start()
# InstagramBlocked derives from BaseException on purpose: the suites have many broad `except Exception`
# blocks that would otherwise swallow it and keep going after a block.
import os
import sys
import json
import time
import random
import logging
from datetime import datetime
from pathlib import Path

logger = logging.getLogger("ig_human_pace")

# ==================== PACING VALUES (AGENTS.md section 3) ====================
ACTION_GAP_SECONDS = (60, 150)     # between two likes / comments / follows / DMs (start to start)
PAGE_GAP_SECONDS = (6, 15)         # minimum gap between two page loads and between profile-grid scroll loads
CLICK_PAUSE_SECONDS = (0.6, 1.8)   # "think" pause before a click
FORM_STEP_SECONDS = (3, 7)         # pause after each form step (e.g. after typing, before Post)
TYPE_KEY_DELAY_SECONDS = (0.060, 0.140)   # per key while typing
BLOCK_COOLDOWN_MINUTES = 45        # wait after a block before ONE single retry

# Lower-case phrases that mean Instagram is throttling / blocking this account or network.
BLOCK_PHRASES = (
    "try again later",
    "action blocked",
    "this action was blocked",
    "we restrict certain activity",
    "we limit how often",
    "temporarily blocked",
    "too many requests",
    "429 too many",
    "error 429",
    "wait a few minutes before you try again",
)

_SHARED_DIR = Path(__file__).resolve().parents[1]          # .../Claudes/shared
BLOCK_STATE_PATH = _SHARED_DIR / "ig_block_state.json"     # site-wide: a block stops every Instagram lane
_last = {"action": 0.0, "page": 0.0}


class InstagramBlocked(BaseException):
    """Raised when Instagram shows a rate-limit / action-blocked screen. Stop the run, do not retry."""


# ==================== BLOCK STATE ====================

def _read_state() -> dict:
    try:
        with open(BLOCK_STATE_PATH, "r", encoding="utf-8-sig") as f:
            return json.load(f) or {}
    except Exception:
        return {}


def block_cooldown_remaining() -> float:
    """Seconds left of the 45-minute cool-down after the last recorded block (0 when free to run)."""
    state = _read_state()
    try:
        blocked_at = datetime.fromisoformat(state.get("blocked_at", ""))
    except Exception:
        return 0.0
    left = BLOCK_COOLDOWN_MINUTES * 60 - (datetime.now() - blocked_at).total_seconds()
    return max(0.0, left)


def record_block(reason: str, lane: str = "") -> None:
    state = {"blocked_at": datetime.now().isoformat(timespec="seconds"), "reason": reason, "lane": lane}
    try:
        with open(BLOCK_STATE_PATH, "w", encoding="utf-8") as f:
            json.dump(state, f, indent=2)
            f.write("\n")
    except Exception as e:
        logger.warning(f"  Could not write {BLOCK_STATE_PATH}: {e}")
    logger.error(f"  🛑 Instagram block recorded ({reason}) — all Instagram runs stay stopped for "
                 f"{BLOCK_COOLDOWN_MINUTES} min, then make ONE single retry. Do not work around the block.")


def guard_start(lane: str = "") -> bool:
    """Call at the start of main(). False when a block was recorded less than 45 minutes ago."""
    left = block_cooldown_remaining()
    if left > 0:
        state = _read_state()
        logger.error(f"  🛑 Instagram block cool-down active ({state.get('reason', '')}, lane "
                     f"'{state.get('lane', '')}'): {left / 60:.0f} min left. Not touching Instagram.")
        return False
    return True


def page_block_reason(driver) -> str:
    """Return the matched block phrase if the current page / dialog shows a rate-limit screen, else ''."""
    try:
        text = driver.execute_script("""
            const parts = [];
            document.querySelectorAll('[role="dialog"], [role="alert"]').forEach(e => parts.push(e.innerText || ''));
            const body = (document.body && document.body.innerText) || '';
            if (body.length < 2500) parts.push(body);   // error / block pages are short; long pages are normal content
            parts.push(document.title || '');
            return parts.join('\\n');
        """) or ""
    except Exception:
        return ""
    low = text.lower()
    for phrase in BLOCK_PHRASES:
        if phrase in low:
            return phrase
    return ""


def check_blocked(driver, where: str = "", lane: str = "") -> None:
    """Raise InstagramBlocked (and record it) when Instagram shows a block / rate-limit screen."""
    reason = page_block_reason(driver)
    if reason:
        logger.error(f"  🛑 Instagram says '{reason}'{(' at ' + where) if where else ''} — stopping this run now.")
        record_block(reason, lane)
        raise InstagramBlocked(reason)


# ==================== PACING ====================

def pace_action(label: str = "") -> None:
    """Call right BEFORE every like / comment / follow / DM click. Waits until 60-150 s passed since the previous one."""
    gap = random.uniform(*ACTION_GAP_SECONDS)
    if _last["action"]:
        wait = _last["action"] + gap - time.time()
        if wait > 0:
            logger.info(f"  ⏳ Human pace: waiting {wait:.0f}s before next action{(' (' + label + ')') if label else ''}...")
            time.sleep(wait)
    _last["action"] = time.time()


def click_pause() -> None:
    time.sleep(random.uniform(*CLICK_PAUSE_SECONDS))


def form_pause() -> None:
    time.sleep(random.uniform(*FORM_STEP_SECONDS))


def scroll_pause() -> None:
    """Pause after a profile-grid scroll (it loads more posts = an API read)."""
    time.sleep(random.uniform(*PAGE_GAP_SECONDS))


def open_page(driver, url: str, where: str = "", lane: str = "") -> None:
    """driver.get() with at least 6-15 s since the previous page load, then a block check."""
    gap = random.uniform(*PAGE_GAP_SECONDS)
    if _last["page"]:
        wait = _last["page"] + gap - time.time()
        if wait > 0:
            time.sleep(wait)
    driver.get(url)
    _last["page"] = time.time()
    check_blocked(driver, where or url, lane)


def type_human(element, text: str, refind=None) -> None:
    """Type text key by key (60-140 ms per key). '\\n' becomes Shift+Enter (plain Enter would submit).
    Chromium (Edge/Chrome/Brave): ChromeDriver send_keys rejects emoji outside the BMP, so those single
    characters go in via CDP Input.insertText - still one character at a time, at the same pace."""
    from selenium.webdriver.common.keys import Keys
    # 2026-12-23: a word with "@" (e-mail, @handle) opens Instagram's mention list; the line break typed next went to
    # that list and was lost ("...placementhub.online WhatsApp: ..." on one line). A space first closes the list.
    out, line = [], ""
    for ch in text:
        if ch == "\n" and "@" in line.split(" ")[-1]:
            out.append(" ")
        out.append(ch)
        line = "" if ch == "\n" else line + ch
    text = "".join(out)
    prev = ""
    for ch in text:
        # 2027-01-01: the space alone was not enough - the line break typed 0.1 s later still went into Instagram's
        # mention list ("...placementhub.online WhatsApplacementhubonline..."). Wait for the list to close first.
        if ch == "\n" and prev == " ":
            time.sleep(random.uniform(1.2, 2.0))
        prev = ch
        for attempt in range(2):
            try:
                drv = getattr(element, "parent", None)
                chromium = (getattr(drv, "capabilities", {}) or {}).get("browserName", "").lower() in (
                    "chrome", "msedge", "microsoftedge", "brave", "chromium")
                if ch == "\n":
                    element.send_keys(Keys.SHIFT, Keys.ENTER)
                elif ord(ch) > 0xFFFF and chromium:       # Firefox (geckodriver) types emoji with send_keys
                    drv.execute_cdp_cmd("Input.insertText", {"text": ch})
                else:
                    element.send_keys(ch)
                break
            except Exception:
                if attempt == 0 and refind is not None:
                    new_el = refind()
                    if new_el is None:
                        raise
                    element = new_el
                else:
                    raise
        time.sleep(random.uniform(*TYPE_KEY_DELAY_SECONDS))
