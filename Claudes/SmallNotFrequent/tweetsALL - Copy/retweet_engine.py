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
from webdriver_manager.firefox import GeckoDriverManager
from post_tweet import connect_to_existing_firefox, open_new_tab, tweet_diag_log, tweet_save_screenshot, diag_paths_hint
from tweet_paths import DB_PATH

def update_last_retweet(handle, url):
    conn = sqlite3.connect(DB_PATH)
    cursor = conn.cursor()
    cursor.execute("UPDATE retweet_handles SET last_retweeted_url=? WHERE handle=?", (url, handle))
    conn.commit()
    conn.close()

def run_all_retweets():
    logs = []
    logs.append(f"**[{datetime.datetime.now().strftime('%H:%M:%S')}]** Starting Retweet Engine...")
    tweet_diag_log("retweet_engine", "run_all_retweets START")
    logs.append(diag_paths_hint())
    
    conn = sqlite3.connect(DB_PATH)
    cursor = conn.cursor()
    cursor.execute("SELECT handle, last_retweeted_url FROM retweet_handles")
    handles_data = cursor.fetchall()
    conn.close()
    
    if not handles_data:
        logs.append("No handles found to monitor.")
        tweet_diag_log("retweet_engine", "no handles in DB — exit")
        return True, logs
        
    try:
        tweet_diag_log("retweet_engine", "Attaching to existing Firefox...")
        driver = connect_to_existing_firefox()
        if not driver:
            raise Exception("Could not attach Selenium to the existing Firefox.")
        # Open a new tab so we don't disturb the user's active tab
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
        for handle, last_url in handles_data:
            clean_handle = handle.lstrip("@")
            profile_url = f"https://x.com/{clean_handle}"
            logs.append(f"Checking {handle}...")
            
            driver.get(profile_url)
            time.sleep(5) # Allow page to load
            tweet_diag_log("retweet_engine", f"loaded profile page {handle}")
            
            try:
                # Find the first tweet article
                article = wait.until(EC.presence_of_element_located((By.CSS_SELECTOR, 'article[data-testid="tweet"]')))
                
                # Get the link to the tweet
                # Typically, the timestamp is a link to the tweet itself.
                time_el = article.find_element(By.CSS_SELECTOR, "time")
                tweet_link_el = time_el.find_element(By.XPATH, "..")
                tweet_url = tweet_link_el.get_attribute("href")
                
                if tweet_url == last_url:
                    logs.append(f"  - No new tweet found. Latest is already recorded.")
                    continue
                    
                # Check if we have already retweeted it natively
                try:
                    unretweet_btn = article.find_element(By.CSS_SELECTOR, '[data-testid="unretweet"]')
                    # We have already retweeted it previously but didn't record it, or recorded differently
                    logs.append(f"  - Already retweeted natively. Updating database.")
                    update_last_retweet(handle, tweet_url)
                    continue
                except NoSuchElementException:
                    pass
                    
                # We need to retweet it
                retweet_btn = article.find_element(By.CSS_SELECTOR, '[data-testid="retweet"]')
                driver.execute_script("arguments[0].scrollIntoView({block: 'center'});", retweet_btn)
                time.sleep(1)
                retweet_btn.click()
                time.sleep(2)
                
                # Click the confirm retweet button
                confirm_btn = wait.until(EC.element_to_be_clickable((By.CSS_SELECTOR, '[data-testid="retweetConfirm"]')))
                confirm_btn.click()
                time.sleep(3)
                
                # Update DB
                update_last_retweet(handle, tweet_url)
                logs.append(f"  ✅ Successfully retweeted: {tweet_url}")
                tweet_diag_log("retweet_engine", f"OK retweeted {handle} url={tweet_url}")
                success_count += 1
                
            except TimeoutException as e:
                tb = traceback.format_exc()
                tweet_save_screenshot(driver, "retweet_engine", clean_handle, "timeout_no_tweet")
                tweet_diag_log("retweet_engine", f"TIMEOUT {handle}: {e}\n{tb}")
                logs.append(f"  ⚠️ Could not find any tweets for {handle} within timeout.")
            except Exception as e:
                tb = traceback.format_exc()
                tweet_save_screenshot(driver, "retweet_engine", clean_handle, "error")
                tweet_diag_log("retweet_engine", f"ERROR {handle}: {e}\n{tb}")
                logs.append(f"  ❌ Error processing {handle}: {str(e)}")

    finally:
        try:
            if driver:
                driver.close()
        except Exception:
            pass
        try:
            if driver:
                driver.quit()
        except Exception:
            pass
        
    tweet_diag_log("retweet_engine", f"FINISHED retweeted_count={success_count}")
    logs.append(f"**[{datetime.datetime.now().strftime('%H:%M:%S')}]** Finished. Retweeted {success_count} new tweets.")
    return True, logs

if __name__ == "__main__":
    success, logs = run_all_retweets()
    for log in logs:
        print(log)
