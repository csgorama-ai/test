import sys, time, json, logging
logging.basicConfig(level=logging.INFO, format='%(asctime)s %(levelname)s %(message)s')
logger = logging.getLogger(__name__)

from selenium import webdriver
from selenium.webdriver.chrome.options import Options
from selenium.webdriver.common.by import By

TEST_JOB_URL = "https://www.naukri.com/job-listings-director-customer-success-managing-clients-in-north-america-is-a-mus-replicon-bengaluru-12-to-20-years-270826030098"

opts = Options()
opts.add_argument("--no-first-run")
opts.add_argument("--disable-session-crashed-bubble")
opts.add_argument("--start-maximized")
# Use the user's exact profile
import os
user_data = os.path.join(os.environ['LOCALAPPDATA'], 'Google', 'Chrome', 'User Data Naukri')
opts.add_argument(f"--user-data-dir={user_data}")

driver = webdriver.Chrome(options=opts)
driver.implicitly_wait(5)

try:
    logger.info(f"Navigating directly to job: {TEST_JOB_URL}")
    driver.get(TEST_JOB_URL)
    time.sleep(6)
    logger.info(f"Page title: {driver.title}")

    # Find and click Apply
    apply_btns = [b for b in driver.find_elements(By.XPATH,
        "//button[contains(translate(normalize-space(),'ABCDEFGHIJKLMNOPQRSTUVWXYZ','abcdefghijklmnopqrstuvwxyz'),'apply')"
        " and not(contains(translate(normalize-space(),'ABCDEFGHIJKLMNOPQRSTUVWXYZ','abcdefghijklmnopqrstuvwxyz'),'applied'))]")
        if b.is_displayed()]
    
    if apply_btns:
        logger.info("Clicking Apply...")
        driver.execute_script("arguments[0].click();", apply_btns[0])
        time.sleep(5)
        
        # Now the chatbot should be open! Let's dump all inputs and textareas
        all_inputs = driver.execute_script("""
            return Array.from(document.querySelectorAll('input,textarea'))
                .filter(i => i.offsetWidth > 0)
                .map(i => i.outerHTML.substring(0,300));
        """)
        logger.info(f"VISIBLE INPUTS: {json.dumps(all_inputs, indent=2)}")
        
        all_labels = driver.execute_script("""
            return Array.from(document.querySelectorAll('label, .botMsg, [class*="chatbot"]'))
                .filter(l => l.offsetWidth > 0)
                .map(l => ({tag:l.tagName, text:l.innerText.trim().substring(0,60), html:l.outerHTML.substring(0,120)}));
        """)
        logger.info(f"CHATBOT TEXT/LABELS: {json.dumps(all_labels[:15], indent=2)}")

        # Try to type into the first visible input just to see if it works
        try:
            driver.execute_script("""
                var inputs = document.querySelectorAll('input:not([type="hidden"]), textarea');
                for(var i=0; i<inputs.length; i++) {
                    var inp = inputs[i];
                    if(inp.offsetWidth > 0 && !inp.closest('nav') && !inp.closest('header')) {
                        inp.value = '5';
                        inp.dispatchEvent(new Event('input', {bubbles: true}));
                        inp.dispatchEvent(new Event('change', {bubbles: true}));
                    }
                }
            """)
            logger.info("Executed JS injection to fill '5'")
        except Exception as e:
            logger.error(f"JS injection failed: {e}")

        time.sleep(3)
        # Take a screenshot to verify what happened
        driver.save_screenshot("chatbot_test.png")
        logger.info("Saved screenshot to chatbot_test.png")

    else:
        logger.warning("No Apply button found (might already be applied).")

    logger.info("Done. Sleeping 5s...")
    time.sleep(5)

finally:
    driver.quit()
    logger.info("Browser closed.")
