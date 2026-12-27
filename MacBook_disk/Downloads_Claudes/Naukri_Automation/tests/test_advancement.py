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
    logger.info(f"Navigating to job: {TEST_JOB_URL}")
    driver.get(TEST_JOB_URL)
    time.sleep(6)

    apply_btns = [b for b in driver.find_elements(By.XPATH,
        "//button[contains(translate(normalize-space(),'ABCDEFGHIJKLMNOPQRSTUVWXYZ','abcdefghijklmnopqrstuvwxyz'),'apply')"
        " and not(contains(translate(normalize-space(),'ABCDEFGHIJKLMNOPQRSTUVWXYZ','abcdefghijklmnopqrstuvwxyz'),'applied'))]")
        if b.is_displayed()]
    
    if apply_btns:
        driver.execute_script("arguments[0].click();", apply_btns[0])
        time.sleep(5)
        
        # Step 1
        q1 = driver.execute_script("var b = document.querySelectorAll('.botMsg'); return b.length > 0 ? b[b.length-1].innerText : 'None';")
        logger.info(f"Question 1: {q1.strip()}")
        
        # Fill
        driver.execute_script("""
            var inputs = document.querySelectorAll('input:not([type="hidden"]), [contenteditable="true"]');
            for(var i=0; i<inputs.length; i++) {
                var inp = inputs[i];
                if(inp.offsetWidth > 0) {
                    if (inp.isContentEditable) {
                        inp.focus();
                        document.execCommand('selectAll', false, null);
                        document.execCommand('insertText', false, '5');
                    }
                    inp.dispatchEvent(new Event('input', {bubbles: true}));
                    inp.dispatchEvent(new Event('change', {bubbles: true}));
                }
            }
        """)
        time.sleep(1)
        
        # Click Save
        driver.execute_script("""
            var btns = document.querySelectorAll('div.sendMsg, span.sendMsg');
            for(var i=0; i<btns.length; i++) {
                var btn = btns[i];
                if(btn.offsetWidth > 0) { btn.click(); return; }
            }
        """)
        logger.info("Clicked Save 1")
        time.sleep(5)
        
        # Step 2
        q2 = driver.execute_script("var b = document.querySelectorAll('.botMsg'); return b.length > 0 ? b[b.length-1].innerText : 'None';")
        logger.info(f"Question 2: {q2.strip()}")
        
        # Fill again
        driver.execute_script("""
            var inputs = document.querySelectorAll('input:not([type="hidden"]), [contenteditable="true"]');
            for(var i=0; i<inputs.length; i++) {
                var inp = inputs[i];
                if(inp.offsetWidth > 0) {
                    if (inp.isContentEditable) {
                        inp.focus();
                        document.execCommand('selectAll', false, null);
                        document.execCommand('insertText', false, '5');
                    }
                    inp.dispatchEvent(new Event('input', {bubbles: true}));
                    inp.dispatchEvent(new Event('change', {bubbles: true}));
                }
            }
        """)
        time.sleep(1)
        
        # Click Save again
        driver.execute_script("""
            var btns = document.querySelectorAll('div.sendMsg, span.sendMsg');
            for(var i=0; i<btns.length; i++) {
                var btn = btns[i];
                if(btn.offsetWidth > 0) { btn.click(); return; }
            }
        """)
        logger.info("Clicked Save 2")
        time.sleep(5)
        
        # Step 3
        q3 = driver.execute_script("var b = document.querySelectorAll('.botMsg'); return b.length > 0 ? b[b.length-1].innerText : 'None';")
        logger.info(f"Question 3: {q3.strip()}")
        
        if q1 == q2 and q2 == q3:
            logger.error("CHATBOT IS STUCK! THE QUESTIONS ARE NOT ADVANCING.")
        else:
            logger.info("CHATBOT IS ADVANCING NORMALLY!")

finally:
    driver.quit()
