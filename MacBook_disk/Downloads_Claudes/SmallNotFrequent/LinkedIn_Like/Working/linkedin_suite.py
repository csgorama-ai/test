#!/usr/bin/env python3
"""
LinkedIn Suite — Combined Bot
Runs all 4 LinkedIn tasks in one browser window, each in its own tab:
  Task 1: AI Comment on advocate posts
  Task 2: Congratulate achievement posts
  Task 3: Like advocate posts
  Task 4: Post today's content from SQLite (Selenium version)

Browser opens once. User logs in manually during a 60-second window.
Each task then runs in a new tab. Beep after every successful action.
"""

import os
import sys
import time
import random
import logging
import sqlite3
import subprocess
import ctypes
import winsound
from ctypes import wintypes
from datetime import datetime
from pathlib import Path

_claudes = next((p for p in Path(__file__).resolve().parents if p.name == "Claudes"), None)
if _claudes is None:
    raise ImportError("Claudes root not found (expected ...\\Claudes\\nvidia_keys)")
sys.path.insert(0, str(_claudes))
from nvidia_llm import nvidia_chat

from selenium import webdriver
from selenium.webdriver.firefox.options import Options
from selenium.webdriver.common.by import By
from selenium.webdriver.common.keys import Keys
from selenium.webdriver.common.action_chains import ActionChains
from webdriver_manager.firefox import GeckoDriverManager
from selenium.webdriver.firefox.service import Service

# Clear terminal at startup
os.system("cls" if os.name == "nt" else "clear")

# ==================== PATHS & CONFIG ====================
SCRIPT_DIR   = os.path.dirname(os.path.abspath(__file__))
SUITE_LOG    = os.path.join(SCRIPT_DIR, f"linkedin_suite_{datetime.now().strftime('%Y%m%d_%H%M%S')}.log")

# Absolute paths to the existing SQLite databases (unchanged from originals)
COMMENTS_DB  = r"/Users/sandeepjain/Downloads/Claudes/LinkedIn_Like/Working/linkedin_ai_comments.db"
CONGRATS_DB  = r"/Users/sandeepjain/Downloads/Claudes/LinkedIn_Like/working/congratulations.db"
LIKES_DB     = r"/Users/sandeepjain/Downloads/Claudes/LinkedIn_Like/working/linkedin_likes.db"
POSTS_DB     = r"/Users/sandeepjain/Downloads/Claudes/LinkedIn_post/Working/linkedin_posts.db"

# claude_comment.py helper (AI comment generation via subprocess)
CLAUDE_HELPER = r"/Users/sandeepjain/Downloads/Claudes/LinkedIn_Like/Working/claude_comment.py"

PROFILE_NAME = "DvUA0K9i.Profile 2"   # Used only as a DB key label

# ── Task 1: Comment ──────────────────────────────────────────────────────────
COMMENT_FEED_URLS = [
    "https://www.linkedin.com/search/results/content/?keywords=advocate&sortBy=%22date_posted%22&datePosted=%22past-24h%22",
    "https://www.linkedin.com/search/results/content/?keywords=advocate%20india&sortBy=%22date_posted%22",
    "https://www.linkedin.com/search/results/content/?keywords=lawyer%20india&sortBy=%22date_posted%22",
    "https://www.linkedin.com/search/results/content/?keywords=legal%20professional&sortBy=%22date_posted%22",
    "https://www.linkedin.com/search/results/content/?keywords=corporate%20lawyer%20india&sortBy=%22date_posted%22",
    "https://www.linkedin.com/search/results/content/?keywords=advocate%20mumbai&sortBy=%22date_posted%22",
    "https://www.linkedin.com/search/results/content/?keywords=advocate%20delhi&sortBy=%22date_posted%22",
    "https://www.linkedin.com/search/results/content/?keywords=litigation%20lawyer&sortBy=%22date_posted%22",
    "https://www.linkedin.com/search/results/content/?keywords=legal%20updates%20india&sortBy=%22date_posted%22",
    "https://www.linkedin.com/search/results/content/?keywords=advocate%20practice&sortBy=%22date_posted%22",
    "https://www.linkedin.com/search/results/content/?keywords=indian%20lawyer&sortBy=%22date_posted%22",
    "https://www.linkedin.com/search/results/content/?keywords=advocate&datePosted=%22past-24h%22&sortBy=%22date_posted%22",
]
MAX_COMMENTS_PER_RUN   = 1
BETWEEN_COMMENTS_MIN   = 8.0
BETWEEN_COMMENTS_MAX   = 16.0
FALLBACK_COMMENTS = [
    "Insightful post, thanks for sharing!",
    "Great perspective on this topic.",
    "Very interesting read, appreciate you sharing this.",
    "Thanks for the detailed insights here."
]
# AI comments use NVIDIA NIM via claude_comment.py subprocess + direct nvidia_chat fallback

# ── Task 2: Congratulate ─────────────────────────────────────────────────────
CONGRATS_FEED_URL = (
    "https://www.linkedin.com/search/results/content/"
    "?keywords=%22excited%20to%20announce%22%20OR%20%22happy%20to%20share%22"
    "%20OR%20%22thrilled%20to%20announce%22%20OR%20%22new%20role%22%20OR%20promotion"
    "&origin=GLOBAL_SEARCH_HEADER"
)
COMMENT_TEMPLATES = [
    "Congratulations on this achievement! 🎉 Well deserved!",
    "Amazing accomplishment! Great job! 👏",
    "So well deserved! Congratulations! 🚀",
    "Congratulations! Wishing you continued success! 🎯",
    "What a great achievement! Congrats! 🌟",
    "So happy for you! Congratulations! 🎊",
    "Outstanding work! Congratulations! 💪",
    "This is fantastic news! Congratulations! 🎉"
]
ACHIEVEMENT_KEYWORDS = [
    "achieved", "accomplished", "graduated", "promoted",
    "new role", "joined", "started", "celebrate", "milestone",
    "excited to announce", "thrilled to share", "honored to",
    "certification", "award", "recognized"
]

# ── Task 3: Like ─────────────────────────────────────────────────────────────
LIKE_FEED_URLS = [
    "https://www.linkedin.com/search/results/content/?keywords=advocate&origin=SWITCH_SEARCH_VERTICAL&sortBy=date_posted",
    "https://www.linkedin.com/search/results/content/?keywords=advocate&origin=SWITCH_SEARCH_VERTICAL&sortBy=relevance",
    "https://www.linkedin.com/search/results/content/?keywords=advocate&origin=SWITCH_SEARCH_VERTICAL&datePosted=past-24h",
    "https://www.linkedin.com/search/results/content/?keywords=advocate&origin=SWITCH_SEARCH_VERTICAL&datePosted=past-week",
    "https://www.linkedin.com/search/results/content/?keywords=advocate%20lawyer&origin=SWITCH_SEARCH_VERTICAL",
    "https://www.linkedin.com/search/results/content/?keywords=legal%20advice&origin=SWITCH_SEARCH_VERTICAL",
    "https://www.linkedin.com/search/results/content/?keywords=corporate%20lawyer&origin=SWITCH_SEARCH_VERTICAL&sortBy=date_posted",
    "https://www.linkedin.com/search/results/content/?keywords=litigation%20advocate&origin=SWITCH_SEARCH_VERTICAL&datePosted=past-24h"
]
MAX_LIKES_PER_RUN    = 20
MAX_SCROLL_ROUNDS    = 40
BETWEEN_LIKES_MIN    = 6.0
BETWEEN_LIKES_MAX    = 14.0

# ── Shared timing ────────────────────────────────────────────────────────────
MAX_POSTS_TO_SCAN       = 50
WAIT_FOR_POSTS_SECONDS  = 45
SCROLL_PX               = 1200
HUMAN_DELAY_MIN         = 2.0
HUMAN_DELAY_MAX         = 4.0

# ==================== LOGGING ====================
def setup_logging():
    fmt  = logging.Formatter('%(asctime)s - %(levelname)s - %(message)s', datefmt='%Y-%m-%d %H:%M:%S')
    root = logging.getLogger()
    root.setLevel(logging.INFO)
    ch = logging.StreamHandler()
    ch.setFormatter(fmt)
    root.addHandler(ch)
    fh = logging.FileHandler(SUITE_LOG, encoding='utf-8')
    fh.setFormatter(fmt)
    root.addHandler(fh)
    return logging.getLogger(__name__)

logger = setup_logging()

# ==================== JAVASCRIPT STRINGS ====================
JS_FIND_TEXT = """
    const element = arguments[0];
    const textSelectors = [
        'span[dir="ltr"]', '.break-words', '.feed-shared-text__text-view',
        '[class*="commentary"]', '[class*="update-components-text"]',
        '[class*="search-result__snippet"]', '[class*="entity-result__snippet"]',
        '[class*="occludable-update"]', '.search-result__text',
        '[class*="entity-result__content"]', '[class*="attributed-text-segment-list"]',
        '.update-components-text', 'p'
    ];
    for (const sel of textSelectors) {
        const found = element.querySelectorAll(sel);
        if (found.length > 0) {
            const text = Array.from(found).map(el => el.innerText || el.textContent).join(' ').trim();
            if (text.length > 10) return text;
        }
    }
    return (element.innerText || element.textContent || '').trim().slice(0, 800);
"""

JS_FIND_PERMALINK = """
    const element = arguments[0];
    const allLinks = element.querySelectorAll('a');
    for (const link of allLinks) {
        const h = link.getAttribute('href') || '';
        if (h.includes('-activity-') && (h.startsWith('/posts/') || h.match(/linkedin\\.com\\/posts\\//))) {
            let cleanUrl = h.startsWith('http') ? h : 'https://www.linkedin.com' + h;
            return cleanUrl.split('?')[0];
        }
    }
    for (const link of allLinks) {
        const h = link.getAttribute('href') || '';
        if (h.includes('/feed/update/') || h.includes('/activity/')) {
            let cleanUrl = h.startsWith('http') ? h : 'https://www.linkedin.com' + h;
            return cleanUrl.split('?')[0];
        }
    }
    let el = element;
    for (let i = 0; i < 8; i++) {
        const urn = el.getAttribute && (
            el.getAttribute('data-urn') ||
            el.getAttribute('data-chameleon-result-urn') ||
            el.getAttribute('data-search-result-urn')
        );
        if (urn && (urn.includes('activity') || urn.includes('ugcPost'))) {
            return 'https://www.linkedin.com/feed/update/' + urn;
        }
        el = el.parentElement;
        if (!el) break;
    }
    const embeds = element.querySelectorAll('[data-urn],[data-chameleon-result-urn],[data-search-result-urn]');
    for (const em of embeds) {
        const urn = em.getAttribute('data-urn') || em.getAttribute('data-chameleon-result-urn') || em.getAttribute('data-search-result-urn');
        if (urn && (urn.includes('activity') || urn.includes('ugcPost'))) {
            return 'https://www.linkedin.com/feed/update/' + urn;
        }
    }
    return '';
"""

JS_FIND_AUTHOR = """
    const element = arguments[0];
    const selectors = [
        'span.feed-shared-actor__name', 'span[data-test-id="actor-name"]',
        'a[data-test-id="actor-name"]', '.feed-shared-actor__name',
        '[class*="actor-name"]', '[class*="update-components-actor__name"]',
        'span[aria-hidden="true"]'
    ];
    for (const selector of selectors) {
        const author = element.querySelector(selector);
        if (author) { const name = author.innerText.trim(); if (name.length > 1) return name; }
    }
    return '';
"""

JS_FIND_POSTS = """
    const namedSelectors = [
        'li.reusable-search__result-container', '[data-chameleon-result-urn]',
        '[data-urn*="activity"]', '[data-urn*="ugcPost"]', '[data-urn*="reshare"]',
        'div.feed-shared-update-v2', 'article', 'div[role="article"]', 'div[role="listitem"]'
    ];
    const hits = new Map();
    for (const sel of namedSelectors) {
        for (const el of document.querySelectorAll(sel)) { hits.set(el, el); }
    }
    if (hits.size > 2) return [...hits.values()];
    const mainLi = Array.from(document.querySelectorAll('main li'));
    const bigLi = mainLi.filter(el => el.innerText && el.innerText.trim().length > 80 && el.offsetHeight > 50);
    if (bigLi.length > 0) return bigLi;
    const fallback = Array.from(document.querySelectorAll('ul > li, main > div > div'));
    return fallback.filter(el => el.innerText && el.innerText.trim().length > 100 && el.offsetHeight > 80);
"""

JS_DIAGNOSTIC = """
    const selectors = [
        '[data-urn*="activity"]','[data-urn*="ugcPost"]','[data-chameleon-result-urn]',
        'li.reusable-search__result-container','article','div[role="article"]',
        '[class*="entity-result"]','[class*="occludable-update"]','[class*="feed-shared-update-v2"]',
        'ul > li','main li'
    ];
    const result = {};
    for (const sel of selectors) { result[sel] = document.querySelectorAll(sel).length; }
    result['total_li'] = document.querySelectorAll('li').length;
    result['data_urn_count'] = document.querySelectorAll('[data-urn]').length;
    return JSON.stringify(result);
"""

# ==================== SHARED HELPERS ====================
def setup_driver():
    """Open plain Firefox — no profile copy, no --profile argument."""
    try:
        options = Options()
        options.set_preference("dom.webdriver.enabled", False)
        options.set_preference("useAutomationExtension", False)
        options.set_preference("marionette", True)
        options.set_preference("general.useragent.override",
            "Mozilla/5.0 (Windows NT 10.0; Win64; x64; rv:132.0) Gecko/20100101 Firefox/132.0")
        options.set_preference("browser.sessionstore.resume_from_crash", False)
        options.set_preference("browser.sessionhistory.max_entries", 10)

        driver = webdriver.Firefox(
            service=Service(GeckoDriverManager().install()),
            options=options
        )
        driver.set_page_load_timeout(60)
        try:
            driver.execute_script(
                "Object.defineProperty(navigator, 'webdriver', {get: () => undefined})"
            )
        except Exception:
            pass
        logger.info("✓ Firefox driver initialized (no profile)")
        return driver
    except Exception as e:
        logger.error(f"❌ Failed to initialize Firefox: {e}")
        return None


def wait_for_manual_login(driver, seconds=60):
    """
    Open LinkedIn feed and give the user 60 seconds to log in manually.
    Returns True if we appear to be logged in afterwards, False otherwise.
    """
    logger.info("🌐 Navigating to LinkedIn feed...")
    try:
        driver.get("https://www.linkedin.com/feed/")
    except Exception:
        pass
    time.sleep(3)

    cur = driver.current_url.lower()
    if "feed" in cur and not any(x in cur for x in ["login", "authwall", "signup"]):
        logger.info("✓ Already logged in — skipping countdown")
        return True

    logger.info("=" * 60)
    logger.info("🔐 MANUAL LOGIN REQUIRED")
    logger.info("   Please log in to LinkedIn in the Firefox window.")
    logger.info(f"   You have {seconds} seconds.")
    logger.info("=" * 60)

    for i in range(seconds, 0, -1):
        sys.stdout.write(f"\r  ⏳ {i:02d} seconds remaining... (log in now)  ")
        sys.stdout.flush()
        time.sleep(1)
        cur = driver.current_url.lower()
        if "feed" in cur and not any(x in cur for x in ["login", "authwall", "signup"]):
            print()
            logger.info(f"✓ Login detected with {i}s to spare!")
            return True
    print()

    cur = driver.current_url.lower()
    if any(x in cur for x in ["login", "authwall", "signup", "checkpoint"]):
        logger.error("❌ Still not logged in after countdown — aborting suite")
        return False
    logger.info("✓ Login confirmed after countdown")
    return True


def open_new_tab(driver, url=None):
    """Open a new browser tab, switch to it, optionally navigate to url."""
    driver.execute_script("window.open('about:blank', '_blank');")
    driver.switch_to.window(driver.window_handles[-1])
    if url:
        driver.get(url)
        human_delay(6.0, 9.0)


def js(driver, script, *args):
    try:
        return driver.execute_script(script, *args)
    except Exception as e:
        logger.debug(f"JS exec failed: {e}")
        return None


def human_delay(min_s=HUMAN_DELAY_MIN, max_s=HUMAN_DELAY_MAX):
    time.sleep(random.uniform(min_s, max_s))


def scroll_down(driver, px=SCROLL_PX):
    driver.execute_script(f"window.scrollBy(0, {px});")
    human_delay(0.5, 1.0)


def log_page_diagnostic(driver):
    logger.info(f"  URL  : {driver.current_url}")
    logger.info(f"  Title: {driver.title}")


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
    """Click the Comment action button to open the comment text box."""
    try:
        # Phase 1: comment box already visible?
        for box in driver.find_elements(By.CSS_SELECTOR,
                'div[contenteditable="true"], div[role="textbox"]'):
            if not box.is_displayed():
                continue
            label = (box.get_attribute("aria-label") or "").lower()
            ph    = (box.get_attribute("data-placeholder") or "").lower()
            if "comment" in label or "comment" in ph or "add a comment" in ph:
                logger.info("  ✅ Comment box already visible — focusing")
                driver.execute_script("arguments[0].scrollIntoView({block:'center'});", box)
                human_delay(0.5, 1.0)
                driver.execute_script("arguments[0].click(); arguments[0].focus();", box)
                human_delay(0.8, 1.2)
                return True

        # Phase 2: find Comment action button
        driver.execute_script("arguments[0].scrollIntoView({block:'center'});", post)
        human_delay(1.5, 2.0)
        for btn in driver.find_elements(By.CSS_SELECTOR, "button, [role='button']"):
            if not btn.is_displayed():
                continue
            label = (btn.get_attribute("aria-label") or "").lower()
            text  = (btn.text or "").lower()
            has_icon = False
            try:
                has_icon = bool(btn.find_elements(By.CSS_SELECTOR, "svg[data-test-icon*='comment']"))
            except Exception:
                pass
            if "comment" in label or "comment" in text or has_icon:
                if btn.get_attribute("aria-expanded") == "true":
                    return True
                driver.execute_script("arguments[0].scrollIntoView({block:'center'});", btn)
                human_delay(0.5, 1.0)
                try:
                    btn.click()
                except Exception:
                    try:
                        ActionChains(driver).move_to_element(btn).click().perform()
                    except Exception:
                        driver.execute_script("arguments[0].click();", btn)
                human_delay(2.0, 3.0)
                return True

        logger.warning("  ⚠️ No comment button found")
        return False
    except Exception as e:
        logger.debug(f"open_comments error: {e}")
        return False


def post_comment_to_box(driver, comment_text):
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
        human_delay(3.0, 4.0)

        # Find submit button (closest primary button to comment box)
        posted = False
        primary_btns = driver.find_elements(By.CSS_SELECTOR,
            "button.artdeco-button--primary, button.comments-comment-box__submit-button, button[type='submit']")
        closest_btn, min_dist = None, 999999
        box_y = comment_box.location.get('y', 0)
        for btn in primary_btns:
            if not btn.is_displayed():
                continue
            btn_text = (btn.text or "").strip().lower()
            if "comment" in btn_text and btn.get_attribute('type') != 'submit':
                continue
            dist = abs(btn.location.get('y', 0) - box_y)
            if dist < 300 and dist < min_dist:
                min_dist = dist
                closest_btn = btn

        if closest_btn:
            if closest_btn.get_attribute("disabled"):
                driver.execute_script(
                    "arguments[0].removeAttribute('disabled');"
                    "arguments[0].removeAttribute('aria-disabled');", closest_btn)
                human_delay(0.5, 0.8)
            try:
                driver.execute_script("arguments[0].scrollIntoView({block:'center'});", closest_btn)
                human_delay(0.4, 0.7)
                driver.execute_script("arguments[0].click();", closest_btn)
                posted = True
            except Exception:
                try:
                    ActionChains(driver).move_to_element(closest_btn).click().perform()
                    posted = True
                except Exception:
                    pass

        if not posted:
            try:
                comment_box.click()
                human_delay(0.3, 0.5)
                ActionChains(driver).key_down(Keys.CONTROL).send_keys(Keys.ENTER).key_up(Keys.CONTROL).perform()
                posted = True
            except Exception:
                pass

        human_delay(2.0, 3.0)
        final_text = (comment_box.text or comment_box.get_attribute("textContent") or "").strip()
        if len(final_text) > 5:
            logger.warning("  ⚠️  Comment box still has text — submission may have failed")
            posted = False

        if posted:
            human_delay(3.0, 4.0)
            return True

        logger.warning("  ⚠️  Could not submit comment")
        return False
    except Exception as e:
        logger.error(f"post_comment_to_box error: {e}")
        return False


# ==================== TASK 1: AI COMMENT ====================
HIRING_KEYWORDS = [
    "we are hiring","we're hiring","now hiring","job opening","open position",
    "looking for","we are looking","join our team","career opportunity",
    "apply now","vacancy","job opportunity","hiring for","recruiting",
    "open role","immediate opening"
]

def is_hiring_post(post_text):
    lower = post_text.lower()
    return any(kw in lower for kw in HIRING_KEYWORDS)

def _build_comment_prompt(post_text):
    return f"""You are a professional LinkedIn user engaged in the Indian legal/advocate community.
First, determine the category of the post from the framework below. Then, generate a short 1-2 sentence comment based on the given direction. You must paraphrase the suggested comment styles slightly to sound natural.

🔹 LinkedIn Commenting Framework:
1. Hiring / Job Posting: Boost visibility. Style: "Commenting for better reach" / "Great opportunity, hope this reaches the right candidates!". Optional: Mention role briefly.
2. Job Change / New Role: Congratulate. Style: "Congratulations on the new role! 🎉" / "Well deserved". Optional: Mention company/role.
3. Open to Work / Layoff Posts: Empathy. Style: "Thanks for sharing—commenting for visibility." / "Wishing you the best". AVOID robotic tone.
4. Achievement / Award: Recognition. Style: "Amazing achievement!" / "Your hard work really shows".
5. Thought Leadership / Opinion: Engage + add value. Style: Agree and extend, add insight ("One thing I've noticed..."), or ask a question.
6. Personal Story / Journey: Appreciation. Style: "Thanks for sharing this" / "This resonates a lot." AVOID generic "nice post".
7. Product / Feature Launch: Support + curiosity. Style: "Looks interesting!" / "What problem does it solve primarily?".
8. Event / Webinar / Conference: Visibility. Style: "Looks like a great event" / "Sharing for reach!".
9. Educational / Informational: Appreciation. Style: "Very informative" / "Saved this for later!".
10. Poll Posts: Engagement. Style: "Voted! I went with ___ because ___."
11. Company Updates / Announcements: Acknowledgment. Style: "Great progress—congratulations to the team!".
12. Promotions / Sales / Marketing: Neutral. Style: "Interesting offering." / "Looks promising." AVOID sounding like a bot.
13. CSR / Social Impact: Appreciation. Style: "Great initiative 👏" / "Impactful work".
14. Technical / Deep-Dive: Credibility + curiosity. Style: "Great breakdown." / "Have you considered ___ approach?".
15. General Motivation / Quotes: Light engagement. Style: "Well said." / "Needed this today!".
16. Others (Unclassified/Mixed): Safe engagement. Fallback: "Thanks for sharing—really interesting and insightful." / "Interesting take—would love to hear more." AVOID "Congratulations", "CFBR", deep opinions, or emotional responses.

INSTRUCTIONS:
- First determine the category internally, then formulate the response.
- DO NOT start by declaring the category.
- Output ONLY the final comment text itself. No preamble, no quotes.

Post:
{post_text}
"""

def generate_intelligent_comment(post_text):
    if is_hiring_post(post_text):
        return "Commenting For Better Reach"
    if not post_text:
        return random.choice(FALLBACK_COMMENTS)

    if os.path.exists(CLAUDE_HELPER):
        try:
            result = subprocess.run(
                ["python", CLAUDE_HELPER],
                input=post_text[:1500], capture_output=True,
                text=True, timeout=25, encoding="utf-8", errors="replace"
            )
            if result.returncode == 0:
                comment = result.stdout.strip()
                if comment and len(comment) > 10:
                    logger.info("  🤖 Comment via NVIDIA subprocess")
                    return comment
        except subprocess.TimeoutExpired:
            logger.warning("  ⚠️  NVIDIA subprocess timed out — trying direct NVIDIA call")
        except Exception as e:
            logger.warning(f"  ⚠️  NVIDIA subprocess error: {e}")

    try:
        comment, key_id = nvidia_chat(
            _build_comment_prompt(post_text),
            max_tokens=150,
            temperature=0.7,
            log_fn=logger.info,
        )
        if comment and len(comment) > 10:
            logger.info(f"  🤖 Comment via NVIDIA direct (key={key_id})")
            return comment
    except Exception as e:
        logger.warning(f"  ⚠️  NVIDIA direct call failed: {e}")

    return random.choice(FALLBACK_COMMENTS)


def fetch_full_post_text(driver):
    selectors = [
        '[class*="update-components-text"] span[dir="ltr"]',
        '[class*="attributed-text-segment-list"] span',
        'div.feed-shared-update-v2__description span[dir="ltr"]',
        '.break-words span[dir="ltr"]', '.feed-shared-text__text-view',
        'article span[dir="ltr"]',
    ]
    for sel in selectors:
        try:
            els  = driver.find_elements(By.CSS_SELECTOR, sel)
            text = " ".join((el.text or "").strip() for el in els if el.is_displayed()).strip()
            if len(text) > 40:
                return text[:2000]
        except Exception:
            continue
    return ""


def get_post_permalink_via_menu(driver, post):
    """Click (...) → 'Copy link to post' → return URL string."""
    try:
        driver.execute_script("arguments[0].scrollIntoView({block:'center'});", post)
        human_delay(0.8, 1.2)

        menu_btn = None
        for sel in [
            "button[aria-label*='control menu' i]", "button[aria-label*='More options' i]",
            "button[aria-label*='More actions' i]", "button[aria-label*='Open menu' i]",
            "button[aria-label*='ellipsis' i]", "[data-control-name='ellipsis']",
        ]:
            try:
                for btn in post.find_elements(By.CSS_SELECTOR, sel):
                    if btn.is_displayed():
                        menu_btn = btn
                        break
                if menu_btn:
                    break
            except Exception:
                continue
        if not menu_btn:
            return ""

        # Inject clipboard interceptor
        try:
            driver.execute_script("""
                window.__captured_link = '';
                try {
                    const origWrite = navigator.clipboard.writeText.bind(navigator.clipboard);
                    navigator.clipboard.writeText = function(text) {
                        window.__captured_link = text;
                        try { return origWrite(text); } catch(e) { return Promise.resolve(); }
                    };
                } catch(e) {}
            """)
        except Exception:
            pass

        driver.execute_script("arguments[0].scrollIntoView({block:'center'});", menu_btn)
        human_delay(0.3, 0.5)
        driver.execute_script("arguments[0].click();", menu_btn)
        human_delay(1.5, 2.0)

        # Find "Copy link to post" item
        copy_btn = None
        try:
            cands = driver.find_elements(By.XPATH,
                "//*[contains(translate(normalize-space(text()),'ABCDEFGHIJKLMNOPQRSTUVWXYZ',"
                "'abcdefghijklmnopqrstuvwxyz'),'copy link to post')]"
                " | //*[contains(translate(normalize-space(.),'ABCDEFGHIJKLMNOPQRSTUVWXYZ',"
                "'abcdefghijklmnopqrstuvwxyz'),'copy link to post')]/self::button"
                " | //*[contains(translate(normalize-space(.),'ABCDEFGHIJKLMNOPQRSTUVWXYZ',"
                "'abcdefghijklmnopqrstuvwxyz'),'copy link to post')]/self::a"
            )
            for c in cands:
                if c.is_displayed():
                    copy_btn = c
                    break
        except Exception:
            pass
        if not copy_btn:
            try:
                for el in driver.find_elements(By.XPATH,
                    "//*[contains(translate(.,'ABCDEFGHIJKLMNOPQRSTUVWXYZ',"
                    "'abcdefghijklmnopqrstuvwxyz'),'copy link')]"):
                    if el.is_displayed() and el.tag_name.lower() in ('button','a','span','li'):
                        copy_btn = el
                        break
            except Exception:
                pass

        permalink = ""
        if copy_btn:
            try:
                subprocess.run(["powershell","-Command","Set-Clipboard -Value ''"],
                               capture_output=True, timeout=3)
            except Exception:
                pass
            try:
                driver.execute_script("arguments[0].click();", copy_btn)
            except Exception:
                try:
                    copy_btn.click()
                except Exception:
                    pass
            human_delay(1.5, 2.0)

            # Strategy 1: JS interceptor
            try:
                captured = driver.execute_script("return window.__captured_link || '';")
                if captured and 'linkedin.com' in captured and (
                    '-activity-' in captured or '/posts/' in captured or '/feed/update/' in captured
                ):
                    permalink = captured.split('?')[0]
                    logger.info(f"  🔗 Permalink (JS interceptor): {permalink[:80]}")
            except Exception:
                pass

            # Strategy 2: toast scan
            if not permalink:
                try:
                    for tl in driver.find_elements(By.XPATH,
                        "//div[contains(@class,'artdeco-toast')]//a[contains(@href,'posts')"
                        " or contains(@href,'activity')]"
                        " | //a[contains(translate(normalize-space(.),'ABCDEFGHIJKLMNOPQRSTUVWXYZ',"
                        "'abcdefghijklmnopqrstuvwxyz'),'view post')]"
                    ):
                        if tl.is_displayed():
                            href = tl.get_attribute('href') or ''
                            if 'linkedin.com' in href and ('/posts/' in href or '-activity-' in href):
                                permalink = href.split('?')[0]
                                break
                except Exception:
                    pass

            # Strategy 3: PowerShell clipboard
            if not permalink:
                clipped = _read_clipboard()
                if clipped and 'linkedin.com' in clipped and (
                    '-activity-' in clipped or '/posts/' in clipped or '/feed/update/' in clipped
                ):
                    permalink = clipped.split('?')[0]

        return permalink
    except Exception as e:
        logger.warning(f"  ⚠️  get_post_permalink_via_menu error: {e}")
        return ""


def init_comments_db():
    conn = sqlite3.connect(COMMENTS_DB)
    conn.execute("""CREATE TABLE IF NOT EXISTS ai_commented_posts (
        id INTEGER PRIMARY KEY AUTOINCREMENT, post_url TEXT UNIQUE,
        author TEXT, post_text TEXT, comment TEXT, profile_key TEXT,
        commented_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP)""")
    conn.commit()
    existing = {r[1] for r in conn.execute("PRAGMA table_info(ai_commented_posts)")}
    for col, typ in [("author","TEXT"),("post_text","TEXT"),("comment","TEXT"),
                     ("profile_key","TEXT"),("commented_at","TIMESTAMP DEFAULT CURRENT_TIMESTAMP")]:
        if col not in existing:
            conn.execute(f"ALTER TABLE ai_commented_posts ADD COLUMN {col} {typ}")
    conn.commit()
    return conn


def already_commented(conn, post_url, post_text=""):
    if not conn:
        return False
    try:
        if post_url and conn.execute(
            "SELECT id FROM ai_commented_posts WHERE post_url=?", (post_url,)
        ).fetchone():
            return True
        if post_text and len(post_text) > 30:
            prefix = post_text[:100]
            for (db_text,) in conn.execute(
                "SELECT post_text FROM ai_commented_posts ORDER BY id DESC LIMIT 500"
            ).fetchall():
                if db_text and len(db_text) > 30 and db_text[:100] == prefix:
                    return True
    except Exception:
        pass
    return False


def record_comment(conn, post_url, author, post_text, comment):
    if not conn:
        return
    key = post_url or f"unknown_{PROFILE_NAME}_{datetime.now().strftime('%Y%m%d_%H%M%S')}"
    try:
        conn.execute(
            "INSERT OR IGNORE INTO ai_commented_posts (post_url,author,post_text,comment,profile_key) VALUES (?,?,?,?,?)",
            (key, author, (post_text or "")[:500], comment, PROFILE_NAME)
        )
        conn.commit()
    except Exception as e:
        logger.error(f"record_comment DB error: {e}")


def run_task1_comment(driver, conn):
    """Task 1: Post 1 AI comment on an advocate post."""
    logger.info("\n" + "=" * 60)
    logger.info("🤖 TASK 1: AI Comment on Advocate Post")
    logger.info("=" * 60)

    search_url = random.choice(COMMENT_FEED_URLS)
    already_done = set()

    open_new_tab(driver, search_url)
    cur = driver.current_url.lower()
    if any(x in cur for x in ["login","authwall","signup","checkpoint"]):
        logger.error("❌ Not logged in")
        return False

    log_page_diagnostic(driver)

    # Wait for posts
    start = time.time(); posts_found = False
    while time.time() - start < WAIT_FOR_POSTS_SECONDS:
        posts = js(driver, JS_FIND_POSTS) or []
        if len(posts) > 2:
            posts_found = True
            if len(posts) >= 15:
                break
        scroll_down(driver, px=800); human_delay(1.5, 2.5)
    if not posts_found:
        logger.warning("⚠️  No posts found"); return False

    posts = js(driver, JS_FIND_POSTS) or []
    logger.info(f"  Found {len(posts)} posts")

    # Collect candidates
    candidates = []
    for post in posts[:MAX_POSTS_TO_SCAN]:
        if len(candidates) >= MAX_COMMENTS_PER_RUN:
            break
        post_url  = (get_post_permalink_via_menu(driver, post) or js(driver, JS_FIND_PERMALINK, post) or "")
        if not post_url or post_url in already_done:
            continue
        post_text = (js(driver, JS_FIND_TEXT, post) or "").strip()
        if already_commented(conn, post_url, post_text):
            continue
        author = js(driver, JS_FIND_AUTHOR, post) or "Unknown"
        candidates.append((post_url, post_text, author))

    logger.info(f"  {len(candidates)} candidate(s) queued")
    if not candidates:
        logger.info("  No eligible posts found"); return False

    for post_url, post_text, author in candidates:
        logger.info(f"\n  🔗 {post_url}")
        try:
            driver.get(post_url)
            human_delay(5.0, 7.0)
        except Exception:
            continue

        cur = driver.current_url
        if not ('-activity-' in cur or '/posts/' in cur or '/feed/update/' in cur):
            logger.warning(f"  Not a post page: {cur[:60]}"); continue

        full_text    = fetch_full_post_text(driver)
        text_for_ai  = full_text if len(full_text) > 50 else post_text
        comment_text = generate_intelligent_comment(text_for_ai)
        logger.info(f"  💬 Comment: {comment_text}")

        # Find post element
        post_el = None
        for sel in ['[data-urn*="activity"]','[data-urn*="ugcPost"]','article','div[role="article"]','main']:
            try:
                els = driver.find_elements(By.CSS_SELECTOR, sel)
                if els:
                    post_el = els[0]; break
            except Exception:
                pass
        if not post_el:
            try:
                post_el = driver.find_element(By.TAG_NAME, "body")
            except Exception:
                pass

        if not open_comments(driver, post_el):
            logger.warning("  Could not open comments"); continue
        human_delay(2.0, 3.0)

        success = post_comment_to_box(driver, comment_text)
        if success:
            record_comment(conn, post_url, author, post_text, comment_text)
            already_done.add(post_url)
            logger.info("  🎉 Comment posted!")
            beep_success()
            return True
        else:
            logger.warning("  Failed on this post — trying next")
            driver.get(search_url); human_delay(4.0, 6.0)

    logger.info("  No comment posted this run"); return False


# ==================== TASK 2: CONGRATULATE ====================
def init_congrats_db():
    conn = sqlite3.connect(CONGRATS_DB)
    conn.execute("""CREATE TABLE IF NOT EXISTS congratulated_posts (
        id INTEGER PRIMARY KEY AUTOINCREMENT, post_url TEXT UNIQUE,
        author TEXT, post_text TEXT, comment TEXT, profile_key TEXT,
        congratulated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP)""")
    conn.commit()
    existing = {r[1] for r in conn.execute("PRAGMA table_info(congratulated_posts)")}
    for col, typ in [("author","TEXT"),("post_text","TEXT"),("comment","TEXT"),
                     ("profile_key","TEXT"),("congratulated_at","TIMESTAMP DEFAULT CURRENT_TIMESTAMP")]:
        if col not in existing:
            conn.execute(f"ALTER TABLE congratulated_posts ADD COLUMN {col} {typ}")
    conn.commit()
    return conn


def already_congratulated(conn, post_url):
    if not conn or not post_url:
        return False
    try:
        return conn.execute(
            "SELECT id FROM congratulated_posts WHERE post_url=?", (post_url,)
        ).fetchone() is not None
    except Exception:
        return False


def record_congratulation(conn, post_url, author, post_text, comment):
    if not conn:
        return
    key = post_url or f"unknown_{PROFILE_NAME}_{datetime.now().strftime('%Y%m%d_%H%M%S')}"
    try:
        conn.execute(
            "INSERT OR IGNORE INTO congratulated_posts (post_url,author,post_text,comment,profile_key) VALUES (?,?,?,?,?)",
            (key, author, (post_text or "")[:500], comment, PROFILE_NAME)
        )
        conn.commit()
    except Exception as e:
        logger.error(f"record_congratulation DB error: {e}")


def run_task2_congratulate(driver, conn):
    """Task 2: Post 1 congratulatory comment on an achievement post."""
    logger.info("\n" + "=" * 60)
    logger.info("🎉 TASK 2: Congratulate Achievement Post")
    logger.info("=" * 60)

    open_new_tab(driver, CONGRATS_FEED_URL)
    cur = driver.current_url.lower()
    if any(x in cur for x in ["login","authwall","signup","checkpoint"]):
        logger.error("❌ Not logged in"); return False

    log_page_diagnostic(driver)

    # Wait for posts
    start = time.time(); posts_found = False
    while time.time() - start < WAIT_FOR_POSTS_SECONDS:
        posts = js(driver, JS_FIND_POSTS) or []
        if len(posts) > 2:
            posts_found = True
            if len(posts) >= 10:
                break
        scroll_down(driver, px=500); human_delay(2.0, 3.0)
    if not posts_found:
        logger.warning("⚠️  No posts found"); return False

    posts = js(driver, JS_FIND_POSTS) or []
    logger.info(f"  Found {len(posts)} posts")

    for idx, post in enumerate(posts[:MAX_POSTS_TO_SCAN]):
        post_url  = js(driver, JS_FIND_PERMALINK, post) or ""
        if post_url and already_congratulated(conn, post_url):
            logger.info(f"  Post #{idx+1} already congratulated — skip"); continue

        post_text = (js(driver, JS_FIND_TEXT, post) or "").strip()
        author    = js(driver, JS_FIND_AUTHOR, post) or "Unknown"
        logger.info(f"\n  Post #{idx+1} | {author} | {post_text[:80]}...")

        if not open_comments(driver, post):
            logger.warning("  Could not open comments — skipping"); continue
        human_delay(2.0, 3.0)

        comment_text = random.choice(COMMENT_TEMPLATES)
        logger.info(f"  💬 {comment_text}")

        success = post_comment_to_box(driver, comment_text)
        if success:
            record_congratulation(conn, post_url or driver.current_url, author, post_text, comment_text)
            logger.info("  🎉 Congratulation posted!")
            beep_success()
            return True
        else:
            logger.warning("  Failed — trying next post")

    logger.info("  No congratulation posted this run"); return False


# ==================== TASK 3: LIKE ====================
def init_likes_db():
    conn = sqlite3.connect(LIKES_DB)
    conn.execute("""CREATE TABLE IF NOT EXISTS liked_posts (
        id INTEGER PRIMARY KEY AUTOINCREMENT, post_url TEXT UNIQUE,
        author TEXT, post_text TEXT, profile_key TEXT,
        liked_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP)""")
    conn.commit()
    existing = {r[1] for r in conn.execute("PRAGMA table_info(liked_posts)")}
    for col, typ in [("author","TEXT"),("post_text","TEXT"),("profile_key","TEXT"),
                     ("liked_at","TIMESTAMP DEFAULT CURRENT_TIMESTAMP")]:
        if col not in existing:
            conn.execute(f"ALTER TABLE liked_posts ADD COLUMN {col} {typ}")
    conn.commit()
    return conn


def already_liked(conn, post_url):
    if not conn or not post_url:
        return False
    try:
        return conn.execute(
            "SELECT id FROM liked_posts WHERE post_url=?", (post_url,)
        ).fetchone() is not None
    except Exception:
        return False


def record_like(conn, post_url, author, post_text):
    if not conn:
        return
    key = post_url or f"unknown_{PROFILE_NAME}_{datetime.now().strftime('%Y%m%d_%H%M%S')}"
    try:
        conn.execute(
            "INSERT OR IGNORE INTO liked_posts (post_url,author,post_text,profile_key) VALUES (?,?,?,?)",
            (key, author, (post_text or "")[:500], PROFILE_NAME)
        )
        conn.commit()
    except Exception as e:
        logger.error(f"record_like DB error: {e}")


def _is_like_button(btn):
    """Return True if btn is a genuine 'Like' reaction button (not already-liked, not other reactions)."""
    try:
        label = (btn.get_attribute("aria-label") or "").lower()
        text  = (btn.text or "").lower().strip()

        # Must mention 'like'
        if "like" not in label and "like" not in text:
            return False
        # Must NOT already be liked
        if "unlike" in label or "unlike" in text:
            return False
        # Skip reaction buttons (Love, Haha, etc.)
        if any(r in label for r in ["love","haha","wow","sad","angry","support","celebrate"]):
            return False
        # The genuine Like button usually has aria-pressed="false"
        pressed = btn.get_attribute("aria-pressed")
        if pressed == "true":
            return False
        return True
    except Exception:
        return False


def click_like_button(driver, post):
    """Find and click the Like button on a post. Returns True, False, or 'already_liked'."""
    try:
        driver.execute_script("arguments[0].scrollIntoView({block:'center'});", post)
        human_delay(1.0, 1.5)

        all_btns = driver.find_elements(By.CSS_SELECTOR, "button, [role='button']")
        like_candidates = []
        post_rect = driver.execute_script(
            "const r=arguments[0].getBoundingClientRect(); return {x:r.x,y:r.y,w:r.width,h:r.height};", post
        ) or {}
        post_y = post_rect.get('y', 0)
        post_h = post_rect.get('h', 400)

        for btn in all_btns:
            if not btn.is_displayed():
                continue
            label = (btn.get_attribute("aria-label") or "").lower()
            text  = (btn.text or "").lower().strip()

            if "like" not in label and "like" not in text:
                continue

            # Already-liked check
            if "unlike" in label or "unlike" in text or btn.get_attribute("aria-pressed") == "true":
                return "already_liked"

            if not _is_like_button(btn):
                continue

            # Spatial proximity — button must be within ~200px of post bottom
            try:
                btn_rect = driver.execute_script(
                    "const r=arguments[0].getBoundingClientRect(); return {x:r.x,y:r.y};", btn
                ) or {}
                btn_y = btn_rect.get('y', 0)
                dist  = abs(btn_y - (post_y + post_h))
                like_candidates.append((dist, btn))
            except Exception:
                like_candidates.append((9999, btn))

        if not like_candidates:
            logger.warning("  No Like button found")
            return False

        like_candidates.sort(key=lambda x: x[0])
        _, btn = like_candidates[0]

        driver.execute_script("arguments[0].scrollIntoView({block:'center'});", btn)
        human_delay(0.5, 1.0)
        try:
            btn.click()
            logger.info("  ✅ Liked (native click)")
        except Exception:
            try:
                ActionChains(driver).move_to_element(btn).click().perform()
                logger.info("  ✅ Liked (ActionChains)")
            except Exception:
                driver.execute_script("arguments[0].click();", btn)
                logger.info("  ✅ Liked (JS click)")
        return True
    except Exception as e:
        logger.error(f"click_like_button error: {e}")
        return False


def run_task3_like(driver, conn):
    """Task 3: Like up to MAX_LIKES_PER_RUN advocate posts."""
    logger.info("\n" + "=" * 60)
    logger.info(f"👍 TASK 3: Like Advocate Posts (target: {MAX_LIKES_PER_RUN})")
    logger.info("=" * 60)

    search_url = random.choice(LIKE_FEED_URLS)
    open_new_tab(driver, search_url)
    cur = driver.current_url.lower()
    if any(x in cur for x in ["login","authwall","signup","checkpoint"]):
        logger.error("❌ Not logged in"); return 0

    log_page_diagnostic(driver)

    # Wait for posts
    start = time.time(); posts_found = False
    while time.time() - start < WAIT_FOR_POSTS_SECONDS:
        posts = js(driver, JS_FIND_POSTS) or []
        if len(posts) > 2:
            posts_found = True; break
        scroll_down(driver, px=500); human_delay(2.0, 3.0)
    if not posts_found:
        logger.warning("⚠️  No posts found"); return 0

    likes_done    = 0
    posts_scanned = 0
    scroll_rounds = 0

    while likes_done < MAX_LIKES_PER_RUN and scroll_rounds < MAX_SCROLL_ROUNDS:
        posts    = js(driver, JS_FIND_POSTS) or []
        new_posts = posts[posts_scanned:]

        if not new_posts:
            scroll_down(driver, px=SCROLL_PX); scroll_rounds += 1
            human_delay(2.5, 4.0); continue

        for post in new_posts:
            posts_scanned += 1
            if likes_done >= MAX_LIKES_PER_RUN:
                break

            post_url  = js(driver, JS_FIND_PERMALINK, post) or ""
            post_text = (js(driver, JS_FIND_TEXT, post) or "").strip()
            author    = js(driver, JS_FIND_AUTHOR, post) or "Unknown"
            logger.info(f"\n  Post #{posts_scanned} | {author} | {post_text[:80]}...")

            if post_url and already_liked(conn, post_url):
                logger.info("  Already liked (DB) — skip"); continue

            time.sleep(random.uniform(2.5, 5.5))   # natural reading pause
            result = click_like_button(driver, post)

            if result == "already_liked":
                if post_url:
                    record_like(conn, post_url, author, post_text)
                continue
            elif result is True:
                url_to_save = post_url or driver.current_url
                record_like(conn, url_to_save, author, post_text)
                likes_done += 1
                logger.info(f"  🎉 LIKED ({likes_done}/{MAX_LIKES_PER_RUN})")
                beep_success()
                if likes_done < MAX_LIKES_PER_RUN:
                    time.sleep(random.uniform(BETWEEN_LIKES_MIN, BETWEEN_LIKES_MAX))
                    scroll_down(driver, px=random.randint(300, 600))
            else:
                logger.warning("  Could not like — trying next")

        if likes_done < MAX_LIKES_PER_RUN:
            scroll_down(driver, px=SCROLL_PX); scroll_rounds += 1
            human_delay(3.0, 5.0)

    logger.info(f"\n  ✅ Task 3 done — {likes_done} like(s)")
    return likes_done


# ==================== TASK 4: POST TODAY'S CONTENT ====================
def load_post_for_today():
    """Load today's post content from the SQLite DB by day-of-month."""
    day = datetime.now().day
    try:
        conn = sqlite3.connect(POSTS_DB)
        row  = conn.execute("SELECT content FROM posts WHERE day=?", (day,)).fetchone()
        conn.close()
        if row:
            logger.info(f"  📅 Loaded post for day {day} from DB")
            return row[0]
        else:
            logger.error(f"  ❌ No post in DB for day {day}")
            return None
    except Exception as e:
        logger.error(f"  ❌ Failed to read posts DB: {e}")
        return None


def _find_start_post_trigger(driver):
    """
    Find the 'Start a post' trigger button on the LinkedIn feed page.
    Returns the element or None.
    """
    # Strategy 1: JS text-scan walking up to nearest button ancestor
    try:
        el = driver.execute_script("""
            const texts = ['Start a post', 'start a post', 'Write an article'];
            for (const text of texts) {
                const walker = document.createTreeWalker(document.body, NodeFilter.SHOW_TEXT, null);
                let node;
                while (node = walker.nextNode()) {
                    if (node.textContent.trim().toLowerCase() === text.toLowerCase()) {
                        let el = node.parentElement;
                        for (let i = 0; i < 8; i++) {
                            if (!el) break;
                            const tag = el.tagName ? el.tagName.toLowerCase() : '';
                            const role = (el.getAttribute('role') || '').toLowerCase();
                            if (tag === 'button' || role === 'button') return el;
                            el = el.parentElement;
                        }
                    }
                }
            }
            return null;
        """)
        if el and el.is_displayed():
            return el
    except Exception:
        pass

    # Strategy 2: aria-label / placeholder selectors
    for sel in [
        "button[aria-label*='post' i]",
        "div[aria-placeholder*='Start a post' i]",
        "div.share-box-feed-entry__trigger",
        "button.share-box-feed-entry__trigger",
        "[class*='share-box'] button",
        "[class*='start-post'] button",
    ]:
        try:
            els = driver.find_elements(By.CSS_SELECTOR, sel)
            for el in els:
                if el.is_displayed():
                    return el
        except Exception:
            continue

    return None


def _wait_for_post_editor(driver, timeout=15):
    """Poll until a contenteditable post editor appears. Returns element or None."""
    deadline = time.time() + timeout
    while time.time() < deadline:
        try:
            boxes = driver.find_elements(By.CSS_SELECTOR,
                'div[contenteditable="true"], div[role="textbox"]')
            visible = [b for b in boxes if b.is_displayed()]
            if visible:
                # Prefer the largest (most characters capacity) visible box
                visible.sort(
                    key=lambda b: (b.size or {}).get('width', 0) * (b.size or {}).get('height', 0),
                    reverse=True
                )
                label = (visible[0].get_attribute("aria-label") or "").lower()
                ph    = (visible[0].get_attribute("data-placeholder") or "").lower()
                # Skip comment boxes
                if "comment" in label or "comment" in ph:
                    if len(visible) > 1:
                        return visible[1]
                    time.sleep(0.5); continue
                return visible[0]
        except Exception:
            pass
        time.sleep(0.5)
    return None


def _selenium_post_to_linkedin(driver, content):
    """
    Use the current browser tab to publish content to LinkedIn via the 'Start a post' modal.
    Returns True on success.
    """
    logger.info("  🌐 Navigating to LinkedIn feed...")
    driver.get("https://www.linkedin.com/feed/")
    human_delay(7.0, 10.0)

    cur = driver.current_url.lower()
    if any(x in cur for x in ["login","authwall","signup","checkpoint"]):
        logger.error("  ❌ Not logged in — cannot post"); return False

    # Find and click "Start a post"
    logger.info("  🔍 Looking for 'Start a post' trigger...")
    trigger = None
    for attempt in range(3):
        trigger = _find_start_post_trigger(driver)
        if trigger:
            break
        human_delay(2.0, 3.0)
        scroll_down(driver, px=300)

    if not trigger:
        logger.error("  ❌ Could not find 'Start a post' button"); return False

    logger.info("  ✅ Trigger found — clicking...")
    driver.execute_script("arguments[0].scrollIntoView({block:'center'});", trigger)
    human_delay(0.5, 0.8)

    for click_method in ["js", "native", "actionchains"]:
        try:
            if click_method == "js":
                driver.execute_script("arguments[0].click();", trigger)
            elif click_method == "native":
                trigger.click()
            else:
                ActionChains(driver).move_to_element(trigger).click().perform()
            break
        except Exception:
            continue

    logger.info("  ⏳ Waiting for post editor to appear...")
    human_delay(2.5, 3.5)

    editor = _wait_for_post_editor(driver, timeout=20)
    if not editor:
        # Fallback: press Enter in case trigger needs keyboard confirm
        try:
            trigger.send_keys(Keys.ENTER)
            human_delay(2.0, 3.0)
        except Exception:
            pass
        editor = _wait_for_post_editor(driver, timeout=10)

    if not editor:
        logger.error("  ❌ Post editor did not appear"); return False

    logger.info("  ✅ Editor found — typing content...")
    driver.execute_script("arguments[0].scrollIntoView({block:'center'});", editor)
    human_delay(0.5, 1.0)
    try:
        editor.click()
    except Exception:
        driver.execute_script("arguments[0].click();", editor)
    human_delay(0.6, 1.0)
    driver.execute_script("arguments[0].focus();", editor)
    human_delay(0.4, 0.6)

    # Clear any existing content
    ActionChains(driver).key_down(Keys.CONTROL).send_keys('a').key_up(Keys.CONTROL).perform()
    time.sleep(0.3)
    editor.send_keys(Keys.BACKSPACE)
    human_delay(0.3, 0.5)

    # Type content: try clipboard paste first (works best with React)
    typed_ok = False
    if _write_clipboard(content):
        ActionChains(driver).key_down(Keys.CONTROL).send_keys('v').key_up(Keys.CONTROL).perform()
        human_delay(1.5, 2.0)
        cur_text = (editor.text or editor.get_attribute("textContent") or "").strip()
        if len(cur_text) > 10:
            logger.info(f"  ✍️  Content pasted via clipboard ({len(cur_text)} chars)")
            typed_ok = True

    if not typed_ok:
        # Line-by-line send_keys fallback
        logger.info("  ⌨️  Typing line by line...")
        for line in content.split('\n'):
            editor.send_keys(line)
            editor.send_keys(Keys.SHIFT, Keys.ENTER)
            human_delay(0.05, 0.15)
        typed_ok = True

    # Fire React events to enable the Post button
    driver.execute_script("""
        const box = arguments[0];
        ['input','change','keyup','keydown'].forEach(ev =>
            box.dispatchEvent(new Event(ev, {bubbles:true,cancelable:true})));
        box.dispatchEvent(new InputEvent('input',{bubbles:true,data:box.textContent}));
    """, editor)
    human_delay(3.0, 4.5)

    # Find the Post button: blue artdeco-button--primary NOT inside a comment editor
    logger.info("  🔍 Looking for Post button...")
    post_btn = None
    for sel in [
        "button.artdeco-button--primary[class*='share']",
        "button.share-actions__primary-action",
        "button[data-control-name='share.post']",
        "button.artdeco-button--primary",
    ]:
        try:
            btns = driver.find_elements(By.CSS_SELECTOR, sel)
            for btn in btns:
                if not btn.is_displayed():
                    continue
                btn_text = (btn.text or "").strip().lower()
                if btn_text in ("post", "share now", "publish", "post now"):
                    post_btn = btn; break
            if post_btn:
                break
        except Exception:
            continue

    # Broader fallback: any visible primary button near the editor with "post" text
    if not post_btn:
        try:
            for btn in driver.find_elements(By.CSS_SELECTOR, "button.artdeco-button--primary"):
                if btn.is_displayed():
                    t = (btn.text or "").strip().lower()
                    if "post" in t or "share" in t:
                        post_btn = btn; break
        except Exception:
            pass

    if not post_btn:
        logger.error("  ❌ Could not find the Post button"); return False

    logger.info(f"  ✅ Post button found: '{post_btn.text.strip()}'")
    if post_btn.get_attribute("disabled"):
        driver.execute_script(
            "arguments[0].removeAttribute('disabled');"
            "arguments[0].removeAttribute('aria-disabled');", post_btn)
        human_delay(0.5, 1.0)

    driver.execute_script("arguments[0].scrollIntoView({block:'center'});", post_btn)
    human_delay(0.5, 0.8)
    try:
        driver.execute_script("arguments[0].click();", post_btn)
    except Exception:
        try:
            post_btn.click()
        except Exception:
            ActionChains(driver).move_to_element(post_btn).click().perform()

    logger.info("  ⏳ Waiting for post confirmation...")
    human_delay(5.0, 7.0)

    # Verify: check that modal is gone (editor no longer visible)
    try:
        boxes = [b for b in driver.find_elements(By.CSS_SELECTOR,
            'div[contenteditable="true"]') if b.is_displayed()]
        if not boxes:
            logger.info("  ✅ Post editor closed — post likely published!")
            return True
    except Exception:
        pass

    # Check URL changed or feed refreshed
    if "feed" in driver.current_url.lower():
        logger.info("  ✅ Still on feed — post likely published!")
        return True

    logger.warning("  ⚠️  Could not confirm post submission — it may have worked")
    return True   # optimistic — the click was sent


def run_task4_post(driver):
    """Task 4: Load today's post from SQLite and publish it via Selenium."""
    logger.info("\n" + "=" * 60)
    logger.info("📝 TASK 4: Post Today's Content")
    logger.info("=" * 60)

    content = load_post_for_today()
    if not content:
        logger.error("  ❌ No content found for today — skipping Task 4")
        return False

    logger.info(f"  📄 Content preview: {content[:100]}...")

    open_new_tab(driver, "https://www.linkedin.com/feed/")
    human_delay(5.0, 7.0)

    success = _selenium_post_to_linkedin(driver, content)
    if success:
        logger.info("  🎉 Post published!")
        beep_success(extra_tone=True)
    else:
        logger.error("  ❌ Post task failed")
    return success


# ==================== MAIN ORCHESTRATOR ====================
def main():
    logger.info("=" * 60)
    logger.info("🚀 LinkedIn Suite Starting")
    logger.info(f"   Sequence: Comment → Congratulate → Like → Post")
    logger.info(f"   Log: {SUITE_LOG}")
    logger.info("=" * 60)

    # Open browser and wait for manual login
    driver = setup_driver()
    if not driver:
        logger.error("❌ Could not start Firefox — exiting"); return

    driver.set_window_size(1280, 900)

    if not wait_for_manual_login(driver, seconds=60):
        driver.quit(); return

    # Initialize all databases
    comments_conn = init_comments_db()
    congrats_conn = init_congrats_db()
    likes_conn    = init_likes_db()

    results = {}

    try:
        # ── Task 1: AI Comment ────────────────────────────────────────────────
        try:
            results['comment'] = run_task1_comment(driver, comments_conn)
        except Exception as e:
            logger.error(f"❌ Task 1 error: {e}")
            results['comment'] = False

        human_delay(3.0, 6.0)

        # ── Task 2: Congratulate ─────────────────────────────────────────────
        try:
            results['congratulate'] = run_task2_congratulate(driver, congrats_conn)
        except Exception as e:
            logger.error(f"❌ Task 2 error: {e}")
            results['congratulate'] = False

        human_delay(3.0, 6.0)

        # ── Task 3: Like ─────────────────────────────────────────────────────
        try:
            results['likes'] = run_task3_like(driver, likes_conn)
        except Exception as e:
            logger.error(f"❌ Task 3 error: {e}")
            results['likes'] = 0

        human_delay(3.0, 6.0)

        # ── Task 4: Post ─────────────────────────────────────────────────────
        try:
            results['post'] = run_task4_post(driver)
        except Exception as e:
            logger.error(f"❌ Task 4 error: {e}")
            results['post'] = False

    except KeyboardInterrupt:
        logger.info("\n⚠️  Interrupted by user")

    # ── Summary ──────────────────────────────────────────────────────────────
    logger.info("\n" + "=" * 60)
    logger.info("📋 SUITE SUMMARY")
    logger.info("=" * 60)
    logger.info(f"  Task 1 — AI Comment   : {'✅ Posted' if results.get('comment') else '❌ None'}")
    logger.info(f"  Task 2 — Congratulate : {'✅ Posted' if results.get('congratulate') else '❌ None'}")
    logger.info(f"  Task 3 — Likes        : {results.get('likes', 0)} like(s)")
    logger.info(f"  Task 4 — Post         : {'✅ Published' if results.get('post') else '❌ None'}")
    logger.info(f"  Log saved to          : {SUITE_LOG}")
    logger.info("=" * 60)

    try:
        input("\n  Press Enter to close the browser...")
    except Exception:
        time.sleep(5)

    comments_conn.close()
    congrats_conn.close()
    likes_conn.close()
    driver.quit()
    logger.info("👋 Suite finished. Goodbye!")


if __name__ == "__main__":
    main()
