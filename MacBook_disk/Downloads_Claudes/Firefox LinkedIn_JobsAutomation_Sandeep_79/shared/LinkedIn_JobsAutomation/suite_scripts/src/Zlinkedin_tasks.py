# Zlinkedin_tasks.py
import os
import re
import sys
import time
import random
import sqlite3
import urllib.parse
from datetime import datetime

class ZeroPostsException(Exception):
    """Raised when a college posts page has zero posts."""
    pass


from selenium import webdriver
from selenium.webdriver.common.by import By
from selenium.webdriver.common.keys import Keys
from selenium.webdriver.common.action_chains import ActionChains

try:
    import cv2
    import numpy as np
    from PIL import ImageGrab
    import pyautogui
    import pyperclip
    pyautogui.FAILSAFE = False   # prevent corner-of-screen crash during automation
    VISUAL_POST_AVAILABLE = True
except ImportError:
    VISUAL_POST_AVAILABLE = False

try:
    import pygetwindow as gw
except ImportError:
    gw = None

try:
    import pytesseract
    pytesseract.pytesseract.tesseract_cmd = r"C:\Program Files\Tesseract-OCR\tesseract.exe"
except ImportError:
    pytesseract = None

import ctypes
import subprocess
try:
    import winsound
except ImportError:  # macOS / non-Windows
    class _WinSoundStub:
        @staticmethod
        def Beep(frequency=800, duration=400):
            return None

    winsound = _WinSoundStub()

from Zlinkedin_config import (
    logger, COLLEGES_DB, BETWEEN_COMMENTS_MIN, BETWEEN_COMMENTS_MAX,
    _USED_KEYWORDS, increment_progress, log_current_progress,
    get_comment_search_url, get_tpo_search_url, get_hni_angel_comment_search_url,
    get_fundraising_search_url, get_seed_funding_search_url,
    get_edtech_comment_search_url, get_hr_comment_search_url,
    get_product_comment_search_url, get_tech_ai_comment_search_url,
    get_marketing_comment_search_url, get_startup_india_comment_search_url,
    get_venture_debt_comment_search_url, get_company_handle,
    get_india_startup_ecosystem_url, get_angel_founder_networks_url,
    get_uae_gulf_startup_url, get_exit_founders_url, get_usa_startup_media_url,
    get_usa_accelerators_url, get_top_vc_firms_url, get_founder_communities_url,
    get_indian_founders_us_url, get_legal_comment_search_url,
    get_placement_coordinator_search_url, get_congrats_search_url,
    get_like_search_url, find_matching_placement_word,
    ACHIEVEMENT_KEYWORDS, BETWEEN_LIKES_MAX, BETWEEN_LIKES_MIN, COMMENT_TEMPLATES,
    CONNECTIONS_DB, FUNDRAISING_SCROLL_MAX, FUNDRAISING_SCROLL_MIN, IG_COMMENT_TEXT,
    IG_HEART_EMPTY_PNG, IG_HEART_FILLED_PNG, IG_MY_USERNAME, IG_PROFILES_PER_RUN,
    IG_TARGET_PROFILES, JS_FIND_AUTHOR, JS_FIND_AUTHOR_HEADLINE, JS_FIND_PERMALINK,
    JS_FIND_POSTS, JS_FIND_TEXT, LOG_DIR, MAX_LIKES_PER_RUN, MAX_POSTS_TO_SCAN,
    MAX_SCROLL_ROUNDS, SCROLL_PX, TESSERACT_AVAILABLE, WAIT_FOR_POSTS_SECONDS,
    _STAFFING_COMPANIES, _TPO_PRIORITY_INSTITUTES, get_task_subtask_limit,
    _get_acronym_from_url, validate_post_institute, is_funding_related_post,
    is_edtech_related_post, is_hr_related_post, is_product_related_post,
    is_tech_ai_related_post, is_marketing_related_post, is_startup_india_related_post,
    is_venture_debt_related_post, is_remote_staffing_related_post, is_legal_related_post,
    SEARCH_FAILURE_LOG
)

from Zlinkedin_db import (
    already_commented, record_comment, should_skip_referral_for_author,
    already_congratulated, record_congratulation, already_liked, record_like,
    load_post_for_today, mark_post_as_done_today, check_ai_post_already_done,
    mark_ai_post_as_done, record_published_post, is_content_duplicated,
    init_posts_history_db
)

from Zlinkedin_utils import (
    js, human_delay, scroll_down, open_comments, post_comment_to_box,
    beep_success, speak_text, save_debug_html, log_page_diagnostic,
    _read_clipboard, _write_clipboard, open_new_tab, is_fatal_driver_error
)

from Zlinkedin_prompts import (
    generate_intelligent_comment, validate_linkedin_post, is_hiring_post,
    suite_nvidia_chat
)

def run_remote_staffing_loop_wrapper(driver, conn, label_prefix, mode):
    successful_company = 0
    successful_employee = 0
    max_attempts = 10
    
    logger.info("=== Phase 1: Commenting on Direct Company Page Posts ===")
    for i in range(max_attempts):
        if successful_company >= 3:
            break
        try:
            company = random.choice(_STAFFING_COMPANIES)
            handle = get_company_handle(company)
            url = f"https://www.linkedin.com/company/{handle}/posts/"
            
            res = run_task1_comment(
                driver, conn,
                search_url_override=url,
                task_label=f"{label_prefix} - Company Page: {company} (Attempt {i+1}/{max_attempts})",
                comment_mode=mode,
                random_post_pick=True,
                scroll_min=FUNDRAISING_SCROLL_MIN,
                scroll_max=FUNDRAISING_SCROLL_MAX,
                max_comments=1
            )
            if res:
                successful_company += 1
        except Exception as e:
            logger.error(f"❌ Error on Company Page search {i+1}: {e}")
            if is_fatal_driver_error(driver, e):
                raise e
        human_delay(3.0, 6.0)
        
    logger.info("=== Phase 2: Commenting on Company Employee/Recruiter Posts ===")
    for i in range(max_attempts):
        if successful_employee >= 3:
            break
        try:
            company = random.choice(_STAFFING_COMPANIES)
            kw = f'"{company}" (recruiter OR "talent acquisition" OR hiring) USA'
            params = urllib.parse.urlencode({
                "keywords":   kw,
                "origin":     "SWITCH_SEARCH_VERTICAL",
            }, quote_via=urllib.parse.quote)
            url = f"https://www.linkedin.com/search/results/content/?{params}"
            
            res = run_task1_comment(
                driver, conn,
                search_url_override=url,
                task_label=f"{label_prefix} - Employee Post: {company} (Attempt {i+1}/{max_attempts})",
                comment_mode=mode,
                random_post_pick=True,
                scroll_min=FUNDRAISING_SCROLL_MIN,
                scroll_max=FUNDRAISING_SCROLL_MAX,
                max_comments=1
            )
            if res:
                successful_employee += 1
        except Exception as e:
            logger.error(f"❌ Error on Employee search {i+1}: {e}")
            if is_fatal_driver_error(driver, e):
                raise e
        human_delay(3.0, 6.0)
        
    logger.info(f"=== Staffing Task Complete: Company Comments = {successful_company}/3, Employee Comments = {successful_employee}/3 ===")
    return (successful_company > 0 or successful_employee > 0)


MAX_COMMENTS_PER_RUN   = 8
BETWEEN_COMMENTS_MIN   = 8.0
BETWEEN_COMMENTS_MAX   = 16.0
FALLBACK_COMMENTS = [
    "Insightful post, thanks for sharing!",
    "Great perspective on this topic.",
    "Very interesting read, appreciate you sharing this.",
    "Thanks for the detailed insights here."
]
# AI comments use NVIDIA NIM (local nvidia_keys/, random key per call)
MAX_COMMENT_GENERATION_ATTEMPTS = 2

# First-person career/network phrases that usually misfire on unrelated posts
_SELF_PROMO_COMMENT_PHRASES = (
    "expanding my network",
    "new chapter in my career",
    "embarking on this new chapter",
    "looking forward to collaborating with the right individuals",
    "meaningful partnerships that can help drive growth",
    "as i embark on",
    "open to work",
    "excited to announce my",
    "starting a new role",
    "joining as",
)

# -- Task 2: Congratulate -----------------------------------------------------
# Task 2 keyword pools — one keyword picked by day-of-month, date filter picked randomly
_CONGRATS_KEYWORDS_ANNOUNCE = [
    "excited to share", "delighted to announce", "pleased to share",
    "grateful to announce", "honored to share", "proud to announce",
    "super excited to share", "humbled to share", "happy to announce", "glad to share",
]
_CONGRATS_KEYWORDS_ROLE = [
    "starting a new role", "joining as", "joined as", "stepping into a new role",
    "beginning my journey as", "taking on a new position", "new opportunity",
    "career update", "role transition", "next chapter",
]
_CONGRATS_KEYWORDS_PROMO = [
    "got promoted", "promotion announcement", "stepped into a leadership role",
    "moving into a new position internally", "elevated to", "career milestone",
]
_CONGRATS_KEYWORDS_OFFER = [
    "accepted an offer", "excited for this new journey",
    "looking forward to this new role", "officially starting as",
]
_ALL_CONGRATS_KEYWORDS = (
    _CONGRATS_KEYWORDS_ANNOUNCE +
    _CONGRATS_KEYWORDS_ROLE +
    _CONGRATS_KEYWORDS_PROMO +
    _CONGRATS_KEYWORDS_OFFER
)
_CONGRATS_DATE_FILTERS = ["past-24h", "past-week", "past-month"]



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
    """Click (...) -> 'Copy link to post' -> return URL string."""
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
                if captured and ('linkedin.com' in captured or 'lnkd.in' in captured):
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
                            if 'linkedin.com' in href or 'lnkd.in' in href:
                                permalink = href.split('?')[0]
                                break
                except Exception:
                    pass

            # Strategy 3: PowerShell clipboard
            if not permalink:
                clipped = _read_clipboard()
                if clipped and ('linkedin.com' in clipped or 'lnkd.in' in clipped):
                    permalink = clipped.split('?')[0]

        return permalink
    except Exception as e:
        logger.warning(f"  ⚠️  get_post_permalink_via_menu error: {e}")
        return ""



def run_task1_comment(driver, conn, search_url_override=None, task_label="🤖 TASK 1: AI Comment on Advocate Post",
                      url_generator_fn=None, comment_mode: str = "advocate",
                      random_post_pick: bool = False, scroll_min: int = 2, scroll_max: int = 6, max_comments: int = None):
    """Task 1 / Task 1B / Task 1C: Post 1 AI comment on a search-result post.
    Pass search_url_override for a fixed URL, or url_generator_fn to generate
    a fresh URL on each attempt (used when a keyword pool is exhausted).
    random_post_pick=True shuffles the feed and picks one eligible post at random."""
    logger.info("\n" + "=" * 60)
    logger.info(task_label)
    logger.info("=" * 60)
    log_current_progress()

    if comment_mode == "suneel_agarwal":
        today_str = datetime.now().strftime("%Y-%m-%d")
        try:
            cursor = conn.cursor()
            cursor.execute(
                "SELECT id FROM ai_commented_posts WHERE comment_mode = 'suneel_agarwal' AND date(commented_at) = ?",
                (today_str,)
            )
            if cursor.fetchone():
                logger.info("⏭️ Task 35: Already commented on a post from Suneel Agarwal's profile today. Skipping.")
                return True
        except Exception as e:
            logger.warning(f"Error checking daily comment cap for Suneel Agarwal: {e}")
    elif comment_mode == "jk_business_school":
        today_str = datetime.now().strftime("%Y-%m-%d")
        try:
            cursor = conn.cursor()
            cursor.execute(
                "SELECT id FROM ai_commented_posts WHERE comment_mode = 'jk_business_school' AND date(commented_at) = ?",
                (today_str,)
            )
            if cursor.fetchone():
                logger.info("⏭️ Task 37: Already commented on a post from JK Business School today. Skipping.")
                return True
        except Exception as e:
            logger.warning(f"Error checking daily comment cap for JK Business School: {e}")
    elif comment_mode == "aled_davies":
        today_str = datetime.now().strftime("%Y-%m-%d")
        try:
            cursor = conn.cursor()
            cursor.execute(
                "SELECT id FROM ai_commented_posts WHERE comment_mode = 'aled_davies' AND date(commented_at) = ?",
                (today_str,)
            )
            if cursor.fetchone():
                logger.info("⏭️ Task 39: Already commented on a post from Aled Davies' profile today. Skipping.")
                return True
        except Exception as e:
            logger.warning(f"Error checking daily comment cap for Aled Davies: {e}")

    limit = max_comments if max_comments is not None else MAX_COMMENTS_PER_RUN
    already_done = set()
    posts_found = False
    posts = []

    attempts = 3 if not search_url_override else 1
    for attempt in range(attempts):
        search_url = search_url_override if search_url_override else get_comment_search_url()
        matched_acronym = _get_acronym_from_url(search_url)

        logger.info(f"  🔍 Attempt {attempt+1}/{attempts}: Loading Search URL: {search_url}")
        open_new_tab(driver, search_url)
        cur = driver.current_url.lower()
        if any(x in cur for x in ["login","authwall","signup","checkpoint"]):
            logger.error("❌ Not logged in")
            return "not_logged_in"

        log_page_diagnostic(driver)
        human_delay(2.0, 3.5)

        # Wait for posts
        start = time.time()
        while time.time() - start < WAIT_FOR_POSTS_SECONDS:
            posts = js(driver, JS_FIND_POSTS) or []
            if len(posts) > 2:
                posts_found = True
                if len(posts) >= 15 or 'search' in driver.current_url.lower():
                    break
            scroll_down(driver, px=800); human_delay(1.5, 2.5)

        if posts_found:
            break
        
        logger.warning(f"  ⚠️ No posts found on attempt {attempt+1}")
        if attempt < attempts - 1:
            try:
                if len(driver.window_handles) > 1:
                    driver.close()
                    driver.switch_to.window(driver.window_handles[-1])
            except Exception:
                pass

    if not posts_found:
        _fail_url = driver.current_url if driver else search_url
        logger.warning("⚠️  No posts found after all attempts")
        SEARCH_FAILURE_LOG.append({
            'task': task_label,
            'url': _fail_url,
            'reason': 'No post elements on page',
            'time': datetime.now().strftime('%H:%M:%S')
        })
        if comment_mode == "school_directory":
            raise ZeroPostsException("Zero posts found on college page")
        return "no_posts_found"

    scroll_depth = random.randint(scroll_min, scroll_max)
    logger.info(f"  🎲 Random pre-scroll: {scroll_depth} page(s) (max {scroll_max})")
    for _ in range(scroll_depth):
        scroll_down(driver, px=random.randint(700, 1300))
        human_delay(1.5, 2.5)

    posts = js(driver, JS_FIND_POSTS) or []
    logger.info(f"  Found {len(posts)} posts after scroll")

    scan_pool = posts[:MAX_POSTS_TO_SCAN]
    if random_post_pick:
        random.shuffle(scan_pool)
        logger.info("  🎲 Post order shuffled for random selection")
    else:
        hour_offset = datetime.now().hour % 12
        logger.info(f"  🕐 Hour offset: {hour_offset}")
        total_scan = len(scan_pool)
        scan_pool = [scan_pool[(hour_offset + i) % total_scan] for i in range(total_scan)] if total_scan else []

    # Collect eligible posts
    eligible = []
    for post in scan_pool:
        post_url  = (js(driver, JS_FIND_PERMALINK, post) or get_post_permalink_via_menu(driver, post) or "")
        if not post_url or post_url in already_done:
            continue
        post_text = (js(driver, JS_FIND_TEXT, post) or "").strip()
        if already_commented(conn, post_url, post_text):
            continue
        author = js(driver, JS_FIND_AUTHOR, post) or "Unknown"
        if comment_mode == "tpo" and matched_acronym:
            if not validate_post_institute(post_text, author, matched_acronym):
                continue
        elif comment_mode == "fundraising" and not is_funding_related_post(post_text, author):
            continue
        elif comment_mode == "edtech" and not is_edtech_related_post(post_text, author):
            continue
        elif comment_mode == "hr" and not is_hr_related_post(post_text, author):
            continue
        elif comment_mode == "product" and not is_product_related_post(post_text, author):
            continue
        elif comment_mode == "tech_ai" and not is_tech_ai_related_post(post_text, author):
            continue
        elif comment_mode == "marketing" and not is_marketing_related_post(post_text, author):
            continue
        elif comment_mode == "startup_india" and not is_startup_india_related_post(post_text, author):
            continue
        elif comment_mode == "venture_debt" and not is_venture_debt_related_post(post_text, author):
            continue
        elif comment_mode == "remote_staffing" and not is_remote_staffing_related_post(post_text, author, driver.current_url):
            continue
        elif comment_mode == "legal" and not is_legal_related_post(post_text, author):
            continue
        elif comment_mode == "placement_coordinator":
            author_headline = js(driver, JS_FIND_AUTHOR_HEADLINE, post) or ""
            matched_title = find_matching_placement_word(author_headline)
            if not matched_title:
                continue
            eligible.append((post_url, post_text, author, matched_title))
            continue

        elif comment_mode in ("india_startup_ecosystem", "angel_founder_networks", "uae_gulf_startup", "exit_founders", "usa_startup_media", "usa_accelerators", "top_vc_firms", "founder_communities", "indian_founders_us", "suneel_agarwal", "aled_davies", "jk_business_school", "school_directory", "hni_angel"):
            pass
        eligible.append((post_url, post_text, author, matched_acronym))


    if random_post_pick and eligible:
        candidates = random.sample(eligible, min(len(eligible), limit))
        logger.info(f"  🎲 Random pick: {len(candidates)} post(s) from {len(eligible)} eligible (not top-of-feed)")
    else:
        candidates = eligible[:limit]

    logger.info(f"  {len(candidates)} candidate(s) queued")

    # If this keyword pool is exhausted, try up to 2 more keywords before giving up
    retry_attempts = 0
    while not candidates and url_generator_fn and retry_attempts < 2:
        retry_attempts += 1
        new_url = url_generator_fn()
        matched_acronym = _get_acronym_from_url(new_url)
        logger.info(f"  🔄 Pool exhausted — retry {retry_attempts}: trying new keyword...")
        driver.get(new_url)
        human_delay(2.5, 4.0)
        log_page_diagnostic(driver)
        # Scroll before scanning
        for _ in range(random.randint(1, 3)):
            scroll_down(driver, px=random.randint(700, 1300))
        retry_posts = js(driver, JS_FIND_POSTS) or []
        logger.info(f"  Found {len(retry_posts)} posts on retry keyword")
        for post in retry_posts[:MAX_POSTS_TO_SCAN]:
            post_url  = (js(driver, JS_FIND_PERMALINK, post) or get_post_permalink_via_menu(driver, post) or "")
            if not post_url or post_url in already_done:
                continue
            post_text = (js(driver, JS_FIND_TEXT, post) or "").strip()
            if already_commented(conn, post_url, post_text):
                continue
            author = js(driver, JS_FIND_AUTHOR, post) or "Unknown"
            if comment_mode == "tpo" and matched_acronym:
                if not validate_post_institute(post_text, author, matched_acronym):
                    continue
            elif comment_mode == "fundraising" and not is_funding_related_post(post_text, author):
                continue
            elif comment_mode == "edtech" and not is_edtech_related_post(post_text, author):
                continue
            elif comment_mode == "hr" and not is_hr_related_post(post_text, author):
                continue
            elif comment_mode == "product" and not is_product_related_post(post_text, author):
                continue
            elif comment_mode == "tech_ai" and not is_tech_ai_related_post(post_text, author):
                continue
            elif comment_mode == "marketing" and not is_marketing_related_post(post_text, author):
                continue
            elif comment_mode == "startup_india" and not is_startup_india_related_post(post_text, author):
                continue
            elif comment_mode == "venture_debt" and not is_venture_debt_related_post(post_text, author):
                continue
            elif comment_mode == "remote_staffing" and not is_remote_staffing_related_post(post_text, author, driver.current_url):
                continue
            elif comment_mode == "legal" and not is_legal_related_post(post_text, author):
                continue
            elif comment_mode == "placement_coordinator":
                author_headline = js(driver, JS_FIND_AUTHOR_HEADLINE, post) or ""
                matched_title = find_matching_placement_word(author_headline)
                if not matched_title:
                    continue
                eligible.append((post_url, post_text, author, matched_title))
                continue

            elif comment_mode in ("india_startup_ecosystem", "angel_founder_networks", "uae_gulf_startup", "exit_founders", "usa_startup_media", "usa_accelerators", "top_vc_firms", "founder_communities", "indian_founders_us", "suneel_agarwal", "aled_davies", "jk_business_school", "school_directory", "hni_angel"):
                pass
            eligible.append((post_url, post_text, author, matched_acronym))

        if random_post_pick and eligible:
            candidates = random.sample(eligible, min(len(eligible), limit))
        else:
            candidates = eligible[:limit]
        logger.info(f"  {len(candidates)} candidate(s) after retry")

    if not candidates:
        SEARCH_FAILURE_LOG.append({
            'task': task_label,
            'url': search_url if search_url_override else driver.current_url,
            'reason': 'Posts loaded but none matched criteria/keywords',
            'time': datetime.now().strftime('%H:%M:%S')
        })
        logger.info("  No eligible posts found across all keyword attempts")
        return "no_eligible_posts"

    successful_comments = 0
    for post_url, post_text, author, matched_acronym in candidates:
        log_current_progress("Comment Loop")
        logger.info(f"\n  🔗 {post_url}")
        try:
            driver.get(post_url)
            human_delay(2.5, 4.0)
        except Exception:
            continue

        cur = driver.current_url
        if not ('-activity-' in cur or '/posts/' in cur or '/feed/update/' in cur):
            logger.warning(f"  Not a post page: {cur[:60]}"); continue

        if comment_mode == "hni_angel":
            profile_url = ""
            try:
                profile_url = driver.execute_script("""
                    let links = document.querySelectorAll('a[href*="/in/"]');
                    let meHref = '';
                    for (let l of links) {
                        if (l.closest('#global-nav') || l.closest('.global-nav') || l.closest('.global-nav-container') || l.classList.contains('global-nav__primary-link')) {
                            meHref = l.href.split('?')[0].toLowerCase();
                            break;
                        }
                    }
                    for (let l of links) {
                        let href = l.href.split('?')[0].toLowerCase();
                        if (meHref && href === meHref) continue;
                        if (l.closest('#global-nav') || l.closest('.global-nav') || l.closest('.global-nav-container')) continue;
                        if (l.closest('.feed-identity-module') || l.closest('.comments-comment-box__user-avatar')) continue;
                        
                        if (l.closest('.update-components-actor') || l.closest('.feed-shared-actor') || l.closest('.update-components-actor__container') || l.closest('.update-components-actor__title')) {
                            return l.href;
                        }
                    }
                    let mainArea = document.querySelector('main, #main, [role="main"], article, .update-outlet');
                    if (mainArea) {
                        let mainLinks = mainArea.querySelectorAll('a[href*="/in/"]');
                        for (let l of mainLinks) {
                            let href = l.href.split('?')[0].toLowerCase();
                            if (meHref && href === meHref) continue;
                            if (l.closest('.comments-comment-box__user-avatar') || l.closest('.comments-comment-box')) continue;
                            return l.href;
                        }
                    }
                    for (let l of links) {
                        let href = l.href.split('?')[0].toLowerCase();
                        if (meHref && href === meHref) continue;
                        if (l.closest('#global-nav') || l.closest('.global-nav') || l.closest('.global-nav-container')) continue;
                        if (l.closest('.feed-identity-module') || l.closest('.comments-comment-box__user-avatar')) continue;
                        return l.href;
                    }
                    return '';
                """)
            except Exception:
                pass

            if not profile_url:
                logger.warning("  ⚠️ Could not locate author profile URL on post page — skipping")
                continue

            logger.info(f"  🔍 Navigating to author profile to verify: {profile_url}")
            try:
                driver.get(profile_url)
                human_delay(3.5, 5.0)
                
                profile_text = ""
                try:
                    profile_text = driver.execute_script("""
                        let text = '';
                        let headlineEl = document.querySelector('.text-body-medium, h2');
                        if (headlineEl) text += headlineEl.textContent + ' ';
                        let aboutEl = document.querySelector('#about, [id*="about"]');
                        if (aboutEl) {
                            let parent = aboutEl.closest('section');
                            if (parent) text += parent.textContent + ' ';
                        }
                        return text.toLowerCase();
                    """)
                except Exception:
                    pass

                if not profile_text:
                    profile_text = driver.page_source.lower()

                if not any(x in profile_text for x in ["angel investor", "angel-investor"]):
                    logger.info("  ⏭️ Skipping — profile does not contain 'Angel Investor'")
                    continue
                
                logger.info("  ✅ Profile verified! Returning to post page to comment...")
                driver.get(post_url)
                human_delay(2.5, 4.0)
            except Exception as prof_err:
                logger.error(f"  ❌ Error verifying profile: {prof_err}")
                continue

        # Beep to signal post is open and comment is about to be written
        try:
            winsound.Beep(900, 200)
            winsound.Beep(1100, 200)
        except Exception:
            pass

        full_text    = fetch_full_post_text(driver)
        text_for_ai  = full_text if len(full_text) > 50 else post_text
        if comment_mode == "tpo" and matched_acronym:
            if len(full_text) > len(post_text) + 50:
                if not validate_post_institute(full_text, author, matched_acronym):
                    logger.info(f"  ⏭️ Skipping — full post text failed institute validation for {matched_acronym}")
                    continue
        elif comment_mode == "fundraising" and not is_funding_related_post(text_for_ai, author):
            logger.info("  ⏭️  Skipping — no funding/fundraising signal in post or author")
            continue
        elif comment_mode == "edtech" and not is_edtech_related_post(text_for_ai, author):
            logger.info("  ⏭️  Skipping — no EdTech signal in post or author")
            continue
        elif comment_mode == "hr" and not is_hr_related_post(text_for_ai, author):
            logger.info("  ⏭️  Skipping — no HR/Recruiting signal in post or author")
            continue
        elif comment_mode == "product" and not is_product_related_post(text_for_ai, author):
            logger.info("  ⏭️  Skipping — no Product/SaaS signal in post or author")
            continue
        elif comment_mode == "tech_ai" and not is_tech_ai_related_post(text_for_ai, author):
            logger.info("  ⏭️  Skipping — no Tech/AI signal in post or author")
            continue
        elif comment_mode == "marketing" and not is_marketing_related_post(text_for_ai, author):
            logger.info("  ⏭️  Skipping — no Marketing/Branding signal in post or author")
            continue
        elif comment_mode == "startup_india" and not is_startup_india_related_post(text_for_ai, author):
            logger.info("  ⏭️  Skipping — no Indian Startup signal in post or author")
            continue
        elif comment_mode == "venture_debt" and not is_venture_debt_related_post(text_for_ai, author):
            logger.info("  ⏭️  Skipping — no Venture Debt/Finance signal in post or author")
            continue
        elif comment_mode == "remote_staffing" and not is_remote_staffing_related_post(text_for_ai, author, driver.current_url):
            logger.info("  ⏭️  Skipping — no Remote/Staffing/PM signal in post or author")
            continue
        elif comment_mode == "legal" and not is_legal_related_post(text_for_ai, author):
            logger.info("  ⏭️  Skipping — no Legal signal in post or author")
            continue
        elif comment_mode in ("india_startup_ecosystem", "angel_founder_networks", "uae_gulf_startup", "exit_founders", "usa_startup_media", "usa_accelerators", "top_vc_firms", "founder_communities", "indian_founders_us", "placement_coordinator", "suneel_agarwal", "aled_davies", "jk_business_school", "school_directory", "hni_angel"):
            pass

        comment_text = generate_intelligent_comment(text_for_ai, mode=comment_mode, matched_acronym=matched_acronym, author_name=author)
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

        # Split comment_text into main comment and referral note if it has double newlines
        paragraphs = [p.strip() for p in comment_text.split("\n\n") if p.strip()]
        
        # Check if author is already connected or contacted to skip the referral pitch
        skip_ref = should_skip_referral_for_author(author)
        if skip_ref:
            logger.info(f"  ℹ️ Skipping referral note for {author} (found in connections database).")
            
        if len(paragraphs) >= 2 and not skip_ref:
            main_comment = paragraphs[0]
            referral_comment = "\n\n".join(paragraphs[1:])
        else:
            main_comment = paragraphs[0] if paragraphs else comment_text
            referral_comment = None

        success = post_comment_to_box(driver, main_comment)
        if success:
            sec_status = "na"
            if referral_comment:
                logger.info("  ⏳ Waiting to post referral note as a separate comment...")
                human_delay(3.0, 5.0)
                if post_comment_to_box(driver, referral_comment):
                    logger.info("  🎉 Referral note posted successfully as a separate comment!")
                    sec_status = "posted"
                else:
                    logger.warning("  ⚠️ Failed to post referral note as a separate comment.")
                    sec_status = "failed"
            elif skip_ref:
                sec_status = "skipped"

            actual_recorded = main_comment if skip_ref else comment_text
            record_comment(conn, post_url, author, post_text, actual_recorded, comment_mode=comment_mode, second_comment_status=sec_status)
            already_done.add(post_url)
            successful_comments += 1
            increment_progress(1)
            logger.info(f"  🎉 Comment posted! ({successful_comments}/{limit})")
            beep_success()
            if successful_comments >= limit:
                return True
            else:
                human_delay(BETWEEN_COMMENTS_MIN, BETWEEN_COMMENTS_MAX)
        else:
            logger.warning("  Failed on this post — trying next")
            human_delay(2.0, 3.0)

    logger.info(f"  Finished run. Total comments posted: {successful_comments}")
    if successful_comments == 0:
        return "commenting_failed"
    return True


def run_task38_hni_angel_comment(driver, conn, max_comments=None):
    """
    Task 38: AI Comment on HNI & Angel Investors posts by searching people directly.
    """
    logger.info("\n" + "=" * 60)
    logger.info("👼 TASK 38: AI Comment on HNI/Angel Investor Posts (Direct People Search)")
    logger.info("=" * 60)
    log_current_progress()

    limit = max_comments if max_comments is not None else get_task_subtask_limit("Task 38: AI Comment (HNI - Angel Investors)")
    
    # 1. Navigate to the people search URL
    search_url = "https://www.linkedin.com/search/results/people/?keywords=angel%20investor&origin=SWITCH_SEARCH_VERTICAL"
    logger.info(f"  🔍 Opening search page: {search_url}")
    open_new_tab(driver, search_url)
    human_delay(3.5, 5.0)

    cur = driver.current_url.lower()
    if any(x in cur for x in ["login", "authwall", "signup", "checkpoint"]):
        logger.error("❌ Not logged in")
        return "not_logged_in"

    # Wait for cards to load
    start_time = time.time()
    cards_found = False
    cards = []
    card_selectors = [
        "li.reusable-search__result-container",
        ".reusable-search__result-container",
        "li.entity-result",
        ".entity-result",
        "div[role='listitem']",
        "[role='listitem']"
    ]

    selected_selector = ""
    while time.time() - start_time < 15:
        for sel in card_selectors:
            found_els = driver.find_elements(By.CSS_SELECTOR, sel)
            valid_cards = []
            for el in found_els:
                try:
                    # check if it contains a profile link
                    links = el.find_elements(By.TAG_NAME, "a")
                    has_profile = any("/in/" in (l.get_attribute("href") or "") for l in links)
                    if has_profile:
                        valid_cards.append(el)
                except Exception:
                    pass
            if len(valid_cards) >= 1:
                cards = valid_cards
                cards_found = True
                selected_selector = sel
                break
        if cards_found:
            break
        scroll_down(driver, px=400)
        human_delay(1.0, 2.0)

    if not cards_found:
        logger.warning("⚠️ No search result cards found on people search page.")
        try:
            diag_html = os.path.join(LOG_DIR, "task38_search_failure.html")
            with open(diag_html, "w", encoding="utf-8", errors="ignore") as f:
                f.write(driver.page_source)
            diag_png = os.path.join(LOG_DIR, "task38_search_failure.png")
            driver.save_screenshot(diag_png)
            logger.info(f"  📸 Saved failure diagnostic HTML: {diag_html}")
            logger.info(f"  📸 Saved failure diagnostic screenshot: {diag_png}")
        except Exception as diag_err:
            logger.debug(f"Failed to save search failure diagnostics: {diag_err}")
        return False

    logger.info(f"  Found {len(cards)} search results on page.")
    
    # 2. Extract profile details (url, name, headline)
    profile_details = []
    for card in cards:
        try:
            links = card.find_elements(By.TAG_NAME, "a")
            profile_url = ""
            name = ""
            for l in links:
                href = l.get_attribute("href") or ""
                if "/in/" in href:
                    clean_url = href.split('?')[0].rstrip('/')
                    username_part = clean_url.split('/in/')[-1]
                    if '/' not in username_part and len(username_part) > 2:
                        profile_url = clean_url
                        name = (l.get_attribute("textContent") or "").strip()
                        if name:
                            name = name.split('\n')[0].strip()
                            name = re.sub(r'\s*\.\s*(?:2nd|3rd\+).*', '', name, flags=re.IGNORECASE)
                        break
            
            if not profile_url:
                continue

            # Extract headline
            paras = card.find_elements(By.TAG_NAME, "p")
            headline = ""
            if len(paras) >= 2:
                headline = (paras[1].get_attribute("textContent") or "").strip()
            if not headline:
                subtitle_els = card.find_elements(By.CSS_SELECTOR, ".entity-result__primary-subtitle")
                headline = (subtitle_els[0].get_attribute("textContent") or "").strip() if subtitle_els else ""

            if not name:
                name = profile_url.split('/')[-1].replace('-', ' ').title()

            profile_details.append({
                "url": profile_url,
                "name": name,
                "headline": headline
            })
        except Exception as e:
            logger.warning(f"Error parsing search result card: {e}")

    logger.info(f"  Extracted {len(profile_details)} target profiles from search page.")
    
    successful_comments = 0

    # 3. Iterate profiles and comment on their posts
    for prof in profile_details:
        if successful_comments >= limit:
            break

        profile_url = prof["url"]
        name = prof["name"]
        headline = prof["headline"]

        logger.info(f"\n  👤 Processing profile: {name} ({profile_url})")
        logger.info(f"  💼 Headline: {headline}")

        # Check if already commented on posts from this author (or this profile) today
        try:
            cursor = conn.cursor()
            cursor.execute("SELECT id FROM ai_commented_posts WHERE author = ? AND comment_mode = 'hni_angel'", (name,))
            if cursor.fetchone():
                logger.info(f"  ⏭️ Already commented on a post from {name} in DB — skipping profile")
                continue
        except Exception as db_err:
            logger.warning(f"DB check error: {db_err}")

        # Construct recent activity posts page URL
        posts_url = f"{profile_url}/recent-activity/all/"
        logger.info(f"  🔗 Navigating to posts: {posts_url}")
        
        try:
            driver.get(posts_url)
            human_delay(3.0, 5.0)
        except Exception as get_err:
            logger.warning(f"  Failed to load posts URL: {get_err}")
            continue

        # Wait for posts to load on the activity feed page
        start = time.time()
        posts_found = False
        posts = []
        while time.time() - start < 15:
            posts = js(driver, JS_FIND_POSTS) or []
            if len(posts) >= 1:
                posts_found = True
                break
            scroll_down(driver, px=400)
            human_delay(1.5, 2.5)

        if not posts_found:
            logger.warning(f"  ⚠️ No posts found on {name}'s activity feed.")
            SEARCH_FAILURE_LOG.append({
                'task': 'Task 38: HNI Angel',
                'url': driver.current_url,
                'reason': f'No posts on activity feed of: {name}',
                'time': datetime.now().strftime('%H:%M:%S')
            })
            continue

        # Scan activity posts for an eligible one
        logger.info(f"  Found {len(posts)} posts on feed. Scanning for first eligible post...")
        candidate_post = None
        post_url = ""
        post_text = ""
        
        for post in posts[:5]:  # check top 5 recent posts
            try:
                # Get permalink
                post_url = (js(driver, JS_FIND_PERMALINK, post) or get_post_permalink_via_menu(driver, post) or "")
                if not post_url:
                    continue
                # Get text
                post_text = (js(driver, JS_FIND_TEXT, post) or "").strip()
                # Check already commented
                if already_commented(conn, post_url, post_text):
                    logger.info("  Already commented on this post — skipping")
                    continue
                # Found candidate!
                candidate_post = post
                break
            except Exception as scan_err:
                logger.warning(f"Error scanning post: {scan_err}")
                continue

        if not candidate_post:
            logger.info(f"  ⏭️ No eligible posts found for {name}.")
            SEARCH_FAILURE_LOG.append({
                'task': 'Task 38: HNI Angel',
                'url': driver.current_url,
                'reason': f'Posts exist but none eligible for: {name}',
                'time': datetime.now().strftime('%H:%M:%S')
            })
            continue

        # Let's write the comment!
        logger.info(f"  🎯 Found target post: {post_url}")
        logger.info(f"  📝 Post snippet: {post_text[:100]}...")
        
        text_for_ai = f"{post_text}\n(Author: {name}, Headline: {headline})"
        comment_text = generate_intelligent_comment(text_for_ai, mode="hni_angel", matched_acronym=None, author_name=name)
        logger.info(f"  💬 Comment generated: {comment_text}")

        # Navigate to individual post page to comment safely
        try:
            driver.get(post_url)
            human_delay(3.0, 5.0)
        except Exception as post_get_err:
            logger.warning(f"  Failed to load individual post page: {post_get_err}")
            continue

        # Find post element on post page
        post_el = None
        for sel in ['[data-urn*="activity"]', '[data-urn*="ugcPost"]', 'article', 'div[role="article"]', 'main']:
            try:
                els = driver.find_elements(By.CSS_SELECTOR, sel)
                if els:
                    post_el = els[0]
                    break
            except Exception:
                pass
        if not post_el:
            try:
                post_el = driver.find_element(By.TAG_NAME, "body")
            except Exception:
                pass

        if not open_comments(driver, post_el):
            logger.warning("  ❌ Could not open comments section on post page")
            continue
        human_delay(2.0, 3.0)

        # Split into main comment + referral note if separated by double newline
        paragraphs = [p.strip() for p in comment_text.split("\n\n") if p.strip()]
        
        # Check if author is already connected or contacted to skip the referral pitch
        skip_ref = should_skip_referral_for_author(name)
        if skip_ref:
            logger.info(f"  ℹ️ Skipping referral note for {name} (found in connections database).")

        if len(paragraphs) >= 2 and not skip_ref:
            main_comment = paragraphs[0]
            referral_comment = "\n\n".join(paragraphs[1:])
        else:
            main_comment = paragraphs[0] if paragraphs else comment_text
            referral_comment = None

        success = post_comment_to_box(driver, main_comment)
        if success:
            sec_status = "na"
            if referral_comment:
                logger.info("  ⏳ Waiting to post referral note as a separate comment...")
                human_delay(3.0, 5.0)
                if post_comment_to_box(driver, referral_comment):
                    logger.info("  🎉 Referral note posted successfully as a separate comment!")
                    sec_status = "posted"
                else:
                    logger.warning("  ⚠️ Failed to post referral note as a separate comment.")
                    sec_status = "failed"
            elif skip_ref:
                sec_status = "skipped"

            actual_recorded = main_comment if skip_ref else comment_text
            record_comment(conn, post_url, name, post_text, actual_recorded, comment_mode="hni_angel", second_comment_status=sec_status)
            successful_comments += 1
            increment_progress(1)
            logger.info(f"  🎉 Comment successfully posted on {name}'s post! ({successful_comments}/{limit})")
            beep_success()
            if successful_comments >= limit:
                break
            else:
                human_delay(BETWEEN_COMMENTS_MIN, BETWEEN_COMMENTS_MAX)
        else:
            logger.warning("  ❌ Failed to submit comment box")

    logger.info(f"  Finished direct search task. Total comments posted: {successful_comments}/{limit}")
    return successful_comments > 0


def run_task40_colleges_list_comment(driver, conn, max_comments=None):
    """
    Task 40: AI Comment on posts of randomly selected college accounts.
    """
    logger.info("\n" + "=" * 60)
    logger.info("🏫 TASK 40: AI Comment on College Accounts (Colleges List)")
    logger.info("=" * 60)
    log_current_progress()

    # Load / save config
    import json
    config_path = os.path.join(os.path.dirname(COLLEGES_DB), "colleges_list_config.json")
    colleges_limit = 2
    comments_per_college = 1

    try:
        if os.path.exists(config_path):
            with open(config_path, "r", encoding="utf-8") as f:
                config = json.load(f)
                colleges_limit = config.get("colleges_limit", 2)
                comments_per_college = config.get("comments_per_college", 1)
                logger.info(f"  Loaded colleges config: colleges_limit={colleges_limit}, comments_per_college={comments_per_college}")
        else:
            config = {
                "colleges_limit": 2,
                "comments_per_college": 1
            }
            with open(config_path, "w", encoding="utf-8") as f:
                json.dump(config, f, indent=4)
            logger.info(f"  Created default colleges config at {config_path}")
    except Exception as err:
        logger.warning(f"Error loading/creating colleges config: {err}")

    # Connect to COLLEGES_DB to get list of college URLs
    college_urls = []
    try:
        import sqlite3
        conn_colleges = sqlite3.connect(COLLEGES_DB)
        cursor_colleges = conn_colleges.cursor()
        cursor_colleges.execute("SELECT url FROM colleges WHERE exclude IS NULL OR exclude = 0")
        rows = cursor_colleges.fetchall()
        college_urls = [r[0] for r in rows if r[0]]
        conn_colleges.close()
    except Exception as err:
        logger.error(f"❌ Failed to query colleges database: {err}")
        return False

    if not college_urls:
        logger.warning("⚠️ No college URLs found in colleges database.")
        return False

    logger.info(f"  Found {len(college_urls)} total college URLs in database.")

    # Pick random colleges
    selected_colleges = random.sample(college_urls, min(len(college_urls), colleges_limit))
    logger.info(f"  🎲 Randomly selected {len(selected_colleges)} college(s) to process: {selected_colleges}")

    successful_colleges = 0
    for college_url in selected_colleges:
        # Construct the posts page URL
        posts_url = college_url.rstrip("/") + "/posts/"
        logger.info(f"\n🏫 Processing College: {college_url}")
        logger.info(f"  🔗 Posts URL: {posts_url}")

        try:
            # We call run_task1_comment to comment on the recent posts of this college
            # We pass comments_per_college as the limit
            success = run_task1_comment(
                driver,
                conn,
                search_url_override=posts_url,
                task_label=f"🏫 College post comment loop for: {college_url.split('/school/')[-1]}",
                comment_mode="school_directory",
                max_comments=comments_per_college
            )
            if success:
                successful_colleges += 1
                logger.info(f"  ✅ Commented successfully for college: {college_url}")
            else:
                logger.warning(f"  ⚠️ Could not post comment for college: {college_url}")
        except ZeroPostsException:
            logger.warning(f"  🚫 College has 0 posts. Flagging to exclude next time: {college_url}")
            try:
                conn_colleges = sqlite3.connect(COLLEGES_DB)
                conn_colleges.execute("UPDATE colleges SET exclude = 1 WHERE url = ?", (college_url,))
                conn_colleges.commit()
                conn_colleges.close()
            except Exception as db_err:
                logger.error(f"  ❌ Error updating college exclude flag in DB: {db_err}")
        except Exception as err:
            logger.error(f"  ❌ Error processing college {college_url}: {err}")

    logger.info(f"\n🏫 Finished Task 40. Successful colleges: {successful_colleges}/{len(selected_colleges)}")
    return successful_colleges > 0


def run_task6_tpo_comment(driver, conn, max_comments=None):
    """
    Task 6: TPO Comment by searching people directly.
    """
    logger.info("\n" + "=" * 60)
    logger.info("🎓 TASK 6: AI Comment on TPO Posts (Direct People Search)")
    logger.info("=" * 60)
    log_current_progress()

    limit = max_comments if max_comments is not None else get_task_subtask_limit("Task 6: AI Comment (TPO)")
    
    search_urls = [
        "https://www.linkedin.com/search/results/people/?keywords=TPO%20College&origin=GLOBAL_SEARCH_HEADER",
        "https://www.linkedin.com/search/results/people/?keywords=TPO%20Institute&origin=GLOBAL_SEARCH_HEADER"
    ]
    # Pick a random one or alternate
    base_search_url = random.choice(search_urls)
    
    successful_comments = 0
    page_num = 1
    max_pages = 4  # safety cap
    
    while successful_comments < limit and page_num <= max_pages:
        search_url = f"{base_search_url}&page={page_num}"
        logger.info(f"  🔍 Opening search page {page_num}: {search_url}")
        open_new_tab(driver, search_url)
        human_delay(3.5, 5.0)

        cur = driver.current_url.lower()
        if any(x in cur for x in ["login", "authwall", "signup", "checkpoint"]):
            logger.error("❌ Not logged in")
            return "not_logged_in"

        # Wait for cards to load
        start_time = time.time()
        cards_found = False
        cards = []
        card_selectors = [
            "li.reusable-search__result-container",
            ".reusable-search__result-container",
            "li.entity-result",
            ".entity-result",
            "div[role='listitem']",
            "[role='listitem']"
        ]

        selected_selector = ""
        while time.time() - start_time < 15:
            for sel in card_selectors:
                found_els = driver.find_elements(By.CSS_SELECTOR, sel)
                valid_cards = []
                for el in found_els:
                    try:
                        links = el.find_elements(By.TAG_NAME, "a")
                        has_profile = any("/in/" in (l.get_attribute("href") or "") for l in links)
                        if has_profile:
                            valid_cards.append(el)
                    except Exception:
                        pass
                if len(valid_cards) >= 1:
                    cards = valid_cards
                    cards_found = True
                    selected_selector = sel
                    break
            if cards_found:
                break
            scroll_down(driver, px=400)
            human_delay(1.0, 2.0)

        if not cards_found:
            logger.warning(f"⚠️ No search result cards found on page {page_num}.")
            break

        logger.info(f"  Found {len(cards)} search results on page {page_num}.")
        
        # Extract profiles from page
        page_profiles = []
        for card in cards:
            try:
                links = card.find_elements(By.TAG_NAME, "a")
                profile_url = ""
                name = ""
                for l in links:
                    href = l.get_attribute("href") or ""
                    if "/in/" in href:
                        clean_url = href.split('?')[0].rstrip('/')
                        username_part = clean_url.split('/in/')[-1]
                        if '/' not in username_part and len(username_part) > 2:
                            profile_url = clean_url
                            name = (l.get_attribute("textContent") or "").strip()
                            if name:
                                name = name.split('\n')[0].strip()
                                name = re.sub(r'\s*\.\s*(?:2nd|3rd\+).*', '', name, flags=re.IGNORECASE)
                            break
                
                if not profile_url:
                    continue

                # Extract headline
                paras = card.find_elements(By.TAG_NAME, "p")
                headline = ""
                if len(paras) >= 2:
                    headline = (paras[1].get_attribute("textContent") or "").strip()
                if not headline:
                    subtitle_els = card.find_elements(By.CSS_SELECTOR, ".entity-result__primary-subtitle")
                    headline = (subtitle_els[0].get_attribute("textContent") or "").strip() if subtitle_els else ""

                if not name:
                    name = profile_url.split('/')[-1].replace('-', ' ').title()

                page_profiles.append({
                    "url": profile_url,
                    "name": name,
                    "headline": headline
                })
            except Exception as e:
                logger.warning(f"Error parsing search result card: {e}")

        if not page_profiles:
            logger.info("  No profiles extracted from page. Stopping search.")
            break

        logger.info(f"  Extracted {len(page_profiles)} target profiles from page {page_num}.")

        # Iterate profiles and comment on their posts
        for prof in page_profiles:
            if successful_comments >= limit:
                break

            profile_url = prof["url"]
            name = prof["name"]
            headline = prof["headline"]

            logger.info(f"\n  👤 Processing TPO profile: {name} ({profile_url})")
            logger.info(f"  💼 Headline: {headline}")

            # Check if already commented on posts from this author in TPO mode
            try:
                cursor = conn.cursor()
                cursor.execute("SELECT id FROM ai_commented_posts WHERE author = ? AND comment_mode = 'tpo'", (name,))
                if cursor.fetchone():
                    logger.info(f"  ⏭️ Already commented on a post from {name} in TPO DB — skipping profile")
                    continue
            except Exception as db_err:
                logger.warning(f"DB check error: {db_err}")

            # Construct recent activity posts page URL
            posts_url = f"{profile_url}/recent-activity/all/"
            logger.info(f"  🔗 Navigating to posts: {posts_url}")
            
            try:
                driver.get(posts_url)
                human_delay(3.0, 5.0)
            except Exception as get_err:
                logger.warning(f"  Failed to load posts URL: {get_err}")
                continue

            # Wait for posts to load on the activity feed page
            start = time.time()
            posts_found = False
            posts = []
            while time.time() - start < 15:
                posts = js(driver, JS_FIND_POSTS) or []
                if len(posts) >= 1:
                    posts_found = True
                    break
                scroll_down(driver, px=400)
                human_delay(1.5, 2.5)

            if not posts_found:
                logger.warning(f"  ⚠️ No posts found on {name}'s activity feed.")
                SEARCH_FAILURE_LOG.append({
                    'task': 'Task 6: TPO',
                    'url': driver.current_url,
                    'reason': f'No posts on activity feed of: {name}',
                    'time': datetime.now().strftime('%H:%M:%S')
                })
                continue

            # Scan activity posts for an eligible one
            logger.info(f"  Found {len(posts)} posts on feed. Scanning for first eligible post...")
            candidate_post = None
            post_url = ""
            post_text = ""
            
            for post in posts[:5]:  # check top 5 recent posts
                try:
                    # Get permalink
                    post_url = (js(driver, JS_FIND_PERMALINK, post) or get_post_permalink_via_menu(driver, post) or "")
                    if not post_url:
                        continue
                    # Get text
                    post_text = (js(driver, JS_FIND_TEXT, post) or "").strip()
                    # Check already commented
                    if already_commented(conn, post_url, post_text):
                        logger.info("  Already commented on this post — skipping")
                        continue
                    # Found candidate!
                    candidate_post = post
                    break
                except Exception as scan_err:
                    logger.warning(f"Error scanning post: {scan_err}")
                    continue

            if not candidate_post:
                logger.info(f"  ⏭️ No eligible posts found for {name}.")
                SEARCH_FAILURE_LOG.append({
                    'task': 'Task 6: TPO',
                    'url': driver.current_url,
                    'reason': f'Posts exist but none eligible for: {name}',
                    'time': datetime.now().strftime('%H:%M:%S')
                })
                continue

            # Let's write the comment!
            logger.info(f"  🎯 Found target post: {post_url}")
            logger.info(f"  📝 Post snippet: {post_text[:100]}...")
            
            # Detect acronym/institute if headline has IIT/NIT/etc.
            matched_acronym = None
            headline_upper = headline.upper()
            for acr in _TPO_PRIORITY_INSTITUTES:
                if acr in headline_upper:
                    matched_acronym = acr
                    logger.info(f"  🏫 Matched priority institute: {matched_acronym}")
                    break

            text_for_ai = f"{post_text}\n(Author: {name}, Headline: {headline})"
            comment_text = generate_intelligent_comment(text_for_ai, mode="tpo", matched_acronym=matched_acronym, author_name=name)
            logger.info(f"  💬 Comment generated: {comment_text}")

            # Navigate to individual post page to comment safely
            try:
                driver.get(post_url)
                human_delay(3.0, 5.0)
            except Exception as post_get_err:
                logger.warning(f"  Failed to load individual post page: {post_get_err}")
                continue

            # Find post element on post page
            post_el = None
            for sel in ['[data-urn*="activity"]', '[data-urn*="ugcPost"]', 'article', 'div[role="article"]', 'main']:
                try:
                    els = driver.find_elements(By.CSS_SELECTOR, sel)
                    if els:
                        post_el = els[0]
                        break
                except Exception:
                    pass
            if not post_el:
                try:
                    post_el = driver.find_element(By.TAG_NAME, "body")
                except Exception:
                    pass

            if not open_comments(driver, post_el):
                logger.warning("  ❌ Could not open comments section on post page")
                continue
            human_delay(2.0, 3.0)

            success = post_comment_to_box(driver, comment_text)
            if success:
                record_comment(conn, post_url, name, post_text, comment_text, comment_mode="tpo", second_comment_status="na")
                successful_comments += 1
                increment_progress(1)
                logger.info(f"  🎉 Comment successfully posted on {name}'s post! ({successful_comments}/{limit})")
                beep_success()
                if successful_comments >= limit:
                    break
                else:
                    human_delay(BETWEEN_COMMENTS_MIN, BETWEEN_COMMENTS_MAX)
            else:
                logger.warning("  ❌ Failed to submit comment box")

        page_num += 1

    logger.info(f"  Finished TPO direct search task. Total comments posted: {successful_comments}/{limit}")
    return successful_comments > 0


    logger.info(f"  Finished TPO direct search task. Total comments posted: {successful_comments}/{limit}")
    return successful_comments > 0


def run_task34_placement_coordinator_comment(driver, conn, max_comments=None):
    """
    Task 34: Placement Coordinator Comment by searching people directly.
    """
    logger.info("\n" + "=" * 60)
    logger.info("💼 TASK 34: AI Comment on Placement Coordinators (Direct People Search)")
    logger.info("=" * 60)
    log_current_progress()

    limit = max_comments if max_comments is not None else get_task_subtask_limit("Task 34: AI Comment (Placement Coordinators)")
    
    search_urls = [
        "https://www.linkedin.com/search/results/people/?keywords=Placement%20Coordinator&origin=GLOBAL_SEARCH_HEADER",
        "https://www.linkedin.com/search/results/people/?keywords=Placement%20Executive&origin=GLOBAL_SEARCH_HEADER"
    ]
    # Pick a random one or alternate
    base_search_url = random.choice(search_urls)
    
    successful_comments = 0
    page_num = 1
    max_pages = 4  # safety cap
    
    while successful_comments < limit and page_num <= max_pages:
        search_url = f"{base_search_url}&page={page_num}"
        logger.info(f"  🔍 Opening search page {page_num}: {search_url}")
        open_new_tab(driver, search_url)
        human_delay(3.5, 5.0)

        cur = driver.current_url.lower()
        if any(x in cur for x in ["login", "authwall", "signup", "checkpoint"]):
            logger.error("❌ Not logged in")
            return "not_logged_in"

        # Wait for cards to load
        start_time = time.time()
        cards_found = False
        cards = []
        card_selectors = [
            "li.reusable-search__result-container",
            ".reusable-search__result-container",
            "li.entity-result",
            ".entity-result",
            "div[role='listitem']",
            "[role='listitem']"
        ]

        selected_selector = ""
        while time.time() - start_time < 15:
            for sel in card_selectors:
                found_els = driver.find_elements(By.CSS_SELECTOR, sel)
                valid_cards = []
                for el in found_els:
                    try:
                        links = el.find_elements(By.TAG_NAME, "a")
                        has_profile = any("/in/" in (l.get_attribute("href") or "") for l in links)
                        if has_profile:
                            valid_cards.append(el)
                    except Exception:
                        pass
                if len(valid_cards) >= 1:
                    cards = valid_cards
                    cards_found = True
                    selected_selector = sel
                    break
            if cards_found:
                break
            scroll_down(driver, px=400)
            human_delay(1.0, 2.0)

        if not cards_found:
            logger.warning(f"⚠️ No search result cards found on page {page_num}.")
            break

        logger.info(f"  Found {len(cards)} search results on page {page_num}.")
        
        # Extract profiles from page
        page_profiles = []
        for card in cards:
            try:
                links = card.find_elements(By.TAG_NAME, "a")
                profile_url = ""
                name = ""
                is_first_degree = False
                for l in links:
                    href = l.get_attribute("href") or ""
                    if "/in/" in href:
                        clean_url = href.split('?')[0].rstrip('/')
                        username_part = clean_url.split('/in/')[-1]
                        if '/' not in username_part and len(username_part) > 2:
                            profile_url = clean_url
                            raw_name_text = (l.get_attribute("textContent") or "").strip()
                            if "1st" in raw_name_text or "· 1st" in (card.text or ""):
                                is_first_degree = True
                            if raw_name_text:
                                name = raw_name_text.split('\n')[0].strip()
                                name = re.sub(r'\s*[\u00b7\u2022\.\-]\s*(?:1st|2nd|3rd\+).*', '', name, flags=re.IGNORECASE)
                            break
                
                if not profile_url:
                    continue

                # Extract headline
                paras = card.find_elements(By.TAG_NAME, "p")
                headline = ""
                if len(paras) >= 2:
                    headline = (paras[1].get_attribute("textContent") or "").strip()
                if not headline:
                    subtitle_els = card.find_elements(By.CSS_SELECTOR, ".entity-result__primary-subtitle")
                    headline = (subtitle_els[0].get_attribute("textContent") or "").strip() if subtitle_els else ""

                if not name:
                    name = profile_url.split('/')[-1].replace('-', ' ').title()

                page_profiles.append({
                    "url": profile_url,
                    "name": name,
                    "headline": headline,
                    "is_first_degree": is_first_degree
                })
            except Exception as e:
                logger.warning(f"Error parsing search result card: {e}")

        if not page_profiles:
            logger.info("  No profiles extracted from page. Stopping search.")
            break

        logger.info(f"  Extracted {len(page_profiles)} target profiles from page {page_num}.")

        # Iterate profiles and comment on their posts
        for prof in page_profiles:
            if successful_comments >= limit:
                break

            profile_url = prof["url"]
            name = prof["name"]
            headline = prof["headline"]
            is_first_degree = prof.get("is_first_degree", False)

            logger.info(f"\n  👤 Processing Placement Coordinator profile: {name} ({profile_url})")
            logger.info(f"  💼 Headline: {headline}")
            logger.info(f"  🤝 Connection status: {'1st degree' if is_first_degree else 'Not 1st degree'}")

            # Check if this placement coordinator has been contacted or is connected
            skip_referral = False
            try:
                import sqlite3
                conn_temp = sqlite3.connect(CONNECTIONS_DB)
                cursor_temp = conn_temp.cursor()
                cursor_temp.execute("SELECT id, message FROM sent_connections WHERE name = ?", (name,))
                db_row = cursor_temp.fetchone()
                
                if db_row:
                    skip_referral = True
                    logger.info(f"  ℹ️ Found {name} in sent_connections database (Message/Status: {db_row[1]}). Referral pitch will be skipped.")
                
                # If they are a 1st degree connection but not in DB, add them to keep a record in the database
                if is_first_degree:
                    skip_referral = True
                    if not db_row:
                        cursor_temp.execute(
                            "INSERT INTO sent_connections (name, headline, message) VALUES (?, ?, ?)",
                            (name, headline, "[Already connected on network]")
                        )
                        conn_temp.commit()
                        logger.info(f"  📥 Recorded 1st degree connection for {name} in connections DB.")
                
                conn_temp.close()
            except Exception as conn_db_err:
                logger.warning(f"Error querying/updating connections DB: {conn_db_err}")

            # Check if already commented on posts from this author in placement_coordinator mode
            try:
                cursor = conn.cursor()
                cursor.execute("SELECT id FROM ai_commented_posts WHERE author = ? AND comment_mode = 'placement_coordinator'", (name,))
                if cursor.fetchone():
                    logger.info(f"  ⏭️ Already commented on a post from {name} in placement DB — skipping profile")
                    continue
            except Exception as db_err:
                logger.warning(f"DB check error: {db_err}")

            # Construct recent activity posts page URL
            posts_url = f"{profile_url}/recent-activity/all/"
            logger.info(f"  🔗 Navigating to posts: {posts_url}")
            
            try:
                driver.get(posts_url)
                human_delay(3.0, 5.0)
            except Exception as get_err:
                logger.warning(f"  Failed to load posts URL: {get_err}")
                continue

            # Wait for posts to load on the activity feed page
            start = time.time()
            posts_found = False
            posts = []
            while time.time() - start < 15:
                posts = js(driver, JS_FIND_POSTS) or []
                if len(posts) >= 1:
                    posts_found = True
                    break
                scroll_down(driver, px=400)
                human_delay(1.5, 2.5)

            if not posts_found:
                logger.warning(f"  ⚠️ No posts found on {name}'s activity feed.")
                SEARCH_FAILURE_LOG.append({
                    'task': 'Task 34: Placement Coordinators',
                    'url': driver.current_url,
                    'reason': f'No posts on activity feed of: {name}',
                    'time': datetime.now().strftime('%H:%M:%S')
                })
                continue

            # Scan activity posts for an eligible one
            logger.info(f"  Found {len(posts)} posts on feed. Scanning for first eligible post...")
            candidate_post = None
            post_url = ""
            post_text = ""
            
            for post in posts[:5]:  # check top 5 recent posts
                try:
                    # Get permalink
                    post_url = (js(driver, JS_FIND_PERMALINK, post) or get_post_permalink_via_menu(driver, post) or "")
                    if not post_url:
                        continue
                    # Get text
                    post_text = (js(driver, JS_FIND_TEXT, post) or "").strip()
                    # Check already commented
                    if already_commented(conn, post_url, post_text):
                        logger.info("  Already commented on this post — skipping")
                        continue
                    # Found candidate!
                    candidate_post = post
                    break
                except Exception as scan_err:
                    logger.warning(f"Error scanning post: {scan_err}")
                    continue

            if not candidate_post:
                logger.info(f"  ⏭️ No eligible posts found for {name}.")
                SEARCH_FAILURE_LOG.append({
                    'task': 'Task 34: Placement Coordinators',
                    'url': driver.current_url,
                    'reason': f'Posts exist but none eligible for: {name}',
                    'time': datetime.now().strftime('%H:%M:%S')
                })
                continue

            # Let's write the comment!
            logger.info(f"  🎯 Found target post: {post_url}")
            logger.info(f"  📝 Post snippet: {post_text[:100]}...")
            
            text_for_ai = f"{post_text}\n(Author: {name}, Headline: {headline})"
            comment_text = generate_intelligent_comment(text_for_ai, mode="placement_coordinator", matched_acronym=None, author_name=name)
            logger.info(f"  💬 Comment generated: {comment_text}")

            # Navigate to individual post page to comment safely
            try:
                driver.get(post_url)
                human_delay(3.0, 5.0)
            except Exception as post_get_err:
                logger.warning(f"  Failed to load individual post page: {post_get_err}")
                continue

            # Find post element on post page
            post_el = None
            for sel in ['[data-urn*="activity"]', '[data-urn*="ugcPost"]', 'article', 'div[role="article"]', 'main']:
                try:
                    els = driver.find_elements(By.CSS_SELECTOR, sel)
                    if els:
                        post_el = els[0]
                        break
                except Exception:
                    pass
            if not post_el:
                try:
                    post_el = driver.find_element(By.TAG_NAME, "body")
                except Exception:
                    pass

            if not open_comments(driver, post_el):
                logger.warning("  ❌ Could not open comments section on post page")
                continue
            human_delay(2.0, 3.0)

            # Split comment_text into main comment and PlacementHub note if it has double newlines
            paragraphs = [p.strip() for p in comment_text.split("\n\n") if p.strip()]
            if len(paragraphs) >= 2 and not skip_referral:
                main_comment = paragraphs[0]
                referral_comment = "\n\n".join(paragraphs[1:])
            else:
                main_comment = paragraphs[0] if paragraphs else comment_text
                referral_comment = None

            success = post_comment_to_box(driver, main_comment)
            if success:
                sec_status = "na"
                if referral_comment:
                    logger.info("  ⏳ Waiting to post PlacementHub note as a separate comment...")
                    human_delay(3.0, 5.0)
                    if post_comment_to_box(driver, referral_comment):
                        logger.info("  🎉 PlacementHub note posted successfully as a separate comment!")
                        sec_status = "posted"
                    else:
                        logger.warning("  ⚠️ Failed to post PlacementHub note as a separate comment.")
                        sec_status = "failed"
                elif skip_referral:
                    sec_status = "skipped"

                actual_recorded_comment = main_comment if skip_referral else comment_text
                record_comment(conn, post_url, name, post_text, actual_recorded_comment, comment_mode="placement_coordinator", second_comment_status=sec_status)
                successful_comments += 1
                increment_progress(1)
                logger.info(f"  🎉 Comment successfully posted on {name}'s post! ({successful_comments}/{limit})")
                beep_success()
                if successful_comments >= limit:
                    break
                else:
                    human_delay(BETWEEN_COMMENTS_MIN, BETWEEN_COMMENTS_MAX)
            else:
                logger.warning("  ❌ Failed to submit comment box")

        page_num += 1

    logger.info(f"  Finished Placement Coordinator direct search task. Total comments posted: {successful_comments}/{limit}")
    return successful_comments > 0


# ==================== TASK 2: CONGRATULATE ====================

def post_congratulations_t2(driver, comment_text):
    """
    Post a congratulatory comment using the robust approach from the standalone script:
    - execCommand('insertText') for reliable typing in LinkedIn's Quill editor
    - Walks up DOM to find the comment form container
    - Searches for submit button INSIDE that container to avoid clicking the wrong button
    - 4 fallback submit strategies
    """
    try:
        # --- Find the comment box ---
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
        driver.execute_script("arguments[0].scrollIntoView(true);", comment_box)
        human_delay(0.5, 1.0)

        # --- Type via execCommand (most reliable for LinkedIn Quill editor) ---
        driver.execute_script("arguments[0].click(); arguments[0].focus();", comment_box)
        human_delay(0.5, 1.0)
        driver.execute_script(
            "arguments[0].focus(); document.execCommand('insertText', false, arguments[1]);",
            comment_box, comment_text
        )
        human_delay(1.0, 1.5)

        # Verify text was entered
        cur_text = (comment_box.text or comment_box.get_attribute("textContent") or "").strip()
        if len(cur_text) < 5:
            # Fallback: clipboard paste
            logger.info("  execCommand produced no text — trying clipboard paste")
            if _write_clipboard(comment_text):
                ActionChains(driver).key_down(Keys.CONTROL).send_keys('v').key_up(Keys.CONTROL).perform()
                human_delay(1.0, 1.5)

        # --- Fire React events to enable the submit button ---
        driver.execute_script("""
            let box = arguments[0];
            box.dispatchEvent(new InputEvent('input',  { bubbles: true, data: box.textContent }));
            box.dispatchEvent(new Event('change', { bubbles: true }));
            box.dispatchEvent(new KeyboardEvent('keyup', { bubbles: true }));
        """, comment_box)
        human_delay(3.0, 4.0)

        # --- Walk up DOM to find the comment form container ---
        form_container = driver.execute_script("""
            const box = arguments[0];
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
                if (el.querySelectorAll('button').length >= 1 &&
                    el.querySelectorAll('div[contenteditable]').length >= 1) {
                    return el;
                }
            }
            return null;
        """, comment_box)
        logger.info(f"  Comment form container found: {form_container is not None}")

        posted = False

        # --- Strategy 1: artdeco-button--primary INSIDE the comment form ---
        if form_container:
            primary_btns = form_container.find_elements(By.CSS_SELECTOR, "button.artdeco-button--primary")
        else:
            primary_btns = driver.find_elements(By.CSS_SELECTOR, "button.artdeco-button--primary")

        logger.info(f"  Found {len(primary_btns)} primary button(s)")
        for btn in primary_btns:
            if not btn.is_displayed():
                continue
            btn_text = (btn.text or "").strip()
            disabled = btn.get_attribute("disabled")
            logger.info(f"  Primary btn: '{btn_text}' disabled={disabled}")
            if disabled:
                driver.execute_script(
                    "arguments[0].removeAttribute('disabled');"
                    "arguments[0].removeAttribute('aria-disabled');", btn)
                human_delay(0.5, 0.8)
            try:
                driver.execute_script("arguments[0].scrollIntoView({block:'center'});", btn)
                human_delay(0.5, 0.8)
                driver.execute_script("arguments[0].click();", btn)
                logger.info(f"  Clicked primary submit button: '{btn_text}'")
                posted = True
                break
            except Exception:
                try:
                    ActionChains(driver).move_to_element(btn).click().perform()
                    logger.info(f"  Clicked primary submit button (ActionChains)")
                    posted = True
                    break
                except Exception:
                    pass

        # --- Strategy 2: text-based button search INSIDE the form ---
        if not posted:
            logger.info("  Trying text-based button search inside comment form...")
            all_btns = form_container.find_elements(By.TAG_NAME, "button") if form_container                        else driver.find_elements(By.TAG_NAME, "button")
            for btn in all_btns:
                t    = (btn.text or "").strip().lower()
                aria = (btn.get_attribute("aria-label") or "").lower()
                if t not in ("comment", "post", "post comment") and "post comment" not in aria:
                    continue
                if not btn.is_displayed():
                    continue
                if form_container is None:
                    btn_y = btn.location.get('y', 0)
                    box_y = comment_box.location.get('y', 0)
                    if abs(btn_y - box_y) > 250:
                        continue
                disabled = btn.get_attribute("disabled")
                if disabled:
                    driver.execute_script("arguments[0].removeAttribute('disabled');", btn)
                    human_delay(0.3, 0.5)
                try:
                    driver.execute_script("arguments[0].scrollIntoView({block:'center'});", btn)
                    human_delay(0.5, 0.8)
                    driver.execute_script("arguments[0].click();", btn)
                    logger.info(f"  Clicked submit button by text: '{t}'")
                    posted = True
                    break
                except Exception:
                    pass

        # --- Strategy 3: Enter key ---
        if not posted:
            try:
                logger.info("  Trying Enter key to submit...")
                comment_box.click()
                human_delay(0.3, 0.5)
                comment_box.send_keys(Keys.ENTER)
                logger.info("  Submitted via Enter")
                posted = True
            except Exception:
                pass

        # --- Strategy 4: Ctrl+Enter ---
        if not posted:
            try:
                logger.info("  Trying Ctrl+Enter to submit...")
                comment_box.send_keys(Keys.CONTROL, Keys.ENTER)
                logger.info("  Submitted via Ctrl+Enter")
                posted = True
            except Exception:
                pass

        if posted:
            human_delay(4.0, 5.0)
            # Verify comment box is gone (text cleared = submitted)
            try:
                final = (comment_box.text or comment_box.get_attribute("textContent") or "").strip()
                if len(final) > 5:
                    logger.warning("  Comment box still has text — submission may have failed")
                    return False
            except Exception:
                pass  # element may be detached = modal closed = success
            speak_text("Congratulations posted.")
            return True

        logger.warning("  Could not submit comment")
        return False

    except Exception as e:
        logger.error(f"post_congratulations_t2 error: {e}")
        return False


def find_shadow_element(driver, parent_element, css_selector, text_contains=None):
    try:
        js_find = """
            var parent = arguments[0];
            var root = parent ? parent.shadowRoot : null;
            if (!root) return null;
            var els = root.querySelectorAll(arguments[1]);
            var matchText = arguments[2];
            if (matchText) {
                matchText = matchText.toLowerCase();
                for (var i = 0; i < els.length; i++) {
                    var txt = (els[i].textContent || '').trim().toLowerCase();
                    if (txt.indexOf(matchText) !== -1) {
                        return els[i];
                    }
                }
                return null;
            }
            return els.length > 0 ? els[0] : null;
        """
        return driver.execute_script(js_find, parent_element, css_selector, text_contains)
    except Exception:
        return None


def run_task32_connect(driver, conn):
    """
    Task 32: Propose connection to a Placement Coordinator from IIT.
    """
    import re
    import json
    # Check daily connection invitation limit (safety limit of 8 per day)
    today_sent_count = 0
    MAX_INVITES_PER_DAY = 16
    try:
        c = conn.cursor()
        c.execute("""
            SELECT COUNT(*) FROM sent_connections 
            WHERE strftime('%Y-%m-%d', sent_at) = strftime('%Y-%m-%d', 'now')
        """)
        today_sent_count = c.fetchone()[0]
        logger.info(f"  📊 Total connection requests sent today: {today_sent_count}/{MAX_INVITES_PER_DAY}")
    except Exception as db_err:
        logger.warning(f"Error querying daily count from DB: {db_err}")

    if today_sent_count >= MAX_INVITES_PER_DAY:
        msg = f"⚠️ Daily connection invitation limit of {MAX_INVITES_PER_DAY} reached for today!"
        logger.warning(f"  {msg}")
        speak_text("LinkedIn daily connection limit reached.")
        return True

    # Search URL - Neutral search for any placement coordinators (2nd degree)
    search_url = "https://www.linkedin.com/search/results/people/?keywords=placement%20coordinator&origin=FACETED_SEARCH&network=%5B%22S%22%5D"
    open_new_tab(driver, search_url)
    human_delay(3.0, 5.0)

    cur = driver.current_url.lower()
    if any(x in cur for x in ["login", "authwall", "signup", "checkpoint"]):
        logger.error("❌ Not logged in")
        return "not_logged_in"

    log_page_diagnostic(driver)

    # Wait for search results/cards to load
    start_time = time.time()
    cards_found = False
    cards = []
    card_selectors = [
        "div[role='listitem']",
        "[role='listitem']",
        "li.reusable-search__result-container",
        ".reusable-search__result-container",
        "li.entity-result",
        ".entity-result",
        ".entity-result__item",
        "[data-chameleon-result-urn]",
        "[componentkey*='SearchResults_']"
    ]
    
    selected_selector = ""
    while time.time() - start_time < 15:
        for sel in card_selectors:
            found_els = driver.find_elements(By.CSS_SELECTOR, sel)
            valid_cards = []
            for el in found_els:
                try:
                    links = el.find_elements(By.TAG_NAME, "a")
                    has_profile = any("/in/" in (l.get_attribute("href") or "") for l in links)
                    if has_profile:
                        valid_cards.append(el)
                except Exception:
                    pass
            if len(valid_cards) >= 1:
                cards = valid_cards
                cards_found = True
                selected_selector = sel
                break
        if cards_found:
            break
        scroll_down(driver, px=400)
        human_delay(1.0, 2.0)

    if not cards_found:
        logger.warning("⚠️ No search result cards found")
        try:
            diag_html = os.path.join(LOG_DIR, "task32_search_failure.html")
            with open(diag_html, "w", encoding="utf-8", errors="ignore") as f:
                f.write(driver.page_source)
            diag_png = os.path.join(LOG_DIR, "task32_search_failure.png")
            driver.save_screenshot(diag_png)
            logger.info(f"  📸 Saved failure diagnostic HTML: {diag_html}")
            logger.info(f"  📸 Saved failure diagnostic screenshot: {diag_png}")
        except Exception as diag_err:
            logger.debug(f"Failed to save search failure diagnostics: {diag_err}")
        return False

    # Scan cards for all eligible candidates (name + connect btn + not already sent)
    logger.info(f"  Found {len(cards)} search results on page using selector '{selected_selector}'.")
    candidates = []  # list of (card, name, headline, connect_btn_elem)

    for card in cards:
        try:
            # Connect button can be <button> or <a>
            clickables = card.find_elements(By.XPATH, ".//button | .//a")
            card_connect_btn = None
            for elem in clickables:
                elem_text = (elem.get_attribute("textContent") or "").strip()
                if "connect" in elem_text.lower() and len(elem_text) < 20:
                    card_connect_btn = elem
                    break
            if not card_connect_btn:
                continue

            # Extract name: Look for profile links containing /in/
            links = card.find_elements(By.TAG_NAME, "a")
            profile_links = []
            for l in links:
                href = l.get_attribute("href") or ""
                if "/in/" in href:
                    profile_links.append(l)

            clean_name = ""
            if len(profile_links) >= 2:
                clean_name = (profile_links[1].get_attribute("textContent") or "").strip()

            if not clean_name and profile_links:
                full_name = (profile_links[0].get_attribute("textContent") or "").strip()
                name_lines = full_name.split('\n')
                clean_name = name_lines[0].strip()
                clean_name = re.sub(r'\s*\.\s*(?:2nd|3rd\+).*', '', clean_name, flags=re.IGNORECASE)

            if not clean_name:
                paras = card.find_elements(By.TAG_NAME, "p")
                if paras:
                    first_para = (paras[0].get_attribute("textContent") or "").strip()
                    clean_name = re.split(r'\s*[\u00b7\u2022]\s*|\s{2,}', first_para)[0].strip()

            if not clean_name:
                continue

            # Extract headline
            paras = card.find_elements(By.TAG_NAME, "p")
            headline = ""
            if len(paras) >= 2:
                headline = (paras[1].get_attribute("textContent") or "").strip()
            if not headline:
                subtitle_els = card.find_elements(By.CSS_SELECTOR, ".entity-result__primary-subtitle")
                headline = (subtitle_els[0].get_attribute("textContent") or "").strip() if subtitle_els else ""

            # Check if already sent
            c = conn.cursor()
            c.execute("SELECT id FROM sent_connections WHERE name = ? OR headline = ?", (clean_name, headline))
            if c.fetchone():
                logger.info(f"  ⏭️ Already sent to {clean_name} — skipping")
                continue

            candidates.append((card, clean_name, headline, card_connect_btn))

        except Exception as card_err:
            logger.debug(f"Error scanning card: {card_err}")
            continue

    if not candidates:
        logger.warning("⚠️ No eligible connection candidates found on this page")
        try:
            diag_html = os.path.join(LOG_DIR, "task32_no_candidates.html")
            with open(diag_html, "w", encoding="utf-8", errors="ignore") as f:
                f.write(driver.page_source)
            diag_png = os.path.join(LOG_DIR, "task32_no_candidates.png")
            driver.save_screenshot(diag_png)
            logger.info(f"  📸 Saved diagnostic HTML: {diag_html}")
            logger.info(f"  📸 Saved diagnostic screenshot: {diag_png}")
        except Exception as diag_err:
            logger.debug(f"Failed to save no candidates diagnostics: {diag_err}")
        return False

    logger.info(f"  👥 {len(candidates)} eligible candidate(s) found — will try each until one succeeds.")
    search_page_url = driver.current_url  # remember URL to go back if needed

    # Query database to find note-based connection requests sent this month
    note_sent_count = 0
    try:
        c = conn.cursor()
        c.execute("""
            SELECT COUNT(*) FROM sent_connections 
            WHERE strftime('%Y-%m', sent_at) = strftime('%Y-%m', 'now')
              AND message NOT LIKE '[Sent without note%'
        """)
        note_sent_count = c.fetchone()[0]
        logger.info(f"  📊 Personalized connection requests sent this month: {note_sent_count}")
    except Exception as db_err:
        logger.warning(f"Error querying connection count from DB: {db_err}")

    MAX_PERSONALIZED_INVITES_PER_MONTH = 3  # LinkedIn free accounts cap custom notes at 3-5 per month
    send_with_note = (note_sent_count < MAX_PERSONALIZED_INVITES_PER_MONTH)
    if not send_with_note:
        logger.warning(f"  ⚠️ Monthly limit ({MAX_PERSONALIZED_INVITES_PER_MONTH}) reached or exceeded. Will send WITHOUT note.")

    # ---- Inner helper: attempt to send invite to one candidate -----------------
    def _attempt_send(target_name, target_headline, connect_btn):
        nonlocal send_with_note
        """
        Click the Connect button for this candidate, fill the note, and submit.
        Returns True on confirmed success, False if this candidate should be skipped.
        """
        # Default fallbacks
        first_name  = target_name.split()[0] if target_name else "there"
        role_title  = "Placement Coordinator"
        college_name = "your college"

        # Ask LLM to extract fields cleanly
        prompt = f"""You are a data extraction helper for a professional network assistant.
Given a person's name and headline from their LinkedIn profile card:
Name: {target_name}
Headline: {target_headline}

Please extract:
1. First name (properly capitalized, e.g. "Abhishek").
2. The specific placement-related role/title (e.g. "Placement Coordinator" or "Overall Placement Coordinator"). If the headline does not specify one, use "Placement Coordinator".
3. The specific college or university name (e.g. "IIT Kanpur", "BITS Pilani", "Delhi University"). If the headline does not specify one, use "your college".

Output the response in exactly this JSON format:
{{
  "name": "extracted_first_name",
  "role": "extracted_placement_role",
  "college": "extracted_college"
}}
No other text, no explanations, no markdown wrappers, just raw JSON."""

        try:
            logger.info("  🧠 Extracting profile details via NVIDIA LLM...")
            resp, _ = suite_nvidia_chat(prompt, max_tokens=100, temperature=0.1)
            match = re.search(r'\{.*?\}', resp, re.DOTALL)
            if match:
                data = json.loads(match.group(0))
                first_name   = data.get("name",    first_name).strip()
                role_title   = data.get("role",    role_title).strip()
                college_name = data.get("college", college_name).strip()
                logger.info(f"  LLM Extracted -> Name: {first_name}, Role: {role_title}, College: {college_name}")
            else:
                logger.warning("  Could not parse JSON from LLM response. Using heuristic fallback.")
        except Exception as llm_err:
            logger.warning(f"  ⚠️ LLM extraction error: {llm_err}. Using heuristic fallback.")
            # Heuristics for college name
            m_coll = re.search(r'\b(IIT\s+[a-zA-Z]+|NIT\s+[a-zA-Z]+|BITS\s+[a-zA-Z]+|IIM\s+[a-zA-Z]+)\b', target_headline, re.IGNORECASE)
            if m_coll:
                college_name = m_coll.group(1).strip()
            else:
                # Look for general college or institute pattern
                m_coll_gen = re.search(r'\b([a-zA-Z\s]+(?:University|College|Institute|School|Academy|IIT|NIT|BITS|IIM))\b', target_headline, re.IGNORECASE)
                if m_coll_gen:
                    college_name = m_coll_gen.group(1).strip()
            m_role = re.search(r'\b([a-zA-Z\s]*Placement\s+Coordinator[a-zA-Z\s]*)\b', target_headline, re.IGNORECASE)
            if m_role:
                role_title = m_role.group(1).strip()

        # Compose note — LinkedIn caps connection notes at 200 characters in the current UI.
        # Template 1: concise (fits most cases)
        note_template = f"Hi {first_name}, I'm building PlacementHub for campus placements. Would love to connect and learn from your experience as {role_title} at {college_name}. Thank you."
        if len(note_template) > 200:
            # Template 2: even shorter
            note_template = f"Hi {first_name}, I'm building PlacementHub for campus placements. I'd love to connect and learn from your role at {college_name}. Thank you."
        if len(note_template) > 200:
            # Hard truncate at 197 + ellipsis
            note_template = note_template[:197] + "..."

        logger.info(f"  ✉️ Note ({len(note_template)} chars): {note_template}")

        # Scroll connect button to center and click it
        driver.execute_script("arguments[0].scrollIntoView({block:'center'});", connect_btn)
        human_delay(0.5, 1.0)
        logger.info("  👉 Clicking Connect button...")
        try:
            connect_btn.click()
        except Exception:
            driver.execute_script("arguments[0].click();", connect_btn)
        human_delay(2.5, 4.0)

        # Locate #interop-outlet wrapper (handles Shadow DOM layout)
        outlet = None
        try:
            outlet = driver.find_element(By.ID, "interop-outlet")
        except Exception:
            pass

        # --- Check if a modal/dialog actually appeared ---
        modal_appeared = False
        try:
            if outlet:
                modal_appeared = driver.execute_script(
                    "var r=arguments[0].shadowRoot; return r ? r.querySelectorAll('button, textarea').length > 0 : false;",
                    outlet
                )
            if not modal_appeared:
                # Fallback: look for any visible dialog or modal
                modal_appeared = bool(driver.find_elements(By.XPATH,
                    "//div[@role='dialog'] | //div[contains(@class,'modal')] | //textarea"))
        except Exception:
            pass

        if not modal_appeared:
            logger.warning(f"  ⚠️ No modal appeared after clicking Connect for {target_name} — profile may not allow it. Skipping.")
            return False

        # Check if personalized invitation limit is reached before trying to personalize
        limit_reached = (not send_with_note)
        if limit_reached:
            logger.info("  👉 Personalized invites exhausted/disabled. Directing to Send without a note.")
        else:
            modal_text = ""
            try:
                if outlet:
                    modal_text = driver.execute_script("var r=arguments[0].shadowRoot; return r ? r.textContent : '';", outlet) or ""
                if not modal_text:
                    dialogs = driver.find_elements(By.XPATH, "//div[@role='dialog'] | //div[contains(@class,'modal')]")
                    if dialogs:
                        modal_text = dialogs[0].text
            except Exception as txt_err:
                logger.debug(f"Error reading modal text: {txt_err}")

            if modal_text:
                lower_text = modal_text.lower()
                if "0 personalized invitation" in lower_text or "reached your limit" in lower_text or ("remaining for this month" in lower_text and (" 0 " in lower_text or "no " in lower_text)):
                    logger.warning("  ⚠️ Personalized invitation limit reached (0 remaining).")
                    limit_reached = True
                    send_with_note = False

        # If limit reached, click "Send without a note" directly
        if limit_reached:
            send_without_btn = None
            if outlet:
                send_without_btn = driver.execute_script("""
                    var parent = arguments[0];
                    var root = parent ? parent.shadowRoot : null;
                    if (!root) return null;
                    var els = root.querySelectorAll('button');
                    for (var i = 0; i < els.length; i++) {
                        var txt = (els[i].textContent || '').trim().toLowerCase();
                        if (txt.indexOf('without') !== -1 || txt === 'send without a note') return els[i];
                    }
                    return null;
                """, outlet)
            if not send_without_btn:
                for elem in driver.find_elements(By.XPATH, "//button | //a"):
                    try:
                        txt = (elem.get_attribute("textContent") or elem.text or "").strip().lower()
                        if "without" in txt and ("send" in txt or "connect" in txt):
                            send_without_btn = elem; break
                    except Exception:
                        pass

            if send_without_btn:
                logger.info("  👉 Clicking 'Send without a note' directly due to limit...")
                try:
                    send_without_btn.click()
                except Exception:
                    driver.execute_script("arguments[0].click();", send_without_btn)
                human_delay(2.5, 4.0)
                
                # Verify closed
                popup_closed = False
                for attempt in range(10):
                    time.sleep(0.5)
                    try:
                        if outlet:
                            still_open = driver.execute_script("""
                                var r = arguments[0].shadowRoot;
                                if (!r) return false;
                                var els = r.querySelectorAll('button');
                                for (var i = 0; i < els.length; i++) {
                                    var txt = (els[i].textContent || '').toLowerCase();
                                    if (txt.indexOf('without') !== -1 || txt.indexOf('add a note') !== -1 || txt.indexOf('send invitation') !== -1) {
                                        return true;
                                    }
                                }
                                return false;
                            """, outlet)
                            if not still_open:
                                popup_closed = True; break
                        else:
                            popup_closed = len(driver.find_elements(By.XPATH, "//div[@role='dialog'] | //div[contains(@class,'modal')]")) == 0
                            if popup_closed:
                                break
                    except Exception:
                        popup_closed = True; break

                if popup_closed:
                    # Record in SQLite database
                    c = conn.cursor()
                    c.execute("INSERT INTO sent_connections (name, headline, message) VALUES (?, ?, ?)",
                              (target_name, target_headline, "[Sent without note due to limit]"))
                    conn.commit()
                    logger.info(f"  ✅ Connection request (without note due to limit) recorded in DB for {target_name}!")
                    beep_success()
                    return True
                else:
                    logger.warning("  ⚠️ Popup did not close after clicking Send without note.")

        # Click "Add a note" button (if present and limit not reached)
        note_btn_found = False
        try:
            note_btn = None
            if outlet:
                note_btn = find_shadow_element(driver, outlet, "button, a", "add a note")
            if not note_btn:
                all_buttons = driver.find_elements(By.TAG_NAME, "button")
                for btn in all_buttons:
                    if "Add a note" in btn.text:
                        note_btn = btn
                        break
            if not note_btn:
                all_links = driver.find_elements(By.TAG_NAME, "a")
                for lnk in all_links:
                    if "Add a note" in lnk.text:
                        note_btn = lnk
                        break
            if not note_btn:
                try:
                    note_btn = driver.find_element(By.XPATH, "//button[contains(., 'Add a note')] | //a[contains(., 'Add a note')]")
                except Exception:
                    pass

            if note_btn:
                logger.info("  👉 Clicking 'Add a note'...")
                try:
                    note_btn.click()
                except Exception:
                    driver.execute_script("arguments[0].click();", note_btn)
                note_btn_found = True
                human_delay(1.5, 2.5)
            else:
                logger.info("  'Add a note' button not found — checking if textarea already visible...")
        except Exception as modal_err:
            logger.debug(f"Error searching for 'Add a note': {modal_err}")

        # Find textarea
        textarea = None
        try:
            if outlet:
                textarea = find_shadow_element(driver, outlet, "textarea")
            if not textarea:
                for by, sel in [
                    (By.ID, "custom-message"),
                    (By.XPATH, "//textarea[@id='custom-message' or @name='message']"),
                    (By.TAG_NAME, "textarea"),
                    (By.XPATH, "//textarea"),
                ]:
                    try:
                        el = driver.find_element(by, sel)
                        if el.is_displayed():
                            textarea = el
                            break
                    except Exception:
                        pass
        except Exception:
            pass

        if not textarea:
            logger.warning(f"  ⚠️ Could not find note textarea for {target_name} — profile may not allow a note. Attempting fallback: send without a note...")
            # Toggle send_with_note to False so subsequent attempts in this run go straight to Send without note!
            send_with_note = False
            logger.warning("  ⚠️ Toggling send_with_note = False for subsequent attempts in this run.")

            # Try to close/dismiss any open modal (upsell or editor) first
            # Try Shadow DOM first
            try:
                if outlet:
                    dismiss_btn = driver.execute_script("""
                        var parent = arguments[0];
                        var root = parent ? parent.shadowRoot : null;
                        if (!root) return null;
                        return root.querySelector('button[aria-label="Dismiss"]') || 
                               root.querySelector('button.artdeco-modal__dismiss') || 
                               root.querySelector('button[data-test-modal-close-btn]');
                    """, outlet)
                    if dismiss_btn:
                        logger.info("  👉 Clicking dismiss button inside Shadow DOM...")
                        try:
                            dismiss_btn.click()
                        except Exception:
                            driver.execute_script("arguments[0].click();", dismiss_btn)
            except Exception as dismiss_err:
                logger.debug(f"Shadow DOM dismiss failed: {dismiss_err}")

            # Document level fallback
            try:
                dismiss_btn = driver.find_element(By.XPATH, "//button[@aria-label='Dismiss'] | //button[contains(@class,'dismiss')] | //button[@data-test-modal-close-btn]")
                logger.info("  👉 Clicking dismiss button on document level...")
                try:
                    dismiss_btn.click()
                except Exception:
                    driver.execute_script("arguments[0].click();", dismiss_btn)
            except Exception:
                pass

            human_delay(1.5, 2.5)

            # Re-click Connect button
            logger.info("  👉 Re-clicking Connect button to send without note...")
            try:
                # Re-locate the connect button for the current candidate to avoid stale element reference
                for fresh_card in driver.find_elements(By.CSS_SELECTOR, "div[role='listitem'], li.reusable-search__result-container, li.entity-result, .entity-result"):
                    try:
                        card_text = (fresh_card.get_attribute("textContent") or "").strip()
                        if target_name.split()[0].lower() in card_text.lower():
                            for elem in fresh_card.find_elements(By.XPATH, ".//button | .//a"):
                                elem_text = (elem.get_attribute("textContent") or "").strip()
                                if "connect" in elem_text.lower() and len(elem_text) < 20:
                                    connect_btn = elem
                                    break
                    except Exception:
                        pass
            except Exception as relocate_err:
                logger.debug(f"Failed to relocate connect button: {relocate_err}")

            try:
                connect_btn.click()
            except Exception:
                driver.execute_script("arguments[0].click();", connect_btn)
            human_delay(2.0, 3.0)

            # Click "Send without a note"
            send_without_btn = None
            if outlet:
                send_without_btn = driver.execute_script("""
                    var parent = arguments[0];
                    var root = parent ? parent.shadowRoot : null;
                    if (!root) return null;
                    var els = root.querySelectorAll('button');
                    for (var i = 0; i < els.length; i++) {
                        var txt = (els[i].textContent || '').trim().toLowerCase();
                        if (txt.indexOf('without') !== -1 || txt === 'send without a note') return els[i];
                    }
                    return null;
                """, outlet)
            if not send_without_btn:
                for elem in driver.find_elements(By.XPATH, "//button | //a"):
                    try:
                        txt = (elem.get_attribute("textContent") or elem.text or "").strip().lower()
                        if "without" in txt and ("send" in txt or "connect" in txt):
                            send_without_btn = elem; break
                    except Exception:
                        pass

            if send_without_btn:
                logger.info("  👉 Clicking 'Send without a note' button...")
                try:
                    send_without_btn.click()
                except Exception:
                    driver.execute_script("arguments[0].click();", send_without_btn)
                human_delay(2.5, 4.0)

                # Verify closed
                popup_closed = False
                try:
                    if outlet:
                        popup_closed = not driver.execute_script("""
                            var r = arguments[0].shadowRoot;
                            if (!r) return false;
                            var els = r.querySelectorAll('button');
                            for (var i = 0; i < els.length; i++) {
                                var txt = (els[i].textContent || '').toLowerCase();
                                if (txt.indexOf('without') !== -1 || txt.indexOf('add a note') !== -1 || txt.indexOf('send invitation') !== -1) {
                                    return true;
                                }
                            }
                            return false;
                        """, outlet)
                    else:
                        popup_closed = len(driver.find_elements(By.XPATH, "//div[@role='dialog'] | //div[contains(@class,'modal')]")) == 0
                except Exception:
                    popup_closed = True

                if popup_closed:
                    # Record in SQLite database
                    c = conn.cursor()
                    c.execute("INSERT INTO sent_connections (name, headline, message) VALUES (?, ?, ?)",
                              (target_name, target_headline, "[Sent without note fallback]"))
                    conn.commit()
                    logger.info(f"  ✅ Connection request (without note fallback) recorded in DB for {target_name}!")
                    beep_success()
                    return True

            logger.warning(f"  ❌ Failed to send connection request (without note) for {target_name}")
            return False

        # ---- Type note into textarea via send_keys to fire native React events ----
        try:
            textarea.click()
        except Exception:
            driver.execute_script("arguments[0].click();", textarea)
        human_delay(0.4, 0.6)
        try:
            textarea.focus()
        except Exception:
            driver.execute_script("arguments[0].focus();", textarea)
        human_delay(0.3, 0.5)

        # Clear any existing text — use ActionChains to keep focus on the textarea
        try:
            ActionChains(driver).move_to_element(textarea).click().key_down(Keys.CONTROL).send_keys('a').key_up(Keys.CONTROL).send_keys(Keys.DELETE).perform()
            human_delay(0.2, 0.3)
        except Exception:
            pass

        typed_ok = False

        # Strategy 1: execCommand insertText scoped to the textarea element
        # NOTE: do NOT call document.execCommand('selectAll') — that selects the whole page.
        # Instead clear via ActionChains then insert via execCommand.
        try:
            driver.execute_script("""
                var box = arguments[0];
                box.focus();
                box.select();
                document.execCommand('insertText', false, arguments[1]);
            """, textarea, note_template)
            human_delay(0.5, 0.8)
            cur_text = (textarea.get_attribute("value") or "").strip()
            if len(cur_text) > 5:
                logger.info(f"  ✍️ Note typed via execCommand insertText ({len(cur_text)} chars)")
                typed_ok = True
        except Exception as paste_err:
            logger.debug(f"execCommand insertText failed: {paste_err}")

        # Strategy 2: Ctrl+V clipboard paste
        if not typed_ok:
            try:
                if _write_clipboard(note_template):
                    human_delay(0.2, 0.4)
                    textarea.send_keys(Keys.CONTROL + 'v')
                    human_delay(1.0, 1.5)
                    cur_text = (textarea.get_attribute("value") or "").strip()
                    if len(cur_text) > 5:
                        logger.info(f"  ✍️ Note typed via Ctrl+V ({len(cur_text)} chars)")
                        typed_ok = True
            except Exception as cv_err:
                logger.debug(f"Ctrl+V paste failed: {cv_err}")

        # Strategy 3: send_keys character by character
        if not typed_ok:
            try:
                logger.info("  ⌨️ Typing note character-by-character via send_keys...")
                textarea.send_keys(note_template)
                human_delay(1.0, 1.5)
                cur_text = (textarea.get_attribute("value") or "").strip()
                if len(cur_text) > 5:
                    logger.info(f"  ✍️ Note typed via send_keys ({len(cur_text)} chars)")
                    typed_ok = True
            except Exception as sk_err:
                logger.debug(f"send_keys typing failed: {sk_err}")

        if not typed_ok:
            logger.warning("  ⚠️ All typing strategies failed — note may be empty")

        # Wait for React to process input events and enable the Send button
        human_delay(1.5, 2.5)

        # ---- Find and click Send button ----------------------------------------
        logger.info("  👉 Clicking Send...")
        send_btn = None
        try:
            if outlet:
                send_btn = driver.execute_script("""
                    var parent = arguments[0];
                    var root = parent ? parent.shadowRoot : null;
                    if (!root) return null;
                    var els = root.querySelectorAll('button');
                    for (var i = 0; i < els.length; i++) {
                        var txt = (els[i].textContent || '').trim().toLowerCase();
                        if (txt === 'send' || txt === 'submit' || txt === 'send invitation') return els[i];
                    }
                    for (var i = 0; i < els.length; i++) {
                        var txt = (els[i].textContent || '').trim().toLowerCase();
                        if ((txt.indexOf('send') !== -1 || txt.indexOf('submit') !== -1) && txt.indexOf('without') === -1) return els[i];
                    }
                    for (var i = 0; i < els.length; i++) {
                        if (els[i].classList.contains('artdeco-button--primary')) return els[i];
                    }
                    var links = root.querySelectorAll('a');
                    for (var i = 0; i < links.length; i++) {
                        var txt = (links[i].textContent || '').trim().toLowerCase();
                        if ((txt === 'send' || txt === 'submit') && txt.indexOf('without') === -1) return links[i];
                    }
                    return null;
                """, outlet)

            if not send_btn:
                all_buttons = driver.find_elements(By.XPATH, "//button")
                for elem in all_buttons:
                    try:
                        txt = (elem.get_attribute("textContent") or elem.text or "").strip().lower()
                        if txt in ["send", "submit", "send invitation"] and elem.is_displayed():
                            send_btn = elem; break
                    except Exception:
                        pass
            if not send_btn:
                for elem in all_buttons:
                    try:
                        txt = (elem.get_attribute("textContent") or elem.text or "").strip().lower()
                        if ("send" in txt or "submit" in txt) and "without" not in txt and elem.is_displayed():
                            send_btn = elem; break
                    except Exception:
                        pass
            if not send_btn:
                for elem in driver.find_elements(By.XPATH, "//a"):
                    try:
                        txt = (elem.get_attribute("textContent") or elem.text or "").strip().lower()
                        if txt in ["send", "submit"] and elem.is_displayed():
                            send_btn = elem; break
                    except Exception:
                        pass

            if not send_btn:
                raise Exception("No Send button found")

            # --- Check disabled state — NEVER force-enable ---
            try:
                is_disabled = (
                    send_btn.get_attribute("disabled") == "true" or
                    send_btn.get_attribute("disabled") == "" or
                    send_btn.get_attribute("aria-disabled") == "true"
                )
                if is_disabled:
                    logger.warning("  ⚠️ Send button is still disabled — note did not register in React state.")
                    logger.info("  🔄 Re-typing via send_keys as last-chance attempt...")
                    try:
                        # Re-click textarea to ensure focus, then retype via ActionChains
                        ActionChains(driver).move_to_element(textarea).click().perform()
                        human_delay(0.2, 0.3)
                        ActionChains(driver).key_down(Keys.CONTROL).send_keys('a').key_up(Keys.CONTROL).send_keys(Keys.DELETE).perform()
                        human_delay(0.3, 0.5)
                        # Type via send_keys — stays scoped to the textarea element
                        textarea.send_keys(note_template)
                        human_delay(2.0, 3.0)
                        # Re-locate button
                        if outlet:
                            send_btn = driver.execute_script("""
                                var root = arguments[0].shadowRoot;
                                if (!root) return null;
                                return Array.from(root.querySelectorAll('button')).find(
                                    b => (b.textContent||'').trim().toLowerCase().indexOf('send') !== -1
                                      && (b.textContent||'').trim().toLowerCase().indexOf('without') === -1
                                ) || null;
                            """, outlet) or send_btn
                        is_disabled = (
                            send_btn.get_attribute("disabled") == "true" or
                            send_btn.get_attribute("disabled") == "" or
                            send_btn.get_attribute("aria-disabled") == "true"
                        )
                    except Exception as retype_err:
                        logger.debug(f"Re-type failed: {retype_err}")

                    if is_disabled:
                        logger.warning(f"  ⚠️ Send button still disabled for {target_name} — skipping to next candidate.")
                        try:
                            driver.save_screenshot(os.path.join(LOG_DIR, "task32_disabled_send.png"))
                        except Exception:
                            pass
                        # Dismiss modal and go back
                        try:
                            driver.find_element(By.XPATH, "//button[@aria-label='Dismiss'] | //button[contains(@class,'dismiss')]").click()
                        except Exception:
                            pass
                        human_delay(1.0, 1.5)
                        return False
                    else:
                        logger.info("  ✅ Send button enabled after re-type!")
                else:
                    logger.info("  ✅ Send button is enabled — proceeding to click")
            except Exception as chk_err:
                logger.debug(f"Button state check error: {chk_err}")

            # Click Send
            try:
                send_btn.click()
            except Exception:
                driver.execute_script("arguments[0].click();", send_btn)

            # Verify popup closed (= submission accepted)
            popup_closed = False
            for attempt in range(10):
                time.sleep(0.5)
                try:
                    try:
                        current_outlet = driver.find_element(By.ID, "interop-outlet")
                    except Exception:
                        current_outlet = None

                    if current_outlet:
                        still_has_textarea = driver.execute_script("""
                            var root = arguments[0] ? arguments[0].shadowRoot : null;
                            if (!root) return false;
                            var ta = root.querySelector('textarea');
                            return ta && ta.offsetHeight > 0;
                        """, current_outlet)
                        if not still_has_textarea:
                            popup_closed = True; break
                    else:
                        try:
                            current_textarea = driver.find_element(By.XPATH, "//textarea[@id='custom-message' or @name='message'] | //textarea")
                            if not current_textarea.is_displayed():
                                popup_closed = True; break
                        except Exception:
                            popup_closed = True; break
                except Exception as e:
                    logger.debug(f"Popup close check exception (attempt {attempt+1}): {e}")

            if not popup_closed:
                logger.warning("  ⚠️ Popup did not close — retrying JS click...")
                driver.execute_script("arguments[0].click();", send_btn)
                time.sleep(2.0)

        except Exception as send_err:
            logger.error(f"  ❌ Send failed for {target_name}: {send_err}")
            try:
                driver.save_screenshot(os.path.join(LOG_DIR, "task32_send_failure.png"))
            except Exception:
                pass
            return False

        human_delay(2.0, 3.5)

        # Record in SQLite database
        c = conn.cursor()
        c.execute("INSERT INTO sent_connections (name, headline, message) VALUES (?, ?, ?)",
                  (target_name, target_headline, note_template))
        conn.commit()
        logger.info(f"  ✅ Connection request recorded in DB for {target_name}!")
        beep_success()
        return True
    # ---- end inner helper -------------------------------------------------------

    success_count = 0
    # Try each candidate in order up to the daily safety limit
    for idx, (card, target_name, target_headline, connect_btn) in enumerate(candidates):
        if today_sent_count >= MAX_INVITES_PER_DAY:
            logger.info(f"  ✅ Reached daily safety limit of {MAX_INVITES_PER_DAY} connection requests today.")
            break

        logger.info(f"\n  ▶ Trying candidate {idx+1}/{len(candidates)}: {target_name}")
        logger.info(f"    Headline: {target_headline}")

        try:
            # Re-navigate to search page if this is not the first attempt
            # (previous attempt may have changed URL / opened a modal)
            if idx > 0 or success_count > 0:
                logger.info(f"  🔄 Returning to search page before trying next candidate...")
                driver.get(search_page_url)
                human_delay(3.0, 5.0)
                # Re-find cards and the connect button for this candidate (stale element after navigate)
                cards_now = []
                for sel in card_selectors:
                    found_els = driver.find_elements(By.CSS_SELECTOR, sel)
                    valid_cards = []
                    for el in found_els:
                        try:
                            links = el.find_elements(By.TAG_NAME, "a")
                            if any("/in/" in (l.get_attribute("href") or "") for l in links):
                                valid_cards.append(el)
                        except Exception:
                            pass
                    if valid_cards:
                        cards_now = valid_cards; break

                connect_btn = None
                for fresh_card in cards_now:
                    try:
                        clickables = fresh_card.find_elements(By.XPATH, ".//button | .//a")
                        for elem in clickables:
                            elem_text = (elem.get_attribute("textContent") or "").strip()
                            if "connect" in elem_text.lower() and len(elem_text) < 20:
                                # Match to same person by checking name in card text
                                card_text = (fresh_card.get_attribute("textContent") or "").strip()
                                if target_name.split()[0].lower() in card_text.lower():
                                    connect_btn = elem
                                    break
                        if connect_btn:
                            break
                    except Exception:
                        pass

                if not connect_btn:
                    logger.warning(f"  ⚠️ Could not re-find Connect button for {target_name} after page reload — skipping.")
                    continue

            success = _attempt_send(target_name, target_headline, connect_btn)
            if success:
                logger.info(f"  🎉 Successfully sent connection invite to {target_name}!")
                today_sent_count += 1
                success_count += 1
                increment_progress(1)
                
                # Check if limit is reached
                if today_sent_count >= MAX_INVITES_PER_DAY:
                    logger.info(f"  ✅ Reached daily connection invitation limit of {MAX_INVITES_PER_DAY} invites today. Stopping.")
                    break
                
                # Safety wait between connection requests to emulate human behavior
                if idx < len(candidates) - 1:
                    logger.info("  ⏳ Waiting 20-40 seconds before trying next candidate...")
                    human_delay(20.0, 40.0)
            else:
                logger.info(f"  ↩️  Skipping {target_name}, will try next candidate...")

        except Exception as loop_err:
            logger.warning(f"  ⚠️ Unexpected error for candidate {target_name}: {loop_err}")
            continue

    if today_sent_count >= MAX_INVITES_PER_DAY:
        logger.info(f"  🎉 Completed daily quota of {MAX_INVITES_PER_DAY} connection requests.")
        return True
    elif success_count > 0:
        logger.info(f"  🎉 Successfully sent {success_count} connection requests in this run.")
        return True
    else:
        logger.warning("⚠️ All candidates exhausted — could not send any connection invite this run.")
        return False

def run_task2_congratulate(driver, conn):
    """Task 2: Post congratulatory comments on achievement posts.
    Works on the search results page directly (no per-post navigation).
    Uses post_congratulations_t2() for robust submit-button detection."""
    logger.info("\n" + "=" * 60)
    logger.info("🎉 TASK 2: Congratulate Achievement Post")
    logger.info("=" * 60)
    log_current_progress()

    MAX_CONGRATS_PER_RUN = 2
    congrats_done = 0

    search_url = get_congrats_search_url()
    open_new_tab(driver, search_url)
    human_delay(4.0, 6.0)
    cur = driver.current_url.lower()
    if any(x in cur for x in ["login","authwall","signup","checkpoint"]):
        logger.error("❌ Not logged in"); return "not_logged_in"

    log_page_diagnostic(driver)

    # Wait for posts to load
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

    # Random scroll (1-4 times) so the post pool varies each run
    scroll_rounds = random.randint(1, 4)
    logger.info(f"  🎲 Scrolling {scroll_rounds} time(s) to vary post pool...")
    for _ in range(scroll_rounds):
        scroll_down(driver, px=random.randint(600, 1200))
        human_delay(1.5, 2.5)

    posts = js(driver, JS_FIND_POSTS) or []
    logger.info(f"  Found {len(posts)} posts")
    if not posts:
        logger.warning("  No posts after scroll"); return False

    # Hour-based starting offset (0-11) so different posts are tried at different times of day
    hour_offset = datetime.now().hour % 12
    logger.info(f"  🕐 Hour offset: {hour_offset} (current hour {datetime.now().hour})")

    scan_list = posts[:MAX_POSTS_TO_SCAN]
    total = len(scan_list)

    for i in range(total):
        idx  = (hour_offset + i) % total
        post = scan_list[idx]
        log_current_progress("Congratulate Loop")
        logger.info(f"\n  ── Post #{idx+1} (scan position {i+1}/{total}) ──")

        post_url  = js(driver, JS_FIND_PERMALINK, post) or ""
        post_text = (js(driver, JS_FIND_TEXT, post) or "").strip()

        if already_congratulated(conn, post_url, post_text):
            logger.info("  Already congratulated — skip"); continue

        author = js(driver, JS_FIND_AUTHOR, post) or "Unknown"
        post_text_lower = post_text.lower()

        # ── Guard 1: reject job postings / hiring ads ─────────────────────────
        JOB_POST_SIGNALS = [
            "#hiring", "job title:", "pay:", "apply here:", "apply now:",
            "job description:", "responsibilities:", "requirements:",
            "we are hiring", "we're hiring", "now hiring", "currently hiring",
            "we are seeking", "we're seeking", "looking to hire",
            "salary:", "compensation:", "location:", "immediate joiner",
            "urgent requirement", "urgent hiring", "walk-in interview",
        ]
        if is_hiring_post(post_text) or any(sig in post_text_lower for sig in JOB_POST_SIGNALS):
            logger.info(f"  ⏩ Skipping — looks like a job posting: {post_text[:60]}...")
            continue

        # ── Guard 2: reject job-board / recruiter accounts ────────────────────
        author_lower = author.lower()
        JOB_BOARD_SIGNALS = ["jobs in", "jobs at", " jobs,", "hiring ", "recruiter",
                             "recruitment", "staffing", "talent acquisition",
                             "hr solutions", "job portal", "careers at"]
        if any(sig in author_lower for sig in JOB_BOARD_SIGNALS):
            logger.info(f"  ⏩ Skipping — author looks like a job board: {author}")
            continue

        # ── Guard 3: must contain at least one personal achievement signal ────
        if not any(kw in post_text_lower for kw in ACHIEVEMENT_KEYWORDS):
            logger.info(f"  ⏩ Skipping — no achievement keywords found: {post_text[:60]}...")
            continue

        logger.info(f"  👤 {author} | {post_text[:80]}...")

        # Open the comments section inline on the search results page
        logger.info("  🔓 Opening comments section...")
        open_comments(driver, post)
        human_delay(2.0, 3.0)

        comment_text = random.choice(COMMENT_TEMPLATES)
        logger.info(f"  💬 {comment_text}")

        success = post_congratulations_t2(driver, comment_text)
        if success:
            record_congratulation(conn, post_url or driver.current_url, author, post_text, comment_text)
            congrats_done += 1
            increment_progress(1)
            logger.info(f"  🎉 Congratulation posted! ({congrats_done}/{MAX_CONGRATS_PER_RUN})")
            beep_success()
            if congrats_done >= MAX_CONGRATS_PER_RUN:
                return True
            time.sleep(random.uniform(BETWEEN_COMMENTS_MIN, BETWEEN_COMMENTS_MAX))
        else:
            logger.warning("  Failed on this post — trying next")

    if congrats_done > 0:
        return True
    logger.info("  No congratulation posted this run"); return False


# ==================== TASK 3: LIKE ====================

def _is_like_button(btn):
    """Return True if btn is a genuine 'Like' reaction button (not already-liked, not other reactions)."""
    try:
        label = (btn.get_attribute("aria-label") or "").lower()
        text  = (btn.text or "").lower().strip()
        if "like" not in label and "like" not in text:
            return False
        if "unlike" in label or "unlike" in text:
            return False
        if any(r in label for r in ["love","haha","wow","sad","angry","support","celebrate"]):
            return False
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

            if "unlike" in label or "unlike" in text or btn.get_attribute("aria-pressed") == "true":
                return "already_liked"

            if not _is_like_button(btn):
                continue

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
    log_current_progress()

    search_url = get_like_search_url()
    open_new_tab(driver, search_url)
    cur = driver.current_url.lower()
    if any(x in cur for x in ["login","authwall","signup","checkpoint"]):
        logger.error("❌ Not logged in"); return "not_logged_in"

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

    # Random initial scroll (1-4 rounds) so the post pool varies each run
    init_scrolls = random.randint(1, 4)
    logger.info(f"  🎲 Initial scroll: {init_scrolls} round(s) to vary post pool")
    for _ in range(init_scrolls):
        scroll_down(driver, px=random.randint(600, 1200))
        human_delay(1.5, 2.5)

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
            log_current_progress("Likes Loop")
            if likes_done >= MAX_LIKES_PER_RUN:
                break

            post_url  = js(driver, JS_FIND_PERMALINK, post) or ""
            post_text = (js(driver, JS_FIND_TEXT, post) or "").strip()
            author    = js(driver, JS_FIND_AUTHOR, post) or "Unknown"
            logger.info(f"\n  Post #{posts_scanned} | {author} | {post_text[:80]}...")

            if post_url and already_liked(conn, post_url):
                logger.info("  Already liked (DB) — skip"); continue

            time.sleep(random.uniform(2.5, 5.5))
            result = click_like_button(driver, post)

            if result == "already_liked":
                if post_url:
                    record_like(conn, post_url, author, post_text)
                continue
            elif result is True:
                url_to_save = post_url or driver.current_url
                record_like(conn, url_to_save, author, post_text)
                likes_done += 1
                increment_progress(1)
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
CURRENT_RUN_POST_DAY = None


def generate_ai_post_content(post_type):
    """Generate unique, non-repeated professional LinkedIn post content via NVIDIA NIM."""
    if post_type == "india":
        prompt = """You are an expert startup founder, investor, or tech leader active on LinkedIn.
Write a high-quality, engaging, and professional LinkedIn post about startups in India.
Focus on current trends, opportunities, challenges (like funding winter or regulatory changes), or notable insights about the Indian startup ecosystem.

RULES:
- Write 3-5 short, readable paragraphs (use bullet points or line breaks for spacing).
- Maintain a professional, positive, and insightful tone.
- End with 3-5 relevant hashtags (e.g., #IndianStartups #VentureCapital #Entrepreneurship #India #TechInnovation).
- Output ONLY the raw post content. No introductory text, no quotes, no explanations."""
    elif post_type == "edtech":
        prompt = """You are an expert EdTech founder, educator, or investor active on LinkedIn.
Write a high-quality, engaging, and professional LinkedIn post about EdTech startups.
Focus on online learning, educational technology, personalized learning, the future of education, AI in education, or digital transformation.

RULES:
- Write 3-5 short, readable paragraphs (use bullet points or line breaks for spacing).
- Maintain a professional, positive, and insightful tone.
- End with 3-5 relevant hashtags (e.g., #EdTech #EducationTechnology #FutureOfEducation #Startups #Elearning).
- Output ONLY the raw post content. No introductory text, no quotes, no explanations."""
    elif post_type == "ai":
        prompt = """You are an expert professional and industry leader active on LinkedIn.
Write a high-quality, engaging, and professional LinkedIn post about a general business, technology, leadership, or career growth topic.
Focus on current trends, opportunities, challenges, or notable insights.

RULES:
- Write 3-5 short, readable paragraphs (use bullet points or line breaks for spacing).
- Maintain a professional, positive, and insightful tone.
- End with 3-5 relevant hashtags (e.g., #Leadership #CareerGrowth #TechTrends #BusinessStrategy).
- Output ONLY the raw post content. No introductory text, no quotes, no explanations."""
    else:
        return None

    for attempt in range(1, 6):
        try:
            logger.info(f"  🧠 Generating AI post content for topic '{post_type}' (attempt {attempt}/5)...")
            custom_prompt = prompt
            if attempt > 1:
                custom_prompt += f"\n\nIMPORTANT: Vary the angle, key topics, or structure to be completely different from previous versions. Random seed: {random.randint(1, 1000)}"
            content, key_id = suite_nvidia_chat(custom_prompt, max_tokens=600, temperature=0.85 if attempt > 1 else 0.8)
            content = content.strip('"\'. \n\r')
            if content and len(content) > 30:
                if not is_content_duplicated(content):
                    return content
                else:
                    logger.warning("  ⚠️ Generated content was previously posted. Retrying generation...")
            else:
                logger.warning(f"  ⚠️ Generated content too short: {len(content) if content else 0} chars.")
        except Exception as e:
            logger.error(f"  ❌ Failed to generate AI post content (attempt {attempt}): {e}")
    return None


def _find_start_post_trigger(driver):
    """Find the 'Start a post' trigger button on the LinkedIn feed page."""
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


def _wait_for_post_editor(driver, timeout=20):
    """Poll until a contenteditable post editor appears. Returns element or None.
    Tries LinkedIn/Quill-specific selectors first, then generic contenteditable."""
    # Ordered list of CSS selectors — most specific first
    EDITOR_SELECTORS = [
        # LinkedIn Quill editor (most reliable)
        'div.ql-editor[contenteditable="true"]',
        # Generic share-modal contenteditable with placeholder
        'div[contenteditable="true"][data-placeholder]',
        # Any contenteditable in the share dialog / modal overlay
        'div.share-creation-state__text-editor div[contenteditable="true"]',
        'div[class*="share"] div[contenteditable="true"]',
        'div[class*="editor"] div[contenteditable="true"]',
        # Role textbox in modal
        'div[role="dialog"] div[role="textbox"]',
        'div[role="dialog"] div[contenteditable="true"]',
        # Fallback broad selectors
        'div[contenteditable="true"]',
        'div[role="textbox"]',
    ]
    deadline = time.time() + timeout
    while time.time() < deadline:
        for sel in EDITOR_SELECTORS:
            try:
                boxes = driver.find_elements(By.CSS_SELECTOR, sel)
                visible = [b for b in boxes if b.is_displayed() and b.is_enabled()]
                if not visible:
                    continue
                visible.sort(
                    key=lambda b: (b.size or {}).get('width', 0) * (b.size or {}).get('height', 0),
                    reverse=True
                )
                candidate = visible[0]
                label = (candidate.get_attribute("aria-label") or "").lower()
                ph    = (candidate.get_attribute("data-placeholder") or "").lower()
                # Skip comment boxes (we want the POST editor)
                if "comment" in label or "comment" in ph:
                    continue
                w = (candidate.size or {}).get('width', 0)
                h = (candidate.size or {}).get('height', 0)
                if w > 100 and h > 20:
                    logger.info(f"  Editor found via selector: {sel!r} ({w}x{h})")
                    return candidate
            except Exception:
                pass
        time.sleep(0.5)
    return None


def _visual_click_phrase(phrase):
    """OCR scan the screen to find a phrase and click its center. Returns True on success."""
    if not VISUAL_POST_AVAILABLE or not TESSERACT_AVAILABLE:
        logger.warning("  pytesseract/cv2 not available — cannot OCR click")
        return False
    words = phrase.lower().split()
    if not words:
        return False
    try:
        screenshot = ImageGrab.grab()
        gray = cv2.cvtColor(np.array(screenshot), cv2.COLOR_RGB2GRAY)
        d = pytesseract.image_to_data(gray, output_type=pytesseract.Output.DICT)
        for i in range(len(d['text'])):
            word = ''.join(c for c in d['text'][i].lower() if c.isalnum())
            target = ''.join(c for c in words[0] if c.isalnum())
            if word != target or not word:
                continue
            match = True
            for j in range(1, len(words)):
                if i + j >= len(d['text']):
                    match = False; break
                nw = ''.join(c for c in d['text'][i+j].lower() if c.isalnum())
                nt = ''.join(c for c in words[j] if c.isalnum())
                if nw != nt:
                    match = False; break
            if not match:
                continue
            last = i + len(words) - 1
            x1 = d['left'][i]
            y1 = d['top'][i]
            w_total = (d['left'][last] + d['width'][last]) - x1
            h = max(d['height'][i:last+1])
            if h > 100 or w_total > 800:
                continue
            cx = x1 + w_total // 2
            cy = y1 + h // 2
            logger.info(f"  OCR: found '{phrase}' at ({cx},{cy})")
            pyautogui.moveTo(cx, cy, duration=0.4)
            time.sleep(0.3)
            pyautogui.mouseDown(); time.sleep(0.08); pyautogui.mouseUp()
            return True
    except Exception as e:
        logger.warning(f"  OCR click error: {e}")
    return False


def _visual_find_post_button():
    """Find the solid LinkedIn-blue 'Post' pill button via CV2 color detection."""
    if not VISUAL_POST_AVAILABLE:
        return False
    try:
        screenshot = ImageGrab.grab()
        img = cv2.cvtColor(np.array(screenshot), cv2.COLOR_RGB2BGR)
        hsv = cv2.cvtColor(img, cv2.COLOR_BGR2HSV)
        mask = cv2.inRange(hsv, np.array([100,120,120]), np.array([130,255,255]))
        contours, _ = cv2.findContours(mask, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
        for cnt in contours:
            x, y, cw, ch = cv2.boundingRect(cnt)
            if 40 < cw < 150 and 20 < ch < 60:
                cx, cy = x + cw//2, y + ch//2
                logger.info(f"  CV2: found Post button at ({cx},{cy})")
                pyautogui.moveTo(cx, cy, duration=0.4)
                time.sleep(0.3)
                pyautogui.mouseDown(); time.sleep(0.08); pyautogui.mouseUp()
                return True
    except Exception as e:
        logger.warning(f"  CV2 button error: {e}")
    return False


def _visual_human_type(text):
    """Type text with human-like timing, handles unicode/emojis via clipboard."""
    if not VISUAL_POST_AVAILABLE:
        return
    for char in text:
        if random.random() < 0.03 and char.isalpha():
            typo = random.choice([-1, 1])
            if 32 <= (ord(char) + typo) <= 126:
                pyautogui.write(chr(ord(char) + typo))
                time.sleep(random.uniform(0.15, 0.35))
                pyautogui.press('backspace')
                time.sleep(random.uniform(0.15, 0.35))
        if char == '\n':
            pyautogui.press('enter')
            time.sleep(random.uniform(0.3, 0.6))
            continue
        if ord(char) > 127:
            pyperclip.copy(char)
            pyautogui.hotkey('ctrl', 'v')
            time.sleep(random.uniform(0.08, 0.2))
        else:
            pyautogui.write(char)
        delay = random.uniform(0.03, 0.12)
        if char in [" ", ".", "?", ",", "!"]:
            delay += random.uniform(0.1, 0.3)
        time.sleep(delay)


def run_task4_post(driver, post_type="db"):
    """Task 4 / 12 / 13: Load or generate post content and publish using the visual OCR + CV2 approach."""
    # Custom logger messages based on post type
    label_mapping = {
        "db": ("📝 TASK 4: Post Today's Content", "daily post"),
        "ai": ("🤖 TASK 4: Post General AI Content", "AI general post"),
        "india": ("🇮🇳 TASK 12: Post about Startups in India", "India startups post"),
        "edtech": ("🎓 TASK 13: Post about EdTech Startups", "EdTech startups post")
    }
    task_label, post_desc = label_mapping.get(post_type, ("📝 TASK 4: Post Content", "post"))

    logger.info("\n" + "=" * 60)
    logger.info(task_label)
    logger.info("=" * 60)

    if not VISUAL_POST_AVAILABLE:
        logger.error("  ❌ Visual posting not available — install: cv2, numpy, Pillow, pyautogui, pyperclip")
        return False
    if not TESSERACT_AVAILABLE:
        logger.error("  ❌ pytesseract not available — install Tesseract OCR and pytesseract")
        return False

    # Initialize history DB
    init_posts_history_db()

    if post_type == "db":
        content = load_post_for_today()
        if content == "ALREADY_POSTED":
            return True
    else:
        # Rely on content uniqueness check instead of date checks so multiple runs a day work
        content = generate_ai_post_content(post_type)

    if not content:
        logger.error(f"  ❌ No content found/generated for {post_desc} — skipping task")
        return False

    logger.info(f"  📄 Content preview: {content[:100]}...")

    ok, reason = validate_linkedin_post(content)
    if not ok:
        logger.error(f"  ❌ Post failed validation — not publishing: {reason}")
        return False

    # Navigate to LinkedIn feed in a new tab via Selenium
    open_new_tab(driver, "https://www.linkedin.com/feed/")
    human_delay(4.0, 6.0)

    # Bring Firefox window to the foreground
    try:
        if gw is not None:
            wins = [w for w in gw.getAllWindows()
                    if "linkedin" in w.title.lower() and "firefox" in w.title.lower()]
            if wins:
                win = wins[0]
                if win.isMinimized:
                    win.restore()
                ctypes.windll.user32.keybd_event(0x12, 0, 0, 0)
                time.sleep(0.05)
                ctypes.windll.user32.SetForegroundWindow(win._hWnd)
                time.sleep(0.05)
                ctypes.windll.user32.keybd_event(0x12, 0, 2, 0)
                win.activate()
                time.sleep(1.0)
                logger.info("  ✅ Firefox window brought to front")
        else:
            logger.warning("  pygetwindow not available — skipping window focus")
    except Exception as e:
        logger.warning(f"  Window focus warning: {e}")

    # Step 1: OCR-click "Start a post"
    logger.info("  🔍 Looking for 'Start a post' on screen (OCR)...")
    clicked = _visual_click_phrase("start a post") or _visual_click_phrase("Start a post")
    if not clicked:
        logger.error("  ❌ Could not find 'Start a post' on screen — is the feed loaded?")
        return False

    logger.info("  ⏳ Waiting for post modal to open...")
    time.sleep(3.5)

    # Step 2: Click inside the text area
    logger.info("  🔍 Anchoring inside the text area...")
    if not _visual_click_phrase("what do you want"):
        # Fallback: click slightly above screen center (where modal text box is)
        logger.warning("  Placeholder text not found — clicking screen center as fallback")
        sw, sh = pyautogui.size()
        pyautogui.moveTo(sw // 2, sh // 2 - 100, duration=0.4)
        pyautogui.mouseDown(); time.sleep(0.08); pyautogui.mouseUp()
        time.sleep(0.5)

    # Clear any existing text
    pyautogui.hotkey('ctrl', 'a')
    time.sleep(0.2)
    pyautogui.press('backspace')
    time.sleep(0.5)

    # Step 3: Type the post content
    logger.info(f"  ⌨️  Typing {len(content)} chars with human-like timing...")
    _visual_human_type(content)
    logger.info("  ✓ Typing done — pausing for review...")
    time.sleep(random.uniform(2.5, 4.0))

    # Step 3.5: Validate typed text casing
    try:
        logger.info("  🔍 Validating typed text for case inversion...")
        pyautogui.hotkey('ctrl', 'a')
        time.sleep(0.3)
        pyautogui.hotkey('ctrl', 'c')
        time.sleep(0.3)
        pyautogui.press('right')  # Deselect text
        time.sleep(0.2)
        
        typed_text = pyperclip.paste()
        if typed_text and len(typed_text) >= 5:
            orig_u = sum(1 for c in content if c.isupper())
            orig_l = sum(1 for c in content if c.islower())
            typed_u = sum(1 for c in typed_text if c.isupper())
            typed_l = sum(1 for c in typed_text if c.islower())
            
            is_inverted = False
            # Check 1: Typed upper/lower counts are closer to the flipped original counts
            if (abs(typed_u - orig_l) < abs(typed_u - orig_u)) and (abs(typed_l - orig_u) < abs(typed_l - orig_l)):
                is_inverted = True
            # Check 2: Original was mostly lowercase, but typed is mostly uppercase
            elif (orig_l > orig_u * 2) and (typed_u > typed_l):
                is_inverted = True
                
            if is_inverted:
                logger.error(f"  ❌ CASE INVERSION DETECTED (Caps Lock error).")
                logger.error(f"     Original: Upper={orig_u}, Lower={orig_l}")
                logger.error(f"     Typed:    Upper={typed_u}, Lower={typed_l}")
                logger.error("  ❌ Aborting post.")
                return False
    except Exception as e:
        logger.warning(f"  ⚠️ Could not validate typed text: {e}")

    # Step 4: Click the blue Post button via CV2 color detection
    logger.info("  🔍 Looking for activated blue Post button (CV2)...")
    if not _visual_find_post_button():
        logger.warning("  ⚠️ CV2 Post button not found — trying Ctrl+Enter keyboard fallback...")
        try:
            # Focus the modal text area via pyautogui and press Ctrl+Enter to submit
            sw, sh = pyautogui.size()
            pyautogui.click(sw // 2, sh // 2)
            time.sleep(0.5)
            pyautogui.hotkey('ctrl', 'return')
            time.sleep(1.0)
            logger.info("  ✅ Ctrl+Enter sent as Post submit fallback")
        except Exception as e:
            logger.error(f"  ❌ Ctrl+Enter fallback also failed: {e} — post NOT submitted")
            return False

    logger.info("  ⏳ Waiting for post to submit...")
    time.sleep(5.0)
    logger.info("  🎉 Post published!")
    increment_progress(1)
    beep_success(extra_tone=True)
    speak_text("Post published.")
    if post_type == "db":
        mark_post_as_done_today()
    else:
        mark_ai_post_as_done(post_type)
        
    # Record in history to guarantee we NEVER repeat this post content in future runs
    record_published_post(post_type, content)
    return True



# ==================== INSTAGRAM HELPERS ====================

def ig_dismiss_popups(driver):
    """Dismiss Instagram notification / cookie / login popups."""
    xpaths = [
        "//button[contains(text(), 'Not Now')]",
        "//button[contains(text(), 'Not now')]",
        "//button[contains(text(), 'Allow all cookies')]",
        "//button[contains(text(), 'Accept All')]",
        "//button[@aria-label='Close']",
    ]
    for xpath in xpaths:
        try:
            btn = driver.find_element(By.XPATH, xpath)
            if btn.is_displayed():
                driver.execute_script("arguments[0].click();", btn)
                logger.info("  ✓ Dismissed IG popup")
                human_delay(1.0, 1.5)
        except Exception:
            pass


def ig_is_already_liked(driver):
    """
    Return True if the current Instagram post is already liked.
    Tries DOM selectors first, then falls back to PNG image matching.
    """
    # DOM check 1: element with aria-label='Unlike'
    try:
        els = driver.find_elements(
            By.XPATH,
            "//*[@role='button' or local-name()='button'][.//svg[@aria-label='Unlike' and @height='24']]"
        )
        for el in els:
            if el.is_displayed():
                return True
    except Exception:
        pass

    try:
        spans = driver.find_elements(By.XPATH, "//span[@aria-label='Unlike']")
        for span in spans:
            if span.is_displayed():
                return True
    except Exception:
        pass

    # DOM check 2: JS scan for Unlike svg
    try:
        els = driver.execute_script("""
            let matched = [];
            let elements = document.querySelectorAll('button, div[role="button"], span');
            for (let el of elements) {
                let svgs = el.querySelectorAll('svg');
                for (let svg of svgs) {
                    let label = (svg.getAttribute('aria-label') || '').toLowerCase();
                    let height = svg.getAttribute('height') || '0';
                    if (label === 'unlike' && parseInt(height) > 20) matched.push(el);
                }
            }
            return matched;
        """)
        if els:
            for el in els:
                if el.is_displayed():
                    return True
    except Exception:
        pass

    # PNG fallback: look for filled heart on screen (already liked)
    if VISUAL_POST_AVAILABLE and os.path.exists(IG_HEART_FILLED_PNG):
        try:
            loc = pyautogui.locateOnScreen(IG_HEART_FILLED_PNG, confidence=0.75)
            if loc:
                logger.info("  🖼️  PNG: filled heart detected — already liked")
                return True
        except Exception:
            pass

    return False


def ig_find_like_button(driver):
    """Find the visible Like button on the open Instagram post page."""
    # Pattern 1: button/div with inner svg aria-label='Like' height='24'
    try:
        btns = driver.find_elements(
            By.XPATH,
            "//*[@role='button' or local-name()='button'][.//svg[@aria-label='Like' and @height='24']]"
        )
        for btn in btns:
            if btn.is_displayed():
                return btn
    except Exception:
        pass

    # Pattern 2: span aria-label='Like'
    try:
        for span in driver.find_elements(By.XPATH, "//span[@aria-label='Like']"):
            if span.is_displayed():
                return span
    except Exception:
        pass

    # Pattern 3: heart SVG path data
    try:
        btns = driver.find_elements(
            By.XPATH,
            "//*[@role='button' or local-name()='button']"
            "[.//svg//*[contains(@d,'34.6') or contains(@d,'M34.6') or contains(@d,'M16.792')]]"
        )
        for btn in btns:
            if btn.is_displayed():
                return btn
    except Exception:
        pass

    # Pattern 4: JS scan
    try:
        btns = driver.execute_script("""
            let matched = [];
            let docs = document.querySelectorAll('button[type="button"], div[role="button"]');
            for (let btn of docs) {
                let svgs = btn.querySelectorAll('svg');
                for (let svg of svgs) {
                    let ariaLabel = (svg.getAttribute('aria-label') || '').toLowerCase();
                    let height = svg.getAttribute('height') || '0';
                    if (ariaLabel === 'like' && parseInt(height) > 20) matched.push(btn);
                }
            }
            return matched;
        """)
        if btns:
            for btn in btns:
                if btn.is_displayed():
                    return btn
    except Exception:
        pass

    # Pattern 5: PNG fallback — locate empty heart, click near it
    if VISUAL_POST_AVAILABLE and os.path.exists(IG_HEART_EMPTY_PNG):
        try:
            loc = pyautogui.locateOnScreen(IG_HEART_EMPTY_PNG, confidence=0.75)
            if loc:
                logger.info("  🖼️  PNG: empty heart found via image match")
                # Return None here — caller will use pyautogui.click on the centre
                return ("png_click", pyautogui.center(loc))
        except Exception:
            pass

    return None


def ig_has_already_commented(driver, username: str) -> bool:
    """Return True if username has already commented on the current post."""
    try:
        driver.execute_script("window.scrollBy(0, 600);")
        time.sleep(1.5)
        author_links = driver.find_elements(
            By.XPATH,
            "//ul//li//a[contains(@href, '/" + username + "/') or "
            "normalize-space(text())='" + username + "']"
        )
        for link in author_links:
            href = (link.get_attribute("href") or "").lower().rstrip("/")
            text = (link.text or "").strip().lower()
            if href.endswith("/" + username.lower()) or text == username.lower():
                logger.info(f"  🔍 Already commented as @{username} — skipping")
                return True

        found = driver.execute_script(f"""
            const uname = '/{username.lower()}/';
            const links = Array.from(document.querySelectorAll('a[href]'));
            for (const a of links) {{
                const href = (a.getAttribute('href') || '').toLowerCase();
                if (href.includes(uname)) {{
                    let node = a.parentElement; let depth = 0;
                    while (node && depth < 8) {{
                        const tag = node.tagName.toLowerCase();
                        if (tag === 'li' || tag === 'ul') return true;
                        node = node.parentElement; depth++;
                    }}
                }}
            }}
            return false;
        """)
        if found:
            logger.info(f"  🔍 Already commented as @{username} (JS scan) — skipping")
            return True
    except Exception as e:
        logger.debug(f"  ig_has_already_commented error: {e}")
    return False


def _ig_find_comment_box(driver):
    """Find the Instagram comment textarea/contenteditable."""
    try:
        for box in driver.find_elements(
            By.XPATH,
            "//textarea[contains(@aria-label,'omment') or contains(@placeholder,'omment')]"
        ):
            if box.is_displayed():
                return box
    except Exception:
        pass
    try:
        for ta in driver.find_elements(By.TAG_NAME, "textarea"):
            if ta.is_displayed():
                return ta
    except Exception:
        pass
    try:
        for box in driver.find_elements(
            By.XPATH,
            "//div[@contenteditable='true' and contains(@aria-label,'omment')]"
        ):
            if box.is_displayed():
                return box
    except Exception:
        pass
    return None


def ig_post_comment(driver, text: str, target_username: str, post_n: int) -> bool:
    """Post a comment on the current Instagram post. Returns True on success."""
    logger.info(f"  💬 Posting comment '{text}' on @{target_username} post #{post_n}")

    box = _ig_find_comment_box(driver)
    if not box:
        logger.warning("  ⚠️  Comment box not found — skipping")
        return False

    try:
        box = _ig_find_comment_box(driver)
        driver.execute_script("arguments[0].scrollIntoView({block: 'center'});", box)
    except Exception:
        pass
    human_delay(0.8, 1.5)

    box = _ig_find_comment_box(driver)
    if not box:
        return False
    try:
        box.click()
    except Exception:
        try:
            driver.execute_script("arguments[0].click();", box)
        except Exception:
            pass
    human_delay(1.5, 2.5)

    box = _ig_find_comment_box(driver)
    if not box:
        return False
    try:
        box.send_keys(text)
    except Exception as e:
        logger.warning(f"  ⚠️  Could not type: {e}")
        return False
    human_delay(2.0, 3.5)

    posted = False
    try:
        post_btns = driver.find_elements(
            By.XPATH,
            "//button[normalize-space(text())='Post' or normalize-space(text())='post']"
            " | //div[@role='button' and "
            "(normalize-space(text())='Post' or normalize-space(text())='post')]"
        )
        for btn in post_btns:
            if btn.is_displayed():
                driver.execute_script("arguments[0].scrollIntoView({block:'center'});", btn)
                human_delay(0.3, 0.6)
                driver.execute_script("arguments[0].click();", btn)
                posted = True
                logger.info("  ✓ Clicked Post button")
                break
    except Exception:
        pass

    if not posted:
        box = _ig_find_comment_box(driver)
        if box:
            try:
                box.send_keys(Keys.RETURN)
                posted = True
                logger.info("  ✓ Comment submitted via Enter")
            except Exception:
                return False

    human_delay(2.5, 4.0)
    logger.info(f"  ✅ Comment '{text}' posted on @{target_username} post #{post_n}")
    return True


def ig_get_post_links(driver):
    """Return unique /p/ post URLs from the current Instagram profile grid."""
    try:
        links = driver.find_elements(By.XPATH, "//a[contains(@href, '/p/')]")
        seen, unique = set(), []
        for link in links:
            href = link.get_attribute("href") or ""
            if href and href not in seen:
                seen.add(href)
                unique.append(href)
        return unique
    except Exception:
        return []


def ig_scroll_until_n_posts(driver, target_count: int):
    """
    Always pre-scroll the profile grid at least 3 pages to go deep,
    then keep scrolling until target_count posts are loaded.
    Randomises scroll amount per step for natural-looking movement.
    """
    # Mandatory pre-scroll: 3–6 pages regardless of how many posts are visible
    pre_pages = random.randint(3, 6)
    logger.info(f"  🎲 IG pre-scroll: {pre_pages} page(s)")
    for i in range(pre_pages):
        px = random.randint(700, 1400)
        driver.execute_script(f"window.scrollBy({{top: {px}, left: 0, behavior: 'smooth'}});")
        human_delay(1.8, 3.0)
        posts_so_far = len(ig_get_post_links(driver))
        logger.info(f"  📜 Scroll {i+1}/{pre_pages}: {posts_so_far} posts visible")

    # Now keep scrolling until we have enough for target_count
    for attempt in range(20):
        posts = ig_get_post_links(driver)
        logger.info(f"  📜 Loading posts: {len(posts)} visible (need {target_count})")
        if len(posts) >= target_count:
            return posts
        px = random.randint(700, 1400)
        driver.execute_script(f"window.scrollBy({{top: {px}, left: 0, behavior: 'smooth'}});")
        human_delay(2.0, 3.5)
    return ig_get_post_links(driver)


def run_task_instagram(driver):
    """
    Task 7: Instagram Like + Comment.
    Uses the EXISTING Firefox (same driver) in a new tab.
    Rule: if already liked → skip BOTH like AND comment.
    Like and comment always go together or not at all.
    Returns (liked_count, commented_count).
    """
    logger.info("\n" + "=" * 60)
    logger.info("📸 TASK 7: Instagram Like & Comment")
    logger.info("=" * 60)

    liked_count     = 0
    commented_count = 0

    # Open a fresh tab for Instagram
    logger.info("  ➕ Opening new tab for Instagram...")
    driver.execute_script("window.open('');")
    human_delay(1.0, 2.0)
    driver.switch_to.window(driver.window_handles[-1])

    try:
        logger.info("  🌐 Navigating to Instagram home to warm up session...")
        driver.get("https://www.instagram.com/")
        human_delay(5.0, 8.0)
        ig_dismiss_popups(driver)
        human_delay(2.0, 3.0)

        profiles = list(IG_TARGET_PROFILES)
        random.shuffle(profiles)
        profiles = profiles[:IG_PROFILES_PER_RUN]

        for idx, target_url in enumerate(profiles):
            target_username = target_url.rstrip("/").split("/")[-1]
            target_n = random.randint(15, 35)  # go deep — earlier posts are already liked
            log_current_progress("Instagram Loop")

            logger.info("-" * 50)
            logger.info(f"  [{idx+1}/{len(profiles)}] @{target_username} — will target post #{target_n}")

            if idx > 0:
                driver.execute_script("window.open('');")
                human_delay(0.5, 1.0)
                driver.switch_to.window(driver.window_handles[-1])

            driver.get(target_url)
            human_delay(5.0, 7.0)
            ig_dismiss_popups(driver)
            human_delay(2.0, 3.0)

            post_links = ig_scroll_until_n_posts(driver, target_n)
            if not post_links:
                logger.warning(f"  ⚠️  No posts found on @{target_username} — skipping")
                increment_progress(1)
                continue

            if len(post_links) < target_n:
                logger.warning(f"  ⚠️  Only {len(post_links)} posts — using last one")
                target_n = len(post_links)

            post_url = post_links[target_n - 1]
            logger.info(f"  🖼️  Post #{target_n}: {post_url}")

            driver.get(post_url)
            human_delay(5.0, 7.0)
            ig_dismiss_popups(driver)
            human_delay(2.0, 3.5)

            # Check already liked — if yes, skip BOTH like and comment
            already_liked = ig_is_already_liked(driver)
            if already_liked:
                logger.info(f"  ⏭ Already liked @{target_username} post #{target_n} — skipping like + comment")
                try:
                    driver.save_screenshot(os.path.join(LOG_DIR, f"ig_already_liked_{target_username}_p{target_n}.png"))
                except Exception:
                    pass
                human_delay(1.0, 2.0)
                increment_progress(1)
                continue

            # Like the post
            like_result = ig_find_like_button(driver)
            liked = False
            if like_result is None:
                logger.warning(f"  ⚠️  Like button not found on @{target_username} post #{target_n}")
            elif isinstance(like_result, tuple) and like_result[0] == "png_click":
                # PNG-based click fallback
                cx, cy = like_result[1]
                if VISUAL_POST_AVAILABLE:
                    pyautogui.click(cx, cy)
                    human_delay(3.0, 5.0)
                    liked = ig_is_already_liked(driver)
                    logger.info(f"  👍 PNG-click like: {'✅ confirmed' if liked else '⚠️ not confirmed'}")
            else:
                like_btn = like_result
                logger.info(f"  👍 Clicking Like on @{target_username} post #{target_n}...")
                driver.execute_script("arguments[0].scrollIntoView({block:'center'});", like_btn)
                human_delay(1.5, 2.5)
                try:
                    like_btn.click()
                except Exception:
                    driver.execute_script("arguments[0].click();", like_btn)
                human_delay(3.0, 5.0)
                liked = ig_is_already_liked(driver)
                logger.info(f"  {'✅ Like confirmed' if liked else '⚠️ Like not confirmed — will still comment'}")

            if liked:
                liked_count += 1
                try:
                    driver.save_screenshot(os.path.join(LOG_DIR, f"ig_like_{target_username}_p{target_n}.png"))
                except Exception:
                    pass
            else:
                logger.warning(f"  ⚠️  Like not confirmed on @{target_username} post #{target_n} — skipping comment too")
                increment_progress(1)
                continue

            # Comment (only if like was confirmed)
            human_delay(2.0, 4.0)
            if ig_has_already_commented(driver, IG_MY_USERNAME):
                logger.info(f"  💬 Already commented on @{target_username} post #{target_n} — skipping")
            else:
                try:
                    ok = ig_post_comment(driver, IG_COMMENT_TEXT, target_username, target_n)
                    if ok:
                        commented_count += 1
                except Exception as e:
                    logger.warning(f"  ⚠️  Comment failed (non-fatal): {e}")

            # Beep feedback
            try:
                winsound.Beep(800, 300)
                winsound.Beep(1200, 300)
            except Exception:
                pass

            human_delay(2.0, 4.0)
            increment_progress(1)

    except Exception as e:
        logger.error(f"  ❌ Instagram task error: {e}")
        try:
            driver.save_screenshot(os.path.join(LOG_DIR, "ig_error.png"))
        except Exception:
            pass

    logger.info(f"  📸 Instagram done — liked: {liked_count}, commented: {commented_count}")
    return (liked_count, commented_count)


def run_task8_wrapper(driver, conn):
    successful_t1c = 0
    for i in range(8):
        try:
            res = run_task1_comment(
                driver, conn,
                search_url_override=get_fundraising_search_url(),
                task_label=f"💰 TASK 8: AI Comment on Fund Raising (Search {i+1}/8)",
                url_generator_fn=get_fundraising_search_url,
                comment_mode="fundraising",
                random_post_pick=True,
                scroll_min=FUNDRAISING_SCROLL_MIN,
                scroll_max=FUNDRAISING_SCROLL_MAX,
                max_comments=1
            )
            if res:
                successful_t1c += 1
        except Exception as e:
            logger.error(f"❌ Task 1C error on run {i+1}: {e}")
            if is_fatal_driver_error(driver, e):
                raise e
        human_delay(3.0, 6.0)
    return (successful_t1c > 0)


def run_task11_wrapper(driver, conn):
    successful_t1d = 0
    for i in range(4):
        try:
            res = run_task1_comment(
                driver, conn,
                search_url_override=get_seed_funding_search_url(),
                task_label=f"🌱 TASK 11: AI Comment on Seed Funding (Search {i+1}/4)",
                url_generator_fn=get_seed_funding_search_url,
                comment_mode="fundraising",
                random_post_pick=True,
                scroll_min=FUNDRAISING_SCROLL_MIN,
                scroll_max=FUNDRAISING_SCROLL_MAX,
                max_comments=1
            )
            if res:
                successful_t1d += 1
        except Exception as e:
            logger.error(f"❌ Task 1D error on run {i+1}: {e}")
            if is_fatal_driver_error(driver, e):
                raise e
        human_delay(3.0, 6.0)
    return (successful_t1d > 0)


def run_comment_loop_wrapper(driver, conn, generator_fn, label_prefix, mode, max_success=1):
    if mode == "tpo":
        global _TPO_CALL_COUNT
        _TPO_CALL_COUNT = 0
    successful = 0
    max_attempts = 10 if max_success > 1 else 4
    for i in range(max_attempts):
        if successful >= max_success:
            break
        try:
            res = run_task1_comment(
                driver, conn,
                search_url_override=generator_fn(),
                task_label=f"{label_prefix} (Search {i+1}/{max_attempts})",
                url_generator_fn=generator_fn,
                comment_mode=mode,
                random_post_pick=True,
                scroll_min=FUNDRAISING_SCROLL_MIN,
                scroll_max=FUNDRAISING_SCROLL_MAX,
                max_comments=1
            )
            if res:
                successful += 1
        except Exception as e:
            logger.error(f"❌ Error on search {i+1} for {mode}: {e}")
            if is_fatal_driver_error(driver, e):
                raise e
        human_delay(1.5, 3.0)
    return (successful > 0)


def run_task_sent_invites_comments(driver, conn):
    """
    Task 42/New Option: Comment on posts of people to whom connection requests have been sent but not accepted.
    Processes up to 2 candidates per execution.
    State is persisted in E:\\Claudes\\Script_to_run_all_LinkedIn_Instagram_scripts\\pending_invite_comments.json
    """
    import os
    import json
    import urllib.parse
    from selenium.webdriver.common.by import By
    from Zlinkedin_config import SCRIPT_DIR, logger, JS_FIND_POSTS, JS_FIND_PERMALINK, JS_FIND_TEXT, BETWEEN_COMMENTS_MIN, BETWEEN_COMMENTS_MAX
    from Zlinkedin_prompts import generate_intelligent_comment
    
    json_path = os.path.join(SCRIPT_DIR, "data", "pending_invite_comments.json")
    candidates = []
    if os.path.exists(json_path):
        try:
            with open(json_path, "r", encoding="utf-8") as f:
                candidates = json.load(f)
        except Exception as e:
            logger.error(f"  ❌ Failed to load pending invites JSON: {e}")
            candidates = []

    # 1. Scrape sent invitations page to discover new candidates
    logger.info("  🌐 Navigating to LinkedIn Invitation Manager (Sent)...")
    try:
        driver.get("https://www.linkedin.com/mynetwork/invitation-manager/sent/")
        human_delay(4.0, 6.0)
        
        # Parse the page using BeautifulSoup
        from bs4 import BeautifulSoup
        soup = BeautifulSoup(driver.page_source, "html.parser")
        
        scraped_candidates = []
        seen_urls = set()
        
        # Find all profile links on the page
        links = soup.find_all("a", href=True)
        for link in links:
            href = link["href"].split("?")[0].rstrip("/")
            if "/in/" not in href or href in seen_urls:
                continue
                
            # Walk up to find a container parent that contains "Withdraw"
            parent = link.parent
            container = None
            for depth in range(1, 6):
                if not parent:
                    break
                text = parent.get_text()
                if "Withdraw" in text:
                    container = parent
                    break
                parent = parent.parent
                
            if container:
                seen_urls.add(href)
                # Get all leaf nodes with text
                leaf_texts = []
                for child in container.find_all(recursive=True):
                    child_text = child.get_text(strip=True)
                    if child_text and len(child.find_all()) == 0:  # Leaf text node
                        leaf_texts.append(child_text)
                        
                if len(leaf_texts) >= 2:
                    name = leaf_texts[0]
                    headline = leaf_texts[1]
                    scraped_candidates.append({
                        "name": name,
                        "headline": headline,
                        "profile_url": href,
                        "commented": False
                    })
        
        logger.info(f"  📥 Scraped {len(scraped_candidates)} active sent invitations from the webpage.")
        
        # Merge scraped candidates with existing JSON candidates
        merged_count = 0
        def get_match_key(item):
            url = (item.get("profile_url") or "").split("?")[0].rstrip("/").lower()
            if "/in/" in url:
                return url
            return (item.get("name") or "").strip().lower()
            
        existing_keys = {get_match_key(c): c for c in candidates}
        
        for sc in scraped_candidates:
            key = get_match_key(sc)
            if key not in existing_keys:
                candidates.append(sc)
                existing_keys[key] = sc
                merged_count += 1
            else:
                # Update URL or headline if it was missing in existing record
                existing = existing_keys[key]
                if not existing.get("profile_url") and sc.get("profile_url"):
                    existing["profile_url"] = sc["profile_url"]
                if sc.get("headline") and len(sc["headline"]) > len(existing.get("headline") or ""):
                    existing["headline"] = sc["headline"]
                    
        if merged_count > 0:
            logger.info(f"  ➕ Added {merged_count} new candidates to list.")
            
        # Write merged list back to JSON
        with open(json_path, "w", encoding="utf-8") as f:
            json.dump(candidates, f, indent=2)
            
    except Exception as scrape_err:
        logger.warning(f"  ⚠️ Failed to scrape sent invitations: {scrape_err}")

    # Find pending candidates (commented is False)
    pending = [c for c in candidates if c.get("commented") is False]
    if not pending:
        logger.info("  🎉 No pending candidates left in pending_invite_comments.json!")
        return True

    logger.info(f"  📋 Found {len(pending)} pending candidates to process.")
    
    successful_count = 0
    max_to_process = 2
    
    for candidate in pending:
        if successful_count >= max_to_process:
            break
            
        name = candidate["name"]
        headline = candidate["headline"]
        profile_url = candidate.get("profile_url")
        logger.info(f"\n👉 Processing candidate: {name} | {headline}")
        
        target_profile_url = None
        if profile_url:
            target_profile_url = profile_url
        else:
            # 1. Search for the person on LinkedIn
            encoded_name = urllib.parse.quote(name)
            search_url = f"https://www.linkedin.com/search/results/people/?keywords={encoded_name}"
            logger.info(f"  🔍 Searching for person: {search_url}")
            
            try:
                driver.get(search_url)
                human_delay(3.0, 5.0)
            except Exception as search_err:
                logger.warning(f"  Failed to load search page: {search_err}")
                continue
                
            # Wait for search results
            start_time = time.time()
            cards_found = False
            cards = []
            card_selectors = [
                "div[role='listitem']",
                "[role='listitem']",
                "li.reusable-search__result-container",
                ".reusable-search__result-container",
                "li.entity-result",
                ".entity-result",
                ".entity-result__item"
            ]
            
            while time.time() - start_time < 15:
                for sel in card_selectors:
                    found_els = driver.find_elements(By.CSS_SELECTOR, sel)
                    valid_cards = []
                    for el in found_els:
                        try:
                            links = el.find_elements(By.TAG_NAME, "a")
                            has_profile = any("/in/" in (l.get_attribute("href") or "") for l in links)
                            if has_profile:
                                valid_cards.append(el)
                        except Exception:
                            pass
                    if len(valid_cards) >= 1:
                        cards = valid_cards
                        cards_found = True
                        break
                if cards_found:
                    break
                scroll_down(driver, px=300)
                human_delay(1.0, 2.0)
                
            if not cards_found:
                logger.warning(f"  ⚠️ No search result cards found for {name}")
                continue
                
            # Find the correct profile link from search result cards
            for card in cards:
                try:
                    links = card.find_elements(By.TAG_NAME, "a")
                    for link in links:
                        href = link.get_attribute("href") or ""
                        text = (link.text or "").strip()
                        if "/in/" in href and (name.lower() in text.lower() or text.lower() in name.lower()):
                            target_profile_url = href.split('?')[0]
                            break
                    if target_profile_url:
                        break
                except Exception:
                    pass
                    
            # Fallback: first card
            if not target_profile_url:
                try:
                    links = cards[0].find_elements(By.TAG_NAME, "a")
                    for link in links:
                        href = link.get_attribute("href") or ""
                        if "/in/" in href:
                            target_profile_url = href.split('?')[0]
                            break
                except Exception:
                    pass
                    
        if not target_profile_url:
            logger.warning(f"  ⚠️ Could not find profile URL for {name}.")
            continue
            
        # 2. Go to recent activity posts page (rstrip trailing slashes to avoid double slashes like '//')
        target_profile_url = target_profile_url.rstrip('/')
        posts_url = f"{target_profile_url}/recent-activity/all/"
        logger.info(f"  🔗 Profile URL: {target_profile_url} -> Navigating to activity feed: {posts_url}")
        
        try:
            driver.get(posts_url)
            human_delay(3.0, 5.0)
        except Exception as posts_err:
            logger.warning(f"  Failed to load posts URL: {posts_err}")
            continue
            
        # Wait for posts to load on the activity feed page
        start = time.time()
        posts_found = False
        posts = []
        while time.time() - start < 15:
            posts = js(driver, JS_FIND_POSTS) or []
            if len(posts) >= 1:
                posts_found = True
                break
            scroll_down(driver, px=400)
            human_delay(1.5, 2.5)
            
        if not posts_found:
            logger.warning(f"  ⚠️ No posts found on {name}'s activity feed. Marking as having no posts.")
            candidate["commented"] = "no_posts"
            # Save state immediately
            try:
                with open(json_path, "w", encoding="utf-8") as f:
                    json.dump(candidates, f, indent=2)
            except Exception as save_err:
                logger.error(f"  Failed to save JSON state: {save_err}")
            continue

        logger.info(f"  Found {len(posts)} posts on feed. Scanning for first eligible post...")
        candidate_post = None
        post_url = ""
        post_text = ""
        
        for post in posts[:5]:  # check top 5 recent posts
            try:
                post_url = (js(driver, JS_FIND_PERMALINK, post) or get_post_permalink_via_menu(driver, post) or "")
                if not post_url:
                    continue
                post_text = (js(driver, JS_FIND_TEXT, post) or "").strip()
                if already_commented(conn, post_url, post_text):
                    logger.info("  Already commented on this post — skipping")
                    continue
                candidate_post = post
                break
            except Exception as scan_err:
                logger.warning(f"Error scanning post: {scan_err}")
                continue
                
        if not candidate_post:
            logger.info(f"  ⏭️ No eligible posts found for {name}. Marking as skipped/no new posts.")
            candidate["commented"] = "no_eligible_posts"
            try:
                with open(json_path, "w", encoding="utf-8") as f:
                    json.dump(candidates, f, indent=2)
            except Exception as save_err:
                logger.error(f"  Failed to save JSON state: {save_err}")
            continue

        # Let's write the comment!
        logger.info(f"  🎯 Found target post: {post_url}")
        logger.info(f"  📝 Post snippet: {post_text[:100]}...")
        
        text_for_ai = f"{post_text}\n(Author: {name}, Headline: {headline})"
        # Use placement_coordinator mode to write comment
        comment_text = generate_intelligent_comment(text_for_ai, mode="placement_coordinator", matched_acronym=None, author_name=name)
        logger.info(f"  💬 Comment generated: {comment_text}")
        
        # Navigate to individual post page to comment safely
        try:
            driver.get(post_url)
            human_delay(3.0, 5.0)
        except Exception as post_get_err:
            logger.warning(f"  Failed to load individual post page: {post_get_err}")
            continue
            
        # Find post element on post page
        post_el = None
        for sel in ['[data-urn*="activity"]', '[data-urn*="ugcPost"]', 'article', 'div[role="article"]', 'main']:
            try:
                els = driver.find_elements(By.CSS_SELECTOR, sel)
                if els:
                    post_el = els[0]
                    break
            except Exception:
                pass
        if not post_el:
            try:
                post_el = driver.find_element(By.TAG_NAME, "body")
            except Exception:
                pass
                
        if not open_comments(driver, post_el):
            logger.warning("  ❌ Could not open comments section on post page")
            continue
        human_delay(2.0, 3.0)
        
        # Split into main comment + referral if separated by double newline
        paragraphs = [p.strip() for p in comment_text.split("\n\n") if p.strip()]
        main_comment = paragraphs[0] if paragraphs else comment_text
        
        success = post_comment_to_box(driver, main_comment)
        if success:
            record_comment(conn, post_url, name, post_text, main_comment, comment_mode="sent_invite_followup", second_comment_status="na")
            successful_count += 1
            increment_progress(1)
            logger.info(f"  🎉 Comment successfully posted on {name}'s post! ({successful_count}/{max_to_process})")
            beep_success()
            
            # Update state in JSON file
            candidate["commented"] = True
            try:
                with open(json_path, "w", encoding="utf-8") as f:
                    json.dump(candidates, f, indent=2)
                logger.info(f"  💾 Updated state for {name} in pending_invite_comments.json")
            except Exception as save_err:
                logger.error(f"  Failed to save JSON state: {save_err}")
                
            if successful_count >= max_to_process:
                break
            else:
                human_delay(BETWEEN_COMMENTS_MIN, BETWEEN_COMMENTS_MAX)
        else:
            logger.warning("  ❌ Failed to submit comment box")

    return True


def run_task43_vc_founders_comment(driver, conn, repost_with_thoughts=False):
    """
    Task 43/New Option: Comment on posts of VC Founders & partners.
    Processes up to 2 candidates per execution.
    State is persisted in E:\\Claudes\\Script_to_run_all_LinkedIn_Instagram_scripts\\pending_vc_comments.json
    """
    import os
    import json
    import time
    from selenium.webdriver.common.by import By
    from Zlinkedin_config import SCRIPT_DIR, logger, JS_FIND_POSTS, JS_FIND_PERMALINK, JS_FIND_TEXT, BETWEEN_COMMENTS_MIN, BETWEEN_COMMENTS_MAX
    from Zlinkedin_prompts import generate_intelligent_comment
    
    json_path = os.path.join(SCRIPT_DIR, "data", "pending_vc_comments.json")
    candidates = []
    if os.path.exists(json_path):
        try:
            with open(json_path, "r", encoding="utf-8") as f:
                candidates = json.load(f)
        except Exception as e:
            logger.error(f"  ❌ Failed to load VC comments JSON: {e}")
            return True

    # Find pending candidates
    pending = [c for c in candidates if c.get("commented") is False]
    if not pending:
        logger.info("  🎉 No pending VC candidates left in pending_vc_comments.json!")
        return True

    # Shuffle the list of pending candidates to select on a random basis
    random.shuffle(pending)
    logger.info(f"  📋 Found {len(pending)} pending VC candidates to process (randomized selection).")
    
    successful_count = 0
    max_to_process = 2
    
    for candidate in pending:
        if successful_count >= max_to_process:
            break
            
        name = candidate["name"]
        profile_url = candidate["url"]
        logger.info(f"\n👉 Processing candidate: {name} | {profile_url}")
        
        # 1. Extract LinkedIn ID
        url_clean = profile_url.rstrip("/")
        linkedin_id = url_clean.split("/")[-1]
        
        # 2. Try Google Search strategy first
        google_query = f"site:linkedin.com/posts {linkedin_id}"
        google_url = f"https://www.google.com/search?q=site:linkedin.com/posts+{linkedin_id}"
        logger.info(f"  🔍 Searching Google: {google_query}")
        
        post_urls = []
        try:
            driver.get(google_url)
            human_delay(3.0, 5.0)
            
            # Check for CAPTCHA/block
            page_text = driver.execute_script("return document.body.innerText || '';")
            if "unusual traffic" in page_text.lower() or "recaptcha" in page_text.lower() or "captcha" in page_text.lower():
                logger.info("\n" + "🛑" * 30)
                logger.info("   [CAPTCHA DETECTED] Google search triggered a CAPTCHA.")
                logger.info("   Please solve the CAPTCHA in the Firefox window now!")
                logger.info("   The script will wait up to 60 seconds for you to solve it...")
                logger.info("🛑" * 30 + "\n")
                
                # Speak to alert the user immediately
                from Zlinkedin_utils import speak_text
                speak_text("Google captcha detected. Please solve it.")
                
                solved = False
                start_captcha_wait = time.time()
                while time.time() - start_captcha_wait < 60.0:
                    time.sleep(1.5)
                    try:
                        curr_text = driver.execute_script("return document.body.innerText || '';")
                        if not ("unusual traffic" in curr_text.lower() or "recaptcha" in curr_text.lower() or "captcha" in curr_text.lower()):
                            # Double check if any search result links are visible
                            links_check = driver.find_elements(By.TAG_NAME, "a")
                            has_results_link = any("linkedin.com" in (l.get_attribute("href") or "") for l in links_check)
                            if has_results_link:
                                logger.info("   🎉 CAPTCHA solved! Google search results detected.")
                                solved = True
                                break
                    except Exception:
                        pass
                
                if not solved:
                    logger.warning("  ⚠️ CAPTCHA was not solved in 60 seconds. Continuing with fallback...")
            
            # Re-read page text to scrape if solved or not blocked
            page_text = driver.execute_script("return document.body.innerText || '';")
            if not ("unusual traffic" in page_text.lower() or "recaptcha" in page_text.lower() or "captcha" in page_text.lower()):
                # Find all links containing linkedin.com/posts/
                links = driver.find_elements(By.TAG_NAME, "a")
                for l in links:
                    try:
                        href = l.get_attribute("href") or ""
                        if "linkedin.com/posts/" in href:
                            clean_href = href.split("?")[0]
                            # Verify that it contains the ID
                            if linkedin_id.lower() in clean_href.lower():
                                if clean_href not in post_urls:
                                    post_urls.append(clean_href)
                    except Exception:
                        pass
                logger.info(f"  🔍 Google found {len(post_urls)} post URL(s)")
            else:
                logger.warning("  ⚠️ Google Search is still blocked by CAPTCHA.")
        except Exception as google_err:
            logger.warning(f"  ⚠️ Google Search failed: {google_err}")
            
        # 3. Fallback to LinkedIn feed page if no URLs found via Google
        if not post_urls:
            logger.info("  🔄 Falling back to LinkedIn feed tab...")
            if "/company/" in url_clean.lower():
                posts_url = url_clean if url_clean.endswith("/posts") else f"{url_clean}/posts/"
            else:
                posts_url = url_clean if url_clean.endswith("/recent-activity/shares") else f"{url_clean}/recent-activity/shares/"
                
            logger.info(f"  🔗 Navigating to feed: {posts_url}")
            try:
                driver.get(posts_url)
                human_delay(3.0, 5.0)
            except Exception as posts_err:
                logger.warning(f"  Failed to load posts URL: {posts_err}")
                continue
                
            # Wait for posts to load on the activity feed page (max 8 seconds)
            start = time.time()
            posts_found = False
            posts = []
            while time.time() - start < 8.0:
                posts = js(driver, JS_FIND_POSTS) or []
                if len(posts) >= 1:
                    posts_found = True
                    break
                    
                has_no_activity = driver.execute_script("""
                    const text = document.body.innerText || "";
                    return text.includes("hasn't posted lately") || 
                           text.includes("has no recent activity") || 
                           text.includes("No posts to show") ||
                           text.includes("No updates yet") ||
                           text.includes("No recent updates");
                """)
                if has_no_activity:
                    logger.info("  ℹ️ Page indicates this profile has no recent posts/activity.")
                    break
                    
                scroll_down(driver, px=400)
                human_delay(1.0, 1.5)
                
            if not posts_found:
                logger.warning(f"  ⚠️ No posts found on {name}'s feed. Marking as having no posts.")
                candidate["commented"] = "no_posts"
                try:
                    with open(json_path, "w", encoding="utf-8") as f:
                        json.dump(candidates, f, indent=2)
                except Exception as save_err:
                    logger.error(f"  Failed to save JSON state: {save_err}")
                continue
                
            logger.info(f"  Found {len(posts)} posts on feed. Scanning for first eligible post...")
            for post in posts[:5]:
                try:
                    p_url = (js(driver, JS_FIND_PERMALINK, post) or get_post_permalink_via_menu(driver, post) or "")
                    if p_url:
                        post_urls.append(p_url)
                except Exception:
                    pass

        # 4. Now process the post URLs (Google results or Feed results)
        candidate_post = None
        post_url = ""
        post_text = ""
        post_el = None
        
        for p_url in post_urls:
            p_url_clean = p_url.split("?")[0].rstrip("/")
            
            logger.info(f"  🔗 Navigating to candidate post page: {p_url_clean}")
            try:
                driver.get(p_url_clean)
                human_delay(3.0, 4.0)
            except Exception:
                continue
                
            # Find post element on post page
            temp_post_el = None
            for sel in ['[data-urn*="activity"]', '[data-urn*="ugcPost"]', 'article', 'div[role="article"]', 'main']:
                try:
                    els = driver.find_elements(By.CSS_SELECTOR, sel)
                    if els:
                        temp_post_el = els[0]
                        break
                except Exception:
                    pass
            if not temp_post_el:
                try:
                    temp_post_el = driver.find_element(By.TAG_NAME, "body")
                except Exception:
                    pass
                    
            p_text = (js(driver, JS_FIND_TEXT, temp_post_el) or "").strip()
            if not p_text:
                try:
                    p_text = driver.find_element(By.TAG_NAME, "body").text.strip()
                except Exception:
                    pass
                    
            if already_commented(conn, p_url_clean, p_text):
                logger.info("  Already commented on this post — skipping")
                continue
                
            candidate_post = temp_post_el
            post_el = temp_post_el
            post_url = p_url_clean
            post_text = p_text
            break
            
        if not candidate_post:
            logger.info(f"  ⏭️ No eligible posts found for {name}. Marking as skipped/no new posts.")
            candidate["commented"] = "no_eligible_posts"
            try:
                with open(json_path, "w", encoding="utf-8") as f:
                    json.dump(candidates, f, indent=2)
            except Exception as save_err:
                logger.error(f"  Failed to save JSON state: {save_err}")
            continue

        # Let's write the comment!
        logger.info(f"  🎯 Found target post: {post_url}")
        logger.info(f"  📝 Post snippet: {post_text[:100]}...")
        
        # Use vc_founders mode to write comment
        comment_text = generate_intelligent_comment(post_text, mode="vc_founders", author_name=name)
        logger.info(f"  💬 Comment generated: {comment_text}")
                
        # Split into main comment + referral if separated by double newline
        paragraphs = [p.strip() for p in comment_text.split("\n\n") if p.strip()]
        main_comment = paragraphs[0] if paragraphs else comment_text

        if repost_with_thoughts:
            logger.info("  🔁 Mode: Repost with thoughts (Bypassing direct comment box)")
            # 1. Like the post (always a good engagement)
            logger.info("  ❤️ Attempting to Like the post...")
            try:
                like_status = click_like_button(driver, post_el)
                if like_status == "already_liked":
                    logger.info("  Post was already liked.")
                elif like_status:
                    logger.info("  Post liked successfully.")
                else:
                    logger.warning("  Could not like post.")
            except Exception as le:
                logger.error(f"  Error trying to like post: {le}")

            # 2. Repost with thoughts
            success = repost_post_with_thoughts(driver, main_comment, post_el)
            if success:
                record_comment(conn, post_url, name, post_text, main_comment, comment_mode="vc_founders", second_comment_status="na")
                successful_count += 1
                increment_progress(1)
                logger.info(f"  🎉 Post successfully reposted with thoughts! ({successful_count}/{max_to_process})")
                beep_success()
                
                # Update state in JSON file
                candidate["commented"] = True
                try:
                    with open(json_path, "w", encoding="utf-8") as f:
                        json.dump(candidates, f, indent=2)
                    logger.info(f"  💾 Updated state for {name} in pending_vc_comments.json")
                except Exception as save_err:
                    logger.error(f"  Failed to save JSON state: {save_err}")
                    
                if successful_count >= max_to_process:
                    break
                else:
                    human_delay(BETWEEN_COMMENTS_MIN, BETWEEN_COMMENTS_MAX)
            else:
                logger.warning("  ❌ Failed to repost with thoughts")
        else:
            if not open_comments(driver, post_el):
                logger.warning("  ❌ Could not open comments section on post page")
                continue
            human_delay(2.0, 3.0)
            
            success = post_comment_to_box(driver, main_comment, manual_debug_pause=True)
            if success:
                record_comment(conn, post_url, name, post_text, main_comment, comment_mode="vc_founders", second_comment_status="na")
                successful_count += 1
                increment_progress(1)
                logger.info(f"  🎉 Comment successfully posted on {name}'s post! ({successful_count}/{max_to_process})")
                
                # --- LIKE & REPOST ---
                logger.info("  ❤️ Attempting to Like the post...")
                try:
                    like_status = click_like_button(driver, post_el)
                    if like_status == "already_liked":
                        logger.info("  Post was already liked.")
                    elif like_status:
                        logger.info("  Post liked successfully.")
                    else:
                        logger.warning("  Could not like post.")
                except Exception as le:
                    logger.error(f"  Error trying to like post: {le}")

                logger.info("  🔁 Attempting to Repost (without thoughts)...")
                try:
                    repost_status = click_repost_without_thoughts(driver, post_el)
                    if repost_status:
                        logger.info("  Post reposted successfully.")
                    else:
                        logger.warning("  Could not repost post.")
                except Exception as re_err:
                    logger.error(f"  Error trying to repost post: {re_err}")
                # ---------------------
                
                beep_success()
                
                # Update state in JSON file
                candidate["commented"] = True
                try:
                    with open(json_path, "w", encoding="utf-8") as f:
                        json.dump(candidates, f, indent=2)
                    logger.info(f"  💾 Updated state for {name} in pending_vc_comments.json")
                except Exception as save_err:
                    logger.error(f"  Failed to save JSON state: {save_err}")
                    
                if successful_count >= max_to_process:
                    break
                else:
                    human_delay(BETWEEN_COMMENTS_MIN, BETWEEN_COMMENTS_MAX)
            else:
                logger.warning("  ❌ Failed to submit comment box")

    return True


def click_repost_without_thoughts(driver, post_el):
    """
    Find and click the Repost button on a post, then select the direct 'Repost' option (without thoughts).
    Returns True on success, False otherwise.
    """
    try:
        # Scroll the post into view
        driver.execute_script("arguments[0].scrollIntoView({block:'center'});", post_el)
        human_delay(1.0, 1.5)

        # 1. Find the main repost button
        all_btns = post_el.find_elements(By.CSS_SELECTOR, "button, [role='button']")
        repost_btn = None
        for btn in all_btns:
            try:
                if not btn.is_displayed():
                    continue
                label = (btn.get_attribute("aria-label") or "").lower()
                text = (btn.text or "").lower().strip()
                
                # Match repost/share button
                if "repost" in label or "repost" in text or "share" in label or "share" in text:
                    # Exclude buttons like 'like', 'comment', 'send'
                    if any(x in label or x in text for x in ["like", "comment", "send"]):
                        continue
                    repost_btn = btn
                    break
            except Exception:
                pass

        if not repost_btn:
            logger.warning("  ⚠️ Main Repost/Share button not found on post")
            return False

        # Click the repost/share button to open dropdown
        driver.execute_script("arguments[0].scrollIntoView({block:'center'});", repost_btn)
        human_delay(0.5, 1.0)
        try:
            repost_btn.click()
            logger.info("  🖱️ Clicked main Repost button (native)")
        except Exception:
            driver.execute_script("arguments[0].click();", repost_btn)
            logger.info("  🖱️ Clicked main Repost button (JS)")

        human_delay(1.5, 2.5)

        # 2. Find the direct 'Repost' option in the dropdown
        # Direct option usually contains text exactly "Repost" or doesn't contain "thoughts"
        dropdown_items = driver.find_elements(By.CSS_SELECTOR, "[role='menuitem'], .artdeco-dropdown__item, button, span")
        direct_repost_option = None
        
        for item in dropdown_items:
            try:
                if not item.is_displayed():
                    continue
                text = (item.text or "").strip()
                text_lower = text.lower()
                # Check for "repost" but not "thoughts"
                if "repost" in text_lower and "thoughts" not in text_lower:
                    direct_repost_option = item
                    break
            except Exception:
                pass

        if not direct_repost_option:
            logger.warning("  ⚠️ 'Repost' (without thoughts) option not found in dropdown")
            return False

        # Click the direct repost option
        try:
            direct_repost_option.click()
            logger.info("  ✅ Reposted without thoughts (native)")
        except Exception:
            driver.execute_script("arguments[0].click();", direct_repost_option)
            logger.info("  ✅ Reposted without thoughts (JS)")

        human_delay(1.5, 2.5)
        return True
    except Exception as e:
        logger.error(f"click_repost_without_thoughts error: {e}")
        return False


def repost_post_with_thoughts(driver, comment_text, post_el):
    """
    Find and click the Repost button on a post, click 'Repost with your thoughts',
    write the comment in the popup textbox, and click the 'Post' button.
    """
    try:
        from selenium.webdriver.common.by import By
        from selenium.webdriver.common.keys import Keys
        from selenium.webdriver.common.action_chains import ActionChains
        from Zlinkedin_config import logger
        from Zlinkedin_utils import human_delay
        import time

        driver.execute_script("arguments[0].scrollIntoView({block:'center'});", post_el)
        human_delay(1.0, 1.5)

        # 1. Find the main repost button using DOM traversal that excludes nested/embedded cards
        repost_btn = None
        try:
            repost_btn = driver.execute_script("""
                const btns = Array.from(document.querySelectorAll('button'));
                const candidates = [];
                for (const btn of btns) {
                    // Must be visible and have layout representation
                    if (!btn.offsetHeight && !btn.offsetWidth) continue;
                    
                    const label = (btn.getAttribute('aria-label') || '').toLowerCase();
                    const text = (btn.textContent || '').toLowerCase().trim();
                    
                    // Match repost or share but exclude other standard action labels
                    if (label.includes('repost') || text.includes('repost') || label.includes('share') || text.includes('share')) {
                        if (label.includes('like') || text.includes('like') || 
                            label.includes('comment') || text.includes('comment') || 
                            label.includes('send') || text.includes('send')) {
                            continue;
                        }
                        
                        // Check if this button is inside an embedded card or shared update wrapper
                        let isEmbedded = false;
                        let p = btn.parentElement;
                        while (p) {
                            const cls = (p.className || '');
                            if (typeof cls === 'string' && (
                                cls.includes('feed-shared-mini-update') || 
                                cls.includes('feed-shared-update-v2__content') || 
                                cls.includes('feed-shared-update__embedded-type') || 
                                cls.includes('embedded') ||
                                cls.includes('update-v2__content')
                            )) {
                                isEmbedded = true;
                                break;
                            }
                            p = p.parentElement;
                        }
                        candidates.push({ btn, isEmbedded });
                    }
                }
                
                // Prioritize non-embedded buttons (top-level repost button of the parent card)
                const best = candidates.find(c => !c.isEmbedded) || candidates[0];
                return best ? best.btn : null;
            """)
        except Exception as e:
            logger.debug(f"JS repost button scanner failed: {e}")

        if not repost_btn:
            logger.warning("  ⚠️ Main Repost/Share button not found on page")
            return False

        # Click the repost button natively first
        driver.execute_script("arguments[0].scrollIntoView({block:'center'});", repost_btn)
        human_delay(0.5, 1.0)
        try:
            repost_btn.click()
            logger.info("  🖱️ Clicked main Repost button (native)")
        except Exception:
            driver.execute_script("arguments[0].click();", repost_btn)
            logger.info("  🖱️ Clicked main Repost button (JS)")

        # Wait up to 1.5 seconds and verify if a dropdown has appeared
        human_delay(1.0, 1.5)
        
        # Check if dropdown has appeared. If not, trigger a JS click fallback on the repost button
        dropdown_visible = driver.execute_script("""
            return !!document.querySelector('.artdeco-dropdown__content--visible, [class*="dropdown-menu"]');
        """)
        if not dropdown_visible:
            logger.warning("  ⚠️ Dropdown not visible after native click. Retrying with JS click fallback...")
            try:
                driver.execute_script("arguments[0].click();", repost_btn)
            except Exception:
                pass
            human_delay(1.5, 2.0)

        # 2. Find the 'Repost with your thoughts' option in the visible dropdown overlay
        thoughts_option = None
        start_t = time.time()
        while time.time() - start_t < 4.0:
            try:
                thoughts_option = driver.execute_script("""
                    const visibleDropdowns = Array.from(document.querySelectorAll(
                        '.artdeco-dropdown__content--visible, [class*="dropdown-menu"], .artdeco-dropdown__content'
                    ));
                    for (const d of visibleDropdowns) {
                        const items = Array.from(d.querySelectorAll('div, button, li, span, [role="menuitem"], .artdeco-dropdown__item'));
                        for (const item of items) {
                            const txt = (item.textContent || '').trim().toLowerCase();
                            if (txt.includes('thoughts') || txt.includes('repost with')) {
                                return item;
                            }
                        }
                    }
                    return null;
                """)
                if thoughts_option:
                    break
            except Exception:
                pass
            time.sleep(0.3)

        if not thoughts_option:
            logger.warning("  ⚠️ 'Repost with your thoughts' option not found in dropdown")
            return False

        # Click the 'Repost with thoughts' option
        try:
            thoughts_option.click()
            logger.info("  ✅ Clicked 'Repost with thoughts' (native)")
        except Exception:
            driver.execute_script("arguments[0].click();", thoughts_option)
            logger.info("  ✅ Clicked 'Repost with thoughts' (JS)")

        # Wait for the pop-up modal to open
        human_delay(2.5, 4.0)

        # 3. Locate the contenteditable textbox in the popup
        # Cursor should be in it by default, but let's locate it to paste text
        editor = None
        for sel in [
            ".share-creation-state__text-editor [contenteditable='true']",
            "div[role='textbox'][contenteditable='true']",
            "div[role='textbox']",
            "[contenteditable='true']"
        ]:
            try:
                els = driver.find_elements(By.CSS_SELECTOR, sel)
                for el in els:
                    if el.is_displayed():
                        editor = el
                        break
                if editor:
                    break
            except Exception:
                pass

        if not editor:
            # Fallback: try active element
            try:
                active_el = driver.switch_to.active_element
                if active_el and active_el.get_attribute("contenteditable") == "true":
                    editor = active_el
            except Exception:
                pass

        if not editor:
            logger.warning("  ⚠️ Could not locate the popup textbox editor. Trying direct key sending...")
        else:
            # Focus and click editor
            try:
                driver.execute_script("arguments[0].focus();", editor)
                human_delay(0.3, 0.6)
                editor.click()
                human_delay(0.5, 0.8)
            except Exception:
                pass

        # Write text using clipboard paste (Strategy A)
        typed_ok = False
        from Zlinkedin_utils import _write_clipboard
        if _write_clipboard(comment_text):
            human_delay(0.3, 0.5)
            ActionChains(driver).key_down(Keys.CONTROL).send_keys('v').key_up(Keys.CONTROL).perform()
            human_delay(1.0, 1.5)
            typed_ok = True

        if not typed_ok:
            # Fallback: native keys
            try:
                if editor:
                    editor.send_keys(comment_text)
                else:
                    ActionChains(driver).send_keys(comment_text).perform()
                typed_ok = True
            except Exception as e:
                logger.warning(f"  Fallback typing in modal failed: {e}")

        # Fire React events & native keypress to dirty state
        try:
            target_el = editor if editor else driver.switch_to.active_element
            driver.execute_script("""
                const box = arguments[0];
                ['input','change','keyup','keydown'].forEach(ev =>
                    box.dispatchEvent(new Event(ev, {bubbles:true,cancelable:true})));
                box.dispatchEvent(new InputEvent('input',{bubbles:true,data:box.textContent}));
            """, target_el)
            human_delay(0.5, 1.0)
            
            # Send Space + Backspace natively
            target_el.send_keys(Keys.SPACE)
            human_delay(0.2, 0.4)
            target_el.send_keys(Keys.BACKSPACE)
            human_delay(0.5, 1.0)
        except Exception:
            pass

        # 4. Find the 'Post' button inside the popup modal
        post_btn = None
        for sel in [
            "button.share-actions__post-button",
            "button.artdeco-button--primary",
            "button[type='button']"
        ]:
            try:
                btns = driver.find_elements(By.CSS_SELECTOR, sel)
                for btn in btns:
                    if btn.is_displayed() and (btn.text or "").strip().lower() == "post":
                        post_btn = btn
                        break
                if post_btn:
                    break
            except Exception:
                pass

        if not post_btn:
            # Walk all buttons on page
            try:
                for btn in driver.find_elements(By.TAG_NAME, "button"):
                    if btn.is_displayed() and (btn.text or "").strip().lower() == "post":
                        post_btn = btn
                        break
            except Exception:
                pass

        if not post_btn:
            logger.warning("  ⚠️ 'Post' button not found inside popup")
            return False

        # Click the Post button
        driver.execute_script("arguments[0].scrollIntoView({block:'center'});", post_btn)
        human_delay(0.5, 1.0)
        
        # Click it
        try:
            # Strip disabled if any
            if post_btn.get_attribute("disabled") or post_btn.get_attribute("aria-disabled") == "true":
                driver.execute_script(
                    "arguments[0].removeAttribute('disabled');"
                    "arguments[0].removeAttribute('aria-disabled');", post_btn)
                human_delay(0.5, 0.8)
            
            from Zlinkedin_utils import human_mouse_click
            human_mouse_click(driver, post_btn)
            logger.info("  🖱️ Clicked 'Post' button (human click)")
        except Exception:
            driver.execute_script("arguments[0].click();", post_btn)
            logger.info("  🖱️ Clicked 'Post' button (JS click)")

        # Verify that the modal closes
        human_delay(2.0, 3.5)
        is_closed = True
        try:
            if post_btn.is_displayed():
                is_closed = False
        except Exception:
            pass  # stale element -> button is gone -> success!

        if is_closed:
            logger.info("  ✅ Repost with thoughts submitted successfully (modal closed)")
            return True
        else:
            logger.warning("  ⚠️ Popup modal did not close. Trying direct JS click again...")
            try:
                driver.execute_script("arguments[0].click();", post_btn)
                human_delay(2.0, 3.0)
                if not post_btn.is_displayed():
                    logger.info("  ✅ Repost with thoughts submitted on second click")
                    return True
            except Exception:
                pass
            return False
            
    except Exception as e:
        logger.error(f"repost_post_with_thoughts error: {e}")
        return False


def run_task44_connect_tpo(driver, conn):
    """
    Task 44: Connect to TPO of colleges and institutes without custom note.
    Processes up to 2 connection invitations per execution across up to 5 pages.
    """
    import re
    import time
    from selenium.webdriver.common.by import By
    from Zlinkedin_config import logger, LOG_DIR
    from Zlinkedin_utils import human_delay, beep_success, log_page_diagnostic, speak_text, scroll_down
    from Zlinkedin_tasks import open_new_tab
    
    # Check daily connection invitation limit (safety limit of 8 per day)
    today_sent_count = 0
    MAX_INVITES_PER_DAY = 16
    MAX_INVITES_THIS_RUN = 4
    try:
        c = conn.cursor()
        c.execute("""
            SELECT COUNT(*) FROM sent_connections 
            WHERE strftime('%Y-%m-%d', sent_at) = strftime('%Y-%m-%d', 'now')
        """)
        today_sent_count = c.fetchone()[0]
        logger.info(f"  📊 Total connection requests sent today: {today_sent_count}/{MAX_INVITES_PER_DAY}")
    except Exception as db_err:
        logger.warning(f"Error querying daily count from DB: {db_err}")

    if today_sent_count >= MAX_INVITES_PER_DAY:
        msg = f"⚠️ Daily connection invitation limit of {MAX_INVITES_PER_DAY} reached for today!"
        logger.warning(f"  {msg}")
        speak_text("LinkedIn daily connection limit reached.")
        return True

    base_search_url = "https://www.linkedin.com/search/results/people/?keywords=TPO%20OR%20%22Training%20and%20Placement%20Officer%22%20OR%20%22Placement%20Officer%22&origin=FACETED_SEARCH&network=%5B%22S%22%5D"

    current_page = 1
    max_pages_to_scan = 5
    successful_invites = 0
    tab_opened = False

    while current_page <= max_pages_to_scan:
        if today_sent_count >= MAX_INVITES_PER_DAY or successful_invites >= MAX_INVITES_THIS_RUN:
            break

        page_url = base_search_url if current_page == 1 else f"{base_search_url}&page={current_page}"
        logger.info(f"\n📄 --- SCANNING SEARCH RESULTS PAGE {current_page} ---")
        logger.info(f"  🔗 Navigating to TPO search results: {page_url}")

        try:
            if not tab_opened:
                open_new_tab(driver, page_url)
                tab_opened = True
            else:
                driver.get(page_url)
            human_delay(4.0, 6.0)
        except Exception as nav_err:
            logger.error(f"❌ Navigation failed: {nav_err}")
            break

        cur = driver.current_url.lower()
        if any(x in cur for x in ["login", "authwall", "signup", "checkpoint"]):
            logger.error("❌ Not logged in")
            return "not_logged_in"

        # Wait for search results/cards to load
        start_time = time.time()
        cards_found = False
        cards = []
        card_selectors = [
            "div[role='listitem']",
            "[role='listitem']",
            "li.reusable-search__result-container",
            ".reusable-search__result-container",
            "li.entity-result",
            ".entity-result",
            ".entity-result__item",
            "[data-chameleon-result-urn]"
        ]
        
        selected_selector = ""
        while time.time() - start_time < 12:
            for sel in card_selectors:
                found_els = driver.find_elements(By.CSS_SELECTOR, sel)
                valid_cards = []
                for el in found_els:
                    try:
                        links = el.find_elements(By.TAG_NAME, "a")
                        has_profile = any("/in/" in (l.get_attribute("href") or "") for l in links)
                        if has_profile:
                            valid_cards.append(el)
                    except Exception:
                        pass
                if len(valid_cards) >= 1:
                    cards = valid_cards
                    cards_found = True
                    selected_selector = sel
                    break
            if cards_found:
                break
            scroll_down(driver, px=400)
            human_delay(1.0, 1.5)

        if not cards_found:
            logger.warning(f"⚠️ No TPO search result cards found on page {current_page}.")
            current_page += 1
            continue

        # Scan cards for candidates
        logger.info(f"  Found {len(cards)} search results on page {current_page}.")
        candidates = []  # list of (card, name, headline, connect_btn)

        for card in cards:
            try:
                # Find Connect button
                clickables = card.find_elements(By.XPATH, ".//button | .//a")
                card_connect_btn = None
                for elem in clickables:
                    elem_text = (elem.get_attribute("textContent") or "").strip().lower()
                    aria_label = (elem.get_attribute("aria-label") or "").strip().lower()
                    
                    is_connect = ("connect" in elem_text or "connect" in aria_label)
                    if is_connect and (len(elem_text) < 40 or len(aria_label) < 40):
                        if not any(x in elem_text or x in aria_label for x in ["message", "pending", "follow"]):
                            card_connect_btn = elem
                            break
                if not card_connect_btn:
                    continue

                # Extract name
                links = card.find_elements(By.TAG_NAME, "a")
                profile_links = [l for l in links if "/in/" in (l.get_attribute("href") or "")]
                
                clean_name = ""
                for pl in profile_links:
                    txt = (pl.text or pl.get_attribute("textContent") or "").strip()
                    if txt:
                        clean_name = txt.split('\n')[0].strip()
                        clean_name = re.sub(r'\s*•\s*(?:2nd|3rd\+).*', '', clean_name, flags=re.IGNORECASE)
                        clean_name = re.sub(r'\s*\.\s*(?:2nd|3rd\+).*', '', clean_name, flags=re.IGNORECASE)
                        break

                if not clean_name:
                    continue

                # Extract headline
                paras = card.find_elements(By.TAG_NAME, "p")
                headline = ""
                if len(paras) >= 2:
                    headline = (paras[1].get_attribute("textContent") or "").strip()
                if not headline:
                    subtitle_els = card.find_elements(By.CSS_SELECTOR, ".entity-result__primary-subtitle")
                    headline = (subtitle_els[0].get_attribute("textContent") or "").strip() if subtitle_els else ""

                # Check if already sent
                c = conn.cursor()
                c.execute("SELECT id FROM sent_connections WHERE name = ? OR headline = ?", (clean_name, headline))
                if c.fetchone():
                    logger.info(f"  ⏭️ Already sent to {clean_name} — skipping")
                    continue

                candidates.append((card, clean_name, headline, card_connect_btn))
            except Exception as card_err:
                logger.debug(f"Error scanning card: {card_err}")
                continue

        if not candidates:
            logger.warning(f"⚠️ No new eligible connection candidates found on page {current_page}. Moving to next page...")
            current_page += 1
            human_delay(2.0, 3.0)
            continue

        logger.info(f"  👥 {len(candidates)} eligible candidate(s) found on page {current_page} — trying to connect (without note).")
        
        # Connect to candidates on this page
        for idx, (card, target_name, target_headline, connect_btn) in enumerate(candidates):
            if today_sent_count >= MAX_INVITES_PER_DAY or successful_invites >= MAX_INVITES_THIS_RUN:
                break

            logger.info(f"\n  ▶ Trying candidate {idx+1}/{len(candidates)}: {target_name}")
            logger.info(f"    Headline: {target_headline}")

            try:
                # Re-locate to avoid stale element references
                try:
                    re_located = False
                    for fresh_card in driver.find_elements(By.CSS_SELECTOR, "div[role='listitem'], li.reusable-search__result-container, li.entity-result, .entity-result"):
                        card_text = (fresh_card.get_attribute("textContent") or "").strip()
                        if target_name.split()[0].lower() in card_text.lower():
                            for elem in fresh_card.find_elements(By.XPATH, ".//button | .//a"):
                                elem_text = (elem.get_attribute("textContent") or "").strip().lower()
                                aria_label = (elem.get_attribute("aria-label") or "").strip().lower()
                                if "connect" in elem_text or "connect" in aria_label:
                                    if not any(x in elem_text or x in aria_label for x in ["message", "pending", "follow"]):
                                        connect_btn = elem
                                        re_located = True
                                        break
                        if re_located:
                            break
                except Exception:
                    pass

                # Scroll into view and click
                driver.execute_script("arguments[0].scrollIntoView({block:'center'});", connect_btn)
                human_delay(0.5, 1.0)
                logger.info("    👉 Clicking Connect button...")
                try:
                    connect_btn.click()
                except Exception:
                    driver.execute_script("arguments[0].click();", connect_btn)
                human_delay(2.0, 3.5)

                # Check if modal/dialog appeared
                outlet = None
                try:
                    outlet = driver.find_element(By.ID, "interop-outlet")
                except Exception:
                    pass

                modal_appeared = False
                try:
                    if outlet:
                        modal_appeared = driver.execute_script(
                            "var r=arguments[0].shadowRoot; return r ? r.querySelectorAll('button, textarea').length > 0 : false;",
                            outlet
                        )
                    if not modal_appeared:
                        modal_appeared = bool(driver.find_elements(By.XPATH,
                            "//div[@role='dialog'] | //div[contains(@class,'modal')] | //textarea"))
                except Exception:
                    pass

                if not modal_appeared:
                    btn_text_after = ""
                    try:
                        btn_text_after = (connect_btn.get_attribute("textContent") or connect_btn.text or "").strip().lower()
                    except Exception:
                        pass
                        
                    if "pending" in btn_text_after or "sent" in btn_text_after or "withdraw" in btn_text_after:
                        logger.info(f"    ✅ Connection sent directly (no popup) for {target_name}!")
                        c = conn.cursor()
                        c.execute("INSERT INTO sent_connections (name, headline, message) VALUES (?, ?, ?)",
                                  (target_name, target_headline, "[Sent without note directly]"))
                        conn.commit()
                        successful_invites += 1
                        today_sent_count += 1
                        beep_success()
                        human_delay(5.0, 8.0)
                        continue
                    else:
                        logger.warning(f"    ⚠️ No modal appeared and button text is '{btn_text_after}' — skipping.")
                        continue

                # Click "Send without a note" button
                send_without_btn = None
                if outlet:
                    send_without_btn = driver.execute_script("""
                        var parent = arguments[0];
                        var root = parent ? parent.shadowRoot : null;
                        if (!root) return null;
                        var els = root.querySelectorAll('button');
                        for (var i = 0; i < els.length; i++) {
                            var txt = (els[i].textContent || '').trim().toLowerCase();
                            if (txt.indexOf('without') !== -1 || txt === 'send without a note') return els[i];
                        }
                        return null;
                    """, outlet)
                if not send_without_btn:
                    for elem in driver.find_elements(By.XPATH, "//button | //a"):
                        try:
                            txt = (elem.get_attribute("textContent") or elem.text or "").strip().lower()
                            if "without" in txt and ("send" in txt or "connect" in txt):
                                send_without_btn = elem; break
                        except Exception:
                            pass

                if not send_without_btn:
                    for elem in driver.find_elements(By.XPATH, "//button"):
                        try:
                            txt = (elem.get_attribute("textContent") or elem.text or "").strip().lower()
                            if txt in ["send", "submit", "send invitation"]:
                                send_without_btn = elem; break
                        except Exception:
                            pass

                if send_without_btn:
                    logger.info("    👉 Clicking 'Send without a note' button...")
                    try:
                        send_without_btn.click()
                    except Exception:
                        driver.execute_script("arguments[0].click();", send_without_btn)
                    human_delay(2.5, 4.0)
                    
                    # Verify closed
                    popup_closed = False
                    try:
                        if outlet:
                            popup_closed = not driver.execute_script("""
                                var r = arguments[0].shadowRoot;
                                if (!r) return false;
                                var els = r.querySelectorAll('button');
                                for (var i = 0; i < els.length; i++) {
                                    var txt = (els[i].textContent || '').toLowerCase();
                                    if (txt.indexOf('without') !== -1 || txt.indexOf('add a note') !== -1 || txt.indexOf('send invitation') !== -1) {
                                        return true;
                                    }
                                }
                                return false;
                            """, outlet)
                        else:
                            popup_closed = len(driver.find_elements(By.XPATH, "//div[@role='dialog'] | //div[contains(@class,'modal')]")) == 0
                    except Exception:
                        popup_closed = True

                    if popup_closed:
                        # Record in database
                        c = conn.cursor()
                        c.execute("INSERT INTO sent_connections (name, headline, message) VALUES (?, ?, ?)",
                                  (target_name, target_headline, "[Sent without note]"))
                        conn.commit()
                        logger.info(f"    ✅ Connection request (without note) recorded in DB for {target_name}!")
                        successful_invites += 1
                        today_sent_count += 1
                        beep_success()
                        human_delay(5.0, 8.0)
                    else:
                        logger.warning("    ⚠️ Popup did not close — connection request may have failed or limit warning popped up.")
                        try:
                            driver.find_element(By.XPATH, "//button[@aria-label='Dismiss'] | //button[contains(@class,'dismiss')]").click()
                        except Exception:
                            pass
                        human_delay(1.5, 2.5)
                else:
                    logger.warning("    ⚠️ 'Send without a note' button not found.")
                    try:
                        driver.find_element(By.XPATH, "//button[@aria-label='Dismiss'] | //button[contains(@class,'dismiss')]").click()
                    except Exception:
                        pass
                    human_delay(1.5, 2.5)
            except Exception as candidate_err:
                logger.error(f"    ❌ Error connecting to {target_name}: {candidate_err}")
                human_delay(2.0, 4.0)
                continue

        # Move to next page
        current_page += 1
        human_delay(2.0, 3.5)

    logger.info(f"  🏁 Task 44 finished. Sent {successful_invites} connection requests during this run.")
    return True


def run_task45_pending_invite_comments(driver, conn):
    import os
    import json
    import time
    import re
    import urllib.parse
    from selenium.webdriver.common.by import By
    from Zlinkedin_config import logger, LOG_DIR, BETWEEN_COMMENTS_MIN, BETWEEN_COMMENTS_MAX
    from Zlinkedin_utils import human_delay, scroll_down, beep_success
    from Zlinkedin_tasks import open_new_tab

    try:
        c = conn.cursor()
        c.execute("""
            CREATE TABLE IF NOT EXISTS sent_invite_comment_replies (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                profile_url TEXT UNIQUE,
                name TEXT,
                commented_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                comment_text TEXT
            )
        """)
        conn.commit()
        
        # Schema migration: Add name and comment_text columns if table existed but they didn't
        try:
            c.execute("ALTER TABLE sent_invite_comment_replies ADD COLUMN name TEXT")
            conn.commit()
        except Exception:
            pass
        try:
            c.execute("ALTER TABLE sent_invite_comment_replies ADD COLUMN comment_text TEXT")
            conn.commit()
        except Exception:
            pass
    except Exception as db_err:
        logger.warning(f"Failed to initialize/migrate sent_invite_comment_replies table: {db_err}")

    # Check already commented/skipped URLs from DB
    commented_urls = set()
    try:
        c = conn.cursor()
        c.execute("SELECT profile_url FROM sent_invite_comment_replies")
        commented_urls = {r[0].lower().strip() for r in c.fetchall()}
    except Exception as e:
        logger.warning(f"Failed to query sent_invite_comment_replies: {e}")

    # 1. Scrape the active pending invitations page
    logger.info("  🌐 Navigating to Invitation Manager (Sent) to fetch pending invites...")
    scraped_candidates = []
    try:
        driver.get("https://www.linkedin.com/mynetwork/invitation-manager/sent/")
        human_delay(4.0, 6.0)
        
        from bs4 import BeautifulSoup
        soup = BeautifulSoup(driver.page_source, "html.parser")
        
        seen_urls = set()
        links = soup.find_all("a", href=True)
        for link in links:
            href = link["href"].split("?")[0].rstrip("/")
            if "/in/" not in href or href in seen_urls:
                continue
                
            # Walk up to find a container parent that contains "Withdraw"
            parent = link.parent
            container = None
            for depth in range(1, 6):
                if not parent:
                    break
                text = parent.get_text()
                if "Withdraw" in text:
                    container = parent
                    break
                parent = parent.parent
                
            if container:
                seen_urls.add(href)
                leaf_texts = []
                for child in container.find_all(recursive=True):
                    child_text = child.get_text(strip=True)
                    if child_text and len(child.find_all()) == 0:  # Leaf text node
                        leaf_texts.append(child_text)
                        
                if len(leaf_texts) >= 2:
                    name = leaf_texts[0]
                    headline = leaf_texts[1]
                    scraped_candidates.append({
                        "name": name,
                        "headline": headline,
                        "profile_url": href
                    })
                    
        logger.info(f"  📥 Scraped {len(scraped_candidates)} active pending invitations from the webpage.")
    except Exception as e:
        logger.warning(f"  ⚠️ Failed to scrape pending invitations: {e}")
        return False

    # Filter candidates who have not been processed yet
    eligible_candidates = []
    for sc in scraped_candidates:
        url_clean = sc["profile_url"].lower().strip()
        if url_clean not in commented_urls:
            eligible_candidates.append(sc)

    if not eligible_candidates:
        logger.info("  🎉 No new pending candidates to process (all have been commented on or page is empty)!")
        return True

    logger.info(f"  📋 Found {len(eligible_candidates)} eligible pending candidates to process.")

    # 2. Extract logged-in user's name dynamically to prevent double-commenting
    my_name = ""
    try:
        my_name = driver.execute_script("""
            const img = document.querySelector('.global-nav img[alt*="profile photo"], #global-nav img[alt*="profile photo"], img.global-nav__me-photo, .global-nav__me-photo, img[class*="nav__me-photo"]');
            if (img && img.getAttribute('alt')) {
                const alt = img.getAttribute('alt').trim();
                return alt.replace("'s profile photo", "").replace("'s photo", "").replace(" profile photo", "").replace(" photo", "").trim();
            }
            const meBtn = document.querySelector('button.global-nav__me-menu-trigger, [id*="nav-settings__dropdown-trigger"]');
            if (meBtn && meBtn.getAttribute('aria-label')) {
                const label = meBtn.getAttribute('aria-label').trim();
                const match = label.match(/menu\\.\\s*([^.]+)/i);
                if (match) return match[1].trim();
            }
            return "";
        """)
    except Exception:
        pass

    if my_name:
        logger.info(f"  👤 Detected logged-in user: '{my_name}'")
    else:
        my_name = "Sandeep"
        logger.info(f"  👤 Could not auto-detect logged-in user name. Falling back to default: '{my_name}'")
    
    successful_comments = 0
    max_to_process = 2
    
    for candidate in eligible_candidates:
        if successful_comments >= max_to_process:
            break
            
        name = candidate["name"]
        headline = candidate["headline"]
        profile_url = candidate["profile_url"]
        logger.info(f"\n👉 Processing pending connection: {name} | {headline}")
        
        # Navigate to their Comments recent-activity page
        comments_url = f"{profile_url}/recent-activity/comments/"
        logger.info(f"  🔗 Navigating to comments feed: {comments_url}")
        try:
            driver.get(comments_url)
            human_delay(3.0, 4.0)
        except Exception as e:
            logger.warning(f"  ❌ Skip reason: Failed to load comments page ({e})")
            continue

        # Scroll down to ensure page elements render and load comments
        logger.info("  📜 Scrolling comments feed...")
        scroll_down(driver, px=400)
        human_delay(1.5, 2.5)
        scroll_down(driver, px=400)
        human_delay(1.5, 2.5)
        
        # Expand any collapsed replies/threads on the page so their text is visible to DOM checks
        try:
            expanded_count = driver.execute_script("""
                const expandBtns = Array.from(document.querySelectorAll('button')).filter(btn => {
                    const txt = (btn.textContent || '').trim().toLowerCase();
                    const isExpandReplies = (txt.includes('reply') || txt.includes('replies')) && txt !== 'reply';
                    const isLoadMore = txt.includes('load more') || txt.includes('load previous') || txt.includes('previous comments') || txt.includes('previous replies') || txt.includes('load more comments');
                    return (isExpandReplies || isLoadMore) && btn.offsetHeight > 0;
                });
                for (const btn of expandBtns) {
                    btn.click();
                }
                return expandBtns.length;
            """)
            if expanded_count > 0:
                logger.info(f"  📂 Expanded {expanded_count} collapsed reply thread(s) to verify history.")
                human_delay(2.0, 3.0)
        except Exception as exp_err:
            logger.debug(f"Failed to expand replies: {exp_err}")
        
        # Locate any reply buttons on the page
        reply_buttons = []
        try:
            reply_buttons = driver.find_elements(By.XPATH, "//button[contains(translate(., 'REPLY', 'reply'), 'reply')]")
        except Exception:
            pass

        # If no reply buttons, check if there is an explicit "no activity" banner
        if not reply_buttons:
            has_no_activity = driver.execute_script("""
                const text = document.body.innerText || "";
                return text.includes("hasn't commented lately") || 
                       text.includes("has no recent activity") || 
                       text.includes("No comments to show") ||
                       text.includes("No updates yet");
            """)
            if has_no_activity:
                logger.warning(f"  ⏭️ Skip reason: Profile has no recent comments activity.")
                skip_val = "SKIPPED: No comments"
            else:
                logger.warning(f"  ⏭️ Skip reason: No visible 'Reply' buttons found on the page.")
                skip_val = "SKIPPED: No reply buttons"
            
            # Record in DB as skipped so we don't block equitable distribution on next execution
            try:
                c = conn.cursor()
                c.execute("INSERT OR IGNORE INTO sent_invite_comment_replies (profile_url, name, comment_text) VALUES (?, ?, ?)",
                          (profile_url, name, skip_val))
                conn.commit()
                logger.info("  💾 Profile marked as skipped in DB for equitable distribution.")
            except Exception:
                pass
            continue

        # Locate the first comment Reply button (checking both signature phrases and actor name links)
        reply_btn = None
        try:
            reply_btn = driver.execute_script("""
                const myName = (arguments[0] || "").toLowerCase().trim();
                return (function() {
                    const cards = Array.from(document.querySelectorAll('.comments-comment-item, [data-urn*="comment"], .feed-shared-update-v2'));
                    for (const card of cards) {
                        const cardText = (card.innerText || "").toLowerCase();
                        if (cardText.includes("placementhub") || cardText.includes("campus hiring") || cardText.includes("exchange ideas") || cardText.includes("placement solution") || cardText.includes("placement experience") || cardText.includes("discuss a placement")) {
                            continue;
                        }
                        
                        // Check if myName matches any reply authors inside this card
                        if (myName) {
                            const actors = Array.from(card.querySelectorAll('.comments-comment-meta__actor-link, [class*="actor-name"], .comments-comment-item__actor-name, .update-components-actor__name'));
                            let nameFound = false;
                            for (const actor of actors) {
                                if (actor.textContent.toLowerCase().trim().includes(myName)) {
                                    nameFound = true;
                                    break;
                                }
                            }
                            if (nameFound) continue;
                        }
                        
                        const buttons = Array.from(card.querySelectorAll('button'));
                        const replyBtn = buttons.find(b => {
                            const txt = (b.textContent || '').trim().toLowerCase();
                            return txt === 'reply' || txt.includes('reply');
                        });
                        if (replyBtn) return replyBtn;
                    }
                    
                    const bodyText = (document.body.innerText || "").toLowerCase();
                    if (bodyText.includes("placementhub") || bodyText.includes("campus hiring") || bodyText.includes("exchange ideas") || bodyText.includes("placement solution") || bodyText.includes("placement experience") || bodyText.includes("discuss a placement")) {
                        return null;
                    }
                    if (myName) {
                        const allActors = Array.from(document.querySelectorAll('.comments-comment-meta__actor-link, .comments-comment-item__actor-name, .update-components-actor__name'));
                        for (const act of allActors) {
                            if (act.textContent.toLowerCase().trim().includes(myName)) {
                                return null;
                            }
                        }
                    }
                    
                    const allButtons = Array.from(document.querySelectorAll('button'));
                    return allButtons.find(b => {
                        const txt = (b.textContent || '').trim().toLowerCase();
                        return (txt === 'reply' || txt.includes('reply')) && b.offsetHeight > 0;
                    }) || null;
                })();
            """, my_name)
        except Exception as e:
            logger.debug(f"JS comment search failed: {e}")

        if not reply_btn:
            logger.warning(f"  ⏭️ Skip reason: Failed to locate Reply button in DOM.")
            continue

        # Generate personalized reply text
        def generate_custom_placement_reply(n):
            first = n.split()[0]
            # Strip any emoji or non-alphabetic chars from the first name to keep it clean
            first = re.sub(r'[^\w\s]', '', first).strip()
            return f"Hi {first}, I'd love to connect. I was involved in campus hiring during my time at IBM and am now building PlacementHub to support campus placements. I'd really value the opportunity to learn from your experience and exchange ideas."

        reply_text = generate_custom_placement_reply(name)
        logger.info(f"  💬 Generated personalized reply: '{reply_text}'")

        # Click the Reply button
        driver.execute_script("arguments[0].scrollIntoView({block:'center'});", reply_btn)
        human_delay(0.5, 1.0)
        logger.info("  👉 Clicking Reply button...")
        try:
            reply_btn.click()
        except Exception:
            driver.execute_script("arguments[0].click();", reply_btn)
        human_delay(1.5, 3.0)

        # Locate the reply editor box
        editor = None
        try:
            editor = driver.execute_script("""
                const editors = Array.from(document.querySelectorAll('div[contenteditable="true"][role="textbox"], [contenteditable="true"]'));
                return editors.find(ed => ed.offsetHeight > 0) || null;
            """)
        except Exception:
            pass

        if not editor:
            logger.warning("  ⏭️ Skip reason: Could not locate reply text editor box after clicking Reply.")
            continue

        # Type the reply comment
        try:
            editor.click()
            driver.execute_script("arguments[0].focus();", editor)
            human_delay(0.5, 1.0)
            
            # Use execCommand to insert text
            driver.execute_script("""
                var box = arguments[0];
                box.focus();
                document.execCommand('insertText', false, arguments[1]);
            """, editor, reply_text)
            human_delay(1.0, 1.5)
        except Exception:
            editor.send_keys(reply_text)

        # Locate the Reply submit button
        submit_btn = None
        try:
            submit_btn = driver.execute_script("""
                const editor = arguments[0];
                let parent = editor;
                while (parent) {
                    const btns = Array.from(parent.querySelectorAll('button'));
                    const sub = btns.find(b => {
                        const txt = (b.textContent || '').trim().toLowerCase();
                        return txt === 'reply' || txt === 'post' || b.classList.contains('comments-comment-box__submit-button');
                    });
                    if (sub) return sub;
                    parent = parent.parentElement;
                }
                return null;
            """, editor)
        except Exception:
            pass

        if not submit_btn:
            for elem in driver.find_elements(By.XPATH, "//button"):
                txt = (elem.get_attribute("textContent") or elem.text or "").strip().lower()
                if txt in ["reply", "post"] and elem.is_displayed():
                    submit_btn = elem
                    break

        if not submit_btn:
            logger.warning("  ⏭️ Skip reason: Could not locate submit Reply/Post button.")
            continue

        # Click submit button
        logger.info("  👉 Clicking submit/post reply button...")
        try:
            submit_btn.click()
        except Exception:
            driver.execute_script("arguments[0].click();", submit_btn)
        human_delay(4.0, 6.0)

        # Verify if the reply was successfully posted
        logger.info("  🔍 Verifying reply submission...")
        verified = False
        try:
            verified = driver.execute_script("""
                const replyText = arguments[0].trim();
                const bodyText = document.body.innerText || "";
                if (bodyText.includes(replyText)) return true;
                
                const editors = Array.from(document.querySelectorAll('div[contenteditable="true"][role="textbox"], [contenteditable="true"]'));
                const openEditor = editors.find(ed => ed.offsetHeight > 0 && ed.innerText.includes(replyText));
                if (openEditor) return false;
                
                return false;
            """, reply_text)
        except Exception as ver_err:
            logger.debug(f"Verification script encountered error: {ver_err}")

        if not verified:
            logger.warning(f"  ❌ Reply verification failed for {name} (reply text not found in page or editor is still open). Skipping DB record.")
            continue

        # Increment successful comments count, update progress, and beep
        successful_comments += 1
        increment_progress(1)
        beep_success()

        # Record in database
        try:
            c = conn.cursor()
            c.execute("INSERT INTO sent_invite_comment_replies (profile_url, name, comment_text) VALUES (?, ?, ?)",
                      (profile_url, name, reply_text))
            conn.commit()
            logger.info(f"  ✅ Reply successfully verified and recorded in DB for {name}!")
        except Exception as db_err:
            logger.warning(f"Failed to record comment reply in database: {db_err}")

        # Sleep 15 seconds to allow user to inspect / delete if wrong
        logger.info("  ⏳ Sleeping 15 seconds to allow manual inspection / deletion if needed...")
        time.sleep(15.0)

        # Random delay between comments
        if successful_comments < max_to_process:
            import random
            delay = random.uniform(BETWEEN_COMMENTS_MIN, BETWEEN_COMMENTS_MAX)
            logger.info(f"  ⏳ Waiting {delay:.1f}s before next comment...")
            time.sleep(delay)

    logger.info(f"  🏁 Task 45 finished. Replied to {successful_comments} comment(s).")
    return True


def run_task46_group_connect_tpo(driver, conn):
    """
    Task 46: Connect to TPO from Group members list.
    Navigates to the group page, reads members, filters for TPO / Training and Placement Officer,
    opens their profiles, follows, clicks More -> Connect, sends connection request without a note.
    Processes up to 5 connection requests per execution.
    """
    import re
    import time
    from selenium.webdriver.common.by import By
    from selenium.webdriver.common.keys import Keys
    from selenium.webdriver.common.action_chains import ActionChains
    from Zlinkedin_config import logger
    from Zlinkedin_utils import human_delay, beep_success, log_page_diagnostic, speak_text, scroll_down, open_new_tab

    # Create/alter database table to track profile URLs so we don't open them again
    try:
        c = conn.cursor()
        c.execute("""
            CREATE TABLE IF NOT EXISTS sent_connections (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                name TEXT,
                headline TEXT,
                sent_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                message TEXT,
                profile_url TEXT
            )
        """)
        conn.commit()
        
        # Schema migration: Add profile_url column if it doesn't exist
        try:
            c.execute("ALTER TABLE sent_connections ADD COLUMN profile_url TEXT")
            conn.commit()
        except Exception:
            pass
            
        # Create unique index to prevent duplicate profile url insertions and support insert-or-ignore
        try:
            c.execute("CREATE UNIQUE INDEX IF NOT EXISTS idx_sent_connections_profile_url ON sent_connections (profile_url)")
            conn.commit()
        except Exception:
            pass
    except Exception as db_err:
        logger.warning(f"Failed to initialize/migrate sent_connections table for Task 46: {db_err}")

    # Load already processed profile URLs from database
    processed_urls = set()
    try:
        c = conn.cursor()
        c.execute("SELECT profile_url FROM sent_connections WHERE profile_url IS NOT NULL")
        processed_urls = {r[0].lower().strip() for r in c.fetchall()}
    except Exception as e:
        logger.warning(f"Failed to query processed profile URLs: {e}")

    group_url = "https://www.linkedin.com/groups/10017069/members/"
    logger.info(f"\n🌐 Navigating to Group members list: {group_url}")
    
    try:
        driver.get(group_url)
        human_delay(5.0, 7.0)
    except Exception as nav_err:
        logger.error(f"❌ Navigation to group page failed: {nav_err}")
        return False

    # Check if logged in
    cur = driver.current_url.lower()
    if any(x in cur for x in ["login", "authwall", "signup", "checkpoint"]):
        logger.error("❌ Not logged in")
        return "not_logged_in"

    successful_invites = 0
    max_invites_this_run = 5
    scroll_rounds = 0
    max_scrolls = 20
    
    # Track URLs processed in this run to avoid duplicate checks
    local_processed = set()

    while successful_invites < max_invites_this_run and scroll_rounds < max_scrolls:
        # Scrape visible cards
        try:
            cards = driver.execute_script("""
                const cards = [];
                const seenUrls = new Set();
                const links = Array.from(document.querySelectorAll('a[href*="/in/"]'));
                for (const link of links) {
                    let url = link.getAttribute('href');
                    if (!url) continue;
                    url = url.split('?')[0].split('#')[0].trim();
                    if (!url.startsWith('http')) {
                        if (url.startsWith('/')) {
                            url = 'https://www.linkedin.com' + url;
                        } else {
                            url = 'https://www.linkedin.com/in/' + url;
                        }
                    }
                    
                    // Filter: must be a valid LinkedIn profile URL
                    const isProfile = url.includes('/in/') && url.includes('linkedin.com') && !url.includes('/groups/') && !url.includes('/company/') && !url.includes('/school/');
                    if (!isProfile) continue;
                    
                    if (seenUrls.has(url)) continue;
                    seenUrls.add(url);
                    
                    let name = link.textContent.trim();
                    name = name.replace("Status is offline", "").replace("Status is online", "").trim();
                    if (!name || name.includes('profile photo') || name.includes('photo') || name.length < 2) continue;
                    
                    // Find subtitle/headline
                    let parent = link.parentElement;
                    let headline = '';
                    for (let i = 0; i < 5; i++) {
                        if (!parent) break;
                        const subtitle = parent.querySelector('.artdeco-entity-lockup__subtitle, .groups-members-list__title, .artdeco-list__subtitle, .entity-result__primary-subtitle, p, [class*="subtitle"], [class*="headline"]');
                        if (subtitle && subtitle.textContent.trim()) {
                            headline = subtitle.textContent.trim();
                            break;
                        }
                        parent = parent.parentElement;
                    }
                    if (!headline && link.parentElement) {
                        headline = link.parentElement.textContent.replace(name, '').trim();
                    }
                    
                    // Check connection degree of this card
                    let cardContainer = link.parentElement;
                    while (cardContainer && !cardContainer.classList.contains('artdeco-list__item') && !cardContainer.classList.contains('groups-members-list__item') && cardContainer.tagName !== 'LI' && cardContainer.tagName !== 'DIV') {
                        cardContainer = cardContainer.parentElement;
                    }
                    const containerText = cardContainer ? (cardContainer.innerText || cardContainer.textContent || "").toLowerCase() : "";
                    const is1st = containerText.includes("1st degree") || containerText.includes("· 1st") || /\\b1st\\b/.test(containerText);
                    
                    cards.push({ name, url, headline, is1st });
                }
                return cards;
            """)
        except Exception as e:
            logger.error(f"❌ Failed to scrape visible members: {e}")
            break

        if not cards:
            logger.warning("  ⚠️ No members scraped. Scrolling down to load more...")
            scroll_down(driver, px=600)
            scroll_rounds += 1
            human_delay(2.0, 3.0)
            continue

        logger.info(f"  Scraped {len(cards)} members on current screen.")
        new_candidates_on_page = False

        for card in cards:
            if successful_invites >= max_invites_this_run:
                break

            name = card["name"]
            url = card["url"]
            headline = card["headline"]
            url_lower = url.lower().strip()
            is1st = card.get("is1st", False)

            if url_lower in processed_urls or url_lower in local_processed:
                continue

            new_candidates_on_page = True
            local_processed.add(url_lower)

            # Skip 1st degree connections immediately
            if is1st:
                logger.info(f"  ⏭️ {name} is already a 1st degree connection — skipping.")
                try:
                    c = conn.cursor()
                    c.execute("INSERT OR IGNORE INTO sent_connections (name, headline, message, profile_url) VALUES (?, ?, ?, ?)",
                              (name, headline, "[Group Connect - Skipped 1st Degree]", url_lower))
                    conn.commit()
                except Exception:
                    pass
                processed_urls.add(url_lower)
                continue

            # Check if title matches TPO / Training and Placement Officer
            headline_lower = headline.lower()
            is_tpo = ("training and placement officer" in headline_lower) or bool(re.search(r'\btpo\b', headline_lower))
            
            if not is_tpo:
                # Store in DB as skipped so we don't scan it again
                try:
                    c = conn.cursor()
                    c.execute("INSERT OR IGNORE INTO sent_connections (name, headline, message, profile_url) VALUES (?, ?, ?, ?)",
                              (name, headline, "[Group Connect - Skipped Title]", url_lower))
                    conn.commit()
                except Exception:
                    pass
                processed_urls.add(url_lower)
                continue

            logger.info(f"\n👉 Found TPO Candidate: {name} | {headline}")
            logger.info(f"  Profile URL: {url}")

            # Extract username from URL to locate element via XPATH
            match = re.search(r'/in/([^/?#]+)', url)
            if not match:
                logger.warning(f"  Could not parse username from URL: {url}. Skipping.")
                continue
            username = match.group(1)

            # Find the link element to click
            link_elem = None
            try:
                # Search for link containing this username
                xpath = f"//a[contains(@href, '/in/{username}')]"
                elems = driver.find_elements(By.XPATH, xpath)
                for el in elems:
                    if el.is_displayed():
                        link_elem = el
                        break
            except Exception as find_err:
                xpath = f"//a[contains(@href, '{username}')]"
                try:
                    elems = driver.find_elements(By.XPATH, xpath)
                    for el in elems:
                        if el.is_displayed():
                            link_elem = el
                            break
                except Exception:
                    logger.warning(f"  Error locating link element: {find_err}")

            if not link_elem:
                logger.warning("  ⏭️ Could not locate visible link element on page. Skipping.")
                continue

            # Scroll link into view
            try:
                driver.execute_script("arguments[0].scrollIntoView({block:'center'});", link_elem)
                human_delay(0.5, 1.0)
            except Exception:
                pass

            # Open in a new tab
            main_window = driver.current_window_handle
            logger.info("  👉 Ctrl+Clicking profile name/picture to open in new tab...")
            opened = False
            try:
                if link_elem:
                    driver.execute_script("arguments[0].scrollIntoView({block:'center'});", link_elem)
                    human_delay(0.5, 1.0)
                    ActionChains(driver).key_down(Keys.CONTROL).click(link_elem).key_up(Keys.CONTROL).perform()
                    human_delay(2.0, 3.5)
                    opened = True
            except Exception as click_err:
                logger.warning(f"  Ctrl+Click failed: {click_err}. Trying JS window.open...")

            if not opened:
                try:
                    driver.execute_script("window.open(arguments[0], '_blank');", url)
                    human_delay(2.0, 3.5)
                    opened = True
                except Exception as js_err:
                    logger.error(f"  ❌ JS window.open failed: {js_err}")
                    continue

            # Switch to the new tab
            if len(driver.window_handles) > 1:
                driver.switch_to.window(driver.window_handles[-1])
                # Wait up to 10s for profile details/buttons to render (React loading)
                start_wait = time.time()
                buttons_found = False
                while time.time() - start_wait < 10:
                    try:
                        btns = driver.find_elements(By.XPATH, "//button")
                        if len(btns) > 5:
                            buttons_found = True
                            break
                    except Exception:
                        pass
                    time.sleep(1)
                if not buttons_found:
                    human_delay(4.0, 6.0)
            else:
                logger.warning("  ⚠️ Profile tab did not open.")
                continue

            # Verify we are on the profile page
            profile_url_actual = driver.current_url.lower()
            if "/in/" not in profile_url_actual:
                logger.warning(f"  ⚠️ Actual page is not a profile: {profile_url_actual}. Closing tab.")
                driver.close()
                driver.switch_to.window(main_window)
                continue

            # Step 1: Click Follow
            logger.info("  🔍 Searching for Follow button...")
            follow_clicked = False
            try:
                follow_btn = driver.execute_script("""
                    const btns = Array.from(document.querySelectorAll('button'));
                    return btns.find(b => {
                        const txt = (b.textContent || '').trim().toLowerCase();
                        return txt === 'follow' && b.offsetHeight > 0;
                    }) || null;
                """)
                if follow_btn:
                    driver.execute_script("arguments[0].scrollIntoView({block:'center'});", follow_btn)
                    human_delay(0.5, 1.0)
                    driver.execute_script("arguments[0].click();", follow_btn)
                    logger.info("  ✅ Clicked Follow button.")
                    follow_clicked = True
                    human_delay(1.5, 2.5)
                else:
                    logger.info("  ⏭️ Follow button not found (already following or not available).")
            except Exception as follow_err:
                logger.warning(f"  Error clicking Follow: {follow_err}")

            # Step 2 & 3: Connect
            logger.info("  🔍 Checking for Connect option...")
            connect_clicked = False
            primary_clicked = False
            
            # Check if there is a primary Connect button on the page directly
            try:
                primary_connect_btn = driver.execute_script("""
                    const btns = Array.from(document.querySelectorAll('button'));
                    return btns.find(b => {
                        const txt = (b.textContent || '').trim().toLowerCase();
                        return txt === 'connect' && b.offsetHeight > 0;
                    }) || null;
                """)
                if primary_connect_btn:
                    driver.execute_script("arguments[0].scrollIntoView({block:'center'});", primary_connect_btn)
                    human_delay(0.5, 1.0)
                    driver.execute_script("arguments[0].click();", primary_connect_btn)
                    logger.info("  ✅ Clicked primary Connect button directly.")
                    connect_clicked = True
                    primary_clicked = True
                    human_delay(2.0, 3.5)
            except Exception as primary_err:
                logger.debug(f"Error checking primary connect: {primary_err}")

            if not connect_clicked:
                # Try clicking More (triple dot) then Connect
                try:
                    more_btn = driver.execute_script("""
                        const btns = Array.from(document.querySelectorAll('button'));
                        return btns.find(b => {
                            const label = (b.getAttribute('aria-label') || '').toLowerCase();
                            const txt = (b.textContent || '').trim().toLowerCase();
                            return label.includes('more actions') || label.includes('more options') || txt === 'more';
                        }) || null;
                    """)
                    if more_btn:
                        driver.execute_script("arguments[0].scrollIntoView({block:'center'});", more_btn)
                        human_delay(0.5, 1.0)
                        driver.execute_script("arguments[0].click();", more_btn)
                        logger.info("  👉 Clicked More dropdown button.")
                        human_delay(1.5, 2.5)

                        connect_item = driver.execute_script("""
                            const items = Array.from(document.querySelectorAll('.artdeco-dropdown__item, [role="button"], button, span, a'));
                            return items.find(i => {
                                const txt = (i.textContent || '').trim().toLowerCase();
                                return txt === 'connect' || (txt.includes('connect') && !txt.includes('connection'));
                            }) || null;
                        """)
                        if connect_item:
                            driver.execute_script("arguments[0].click();", connect_item)
                            logger.info("  ✅ Clicked Connect from More dropdown.")
                            connect_clicked = True
                            human_delay(2.0, 3.5)
                        else:
                            logger.warning("  ⚠️ Connect option not found in dropdown.")
                    else:
                        logger.warning("  ⚠️ More dropdown button not found on profile.")
                except Exception as dropdown_err:
                    logger.warning(f"  Error navigating dropdown: {dropdown_err}")

            # Step 4: Click Send without a note
            if connect_clicked:
                outlet = None
                try:
                    outlet = driver.find_element(By.ID, "interop-outlet")
                except Exception:
                    pass

                modal_appeared = False
                try:
                    if outlet:
                        modal_appeared = driver.execute_script(
                            "var r=arguments[0].shadowRoot; return r ? r.querySelectorAll('button, textarea').length > 0 : false;",
                            outlet
                        )
                    if not modal_appeared:
                        modal_appeared = bool(driver.find_elements(By.XPATH,
                            "//div[@role='dialog'] | //div[contains(@class,'modal')] | //textarea"))
                except Exception:
                    pass

                invite_sent = False

                if modal_appeared:
                    send_without_btn = None
                    if outlet:
                        send_without_btn = driver.execute_script("""
                            var parent = arguments[0];
                            var root = parent ? parent.shadowRoot : null;
                            if (!root) return null;
                            var els = root.querySelectorAll('button');
                            for (var i = 0; i < els.length; i++) {
                                var txt = (els[i].textContent || '').trim().toLowerCase();
                                if (txt.indexOf('without') !== -1 || txt === 'send without a note') return els[i];
                            }
                            return null;
                        """, outlet)
                    if not send_without_btn:
                        for elem in driver.find_elements(By.XPATH, "//button | //a"):
                            try:
                                txt = (elem.get_attribute("textContent") or elem.text or "").strip().lower()
                                if "without" in txt and ("send" in txt or "connect" in txt):
                                    send_without_btn = elem; break
                            except Exception:
                                pass

                    if not send_without_btn:
                        for elem in driver.find_elements(By.XPATH, "//button"):
                            try:
                                txt = (elem.get_attribute("textContent") or elem.text or "").strip().lower()
                                if txt in ["send", "submit", "send invitation"]:
                                    send_without_btn = elem; break
                            except Exception:
                                pass

                    if send_without_btn:
                        logger.info("    👉 Clicking 'Send without a note' button...")
                        try:
                            send_without_btn.click()
                        except Exception:
                            driver.execute_script("arguments[0].click();", send_without_btn)
                        human_delay(2.5, 4.0)
                        
                        # Verify closed
                        popup_closed = False
                        try:
                            if outlet:
                                popup_closed = not driver.execute_script("""
                                    var r = arguments[0].shadowRoot;
                                    if (!r) return false;
                                    var els = r.querySelectorAll('button');
                                    for (var i = 0; i < els.length; i++) {
                                        var txt = (els[i].textContent || '').toLowerCase();
                                        if (txt.indexOf('without') !== -1 || txt.indexOf('add a note') !== -1 || txt.indexOf('send invitation') !== -1) {
                                            return true;
                                        }
                                    }
                                    return false;
                                """, outlet)
                            else:
                                popup_closed = len(driver.find_elements(By.XPATH, "//div[@role='dialog'] | //div[contains(@class,'modal')]")) == 0
                        except Exception:
                            popup_closed = True

                        if popup_closed:
                            invite_sent = True
                        else:
                            logger.warning("    ⚠️ Popup did not close — invite might have hit limit.")
                            try:
                                driver.find_element(By.XPATH, "//button[@aria-label='Dismiss'] | //button[contains(@class,'dismiss')]").click()
                            except Exception:
                                pass
                    else:
                        logger.warning("    ⚠️ 'Send without a note' button not found in modal.")
                        try:
                            driver.find_element(By.XPATH, "//button[@aria-label='Dismiss'] | //button[contains(@class,'dismiss')]").click()
                        except Exception:
                            pass
                else:
                    # No modal appeared. Check if connect button shows "pending" now
                    btn_text_after = ""
                    if primary_connect_btn:
                        try:
                            btn_text_after = (primary_connect_btn.get_attribute("textContent") or primary_connect_btn.text or "").strip().lower()
                        except Exception:
                            pass
                    if "pending" in btn_text_after or "sent" in btn_text_after or "withdraw" in btn_text_after or not primary_clicked:
                        logger.info("    ✅ Connection sent directly (no popup)!")
                        invite_sent = True

                if invite_sent:
                    # Record in DB as successfully sent
                    try:
                        c = conn.cursor()
                        c.execute("INSERT OR IGNORE INTO sent_connections (name, headline, message, profile_url) VALUES (?, ?, ?, ?)",
                                  (name, headline, "[Group Connect - Sent]", url_lower))
                        conn.commit()
                        logger.info(f"  ✅ Connection request recorded in DB for {name}!")
                    except Exception as db_err:
                        logger.warning(f"Error saving to DB: {db_err}")
                    
                    successful_invites += 1
                    beep_success()
                    speak_text(f"Connection request sent to {name}. Total {successful_invites} of {max_invites_this_run} sent.")
                    
                    logger.info("  ⏳ Sleeping 15 seconds after invitation...")
                    time.sleep(15.0)
                else:
                    # Record in DB as opened but not sent (maybe already pending, or hit daily limit warning)
                    try:
                        c = conn.cursor()
                        c.execute("INSERT OR IGNORE INTO sent_connections (name, headline, message, profile_url) VALUES (?, ?, ?, ?)",
                                  (name, headline, "[Group Connect - Opened/No Connect]", url_lower))
                        conn.commit()
                    except Exception:
                        pass
            else:
                # Record in DB as opened but connect button not clickable/found
                try:
                    c = conn.cursor()
                    c.execute("INSERT OR IGNORE INTO sent_connections (name, headline, message, profile_url) VALUES (?, ?, ?, ?)",
                              (name, headline, "[Group Connect - Opened/No Connect Option]", url_lower))
                    conn.commit()
                except Exception:
                    pass

            processed_urls.add(url_lower)

            # Close the profile tab and return to main window
            driver.close()
            driver.switch_to.window(main_window)
            human_delay(2.0, 3.5)

        if successful_invites >= max_invites_this_run:
            break

        # If we scrolled but found no new candidates, scroll down to load more
        if not new_candidates_on_page:
            logger.info("  📜 Scrolling down to load more members...")
            scroll_down(driver, px=800)
            scroll_rounds += 1
            human_delay(2.0, 3.0)

    logger.info(f"  🏁 Task 46 finished. Sent {successful_invites} connection request(s) from Group list.")
    return True






def run_task47_message_connections(driver, conn, max_messages=10):
    import csv
    import json
    from datetime import datetime
    import Zlinkedin_config
    from Zlinkedin_utils import human_delay, open_new_tab, is_fatal_driver_error
    from selenium.webdriver.common.by import By
    from selenium.webdriver.support.ui import WebDriverWait
    from selenium.webdriver.support import expected_conditions as EC
    import os

    logger = Zlinkedin_config.logger
    log_dir = Zlinkedin_config.LOG_DIR

    logger.info("=" * 60)
    logger.info("🤖 TASK 47: Message Connections from CSV")
    logger.info("=" * 60)
    
    csv_path = r"E:\Claudes\CRM\Messaging\Linkedinexportsample.csv"
    json_path = r"E:\Claudes\CRM\Messaging\linkedin_message.json"
    msg_log_path = os.path.join(log_dir, "messaging_log.txt")
    
    def log_msg(text):
        logger.info(text)
        with open(msg_log_path, "a", encoding="utf-8") as f:
            f.write(f"{datetime.now().strftime('%Y-%m-%d %H:%M:%S')} - {text}\n")
            
    if not os.path.exists(csv_path):
        log_msg(f"❌ CSV not found: {csv_path}")
        return False
    if not os.path.exists(json_path):
        log_msg(f"❌ JSON message file not found: {json_path}")
        return False
        
    try:
        try:
            with open(json_path, 'r', encoding='utf-8-sig') as f:
                msg_data = json.load(f)
        except UnicodeDecodeError:
            with open(json_path, 'r', encoding='cp1252') as f:
                msg_data = json.load(f)
        message_template = msg_data.get("message_text", "")
    except Exception as e:
        log_msg(f"❌ Failed to read JSON: {e}")
        return False
        
    if not message_template:
        log_msg("❌ Message template is empty in JSON.")
        return False
        
    connections = []
    try:
        try:
            f_csv = open(csv_path, 'r', encoding='utf-8-sig')
            f_csv.read() # trigger decode error if any
            f_csv.seek(0)
        except UnicodeDecodeError:
            f_csv.close()
            f_csv = open(csv_path, 'r', encoding='cp1252')
            
        with f_csv as f:
            reader = csv.DictReader(f)
            for row in reader:
                url = row.get("URL", "").strip()
                if url:
                    connections.append(row)
    except Exception as e:
        log_msg(f"❌ Failed to read CSV: {e}")
        return False
        
    tracking_file = os.path.join(log_dir, "messaged_profiles.txt")
    messaged_urls = set()
    if os.path.exists(tracking_file):
        with open(tracking_file, 'r', encoding='utf-8') as f:
            messaged_urls = set(line.strip() for line in f if line.strip())
            
    today_str = datetime.now().strftime("%Y-%m-%d")
    today_count = 0
    if os.path.exists(msg_log_path):
        with open(msg_log_path, 'r', encoding='utf-8') as f:
            for line in f:
                if today_str in line and "✅ Successfully messaged" in line:
                    today_count += 1
                    
    log_msg(f"ℹ️ Already messaged today: {today_count} / {max_messages}")
    
    if today_count >= max_messages:
        log_msg("⚠️ Daily limit reached. Exiting task.")
        return True
        
    success_count = 0
    any_action = False

    for connection in connections:
        if success_count + today_count >= max_messages:
            log_msg("⚠️ Daily limit reached during execution.")
            break
            
        url = connection.get("URL", "").strip()
        if not url or url in messaged_urls:
            continue
            
        first_name = connection.get("First Name", "Connection")
        last_name = connection.get("Last Name", "")
        company = connection.get("Company", "")
        full_name = f"{first_name} {last_name}".strip()
        
        msg = message_template.replace("{First Name}", first_name).replace("{Last Name}", last_name).replace("{Company}", company)
        
        log_msg(f"📨 Messaging: {full_name}")
        try:
            import Zlinkedin_utils as _zu
            from selenium.webdriver.common.action_chains import ActionChains
            from selenium.webdriver.common.keys import Keys
            
            # Step 1: Open the New Message compose page
            open_new_tab(driver, "https://www.linkedin.com/messaging/thread/new/")
            human_delay(3.0, 5.0)
            
            # Step 2: Find the 'Type a name or multiple names' field - the New Message To: box
            search_box = None
            for sel in [
                "input[placeholder*='Type a name']",
                "input[placeholder*='name or multiple']",
                ".msg-connections-typeahead__search-field",
            ]:
                try:
                    cands = driver.find_elements(By.CSS_SELECTOR, sel)
                    for c in cands:
                        if c.is_displayed():
                            search_box = c
                            break
                    if search_box:
                        break
                except: pass
            
            if not search_box:
                log_msg(f"⏭️ Skipping {full_name}: could not find recipient search box")
                continue
            
            # Step 3: Type the full name to search
            search_box.click()
            human_delay(0.5, 1.0)
            search_box.send_keys(full_name)
            human_delay(2.0, 3.0)  # wait for suggestions to load
            
            # Step 4: Click the result that shows '1st' (direct connection only)
            # Skip group messages and 2nd/3rd degree connections
            result = driver.execute_script("""
                const firstName = arguments[0].toLowerCase();
                const lastName = arguments[1].toLowerCase();
                const selectors = [
                    '.msg-connections-typeahead__result-item',
                    'li[role="option"]',
                    'li.basic-typeahead__selectable',
                    'div[role="option"]',
                ];
                let items = [];
                for (const sel of selectors) {
                    items = Array.from(document.querySelectorAll(sel));
                    if (items.length) break;
                }
                // Prefer result that contains '1st' (1st-degree connection) AND matches the user's name
                const firstDegree = items.find(el => {
                    const text = (el.textContent || '').toLowerCase();
                    const isGroup = text.includes('group message') || text.includes('participants') || text.includes('others') || text.includes(',');
                    const is2ndOr3rd = /\\b(2nd|3rd)\\b/.test(text);
                    const nameMatches = text.includes(firstName) && text.includes(lastName);
                    return /\\b1st\\b/.test(text) && !is2ndOr3rd && !isGroup && nameMatches;
                });
                if (firstDegree) return firstDegree;
                return null;  // skip if no 1st-degree found
            """, first_name, last_name)
            
            if not result:
                log_msg(f"⏭️ Skipping {full_name}: no 1st-degree connection found in results")
                continue
            
            driver.execute_script("arguments[0].click();", result)
            human_delay(1.5, 2.5)
            
            # Step 5: Find the compose/write box
            msg_box = None
            for _ in range(5):
                boxes = driver.find_elements(By.CSS_SELECTOR, 'div[contenteditable="true"]')
                for box in boxes:
                    label = (box.get_attribute("aria-label") or "").lower()
                    if "write a message" in label or "message" in label:
                        if box.is_displayed():
                            msg_box = box
                            break
                if not msg_box:
                    for box in reversed(boxes):
                        if box.is_displayed():
                            msg_box = box
                            break
                if msg_box:
                    break
                human_delay(1.5, 2.0)
            
            if not msg_box:
                log_msg(f"⏭️ Skipping {full_name}: message box not found")
                continue
            
            # Step 6: Click box and type message using clipboard paste (same as post_comment_to_box)
            driver.execute_script("arguments[0].scrollIntoView({block:'center'});", msg_box)
            human_delay(0.5, 1.0)
            try:
                msg_box.click()
            except:
                driver.execute_script("arguments[0].click();", msg_box)
            human_delay(0.6, 1.0)
            driver.execute_script("arguments[0].focus();", msg_box)
            human_delay(0.4, 0.6)
            
            # Strategy A: clipboard paste
            typed_ok = False
            if _zu._write_clipboard(msg):
                human_delay(0.3, 0.5)
                ActionChains(driver).key_down(Keys.CONTROL).send_keys('v').key_up(Keys.CONTROL).perform()
                human_delay(1.0, 1.5)
                cur_text = (msg_box.text or msg_box.get_attribute("textContent") or "").strip()
                if len(cur_text) > 5:
                    typed_ok = True
            
            # Strategy B: execCommand
            if not typed_ok:
                try:
                    driver.execute_script(
                        "arguments[0].focus(); document.execCommand('selectAll',false,null);"
                        "document.execCommand('insertText',false,arguments[1]);",
                        msg_box, msg
                    )
                    human_delay(1.0, 1.5)
                    cur_text = (msg_box.text or msg_box.get_attribute("textContent") or "").strip()
                    if len(cur_text) > 5:
                        typed_ok = True
                except: pass
            
            # Strategy C: send_keys word by word
            if not typed_ok:
                for word in msg.split(' '):
                    msg_box.send_keys(word + ' ')
                    human_delay(0.02, 0.05)
            
            # Fire React events
            driver.execute_script("""
                const box = arguments[0];
                ['input','change','keyup','keydown'].forEach(ev =>
                    box.dispatchEvent(new Event(ev, {bubbles:true,cancelable:true})));
                box.dispatchEvent(new InputEvent('input',{bubbles:true,data:box.textContent}));
            """, msg_box)
            human_delay(1.0, 1.5)
            try:
                msg_box.send_keys(Keys.SPACE)
                human_delay(0.2, 0.4)
                msg_box.send_keys(Keys.BACKSPACE)
                human_delay(0.5, 1.0)
            except: pass
            
            # Step 7: Click Send
            send_btn = driver.execute_script("""
                const box = arguments[0];
                let parent = box;
                for (let i = 0; i < 10; i++) {
                    parent = parent.parentElement;
                    if (!parent) break;
                    const btns = Array.from(parent.querySelectorAll('button'));
                    for (const btn of btns) {
                        const text = (btn.textContent || '').trim().toLowerCase();
                        const lbl = (btn.getAttribute('aria-label') || '').toLowerCase();
                        if (text === 'send' || lbl.includes('send')) return btn;
                    }
                }
                const all = Array.from(document.querySelectorAll('button'));
                return all.find(b => (b.textContent||'').trim().toLowerCase() === 'send' && b.offsetHeight > 0) || null;
            """, msg_box)
            
            if send_btn:
                driver.execute_script("arguments[0].click();", send_btn)
                human_delay(2.0, 3.0)
                log_msg(f"✅ Successfully messaged: {full_name} ({url})")
                success_count += 1
                any_action = True
                with open(tracking_file, "a", encoding="utf-8") as f:
                    f.write(f"{url}\n")
                    messaged_urls.add(url)
            else:
                log_msg(f"❌ Send button not found for {full_name}")
                
        except Exception as e:
            log_msg(f"❌ Error messaging {full_name}: {e}")
            if is_fatal_driver_error(driver, e):
                raise e
        finally:
            try:
                if len(driver.window_handles) > 1:
                    driver.close()
                    driver.switch_to.window(driver.window_handles[-1])
            except: pass
            human_delay(3.0, 5.0)
            
    if any_action:
        return True
    return False


def find_college_in_db(cursor, identified_name, handle):
    """
    Searches colleges table for a matching college by aishe_code, handle, or name.
    Returns matching aishe_code or None.
    """
    if not identified_name and not handle:
        return None
        
    if handle:
        handle_code = f"INSTA_{handle}"
        cursor.execute("SELECT aishe_code FROM colleges WHERE aishe_code = ?", (handle_code,))
        row = cursor.fetchone()
        if row:
            return row[0]
            
        cursor.execute("SELECT aishe_code FROM colleges WHERE web_url LIKE ?", (f"%{handle}%",))
        row = cursor.fetchone()
        if row:
            return row[0]
            
    if identified_name:
        clean_name = identified_name.strip()
        cursor.execute("SELECT aishe_code FROM colleges WHERE LOWER(name) = LOWER(?)", (clean_name,))
        row = cursor.fetchone()
        if row:
            return row[0]
            
        words = [w.lower().strip(".,()[]{}") for w in clean_name.split() if len(w) > 3 and w.lower() not in ["college", "of", "the", "and", "for", "institute", "university", "technology"]]
        if len(words) >= 2:
            like_pattern = "%" + "%".join(words[:3]) + "%"
            cursor.execute("SELECT aishe_code FROM colleges WHERE LOWER(name) LIKE ?", (like_pattern,))
            row = cursor.fetchone()
            if row:
                return row[0]
                
    return None


def extract_profile_info(driver, profile_url):
    """
    Extracts display name and handle from Instagram profile page title or header elements.
    """
    from selenium.webdriver.common.by import By

    handle = ""
    if "instagram.com/" in profile_url:
        handle = profile_url.split("instagram.com/")[1].split("/")[0].split("?")[0]
        
    identified_name = ""
    try:
        title = driver.title.strip()
        if title:
            if "(@" in title:
                identified_name = title.split("(@")[0].strip()
            elif "• Instagram" in title:
                identified_name = title.split("• Instagram")[0].replace("on Instagram", "").strip()
            elif "Instagram" in title:
                identified_name = title.split("Instagram")[0].strip()
    except Exception:
        pass
        
    if not identified_name:
        try:
            h2_el = driver.find_elements(By.CSS_SELECTOR, "header h2, header h1, header span")
            for el in h2_el:
                txt = el.text.strip()
                if txt and txt.lower() != handle.lower() and len(txt) > 2:
                    identified_name = txt
                    break
        except Exception:
            pass
            
    if not identified_name:
        identified_name = handle.replace("_", " ").replace(".", " ").title()
        
    return identified_name, handle


def follow_and_like_profile(driver, logger):
    """
    Finds and clicks Follow button on profile page, then opens first post and likes it.
    Returns (already_followed: bool, follow_success: bool).
    """
    from selenium.webdriver.common.by import By
    from Zlinkedin_utils import human_delay

    follow_buttons = driver.find_elements(By.XPATH, "//button[contains(translate(., 'ABCDEFGHIJKLMNOPQRSTUVWXYZ', 'abcdefghijklmnopqrstuvwxyz'), 'follow') or contains(translate(., 'ABCDEFGHIJKLMNOPQRSTUVWXYZ', 'abcdefghijklmnopqrstuvwxyz'), 'requested')]")
    already_followed = False
    follow_btn = None
    
    for btn in follow_buttons:
        text = btn.text.strip().lower()
        if "following" in text or "requested" in text:
            already_followed = True
            break
        elif "follow" in text and "back" not in text:
            follow_btn = btn
            break
            
    if already_followed:
        return True, False
        
    if not follow_btn:
        return False, False
        
    driver.execute_script("arguments[0].scrollIntoView({block: 'center'});", follow_btn)
    human_delay(2.0, 4.0)
    driver.execute_script("arguments[0].click();", follow_btn)
    logger.info("✅ Clicked Follow button!")
    human_delay(8.0, 12.0)
    
    try:
        posts = driver.find_elements(By.CSS_SELECTOR, "a[href^='/p/'], a[href^='/reel/']")
        if posts:
            post_url = posts[0].get_attribute("href")
            logger.info(f"🔗 Opening post to like: {post_url}")
            driver.get(post_url)
            human_delay(8.0, 12.0)
            
            like_svgs = driver.find_elements(By.CSS_SELECTOR, "svg[aria-label='Like']")
            if like_svgs:
                like_btn = like_svgs[0].find_element(By.XPATH, "./ancestor::div[@role='button']")
                driver.execute_script("arguments[0].scrollIntoView({block: 'center'});", like_btn)
                human_delay(2.0, 4.0)
                driver.execute_script("arguments[0].click();", like_btn)
                logger.info("❤️ Liked post!")
                human_delay(4.0, 6.0)
    except Exception as e:
        logger.warning(f"Failed to like post: {e}")
        
    return False, True


def run_task48_instagram_colleges(driver):
    import sqlite3
    import urllib.parse
    import time
    from selenium.webdriver.common.by import By
    from selenium.webdriver.support.ui import WebDriverWait
    from selenium.webdriver.support import expected_conditions as EC
    import Zlinkedin_config
    from Zlinkedin_utils import human_delay, open_new_tab

    logger = Zlinkedin_config.logger
    
    logger.info("=" * 60)
    logger.info("🤖 TASK 48: Instagram Colleges Follow & Like (Direct 'college' Search)")
    logger.info("=" * 60)
    
    db_path = r"E:\Claudes\CRM\Colleges\India\colleges_instagram.db"
    try:
        conn = sqlite3.connect(db_path)
    except Exception as e:
        logger.error(f"❌ Failed to connect to DB: {e}")
        return False
        
    cursor = conn.cursor()
    
    limit = 5
    successful_follows = 0
    any_action = False
    processed_handles = set()
    
    search_url = "https://www.instagram.com/explore/search/keyword/?q=college"
    logger.info("🔍 Searching Instagram for 'college'...")
    
    try:
        open_new_tab(driver, search_url)
        human_delay(12.0, 18.0)
        
        candidate_links = []
        try:
            WebDriverWait(driver, 10).until(
                EC.presence_of_element_located((By.CSS_SELECTOR, "a[href^='/']"))
            )
            
            driver.execute_script("window.scrollTo(0, 500);")
            human_delay(2.0, 4.0)
            
            links = driver.find_elements(By.CSS_SELECTOR, "a[href^='/']")
            for link in links:
                href = link.get_attribute("href")
                if href and "instagram.com/" in href:
                    path = href.split("instagram.com/")[1].split("/")[0]
                    if path and path not in ["explore", "tags", "p", "reel", "stories", "direct", "create", "reels"]:
                        if path not in processed_handles and href not in candidate_links:
                            candidate_links.append(href)
        except Exception as e:
            logger.warning(f"Error extracting search links: {e}")
            
        logger.info(f"📋 Found {len(candidate_links)} candidate profile links from 'college' search.")
        
        for candidate_url in candidate_links:
            if successful_follows >= limit:
                logger.info(f"✅ Reached limit of {limit} successful college follows in this cycle.")
                break
                
            logger.info(f"\n🔗 Checking profile: {candidate_url}")
            driver.get(candidate_url)
            human_delay(8.0, 12.0)
            
            identified_name, handle = extract_profile_info(driver, candidate_url)
            processed_handles.add(handle)
            logger.info(f"🔎 Identified college: '{identified_name}' (@{handle})")
            
            matched_code = find_college_in_db(cursor, identified_name, handle)
            
            if matched_code:
                cursor.execute("SELECT status FROM instagram_tracking WHERE aishe_code = ?", (matched_code,))
                st_row = cursor.fetchone()
                if st_row and st_row[0] == 'followed':
                    logger.info(f"ℹ️ College '{identified_name}' ({matched_code}) already marked followed in DB. Skipping duplicate.")
                    continue
                    
                already_followed, follow_success = follow_and_like_profile(driver, logger)
                cursor.execute("""
                    INSERT INTO instagram_tracking (aishe_code, status, attempts, updated_at)
                    VALUES (?, 'followed', 1, datetime('now'))
                    ON CONFLICT(aishe_code) DO UPDATE SET status = 'followed', attempts = attempts + 1, updated_at = datetime('now')
                """, (matched_code,))
                conn.commit()
                
                if follow_success or already_followed:
                    successful_follows += 1
                    any_action = True
                    logger.info(f"✅ Matched existing DB college '{identified_name}' ({matched_code}) and marked as followed!")
            else:
                # Not in DB -> Add a new row to colleges and instagram_tracking
                logger.info(f"➕ College '{identified_name}' (@{handle}) NOT in DB. Adding new row to DB...")
                new_aishe_code = f"INSTA_{handle}"
                
                cursor.execute("""
                    INSERT OR IGNORE INTO colleges (aishe_code, name, state, district, web_url, college_type, university_name, imported_at)
                    VALUES (?, ?, ?, ?, ?, 'Instagram Discovered', '', datetime('now'))
                """, (new_aishe_code, identified_name, "", "", candidate_url))
                
                cursor.execute("""
                    INSERT INTO instagram_tracking (aishe_code, status, attempts, updated_at)
                    VALUES (?, 'followed', 1, datetime('now'))
                    ON CONFLICT(aishe_code) DO UPDATE SET status = 'followed', attempts = attempts + 1, updated_at = datetime('now')
                """, (new_aishe_code,))
                conn.commit()
                
                already_followed, follow_success = follow_and_like_profile(driver, logger)
                if follow_success or already_followed:
                    successful_follows += 1
                    any_action = True
                    logger.info(f"✅ Added new college '{identified_name}' ({new_aishe_code}) to DB and marked as followed!")

    except Exception as e:
        logger.error(f"❌ Error during Instagram college search: {e}")
    finally:
        try:
            if len(driver.window_handles) > 1:
                driver.close()
                driver.switch_to.window(driver.window_handles[-1])
        except: pass
        conn.close()
        
    if successful_follows > 0:
        logger.info(f"🎉 Cycle complete. Successfully followed {successful_follows} colleges.")
    return any_action
