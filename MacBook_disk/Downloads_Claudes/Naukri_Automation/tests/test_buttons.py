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
        
        # Dump all buttons
        btns = driver.execute_script("""
            return Array.from(document.querySelectorAll('button'))
                .filter(b => b.offsetWidth > 0)
                .map(b => ({text: b.innerText, className: b.className, html: b.outerHTML.substring(0, 100)}));
        """)
        logger.info(f"BUTTONS: {json.dumps(btns, indent=2)}")

finally:
    driver.quit()
