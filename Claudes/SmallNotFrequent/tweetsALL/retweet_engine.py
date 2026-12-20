
import sqlite3
import os
import time
import datetime
import traceback
from selenium import webdriver
from selenium.webdriver.firefox.service import Service
from selenium.webdriver.firefox.options import Options
from selenium.webdriver.common.by import By
from selenium.webdriver.support.ui import WebDriverWait
from selenium.webdriver.support import expected_conditions as EC
from selenium.common.exceptions import TimeoutException, NoSuchElementException
from post_tweet import connect_to_existing_firefox, open_new_tab, tweet_diag_log, tweet_save_screenshot, diag_paths_hint
from tweet_paths import DB_PATH

LOW_FREQ_THRESHOLD = 5         # 5 consecutive empty runs -> Low Frequency
TWEETS_RECOVERY_THRESHOLD = 2  # Requires 2 tweets found before returning to Active Daily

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

def run_all_retweets():
    logs = []
    logs.append(f"**[{datetime.datetime.now().strftime('%H:%M:%S')}]** Starting Retweet Engine...")
    tweet_diag_log("retweet_engine", "run_all_retweets START")
    logs.append(diag_paths_hint())
    
    handles_data, is_sunday, mode_msg = get_handles_to_check()
    logs.append(mode_msg)
    
    if not handles_data:
        logs.append("No active handles found to monitor in this run.")
        tweet_diag_log("retweet_engine", "no active handles in DB — exit")
        return True, logs
        
    try:
        tweet_diag_log("retweet_engine", "Attaching to existing Firefox...")
        driver = connect_to_existing_firefox()
        if not driver:
            raise Exception("Could not attach Selenium to the existing Firefox.")
        open_new_tab(driver, "about:blank")
    except Exception as e:
        tb = traceback.format_exc()
        tweet_diag_log("retweet_engine", f"Firefox attach FAILED: {e}\n{tb}")
        logs.append(f"❌ Failed to attach to Firefox: {str(e)}")
        logs.append(diag_paths_hint())
        return False, logs

    wait = WebDriverWait(driver, 15)
    success_count = 0

    try:
        for idx, (handle, last_url) in enumerate(handles_data, 1):
            clean_handle = handle.lstrip("@")
            profile_url = f"https://x.com/{clean_handle}"
            logs.append(f"[{idx}/{len(handles_data)}] Checking {handle}...")
            
            try:
                driver.get(profile_url)
                time.sleep(5)
                tweet_diag_log("retweet_engine", f"loaded profile page {handle}")
                
                wait.until(EC.presence_of_element_located((By.CSS_SELECTOR, 'article[data-testid="tweet"]')))
                articles = driver.find_elements(By.CSS_SELECTOR, 'article[data-testid="tweet"]')
                
                if not articles:
                    logs.append(f"  [WARN] No tweet articles found on profile page.")
                    record_handle_activity(handle, False)
                    continue

                tweet_retweeted_in_this_run = False

                for art_idx, article in enumerate(articles[:5]):
                    try:
                        time_el = article.find_element(By.CSS_SELECTOR, "time")
                        tweet_link_el = time_el.find_element(By.XPATH, "..")
                        tweet_url = tweet_link_el.get_attribute("href")
                        
                        try:
                            unretweet_btn = article.find_element(By.CSS_SELECTOR, '[data-testid="unretweet"]')
                            continue
                        except NoSuchElementException:
                            pass
                            
                        if tweet_url == last_url:
                            continue

                        logs.append(f"  - Found un-retweeted tweet (#{art_idx+1}): {tweet_url}")
                        retweet_btn = article.find_element(By.CSS_SELECTOR, '[data-testid="retweet"]')
                        driver.execute_script("arguments[0].scrollIntoView({block: 'center'});", retweet_btn)
                        time.sleep(1)
                        retweet_btn.click()
                        time.sleep(2)
                        
                        confirm_btn = wait.until(EC.element_to_be_clickable((By.CSS_SELECTOR, '[data-testid="retweetConfirm"]')))
                        confirm_btn.click()
                        time.sleep(3)
                        
                        record_handle_activity(handle, True, tweet_url)
                        logs.append(f"  [OK] Successfully retweeted: {tweet_url}")
                        success_count += 1
                        tweet_retweeted_in_this_run = True

                        # Rate limiting to match human pacing
                        logs.append("  [HUMAN RATE] Sleeping 30 seconds after retweet...")
                        time.sleep(30)
                        if success_count % 10 == 0:
                            logs.append(f"  [HUMAN RATE] Reached {success_count} retweets. Pausing for 60 seconds (1 minute)...")
                            time.sleep(60)

                        break
                    except Exception:
                        continue

                if not tweet_retweeted_in_this_run:
                    logs.append(f"  - No un-retweeted new tweets found in top feed.")
                    record_handle_activity(handle, False)

            except TimeoutException:
                logs.append(f"  [WARN] No tweets found or profile slow to load for {handle}")
                record_handle_activity(handle, False)
            except Exception as e:
                logs.append(f"  [ERROR] Error checking {handle}: {e}")
                record_handle_activity(handle, False)
                
        logs.append(f"🎉 Retweet engine run complete! Total new retweets: {success_count}")
        return True, logs
    except Exception as e:
        logs.append(f"❌ Fatal error in retweet engine: {e}")
        return False, logs


if __name__ == "__main__":
    print("=======================================================", flush=True)
    print("          Executing Retweets from Standalone Engine    ", flush=True)
    print("=======================================================", flush=True)
    # The standalone engine used to be triggered by Streamlit. 
    # If run from CLI, it shouldn't just exit silently.
    # To run the full backend loop, use run_retweets_backend.py
    print("NOTE: You are running the standalone engine (retweet_engine.py).", flush=True)
    print("This script is usually called by the Streamlit UI.", flush=True)
    print("To run the full automated loop, please launch '02_EXECUTE_TWITTER_RETWEET_ENGINE_BACKEND_FIREFOX.bat' instead.", flush=True)
    print("=======================================================", flush=True)
