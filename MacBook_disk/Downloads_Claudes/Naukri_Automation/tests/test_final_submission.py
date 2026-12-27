import sys, time, json, logging
logging.basicConfig(level=logging.INFO, format='%(asctime)s %(levelname)s %(message)s')
logger = logging.getLogger(__name__)

from selenium import webdriver
from selenium.webdriver.chrome.options import Options
from selenium.webdriver.common.by import By
import os

TEST_JOB_URL = "https://www.naukri.com/job-listings-director-customer-success-managing-clients-in-north-america-is-a-mus-replicon-bengaluru-12-to-20-years-270826030098"

opts = Options()
opts.add_argument("--no-first-run")
opts.add_argument("--disable-session-crashed-bubble")
opts.add_argument("--start-maximized")
user_data = os.path.join(os.environ['LOCALAPPDATA'], 'Google', 'Chrome', 'User Data Naukri')
opts.add_argument(f"--user-data-dir={user_data}")

driver = webdriver.Chrome(options=opts)
driver.implicitly_wait(5)

try:
    logger.info(f"Navigating directly to job: {TEST_JOB_URL}")
    driver.get(TEST_JOB_URL)
    time.sleep(6)

    # Find and click Apply
    apply_btns = [b for b in driver.find_elements(By.XPATH,
        "//button[contains(translate(normalize-space(),'ABCDEFGHIJKLMNOPQRSTUVWXYZ','abcdefghijklmnopqrstuvwxyz'),'apply')"
        " and not(contains(translate(normalize-space(),'ABCDEFGHIJKLMNOPQRSTUVWXYZ','abcdefghijklmnopqrstuvwxyz'),'applied'))]")
        if b.is_displayed()]
    
    if apply_btns:
        logger.info("Clicking Apply to trigger Chatbot...")
        driver.execute_script("arguments[0].click();", apply_btns[0])
        time.sleep(5)
        
        # Test our NEW JS injection logic
        filled = driver.execute_script("""
            var answered = 0;
            var inputs = document.querySelectorAll('input:not([type="hidden"]):not([type="radio"]):not([type="checkbox"]):not([type="submit"]):not([type="button"]), textarea, [contenteditable="true"]');
            for(var i=0; i<inputs.length; i++) {
                var inp = inputs[i];
                if(inp.offsetWidth <= 0 || inp.offsetHeight <= 0) continue;
                if(inp.closest('nav') || inp.closest('header')) continue;
                
                if (inp.isContentEditable) {
                    inp.textContent = '10';
                } else {
                    inp.value = '10';
                }
                inp.dispatchEvent(new Event('input', {bubbles: true}));
                inp.dispatchEvent(new Event('change', {bubbles: true}));
                answered++;
            }
            return answered;
        """)
        logger.info(f"Inputs filled: {filled}")
        time.sleep(2)
        
        # Test our NEW Save Button logic
        save_clicked = driver.execute_script("""
            var btns = document.querySelectorAll('button, div.sendMsg, span.sendMsg');
            for(var i=0; i<btns.length; i++) {
                var btn = btns[i];
                var t = (btn.innerText || btn.textContent || '').toLowerCase().trim();
                if(t === 'save' || t === 'submit' || t === 'next' || t === 'proceed' || t === 'send') {
                    if(btn.offsetWidth > 0 && !btn.closest('nav') && !btn.closest('header')) {
                        if(btn.className.indexOf('save-job-button') === -1) {
                            btn.click();
                            return true;
                        }
                    }
                }
            }
            return false;
        """)
        logger.info(f"Save button clicked: {save_clicked}")
        time.sleep(5)
        
        # Final status
        success_msgs = driver.find_elements(By.XPATH, "//*[contains(translate(., 'ABCDEFGHIJKLMNOPQRSTUVWXYZ', 'abcdefghijklmnopqrstuvwxyz'), 'successfully applied') or text()='Applied']")
        logger.info(f"Submission confirmed: {len(success_msgs) > 0}")

finally:
    driver.quit()
