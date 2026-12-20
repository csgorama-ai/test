# college_test_brave.py
# Test run: open the browser (Brave, or Edge via college_test_edge.py), verify the Instagram login and open our own handle.
# Never likes or comments.
# Usage: python college_test_brave.py [--close]   (default leaves the browser running)
import os
import sys

from selenium.webdriver.common.by import By

from college_config import logger, LOG_DIR, SUITE_LOG, IG_MY_USERNAME, BROWSER_KEY, BROWSER_NAME
from ig_human_pace import open_page   # shared/scripts/ig_human_pace.py: >= 6-15 s between page loads + block check
from college_utils import (
    get_browser_for_task, close_browser, human_delay, speak_text, wait_for_human_check,
    get_logged_in_username, INSTAGRAM_HOME
)


def ig_is_own_profile(driver) -> bool:
    """'Edit profile' is only shown on your own profile while logged in."""
    try:
        for el in driver.find_elements(
            By.XPATH, "//a[contains(@href,'/accounts/edit')] | //*[normalize-space(.)='Edit profile']"
        ):
            if el.is_displayed():
                return True
    except Exception:
        pass
    return False


def main():
    close_window = "--close" in sys.argv
    logger.info("\n" + "=" * 60)
    logger.info(f"🧪 TEST: {BROWSER_NAME} + Instagram login + open own handle (no likes, no comments)")
    logger.info("=" * 60)
    logger.info(f"  📝 Log file: {SUITE_LOG}")

    driver = get_browser_for_task()
    if not driver:
        logger.error(f"❌ TEST FAILED: {BROWSER_NAME}/Instagram session not ready.")
        speak_text(f"{BROWSER_NAME} test failed.")
        return 1

    ok = False
    try:
        handle = get_logged_in_username(driver)
        if handle:
            logger.info(f"  👤 Logged in as @{handle}")
            if IG_MY_USERNAME and handle != IG_MY_USERNAME.lower():
                logger.warning(f"  ⚠️  Logged-in handle @{handle} differs from the {BROWSER_NAME} ig_username "
                               f"'{IG_MY_USERNAME}' in college_config.py — update it so our earlier comments are detected")
        elif IG_MY_USERNAME:
            handle = IG_MY_USERNAME.lower()
            logger.warning(f"  ⚠️  Could not read the logged-in handle — using IG_MY_USERNAME '{handle}'")
        else:
            logger.error("  ❌ TEST FAILED: could not read the logged-in Instagram handle")
            speak_text(f"{BROWSER_NAME} test failed.")
            return 1

        profile_url = f"{INSTAGRAM_HOME}{handle}/"
        logger.info(f"  🌐 Opening {profile_url}")
        open_page(driver, profile_url, "own profile", "internsafar" if BROWSER_KEY == "edge" else "placementhub")
        human_delay(5.0, 7.0)
        if not wait_for_human_check(driver):
            return 1

        on_handle = f"/{handle}" in (driver.current_url or "").lower()
        own = ig_is_own_profile(driver)
        try:
            shot = os.path.join(LOG_DIR, f"test_{BROWSER_KEY}_{handle}.png")
            driver.save_screenshot(shot)
            logger.info(f"  📸 Screenshot: {shot}")
        except Exception:
            pass

        ok = on_handle and own
        if ok:
            logger.info(f"  ✅ TEST PASSED: @{handle} opened in {BROWSER_NAME} and it is the logged-in account")
            speak_text(f"{BROWSER_NAME} test passed.")
        else:
            logger.error(f"  ❌ TEST FAILED: url ok={on_handle}, own profile (Edit profile visible)={own} "
                         f"— current page: {driver.current_url[:80]}")
            speak_text(f"{BROWSER_NAME} test failed.")
    finally:
        close_browser(driver, close_window=close_window)

    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
