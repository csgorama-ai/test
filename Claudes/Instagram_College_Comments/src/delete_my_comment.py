# delete_my_comment.py (user, 2026-12-12): delete our own comment on one Instagram post.
# Usage: COLLEGE_BROWSER=brave python delete_my_comment.py <post_url> <text that appears in our comment>
# Uses the same browser lane as the campaign (jain35 on Firefox). Human pace: pauses before every click.
# Only deletes a comment written by the logged-in account that contains the given text.
import os
import sys
import time

os.environ.setdefault("COLLEGE_BROWSER", "brave")
from selenium.webdriver.common.by import By  # noqa: E402
from selenium.webdriver.common.action_chains import ActionChains  # noqa: E402
from college_config import logger  # noqa: E402
from college_utils import get_browser_for_task, close_browser, human_delay, get_logged_in_username  # noqa: E402

post_url, needle = sys.argv[1], sys.argv[2].lower()
driver = get_browser_for_task()
if not driver:
    print("RESULT: could not open the browser"); sys.exit(1)
ok = False
try:
    me = (get_logged_in_username(driver) or "jain35").lower()
    driver.get(post_url)
    time.sleep(10)
    driver.save_screenshot("/tmp/del_before.png")
    # the comment row: a list item / block that has our username and the text
    rows = driver.find_elements(By.XPATH, "//ul//li | //div[@role='button']/ancestor::div[3]")
    target = None
    for r in rows:
        try:
            t = (r.text or "").lower()
        except Exception:
            continue
        if needle in t and me in t and len(t) < 3000:
            if target is None or len(t) < len(target.text):
                target = r
    if target is None:
        print("RESULT: our comment was not found on the post"); sys.exit(2)
    driver.execute_script("arguments[0].scrollIntoView({block:'center'});", target)
    human_delay(1.0, 2.0)
    ActionChains(driver).move_to_element(target).perform()          # the "..." button appears on hover
    human_delay(1.0, 1.8)
    more = [b for b in target.find_elements(By.XPATH, ".//*[name()='svg' and (@aria-label='Comment Options' or @aria-label='More options')]/ancestor::*[@role='button' or self::button][1]")
            if b.is_displayed()]
    if not more:
        print("RESULT: comment options button not found"); driver.save_screenshot("/tmp/del_nomenu.png"); sys.exit(3)
    driver.execute_script("arguments[0].click();", more[0])
    human_delay(1.5, 2.5)
    dele = [b for b in driver.find_elements(By.XPATH, "//button[normalize-space(.)='Delete'] | //div[@role='dialog']//*[normalize-space(text())='Delete']")
            if b.is_displayed()]
    if not dele:
        print("RESULT: Delete option not shown"); driver.save_screenshot("/tmp/del_nodelete.png"); sys.exit(4)
    human_delay(0.8, 1.6)
    driver.execute_script("arguments[0].click();", dele[0])
    time.sleep(6)
    driver.refresh()
    time.sleep(10)
    still = any(needle in (e.text or "").lower() for e in driver.find_elements(By.XPATH, "//ul//li"))
    driver.save_screenshot("/tmp/del_after.png")
    ok = not still
    print("RESULT:", "deleted" if ok else "still visible after delete")
finally:
    close_browser(driver)
sys.exit(0 if ok else 5)
