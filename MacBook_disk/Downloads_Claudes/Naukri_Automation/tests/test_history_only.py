import sys, time, json, logging
logging.basicConfig(level=logging.INFO, format='%(asctime)s %(levelname)s %(message)s')
logger = logging.getLogger(__name__)

from selenium import webdriver
from selenium.webdriver.chrome.options import Options
from selenium.webdriver.common.by import By
import os

opts = Options()
opts.add_argument("--no-first-run")
opts.add_argument("--disable-session-crashed-bubble")
opts.add_argument("--start-maximized")
user_data = os.path.join(os.environ['LOCALAPPDATA'], 'Google', 'Chrome', 'User Data Naukri')
opts.add_argument(f"--user-data-dir={user_data}")

driver = webdriver.Chrome(options=opts)
driver.implicitly_wait(5)

try:
    logger.info("Navigating to Naukri History Page to Verify Application...")
    driver.get("https://www.naukri.com/myapply/historypage")
    time.sleep(6)
    
    driver.save_screenshot("history_proof.png")
    history_html = driver.execute_script("return document.body.innerText;")
    
    if "Replicon" in history_html or "Director Customer Success" in history_html:
        logger.info(">>> VERIFIED: JOB APPEARS IN NAUKRI HISTORY PAGE! SUCCESS! <<<")
    else:
        logger.warning("Job did NOT appear in history page. Application failed.")
        
    logger.info(f"Page text (first 500 chars): {history_html[:500]}")

finally:
    driver.quit()
