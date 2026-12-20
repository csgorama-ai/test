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
        
        chat_html = driver.execute_script("""
            var all = document.querySelectorAll('*');
            for(var i=0; i<all.length; i++) {
                var cls = all[i].className;
                if(typeof cls === 'string' && cls.indexOf('chatbot') !== -1 && cls.indexOf('container') !== -1) {
                    return all[i].outerHTML;
                }
            }
            
            // fallback
            var msg = document.querySelector('.botMsg');
            if(msg) {
                var curr = msg;
                while(curr && curr.tagName !== 'BODY') {
                    if(curr.innerHTML.indexOf('Yes') !== -1 && curr.innerHTML.indexOf('No') !== -1) {
                        return curr.outerHTML;
                    }
                    curr = curr.parentElement;
                }
                return msg.parentElement.parentElement.parentElement.outerHTML;
            }
            return "NO CHATBOT FOUND";
        """)
        
        with open("chat_full.txt", "w", encoding="utf-8") as f:
            f.write(chat_html)
        logger.info("Saved chat_full.txt")

finally:
    driver.quit()
