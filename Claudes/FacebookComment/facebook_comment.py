import os
import time
import random
import logging
import sqlite3
import shutil
import tempfile
import sys
import hashlib
import winsound
import json
import argparse
import subprocess
from pathlib import Path

from selenium import webdriver
from selenium.webdriver.firefox.options import Options
from selenium.webdriver.common.by import By
from selenium.webdriver.common.keys import Keys
from selenium.webdriver.common.action_chains import ActionChains
from webdriver_manager.firefox import GeckoDriverManager
from selenium.webdriver.firefox.service import Service

# ==================== IMPORTS FOR AI GENERATION ====================
# Point to Claudes parent folder correctly to import nvidia_llm
_claudes = next((p for p in Path(__file__).resolve().parents if p.name == "Claudes"), None)
if _claudes is None:
    # Try parent directory as fallback
    _claudes = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(_claudes))

try:
    from nvidia_llm import nvidia_chat
    HAS_AI = True
except ImportError:
    HAS_AI = False

# ==================== CONFIGURATION MANAGEMENT ====================
DEFAULT_CONFIG = {
    "profile_name": "DvUA0K9i.Profile 2",
    "profile_path": r"C:\Users\sandeep\AppData\Roaming\Mozilla\Firefox\Profiles\DvUA0K9i.Profile 2",
    "gmail_email": "jainsandeep729@gmail.com",
    "description": "Profile 19 - DvUA0K9i.Profile 2",
    "search_urls": [
        "https://www.facebook.com/profile/100017189651995/search/?q=admission",
        "https://www.facebook.com/profile/100017189651995/search/?q=placement",
        "https://www.facebook.com/profile/100017189651995/search/?q=event",
        "https://www.facebook.com/profile/100017189651995/search/?q=fest",
        "https://www.facebook.com/profile/100017189651995/search/?q=result",
        "https://www.facebook.com/profile/100017189651995/search/?q=internship",
        "https://www.facebook.com/profile/100017189651995/search/?q=campus",
        "https://www.facebook.com/profile/100017189651995/search/?q=hostel",
        "https://www.facebook.com/profile/100017189651995/search/?q=scholarship",
        "https://www.facebook.com/profile/100017189651995/search/?q=workshop"
    ],
    "static_comments": [
        "Really appreciate the consistent focus on academics and overall student development. Great to see this level of commitment 👏",
        "A strong academic foundation along with real-world exposure makes a big difference for students — good to see this approach here."
    ],
    "use_ai": True
}

def load_configuration(config_path=None):
    config = DEFAULT_CONFIG.copy()
    
    # If no config path provided, check default config.json in script folder
    if not config_path:
        config_path = os.path.join(os.path.dirname(os.path.abspath(__file__)), "config.json")
        
    if os.path.exists(config_path):
        try:
            with open(config_path, "r", encoding="utf-8") as f:
                loaded = json.load(f)
                config.update(loaded)
        except Exception as e:
            print(f"Warning: Failed to load config from {config_path}: {e}. Using defaults.", file=sys.stderr)
            
    # Environment variables override config files
    if os.environ.get("FIREFOX_PROFILE_PATH"):
        config["profile_path"] = os.environ.get("FIREFOX_PROFILE_PATH")
    if os.environ.get("FIREFOX_PROFILE_NAME"):
        config["profile_name"] = os.environ.get("FIREFOX_PROFILE_NAME")
    if os.environ.get("GMAIL_EMAIL"):
        config["gmail_email"] = os.environ.get("GMAIL_EMAIL")
    if os.environ.get("PROFILE_DESCRIPTION"):
        config["description"] = os.environ.get("PROFILE_DESCRIPTION")
    if os.environ.get("USE_AI"):
        val = os.environ.get("USE_AI").lower()
        config["use_ai"] = val in ("true", "1", "yes")

    # Windows profile auto-detection if default sandeep profile not found
    if not os.path.exists(config["profile_path"]) and sys.platform == "win32":
        app_data = os.environ.get("APPDATA")
        if app_data:
            ff_profiles = Path(app_data) / "Mozilla" / "Firefox" / "Profiles"
            if ff_profiles.is_dir():
                candidates = list(ff_profiles.glob("*"))
                # Match profile_name if specified
                matched = [p for p in candidates if p.name == config["profile_name"]]
                if matched:
                    config["profile_path"] = str(matched[0])
                elif candidates:
                    # Fallback to the first profile directory found
                    config["profile_path"] = str(candidates[0])
                    config["profile_name"] = candidates[0].name
                    
    return config

# ==================== LOGGING ====================
def setup_logging():
    log_path = os.path.join(os.path.dirname(os.path.abspath(__file__)), "facebook_bot.log")
    fmt = logging.Formatter('%(asctime)s - %(levelname)s - %(message)s', datefmt='%Y-%m-%d %H:%M:%S')
    root = logging.getLogger()
    root.setLevel(logging.INFO)
    
    # Remove existing handlers to avoid double logging on re-runs
    for handler in root.handlers[:]:
        root.removeHandler(handler)
        
    ch = logging.StreamHandler()
    ch.setFormatter(fmt)
    root.addHandler(ch)
    fh = logging.FileHandler(log_path, encoding='utf-8')
    fh.setFormatter(fmt)
    root.addHandler(fh)
    return logging.getLogger(__name__)

logger = setup_logging()

# ==================== DATABASE ====================
def init_db():
    db_path = os.path.join(os.path.dirname(os.path.abspath(__file__)), "fb_history.db")
    conn = sqlite3.connect(db_path)
    c = conn.cursor()
    c.execute('''CREATE TABLE IF NOT EXISTS commented_posts (
                    post_hash TEXT PRIMARY KEY,
                    timestamp DATETIME DEFAULT CURRENT_TIMESTAMP
                 )''')
    conn.commit()
    return conn

def is_commented(conn, post_hash):
    c = conn.cursor()
    c.execute("SELECT 1 FROM commented_posts WHERE post_hash = ?", (post_hash,))
    return c.fetchone() is not None

def mark_commented(conn, post_hash):
    c = conn.cursor()
    c.execute("INSERT OR IGNORE INTO commented_posts (post_hash) VALUES (?)", (post_hash,))
    conn.commit()
    logger.info(f"✅ Logged post hash {post_hash} as commented in SQLite DB.")

def get_last_url_index(conn):
    try:
        c = conn.cursor()
        c.execute("CREATE TABLE IF NOT EXISTS bot_state (key TEXT PRIMARY KEY, value TEXT)")
        conn.commit()
        c.execute("SELECT value FROM bot_state WHERE key = 'last_url_index'")
        row = c.fetchone()
        if row:
            return int(row[0])
    except Exception as e:
        logger.error(f"Error reading last URL index: {e}")
    return -1

def set_last_url_index(conn, index):
    try:
        c = conn.cursor()
        c.execute("CREATE TABLE IF NOT EXISTS bot_state (key TEXT PRIMARY KEY, value TEXT)")
        c.execute("INSERT OR REPLACE INTO bot_state (key, value) VALUES ('last_url_index', ?)", (str(index),))
        conn.commit()
        logger.info(f"💾 Updated last URL index to {index} in DB.")
    except Exception as e:
        logger.error(f"Error writing last URL index: {e}")

def human_delay(min_seconds=2.0, max_seconds=4.0):
    time.sleep(random.uniform(min_seconds, max_seconds))

# ==================== VOICE ANNOUNCEMENTS ====================
def speak(text):
    logger.info(f"🔊 Announcement: {text}")
    try:
        safe_text = text.replace("'", "''")
        ps_command = f"Add-Type -AssemblyName System.speech; $synth = New-Object System.Speech.Synthesis.SpeechSynthesizer; $synth.Speak('{safe_text}')"
        subprocess.Popen(["powershell", "-Command", ps_command], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    except Exception as e:
        logger.debug(f"Failed to speak announcement: {e}")

# ==================== SELENIUM SETUP ====================
def setup_driver(profile_path):
    try:
        if not os.path.exists(profile_path):
            logger.error(f"❌ Firefox profile not found at: {profile_path}")
            return None

        logger.info(f"📁 Copying Firefox profile from {profile_path} to temp dir...")
        tmp_profile = tempfile.mkdtemp(prefix="ff_fb_")

        def ignore_locks(dir, files):
            return [f for f in files if f in ("parent.lock", "lock")]

        shutil.copytree(profile_path, tmp_profile, dirs_exist_ok=True, ignore=ignore_locks)
        
        options = Options()
        options.profile = tmp_profile
        options.set_preference("dom.webdriver.enabled", False)
        options.set_preference("useAutomationExtension", False)
        options.set_preference("marionette", True)
        options.set_preference("general.useragent.override",
            "Mozilla/5.0 (Windows NT 10.0; Win64; x64; rv:132.0) Gecko/20100101 Firefox/132.0")
        
        driver = webdriver.Firefox(
            service=Service(GeckoDriverManager().install()),
            options=options
        )
        driver.set_page_load_timeout(60)
        logger.info("✓ Firefox driver initialized")
        return driver
    except Exception as e:
        logger.error(f"❌ Failed to initialize Firefox driver: {e}")
        return None

# ==================== COMMENT ACTIONS ====================
def get_all_comment_triggers(driver):
    triggers = []
    # 1. Contenteditable boxes
    try:
        boxes = driver.find_elements(By.CSS_SELECTOR, 'div[role="textbox"][contenteditable="true"]')
        for b in boxes:
            label = (b.get_attribute("aria-label") or "").lower()
            if "comment" in label and b.is_displayed():
                triggers.append(b)
    except: pass
            
    # 2. "Comment" buttons
    try:
        btns = driver.find_elements(By.XPATH, "//div[contains(@aria-label, 'Leave a comment') or contains(@aria-label, 'Comment') or contains(@aria-label, 'comment')] | //span[text()='Comment']")
        for btn in btns:
            if btn.is_displayed():
                triggers.append(btn)
    except: pass
            
    return triggers

def get_post_details_from_trigger(driver, trigger):
    try:
        # First get the post text to create hash
        details = driver.execute_script("""
            let el = arguments[0];
            let post = null;
            let text = '';
            for (let i = 0; i < 15; i++) {
                if (el && el.parentElement) {
                    el = el.parentElement;
                    if (el.innerText && el.innerText.length > 50 && el.offsetHeight > 100) {
                        text = el.innerText;
                        post = el;
                        break;
                    }
                }
            }
            if (!post) return {text: '', url: ''};
            
            // Attempt to find permalink URL inside the post container
            let url = '';
            let links = post.querySelectorAll('a');
            for(let a of links) {
                let href = a.getAttribute('href') || '';
                if(href.includes('/posts/') || href.includes('story_fbid=') || href.includes('/videos/') || href.includes('/photos/')) {
                    url = href;
                    break;
                }
            }
            return {text: text, url: url || 'Unable to extract permalink'};
        """, trigger)
        
        text = details.get('text', '').strip()
        url = details.get('url', '')
        
        if len(text) > 50:
            snippet = text[:400]
            post_hash = hashlib.md5(snippet.encode('utf-8')).hexdigest()
            
            if url and url.startswith('/'):
                url = "https://www.facebook.com" + url
                
            return post_hash, url, text
    except Exception:
        pass
    return None, None, None

def perform_comment_action(driver, trigger, comment_text, dry_run=False):
    try:
        driver.execute_script("arguments[0].scrollIntoView({block:'center'});", trigger)
        human_delay(1.0, 1.5)
        
        if dry_run:
            logger.info(f"🔍 [DRY RUN] Would comment: '{comment_text}'")
            return True
            
        is_textbox = trigger.tag_name.lower() == "div" and trigger.get_attribute("contenteditable") == "true"
        comment_box = None
        
        if not is_textbox:
            driver.execute_script("arguments[0].click();", trigger)
            human_delay(2.0, 3.0)
            
            try:
                active = driver.switch_to.active_element
                if active and active.get_attribute("contenteditable") == "true":
                    comment_box = active
            except: pass
            
            if not comment_box:
                boxes = driver.find_elements(By.CSS_SELECTOR, 'div[role="textbox"][contenteditable="true"]')
                for b in boxes:
                    if "comment" in (b.get_attribute("aria-label") or "").lower() and b.is_displayed():
                        comment_box = b
                        break
        else:
            comment_box = trigger
            
        if comment_box:
            driver.execute_script("arguments[0].focus();", comment_box)
            comment_box.click()
            human_delay(1.0, 2.0)
            
            ActionChains(driver).send_keys_to_element(comment_box, comment_text).perform()
            human_delay(2.0, 3.0)
            
            comment_box.send_keys(Keys.ENTER)
            human_delay(4.0, 5.0)
            
            # Scroll to centered view
            try:
                driver.execute_script("arguments[0].scrollIntoView({block:'center'});", comment_box)
                human_delay(1.0, 2.0)
            except: pass
            
            return True
            
    except Exception as e:
        logger.error(f"Action failed: {e}")
        
    return False

# ==================== AI GENERATION PROMPT ====================
def build_comment_prompt(post_text):
    return f"""You are a professional member of the university/college community, alumnus, or academic advocate.
Generate a short 1-2 sentence supportive, positive, and professional comment on a college/university's post based on the post details below.

Topic guidelines:
- If the post is about placements, internships, or career milestones: congratulate the students and praise the college's industry engagement.
- If the post is about campus events, fests, or workshops: show enthusiasm and interest in student life.
- If the post is about admissions, academics, or scholarships: highlight the college's focus on quality education, student development, or opportunities.
- Keep the tone warm, encouraging, and natural. Do not use generic bot-like phrasing or hashtags.
- Do NOT use quotes around the comment.
- Output ONLY the final comment text itself. No preamble.

Post text:
{post_text}
"""

def generate_ai_comment(post_text, static_fallbacks):
    if not HAS_AI:
        logger.warning("⚠️ AI module 'nvidia_llm' is not available. Using static fallback.")
        return random.choice(static_fallbacks)
        
    prompt = build_comment_prompt(post_text[:1500])
    try:
        comment, key_id = nvidia_chat(
            prompt,
            max_tokens=100,
            temperature=0.7,
            log_fn=logger.info
        )
        if comment and len(comment.strip()) > 10:
            logger.info(f"🤖 Generated AI comment (via {key_id}): '{comment}'")
            return comment.strip()
    except Exception as e:
        logger.error(f"🤖 AI comment generation failed: {e}. Using static fallback.")
        
    return random.choice(static_fallbacks)

# ==================== MAIN ====================
def main():
    parser = argparse.ArgumentParser(description="Facebook Comment Automation Bot")
    parser.add_argument("--config", help="Path to config JSON file")
    parser.add_argument("--dry-run", action="store_true", help="Perform a dry run without commenting or logging in SQLite DB")
    args = parser.parse_args()
    
    config = load_configuration(args.config)
    conn = init_db()
    
    if args.dry_run:
        logger.info("⚠️ RUNNING IN DRY RUN MODE. No actions will be performed, and database will not be updated.")
        speak("Starting Facebook comment bot in dry run mode")
    else:
        speak("Starting Facebook comment bot")

    driver = setup_driver(config["profile_path"])
    if not driver:
        return
        
    try:
        # Pick 2 sequential URLs
        search_urls = config["search_urls"]
        static_comments = config["static_comments"]
        
        last_idx = get_last_url_index(conn)
        selected_indices = []
        if search_urls:
            for i in range(1, 3):
                next_idx = (last_idx + i) % len(search_urls)
                selected_indices.append(next_idx)
        
        selected_urls = [(idx, search_urls[idx]) for idx in selected_indices]
        
        for run_idx, (original_idx, target_url) in enumerate(selected_urls):
            query = "search results"
            if "q=" in target_url:
                query = target_url.split("q=")[-1].split("&")[0]
            speak(f"Navigating to {query} search page")
            
            logger.info("")
            logger.info("================================================================")
            logger.info(f"🌐 Navigating to URL {run_idx + 1}/2 (Index {original_idx}): {target_url}")
            driver.get(target_url)
            
            # Save the index to DB immediately upon visiting (only in non-dry-run mode)
            if not args.dry_run:
                set_last_url_index(conn, original_idx)
            human_delay(5.0, 8.0)
            
            try:
                close_btns = driver.find_elements(By.XPATH, "//div[@aria-label='Close' and @role='button']")
                for btn in close_btns:
                    if btn.is_displayed():
                        btn.click()
                        human_delay(1.0, 2.0)
            except Exception:
                pass

            logger.info("📜 Waiting for initial posts to load...")
            human_delay(3.0, 4.0)
            
            posted_for_this_url = False
            
            for scroll_round in range(5):
                if posted_for_this_url:
                    break
                    
                logger.info(f"🔄 Scanning for posts (Round {scroll_round + 1})...")
                triggers = get_all_comment_triggers(driver)
                logger.info(f"Found {len(triggers)} potential comment triggers.")
                
                for trigger in triggers:
                    if posted_for_this_url:
                        break
                        
                    post_hash, post_url, post_text = get_post_details_from_trigger(driver, trigger)
                    if not post_hash:
                        continue
                        
                    if is_commented(conn, post_hash):
                        continue
                    
                    logger.info(f"🎯 Found new post to comment on.")
                    speak("Found a new post to comment on")
                    logger.info(f"🔗 Post URL: {post_url}")
                    logger.info(f"🔑 Hash ID:  {post_hash}")
                    
                    # Generate comment
                    if config["use_ai"]:
                        comment_text = generate_ai_comment(post_text, static_comments)
                    else:
                        comment_text = random.choice(static_comments)
                        
                    success = perform_comment_action(driver, trigger, comment_text, dry_run=args.dry_run)
                    
                    if success:
                        if args.dry_run:
                            logger.info(f"✓ [DRY RUN] Comment would have been posted successfully!")
                            speak("Dry run comment simulated successfully")
                        else:
                            logger.info(f"✅ Comment for URL {run_idx + 1} posted successfully!")
                            try:
                                winsound.Beep(800, 400)
                                winsound.Beep(1200, 400)
                                winsound.Beep(1600, 800)
                            except Exception:
                                pass
                            
                            speak("Comment posted successfully. Sleeping for forty five seconds to allow manual deletion if incorrect.")
                            logger.info("⏳ Sleeping for 45 seconds (allows manual deletion if the comment is incorrect)...")
                            time.sleep(45)
                            mark_commented(conn, post_hash)
                            
                        posted_for_this_url = True
                        
                        # Screenshot name
                        prefix = "fb_dryrun_" if args.dry_run else "fb_"
                        screenshot_name = f"{prefix}comment_success_url{run_idx+1}.png"
                        try:
                            driver.execute_script("arguments[0].scrollIntoView({block:'center'});", trigger)
                            time.sleep(1.0)
                        except: pass
                        
                        driver.save_screenshot(screenshot_name)
                        logger.info(f"📸 Screenshot saved to {screenshot_name}")
                        logger.info(f"👉 Link to verify: {post_url}")
                        
                        logger.info("⏳ Waiting before proceeding...")
                        human_delay(10.0, 15.0)
                    else:
                        logger.warning(f"⚠️ Failed to comment using this trigger.")
                        
                if not posted_for_this_url:
                    logger.info("📜 Scrolling down to load more posts...")
                    driver.execute_script("window.scrollBy(0, 1500);")
                    human_delay(4.0, 6.0)
                    
            if not posted_for_this_url:
                logger.warning(f"⚠️ Could not find a suitable post to comment on for URL {run_idx + 1}")

        logger.info("🎉 Task completed for all selected URLs!")
        speak("Task completed successfully")
            
    except Exception as e:
        logger.error(f"❌ Error during execution: {e}")
        speak("An error occurred during execution")
        prefix = "fb_dryrun_" if args.dry_run else "fb_"
        driver.save_screenshot(f"{prefix}error.png")
    finally:
        logger.info("🛑 Closing browser in 5 seconds...")
        time.sleep(5)
        driver.quit()

if __name__ == "__main__":
    main()
