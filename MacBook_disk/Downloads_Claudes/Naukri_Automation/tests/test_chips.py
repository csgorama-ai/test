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
        
        # Dump the chat container inner HTML so we can see exactly what the Yes/No chips are
        chat_html = driver.execute_script("""
            var botMsgs = document.querySelectorAll('.botMsg');
            if(botMsgs.length > 0) {
                // Return the parent container of the last bot message so we catch the chips below it
                var parent = botMsgs[botMsgs.length-1].parentElement.parentElement;
                return parent.innerHTML;
            }
            return "NO BOT MSG FOUND";
        """)
        
        with open("chat_html.txt", "w", encoding="utf-8") as f:
            f.write(chat_html)
        logger.info(f"Saved chat HTML. First 500 chars: {chat_html[:500]}")

finally:
    driver.quit()
