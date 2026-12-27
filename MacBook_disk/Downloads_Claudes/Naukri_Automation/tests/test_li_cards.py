import sys, time, json, logging
logging.basicConfig(level=logging.INFO, format='%(asctime)s %(levelname)s %(message)s')
logger = logging.getLogger(__name__)

from selenium import webdriver
from selenium.webdriver.firefox.options import Options as FirefoxOptions
from selenium.webdriver.common.by import By
import os

opts = FirefoxOptions()
driver = webdriver.Firefox(options=opts)
driver.implicitly_wait(5)

try:
    logger.info("Navigating to LinkedIn Jobs...")
    driver.get("https://www.linkedin.com/jobs/search/?currentJobId=4452546728&f_E=5%2C6&geoId=102713980&origin=JOB_SEARCH_PAGE_JOB_FILTER&refresh=true&sortBy=R&spellCorrectionEnabled=true")
    time.sleep(15)
    
    cards1 = driver.find_elements(By.XPATH, "//a[contains(@href, '/jobs/view/')]/ancestor::li[1]")
    logger.info(f"Cards found with li: {len(cards1)}")
    
    cards2 = driver.find_elements(By.XPATH, "//a[contains(@href, '/jobs/view/')]/ancestor::div[contains(@class, '')][1]")
    logger.info(f"Cards found with div: {len(cards2)}")

finally:
    driver.quit()
