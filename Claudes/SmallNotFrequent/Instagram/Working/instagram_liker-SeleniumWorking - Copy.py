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
    "https://www.instagram.com/shweta_jain_chhabra/",
    "https://www.instagram.com/fabricjourneywithakshaytholia/",
    "https://www.instagram.com/saanyajain/",
    "https://www.instagram.com/ysimages_by_yuvraj/",
    "https://www.instagram.com/akshay.tholia/",
    "https://www.instagram.com/mayankjain2609/",
    "https://www.instagram.com/sparklebysalika/",
]

# N: Scroll target — like the Nth post on the profile grid (1–10 random)
SCROLL_TARGET_MIN = 1
SCROLL_TARGET_MAX = 10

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
    # (Comment like buttons are usually height="12", we only want the main post like button)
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
    # On full post page, actions are in a <section> immediately below the image
    try:
        buttons = driver.find_elements(By.XPATH, "//section//button[@type='button']")
        for btn in buttons:
            if btn.is_displayed():
                # Check it doesn't look like comment/share/bookmark
                aria = (btn.get_attribute("aria-label") or "").lower()
                if "comment" in aria or "share" in aria or "save" in aria or "bookmark" in aria:
                    continue
                logger.info(f"   ✓ Found candidate button (aria-label='{aria or 'none'}') in section")
                return btn
    except Exception:
        pass

    return None


def is_already_liked(driver):
    """Check if the current post is already liked (heart is filled/Unlike state). MUST be visible and main post."""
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
    # JS check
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

            # 4. Now navigate to the target profile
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

            # 6. Navigate DIRECTLY to the post URL
            logger.info(f"🌐 Opening post directly: {post_url}")
            driver.get(post_url)
            human_delay(5.0, 7.0)
            dismiss_popups(driver)
            human_delay(2.0, 3.5)

            logger.info(f"📄 Page title: {driver.title}")

            # 7. Check if already liked
            if is_already_liked(driver):
                logger.warning(
                    f"⚠️  Post #{target_n} is already liked. Skipping to avoid accidental unlike."
                )
                driver.save_screenshot(os.path.join(LOG_DIR, f"ig_already_liked_{target_username}_post{target_n}.png"))
                continue

            # 8. Find Like button
            like_btn = find_like_button(driver)
            if not like_btn:
                logger.error("❌ Like button not found. Saving HTML + screenshot for analysis.")
                dump_page_html(driver, "ig_debug_post.html")
                driver.save_screenshot(os.path.join(LOG_DIR, "ig_like_btn_not_found.png"))
                continue

            # 9. Click Like using standard Selenium click to ensure it's interactable
            logger.info("👍 Clicking Like...")
            driver.execute_script("arguments[0].scrollIntoView({block:'center'});", like_btn)
            human_delay(1.5, 2.5)
            try:
                like_btn.click()
            except Exception as click_err:
                logger.warning(f"⚠️ Standard click failed ({click_err}), trying JS fallback...")
                driver.execute_script("arguments[0].click();", like_btn)
                
            human_delay(3.0, 5.0)

            # 10. Verify
            if is_already_liked(driver):
                logger.info(f"✅ Successfully liked post #{target_n} on @{target_username}!")
                
                # 11. Screenshot right after like
                screenshot_name = os.path.join(LOG_DIR, f"ig_like_success_{target_username}_post{target_n}.png")
                driver.save_screenshot(screenshot_name)
                logger.info(f"📸 Screenshot saved: {screenshot_name}")

                # Play a distinct, multi-tone beep instead of the faint Windows chime
                logger.info("🔊 Playing success audio feedback...")
                try:
                    winsound.Beep(800, 400)
                    winsound.Beep(1200, 400)
                    winsound.Beep(1600, 800)
                except Exception as err:
                    logger.warning(f"Audio feedback failed: {err}")
            else:
                logger.warning("⚠️  Clicked Like but 'Unlike' state not confirmed — verify manually.")

    except Exception as e:
        logger.error(f"❌ Unexpected error: {e}")
        try:
            driver.save_screenshot(os.path.join(LOG_DIR, "ig_error.png"))
        except Exception:
            pass

    finally:
        logger.info("🎉 ALL PROFILES COMPLETED IN TABS!")
        logger.info("🛑 Script done. The browser window will REMAIN OPEN and will NOT close automatically.")
        # Removed driver.quit() so the browser stays open


if __name__ == "__main__":
    main()
