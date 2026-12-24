"""TEST (user 2026-12-23): the two GPT Guru comments on ONE post of jain35's own Instagram account, posted by jain35
(PlacementHub lane, Firefox profile shared/firefox_profile_jain35). First comment = a generic Christmas opening +
the campaign block (campaigns/gpt_guru_2027 footer, incl. the Founder portfolio line); then, at human pace
(60-150 s), the second comment (campaign.json "second_comment"). Uses the suite's own posting code."""
import os, sys, time
os.environ["COLLEGE_BROWSER"] = "brave"                       # same lane as college_suite.py (jain35, Mac Firefox)
os.environ["COLLEGE_RUN_SETTINGS"] = "run_settings_test_gptguru.json"
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import college_config as cc
import college_suite as cs
from ig_human_pace import pace_action

LOCK = "/Volumes/Seagate/Claudes/shared/ig_run.lock"
assert cc.CAMPAIGN_ID == "gpt_guru_2027", cc.CAMPAIGN_ID
if os.path.exists(LOCK):
    try:
        os.kill(int(open(LOCK).read().strip()), 0)
        sys.exit("another Instagram run holds the lock - not testing")
    except (OSError, ValueError):
        pass
open(LOCK, "w").write(str(os.getpid()))
try:
    opening = ("Wishing everyone a joyful Christmas and a happy holiday season! 🎄\n\n"
               "Here is an opportunity your students may enjoy in the new year:")
    first = f"{opening}\n\n{cc.CAMPAIGN_FOOTER}"
    second = cc.CAMPAIGN["second_comment"]
    print(f"first comment: {len(first)} chars | second: {len(second)} chars")
    driver = cs.get_browser_for_task()
    if not driver:
        sys.exit("browser / Instagram session not ready")
    user = cs.get_logged_in_username(driver)
    print("logged in as:", user)
    driver.get(f"https://www.instagram.com/{user}/")
    time.sleep(10)
    links = cs.ig_get_post_links(driver)
    print("own posts found:", len(links))
    if not links:
        sys.exit("no post found on the own profile")
    post = links[int(os.environ.get("TEST_REEL", "1"))]   # which own reel (0 = newest)
    driver.get(post); time.sleep(10)
    print("post:", post)
    pace_action("comment")
    ok2 = cs.ig_post_comment(driver, second, user, 1)          # sponsorship text first (shows BELOW)
    print("sponsorship comment posted:", ok2)
    pace_action("comment")                                      # 60-150 s, as in the live run
    ok1 = cs.ig_post_comment(driver, first, user, 1)           # GPT Guru comment last (shows ON TOP)
    print("GPT Guru comment posted:", ok1)
    time.sleep(6)
    driver.save_screenshot("/Volumes/Seagate/Claudes/Instagram_College_Comments/logs_and_reports/test_gptguru_comment.png")
finally:
    try:
        os.remove(LOCK)
    except OSError:
        pass
