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
    driver.get(TEST_JOB_URL)
    time.sleep(6)

    apply_btns = [b for b in driver.find_elements(By.XPATH,
        "//button[contains(translate(normalize-space(),'ABCDEFGHIJKLMNOPQRSTUVWXYZ','abcdefghijklmnopqrstuvwxyz'),'apply')"
        " and not(contains(translate(normalize-space(),'ABCDEFGHIJKLMNOPQRSTUVWXYZ','abcdefghijklmnopqrstuvwxyz'),'applied'))]")
        if b.is_displayed()]
    
    if apply_btns:
        driver.execute_script("arguments[0].click();", apply_btns[0])
        time.sleep(5)
        
        # Check for iframes
        iframes = driver.execute_script("""
            return Array.from(document.querySelectorAll('iframe')).map(f => f.outerHTML.substring(0, 200));
        """)
        logger.info(f"IFRAMES: {json.dumps(iframes, indent=2)}")
        
        # Check for web components / shadow DOM
        shadows = driver.execute_script("""
            var elements = document.querySelectorAll('*');
            var shadowHosts = [];
            for (var i = 0; i < elements.length; i++) {
                if (elements[i].shadowRoot) {
                    shadowHosts.push(elements[i].tagName);
                }
            }
            return shadowHosts;
        """)
        logger.info(f"SHADOW DOM HOSTS: {shadows}")

        # Try to find input specifically by placeholder
        placeholder_inputs = driver.execute_script("""
            var inputs = [];
            var all = document.querySelectorAll('*');
            for(var i=0; i<all.length; i++) {
                var p = all[i].getAttribute('placeholder');
                if (p && p.toLowerCase().indexOf('message') !== -1) {
                    inputs.push(all[i].outerHTML);
                }
            }
            return inputs;
        """)
        logger.info(f"PLACEHOLDER 'message' elements: {placeholder_inputs}")

        # Try to find any editable div (contenteditable)
        editables = driver.execute_script("""
            var eds = [];
            var all = document.querySelectorAll('[contenteditable="true"]');
            for(var i=0; i<all.length; i++) {
                eds.push(all[i].outerHTML.substring(0,100));
            }
            return eds;
        """)
        logger.info(f"CONTENTEDITABLE: {editables}")

        # Dump main page text to see if chatbot text exists
        page_text = driver.execute_script("return document.body.innerText;")
        logger.info(f"PAGE HAS 'Client Success': {'Client Success' in page_text}")
        logger.info(f"PAGE HAS 'Type message here': {'Type message here' in page_text}")
        logger.info(f"PAGE HAS 'SANDEEP JAIN': {'SANDEEP JAIN' in page_text}")

finally:
    driver.quit()
