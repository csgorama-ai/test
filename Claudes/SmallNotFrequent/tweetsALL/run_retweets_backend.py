print("PYTHON SCRIPT STARTED SUCCESSFULLY!", flush=True)

import sqlite3
import os
import time
import datetime
import traceback
from selenium.webdriver.common.by import By
from selenium.webdriver.support.ui import WebDriverWait
from selenium.webdriver.support import expected_conditions as EC
from selenium.common.exceptions import TimeoutException, NoSuchElementException

from tweet_paths import DB_PATH
from post_tweet import (
    connect_to_existing_firefox,
    open_new_tab,
    tweet_diag_log,
    tweet_save_screenshot,
    diag_paths_hint,
    close_firefox,
    beep_success,
    speak_text
)

LOW_FREQ_THRESHOLD = 5         # 5 consecutive empty runs -> Low Frequency
TWEETS_RECOVERY_THRESHOLD = 2  # Requires 2 tweets found before returning to Active Daily

def log_progress(msg: str):
    ts = datetime.datetime.now().strftime('%H:%M:%S')
    print(f"[{ts}] {msg}", flush=True)


def record_handle_activity(handle, new_tweet_found: bool, tweet_url: str = None):
    conn = sqlite3.connect(DB_PATH)
    cursor = conn.cursor()
    now_str = datetime.datetime.now().strftime('%Y-%m-%d %H:%M:%S')
    
    cursor.execute("SELECT COALESCE(is_low_frequency, 0), COALESCE(consecutive_tweets_found, 0) FROM retweet_handles WHERE handle = ?", (handle,))
    row = cursor.fetchone()
    is_low_freq = row[0] if row else 0
    curr_tweets_found = row[1] if row else 0
    
    if new_tweet_found:
        new_tweets_found_cnt = curr_tweets_found + 1
        if is_low_freq:
            if new_tweets_found_cnt >= TWEETS_RECOVERY_THRESHOLD:
                is_low_freq = 0
                new_tweets_found_cnt = 0
        else:
            new_tweets_found_cnt = 0
            
        if tweet_url:
            cursor.execute("""
                UPDATE retweet_handles
                SET last_retweeted_url = ?,
                    consecutive_empty_runs = 0,
                    consecutive_tweets_found = ?,
                    total_runs_checked = COALESCE(total_runs_checked, 0) + 1,
                    total_tweets_found = COALESCE(total_tweets_found, 0) + 1,
                    is_low_frequency = ?,
                    last_checked_at = ?
                WHERE handle = ?
            """, (tweet_url, new_tweets_found_cnt, is_low_freq, now_str, handle))
        else:
            cursor.execute("""
                UPDATE retweet_handles
                SET consecutive_empty_runs = 0,
                    consecutive_tweets_found = ?,
                    total_runs_checked = COALESCE(total_runs_checked, 0) + 1,
                    total_tweets_found = COALESCE(total_tweets_found, 0) + 1,
                    is_low_frequency = ?,
                    last_checked_at = ?
                WHERE handle = ?
            """, (new_tweets_found_cnt, is_low_freq, now_str, handle))
    else:
        cursor.execute("""
            UPDATE retweet_handles
            SET consecutive_empty_runs = COALESCE(consecutive_empty_runs, 0) + 1,
                consecutive_tweets_found = 0,
                total_runs_checked = COALESCE(total_runs_checked, 0) + 1,
                last_checked_at = ?
            WHERE handle = ?
        """, (now_str, handle))
        
        cursor.execute("SELECT consecutive_empty_runs FROM retweet_handles WHERE handle = ?", (handle,))
        row_empty = cursor.fetchone()
        if row_empty and row_empty[0] >= LOW_FREQ_THRESHOLD:
            cursor.execute("UPDATE retweet_handles SET is_low_frequency = 1 WHERE handle = ?", (handle,))
            
    conn.commit()
    conn.close()

def update_last_retweet(handle, url):
    record_handle_activity(handle, True, url)

def get_handles_to_check():
    conn = sqlite3.connect(DB_PATH)
    cursor = conn.cursor()
    today_name = datetime.datetime.now().strftime('%A')
    is_sunday = (today_name == 'Sunday')
    
    if is_sunday:
        cursor.execute("SELECT handle, last_retweeted_url FROM retweet_handles")
        handles = cursor.fetchall()
        mode_msg = f"Sunday Run: Checking ALL {len(handles)} accounts (including low-frequency posters)"
    else:
        cursor.execute("SELECT handle, last_retweeted_url FROM retweet_handles WHERE is_low_frequency = 0 OR is_low_frequency IS NULL")
        handles = cursor.fetchall()
        cursor.execute("SELECT COUNT(*) FROM retweet_handles WHERE is_low_frequency = 1")
        skipped_count = cursor.fetchone()[0]
        mode_msg = f"{today_name} Run: Checking {len(handles)} active accounts. Skipped {skipped_count} low-frequency accounts (reserved for Sunday checks)."
        
    conn.close()
    return handles, is_sunday, mode_msg

def run_backend_retweets_with_progress():
    log_progress("Starting Retweet Engine Backend...")
    log_progress(diag_paths_hint())

    handles_data, is_sunday, mode_msg = get_handles_to_check()
    log_progress(mode_msg)

    if not handles_data:
        log_progress("No active handles found to monitor in this run.")
        return

    driver = None
    try:
        log_progress("Attaching to existing Firefox session...")
        driver = connect_to_existing_firefox()
        if not driver:
            log_progress("Could not attach Selenium to Firefox.")
            return

        try:
            driver.set_page_load_timeout(40)
        except Exception:
            pass

        open_new_tab(driver, "about:blank")
        wait = WebDriverWait(driver, 25)
        success_count = 0

        for idx, (handle, last_url) in enumerate(handles_data, 1):
            clean_handle = handle.lstrip("@")
            profile_url = f"https://x.com/{clean_handle}"
            log_progress(f"[{idx}/{len(handles_data)}] Checking {handle}...")

            try:
                driver.get(profile_url)
                time.sleep(5)

                wait.until(EC.presence_of_element_located((By.CSS_SELECTOR, 'article[data-testid="tweet"]')))
                articles = driver.find_elements(By.CSS_SELECTOR, 'article[data-testid="tweet"]')
                
                if not articles:
                    log_progress(f"   [WARN] No tweet articles found on profile page.")
                    record_handle_activity(handle, False)
                    continue

                tweet_retweeted_in_this_run = False

                for art_idx, article in enumerate(articles[:5]):
                    try:
                        time_el = article.find_element(By.CSS_SELECTOR, "time")
                        tweet_link_el = time_el.find_element(By.XPATH, "..")
                        tweet_url = tweet_link_el.get_attribute("href")
                        
                        # Check if already retweeted natively on Twitter UI
                        try:
                            unretweet_btn = article.find_element(By.CSS_SELECTOR, '[data-testid="unretweet"]')
                            continue
                        except NoSuchElementException:
                            pass
                            
                        # If this tweet matches the last recorded URL, skip it
                        if tweet_url == last_url:
                            continue

                        # Found un-retweeted tweet!
                        log_progress(f"   - Found un-retweeted tweet (#{art_idx+1}): {tweet_url}")
                        retweet_btn = article.find_element(By.CSS_SELECTOR, '[data-testid="retweet"]')
                        driver.execute_script("arguments[0].scrollIntoView({block: 'center'});", retweet_btn)
                        time.sleep(1)
                        retweet_btn.click()
                        time.sleep(2)

                        confirm_btn = wait.until(EC.element_to_be_clickable((By.CSS_SELECTOR, '[data-testid="retweetConfirm"]')))
                        confirm_btn.click()
                        time.sleep(3)

                        record_handle_activity(handle, True, tweet_url)
                        log_progress(f"   [OK] Successfully retweeted: {tweet_url}")
                        success_count += 1
                        tweet_retweeted_in_this_run = True

                        try:
                            beep_success()
                            speak_text(f"Retweet completed for {clean_handle}.")
                        except Exception:
                            pass

                        # Rate limiting to match human pacing
                        log_progress("   [HUMAN RATE] Sleeping 30 seconds after retweet...")
                        time.sleep(30)
                        if success_count % 10 == 0:
                            log_progress(f"   [HUMAN RATE] Reached {success_count} retweets. Pausing for 60 seconds (1 minute)...")
                            time.sleep(60)

                        break

                    except Exception:
                        continue

                if not tweet_retweeted_in_this_run:
                    log_progress(f"   - No un-retweeted new tweets found in top feed.")
                    record_handle_activity(handle, False)

            except TimeoutException:
                log_progress(f"   [WARN] No tweets found or profile slow to load for {handle} (skipping).")
                record_handle_activity(handle, False)
                tweet_save_screenshot(driver, "retweet_engine", clean_handle, "timeout_no_tweet")
            except Exception as e:
                short_err = str(e).split("\nStacktrace:")[0].split("Stacktrace:")[0].strip()
                log_progress(f"   [ERROR] Error processing {handle}: {short_err}")
                record_handle_activity(handle, False)
                tweet_save_screenshot(driver, "retweet_engine", clean_handle, "error")

        log_progress(f"Finished processing handles. Total new retweets: {success_count}")

    except Exception as e:
        log_progress(f"[ERROR] Fatal error in backend runner: {e}")
    finally:
        if driver:
            try:
                close_firefox(driver)
            except Exception:
                pass

if __name__ == "__main__":
    try:
        print("=======================================================", flush=True)
        print("          Executing Retweets from Backend              ", flush=True)
        print("=======================================================", flush=True)
        run_backend_retweets_with_progress()
    except Exception as e:
        import traceback
        with open("CRASH_LOG.txt", "w") as f:
            f.write("CRASH IN __MAIN__:\n" + traceback.format_exc())
        print("CRASH LOGGED TO CRASH_LOG.txt", flush=True)
