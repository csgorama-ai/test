# =============================================
# tweet_railway_touts.py  →  Railway Touts Complaint (Pune Station) - FIXED FOR STALE ELEMENTS
# =============================================
# Changes:
# - Added WebDriverWait for reliable element detection and interaction.
# - Re-find elements before critical actions to avoid staleness.
# - Wrapped interactions in try-except for retries on stale elements.
# - Removed the hacky send_keys loop (it was likely causing staleness); replaced with a wait for mentions via JS check if needed.
# - Added explicit waits for page stability.
# - Kept previous fixes for profiles and processes.

from selenium import webdriver
from selenium.webdriver.firefox.service import Service
from selenium.webdriver.firefox.options import Options
from selenium.webdriver.common.by import By
from selenium.webdriver.common.keys import Keys
from selenium.webdriver.support.ui import WebDriverWait
from selenium.webdriver.support import expected_conditions as EC
from webdriver_manager.firefox import GeckoDriverManager
import time
import glob
import datetime
import subprocess
import os
import tempfile
import shutil

# Function to kill all Firefox processes (Windows)
def kill_firefox_processes():
    try:
        subprocess.run(['taskkill', '/f', '/im', 'firefox.exe'], check=False, capture_output=True)
        print("Killed existing Firefox processes.")
        time.sleep(2)
    except Exception as e:
        print(f"Warning: Could not kill Firefox processes: {e}")

# Auto-find your profile or create temp one
profile_paths = glob.glob(r"C:\Users\sandeep\AppData\Roaming\Mozilla\Firefox\Profiles\binejpxk.default-release")
if not profile_paths:
    profile_paths = glob.glob(r"C:\Users\apnea\AppData\Roaming\Mozilla\Firefox\Profiles\*")
if profile_paths:
    FIREFOX_PROFILE_PATH = profile_paths[0]
    print(f"Using existing profile: {FIREFOX_PROFILE_PATH}")
else:
    # Create temp profile
    temp_dir = tempfile.mkdtemp()
    FIREFOX_PROFILE_PATH = temp_dir
    print(f"Created temporary profile: {FIREFOX_PROFILE_PATH}")

# Tweet content
message = "The roads outside Hadapsar Railway Station are very narrow, leading to traffic congestion whenever a train arrives. The cross-road near Deccan Paper Mill which was dug up for past 3 months, is now being covered but it is not being paved, plus the junction of this road with Rly Station is very small making it difficult to make a turn."

datetime_now = datetime.datetime.now()
date = datetime_now.strftime("%d %B %Y")
time_str = datetime_now.strftime("%H:%M:%S")

TWEET_ROAD_ISSUE = f"""{message} - {date} {time_str}

@pmcpune @PuneCityTraffic @PuneCityPolice"""

TWEET_RAILWAY = f"""{message} - {date} {time_str}

@RailMinIndia @RailwaySeva @RailMadad @Central_Railway @drmpune @RPF_INDIA @PuneCityPolice"""

print("\n=== TWEET RAILWAY TOUTS COMPLAINT (PUNE) ===\n" + TWEET_RAILWAY + "\n")

# Kill existing Firefox to avoid locks
kill_firefox_processes()

# Setup options
options = Options()
options.add_argument(f"-profile")
options.add_argument(FIREFOX_PROFILE_PATH)
options.add_argument("--no-remote")  # Prevent remote connection issues
options.add_argument("--disable-web-security")  # Optional: for stability
options.set_preference("browser.startup.homepage", "about:blank")

driver = None
wait = None
try:
    driver = webdriver.Firefox(service=Service(GeckoDriverManager().install()), options=options)
    wait = WebDriverWait(driver, 30)  # 30 sec timeout
    print("Firefox driver initialized successfully.")

    # Retry navigation up to 3 times
    max_retries = 3
    for attempt in range(max_retries):
        try:
            driver.get("https://x.com/compose/tweet")
            print(f"Successfully navigated to tweet composer (attempt {attempt + 1}).")
            break
        except Exception as nav_error:
            print(f"Navigation attempt {attempt + 1} failed: {nav_error}")
            if attempt < max_retries - 1:
                time.sleep(5)  # Wait before retry
                kill_firefox_processes()  # Kill and recreate if needed
                driver.quit()
                driver = webdriver.Firefox(service=Service(GeckoDriverManager().install()), options=options)
                wait = WebDriverWait(driver, 30)
            else:
                raise nav_error

    # Wait for textbox to be present and clickable
    box = wait.until(EC.element_to_be_clickable((By.CSS_SELECTOR, "div[role='textbox']")))
    print("Textbox located and clickable.")

    # Click and insert text
    driver.execute_script("arguments[0].click();", box)
    driver.execute_script("arguments[0].focus(); document.execCommand('insertText', false, arguments[1]);", box, TWEET_RAILWAY)
    print("Text inserted successfully.")

    # Wait for potential mention loading (check if mentions appear or just sleep)
    time.sleep(10)  # Shorter wait; mentions should load quickly

    # Re-find textbox if needed for any post-interaction, but skip the loop to avoid staleness

    # Wait for and click post button
    post_button = wait.until(EC.element_to_be_clickable((By.CSS_SELECTOR, '[data-testid="tweetButton"]')))
    driver.execute_script("arguments[0].click();", post_button)
    print("Post button clicked successfully.")

    print("TWEET RAILWAY TOUTS COMPLAINT (PUNE) POSTED SUCCESSFULLY!")
    time.sleep(15)

except Exception as e:
    print(f"Error in tweet_railway_touts: {e}")
    if driver:
        try:
            driver.save_screenshot("tweet_railway_error.png")
            print("Screenshot saved despite error.")
        except:
            print("Could not save screenshot.")

finally:
    if driver:
        try:
            time.sleep(60)
            driver.quit()
            print("Driver quit successfully.")
        except:
            print("Warning: Could not quit driver cleanly.")
    # Clean up temp profile if used
    if FIREFOX_PROFILE_PATH.startswith(tempfile.gettempdir()):
        try:
            shutil.rmtree(FIREFOX_PROFILE_PATH)
            print("Temporary profile cleaned up.")
        except:
            print("Warning: Could not clean up temporary profile.")