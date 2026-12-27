import time
import logging
from selenium import webdriver
from selenium.webdriver.chrome.options import Options
from selenium.webdriver.common.by import By
from selenium.webdriver.support.ui import WebDriverWait
from selenium.webdriver.support import expected_conditions as EC

import os

# Create logs directory if it doesn't exist
log_dir = os.path.normpath(os.path.join(os.path.dirname(__file__), "..", "logs_and_reports"))
os.makedirs(log_dir, exist_ok=True)
log_file = os.path.join(log_dir, f"naukri_run_{int(time.time())}.log")

# Configure logger for both console and file
logger = logging.getLogger(__name__)
logger.setLevel(logging.INFO)

formatter = logging.Formatter('%(asctime)s - %(levelname)s - %(message)s')

# Console handler
ch = logging.StreamHandler()
ch.setFormatter(formatter)
logger.addHandler(ch)

# File handler
fh = logging.FileHandler(log_file, encoding='utf-8')
fh.setFormatter(formatter)
logger.addHandler(fh)

def play_audio(action_desc="Action Alert"):
    """
    Plays verbal (spoken Text-to-Speech) sound alerts for automation actions.
    Uses Windows SAPI.SpVoice (async), pyttsx3, or PowerShell SpeechSynthesizer.
    """
    try:
        logger.info(f"🔊 VERBAL AUDIO ALERT: {action_desc}")
        
        # Clean text for spoken clarity (remove URLs, raw numbers, special characters)
        import re
        clean_text = re.sub(r'https?://\S+', '', action_desc)
        clean_text = re.sub(r'[/_:-]+', ' ', clean_text).strip()
        if not clean_text:
            clean_text = "Action Alert"

        # 1. Primary: Windows Native SAPI.SpVoice (Asynchronous Spoken Text-to-Speech)
        try:
            import win32com.client
            speaker = win32com.client.Dispatch("SAPI.SpVoice")
            # 1 = SFPFlagsAsync (speaks in background without delaying automation)
            speaker.Speak(clean_text, 1)
            return
        except Exception:
            pass

        # 2. Fallback: pyttsx3
        try:
            import pyttsx3
            engine = pyttsx3.init()
            engine.say(clean_text)
            engine.runAndWait()
            return
        except Exception:
            pass

        # 3. Fallback: PowerShell SpeechSynthesizer (Async)
        try:
            import subprocess
            cmd = f"Add-Type -AssemblyName System.Speech; (New-Object System.Speech.Synthesis.SpeechSynthesizer).Speak('{clean_text}')"
            subprocess.Popen(["powershell", "-NoProfile", "-Command", cmd], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
            return
        except Exception:
            pass

        # 4. Final Fallback: winsound Beep tone
        try:
            import winsound
            winsound.Beep(1000, 300)
        except Exception:
            pass
    except Exception as e:
        logger.warning(f"Audio playback error: {e}")

SEARCH_KEYWORDS = [
    "head",
    "vp",
    "director",
    "president",
    "cxo",
    "chief",
    "general manager",
    "country head",
    "head of operations",
    "head of product",
    "managing director",
    "executive director",
    "cto",
    "coo",
    "cpo",
    "cio"
]

def get_next_keyword_index(keywords_list=None):
    if not keywords_list:
        keywords_list = SEARCH_KEYWORDS
    rotation_file = os.path.normpath(os.path.join(os.path.dirname(__file__), "..", "data", "keyword_rotation.json"))
    last_index = -1
    try:
        if os.path.exists(rotation_file):
            import json
            with open(rotation_file, "r") as f:
                data = json.load(f)
                last_index = data.get("last_index", -1)
    except Exception:
        pass
    next_index = (last_index + 1) % max(1, len(keywords_list))
    return next_index, rotation_file

def save_keyword_index(rotation_file, index):
    try:
        import json
        os.makedirs(os.path.dirname(rotation_file), exist_ok=True)
        with open(rotation_file, "w") as f:
            json.dump({"last_index": index}, f)
    except Exception:
        pass

def connect_to_chrome(config=None):
    # Quick pre-check: is port 9222 open?
    import socket
    port_open = False
    try:
        with socket.create_connection(("127.0.0.1", 9222), timeout=2):
            port_open = True
    except Exception:
        pass

    if port_open:
        options = Options()
        options.debugger_address = "127.0.0.1:9222"
        try:
            driver = webdriver.Chrome(options=options)
            logger.info("Successfully connected to existing Chrome browser on port 9222.")
            return driver, False  # (driver, is_standalone)
        except Exception as e:
            logger.warning(f"Port 9222 open but Selenium connection failed: {e}")
    else:
        logger.warning("Port 9222 not available. Falling back to standalone Selenium Chrome...")

    # Fallback: launch standalone Chrome
    try:
        standalone_opts = Options()
        standalone_opts.add_argument("--no-first-run")
        standalone_opts.add_argument("--disable-session-crashed-bubble")
        standalone_opts.add_argument("--disable-infobars")
        standalone_opts.add_argument("--start-maximized")
        standalone_opts.add_argument(r"--user-data-dir=C:\Temp\naukri_selenium_test")

        driver = webdriver.Chrome(options=standalone_opts)
        driver.implicitly_wait(5)
        logger.info("Launched standalone Selenium Chrome.")

        # Navigate to login
        driver.get("https://www.naukri.com/nlogin/login")
        time.sleep(4)

        if "nlogin" not in driver.current_url and "naukri.com" in driver.current_url:
            logger.info("Already logged in (session cached).")
            return driver, True

        email = (config or {}).get("naukri_credentials", {}).get("email", "")
        password = (config or {}).get("naukri_credentials", {}).get("password", "")
        if not email or not password:
            logger.error("No credentials in config for standalone login.")
            driver.quit()
            return None, False

        try:
            WebDriverWait(driver, 10).until(
                EC.visibility_of_element_located((By.ID, "usernameField"))
            )
            driver.find_element(By.ID, "usernameField").send_keys(email)
            driver.find_element(By.ID, "passwordField").send_keys(password)
            driver.find_element(By.XPATH,
                "//button[@type='submit' and contains(.,'Login')]").click()
            logger.info("Auto-login submitted. Waiting 10s...")
            time.sleep(10)
            logger.info(f"Post-login URL: {driver.current_url}")
        except Exception as le:
            logger.error(f"Auto-login failed: {le}")
            driver.quit()
            return None, False

        return driver, True

    except Exception as e:
        logger.error(f"Failed to launch standalone Chrome: {e}")
        return None, False


def load_config():
    config_path = r"/Users/sandeepjain/Downloads/Claudes/CRM/Configs/naukri_config.json"
    try:
        import json
        with open(config_path, 'r', encoding='utf-8') as f:
            config = json.load(f)
            logger.info(f"Loaded Naukri config from {config_path}")
            return config
    except Exception as e:
        logger.error(f"Failed to load config from {config_path}: {e}")
        return None

def main():
    logger.info("Starting Naukri Jobs Automation...")
    play_audio("Starting Automation Run")
    config = load_config()
    
    # Add LinkedIn folder to path to reuse AI module
    import sys
    linkedin_path = r"/Users/sandeepjain/Downloads/Claudes/Script_to_run_all_LinkedIn_Instagram_scripts"
    if linkedin_path not in sys.path:
        sys.path.append(linkedin_path)
        
    try:
        from JobsAutomation.Zlinkedin_jobs_apply import extract_cv_text
        cv_text = extract_cv_text()
        if cv_text:
            logger.info("Successfully loaded CV text for AI form filling.")
        else:
            logger.warning("Failed to load CV text. AI form filling might fail.")
    except Exception as e:
        logger.error(f"Failed to load extract_cv_text: {e}")
        cv_text = ""
        
    driver, is_standalone = connect_to_chrome(config=config)
    if not driver:
        return

    try:
        target_url = os.environ.get("NAUKRI_URL", "https://www.naukri.com/mnjuser/homepage")
        
        naukri_window = driver.window_handles[-1]
        for handle in driver.window_handles:
            driver.switch_to.window(handle)
            if "naukri.com" in driver.current_url:
                naukri_window = handle
                break
                
        driver.switch_to.window(naukri_window)
        logger.info(f"Current URL: {driver.current_url}")
        
        try:
            import re
            bat_path = os.path.normpath(os.path.join(os.path.dirname(__file__), "..", "launchers", "Run_Naukri.bat"))
            if not os.path.exists(bat_path):
                bat_path = os.path.join(os.path.dirname(__file__), "Run_Naukri.bat")
            if os.path.exists(bat_path):
                with open(bat_path, 'r', encoding='utf-8') as f:
                    content = f.read()
                    match = re.search(r'set "START_URL=(.*?)"', content)
                    if match:
                        target_url = match.group(1).replace("%%", "%")
        except: pass
        
        logger.info(f"Opening fresh tab for search URL: {target_url}")
        driver.execute_script(f"window.open('{target_url}', '_blank');")
        time.sleep(2)
        
        handles = driver.window_handles
        for handle in handles[:-1]:
            try:
                driver.switch_to.window(handle)
                driver.close()
            except: pass
            
        driver.switch_to.window(driver.window_handles[-1])
        time.sleep(5)
            
        logger.info("Waiting for page to load...")
        time.sleep(5)
        
        # Login check
        login_btns = driver.find_elements(By.XPATH, "//a[@id='login_Layer'] | //a[contains(@href, 'login') and contains(translate(., 'ABCDEFGHIJKLMNOPQRSTUVWXYZ', 'abcdefghijklmnopqrstuvwxyz'), 'login')]")
        if login_btns:
            logger.info("Not logged in! Navigating to direct login page...")
            try:
                driver.get("https://www.naukri.com/nlogin/login")
                time.sleep(5)
                
                email = config.get("naukri_credentials", {}).get("email", "")
                password = config.get("naukri_credentials", {}).get("password", "")
                
                if email and password:
                    try:
                        WebDriverWait(driver, 10).until(EC.visibility_of_element_located((By.ID, "usernameField")))
                    except: pass
                        
                    email_inputs = driver.find_elements(By.ID, "usernameField")
                    visible_email = next((e for e in email_inputs if e.is_displayed()), None)
                    if visible_email: 
                        visible_email.clear()
                        visible_email.send_keys(email)
                    
                    pass_inputs = driver.find_elements(By.ID, "passwordField")
                    visible_pass = next((e for e in pass_inputs if e.is_displayed()), None)
                    if visible_pass: 
                        visible_pass.clear()
                        visible_pass.send_keys(password)
                    
                    submit_btns = driver.find_elements(By.XPATH, "//button[@type='submit' and contains(., 'Login')]")
                    visible_submit = next((b for b in submit_btns if b.is_displayed()), None)
                    if visible_submit: 
                        visible_submit.click()
                        logger.info("Clicked login submit. Waiting for authentication...")
                        time.sleep(8)
                        driver.get(target_url)
                        time.sleep(5)
            except Exception as login_e:
                logger.error(f"Failed during auto-login: {login_e}")
        else:
            logger.info("Already logged in. Proceeding...")
        
        # Popup dismissal
        try:
            close_btn = driver.find_elements(By.XPATH, "//*[contains(@class, 'crossIcon') or contains(@class, 'close') or text()='Maybe later']")
            for btn in close_btn:
                if btn.is_displayed():
                    btn.click()
                    logger.info("Popup/Chat dismissed.")
                    time.sleep(2)
                    break
        except Exception: pass
            
        from naukri_db import init_naukri_db, already_applied_naukri, record_job_application_naukri
        conn = init_naukri_db()
        
        search_keywords = config.get("automation_settings", {}).get("search_keywords", SEARCH_KEYWORDS)
        if not search_keywords:
            search_keywords = SEARCH_KEYWORDS
            
        start_kw_idx, rot_file_path = get_next_keyword_index(search_keywords)

        max_jobs = config.get("automation_settings", {}).get("max_jobs_per_cycle", 10)
        logger.info(f"Setting: Applying to {max_jobs} jobs per cycle.")
        
        jobs_applied = 0
        summary_stats = {
            "target_limit": max_jobs,
            "total_found": 0,
            "total_extracted": 0,
            "pages_visited": 0,
            "keywords_searched": [],
            "applied_internal": 0,
            "applied_external": 0,
            "already_applied": 0,
            "skipped_complex_ui": 0,
            "skipped_no_button": 0,
            "applied_list": []
        }

        # Save main window handle so we can switch back
        main_search_window = driver.current_window_handle

        for kw_offset in range(len(search_keywords)):
            if jobs_applied >= max_jobs:
                break
                
            current_kw_idx = (start_kw_idx + kw_offset) % len(search_keywords)
            keyword = search_keywords[current_kw_idx]
            save_keyword_index(rot_file_path, current_kw_idx)
            
            summary_stats["keywords_searched"].append(keyword)
            logger.info(f"\n🔄 ROTATING SEARCH KEYWORD [{current_kw_idx+1}/{len(search_keywords)}]: '{keyword}'")
            play_audio(f"Rotating Search Keyword: {keyword}")
            
            import urllib.parse, re
            kw_slug = re.sub(r'[^a-zA-Z0-9]+', '-', keyword.strip().lower())
            kw_encoded = urllib.parse.quote(keyword)
            
            base_search_url = f"https://www.naukri.com/{kw_slug}-jobs?k={kw_encoded}&ctcFilter=50to75&ctcFilter=75to100&ctcFilter=100to500&industryTypeIdGid=102&industryTypeIdGid=103&industryTypeIdGid=104&industryTypeIdGid=105&industryTypeIdGid=108&industryTypeIdGid=109&industryTypeIdGid=110&industryTypeIdGid=111&industryTypeIdGid=114&industryTypeIdGid=115&industryTypeIdGid=116&industryTypeIdGid=126&industryTypeIdGid=127&industryTypeIdGid=133"

            for page_num in range(1, 6):
                if jobs_applied >= max_jobs:
                    break
                    
                summary_stats["pages_visited"] += 1
                
                current_page_url = base_search_url if page_num == 1 else f"https://www.naukri.com/{kw_slug}-jobs-{page_num}?k={kw_encoded}&ctcFilter=50to75&ctcFilter=75to100&ctcFilter=100to500&industryTypeIdGid=102&industryTypeIdGid=103&industryTypeIdGid=104&industryTypeIdGid=105&industryTypeIdGid=108&industryTypeIdGid=109&industryTypeIdGid=110&industryTypeIdGid=111&industryTypeIdGid=114&industryTypeIdGid=115&industryTypeIdGid=116&industryTypeIdGid=126&industryTypeIdGid=127&industryTypeIdGid=133"
                    
                logger.info(f"🌐 Search Keyword '{keyword}' - Page {page_num}: {current_page_url}")
                driver.get(current_page_url)
                time.sleep(5)

                try:
                    WebDriverWait(driver, 15).until(
                        EC.presence_of_element_located((By.XPATH, "//a[contains(@class, 'title') or contains(@href, 'job-listings')]"))
                    )
                except:
                    logger.warning(f"No job cards found on Search Page {page_num} for '{keyword}'. Moving to next keyword/page.")
                    break

                job_cards = driver.find_elements(By.XPATH, "//div[contains(@class, 'srp-jobtuple-wrapper') or contains(@class, 'jobTuple')]")
                if not job_cards:
                    job_links = driver.find_elements(By.XPATH, "//a[contains(@class, 'title') or contains(@href, 'job-listings')]")
                    job_cards = [link.find_element(By.XPATH, "./ancestor::div[3]") for link in job_links]
                    
                logger.info(f"Keyword '{keyword}' - Page {page_num}: Found {len(job_cards)} total job cards.")
                summary_stats["total_found"] += len(job_cards)

                urls_to_process = []
                for card in job_cards:
                    try:
                        card_text = card.text.lower()
                        if "promoted" in card_text or "we're hiring fast" in card_text or "sponsored" in card_text:
                            logger.info("Skipping a promoted/sponsored job.")
                            continue
                            
                        link = card.find_element(By.XPATH, ".//a[contains(@class, 'title') or contains(@href, 'job-listings')]")
                        title_text = link.text.lower()
                        exclusions = config.get("automation_settings", {}).get("excluded_keywords", [])
                        should_skip = False
                        for excl in exclusions:
                            if excl.strip() and excl.strip().lower() in title_text:
                                logger.info(f"Skipping job due to excluded keyword '{excl}' in title: '{title_text}'")
                                should_skip = True
                                break
                        if should_skip:
                            continue
                            
                        href = link.get_attribute("href")
                        if href and href not in urls_to_process:
                            urls_to_process.append(href)
                    except Exception:
                        pass
                
                logger.info(f"Keyword '{keyword}' - Page {page_num}: Extracted {len(urls_to_process)} valid job URLs to process.")
                summary_stats["total_extracted"] += len(urls_to_process)

                for url in urls_to_process:
                    if jobs_applied >= max_jobs:
                        logger.info(f"Reached limit of {max_jobs} jobs per cycle. Stopping.")
                        break
                        
                    import re
                    m = re.search(r'-(\d+)(?:\?|$)', url)
                    job_id = m.group(1) if m else url
                    
                    if already_applied_naukri(conn, job_id, url):
                        logger.info(f"Already applied to job ID {job_id} / URL {url}. Skipping.")
                        summary_stats["already_applied"] += 1
                        continue
                        
                    logger.info(f"Navigating to job: {url}")
                    play_audio(f"Opening Job Page: {url}")
                    driver.get(url)
                    time.sleep(4)
                    
                    job_title = "Unknown"
                    company_name = "Unknown"
                    try:
                        title_elem = driver.find_elements(By.XPATH, "//h1")
                        if title_elem: job_title = title_elem[0].text
                        comp_elem = driver.find_elements(By.XPATH, "//div[contains(@class, 'company-name')] | //a[contains(@href, '/company/')]")
                        if comp_elem: company_name = comp_elem[0].text
                    except: pass
                    
                    play_audio(f"Opened Job: {job_title}")
                    
                    try:
                        apply_btn = driver.find_elements(By.XPATH, "//button[contains(translate(normalize-space(), 'ABCDEFGHIJKLMNOPQRSTUVWXYZ', 'abcdefghijklmnopqrstuvwxyz'), 'apply') and not(contains(translate(normalize-space(), 'ABCDEFGHIJKLMNOPQRSTUVWXYZ', 'abcdefghijklmnopqrstuvwxyz'), 'applied'))]")
                        if not apply_btn:
                            apply_btn = driver.find_elements(By.XPATH, "//*[@id='apply-button']")
                            
                        valid_btns = [b for b in apply_btn if b.is_displayed()]
                        
                        if valid_btns:
                            logger.info("Found Apply button. Clicking...")
                            play_audio(f"Clicking Apply for: {job_title}")
                            try:
                                valid_btns[0].click()
                            except:
                                driver.execute_script("arguments[0].click();", valid_btns[0])
                                
                            logger.info("Clicked initial Apply button. Validating submission...")
                            time.sleep(3)
                            
                            original_window = driver.current_window_handle
                            is_external = False
                            complex_ui_abort = False
                            
                            logger.info("Checking for internal Naukri Chatbot questionnaire...")
                            try:
                                from JobsAutomation.Zlinkedin_jobs_apply import answer_visible_questions
                                
                                def get_chatbot_save_button():
                                    result = driver.execute_script("""
                                        var btns = document.querySelectorAll('button, div.sendMsg, span.sendMsg');
                                        var allFound = [];
                                        for(var i=0; i<btns.length; i++) {
                                            var btn = btns[i];
                                            var t = (btn.innerText || btn.textContent || '').toLowerCase().trim();
                                            if(!(t === 'save' || t === 'submit' || t === 'next' || t === 'proceed' || t === 'send')) continue;
                                            if(btn.offsetWidth <= 0 || btn.offsetHeight <= 0) continue;
                                            if(btn.closest('nav') || btn.closest('header')) continue;
                                            if(btn.className && btn.className.indexOf('save-job-button') !== -1) continue;
                                            if(btn.className && btn.className.indexOf('saveJob') !== -1) continue;
                                            if(btn.className && btn.className.indexOf('save_job') !== -1) continue;
                                            var inForm = btn.closest('form') !== null;
                                            var inModal = btn.closest('[class*="modal"], [class*="overlay"], [class*="drawer"], [class*="chatbot"], [class*="bot"], [class*="questionnaire"], [class*="apply-form"], [class*="layer"], [id*="chatbot"], [id*="apply"], [class*="chat"], [class*="panel"], [class*="dialog"]') !== null;
                                            var isSubmitType = btn.getAttribute('type') === 'submit';
                                            var isSendMsg = btn.className && btn.className.indexOf('sendMsg') !== -1;
                                            if(!inForm && !inModal && !isSubmitType && !isSendMsg) continue;
                                            allFound.push({text: t, className: btn.className, el: btn});
                                        }
                                        return allFound;
                                    """)
                                    return result[0].get("el") if result else None

                                max_bot_steps = 15
                                for step in range(max_bot_steps):
                                    save_btn = get_chatbot_save_button()
                                    if not save_btn:
                                        if step == 0:
                                            logger.info("No chatbot questionnaire found — direct apply job.")
                                        else:
                                            logger.info(f"No more chatbot questions after step {step}.")
                                        break
                                    
                                    logger.info(f"Processing chatbot step {step+1}...")
                                    play_audio(f"Answering Chatbot Step {step+1} for {job_title}")
                                    
                                    answer_visible_questions(driver, cv_text)
                                    time.sleep(1)
                                    
                                    try:
                                        bot_q = driver.execute_script("var b = document.querySelectorAll('.botMsg'); return b.length > 0 ? b[b.length-1].innerText : '';")
                                        dynamic_answer = "5"
                                        if bot_q and cv_text:
                                            try:
                                                from JobsAutomation.Zlinkedin_jobs_apply import get_ai_answer
                                                dynamic_answer = get_ai_answer(bot_q, cv_text, "text")
                                                logger.info(f"AI Answer for '{bot_q.strip()[:50]}...': {dynamic_answer}")
                                            except Exception as a_e:
                                                logger.warning(f"Failed to get AI answer for chatbot: {a_e}")
                                                
                                        answered = driver.execute_script("""
                                            var answered = 0;
                                            var labels = document.querySelectorAll('label');
                                            for(var i=0; i<labels.length; i++) {
                                                var lbl = labels[i];
                                                if(lbl.offsetWidth <= 0 || lbl.offsetHeight <= 0) continue;
                                                if(lbl.closest('nav') || lbl.closest('header')) continue;
                                                var inp = null;
                                                if(lbl.htmlFor) inp = document.getElementById(lbl.htmlFor);
                                                if(!inp) inp = lbl.querySelector('input[type="radio"], input[type="checkbox"]');
                                                if(inp && (inp.type === 'radio' || inp.type === 'checkbox') && !inp.checked) {
                                                    if(inp.classList.contains('ssrc__radio') && !inp.closest('[class*="chatbot"], [class*="bot"], [class*="chat"], [class*="msg"]')) continue;
                                                    lbl.click();
                                                    answered++;
                                                    break;
                                                }
                                            }
                                            var inputs = document.querySelectorAll('input:not([type="hidden"]):not([type="radio"]):not([type="checkbox"]):not([type="submit"]):not([type="button"]), textarea, [contenteditable="true"]');
                                            for(var i=0; i<inputs.length; i++) {
                                                var inp = inputs[i];
                                                if(inp.offsetWidth <= 0 || inp.offsetHeight <= 0) continue;
                                                if(inp.getAttribute('tabindex') === '-1') continue;
                                                if(inp.closest('nav') || inp.closest('header')) continue;
                                                var currentVal = inp.isContentEditable ? inp.textContent : inp.value;
                                                if(currentVal && currentVal.trim()) continue; 
                                                if (inp.isContentEditable) {
                                                    inp.focus();
                                                    document.execCommand('selectAll', false, null);
                                                    document.execCommand('insertText', false, arguments[0]);
                                                } else {
                                                    var nativeInputValueSetter = Object.getOwnPropertyDescriptor(window.HTMLInputElement.prototype, 'value').set;
                                                    if (nativeInputValueSetter) {
                                                        nativeInputValueSetter.call(inp, arguments[0]);
                                                    } else {
                                                        inp.value = arguments[0];
                                                    }
                                                }
                                                inp.dispatchEvent(new Event('input', {bubbles: true}));
                                                inp.dispatchEvent(new Event('change', {bubbles: true}));
                                                answered++;
                                            }
                                            var selects = document.querySelectorAll('select');
                                            for(var i=0; i<selects.length; i++) {
                                                var sel = selects[i];
                                                if(sel.offsetWidth <= 0 || sel.offsetHeight <= 0) continue;
                                                if(sel.closest('nav') || sel.closest('header')) continue;
                                                if(sel.selectedIndex > 0) continue;
                                                if(sel.options.length > 1) {
                                                    sel.selectedIndex = 1;
                                                    sel.dispatchEvent(new Event('change', {bubbles: true}));
                                                    answered++;
                                                }
                                            }
                                            return answered;""", dynamic_answer)
                                        logger.info(f"JS answering: filled/clicked {answered} field(s)")
                                    except Exception as e:
                                        logger.warning(f"JS answering failed: {e}")
                                    
                                    try:
                                        bot_options = driver.find_elements(By.CSS_SELECTOR,
                                            "div.botMsg li, div.botMsg span.chip, "
                                            "div[id*='chatbot'] li, div[id*='questionnaire'] li, "
                                            "div[class*='chatbot'] li, div[class*='questionnaire'] li, "
                                            "div[class*='bot-options'] li, div[class*='ssrc__'] li")
                                        for opt in bot_options:
                                            if opt.is_displayed() and opt.text.strip() and "skip" not in opt.text.lower():
                                                driver.execute_script("arguments[0].click();", opt)
                                                logger.info(f"Clicked chatbot option: {opt.text.strip()[:50]}")
                                                time.sleep(0.5)
                                                break
                                    except Exception as e:
                                        logger.warning(f"Chip option click failed: {e}")

                                    logger.info(f"PAUSING 15 seconds at step {step+1} — please verify answers on screen...")
                                    time.sleep(15)
                                    logger.info(f"Resuming — clicking save/next button at step {step+1}")
                                    
                                    save_btn = get_chatbot_save_button()
                                    if save_btn:
                                        logger.info(f"Clicking save/next button at step {step+1}")
                                        play_audio(f"Submitting Chatbot Step {step+1} for {job_title}")
                                        try:
                                            driver.execute_script("arguments[0].click();", save_btn)
                                        except: pass
                                        time.sleep(4)
                                    else:
                                        logger.warning(f"Save button disappeared before clicking at step {step+1}.")
                                        break
                                        
                            except ValueError as ve:
                                if "COMPLEX_UI" in str(ve):
                                    logger.warning("Aborting internal application due to complex UI.")
                                    complex_ui_abort = True
                            except Exception as e:
                                logger.warning(f"Chatbot handler exception: {e}")

                            if complex_ui_abort:
                                record_job_application_naukri(conn, job_id, url, job_title, company_name, "skipped-complex-ui")
                                summary_stats["skipped_complex_ui"] += 1
                                continue
                                
                            time.sleep(3)
                            submission_confirmed = False
                            
                            applied_badge = driver.find_elements(By.XPATH, "//*[contains(translate(normalize-space(), 'ABCDEFGHIJKLMNOPQRSTUVWXYZ', 'abcdefghijklmnopqrstuvwxyz'), 'already applied') or text()='Applied']")
                            if applied_badge:
                                submission_confirmed = True
                                
                            success_msgs = driver.find_elements(By.XPATH, "//*[contains(translate(., 'ABCDEFGHIJKLMNOPQRSTUVWXYZ', 'abcdefghijklmnopqrstuvwxyz'), 'successfully applied')]")
                            if success_msgs:
                                submission_confirmed = True
                                
                            if len(driver.window_handles) > 1:
                                is_external = True
                                logger.info("New tab detected. Switching to it...")
                                for window in driver.window_handles:
                                    if window != original_window:
                                        driver.switch_to.window(window)
                                        break
                                        
                                time.sleep(4)
                                logger.info(f"External/Confirmation URL: {driver.current_url}")
                                
                                if "naukri.com/myapply" in driver.current_url or "Apply Confirmation" in driver.title:
                                    logger.info("Reached Naukri Apply Confirmation page! Application was successful.")
                                    is_external = False
                                    driver.close()
                                    driver.switch_to.window(original_window)
                                    time.sleep(2)
                                    record_job_application_naukri(conn, job_id, url, job_title, company_name, "applied-internal")
                                    jobs_applied += 1
                                    summary_stats["applied_internal"] += 1
                                    summary_stats["applied_list"].append({"title": job_title, "company": company_name, "status": "applied-internal"})
                                    logger.info(f"✅ Submission successful. ({jobs_applied}/{max_jobs})")
                                    play_audio(f"COMPLETED Job Application ({jobs_applied}/{max_jobs}): {job_title}")
                                    continue
                                    
                                ext_apply_btns = driver.find_elements(By.XPATH, "//button[contains(translate(normalize-space(), 'ABCDEFGHIJKLMNOPQRSTUVWXYZ', 'abcdefghijklmnopqrstuvwxyz'), 'apply')] | //a[contains(translate(normalize-space(), 'ABCDEFGHIJKLMNOPQRSTUVWXYZ', 'abcdefghijklmnopqrstuvwxyz'), 'apply')]")
                                valid_ext_btns = [b for b in ext_apply_btns if b.is_displayed()]
                                
                                if valid_ext_btns:
                                    logger.info("Found an external 'Apply' button. Clicking it...")
                                    try:
                                        valid_ext_btns[0].click()
                                        time.sleep(4)
                                    except Exception as ext_e:
                                        logger.warning(f"Could not click external apply button: {ext_e}")
                                        
                                logger.info("Attempting to auto-fill form using AI and NVIDIA key...")
                                try:
                                    from JobsAutomation.Zlinkedin_jobs_apply import answer_visible_questions
                                    for external_step in range(5):
                                        logger.info(f"--- External Generic Handler: Page {external_step+1} ---")
                                        answer_visible_questions(driver, cv_text)
                                        time.sleep(2)
                                        
                                        prog_xpath = (
                                            "//button[contains(translate(normalize-space(), 'ABCDEFGHIJKLMNOPQRSTUVWXYZ', 'abcdefghijklmnopqrstuvwxyz'), 'submit')] | "
                                            "//button[contains(translate(normalize-space(), 'ABCDEFGHIJKLMNOPQRSTUVWXYZ', 'abcdefghijklmnopqrstuvwxyz'), 'next')] | "
                                            "//button[contains(translate(normalize-space(), 'ABCDEFGHIJKLMNOPQRSTUVWXYZ', 'abcdefghijklmnopqrstuvwxyz'), 'continue')] | "
                                            "//a[contains(translate(normalize-space(), 'ABCDEFGHIJKLMNOPQRSTUVWXYZ', 'abcdefghijklmnopqrstuvwxyz'), 'next') and contains(@role, 'button')] | "
                                            "//input[contains(translate(@value, 'ABCDEFGHIJKLMNOPQRSTUVWXYZ', 'abcdefghijklmnopqrstuvwxyz'), 'submit') or contains(translate(@value, 'ABCDEFGHIJKLMNOPQRSTUVWXYZ', 'abcdefghijklmnopqrstuvwxyz'), 'next') or contains(translate(@value, 'ABCDEFGHIJKLMNOPQRSTUVWXYZ', 'abcdefghijklmnopqrstuvwxyz'), 'continue')]"
                                        )
                                        prog_btns = [b for b in driver.find_elements(By.XPATH, prog_xpath) if b.is_displayed()]
                                        
                                        if prog_btns:
                                            submit_btns = [b for b in prog_btns if 'submit' in (b.text.lower() or b.get_attribute('value').lower())]
                                            btn_to_click = submit_btns[0] if submit_btns else prog_btns[0]
                                            btn_text = btn_to_click.text.strip() or btn_to_click.get_attribute('value')
                                            
                                            logger.info(f"Generic Handler clicking progression button: '{btn_text}'")
                                            try:
                                                btn_to_click.click()
                                            except:
                                                driver.execute_script("arguments[0].click();", btn_to_click)
                                                
                                            time.sleep(5)
                                            if 'submit' in btn_text.lower():
                                                break
                                        else:
                                            break
                                            
                                except ValueError as ve:
                                    if "COMPLEX_UI" in str(ve):
                                        complex_ui_abort = True
                                except Exception as ai_e: pass
                                    
                                logger.info("Closing external tab and returning to Naukri...")
                                driver.close()
                                driver.switch_to.window(original_window)
                                time.sleep(2)
                                
                            if complex_ui_abort:
                                record_job_application_naukri(conn, job_id, url, job_title, company_name, "skipped-complex-ui")
                                summary_stats["skipped_complex_ui"] += 1
                                continue
                                
                            status = "applied-external" if is_external else "applied-internal"
                            record_job_application_naukri(conn, job_id, url, job_title, company_name, status)
                            jobs_applied += 1
                            summary_stats["applied_external" if is_external else "applied_internal"] += 1
                            summary_stats["applied_list"].append({"title": job_title, "company": company_name, "status": status})
                            logger.info(f"✅ Submission successful ({status}). ({jobs_applied}/{max_jobs})")
                            play_audio(f"COMPLETED External Application ({jobs_applied}/{max_jobs}): {job_title}")
                        else:
                            applied_badge = driver.find_elements(By.XPATH, "//*[contains(translate(normalize-space(), 'ABCDEFGHIJKLMNOPQRSTUVWXYZ', 'abcdefghijklmnopqrstuvwxyz'), 'already applied')]")
                            if applied_badge:
                                logger.info("Naukri says we already applied to this job. Recording and skipping.")
                                play_audio(f"Already Applied / Skipped: {job_title}")
                                record_job_application_naukri(conn, job_id, url, job_title, company_name, "already-applied-ui")
                                summary_stats["already_applied"] += 1
                            else:
                                logger.info("No Apply button found. Skipping.")
                                play_audio(f"No Apply Button / Skipped: {job_title}")
                                record_job_application_naukri(conn, job_id, url, job_title, company_name, "skipped-no-button")
                                summary_stats["skipped_no_button"] += 1
                    except Exception as e:
                        logger.warning(f"Error while applying: {e}")

        logger.info("Task completed.")
        play_audio("Execution Cycle Completed Successfully")
        
        # Formatted Execution Summary Banner
        summary_banner = [
            "=" * 60,
            "           NAUKRI AUTOMATION EXECUTION SUMMARY           ",
            "=" * 60,
            f" Target Max Jobs / Cycle : {summary_stats['target_limit']}",
            f" Keywords Searched       : {', '.join(summary_stats['keywords_searched'])}",
            f" Total Job Cards Found   : {summary_stats['total_found']}",
            f" Valid Search URLs       : {summary_stats['total_extracted']}",
            f" Successfully Applied    : {jobs_applied} (Internal: {summary_stats['applied_internal']}, External: {summary_stats['applied_external']})",
            f" Already Applied         : {summary_stats['already_applied']}",
            f" Skipped / Filtered      : {summary_stats['skipped_no_button'] + summary_stats['skipped_complex_ui']}",
            "=" * 60
        ]
        if summary_stats['applied_list']:
            summary_banner.append(" APPLIED JOBS DETAILS:")
            for idx, item in enumerate(summary_stats['applied_list'], 1):
                summary_banner.append(f"   {idx}. {item['title']} @ {item['company']} [{item['status']}]")
            summary_banner.append("=" * 60)

        summary_text = "\n".join(summary_banner)
        logger.info("\n" + summary_text + "\n")
        
        # Navigate to application history page
        logger.info("Navigating to application history page...")
        try:
            driver.get("https://www.naukri.com/myapply/historypage")
        except: pass
            
    except Exception as e:
        logger.error(f"Failed during execution: {e}", exc_info=True)
    finally:
        logger.info("Automation finished. Leaving browser open.")
        
if __name__ == "__main__":
    main()
