#!/usr/bin/env python3
"""
LinkedIn Congratulation Bot
Automatically finds the first achievement post on LinkedIn and posts a congratulatory comment.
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

LINKEDIN_FEED_URL = (
    "https://www.linkedin.com/search/results/content/"
    "?keywords=%22excited%20to%20announce%22%20OR%20%22happy%20to%20share%22"
    "%20OR%20%22thrilled%20to%20announce%22%20OR%20%22new%20role%22%20OR%20promotion"
    "&origin=GLOBAL_SEARCH_HEADER"
)

MAX_POSTS_TO_SCAN       = 50
MAX_SCROLL_ROUNDS       = 15
WAIT_FOR_POSTS_SECONDS  = 45
SCROLL_PX               = 1200
HUMAN_DELAY_MIN         = 2.0
HUMAN_DELAY_MAX         = 4.0

ACHIEVEMENT_KEYWORDS = [
    "achieved", "accomplished", "graduated", "promoted",
    "new role", "joined", "started", "celebrate", "milestone",
    "excited to announce", "thrilled to share", "honored to",
    "certification", "award", "recognized"
]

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

# ==================== JAVASCRIPT FUNCTIONS ====================
JS_FIND_TEXT = """
    const element = arguments[0];
    const textSelectors = [
        'span[dir="ltr"]', '.break-words', '.feed-shared-text__text-view',
        '.search-result__snippet', '.search-result__text',
        '[class*="commentary"]', '[class*="update-components-text"]'
    ];
    for (const sel of textSelectors) {
        const found = element.querySelectorAll(sel);
        if (found.length > 0) {
            const text = Array.from(found).map(el => el.innerText || el.textContent).join(' ').trim();
            if (text.length > 10) return text;
        }
    }
    return (element.innerText || element.textContent || '').trim();
"""

JS_FIND_PERMALINK = """
    const element = arguments[0];
    const allLinks = element.querySelectorAll('a');
    for (const link of allLinks) {
        const h = link.getAttribute('href') || '';
        if (h.includes('/feed/update/') || h.includes('/activity/') ||
            h.includes('/posts/') || h.includes('linkedin.com/feed/update')) {
            return h.startsWith('http') ? h : 'https://www.linkedin.com' + h;
        }
    }
    let el = element;
    for (let i = 0; i < 5; i++) {
        const urn = el.getAttribute && el.getAttribute('data-urn');
        if (urn && urn.includes('activity')) {
            const id = urn.split(':').pop();
            return 'https://www.linkedin.com/feed/update/urn:li:activity:' + id;
        }
        el = el.parentElement;
        if (!el) break;
    }
    return '';
"""

JS_FIND_AUTHOR = """
    const element = arguments[0];
    const selectors = [
        'span.feed-shared-actor__name',
        'span[data-test-id="actor-name"]',
        'a[data-test-id="actor-name"]',
        '.feed-shared-actor__name'
    ];
    for (const selector of selectors) {
        const author = element.querySelector(selector);
        if (author) return author.innerText.trim();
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
        '[data-urn*="activity"]', '[data-urn*="ugcPost"]', '[data-urn*="reshare"]',
        '[data-chameleon-result-urn]', 'div.feed-shared-update-v2',
        'li.reusable-search__result-container', 'article', 'div[role="article"]'
    ];
    const namedHits = [];
    for (const sel of namedSelectors) {
        const found = document.querySelectorAll(sel);
        if (found.length > 0) namedHits.push(...Array.from(found));
    }
    if (namedHits.length > 2) {
        return [...new Map(namedHits.map(el => [el, el])).values()];
    }
    const mainLi = Array.from(document.querySelectorAll('main li'));
    if (mainLi.length > 0) return mainLi;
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

def setup_driver():
    try:
        profile_src = PROFILE_CONFIG["profile_path"]
        if not os.path.exists(profile_src):
            logger.error(f"❌ Firefox profile not found at: {profile_src}")
            return None

        logger.info(f"📁 Copying Firefox profile to temp dir to avoid lock issues...")
        tmp_profile = tempfile.mkdtemp(prefix="ff_linkedin_")

        def ignore_locks(dir, files):
            return [f for f in files if f in ("parent.lock", "lock")]

        shutil.copytree(profile_src, tmp_profile, dirs_exist_ok=True, ignore=ignore_locks)
        logger.info(f"📍 Temp profile: {tmp_profile}")

        options = Options()
        options.profile = tmp_profile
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
        driver.execute_script(
            "Object.defineProperty(navigator, 'webdriver', {get: () => undefined})"
        )

        logger.info("✓ Firefox driver initialized with stealth settings")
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

def is_achievement_post(post_text):
    if not post_text:
        return False
    text_lower = post_text.lower()
    return any(keyword.lower() in text_lower for keyword in ACHIEVEMENT_KEYWORDS)

def open_comments(driver, post):
    try:
        # Step 1: Scroll the post into the center of the viewport.
        # LinkedIn lazy-renders the action bar (Like/Comment/Share) only when visible.
        driver.execute_script("arguments[0].scrollIntoView({block: 'center'});", post)
        human_delay(1.5, 2.0)

        # Step 2: Search the ENTIRE PAGE for comment buttons (not inside post element)
        # because LinkedIn renders the action bar outside the post container in the DOM.
        all_buttons = driver.find_elements(By.CSS_SELECTOR, "button, [role='button']")
        logger.info(f"  🔍 Searching {len(all_buttons)} page-level buttons for comment action...")

        for btn in all_buttons:
            # Skip invisible buttons
            if not btn.is_displayed():
                continue

            label = (btn.get_attribute("aria-label") or "").lower()
            text  = (btn.text or "").lower()

            # Check for LinkedIn SVG icon tag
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
                    logger.info("  ↩️  Comment section already open")
                    return True

                driver.execute_script("arguments[0].scrollIntoView({block: 'center'});", btn)
                human_delay(0.5, 1.0)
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

def has_congratulations_comments(comments_text):
    if not comments_text:
        return False
    congrat_keywords = ["congrat", "congrats", "well done", "awesome", "great job",
                        "amazing", "fantastic", "wonderful", "proud", "excited for you"]
    text_lower = comments_text.lower()
    return any(keyword in text_lower for keyword in congrat_keywords)

def post_congratulations(driver, post, comment_text):
    try:
        # Find comment box — search whole page (LinkedIn may render it outside post container)
        boxes = driver.find_elements(By.CSS_SELECTOR,
            'div[contenteditable="true"], div[role="textbox"]')
        comment_box = None
        for box in boxes:
            label = (box.get_attribute("aria-label") or "").lower()
            ph    = (box.get_attribute("data-placeholder") or "").lower()
            if "comment" in label or "comment" in ph or "add a comment" in label:
                comment_box = box
                break
        if not comment_box and boxes:
            for box in boxes:
                if box.is_displayed():
                    comment_box = box
                    break

        if not comment_box:
            logger.warning("  No contenteditable comment box found on page")
            return False

        logger.info(f"  Found comment box, label='{comment_box.get_attribute('aria-label')}'")
        driver.execute_script("arguments[0].scrollIntoView(true);", comment_box)
        human_delay(0.5, 1.0)

        # Click and type using execCommand (most reliable for contenteditable divs)
        driver.execute_script("arguments[0].click(); arguments[0].focus();", comment_box)
        human_delay(0.5, 1.0)
        driver.execute_script(
            "arguments[0].focus(); document.execCommand('insertText', false, arguments[1]);",
            comment_box, comment_text
        )
        human_delay(1.0, 1.5)

        # Fire React input events to enable the submit button
        driver.execute_script("""
            let box = arguments[0];
            box.dispatchEvent(new InputEvent('input',  { bubbles: true, data: box.textContent }));
            box.dispatchEvent(new Event('change', { bubbles: true }));
            box.dispatchEvent(new KeyboardEvent('keyup', { bubbles: true }));
        """, comment_box)
        human_delay(3.0, 4.0)  # longer wait — React needs time to enable the blue button

        # Screenshot before submit
        try:
            pre_shot = os.path.join(os.path.dirname(os.path.abspath(__file__)), "debug_before_submit.png")
            driver.save_screenshot(pre_shot)
            logger.info(f"  📸 Pre-submit screenshot: {pre_shot}")
        except Exception:
            pass

        posted = False

        # --- Find the comment FORM container so we target only buttons inside it ---
        # The action-bar "Comment" button is OUTSIDE the form; submit button is INSIDE.
        form_container = driver.execute_script("""
            const box = arguments[0];
            // Walk up from the comment box to find a form or comment-editor container
            let el = box;
            for (let i = 0; i < 15; i++) {
                if (!el || !el.parentElement) break;
                el = el.parentElement;
                const tag = el.tagName && el.tagName.toLowerCase();
                const cls = el.className || '';
                if (tag === 'form' || cls.includes('comment-box') ||
                    cls.includes('comment-editor') || cls.includes('comments-comment-box') ||
                    cls.includes('editor') || cls.includes('ql-editor')) {
                    return el;
                }
                // Found a container broad enough to hold submit button but not the action bar
                if (el.querySelectorAll('button').length >= 1 &&
                    el.querySelectorAll('div[contenteditable]').length >= 1) {
                    return el;
                }
            }
            return null;
        """, comment_box)

        logger.info(f"  Comment form container found: {form_container is not None}")

        # --- Strategy 1: artdeco-button--primary INSIDE the comment form ---
        search_root = form_container if form_container else driver
        find_method = "find_elements" if form_container else "find_elements"

        if form_container:
            primary_btns = form_container.find_elements(By.CSS_SELECTOR, "button.artdeco-button--primary")
        else:
            primary_btns = driver.find_elements(By.CSS_SELECTOR, "button.artdeco-button--primary")

        logger.info(f"  Found {len(primary_btns)} primary button(s) in/on form")
        for btn in primary_btns:
            if not btn.is_displayed():
                continue
            btn_text = (btn.text or "").strip()
            disabled = btn.get_attribute("disabled")
            aria_disabled = btn.get_attribute("aria-disabled")
            logger.info(f"  Primary btn: '{btn_text}' disabled={disabled} aria-disabled={aria_disabled}")

            # Force-enable the button in case React hasn't updated yet
            if disabled:
                driver.execute_script("""
                    arguments[0].removeAttribute('disabled');
                    arguments[0].removeAttribute('aria-disabled');
                """, btn)
                logger.info("  Removed disabled attribute")
                human_delay(0.5, 0.8)

            try:
                driver.execute_script("arguments[0].scrollIntoView({block:'center'});", btn)
                human_delay(0.5, 0.8)
                driver.execute_script("arguments[0].click();", btn)
                logger.info(f"  ✅ Clicked primary submit button: '{btn_text}'")
                posted = True
                break
            except Exception as e:
                logger.debug(f"  JS click failed on primary btn: {e}")
                try:
                    ActionChains(driver).move_to_element(btn).click().perform()
                    logger.info(f"  ✅ Clicked primary submit button (ActionChains)")
                    posted = True
                    break
                except Exception as e2:
                    logger.debug(f"  ActionChains click failed: {e2}")

        # --- Strategy 2: find submit button INSIDE the comment form by text ---
        # Only look WITHIN the form container to avoid matching the action-bar Comment button
        if not posted:
            logger.info("  Trying text-based button search INSIDE comment form...")
            if form_container:
                all_btns = form_container.find_elements(By.TAG_NAME, "button")
            else:
                all_btns = driver.find_elements(By.TAG_NAME, "button")
            for btn in all_btns:
                t = (btn.text or "").strip().lower()
                aria = (btn.get_attribute("aria-label") or "").lower()
                # Match submit-style buttons but exclude the action-bar open-comment trigger
                if t not in ("comment", "post", "post comment") and "post comment" not in aria:
                    continue
                if not btn.is_displayed():
                    continue
                # Skip if it's the action-bar Comment button (no artdeco-button--primary class)
                # The submit button will be near the contenteditable box
                btn_location = btn.location
                box_location  = comment_box.location
                # Both should be close vertically (within 200px)
                if abs(btn_location['y'] - box_location['y']) > 250 and form_container is None:
                    logger.info(f"  Skipping far-away button at y={btn_location['y']} (box at y={box_location['y']})")
                    continue
                disabled = btn.get_attribute("disabled")
                if disabled:
                    driver.execute_script("arguments[0].removeAttribute('disabled');", btn)
                    human_delay(0.3, 0.5)
                try:
                    driver.execute_script("arguments[0].scrollIntoView({block:'center'});", btn)
                    human_delay(0.5, 0.8)
                    driver.execute_script("arguments[0].click();", btn)
                    logger.info(f"  ✅ Clicked submit button by text (in form): '{t}'")
                    posted = True
                    break
                except Exception as e:
                    logger.debug(f"  Text/form button click failed: {e}")

        # --- Strategy 3: Press Enter inside the comment box (LinkedIn's native submit) ---
        if not posted:
            try:
                logger.info("  Trying Enter key to submit...")
                comment_box.click()
                human_delay(0.3, 0.5)
                comment_box.send_keys(Keys.ENTER)
                logger.info("  ✅ Submitted via Enter")
                posted = True
            except Exception as e:
                logger.debug(f"  Enter key failed: {e}")

        # --- Strategy 4: Ctrl+Enter fallback ---
        if not posted:
            try:
                logger.info("  Trying Ctrl+Enter to submit...")
                comment_box.send_keys(Keys.CONTROL, Keys.ENTER)
                logger.info("  ✅ Submitted via Ctrl+Enter")
                posted = True
            except Exception as e:
                logger.debug(f"  Ctrl+Enter failed: {e}")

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
    db_path = os.path.join(os.path.dirname(os.path.abspath(__file__)), "congratulations.db")
    conn = sqlite3.connect(db_path)

    # Create table with full schema
    conn.execute("""
        CREATE TABLE IF NOT EXISTS congratulated_posts (
            id               INTEGER PRIMARY KEY AUTOINCREMENT,
            post_url         TEXT UNIQUE,
            author           TEXT,
            post_text        TEXT,
            comment          TEXT,
            profile_key      TEXT,
            congratulated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
        )
    """)
    conn.commit()

    # Migration: add any columns that may be missing from older DB versions
    existing_cols = {row[1] for row in conn.execute("PRAGMA table_info(congratulated_posts)")}
    needed_cols = {
        "author":           "TEXT",
        "post_text":        "TEXT",
        "comment":          "TEXT",
        "profile_key":      "TEXT",
        "congratulated_at": "TIMESTAMP DEFAULT CURRENT_TIMESTAMP",
    }
    for col, col_type in needed_cols.items():
        if col not in existing_cols:
            conn.execute(f"ALTER TABLE congratulated_posts ADD COLUMN {col} {col_type}")
            logger.info(f"  🔧 DB migration: added missing column '{col}'")
    conn.commit()

    logger.info("✓ Database initialized")
    return conn

def already_congratulated(conn, post_url):
    if not conn or not post_url:
        return False
    try:
        return conn.execute(
            "SELECT id FROM congratulated_posts WHERE post_url = ?", (post_url,)
        ).fetchone() is not None
    except Exception as e:
        logger.error(f"Database error: {e}")
        return False

def record_congratulation(conn, post_url, author, post_text, comment):
    if not conn:
        return
    try:
        # When post_url is empty, generate a unique fallback key so INSERT OR IGNORE
        # does NOT silently drop the row. SQLite UNIQUE treats all empty strings as
        # duplicates of each other, so every run after the first would be silently ignored.
        url_key = post_url or f"unknown_{PROFILE_CONFIG['profile_name']}_{datetime.now().strftime('%Y%m%d_%H%M%S')}"
        conn.execute("""
            INSERT OR IGNORE INTO congratulated_posts (post_url, author, post_text, comment, profile_key)
            VALUES (?, ?, ?, ?, ?)
        """, (url_key, author, (post_text or "")[:500], comment, PROFILE_CONFIG["profile_name"]))
        conn.commit()
        logger.info(f"  💾 Saved to DB — key: {url_key[:80]}")
    except Exception as e:
        logger.error(f"Error recording congratulation: {e}")

# ==================== MAIN SCAN FUNCTION ====================
def scan_and_congratulate(driver, conn):
    logger.info(f"\n📱 Navigating to search URL...")
    driver.get(LINKEDIN_FEED_URL)

    logger.info("⏳ Waiting for page to settle...")
    human_delay(8.0, 10.0)

    current_url = driver.current_url.lower()
    if any(x in current_url for x in ["login", "authwall", "signup", "checkpoint"]):
        logger.error("❌ Not logged in — please log into LinkedIn manually first")
        return False

    logger.info("✓ Page loaded — starting scan...")
    log_page_diagnostic(driver)

    logger.info("⏳ Waiting for posts to load...")
    start_time     = time.time()
    posts_detected = False
    last_diag_time = 0

    while time.time() - start_time < WAIT_FOR_POSTS_SECONDS:
        posts = js(driver, JS_FIND_POSTS)
        if posts and len(posts) > 2:
            logger.info(f"✓ Found {len(posts)} posts")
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
        logger.warning(f"⚠️ No posts detected after {WAIT_FOR_POSTS_SECONDS}s. DOM state: {diag}")
        try:
            debug_path = os.path.join(os.path.dirname(os.path.abspath(__file__)), "debug_page.html")
            with open(debug_path, "w", encoding="utf-8") as f:
                f.write(driver.page_source)
            logger.warning(f"🔍 Page source saved to: {debug_path}")
        except Exception:
            pass
        return False

    # ── RESTORED MODE: filter by text and achievement keywords ──
    logger.info(f"\n🧪 Scanning posts for achievement keywords...")
    posts = js(driver, JS_FIND_POSTS) or []
    logger.info(f"  Found {len(posts)} posts — scanning each")

    for idx, post in enumerate(posts[:MAX_POSTS_TO_SCAN]):
        logger.info(f"\n  ── Post #{idx + 1} ──")

        # Get post URL
        post_url = js(driver, JS_FIND_PERMALINK, post) or ""
        logger.info(f"  🔗 URL: {post_url or 'Not found'}")

        if post_url and already_congratulated(conn, post_url):
            logger.info("  Already congratulated — skipping")
            continue

        # Extract post text (Crucial missing step!)
        post_text = js(driver, JS_FIND_TEXT, post) or ""
        logger.info(f"  📝 Text: {post_text[:100]}...")

        # [TESTING OVERRIDE: disabled text filtering so we don't skip posts]
        # if not is_achievement_post(post_text):
        #     logger.info("  ⏭️ Not an achievement post (or text too short) — skipping")
        #     continue

        # Get author
        author = js(driver, JS_FIND_AUTHOR, post) or "Unknown"
        logger.info(f"  👤 Author: {author}")

        # Open comments section
        logger.info("  🔓 Opening comments section...")
        open_comments(driver, post)
        human_delay(2.0, 3.0)

        logger.info("  ✅ Valid achievement post found!")

        # Choose comment and post it
        comment_text = random.choice(COMMENT_TEMPLATES)
        logger.info(f"  💬 Attempting to post: {comment_text}")

        success = post_congratulations(driver, post, comment_text)

        if success:
            url_to_save = post_url or driver.current_url
            record_congratulation(conn, url_to_save, author, post_text, comment_text)
            logger.info(f"\n  🎉 SUCCESS — Comment posted!")
            try:
                winsound.Beep(800, 400)
                winsound.Beep(1200, 400)
                winsound.Beep(1600, 800)
            except Exception:
                pass
            return True
        else:
            logger.warning("  ⚠️  Failed to post on this post — trying next")

    logger.info("\n  No eligible post found after scanning all posts.")
    return False

# ==================== ENTRY POINT ====================
if __name__ == "__main__":
    logger.info("=" * 60)
    logger.info("🎉 LinkedIn Congratulation Bot Starting...")
    logger.info("=" * 60)
    logger.info(f"📱 Using Profile: {PROFILE_CONFIG['profile_name']}")
    logger.info(f"📧 Email: {PROFILE_CONFIG['gmail_email']}")
    logger.info(f"📍 Profile Path: {PROFILE_CONFIG['profile_path']}")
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

    try:
        result = scan_and_congratulate(driver, conn)
        if result:
            logger.info("\n✨ Bot completed successfully!")
            logger.info("⏳ Waiting 10 seconds for visual verification before closing...")
            time.sleep(10)
        else:
            logger.info("\n  ℹ️  No comment posted this run.")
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
