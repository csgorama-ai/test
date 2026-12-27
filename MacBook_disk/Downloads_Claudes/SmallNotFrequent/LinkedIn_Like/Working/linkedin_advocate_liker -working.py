#!/usr/bin/env python3
"""
LinkedIn Advocate Liker Bot
Searches for posts related to 'advocate' and likes up to 3 posts per run.
Behaves like a human — avoids liking posts already liked in previous runs.
Creates a separate timestamped log file for each execution.
"""

import os
import time
import random
import logging
import sqlite3
import shutil
import tempfile
import winsound
from datetime import datetime
from selenium import webdriver
from selenium.webdriver.firefox.options import Options
from selenium.webdriver.common.by import By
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

# 🔁 10 Variations of Search URL
LINKEDIN_FEED_URLS = [
    "https://www.linkedin.com/search/results/content/?keywords=advocate&origin=SWITCH_SEARCH_VERTICAL&sortBy=date_posted",
    "https://www.linkedin.com/search/results/content/?keywords=advocate&origin=SWITCH_SEARCH_VERTICAL&sortBy=relevance",
    "https://www.linkedin.com/search/results/content/?keywords=advocate&origin=SWITCH_SEARCH_VERTICAL&datePosted=past-24h",
    "https://www.linkedin.com/search/results/content/?keywords=advocate&origin=SWITCH_SEARCH_VERTICAL&datePosted=past-week",
    "https://www.linkedin.com/search/results/content/?keywords=advocate&origin=SWITCH_SEARCH_VERTICAL&datePosted=past-month",
    "https://www.linkedin.com/search/results/content/?keywords=advocate&origin=SWITCH_SEARCH_VERTICAL&contentType=posts",
    "https://www.linkedin.com/search/results/content/?keywords=advocate%20lawyer&origin=SWITCH_SEARCH_VERTICAL",
    "https://www.linkedin.com/search/results/content/?keywords=legal%20advice&origin=SWITCH_SEARCH_VERTICAL",
    "https://www.linkedin.com/search/results/content/?keywords=corporate%20lawyer&origin=SWITCH_SEARCH_VERTICAL&sortBy=date_posted",
    "https://www.linkedin.com/search/results/content/?keywords=litigation%20advocate&origin=SWITCH_SEARCH_VERTICAL&datePosted=past-24h"
]

MAX_POSTS_TO_SCAN      = 200   # How many posts to scan before giving up
MAX_LIKES_PER_RUN      = 20    # Target likes per execution
MAX_SCROLL_ROUNDS      = 40    # Max scroll attempts to load more posts
WAIT_FOR_POSTS_SECONDS = 45    # Seconds to wait for page to show posts
SCROLL_PX              = 1200  # Pixels to scroll per scroll step

# Human-like timing ranges (seconds)
HUMAN_DELAY_MIN = 2.0
HUMAN_DELAY_MAX = 4.0

# Extra wait between likes to mimic natural reading behaviour
BETWEEN_LIKES_MIN = 6.0
BETWEEN_LIKES_MAX = 14.0

# ==================== JAVASCRIPT FUNCTIONS ====================

# Search-results pages on LinkedIn use different DOM structures than the home feed.
# This JS tries all known selectors for textual content of a post element.
JS_FIND_TEXT = """
    const element = arguments[0];
    const textSelectors = [
        'span[dir="ltr"]',
        '.break-words',
        '.feed-shared-text__text-view',
        '[class*="commentary"]',
        '[class*="update-components-text"]',
        '[class*="search-result__snippet"]',
        '[class*="occludable-update"]',
        '.search-result__text',
        '.search-result__value',
        '[class*="entity-result__content"]'
    ];
    for (const sel of textSelectors) {
        const found = element.querySelectorAll(sel);
        if (found.length > 0) {
            const text = Array.from(found).map(el => el.innerText || el.textContent).join(' ').trim();
            if (text.length > 10) return text;
        }
    }
    return (element.innerText || element.textContent || '').slice(0, 500).trim();
"""

# Try multiple link patterns used across feed and search results.
JS_FIND_PERMALINK = """
    const element = arguments[0];

    // 1. Direct data-urn on the element or its parents
    let el = element;
    for (let i = 0; i < 8; i++) {
        const urn = el.getAttribute && el.getAttribute('data-urn');
        if (urn && (urn.includes('activity') || urn.includes('ugcPost'))) {
            return 'https://www.linkedin.com/feed/update/' + urn;
        }
        const chameleon = el.getAttribute && el.getAttribute('data-chameleon-result-urn');
        if (chameleon && (chameleon.includes('activity') || chameleon.includes('ugcPost'))) {
            return 'https://www.linkedin.com/feed/update/' + chameleon;
        }
        const searchUrn = el.getAttribute && el.getAttribute('data-search-result-urn');
        if (searchUrn && (searchUrn.includes('activity') || searchUrn.includes('ugcPost'))) {
             return 'https://www.linkedin.com/feed/update/' + searchUrn;
        }
        el = el.parentElement;
        if (!el) break;
    }

    // Look for URN inside the post container (search results sometimes wrap the main urn inside)
    const embeddedElems = element.querySelectorAll('[data-urn], [data-chameleon-result-urn], [data-search-result-urn]');
    for (const em of embeddedElems) {
        const urn = em.getAttribute('data-urn') || em.getAttribute('data-chameleon-result-urn') || em.getAttribute('data-search-result-urn');
        if (urn && (urn.includes('activity') || urn.includes('ugcPost'))) {
            return 'https://www.linkedin.com/feed/update/' + urn;
        }
    }

    // 2. Look for <a> href patterns inside the post
    const allLinks = element.querySelectorAll('a');
    for (const link of allLinks) {
        const h = link.getAttribute('href') || '';
        // Extract URN directly from URL if present
        const match = h.match(/urn:li:(activity|ugcPost):\\d+/);
        if (match) {
            return 'https://www.linkedin.com/feed/update/' + match[0];
        }
    }

    // 3. Fallback to standard post paths
    for (const link of allLinks) {
        const h = link.getAttribute('href') || '';
        if (
            h.includes('/feed/update/') ||
            h.includes('/activity/') ||
            h.includes('/posts/')
        ) {
            let cleanUrl = h.startsWith('http') ? h : 'https://www.linkedin.com' + h;
            return cleanUrl.split('?')[0]; // Remove tracking params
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

# Comprehensive post-container finder for both feed AND search-results pages.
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

    // Fallback: list items or divs in main that are large enough to be posts
    const mainLi = Array.from(document.querySelectorAll('main li'));
    if (mainLi.length > 2) return mainLi;

    const fallback = Array.from(document.querySelectorAll('ul > li, main > div > div'));
    return fallback.filter(el =>
        el.innerText && el.innerText.trim().length > 100 && el.offsetHeight > 80
    );
"""

JS_DIAGNOSTIC = """
    const selectors = [
        'li.reusable-search__result-container',
        '[data-chameleon-result-urn]',
        '[data-urn*="activity"]',
        '[data-urn*="ugcPost"]',
        'div.feed-shared-update-v2',
        'article',
        'div[role="article"]',
        'div[role="listitem"]',
        '[class*="occludable-update"]',
        '[class*="feed-shared-update-v2"]',
        'ul > li',
        'main li'
    ];
    const result = {};
    for (const sel of selectors) result[sel] = document.querySelectorAll(sel).length;
    result['total_li']        = document.querySelectorAll('li').length;
    result['total_article']   = document.querySelectorAll('article').length;
    result['data_urn_count']  = document.querySelectorAll('[data-urn]').length;
    result['chameleon_count'] = document.querySelectorAll('[data-chameleon-result-urn]').length;
    return JSON.stringify(result);
"""

# Dump all visible buttons with their aria-label, text, class, and icon info.
# This is used when no Like button is found, for debugging.
JS_DUMP_BUTTONS = """
    const btns = document.querySelectorAll('button, [role="button"]');
    const out = [];
    for (const b of btns) {
        if (!b.offsetParent) continue; // skip hidden
        const svgs = b.querySelectorAll('svg');
        const iconNames = Array.from(svgs)
            .map(s => s.getAttribute('data-test-icon') || s.getAttribute('aria-label') || '')
            .filter(Boolean);
        out.push({
            label:    b.getAttribute('aria-label') || '',
            text:     (b.innerText || '').trim().slice(0, 40),
            cls:      (b.className || '').slice(0, 80),
            pressed:  b.getAttribute('aria-pressed') || '',
            icons:    iconNames.join(',')
        });
    }
    return JSON.stringify(out.slice(0, 80));
"""

# ==================== LOGGING SETUP ====================
def setup_logging():
    """
    Creates a NEW log file for each execution using a timestamp.
    Logs are NOT appended across runs — each run gets its own file.
    """
    script_dir = os.path.dirname(os.path.abspath(__file__))
    logs_dir   = os.path.join(script_dir, "like_logs")
    os.makedirs(logs_dir, exist_ok=True)

    timestamp    = datetime.now().strftime("%Y-%m-%d_%H-%M-%S")
    log_filename = f"like_run_{timestamp}.log"
    log_path     = os.path.join(logs_dir, log_filename)

    fmt = logging.Formatter(
        '%(asctime)s - %(levelname)s - %(message)s',
        datefmt='%Y-%m-%d %H:%M:%S'
    )

    root = logging.getLogger()
    root.setLevel(logging.INFO)

    # Console handler
    ch = logging.StreamHandler()
    ch.setFormatter(fmt)
    root.addHandler(ch)

    # Per-run file handler (mode='w' = fresh file, never appended)
    fh = logging.FileHandler(log_path, mode='w', encoding='utf-8')
    fh.setFormatter(fmt)
    root.addHandler(fh)

    logger = logging.getLogger(__name__)
    logger.info(f"📄 Log file for this run: {log_path}")
    return logger, log_path


logger, RUN_LOG_PATH = setup_logging()


# ==================== DRIVER SETUP ====================
def setup_driver():
    try:
        profile_src = PROFILE_CONFIG["profile_path"]
        if not os.path.exists(profile_src):
            logger.error(f"❌ Firefox profile not found at: {profile_src}")
            return None

        logger.info("📁 Copying Firefox profile to temp dir to avoid lock issues...")
        tmp_profile = tempfile.mkdtemp(prefix="ff_linkedin_liker_")

        def ignore_locks(dir, files):
            return [f for f in files if f in ("parent.lock", "lock")]

        shutil.copytree(profile_src, tmp_profile, dirs_exist_ok=True, ignore=ignore_locks)
        logger.info(f"📍 Temp profile: {tmp_profile}")

        options = Options()
        options.profile = tmp_profile
        options.set_preference("dom.webdriver.enabled", False)
        options.set_preference("useAutomationExtension", False)
        options.set_preference("marionette", True)
        options.set_preference(
            "general.useragent.override",
            "Mozilla/5.0 (Windows NT 10.0; Win64; x64; rv:132.0) Gecko/20100101 Firefox/132.0"
        )
        options.set_preference("browser.sessionstore.resume_from_crash", False)
        options.set_preference("browser.sessionhistory.max_entries", 10)

        driver = webdriver.Firefox(
            service=Service(GeckoDriverManager().install()),
            options=options
        )
        driver.set_page_load_timeout(60)
        driver.execute_script(
            "Object.defineProperty(navigator, 'webdriver', {get: () => undefined})"
        )

        logger.info("✓ Firefox driver initialized with stealth settings")
        return driver

    except Exception as e:
        logger.error(f"❌ Failed to initialize Firefox driver: {e}")
        return None


# ==================== HELPERS ====================
def js(driver, script, *args):
    try:
        return driver.execute_script(script, *args)
    except Exception as e:
        logger.debug(f"JavaScript execution failed: {e}")
        return None


def human_delay(min_seconds=HUMAN_DELAY_MIN, max_seconds=HUMAN_DELAY_MAX):
    """Pause for a random duration to mimic human reading speed."""
    time.sleep(random.uniform(min_seconds, max_seconds))


def scroll_down(driver, px=SCROLL_PX):
    driver.execute_script(f"window.scrollBy(0, {px});")
    human_delay(0.5, 1.2)


def log_page_diagnostic(driver):
    logger.info(f"Current URL : {driver.current_url}")
    logger.info(f"Page title  : {driver.title}")
    if "login" in driver.current_url.lower():
        logger.warning("⚠️ Login page detected — please log in manually first")


def save_debug_html(driver, filename="debug_liker_page.html"):
    """Save page source for offline DOM inspection."""
    try:
        path = os.path.join(os.path.dirname(os.path.abspath(__file__)), filename)
        with open(path, "w", encoding="utf-8") as f:
            f.write(driver.page_source)
        logger.info(f"  🔍 Debug HTML saved: {path}")
    except Exception:
        pass


# ==================== DATABASE ====================
def init_database():
    """
    SQLite database that persists which posts have already been liked.
    Lives in the same folder as the script (linkedin_likes.db).
    """
    db_path = os.path.join(os.path.dirname(os.path.abspath(__file__)), "linkedin_likes.db")
    conn    = sqlite3.connect(db_path)

    conn.execute("""
        CREATE TABLE IF NOT EXISTS liked_posts (
            id          INTEGER PRIMARY KEY AUTOINCREMENT,
            post_url    TEXT UNIQUE,
            author      TEXT,
            post_text   TEXT,
            profile_key TEXT,
            liked_at    TIMESTAMP DEFAULT CURRENT_TIMESTAMP
        )
    """)
    conn.commit()

    # Migration: add columns missing from older schema versions
    existing_cols = {row[1] for row in conn.execute("PRAGMA table_info(liked_posts)")}
    needed_cols = {
        "author":       "TEXT",
        "post_text":    "TEXT",
        "profile_key":  "TEXT",
        "liked_at":     "TIMESTAMP DEFAULT CURRENT_TIMESTAMP",
    }
    for col, col_type in needed_cols.items():
        if col not in existing_cols:
            conn.execute(f"ALTER TABLE liked_posts ADD COLUMN {col} {col_type}")
            logger.info(f"  🔧 DB migration: added missing column '{col}'")
    conn.commit()

    logger.info("✓ Database initialized: linkedin_likes.db")
    return conn


def already_liked(conn, post_url):
    """Return True if this post URL exists in the liked_posts table."""
    if not conn or not post_url:
        return False
    try:
        return conn.execute(
            "SELECT id FROM liked_posts WHERE post_url = ?", (post_url,)
        ).fetchone() is not None
    except Exception as e:
        logger.error(f"Database error: {e}")
        return False


def record_like(conn, post_url, author, post_text):
    """Persist the like to the database so we never double-like."""
    if not conn:
        return
    try:
        url_key = (
            post_url or
            f"unknown_{PROFILE_CONFIG['profile_name']}_{datetime.now().strftime('%Y%m%d_%H%M%S')}"
        )
        conn.execute("""
            INSERT OR IGNORE INTO liked_posts (post_url, author, post_text, profile_key)
            VALUES (?, ?, ?, ?)
        """, (url_key, author, (post_text or "")[:500], PROFILE_CONFIG["profile_name"]))
        conn.commit()
        logger.info(f"  💾 Saved to DB — key: {url_key[:80]}")
    except Exception as e:
        logger.error(f"Error recording like: {e}")


# ==================== LIKE BUTTON LOGIC ====================

# ──────────────────────────────────────────────────────────
# WHAT WE KNOW ABOUT LINKEDIN'S LIKE BUTTON
# ──────────────────────────────────────────────────────────
# LinkedIn renders a "social action bar" for each post.
# The Like button has several flavours depending on the page:
#
#   aria-label variants seen in the wild:
#     "Like"                      (clean label, home feed)
#     "Like post"                 (search results)
#     "React Like"                (some versions)
#     "Like {author}'s post"      (personalised labels)
#     "Unlike"  /  "Unlike post"  → already liked
#
#   SVG icon:  data-test-icon="like-filled-small"
#              data-test-icon="like-small"
#              data-test-icon="thumbs-up-outline-*"
#
# The button text visible on screen: "Like"
#
# Strategy: scan ALL visible buttons on the whole page
# (not just inside the post element — LinkedIn's action bar
#  is often rendered outside the post container in the DOM).
# ──────────────────────────────────────────────────────────

def _is_like_button(btn):
    """
    Returns ('like', btn) if this button is an un-liked Like button,
    ('already_liked', btn) if it is already in the liked/Unlike state,
    or (None, None) if it has nothing to do with Likes.
    """
    label = (btn.get_attribute("aria-label") or "").strip()
    label_lower = label.lower()
    text  = (btn.text or "").strip().lower()

    # ── Already-liked state ──
    if "unlike" in label_lower:
        return "already_liked", btn

    if "reaction button state:" in label_lower and "no reaction" not in label_lower:
        return "already_liked", btn

    # Check aria-pressed
    pressed = btn.get_attribute("aria-pressed") or ""
    if pressed == "true" and "like" in label_lower:
        return "already_liked", btn

    # ── Like button (not yet liked) ──
    # 1. aria-label exactly or starts with "like" (case-insensitive)
    if label_lower in ("like", "like post") or label_lower.startswith("like "):
        return "like", btn

    if "reaction button state: no reaction" in label_lower:
        return "like", btn

    # 2. Button visible text is "Like" (may be inside a span)
    if text == "like":
        return "like", btn

    # 3. SVG icon check — LinkedIn's thumbs-up icon
    try:
        svgs = btn.find_elements(By.CSS_SELECTOR, "svg")
        for svg in svgs:
            icon = (svg.get_attribute("data-test-icon") or "").lower()
            if "like" in icon or "thumb" in icon:
                # Make sure it's not in the 'liked' state via class
                btn_cls = (btn.get_attribute("class") or "").lower()
                if "active" not in btn_cls and "react" not in btn_cls:
                    return "like", btn
                # If the class suggests active/reacted, treat as already liked
                return "already_liked", btn
    except Exception:
        pass

    return None, None


def click_like_button(driver, post):
    """
    Find and click the Like button for the given post.

    Mirrors the same page-wide scanning that the comment bot uses:
    - Scroll post into view first (action bar will render)
    - Scan ALL visible buttons on the full page
    - Log every Like-related candidate for debugging
    - Try ActionChains → native click → JS click

    Returns:
        True           – Like button clicked successfully
        "already_liked" – button was already in clicked/reacted state
        False          – no Like button found or click failed
    """
    try:
        # Step 1: Scroll post to centre of viewport so action bar renders
        driver.execute_script(
            "arguments[0].scrollIntoView({block: 'center'});", post
        )
        human_delay(1.5, 2.5)

        # Step 2: Collect ALL visible buttons from the ENTIRE page
        all_buttons = driver.find_elements(By.CSS_SELECTOR, "button, [role='button']")
        logger.info(f"  🔍 Scanning {len(all_buttons)} page-level buttons for Like action...")

        like_candidates = []

        for btn in all_buttons:
            if not btn.is_displayed():
                continue

            state, matched_btn = _is_like_button(btn)
            if state:
                label = (btn.get_attribute("aria-label") or "").strip()
                text  = (btn.text or "").strip()
                like_candidates.append((btn, state, label, text))
                if state == "like":
                    logger.info(f"  👍 CANDIDATE: label='{label}' text='{text}'")
                else:
                    logger.info(f"  ↩️  ALREADY LIKED CANDIDATE: label='{label}'")

        # ── Case: no Like button found at all — dump debug info ──
        if not like_candidates:
            logger.warning("  ⚠️ No Like button found on this post")

            # Dump all button labels visible to help diagnose
            import json
            raw = js(driver, JS_DUMP_BUTTONS) or "[]"
            try:
                btns_info = json.loads(raw)
                logger.info(f"  [BTN DUMP] Total visible buttons: {len(btns_info)}")
                for b in btns_info[:30]:
                    logger.info(
                        f"    label='{b.get('label','')}' | "
                        f"text='{b.get('text','')}' | "
                        f"icons='{b.get('icons','')}' | "
                        f"pressed='{b.get('pressed','')}'"
                    )
            except Exception:
                logger.info(f"  [BTN RAW] {raw[:1000]}")

            save_debug_html(driver, "debug_liker_page.html")
            return False

        # ── Click the best Like candidate ──
        # Prefer buttons spatially closest to the post element
        post_rect = driver.execute_script(
            "const r = arguments[0].getBoundingClientRect(); "
            "return {top: r.top, bottom: r.bottom, left: r.left, right: r.right};",
            post
        ) or {}
        post_mid_y = (post_rect.get("top", 0) + post_rect.get("bottom", 9999)) / 2

        def distance_from_post(item):
            btn, state, label, text = item
            try:
                rect = driver.execute_script(
                    "const r = arguments[0].getBoundingClientRect(); "
                    "return {top: r.top, bottom: r.bottom};",
                    btn
                ) or {}
                btn_mid_y = (rect.get("top", 0) + rect.get("bottom", 0)) / 2
                return abs(btn_mid_y - post_mid_y)
            except Exception:
                return 9999

        like_candidates.sort(key=distance_from_post)
        target_btn, target_state, target_label, target_text = like_candidates[0]

        if target_state == "already_liked":
            logger.info("  ↩️  Closest reaction button indicates post is already liked.")
            return "already_liked"

        logger.info(
            f"  🎯 Clicking: label='{target_label}' text='{target_text}'"
        )

        driver.execute_script(
            "arguments[0].scrollIntoView({block: 'center'});", target_btn
        )
        human_delay(0.6, 1.2)

        # Try clicking strategies in order
        try:
            ActionChains(driver).move_to_element(target_btn).pause(
                random.uniform(0.3, 0.9)
            ).click().perform()
            logger.info("  ✅ Clicked Like button (ActionChains)")
            return True
        except Exception as e1:
            logger.debug(f"  ActionChains failed: {e1}")

        try:
            target_btn.click()
            logger.info("  ✅ Clicked Like button (native)")
            return True
        except Exception as e2:
            logger.debug(f"  Native click failed: {e2}")

        try:
            driver.execute_script("arguments[0].click();", target_btn)
            logger.info("  ✅ Clicked Like button (JS)")
            return True
        except Exception as e3:
            logger.debug(f"  JS click failed: {e3}")
            logger.warning("  ⚠️ All click strategies failed on Like button")
            return False

    except Exception as e:
        logger.error(f"Error in click_like_button: {e}")
        return False


# ==================== MAIN SCAN FUNCTION ====================
def scan_and_like(driver, conn, search_url):
    """
    Navigate to the advocate search URL, scan posts, and like up to MAX_LIKES_PER_RUN.
    Skips posts that were liked in a previous run (DB) or are already liked on the page.
    """
    logger.info(f"\n📱 Navigating to advocate search URL...")
    driver.get(search_url)

    logger.info("⏳ Waiting for page to settle...")
    human_delay(8.0, 11.0)

    current_url = driver.current_url.lower()
    if any(x in current_url for x in ["login", "authwall", "signup", "checkpoint"]):
        logger.error("❌ Not logged in — please log into LinkedIn manually first")
        return 0, []

    logger.info("✓ Page loaded — starting scan...")
    log_page_diagnostic(driver)

    # ── Wait for posts to appear ──
    logger.info("⏳ Waiting for posts to load...")
    start_time     = time.time()
    posts_detected = False
    last_diag_time = 0

    while time.time() - start_time < WAIT_FOR_POSTS_SECONDS:
        posts = js(driver, JS_FIND_POSTS)
        if posts and len(posts) > 2:
            logger.info(f"✓ Found {len(posts)} post containers")
            posts_detected = True
            break

        now = time.time()
        if now - last_diag_time > 10:
            diag = js(driver, JS_DIAGNOSTIC)
            logger.info(f"  [DOM DIAG] {diag}")
            last_diag_time = now

        human_delay(2.0, 3.0)
        scroll_down(driver, px=500)

    if not posts_detected:
        diag = js(driver, JS_DIAGNOSTIC)
        logger.warning(f"⚠️ No posts detected after {WAIT_FOR_POSTS_SECONDS}s. DOM: {diag}")
        save_debug_html(driver, "debug_liker_page.html")
        return 0, []

    # ── Scan and like posts ──
    likes_done    = 0
    posts_scanned = 0
    scroll_rounds = 0
    liked_urls    = []

    logger.info(f"\n👍 Starting to like advocate posts (target: {MAX_LIKES_PER_RUN} likes)...")

    while likes_done < MAX_LIKES_PER_RUN and scroll_rounds < MAX_SCROLL_ROUNDS:
        posts = js(driver, JS_FIND_POSTS) or []
        logger.info(f"\n  Total posts visible: {len(posts)} | Scanned so far: {posts_scanned}")

        new_posts = posts[posts_scanned:]
        if not new_posts:
            logger.info("  ⬇️  No new posts visible — scrolling to load more...")
            scroll_down(driver, px=SCROLL_PX)
            scroll_rounds += 1
            human_delay(2.5, 4.0)
            continue

        for post in new_posts:
            posts_scanned += 1
            if likes_done >= MAX_LIKES_PER_RUN:
                break

            logger.info(f"\n  ── Post #{posts_scanned} ──")

            # Get post URL
            post_url = js(driver, JS_FIND_PERMALINK, post) or ""
            logger.info(f"  🔗 URL: {post_url or 'Not found'}")

            # DB check: skip if liked in a previous run
            if post_url and already_liked(conn, post_url):
                logger.info("  ⏭️  Already liked in a previous run (DB) — skipping")
                continue

            # Get author and text for logging
            post_text = js(driver, JS_FIND_TEXT, post) or ""
            author    = js(driver, JS_FIND_AUTHOR, post) or "Unknown"
            logger.info(f"  👤 Author   : {author}")
            logger.info(f"  📝 Text     : {post_text[:120]}...")

            # Simulate natural reading pause before liking
            read_time = random.uniform(2.5, 5.5)
            logger.info(f"  📖 Reading post for {read_time:.1f}s...")
            time.sleep(read_time)

            # Click the Like button
            result = click_like_button(driver, post)

            if result == "already_liked":
                logger.info("  ⏭️  Post already liked (button state) — recording and skipping")
                if post_url:
                    record_like(conn, post_url, author, post_text)
                continue

            if result is True:
                url_to_save = post_url or driver.current_url
                record_like(conn, url_to_save, author, post_text)
                likes_done += 1
                liked_urls.append(url_to_save)
                logger.info(f"\n  🎉 LIKED! ({likes_done}/{MAX_LIKES_PER_RUN}) — {url_to_save}")
                try:
                    winsound.Beep(800, 400)
                    winsound.Beep(1200, 400)
                    winsound.Beep(1600, 800)
                except Exception:
                    pass

                if likes_done < MAX_LIKES_PER_RUN:
                    between_wait = random.uniform(BETWEEN_LIKES_MIN, BETWEEN_LIKES_MAX)
                    logger.info(f"  ⏸️  Pausing {between_wait:.1f}s before next like...")
                    time.sleep(between_wait)
                    scroll_down(driver, px=random.randint(300, 600))
            else:
                logger.warning("  ⚠️  Could not like this post — trying next")

        if likes_done < MAX_LIKES_PER_RUN:
            logger.info(
                f"\n  ⬇️  Scrolling to reveal more posts "
                f"(round {scroll_rounds + 1}/{MAX_SCROLL_ROUNDS})..."
            )
            scroll_down(driver, px=SCROLL_PX)
            scroll_rounds += 1
            human_delay(3.0, 5.0)

    return likes_done, liked_urls


# ==================== LOG SUMMARY WRITER ====================
def write_run_summary(log_path, likes_count, liked_urls):
    """
    Append a human-readable summary section to the per-run log file,
    listing every post URL that was liked in this execution.
    """
    try:
        with open(log_path, "a", encoding="utf-8") as f:
            f.write("\n" + "=" * 60 + "\n")
            f.write(f"RUN SUMMARY — {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}\n")
            f.write("=" * 60 + "\n")
            f.write(f"Total likes done this run: {likes_count}\n\n")
            if liked_urls:
                f.write("Posts liked:\n")
                for i, url in enumerate(liked_urls, 1):
                    f.write(f"  {i}. {url}\n")
            else:
                f.write("No posts were liked this run.\n")
            f.write("=" * 60 + "\n")
        logger.info(f"📋 Run summary written to: {log_path}")
    except Exception as e:
        logger.error(f"Could not write run summary: {e}")


# ==================== ENTRY POINT ====================
if __name__ == "__main__":
    current_search_url = random.choice(LINKEDIN_FEED_URLS)

    logger.info("=" * 60)
    logger.info("👍 LinkedIn Advocate Liker Bot Starting...")
    logger.info("=" * 60)
    logger.info(f"📱 Using Profile  : {PROFILE_CONFIG['profile_name']}")
    logger.info(f"📧 Email          : {PROFILE_CONFIG['gmail_email']}")
    logger.info(f"📍 Profile Path   : {PROFILE_CONFIG['profile_path']}")
    logger.info(f"🔗 Search URL     : {current_search_url}")
    logger.info(f"🎯 Likes per run  : {MAX_LIKES_PER_RUN}")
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

    if "feed" in driver.current_url:
        logger.info("✓ Successfully logged in to LinkedIn")
    else:
        logger.warning("⚠️ May not be logged in — continuing anyway")

    likes_count = 0
    liked_urls  = []

    try:
        result = scan_and_like(driver, conn, current_search_url)
        if isinstance(result, tuple):
            likes_count, liked_urls = result
        else:
            likes_count = result or 0

        if likes_count > 0:
            logger.info(f"\n✨ Bot completed — {likes_count} post(s) liked this run!")
            logger.info("⏳ Waiting 10 seconds for visual verification before closing...")
            time.sleep(10)
        else:
            logger.info("\n  ℹ️  No new posts liked this run.")
            input("\n  Press Enter to close the browser...")

    except Exception as e:
        import traceback
        logger.error(f"\n  ✗ Unexpected error: {e}")
        traceback.print_exc()
        input("\n  Press Enter to close the browser...")

    finally:
        write_run_summary(RUN_LOG_PATH, likes_count, liked_urls)
        logger.info("🔒 Closing browser...")
        driver.quit()
        conn.close()
        logger.info("👋 Goodbye!")
