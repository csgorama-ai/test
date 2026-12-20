import sys, time, json, logging
logging.basicConfig(level=logging.INFO, format='%(asctime)s %(levelname)s %(message)s')
logger = logging.getLogger(__name__)

from selenium import webdriver
from selenium.webdriver.chrome.options import Options
from selenium.webdriver.common.by import By
from selenium.webdriver.support.ui import WebDriverWait
from selenium.webdriver.support import expected_conditions as EC

EMAIL    = "jain35@gmail.com"
# 2026-12-20: password read from CRM/Configs/naukri_credentials.json (kept out of GitHub)
import os as _os
PASSWORD = json.load(open(_os.path.join(_os.path.dirname(_os.path.abspath(__file__)), "..", "..", "CRM", "Configs", "naukri_credentials.json"), encoding="utf-8-sig")).get("password", "")
# Job from previous run that had chatbot (confirmed from earlier logs)
TEST_JOB_URL = "https://www.naukri.com/job-listings-director-product-security-highradius-hyderabad-0-to-0-years-260826019844"

opts = Options()
opts.add_argument("--no-first-run")
opts.add_argument("--disable-session-crashed-bubble")
opts.add_argument("--start-maximized")
opts.add_argument(r"--user-data-dir=C:\Temp\naukri_selenium_test")

driver = webdriver.Chrome(options=opts)
driver.implicitly_wait(3)

try:
    # LOGIN
    logger.info("Navigating to login page...")
    driver.get("https://www.naukri.com/nlogin/login")
    time.sleep(4)

    try:
        WebDriverWait(driver,8).until(EC.visibility_of_element_located((By.ID,"usernameField")))
        driver.find_element(By.ID,"usernameField").send_keys(EMAIL)
        driver.find_element(By.ID,"passwordField").send_keys(PASSWORD)
        driver.find_element(By.XPATH,"//button[@type='submit' and contains(.,'Login')]").click()
        logger.info("Login clicked, waiting 10s...")
        time.sleep(10)
    except:
        logger.info("Login form not found - might already be logged in")

    logger.info(f"Current URL: {driver.current_url}")
    logger.info(f"Page title: {driver.title}")

    # Verify login by checking for username in page
    page_src_snippet = driver.find_elements(By.XPATH, "//*[contains(@class,'nI-gNb-menuBtn') or contains(@class,'user-name') or contains(@class,'logged')]")
    logger.info(f"Login indicator elements: {[e.text[:50] for e in page_src_snippet[:3]]}")

    # Go directly to the known chatbot job
    logger.info(f"\nNavigating to known chatbot job: {TEST_JOB_URL}")
    driver.get(TEST_JOB_URL)
    time.sleep(5)
    logger.info(f"Page title: {driver.title}")

    # Find and click Apply
    apply_btns = [b for b in driver.find_elements(By.XPATH,
        "//button[contains(translate(normalize-space(),'ABCDEFGHIJKLMNOPQRSTUVWXYZ','abcdefghijklmnopqrstuvwxyz'),'apply')"
        " and not(contains(translate(normalize-space(),'ABCDEFGHIJKLMNOPQRSTUVWXYZ','abcdefghijklmnopqrstuvwxyz'),'applied'))]")
        if b.is_displayed()]
    
    logger.info(f"Apply buttons found: {[b.text for b in apply_btns]}")
    
    if apply_btns:
        orig_handles = set(driver.window_handles)
        logger.info("Clicking Apply...")
        driver.execute_script("arguments[0].click();", apply_btns[0])
        
        # Wait progressively and dump DOM at each stage
        for wait_sec in [2, 4, 6, 10]:
            time.sleep(2)
            new_handles = set(driver.window_handles) - orig_handles
            if new_handles:
                logger.info(f"External tab opened after {wait_sec}s")
                break
            
            all_btns = driver.execute_script("""
                return Array.from(document.querySelectorAll('button'))
                    .filter(b => b.offsetWidth > 0)
                    .map(b => ({text:(b.innerText||'').trim().substring(0,50), cls:b.className.substring(0,60)}));
            """)
            all_inputs = driver.execute_script("""
                return Array.from(document.querySelectorAll('input,select,textarea'))
                    .filter(i => i.offsetWidth > 0 && i.getAttribute('tabindex') !== '-1')
                    .map(i => i.outerHTML.substring(0,120));
            """)
            all_labels = driver.execute_script("""
                return Array.from(document.querySelectorAll('label'))
                    .filter(l => l.offsetWidth > 0 && !l.closest('nav') && !l.closest('header'))
                    .map(l => ({text:l.innerText.trim().substring(0,60), html:l.outerHTML.substring(0,120)}));
            """)
            # Also grab any overlay/modal/drawer visible divs
            overlays = driver.execute_script("""
                var selectors = ['[class*=modal]','[class*=overlay]','[class*=drawer]','[class*=layer]',
                    '[class*=chatbot]','[class*=bot]','[class*=questionnaire]','[class*=apply-popup]'];
                var found = [];
                selectors.forEach(function(sel){
                    var els = document.querySelectorAll(sel);
                    els.forEach(function(el){
                        if(el.offsetWidth > 0 && el.offsetHeight > 0){
                            found.push({sel:sel, cls:el.className.substring(0,80), html:el.outerHTML.substring(0,200)});
                        }
                    });
                });
                return found.slice(0,10);
            """)
            
            logger.info(f"\n--- After {wait_sec}s ---")
            logger.info(f"BUTTONS: {json.dumps(all_btns)}")
            logger.info(f"INPUTS: {json.dumps(all_inputs)}")
            logger.info(f"LABELS: {json.dumps(all_labels[:10])}")
            logger.info(f"OVERLAYS: {json.dumps(overlays)}")

    logger.info("\nAll done. Sleeping 5s...")
    time.sleep(5)

finally:
    driver.quit()
    logger.info("Browser closed.")
