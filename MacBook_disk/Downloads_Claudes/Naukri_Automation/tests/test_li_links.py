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
    
    links = driver.find_elements(By.TAG_NAME, "a")
    job_links = [l.get_attribute("href") for l in links if l.get_attribute("href") and "/jobs/" in l.get_attribute("href")]
    
    logger.info(f"Found {len(job_links)} job related links")
    for jl in job_links[:10]:
        logger.info(f"Link: {jl}")

finally:
    driver.quit()
