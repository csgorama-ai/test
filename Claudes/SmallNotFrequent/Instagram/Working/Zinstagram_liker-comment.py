import os
import time
import random
import logging
import shutil
import tempfile
import winsound

from selenium import webdriver
from selenium.webdriver.firefox.options import Options
from selenium.webdriver.common.by import By
from selenium.webdriver.common.keys import Keys
from selenium.webdriver.support.ui import WebDriverWait
from selenium.webdriver.support import expected_conditions as EC
from webdriver_manager.firefox import GeckoDriverManager
from selenium.webdriver.firefox.service import Service

# ==================== CONFIGURATION ====================

# The ONE Firefox profile already logged into Instagram.
PROFILE_CONFIG = {
    "profile_name": "DvUA0K9i.Profile 2",
    "profile_path": r"C:\Users\sandeep\AppData\Roaming\Mozilla\Firefox\Profiles\DvUA0K9i.Profile 2",
}

# Directory for logs and screenshots
LOG_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), "like_logs")
os.makedirs(LOG_DIR, exist_ok=True)

# Instagram home page — opened first to warm up the logged-in session.
INSTAGRAM_HOME = "https://www.instagram.com/"

# Target Instagram profile URLs — one is picked at random each run.
TARGET_PROFILES = [
    "https://www.instagram.com/sandhya_moses_/",
    "https://www.instagram.com/drsonalitholia/",
    "https://www.instagram.com/ajaysenjain8/",
    "https://www.instagram.com/serena.moses6/",
    "https://www.instagram.com/charu.bansal311/",
    "https://www.instagram.com/fabricjourneywithakshaytholia/",
    "https://www.instagram.com/saanyajain/",
    "https://www.instagram.com/ysimages_by_yuvraj/",
    "https://www.instagram.com/akshay.tholia/",
    "https://www.instagram.com/sparklebysalika/",
    "https://www.instagram.com/stories/coolarchiek/",
    "https://www.instagram.com/bakingbros.co/",
    "https://www.instagram.com/zedekventures/",
]

# N: Scroll target — like the Nth post on the profile grid (1–10 random)
SCROLL_TARGET_MIN = 1
SCROLL_TARGET_MAX = 10

# Comment posted after every successful like
COMMENT_TEXT = "✨"

# Your own Instagram username — used to detect if you've already commented
MY_INSTAGRAM_USERNAME = "jain35"

# ==================== LOGGING ====================

def setup_logging():
    log_path = os.path.join(LOG_DIR, "instagram_liker.log")
    fmt = logging.Formatter('%(asctime)s - %(levelname)s - %(message)s', datefmt='%Y-%m-%d %H:%M:%S')
    root = logging.getLogger()
    root.setLevel(logging.INFO)
    if not root.handlers:
        ch = logging.StreamHandler()
        ch.setFormatter(fmt)
        root.addHandler(ch)
        fh = logging.FileHandler(log_path, encoding='utf-8')
        fh.setFormatter(fmt)
        root.addHandler(fh)
    return logging.getLogger(__name__)

logger = setup_logging()


# ==================== HELPERS ====================

def human_delay(min_s=1.5, max_s=3.5):
    time.sleep(random.uniform(min_s, max_s))


def setup_driver():
    profile_src = PROFILE_CONFIG["profile_path"]
    if not os.path.exists(profile_src):
        logger.error(f"❌ Firefox profile not found: {profile_src}")
        return None

    logger.info(f"📁 Copying Firefox profile '{PROFILE_CONFIG['profile_name']}' to temp dir...")
    tmp_profile = tempfile.mkdtemp(prefix="ff_ig_")

    def ignore_locks(directory, files):
        return [f for f in files if f in ("parent.lock", "lock")]

    shutil.copytree(profile_src, tmp_profile, dirs_exist_ok=True, ignore=ignore_locks)

    options = Options()
    options.profile = tmp_profile
    options.set_preference("dom.webdriver.enabled", False)
    options.set_preference("useAutomationExtension", False)
    options.set_preference("marionette", True)
    options.set_preference(
        "general.useragent.override",
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64; rv:132.0) Gecko/20100101 Firefox/132.0",
    )

    driver = webdriver.Firefox(
        service=Service(GeckoDriverManager().install()),
        options=options,
    )
    driver.set_page_load_timeout(60)
    logger.info("✓ Firefox driver initialised")
    return driver


def dismiss_popups(driver):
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
                logger.info(f"✓ Dismissed popup")
                human_delay(1.0, 1.5)
        except Exception:
            pass


def get_post_links(driver):
    """Return unique post links (/p/ URLs) visible on the profile grid."""
    try:
        links = driver.find_elements(By.XPATH, "//a[contains(@href, '/p/')]")
        seen, unique = set(), []
        for link in links:
            href = link.get_attribute("href") or ""
            if href and href not in seen:
                seen.add(href)
                unique.append(href)
        return unique
    except Exception as e:
        logger.warning(f"Could not fetch post links: {e}")
        return []


def scroll_until_n_posts(driver, target_count: int):
    """Scroll down until at least target_count post links are loaded."""
    for attempt in range(15):
        posts = get_post_links(driver)
        logger.info(f"   Visible posts: {len(posts)} (need {target_count})")
        if len(posts) >= target_count:
            return posts
        driver.execute_script("window.scrollBy(0, 800);")
        human_delay(2.0, 3.5)
    return get_post_links(driver)


def find_like_button(driver):
    """
    Find the visible Like button on the open post page.
    We iterate over `find_elements` to handle hidden duplicates (common in modern SPAs).
    """
    # Pattern 1: button or div with role="button" where inner svg has aria-label="Like" and height="24"
    try:
        btns = driver.find_elements(By.XPATH, "//*[@role='button' or local-name()='button'][.//svg[@aria-label='Like' and @height='24']]")
        for btn in btns:
            if btn.is_displayed():
                logger.info("   ✓ Found POST Like button via aria-label='Like' and height='24'")
                return btn
    except Exception:
        pass

    # Pattern 2: span with aria-label="Like"
    try:
        spans = driver.find_elements(By.XPATH, "//span[@aria-label='Like']")
        for span in spans:
            if span.is_displayed():
                logger.info("   ✓ Found Like span via aria-label='Like'")
                return span
    except Exception:
        pass

    # Pattern 3: Instagram's heart SVG identified by its unique path data
    try:
        btns = driver.find_elements(
            By.XPATH,
            "//*[@role='button' or local-name()='button'][.//svg//*[contains(@d,'34.6') or contains(@d,'M34.6') or contains(@d,'M16.792')]]"
        )
        for btn in btns:
            if btn.is_displayed():
                logger.info("   ✓ Found Like button via heart SVG path")
                return btn
    except Exception:
        pass

    # Pattern 4: Use JavaScript to find the button
    try:
        btns = driver.execute_script("""
            let matched = [];
            let docs = document.querySelectorAll('button[type="button"], div[role="button"]');
            for (let btn of docs) {
                let svgs = btn.querySelectorAll('svg');
                for (let svg of svgs) {
                    let ariaLabel = (svg.getAttribute('aria-label') || '').toLowerCase();
                    let height = svg.getAttribute('height') || '0';
                    if (ariaLabel === 'like' && parseInt(height) > 20) {
                        matched.push(btn);
                    }
                }
            }
            return matched;
        """)
        if btns:
            for btn in btns:
                if btn.is_displayed():
                    logger.info("   ✓ Found POST Like button via JavaScript scan (height > 20)")
                    return btn
    except Exception:
        pass

    # Pattern 5: section > span > button (first action button in post actions section)
    try:
        buttons = driver.find_elements(By.XPATH, "//section//button[@type='button']")
        for btn in buttons:
            if btn.is_displayed():
                aria = (btn.get_attribute("aria-label") or "").lower()
                if "comment" in aria or "share" in aria or "save" in aria or "bookmark" in aria:
                    continue
                logger.info(f"   ✓ Found candidate button (aria-label='{aria or 'none'}') in section")
                return btn
    except Exception:
        pass

    return None


def is_already_liked(driver):
    """Check if the current post is already liked (heart is filled/Unlike state)."""
    try:
        els = driver.find_elements(By.XPATH, "//*[@role='button' or local-name()='button'][.//svg[@aria-label='Unlike' and @height='24']]")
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
    return False


def dump_page_html(driver, filename="ig_debug_post.html"):
    """Save the page source for offline analysis when something goes wrong."""
    try:
        path = os.path.join(LOG_DIR, filename)
        with open(path, "w", encoding="utf-8") as f:
            f.write(driver.page_source)
        logger.info(f"📄 Page HTML saved to {path}")
    except Exception as e:
        logger.warning(f"Could not save page HTML: {e}")


# ==================== COMMENT ====================

def has_already_commented(driver, username: str) -> bool:
    """
    Scan the visible comments on the currently open post and return True
    if 'username' appears as a comment author.
    Scrolls the comments section once to load more entries before checking.
    """
    try:
        # Scroll down a little to reveal the comments section
        driver.execute_script("window.scrollBy(0, 600);")
        time.sleep(1.5)

        # Instagram renders comment author usernames inside <a> tags whose
        # href is /username/ — collect them all and compare case-insensitively.
        author_links = driver.find_elements(
            By.XPATH,
            "//ul//li//a[contains(@href, '/" + username + "/') or "
            "normalize-space(text())='" + username + "']"
        )
        for link in author_links:
            href = (link.get_attribute("href") or "").lower().rstrip("/")
            text = (link.text or "").strip().lower()
            if href.endswith("/" + username.lower()) or text == username.lower():
                logger.info(f"   🔍 Already commented as @{username} — skipping comment")
                return True

        # Broader JS scan: check all anchor hrefs for the username path
        found = driver.execute_script(f"""
            const uname = '/{username.lower()}/';
            const links = Array.from(document.querySelectorAll('a[href]'));
            for (const a of links) {{
                const href = (a.getAttribute('href') || '').toLowerCase();
                // Must be inside a comment list item, not a profile header link
                if (href.includes(uname)) {{
                    let node = a.parentElement;
                    let depth = 0;
                    while (node && depth < 8) {{
                        const tag = node.tagName.toLowerCase();
                        if (tag === 'li' || tag === 'ul') return true;
                        node = node.parentElement;
                        depth++;
                    }}
                }}
            }}
            return false;
        """)
        if found:
            logger.info(f"   🔍 Already commented as @{username} (JS scan) — skipping comment")
            return True

    except Exception as e:
        logger.debug(f"   has_already_commented check error: {e}")

    return False


def _find_comment_box(driver):
    """
    Re-query the DOM fresh every time to avoid StaleElementReferenceException.
    Returns a live element or None.
    """
    # Strategy A: textarea with aria-label/placeholder containing "comment"
    try:
        for box in driver.find_elements(
            By.XPATH,
            "//textarea[contains(@aria-label,'omment') or contains(@placeholder,'omment')]"
        ):
            if box.is_displayed():
                return box
    except Exception:
        pass

    # Strategy B: any visible textarea
    try:
        for ta in driver.find_elements(By.TAG_NAME, "textarea"):
            if ta.is_displayed():
                return ta
    except Exception:
        pass

    # Strategy C: contenteditable div (newer Instagram)
    try:
        for box in driver.find_elements(
            By.XPATH,
            "//div[@contenteditable='true' and "
            "(contains(@aria-label,'omment') or contains(@aria-label,'omment'))]"
        ):
            if box.is_displayed():
                return box
    except Exception:
        pass

    return None


def post_comment(driver, text: str, target_username: str, post_n: int) -> bool:
    """
    Post a comment on the currently open Instagram post.
    Re-queries the DOM before every interaction to prevent StaleElementReferenceException.
    Returns True if the comment was posted successfully.
    """
    logger.info(f"💬 Posting comment: '{text}' on @{target_username} post #{post_n}...")

    # ── Step 1: Find the comment input ──────────────────────────────────────
    comment_box = _find_comment_box(driver)
    if not comment_box:
        logger.warning("   ⚠️ Comment box not found — skipping comment")
        return False
    logger.info("   ✓ Comment box located")

    # ── Step 2: Scroll into view — re-find first to ensure freshness ─────────
    try:
        comment_box = _find_comment_box(driver)   # fresh ref before JS call
        driver.execute_script("arguments[0].scrollIntoView({block: 'center'});", comment_box)
    except Exception:
        pass
    human_delay(0.8, 1.5)

    # ── Step 3: Click to focus — re-find again ───────────────────────────────
    comment_box = _find_comment_box(driver)
    if not comment_box:
        logger.warning("   ⚠️ Comment box disappeared after scroll — skipping")
        return False
    try:
        comment_box.click()
    except Exception:
        try:
            driver.execute_script("arguments[0].click();", comment_box)
        except Exception:
            pass
    # Longer pause so Instagram fully activates the input before we type
    human_delay(1.5, 2.5)

    # ── Step 4: Type the text — re-find one more time ────────────────────────
    comment_box = _find_comment_box(driver)
    if not comment_box:
        logger.warning("   ⚠️ Comment box disappeared before typing — skipping")
        return False
    try:
        comment_box.send_keys(text)
        logger.info(f"   ✍️ Typed: '{text}'")
    except Exception as e:
        logger.warning(f"   ⚠️ Could not type into comment box: {e}")
        return False
    # Pause after typing so the text is visibly there before submitting
    human_delay(2.0, 3.5)

    # ── Step 5: Submit ────────────────────────────────────────────────────────
    posted = False

    # Try clicking the "Post" button (always re-query)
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
                logger.info("   ✓ Clicked 'Post' button to submit comment")
                break
    except Exception:
        pass

    # Fallback: Enter key on a freshly fetched box
    if not posted:
        comment_box = _find_comment_box(driver)
        if comment_box:
            try:
                comment_box.send_keys(Keys.RETURN)
                posted = True
                logger.info("   ✓ Submitted comment via Enter key")
            except Exception as e:
                logger.warning(f"   ⚠️ Could not submit comment: {e}")
                return False
        else:
            logger.warning("   ⚠️ Could not locate comment box for submission")
            return False

    human_delay(2.5, 4.0)

    # ── Step 6: Screenshot to confirm ────────────────────────────────────────
    try:
        shot = os.path.join(LOG_DIR, f"ig_comment_{target_username}_post{post_n}.png")
        driver.save_screenshot(shot)
        logger.info(f"   📸 Comment screenshot: {shot}")
    except Exception:
        pass

    logger.info(f"   ✅ Comment '{text}' posted on @{target_username} post #{post_n}")
    return True


# ==================== MAIN ====================

def main():
    # Clear screen output at start
    os.system('cls' if os.name == 'nt' else 'clear')

    driver = setup_driver()
    if not driver:
        logger.error("❌ Could not start Firefox. Exiting.")
        return

    try:
        # 3. Open Instagram home first to establish session
        logger.info(f"🌐 Opening Instagram home page first...")
        driver.get(INSTAGRAM_HOME)
        human_delay(5.0, 8.0)
        dismiss_popups(driver)
        human_delay(2.0, 3.0)

        random.shuffle(TARGET_PROFILES)

        for idx, target_url in enumerate(TARGET_PROFILES[:6]):
            target_username = target_url.rstrip("/").split("/")[-1]
            target_n = random.randint(SCROLL_TARGET_MIN, SCROLL_TARGET_MAX)

            logger.info("=" * 60)
            logger.info(f"[{idx+1}/6] 🎲 Target profile: @{target_username}")
            logger.info(f"🔗 Profile URL       : {target_url}")
            logger.info(f"🎯 Will like post N  : #{target_n}")
            logger.info("=" * 60)

            if idx > 0:
                # Open a new tab for everything after the first profile
                logger.info(f"➕ Opening a new tab for {target_username}...")
                driver.execute_script("window.open('');")
                driver.switch_to.window(driver.window_handles[-1])

            # 4. Navigate to the target profile
            logger.info(f"🌐 Opening target profile: {target_url}")
            driver.get(target_url)
            human_delay(5.0, 7.0)
            dismiss_popups(driver)
            human_delay(2.0, 3.0)

            # 5. Collect post links
            logger.info(f"📜 Loading profile grid posts...")
            post_links = scroll_until_n_posts(driver, target_n)

            if not post_links:
                logger.error("❌ No post links found. Is the profile public and logged in?")
                driver.save_screenshot(os.path.join(LOG_DIR, "ig_no_posts.png"))
                continue

            if len(post_links) < target_n:
                logger.warning(
                    f"⚠️  Only {len(post_links)} posts found; using post #{len(post_links)}."
                )
                target_n = len(post_links)

            post_url = post_links[target_n - 1]
            logger.info(f"🖼️  Post #{target_n} URL: {post_url}")

            # 6. Navigate directly to the post URL
            logger.info(f"🌐 Opening post directly: {post_url}")
            driver.get(post_url)
            human_delay(5.0, 7.0)
            dismiss_popups(driver)
            human_delay(2.0, 3.5)

            logger.info(f"📄 Page title: {driver.title}")

            # 7. Check if already liked
            already_liked = is_already_liked(driver)
            if already_liked:
                logger.info(
                    f"⚠️  Post #{target_n} is already liked — skipping like, will still comment."
                )
                driver.save_screenshot(os.path.join(LOG_DIR, f"ig_already_liked_{target_username}_post{target_n}.png"))
            else:
                # 8. Find Like button
                like_btn = find_like_button(driver)
                if not like_btn:
                    logger.error("❌ Like button not found. Saving HTML + screenshot for analysis.")
                    dump_page_html(driver, "ig_debug_post.html")
                    driver.save_screenshot(os.path.join(LOG_DIR, "ig_like_btn_not_found.png"))
                    continue

                # 9. Click Like
                logger.info("👍 Clicking Like...")
                driver.execute_script("arguments[0].scrollIntoView({block:'center'});", like_btn)
                human_delay(1.5, 2.5)
                try:
                    like_btn.click()
                except Exception as click_err:
                    logger.warning(f"⚠️ Standard click failed ({click_err}), trying JS fallback...")
                    driver.execute_script("arguments[0].click();", like_btn)

                human_delay(3.0, 5.0)

                # 10. Verify like
                if is_already_liked(driver):
                    logger.info(f"✅ Successfully liked post #{target_n} on @{target_username}!")
                    screenshot_name = os.path.join(LOG_DIR, f"ig_like_success_{target_username}_post{target_n}.png")
                    driver.save_screenshot(screenshot_name)
                    logger.info(f"📸 Screenshot saved: {screenshot_name}")
                else:
                    logger.warning("⚠️  Clicked Like but 'Unlike' state not confirmed — will still attempt comment.")

            # 11. Post comment ✨ (runs whether post was just liked OR was already liked)
            human_delay(2.0, 4.0)   # pause between like action and comment
            commented = False
            if has_already_commented(driver, MY_INSTAGRAM_USERNAME):
                logger.info(f"   💬 Comment already exists — not commenting again on @{target_username} post #{target_n}")
            else:
                try:
                    commented = post_comment(driver, COMMENT_TEXT, target_username, target_n)
                except Exception as comment_err:
                    logger.warning(f"   ⚠️ Comment step failed (non-fatal): {comment_err}")

            # 12. Random pause after comment so it's visible on screen
            pause = random.uniform(1.0, 3.0)
            logger.info(f"   ⏳ Post-comment pause: {pause:.1f}s")
            time.sleep(pause)

            # 13. Beep — one set for like (if new), extra tone if comment also succeeded
            logger.info("🔊 Playing success audio feedback...")
            try:
                winsound.Beep(800, 400)
                winsound.Beep(1200, 400)
                winsound.Beep(1600, 800)
                if commented:
                    # Extra high tone to signal comment was posted
                    time.sleep(0.2)
                    winsound.Beep(2000, 500)
            except Exception as err:
                logger.warning(f"Audio feedback failed: {err}")

    except Exception as e:
        logger.error(f"❌ Unexpected error: {e}")
        try:
            driver.save_screenshot(os.path.join(LOG_DIR, "ig_error.png"))
        except Exception:
            pass

    finally:
        logger.info("🎉 ALL PROFILES COMPLETED IN TABS!")
        logger.info("🛑 Script done. The browser window will REMAIN OPEN and will NOT close automatically.")


if __name__ == "__main__":
    main()
