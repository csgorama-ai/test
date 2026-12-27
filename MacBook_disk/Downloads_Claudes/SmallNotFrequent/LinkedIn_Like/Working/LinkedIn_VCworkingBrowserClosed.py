#!/usr/bin/env python3
"""
LinkedIn AI Comment Bot
Automatically finds advocate posts on LinkedIn and posts an intelligent context-aware comment.
"""

import os
import sys
import time
import random
import logging
import sqlite3
import shutil
import tempfile
from datetime import datetime
import subprocess
import winsound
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

# ==================== CONFIGURATION ====================
PROFILE_CONFIG = {
    "profile_name": "DvUA0K9i.Profile 2",
    "profile_path": r"C:\Users\sandeep\AppData\Roaming\Mozilla\Firefox\Profiles\DvUA0K9i.Profile 2",
    "gmail_email":  "jainsandeep729@gmail.com",
    "description":  "Profile 19 - DvUA0K9i.Profile 2"
}

MAX_POSTS_TO_SCAN       = 50
MAX_SCROLL_ROUNDS       = 15
MAX_COMMENTS_PER_RUN   = 1
WAIT_FOR_POSTS_SECONDS  = 45
SCROLL_PX               = 1200
HUMAN_DELAY_MIN         = 2.0
HUMAN_DELAY_MAX         = 4.0
BETWEEN_COMMENTS_MIN    = 8.0
BETWEEN_COMMENTS_MAX    = 16.0

# ==================== VC PROFILES ====================
# 14 VC profiles, 2 dates each (days 1-28). Days 29-31 fall back to last profile.
VC_PROFILES = [
    {"name": "Lewis Craig",      "activity_url": "https://www.linkedin.com/in/lewiscraig/recent-activity/all/",      "days": [1,  15]},
    {"name": "Michael Duda",     "activity_url": "https://www.linkedin.com/in/michaelduda/recent-activity/all/",     "days": [2,  16]},
    {"name": "Reid Smith",       "activity_url": "https://www.linkedin.com/in/resmith/recent-activity/all/",         "days": [3,  17]},
    {"name": "Bernard Liautaud", "activity_url": "https://www.linkedin.com/in/bernardliautaud/recent-activity/all/", "days": [4,  18]},
    {"name": "Neil Rimer",       "activity_url": "https://www.linkedin.com/in/neilrimer/recent-activity/all/",       "days": [5,  19]},
    {"name": "Saul Klein",       "activity_url": "https://www.linkedin.com/in/saulklein/recent-activity/all/",       "days": [6,  20]},
    {"name": "Sean Park",        "activity_url": "https://www.linkedin.com/in/seanpark/recent-activity/all/",        "days": [7,  21]},
    {"name": "Simon Rogerson",   "activity_url": "https://www.linkedin.com/in/simonrogerson/recent-activity/all/",   "days": [8,  22]},
    {"name": "Ben White",        "activity_url": "https://www.linkedin.com/in/benwhite/recent-activity/all/",        "days": [9,  23]},
    {"name": "Rover",            "activity_url": "https://www.linkedin.com/in/rover/recent-activity/all/",            "days": [10, 24]},
    {"name": "Christoph Janz",   "activity_url": "https://www.linkedin.com/in/christophjanz/recent-activity/all/",   "days": [11, 25]},
    {"name": "Filip Dames",      "activity_url": "https://www.linkedin.com/in/filipdames/recent-activity/all/",      "days": [12, 26]},
    {"name": "Nenad Marovac",    "activity_url": "https://www.linkedin.com/in/nenadmarovac/recent-activity/all/",    "days": [13, 27]},
    {"name": "Niklas Zennstrom", "activity_url": "https://www.linkedin.com/in/niklaszennstrom/recent-activity/all/", "days": [14, 28]},
]

def get_todays_vc_profile():
    """Returns the VC profile for today by day of month. Days 29-31 fall back to last."""
    today = datetime.now().day
    for profile in VC_PROFILES:
        if today in profile["days"]:
            return profile
    return VC_PROFILES[-1]

FALLBACK_COMMENTS = [
    "Insightful post, thanks for sharing!",
    "Great perspective on this topic.",
    "Very interesting read, appreciate you sharing this.",
    "Thanks for the detailed insights here."
]

# AI comments use NVIDIA NIM (local nvidia_keys/, random key per call)

# ==================== JAVASCRIPT FUNCTIONS ====================
JS_FIND_TEXT = """
    const element = arguments[0];
    const textSelectors = [
        'span[dir="ltr"]',
        '.break-words',
        '.feed-shared-text__text-view',
        '[class*="commentary"]',
        '[class*="update-components-text"]',
        '[class*="search-result__snippet"]',
        '[class*="entity-result__snippet"]',
        '[class*="occludable-update"]',
        '.search-result__text',
        '.search-result__value',
        '[class*="entity-result__content"]',
        '[class*="attributed-text-segment-list"]',
        '.update-components-text',
        'p'
    ];
    for (const sel of textSelectors) {
        const found = element.querySelectorAll(sel);
        if (found.length > 0) {
            const text = Array.from(found).map(el => el.innerText || el.textContent).join(' ').trim();
            if (text.length > 10) return text;
        }
    }
    // Final fallback: raw innerText of the whole element
    const raw = (element.innerText || element.textContent || '').trim();
    return raw.slice(0, 800);
"""

JS_FIND_PERMALINK = """
    const element = arguments[0];
    const allLinks = element.querySelectorAll('a');

    // 1. FIRST priority: standalone post /posts/ URL — the "Copy link to post" format.
    //    Individual post URLs look like: /posts/username_slug-activity-1234567-XXXX
    //    They always contain "-activity-" which distinguishes them from profile/company
    //    post feeds like /company/name/posts/ or /in/name/posts/ which must be excluded.
    for (const link of allLinks) {
        const h = link.getAttribute('href') || '';
        if (h.includes('-activity-') &&
            (h.startsWith('/posts/') || h.match(/linkedin\\.com\\/posts\\//))) {
            let cleanUrl = h.startsWith('http') ? h : 'https://www.linkedin.com' + h;
            return cleanUrl.split('?')[0];
        }
    }

    // 2. SECOND priority: /feed/update/ or /activity/ href already in the DOM
    for (const link of allLinks) {
        const h = link.getAttribute('href') || '';
        if (h.includes('/feed/update/') || h.includes('/activity/')) {
            let cleanUrl = h.startsWith('http') ? h : 'https://www.linkedin.com' + h;
            return cleanUrl.split('?')[0];
        }
    }

    // 3. THIRD priority: URN extracted from an href that contains it inline
    for (const link of allLinks) {
        const h = link.getAttribute('href') || '';
        const match = h.match(/urn:li:(activity|ugcPost):\\d+/);
        if (match) {
            return 'https://www.linkedin.com/feed/update/' + match[0];
        }
    }

    // 4. LAST resort: construct from data-urn attributes (produces feed/update URL)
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
    const embeddedElems = element.querySelectorAll('[data-urn], [data-chameleon-result-urn], [data-search-result-urn]');
    for (const em of embeddedElems) {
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
        'span.feed-shared-actor__name',
        'span[data-test-id="actor-name"]',
        'a[data-test-id="actor-name"]',
        '.feed-shared-actor__name',
        '[class*="actor-name"]',
        '[class*="entity-result__primary-subtitle"]',
        '[class*="update-components-actor__name"]',
        'span[aria-hidden="true"]'
    ];
    for (const selector of selectors) {
        const author = element.querySelector(selector);
        if (author) {
            const name = author.innerText.trim();
            if (name.length > 1) return name;
        }
    }
    return '';
"""

JS_COMMENT_COUNT = """
    const element = arguments[0];
    const buttons = element.querySelectorAll('button');
    for (const button of buttons) {
        const ariaLabel = button.getAttribute('aria-label') || '';
        if (ariaLabel.includes('comment') && !ariaLabel.includes('more')) {
            const match = ariaLabel.match(/\\d+/);
            if (match) return parseInt(match[0]);
        }
    }
    return 0;
"""

JS_FIND_COMMENTS_TEXT = """
    const element = arguments[0];
    const commentsSection = element.closest('[data-urn]') || element;
    const comments = commentsSection.querySelectorAll(
        '.comments-comment-item__content, .feed-shared-comment__content, .comments-comment-item__main-content'
    );
    return Array.from(comments).map(c => c.innerText).join(' ');
"""

JS_FIND_POSTS = """
    const namedSelectors = [
        'li.reusable-search__result-container',
        '[data-chameleon-result-urn]',
        '[data-urn*="activity"]',
        '[data-urn*="ugcPost"]',
        '[data-urn*="reshare"]',
        'div.feed-shared-update-v2',
        'article',
        'div[role="article"]',
        'div[role="listitem"]'
    ];
    const hits = new Map();
    for (const sel of namedSelectors) {
        for (const el of document.querySelectorAll(sel)) {
            hits.set(el, el);
        }
    }
    if (hits.size > 2) return [...hits.values()];

    // Fallback: list items in main that have substantial content
    const mainLi = Array.from(document.querySelectorAll('main li'));
    const bigLi = mainLi.filter(el =>
        el.innerText && el.innerText.trim().length > 80 && el.offsetHeight > 50
    );
    if (bigLi.length > 0) return bigLi;

    const fallback = Array.from(document.querySelectorAll('ul > li, main > div > div'));
    return fallback.filter(el =>
        el.innerText && el.innerText.trim().length > 100 && el.offsetHeight > 80
    );
"""

JS_DIAGNOSTIC = """
    const selectors = [
        '[data-urn*="activity"]', '[data-urn*="ugcPost"]', '[data-chameleon-result-urn]',
        'li.reusable-search__result-container', '.reusable-search__result-container',
        'article', 'div[role="article"]', '[class*="entity-result"]',
        '[class*="occludable-update"]', '[class*="feed-shared-update-v2"]',
        'ul > li', 'main li'
    ];
    const result = {};
    for (const sel of selectors) {
        result[sel] = document.querySelectorAll(sel).length;
    }
    result['total_li'] = document.querySelectorAll('li').length;
    result['total_article'] = document.querySelectorAll('article').length;
    result['data_urn_count'] = document.querySelectorAll('[data-urn]').length;
    return JSON.stringify(result);
"""

# ==================== HELPER FUNCTIONS ====================
def setup_logging():
    log_path   = os.path.join(os.path.dirname(os.path.abspath(__file__)), "bot_run.log")
    spool_path = os.path.join(os.path.dirname(os.path.abspath(__file__)), "terminal_spool.log")
    fmt = logging.Formatter('%(asctime)s - %(levelname)s - %(message)s', datefmt='%Y-%m-%d %H:%M:%S')

    root = logging.getLogger()
    root.setLevel(logging.INFO)

    ch = logging.StreamHandler()
    ch.setFormatter(fmt)
    root.addHandler(ch)

    fh = logging.FileHandler(log_path, encoding='utf-8')
    fh.setFormatter(fmt)
    root.addHandler(fh)

    sh = logging.FileHandler(spool_path, mode='a', encoding='utf-8')
    sh.setFormatter(fmt)
    root.addHandler(sh)

    logger = logging.getLogger(__name__)
    logger.info(f"📄 Log file: {log_path}")
    return logger

logger = setup_logging()

def is_firefox_running():
    """Returns True if Firefox is already open (Windows tasklist check)."""
    try:
        result = subprocess.run(
            ["tasklist", "/FI", "IMAGENAME eq firefox.exe", "/FO", "CSV"],
            capture_output=True, text=True, timeout=5
        )
        return "firefox.exe" in result.stdout.lower()
    except Exception:
        return False

def _build_options(profile_path):
    """Build Firefox options with stealth prefs for the given profile path."""
    options = Options()
    options.profile = profile_path
    options.set_preference("dom.webdriver.enabled", False)
    options.set_preference("useAutomationExtension", False)
    options.set_preference("marionette", True)
    options.set_preference("general.useragent.override",
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64; rv:132.0) Gecko/20100101 Firefox/132.0")
    options.set_preference("browser.sessionstore.resume_from_crash", False)
    options.set_preference("browser.sessionhistory.max_entries", 10)
    return options

def setup_driver():
    profile_src = PROFILE_CONFIG["profile_path"]
    if not os.path.exists(profile_src):
        logger.error(f"❌ Firefox profile not found at: {profile_src}")
        return None

    gecko_service = Service(GeckoDriverManager().install())

    # ── If Firefox is already open, reuse the real profile (no copy needed) ─────
    # geckodriver will open a NEW WINDOW inside the existing Firefox session,
    # preserving the logged-in LinkedIn cookies — no second login required.
    if is_firefox_running():
        logger.info("🦊 Firefox already open — reusing existing session (no profile copy)")
        try:
            driver = webdriver.Firefox(service=gecko_service, options=_build_options(profile_src))
            driver.set_page_load_timeout(60)
            driver.execute_script("Object.defineProperty(navigator, 'webdriver', {get: () => undefined})")
            logger.info("✓ Attached to existing Firefox session")
            return driver
        except Exception as e:
            logger.warning(f"⚠️ Could not reuse existing Firefox ({e}). Falling back to profile copy...")

    # ── Fresh start: copy profile to temp dir to avoid lock conflicts ────────────
    logger.info("📁 No Firefox running — copying profile to temp dir...")
    try:
        tmp_profile = tempfile.mkdtemp(prefix="ff_linkedin_")
        shutil.copytree(profile_src, tmp_profile, dirs_exist_ok=True,
                        ignore=lambda d, f: [x for x in f if x in ("parent.lock", "lock")])
        logger.info(f"📍 Temp profile: {tmp_profile}")
        driver = webdriver.Firefox(service=gecko_service, options=_build_options(tmp_profile))
        driver.set_page_load_timeout(60)
        driver.execute_script("Object.defineProperty(navigator, 'webdriver', {get: () => undefined})")
        logger.info("✓ Firefox driver initialized with fresh profile copy")
        return driver
    except Exception as e:
        logger.error(f"❌ Failed to initialize Firefox driver: {e}")
        return None

def js(driver, script, *args):
    try:
        return driver.execute_script(script, *args)
    except Exception as e:
        logger.debug(f"JavaScript execution failed: {e}")
        return None

def human_delay(min_seconds=HUMAN_DELAY_MIN, max_seconds=HUMAN_DELAY_MAX):
    time.sleep(random.uniform(min_seconds, max_seconds))

def scroll_down(driver, px=SCROLL_PX):
    driver.execute_script(f"window.scrollBy(0, {px});")
    human_delay(0.5, 1.0)

def log_page_diagnostic(driver):
    url   = driver.current_url
    title = driver.title
    logger.info(f"Current URL: {url}")
    logger.info(f"Page title: {title}")
    if "login" in url.lower():
        logger.warning("⚠️ Login page detected - please log in manually first")

HIRING_KEYWORDS = [
    "we are hiring", "we're hiring", "now hiring", "job opening", "open position",
    "looking for", "we are looking", "join our team", "career opportunity",
    "apply now", "vacancy", "job opportunity", "hiring for", "recruiting",
    "open role", "immediate opening"
]

def is_hiring_post(post_text):
    text_lower = post_text.lower()
    return any(kw in text_lower for kw in HIRING_KEYWORDS)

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

# Path to the subprocess helper that calls Claude
_CLAUDE_HELPER = os.path.join(os.path.dirname(os.path.abspath(__file__)), "claude_comment.py")

def generate_intelligent_comment(post_text):
    # Hiring posts always get this exact comment
    if is_hiring_post(post_text):
        logger.info("  🏢 Hiring post detected — using fixed comment")
        return "Commenting For Better Reach"

    if not post_text:
        return random.choice(FALLBACK_COMMENTS)

    # ── Strategy 1: Claude via subprocess — OS-level hard 25-second kill ─────────
    # subprocess.run(timeout=25) uses TerminateProcess on Windows — truly hard.
    # No thread/GIL issue; the child process is killed by the OS.
    if os.path.exists(_CLAUDE_HELPER):
        try:
            result = subprocess.run(
                ["python", _CLAUDE_HELPER],
                input=post_text[:1500],
                capture_output=True,
                text=True,
                timeout=25,           # hard OS-level kill after 25 seconds
                encoding="utf-8",
                errors="replace",
            )
            if result.returncode == 0:
                comment = result.stdout.strip()
                if comment and len(comment) > 10:
                    logger.info("  🤖 Comment generated via NVIDIA (subprocess)")
                    return comment
            else:
                logger.warning(f"  ⚠️ NVIDIA subprocess exited {result.returncode}: {result.stderr[:200]}")
        except subprocess.TimeoutExpired:
            logger.warning("  ⚠️ NVIDIA subprocess killed after 25s — trying direct NVIDIA call")
        except Exception as e:
            logger.warning(f"  ⚠️ NVIDIA subprocess error: {e}")

    try:
        comment, key_id = nvidia_chat(
            _build_comment_prompt(post_text),
            max_tokens=150,
            temperature=0.7,
            log_fn=logger.info,
        )
        if comment and len(comment) > 10:
            logger.info(f"  🤖 Comment generated via NVIDIA direct (key={key_id})")
            return comment
    except Exception as e:
        logger.error(f"  🤖 NVIDIA direct call failed: {e}")

    logger.warning("  ⚠️ All AI providers failed — using static fallback")
    return random.choice(FALLBACK_COMMENTS)

def fetch_full_post_text(driver):
    """
    Extract the full post text from the currently loaded full-post page.
    The driver must already be on the post's own page (only one post visible).
    No new tab, no body-text fallback — clean extraction only.
    Returns the full text string, or empty string on failure.
    """
    full_text_selectors = [
        '[class*="update-components-text"] span[dir="ltr"]',
        '[class*="attributed-text-segment-list"] span',
        'div.feed-shared-update-v2__description span[dir="ltr"]',
        '.break-words span[dir="ltr"]',
        '.feed-shared-text__text-view',
        'div[data-test-id="main-feed-activity-card__commentary"]',
        'article span[dir="ltr"]',
    ]
    for sel in full_text_selectors:
        try:
            elements = driver.find_elements(By.CSS_SELECTOR, sel)
            if elements:
                text = " ".join(
                    (el.text or el.get_attribute("innerText") or "").strip()
                    for el in elements
                    if el.is_displayed()
                ).strip()
                if len(text) > 40:
                    logger.info(f"  📄 Full text ({len(text)} chars) via '{sel}'")
                    return text[:2000]
        except Exception:
            continue
    logger.warning("  ⚠️ Could not extract post text on full page — will use search snippet")
    return ""


def _read_clipboard() -> str:
    """
    Read the current Windows clipboard text using PowerShell.
    Returns empty string on failure.
    """
    try:
        result = subprocess.run(
            ["powershell", "-Command", "Get-Clipboard"],
            capture_output=True, text=True, timeout=5, encoding="utf-8", errors="replace"
        )
        return (result.stdout or "").strip()
    except Exception:
        return ""

def _write_clipboard(text: str) -> bool:
    """
    Write exact string to the Windows clipboard using native ctypes.
    This completely avoids the trailing '\\r\\n' that PowerShell's Set-Clipboard adds,
    which was causing accidental line breaks when pasted into LinkedIn.
    """
    import ctypes
    from ctypes import wintypes
    try:
        user32 = ctypes.windll.user32
        kernel32 = ctypes.windll.kernel32
        
        user32.OpenClipboard.argtypes = [wintypes.HWND]
        user32.OpenClipboard.restype = wintypes.BOOL
        user32.EmptyClipboard.argtypes = []
        user32.EmptyClipboard.restype = wintypes.BOOL
        user32.SetClipboardData.argtypes = [wintypes.UINT, wintypes.HANDLE]
        user32.SetClipboardData.restype = wintypes.HANDLE
        user32.CloseClipboard.argtypes = []
        user32.CloseClipboard.restype = wintypes.BOOL
        
        kernel32.GlobalAlloc.argtypes = [wintypes.UINT, ctypes.c_size_t]
        kernel32.GlobalAlloc.restype = wintypes.HGLOBAL
        kernel32.GlobalLock.argtypes = [wintypes.HGLOBAL]
        kernel32.GlobalLock.restype = wintypes.LPVOID
        kernel32.GlobalUnlock.argtypes = [wintypes.HGLOBAL]
        kernel32.GlobalUnlock.restype = wintypes.BOOL

        if not user32.OpenClipboard(0):
            return False
        user32.EmptyClipboard()
        
        text_encoded = text.encode('utf-16le') + b'\0\0'
        # GMEM_MOVEABLE = 0x0002
        hGlobalMem = kernel32.GlobalAlloc(0x0002, len(text_encoded))
        pGlobalMem = kernel32.GlobalLock(hGlobalMem)
        
        # memmove avoids the 64-bit pointer truncation bug found in msvcrt.memcpy
        ctypes.memmove(pGlobalMem, text_encoded, len(text_encoded))
        
        kernel32.GlobalUnlock(hGlobalMem)
        # 13 is CF_UNICODETEXT
        user32.SetClipboardData(13, wintypes.HANDLE(hGlobalMem))
        user32.CloseClipboard()
        return True
    except Exception as e:
        logger.error(f"  ⚠️  Clipboard write error: {e}")
        try:
            ctypes.windll.user32.CloseClipboard()
        except:
            pass
        return False


def get_post_permalink_via_menu(driver, post):
    """
    Click the three-dot (...) menu on the post, then click the
    'Copy link to post' menu item so LinkedIn copies the standalone
    /posts/username_slug-activity-id URL to the clipboard.
    Returns the URL string, or empty string on failure.
    """
    try:
        # Scroll post into view so its action buttons are rendered
        driver.execute_script("arguments[0].scrollIntoView({block: 'center'});", post)
        human_delay(0.8, 1.2)

        # Find the three-dot button INSIDE this post element
        menu_btn = None
        for selector in [
            "button[aria-label*='control menu' i]",
            "button[aria-label*='More options' i]",
            "button[aria-label*='More actions' i]",
            "button[aria-label*='Open menu' i]",
            "button[aria-label*='ellipsis' i]",
            "[data-control-name='ellipsis']",
        ]:
            try:
                btns = post.find_elements(By.CSS_SELECTOR, selector)
                for btn in btns:
                    if btn.is_displayed():
                        menu_btn = btn
                        break
                if menu_btn:
                    break
            except Exception:
                continue

        if not menu_btn:
            logger.debug("  ⚙️  No three-dot button found inside post element")
            return ""

        # ── Inject clipboard interceptor BEFORE opening the menu ─────────────────
        # LinkedIn's "Copy link to post" calls navigator.clipboard.writeText() (a JS API),
        # not an anchor href — so we monkey-patch it to save the value in window.__captured_link.
        try:
            driver.execute_script("""
                window.__captured_link = '';
                try {
                    const origWrite = navigator.clipboard.writeText.bind(navigator.clipboard);
                    navigator.clipboard.writeText = function(text) {
                        window.__captured_link = text;
                        console.log('[CLIP_INTERCEPT]', text);
                        try { return origWrite(text); } catch(e) { return Promise.resolve(); }
                    };
                } catch(e) {
                    // clipboard API may not be available in this context — no-op
                }
            """)
        except Exception:
            pass

        # Click the three-dot button (JS click avoids accidental navigation)
        driver.execute_script("arguments[0].scrollIntoView({block: 'center'});", menu_btn)
        human_delay(0.3, 0.5)
        driver.execute_script("arguments[0].click();", menu_btn)
        human_delay(1.5, 2.0)   # wait for dropdown to render

        # ── Find and CLICK the "Copy link to post" item ──────────────────────────
        # LinkedIn renders this as a <span> inside a <button> or <a> in the dropdown.
        copy_link_btn = None
        try:
            candidates = driver.find_elements(
                By.XPATH,
                "//*[contains(translate(normalize-space(text()),"
                "'ABCDEFGHIJKLMNOPQRSTUVWXYZ','abcdefghijklmnopqrstuvwxyz'),"
                "'copy link to post')]"
                " | //*[contains(translate(normalize-space(.),"
                "'ABCDEFGHIJKLMNOPQRSTUVWXYZ','abcdefghijklmnopqrstuvwxyz'),"
                "'copy link to post')]/self::button"
                " | //*[contains(translate(normalize-space(.),"
                "'ABCDEFGHIJKLMNOPQRSTUVWXYZ','abcdefghijklmnopqrstuvwxyz'),"
                "'copy link to post')]/self::a"
            )
            for c in candidates:
                if c.is_displayed():
                    copy_link_btn = c
                    break
        except Exception:
            pass

        # Wider fallback: any visible element whose text contains "copy link"
        if not copy_link_btn:
            try:
                for el in driver.find_elements(By.XPATH,
                    "//*[contains(translate(., 'ABCDEFGHIJKLMNOPQRSTUVWXYZ',"
                    "'abcdefghijklmnopqrstuvwxyz'), 'copy link')]"
                ):
                    if el.is_displayed() and el.tag_name.lower() in ('button', 'a', 'span', 'li'):
                        copy_link_btn = el
                        break
            except Exception:
                pass

        permalink = ""

        if copy_link_btn:
            # Clear clipboard before clicking so we can detect the new value
            try:
                subprocess.run(
                    ["powershell", "-Command", "Set-Clipboard -Value ''"],
                    capture_output=True, timeout=3
                )
            except Exception:
                pass

            try:
                driver.execute_script("arguments[0].click();", copy_link_btn)
                logger.info("  📋 Clicked 'Copy link to post'")
            except Exception:
                try:
                    copy_link_btn.click()
                    logger.info("  📋 Clicked 'Copy link to post' (native)")
                except Exception as ce:
                    logger.warning(f"  ⚠️  Could not click copy-link item: {ce}")

            human_delay(1.5, 2.0)   # let LinkedIn copy to clipboard and show the toast

            # ── Strategy 1: Read intercepted JS clipboard value ───────────────────────
            # The interceptor injected above captures whatever navigator.clipboard.writeText()
            # was called with — this is the most reliable source.
            try:
                captured = driver.execute_script("return window.__captured_link || '';")
                if captured and 'linkedin.com' in captured and (
                    '-activity-' in captured or '/posts/' in captured
                    or '/feed/update/' in captured or 'urn:li:' in captured
                ):
                    permalink = captured.split('?')[0]
                    logger.info(f"  🔗 Permalink from JS clipboard interceptor: {permalink[:90]}")
            except Exception as e:
                logger.debug(f"  ⚠️  JS clipboard read failed: {e}")

            # ── Strategy 2: Grab URL directly from the "View post" popup toast ───────
            # When you click "Copy link", LinkedIn shows a toast: "Link copied to clipboard. View post."
            if not permalink:
                try:
                    toast_links = driver.find_elements(
                        By.XPATH,
                        "//div[contains(@class, 'artdeco-toast')]//a[contains(@href, 'urn:li') or contains(@href, 'posts') or contains(@href, 'activity')] | "
                        "//a[contains(translate(normalize-space(.), 'ABCDEFGHIJKLMNOPQRSTUVWXYZ', 'abcdefghijklmnopqrstuvwxyz'), 'view post')]"
                    )
                    for tl in toast_links:
                        if tl.is_displayed():
                            thref = tl.get_attribute('href') or ''
                            if 'linkedin.com' in thref and ('/posts/' in thref or '/feed/update/' in thref or '-activity-' in thref):
                                permalink = thref.split('?')[0]
                                logger.info(f"  🔗 Permalink extracted directly from Toast banner: {permalink[:90]}")
                                # Close the toast so it doesn't block future clicks
                                try:
                                    close_btn = tl.find_element(By.XPATH, "./ancestor::div[1]//button[contains(@class, 'dismiss')] | ./ancestor::div[contains(@class, 'artdeco-toast')]//button")
                                    driver.execute_script("arguments[0].click();", close_btn)
                                except Exception:
                                    pass
                                break
                except Exception as e:
                    logger.debug(f"  ⚠️  Toast extraction attempt failed: {e}")

            # ── Strategy 3: Read clipboard via PowerShell (final fallback) ───────────
            if not permalink:
                clipped = _read_clipboard()
                logger.info(f"  📋 Clipboard after click: '{clipped[:120]}'")
                if clipped and 'linkedin.com' in clipped and (
                    '-activity-' in clipped or '/posts/' in clipped
                    or '/feed/update/' in clipped or 'urn:li:' in clipped
                ):
                    permalink = clipped.split('?')[0]
                    logger.info(f"  🔗 Permalink from clipboard fallback: {permalink[:90]}")
                else:
                    logger.warning(f"  ⚠️  Clipboard didn't contain a LinkedIn post URL: '{clipped[:120]}'")
        else:
            logger.warning("  ⚠️  'Copy link to post' item not found in dropdown")

        # ── Fallback: scan page for any LinkedIn post href ────────────────────────
        if not permalink:
            try:
                for css in [
                    'a[href*="-activity-"]',
                    'a[href*="/feed/update/"]',
                    'a[href*="urn:li:"]',
                ]:
                    for a in driver.find_elements(By.CSS_SELECTOR, css):
                        if a.is_displayed():
                            href = a.get_attribute('href') or ''
                            if 'linkedin.com' in href and ('/feed/update/' in href or '/posts/' in href or '-activity-' in href):
                                permalink = href.split('?')[0]
                                logger.info(f"  🔗 Permalink via href fallback: {permalink[:90]}")
                                break
                    if permalink:
                        break
            except Exception:
                pass

        # Close the dropdown
        try:
            driver.find_element(By.TAG_NAME, 'body').send_keys(Keys.ESCAPE)
            human_delay(0.5, 1.0)
        except Exception:
            pass

        if not permalink:
            logger.warning("  ⚠️  Could not obtain permalink from (...) menu")

        return permalink

    except Exception as e:
        logger.warning(f"  ⚠️  get_post_permalink_via_menu error: {e}")
        return ""


def open_comments(driver, post):
    """
    Ensure the comment text box is visible and focused on the page.
    On standalone post pages LinkedIn pre-renders the comment box — we just
    need to click/focus it. On search/feed pages we click the Comment action button.
    """
    try:
        # ── Phase 1: check if a comment box is already visible on the page ───────
        # Standalone post pages (the URL we navigate to) already have the comment
        # placeholder rendered — we simply click it to focus, no button needed.
        boxes = driver.find_elements(
            By.CSS_SELECTOR,
            'div[contenteditable="true"], div[role="textbox"]'
        )
        for box in boxes:
            if not box.is_displayed():
                continue
            label = (box.get_attribute("aria-label") or "").lower()
            ph    = (box.get_attribute("data-placeholder") or "").lower()
            if "comment" in label or "comment" in ph or "add a comment" in ph:
                logger.info(f"  ✅ Comment box already visible — clicking to focus. label='{label}' ph='{ph}'")
                driver.execute_script("arguments[0].scrollIntoView({block: 'center'});", box)
                human_delay(0.5, 1.0)
                try:
                    driver.execute_script("arguments[0].click(); arguments[0].focus();", box)
                except Exception:
                    pass
                human_delay(0.8, 1.2)
                return True

        # ── Phase 2: scroll post into view and look for the Comment action button ─
        driver.execute_script("arguments[0].scrollIntoView({block: 'center'});", post)
        human_delay(1.5, 2.0)

        all_buttons = driver.find_elements(By.CSS_SELECTOR, "button, [role='button']")
        logger.info(f"  🔍 Searching {len(all_buttons)} page-level buttons for comment action...")

        for btn in all_buttons:
            if not btn.is_displayed():
                continue

            label = (btn.get_attribute("aria-label") or "").lower()
            text  = (btn.text or "").lower()

            has_comment_icon = False
            try:
                svgs = btn.find_elements(By.CSS_SELECTOR, "svg[data-test-icon*='comment']")
                if svgs:
                    has_comment_icon = True
            except Exception:
                pass

            if "comment" in label or "comment" in text or has_comment_icon:
                logger.info(f"  👁️ Candidate: label='{label}' text='{text}' icon={has_comment_icon}")
                aria_expanded = btn.get_attribute("aria-expanded")
                if aria_expanded == "true":
                    logger.info("  ↩️  Comment section flagged open — checking for box...")
                    # Verify the box is actually there before returning True
                    for box in driver.find_elements(By.CSS_SELECTOR,
                            'div[contenteditable="true"], div[role="textbox"]'):
                        if box.is_displayed():
                            return True
                    # Box not visible despite aria-expanded — fall through and click anyway

                driver.execute_script("arguments[0].scrollIntoView({block: 'center'});", btn)
                human_delay(0.5, 1.0)
                try:
                    driver.execute_script("arguments[0].removeAttribute('target');", btn)
                except Exception:
                    pass
                try:
                    btn.click()
                    logger.info("  ✅ Clicked comment button (native)")
                except Exception:
                    try:
                        ActionChains(driver).move_to_element(btn).click().perform()
                        logger.info("  ✅ Clicked comment button (ActionChains)")
                    except Exception:
                        driver.execute_script("arguments[0].click();", btn)
                        logger.info("  ✅ Clicked comment button (JS)")

                human_delay(2.0, 3.0)
                return True

        logger.warning("  ⚠️ No comment button found anywhere on page")
        return False
    except Exception as e:
        logger.debug(f"Error opening comments: {e}")
        return False

def post_linkedin_comment(driver, post, comment_text):
    try:
        # ── Find the comment box ─────────────────────────────────────────────────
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
            logger.warning("  No contenteditable comment box found on page")
            return False

        logger.info(f"  Found comment box, label='{comment_box.get_attribute('aria-label')}'")
        driver.execute_script("arguments[0].scrollIntoView({block: 'center'});", comment_box)
        human_delay(0.5, 1.0)

        # ── Click to focus ───────────────────────────────────────────────────────
        try:
            comment_box.click()
        except Exception:
            driver.execute_script("arguments[0].click();", comment_box)
        human_delay(0.6, 1.0)
        driver.execute_script("arguments[0].focus();", comment_box)
        human_delay(0.4, 0.6)

        # ── Strategy A: Clipboard Paste (The only 100% reliable method for React contenteditable) ─
        typed_ok = False
        try:
            # First, write the exact comment text to the OS clipboard (without any trailing newlines)
            if _write_clipboard(comment_text):
                human_delay(0.3, 0.5)
                # Send Ctrl+V (or Cmd+V) directly to the box
                from selenium.webdriver.common.keys import Keys as _Keys
                ActionChains(driver).key_down(_Keys.CONTROL).send_keys('v').key_up(_Keys.CONTROL).perform()
                human_delay(1.0, 1.5)

                current_text = (comment_box.text or comment_box.get_attribute("textContent") or "").strip()
                if len(current_text) > 5:
                    logger.info(f"  ✍️  Typed via native clipboard paste ({len(current_text)} chars)")
                    typed_ok = True
                else:
                    logger.warning("  ⚠️  Clipboard paste produced no text — trying execCommand")
            else:
                logger.warning("  ⚠️  Native clipboard write failed — skipping to next typing strategy")
        except Exception as e:
            logger.warning(f"  ⚠️  Clipboard Paste failed: {e}")

        # ── Strategy B: execCommand insertText (Chrome-friendly fallback) ────────
        if not typed_ok:
            try:
                driver.execute_script(
                    "arguments[0].focus();"
                    "document.execCommand('selectAll', false, null);"
                    "document.execCommand('insertText', false, arguments[1]);",
                    comment_box, comment_text
                )
                human_delay(1.0, 1.5)
                current_text = (comment_box.text or comment_box.get_attribute("textContent") or "").strip()
                if len(current_text) > 5:
                    logger.info(f"  ✍️  Typed via execCommand ({len(current_text)} chars)")
                    typed_ok = True
                else:
                    logger.warning("  ⚠️  execCommand produced no text — trying send_keys fallback")
            except Exception as e:
                logger.warning(f"  ⚠️  execCommand failed: {e}")

        # ── Strategy C: send_keys (Last resort, known to break words visually in LinkedIn) ─
        if not typed_ok:
            logger.info("  ⚠️  Using slow send_keys fallback...")
            try:
                words = comment_text.split(' ')
                for i, word in enumerate(words):
                    chunk = word + " " if i < len(words) - 1 else word
                    comment_box.send_keys(chunk)
                    human_delay(0.02, 0.05)
                human_delay(1.0, 1.5)
                current_text = (comment_box.text or comment_box.get_attribute("textContent") or "").strip()
                if len(current_text) > 5:
                    logger.info(f"  ✍️  Typed via send_keys fallback ({len(current_text)} chars)")
                    typed_ok = True
            except Exception as e:
                logger.warning(f"  ⚠️  send_keys fallback failed: {e}")

        if not typed_ok:
            logger.error("  ❌ All typing strategies failed — aborting comment")
            return False

        # ── Fire React/Vue input events to activate the submit button ────────────
        driver.execute_script("""
            const box = arguments[0];
            ['input', 'change', 'keyup', 'keydown'].forEach(ev => {
                box.dispatchEvent(new Event(ev, { bubbles: true, cancelable: true }));
            });
            box.dispatchEvent(new InputEvent('input', { bubbles: true, data: box.textContent }));
        """, comment_box)
        human_delay(3.0, 4.0)  # React needs time to enable the blue submit button

        # Screenshot before submit
        try:
            pre_shot = os.path.join(os.path.dirname(os.path.abspath(__file__)), "debug_before_submit.png")
            driver.save_screenshot(pre_shot)
            logger.info(f"  📸 Pre-submit screenshot: {pre_shot}")
        except Exception:
            pass

        posted = False

        # --- Find Submit Button By Geographic Proximity ---
        # Instead of trusting React DOM wrappers, we find all possible submit buttons
        # and click the one physically closest to the comment box.
        primary_btns = driver.find_elements(By.CSS_SELECTOR, "button.artdeco-button--primary, button.comments-comment-box__submit-button, button[type='submit']")
        
        closest_btn = None
        min_distance = 999999

        for btn in primary_btns:
            if not btn.is_displayed():
                continue
            try:
                # Exclude the "Comment" button from the post action bar if it leaked through
                # Action bar buttons usually don't have type='submit' but just in case
                btn_text = (btn.text or btn.get_attribute('textContent') or "").strip().lower()
                if "comment" in btn_text and btn.get_attribute('type') != 'submit':
                    continue

                btn_y = btn.location['y']
                box_y = comment_box.location['y']
                dist = abs(btn_y - box_y)
                
                # The post button is typically within 150px vertically
                if dist < 300 and dist < min_distance:
                    min_distance = dist
                    closest_btn = btn
            except Exception:
                continue

        if closest_btn:
            btn_text = (closest_btn.text or closest_btn.get_attribute('textContent') or "").strip()
            disabled = closest_btn.get_attribute("disabled")
            logger.info(f"  Found closest Submit button: '{btn_text}' (distance: {min_distance}px) disabled={disabled}")

            # Force-enable the button in case React hasn't updated yet
            if disabled:
                driver.execute_script("""
                    arguments[0].removeAttribute('disabled');
                    arguments[0].removeAttribute('aria-disabled');
                """, closest_btn)
                logger.info("  Removed disabled attribute")
                human_delay(0.5, 0.8)

            try:
                driver.execute_script("arguments[0].scrollIntoView({block:'center'});", closest_btn)
                human_delay(0.5, 0.8)
                driver.execute_script("arguments[0].click();", closest_btn)
                logger.info(f"  ✅ Clicked primary submit button: '{btn_text}'")
                posted = True
            except Exception as e:
                logger.debug(f"  JS click failed on primary btn: {e}")
                try:
                    ActionChains(driver).move_to_element(closest_btn).click().perform()
                    logger.info(f"  ✅ Clicked primary submit button (ActionChains)")
                    posted = True
                except Exception as e2:
                    logger.debug(f"  ActionChains click failed: {e2}")

        # --- Strategy 3: Press Ctrl+Enter inside the comment box (LinkedIn's native multi-line submit) ---
        if not posted:
            try:
                logger.info("  Trying Ctrl+Enter to submit (avoids inserting newline)...")
                comment_box.click()
                human_delay(0.3, 0.5)
                # Tab then enter sometimes works better, but Ctrl+Enter is the standard submit for LinkedIn's Lexical editor
                from selenium.webdriver.common.keys import Keys as _Keys
                ActionChains(driver).key_down(_Keys.CONTROL).send_keys(_Keys.ENTER).key_up(_Keys.CONTROL).perform()
                logger.info("  ✅ Submitted via Ctrl+Enter")
                posted = True
            except Exception as e:
                logger.debug(f"  Ctrl+Enter key failed: {e}")

        # --- Strategy 4: Ctrl+Enter fallback ---
        if not posted:
            try:
                logger.info("  Trying Ctrl+Enter to submit...")
                comment_box.send_keys(Keys.CONTROL, Keys.ENTER)
                logger.info("  ✅ Submitted via Ctrl+Enter")
                posted = True
            except Exception as e:
                logger.debug(f"  Ctrl+Enter failed: {e}")

        # --- Evaluate Success ---
        human_delay(1.5, 2.5)  # wait for LinkedIn to process the post
        
        # Verify the comment box emptied out (which proves successful submission)
        final_text = (comment_box.text or comment_box.get_attribute("textContent") or "").strip()
        if len(final_text) > 5:
            logger.warning("  ⚠️  Comment box still has text after trying to submit. Submission likely failed!")
            posted = False

        if posted:
            human_delay(4.0, 5.0)
            try:
                screenshot_path = os.path.join(os.path.dirname(os.path.abspath(__file__)), "comment_success.png")
                driver.save_screenshot(screenshot_path)
                logger.info(f"  📸 Screenshot saved to: {screenshot_path}")
            except Exception:
                pass
            return True

        logger.warning("  ⚠️  Could not click the Comment button — comment NOT saved")
        return False

    except Exception as e:
        logger.error(f"Error posting comment: {e}")
        return False

# ==================== DATABASE ====================
def init_database():
    db_path = os.path.join(os.path.dirname(os.path.abspath(__file__)), "linkedin_ai_comments.db")
    conn = sqlite3.connect(db_path)

    # Create table with full schema
    conn.execute("""
        CREATE TABLE IF NOT EXISTS ai_commented_posts (
            id               INTEGER PRIMARY KEY AUTOINCREMENT,
            post_url         TEXT UNIQUE,
            author           TEXT,
            post_text        TEXT,
            comment          TEXT,
            profile_key      TEXT,
            commented_at     TIMESTAMP DEFAULT CURRENT_TIMESTAMP
        )
    """)
    conn.commit()

    # Migration
    existing_cols = {row[1] for row in conn.execute("PRAGMA table_info(ai_commented_posts)")}
    needed_cols = {
        "author":           "TEXT",
        "post_text":        "TEXT",
        "comment":          "TEXT",
        "profile_key":      "TEXT",
        "commented_at":     "TIMESTAMP DEFAULT CURRENT_TIMESTAMP",
    }
    for col, col_type in needed_cols.items():
        if col not in existing_cols:
            conn.execute(f"ALTER TABLE ai_commented_posts ADD COLUMN {col} {col_type}")
            logger.info(f"  🔧 DB migration: added missing column '{col}'")
    conn.commit()

    logger.info("✓ Database initialized")
    return conn

def already_commented(conn, post_url, post_text=""):
    if not conn:
        return False
    try:
        if post_url:
            if conn.execute(
                "SELECT id FROM ai_commented_posts WHERE post_url = ?", (post_url,)
            ).fetchone() is not None:
                return True
                
        if post_text and len(post_text) > 30:
            prefix = post_text[:100]
            # Check recent posts for same text prefix to avoid duplicates due to URL variations
            recent_posts = conn.execute(
                "SELECT post_text FROM ai_commented_posts ORDER BY id DESC LIMIT 500"
            ).fetchall()
            for row in recent_posts:
                db_text = row[0]
                if db_text and len(db_text) > 30 and db_text[:100] == prefix:
                    return True
                    
        return False
    except Exception as e:
        logger.error(f"Database error: {e}")
        return False

def record_comment(conn, post_url, author, post_text, comment):
    if not conn:
        return
    try:
        url_key = post_url or f"unknown_{PROFILE_CONFIG['profile_name']}_{datetime.now().strftime('%Y%m%d_%H%M%S')}"
        conn.execute("""
            INSERT OR IGNORE INTO ai_commented_posts (post_url, author, post_text, comment, profile_key)
            VALUES (?, ?, ?, ?, ?)
        """, (url_key, author, (post_text or "")[:500], comment, PROFILE_CONFIG["profile_name"]))
        conn.commit()
        logger.info(f"  💾 Saved to DB — key: {url_key[:80]}")
    except Exception as e:
        logger.error(f"Error recording comment: {e}")

# ==================== MAIN SCAN FUNCTION ====================
def scan_and_comment(driver, conn, search_url, already_done_this_run, target):
    """
    Scan one search URL and post comments until target is reached.
    already_done_this_run: set of post URLs commented in this execution (prevents dupes within a run).
    Returns number of NEW comments posted during this call.
    """
    logger.info(f"\n📱 Navigating to search URL...")
    driver.get(search_url)

    logger.info("⏳ Waiting for page to settle...")
    human_delay(8.0, 10.0)

    current_url = driver.current_url.lower()
    if any(x in current_url for x in ["login", "authwall", "signup", "checkpoint"]):
        logger.error("❌ Not logged in — please log into LinkedIn manually first")
        return 0

    logger.info("✓ Page loaded — starting scan...")
    log_page_diagnostic(driver)

    logger.info("⏳ Waiting for posts to load and scrolling to build a pool...")
    start_time     = time.time()
    posts_detected = False
    last_diag_time = 0
    consecutive_same_count = 0
    last_post_count = 0

    while time.time() - start_time < WAIT_FOR_POSTS_SECONDS:
        posts = js(driver, JS_FIND_POSTS)
        current_count = len(posts) if posts else 0
        
        if current_count > 2:
            posts_detected = True

        if current_count >= 15:
            break
            
        if current_count > 0 and current_count == last_post_count:
            consecutive_same_count += 1
            if consecutive_same_count >= 5:
                # Page seems to have stopped loading new posts
                break
        else:
            consecutive_same_count = 0
            
        last_post_count = current_count

        now = time.time()
        if now - last_diag_time > 10:
            diag = js(driver, JS_DIAGNOSTIC)
            logger.info(f"  [DOM DIAG] {diag} — Posts gathered: {current_count}")
            last_diag_time = now

        scroll_down(driver, px=800)
        human_delay(1.5, 2.5)

    posts = js(driver, JS_FIND_POSTS) or []
    if posts:
        logger.info(f"✓ Found {len(posts)} posts in DOM after scrolling")

    if not posts_detected:
        diag = js(driver, JS_DIAGNOSTIC)
        logger.warning(f"⚠️ No posts detected after {WAIT_FOR_POSTS_SECONDS}s. DOM state: {diag}")
        try:
            debug_path = os.path.join(os.path.dirname(os.path.abspath(__file__)), "debug_page.html")
            with open(debug_path, "w", encoding="utf-8") as f:
                f.write(driver.page_source)
            logger.warning(f"🔍 Page source saved to: {debug_path}")
        except Exception:
            pass
        return 0

    logger.info(f"\n🧪 Pre-collecting eligible post URLs from search page...")
    posts = js(driver, JS_FIND_POSTS) or []
    logger.info(f"  Found {len(posts)} posts — scanning for eligible URLs")

    # ── PASS 1: collect all candidates while still on the search page ──────────
    # We extract post_url / post_text / author NOW, before navigating anywhere.
    # This avoids stale DOM references when the driver leaves the search page.
    candidates = []
    for post in posts[:MAX_POSTS_TO_SCAN]:
        # Stop collecting exactly when we hit our target so we don't unnecessarily
        # click 'Copy link to post' on posts we don't intend to comment on this round.
        if len(candidates) >= target:
            break
        # Click the (...) menu and read "Copy link to post" — the only guaranteed
        # way to get the standalone /posts/ URL. Fall back to DOM scanning if needed.
        post_url = (get_post_permalink_via_menu(driver, post)
                    or js(driver, JS_FIND_PERMALINK, post)
                    or "")
        if not post_url or post_url in already_done_this_run:
            continue
        post_text = (js(driver, JS_FIND_TEXT, post) or "").strip()
        if already_commented(conn, post_url, post_text):
            logger.info(f"  ⏭️ Already commented — skipping: {post_url[:60]}")
            continue
        author = js(driver, JS_FIND_AUTHOR, post) or "Unknown"
        candidates.append((post_url, post_text, author))
        logger.info(f"  ✅ Queued: {post_url[:70]}...")

    logger.info(f"  📋 {len(candidates)} eligible post(s) queued")
    comments_this_call = 0

    # ── PASS 2: visit each post's OWN full page — one post, no clutter ─────────
    for idx, (post_url, post_text, author) in enumerate(candidates):
        if len(already_done_this_run) >= target:
            break

        logger.info(f"\n  ── Candidate #{idx + 1} ──")
        logger.info(f"  🔗 URL: {post_url}")
        logger.info(f"  📝 Snippet: {post_text[:120]}...")
        logger.info(f"  👤 Author: {author}")

        # Navigate directly to the post's own page using the clipboard URL
        # obtained by clicking "Copy link to post" in the (...) menu.
        # This is already the canonical standalone /posts/...-activity-... URL.
        logger.info(f"  🌐 Opening post page: {post_url}")
        try:
            driver.get(post_url)
            human_delay(5.0, 7.0)
        except Exception as e:
            logger.warning(f"  ⚠️  Navigation failed: {e} — skipping")
            continue

        # Safety check: confirm we're on a LinkedIn post page.
        # Accept /posts/, /feed/update/ (URN-based), or any -activity- URL.
        cur = driver.current_url
        is_post_page = (
            '-activity-' in cur
            or '/posts/' in cur
            or '/feed/update/' in cur
        )
        if not is_post_page:
            logger.warning(
                f"  ⚠️  Not on a recognisable post page (URL: {cur[:80]}) — skipping"
            )
            driver.get(search_url)
            human_delay(4.0, 6.0)
            continue

        logger.info(f"  📄 Now on: {driver.current_url}")

        # Extract clean full text (no body-text fallback).
        full_text = fetch_full_post_text(driver)
        text_for_ai = full_text if len(full_text) > 50 else post_text
        logger.info(f"  📝 AI will use text ({len(text_for_ai)} chars): {text_for_ai[:100]}...")

        # Generate intelligent comment from the full, clean post text.
        comment_text = generate_intelligent_comment(text_for_ai)
        logger.info(f"  💬 Will post: {comment_text}")

        # Find the post element on this full page (only one post exists here).
        full_page_post = None
        for sel in ['[data-urn*="activity"]', '[data-urn*="ugcPost"]',
                    'article', 'div[role="article"]', 'main']:
            try:
                els = driver.find_elements(By.CSS_SELECTOR, sel)
                if els:
                    full_page_post = els[0]
                    break
            except Exception:
                pass
        if not full_page_post:
            try:
                full_page_post = driver.find_element(By.TAG_NAME, "body")
            except Exception:
                pass

        # Open the comments section on this clean single-post page.
        logger.info("  🔓 Opening comments section...")
        if not open_comments(driver, full_page_post):
            logger.warning("  ⚠️  Could not open comments — trying next")
            driver.get(search_url)
            human_delay(4.0, 6.0)
            continue
        human_delay(2.0, 3.0)

        # Post the comment.
        success = post_linkedin_comment(driver, full_page_post, comment_text)

        if success:
            record_comment(conn, post_url, author, post_text, comment_text)
            already_done_this_run.add(post_url)
            comments_this_call += 1
            total_done = len(already_done_this_run)
            logger.info(f"\n  🎉 SUCCESS — Comment {total_done}/{target} posted!")
            try:
                winsound.Beep(800, 400)
                winsound.Beep(1200, 400)
                winsound.Beep(1600, 800)
            except Exception:
                pass

            if total_done < target:
                pause = random.uniform(BETWEEN_COMMENTS_MIN, BETWEEN_COMMENTS_MAX)
                logger.info(f"  ⏸️  Pausing {pause:.1f}s before next comment...")
                time.sleep(pause)
                logger.info(f"  🔙 Navigating back to search page...")
                driver.get(search_url)
                human_delay(5.0, 7.0)
        else:
            logger.warning("  ⚠️  Failed to post comment — trying next")
            driver.get(search_url)
            human_delay(4.0, 6.0)

    logger.info(f"\n  Finished this URL — {comments_this_call} comment(s) posted.")
    return comments_this_call

# ==================== ENTRY POINT ====================
if __name__ == "__main__":
    logger.info("=" * 60)
    logger.info("🤖 LinkedIn VC Comment Bot Starting...")
    logger.info("=" * 60)

    vc = get_todays_vc_profile()
    posts_feed_url = vc["activity_url"]

    logger.info(f"📅 Today is day {datetime.now().day}")
    logger.info(f"🎯 Target VC : {vc['name']}")
    logger.info(f"📋 Posts URL : {posts_feed_url}")
    logger.info(f"📱 Firefox Profile: {PROFILE_CONFIG['profile_name']}")
    logger.info("=" * 60)

    conn   = init_database()
    driver = setup_driver()

    if not driver:
        logger.error("❌ Could not start Firefox — exiting")
        conn.close()
        raise SystemExit(1)

    driver.set_window_size(1280, 900)

    logger.info("🔍 Checking login status...")
    driver.get("https://www.linkedin.com/feed/")
    human_delay(5.0, 7.0)

    cur = driver.current_url
    if any(x in cur.lower() for x in ["login", "authwall", "signup", "checkpoint"]):
        logger.warning("⚠️ Possible login issue — continuing anyway (session may still be valid)")
    else:
        logger.info(f"✓ Logged in to LinkedIn ({cur[:60]})")

    already_done_this_run = set()
    total_comments = 0

    try:
        # Navigate to the VC's recent-activity page and collect posts
        logger.info(f"\n📱 Navigating to {vc['name']}'s posts feed...")
        driver.get(posts_feed_url)
        human_delay(8.0, 10.0)

        current_url = driver.current_url.lower()
        if any(x in current_url for x in ["login", "authwall", "signup", "checkpoint"]):
            logger.error("❌ Not logged in — please log into LinkedIn manually first")
        else:
            # Scroll a bit to load more posts before picking
            logger.info("⏳ Scrolling to load more posts...")
            for _ in range(4):
                scroll_down(driver, px=800)
                human_delay(1.5, 2.5)

            posts = js(driver, JS_FIND_POSTS) or []
            logger.info(f"✓ Found {len(posts)} posts on {vc['name']}'s activity page")

            if not posts:
                logger.error("❌ No posts found. Profile may be private or posts not visible when logged in.")
            else:
                # Randomize which post we pick — skip the first 0-3 to avoid always picking the latest
                skip = random.randint(0, min(3, len(posts) - 1))
                # Pick from positions skip..skip+4 randomly to introduce variety
                pool_end = min(skip + 5, len(posts))
                pick_idx = random.randint(skip, pool_end - 1)
                logger.info(f"🎲 Randomly selected post index {pick_idx} (skipped first {skip})")

                # Get the URL of just that one post
                post = posts[pick_idx]
                post_url = (get_post_permalink_via_menu(driver, post)
                            or js(driver, JS_FIND_PERMALINK, post)
                            or "")
                post_text = (js(driver, JS_FIND_TEXT, post) or "").strip()
                author = js(driver, JS_FIND_AUTHOR, post) or vc["name"]

                if not post_url:
                    logger.error("❌ Could not extract post URL. Trying scan_and_comment fallback on feed...")
                    posted = scan_and_comment(driver, conn, posts_feed_url, already_done_this_run, target=1)
                    total_comments += posted
                elif already_commented(conn, post_url, post_text):
                    logger.warning(f"⚠️ Already commented on this post ({post_url[:60]}). Trying next post...")
                    # Fall back to the scan function which will skip already-commented posts
                    posted = scan_and_comment(driver, conn, posts_feed_url, already_done_this_run, target=1)
                    total_comments += posted
                else:
                    logger.info(f"🔗 Selected post: {post_url}")
                    logger.info(f"📝 Snippet: {post_text[:100]}...")

                    # Navigate directly to post page
                    driver.get(post_url)
                    human_delay(5.0, 7.0)

                    full_text = fetch_full_post_text(driver)
                    text_for_ai = full_text if len(full_text) > 50 else post_text
                    comment_text = generate_intelligent_comment(text_for_ai)
                    logger.info(f"💬 Will post: {comment_text}")

                    full_page_post = None
                    for sel in ['[data-urn*="activity"]', '[data-urn*="ugcPost"]', 'article', 'div[role="article"]', 'main']:
                        try:
                            els = driver.find_elements(By.CSS_SELECTOR, sel)
                            if els:
                                full_page_post = els[0]
                                break
                        except Exception:
                            pass
                    if not full_page_post:
                        full_page_post = driver.find_element(By.TAG_NAME, "body")

                    if open_comments(driver, full_page_post):
                        human_delay(2.0, 3.0)
                        success = post_linkedin_comment(driver, full_page_post, comment_text)
                        if success:
                            record_comment(conn, post_url, author, post_text, comment_text)
                            already_done_this_run.add(post_url)
                            total_comments += 1
                            logger.info(f"\n🎉 SUCCESS — Comment posted on {vc['name']}'s post!")
                            try:
                                winsound.Beep(800, 400)
                                winsound.Beep(1200, 400)
                                winsound.Beep(1600, 800)
                            except Exception:
                                pass
                        else:
                            logger.warning("⚠️ Comment posting failed.")
                    else:
                        logger.warning("⚠️ Could not open comments section.")

        if total_comments >= MAX_COMMENTS_PER_RUN:
            logger.info(f"\n✨ Bot completed — {total_comments} comment(s) posted!")
            logger.info("⏳ Waiting 10 seconds for visual verification...")
            time.sleep(10)
        else:
            logger.info(f"\n  ℹ️  {total_comments} comment(s) posted (target was {MAX_COMMENTS_PER_RUN}).")
            input("\n  Press Enter to close the browser...")

    except Exception as e:
        import traceback
        logger.error(f"\n  ✗ Unexpected error: {e}")
        traceback.print_exc()
        input("\n  Press Enter to close the browser...")
    finally:
        logger.info("🔒 Closing browser...")
        driver.quit()
        conn.close()
        logger.info("👋 Goodbye!")


