import sys, time, json, logging
logging.basicConfig(level=logging.INFO, format='%(asctime)s %(levelname)s %(message)s')
logger = logging.getLogger(__name__)

from selenium import webdriver
from selenium.webdriver.firefox.options import Options as FirefoxOptions
from selenium.webdriver.common.by import By
import re

opts = FirefoxOptions()
driver = webdriver.Firefox(options=opts)
driver.implicitly_wait(5)

try:
    logger.info("Navigating to LinkedIn Jobs...")
    driver.get("https://www.linkedin.com/jobs/search/?currentJobId=4452546728&f_E=5%2C6&geoId=102713980&origin=JOB_SEARCH_PAGE_JOB_FILTER&refresh=true&sortBy=R&spellCorrectionEnabled=true")
    time.sleep(15)
    
    job_cards = driver.find_elements(By.XPATH, "//a[contains(@href, '/jobs/view/')]/ancestor::li[1]")
    if not job_cards:
        job_cards = driver.find_elements(By.XPATH, "//a[contains(@href, '/jobs/view/')]/ancestor::div[contains(@class, '')][1]")
    
    logger.info(f"Initial job cards found: {len(job_cards)}")
    
    unique_cards = []
    seen_urls = set()
    for card in job_cards:
        try:
            url = card.find_element(By.XPATH, ".//a[contains(@href, '/jobs/view/')]").get_attribute("href")
            job_id_match = re.search(r'/view/.*?(\d+)(?:\?|/|$)', url)
            if job_id_match:
                jid = job_id_match.group(1)
                if jid not in seen_urls:
                    seen_urls.add(jid)
                    unique_cards.append((card, jid))
            else:
                logger.warning(f"Regex failed on url: {url}")
        except Exception as e:
            logger.warning(f"Exception on card: {e}")
            pass

    logger.info(f"Unique job cards found: {len(unique_cards)}")

finally:
    driver.quit()
