import sys, time, json, logging, re
logging.basicConfig(level=logging.INFO, format='%(asctime)s %(levelname)s %(message)s')
logger = logging.getLogger(__name__)

from selenium import webdriver
from selenium.webdriver.firefox.options import Options as FirefoxOptions
from selenium.webdriver.common.by import By

opts = FirefoxOptions()
opts.profile = r"C:\Users\HP\AppData\Roaming\Mozilla\Firefox\Profiles\2be1w6da.default"

driver = webdriver.Firefox(options=opts)
driver.implicitly_wait(5)

try:
    logger.info("Navigating to LinkedIn Jobs...")
    driver.get("https://www.linkedin.com/jobs/search/?currentJobId=4452546728&f_E=5%2C6&geoId=102713980&origin=JOB_SEARCH_PAGE_JOB_FILTER&refresh=true&sortBy=R&spellCorrectionEnabled=true")
    time.sleep(15)
    
    # EXACT LOGIC FROM SUITE
    job_cards = driver.find_elements(By.XPATH, "//a[contains(@href, '/jobs/view/')]/ancestor::li[1]")
    if not job_cards:
        job_cards = driver.find_elements(By.XPATH, "//a[contains(@href, '/jobs/view/')]/ancestor::div[contains(@class, '')][1]")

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
        except: pass

    logger.info(f"Found {len(unique_cards)} unique job cards.")
    
    if unique_cards:
        links = driver.find_elements(By.XPATH, "//a[contains(@href, '/jobs/view/')]")
        valid_links = []
        seen = set()
        for lnk in links:
            try:
                href = lnk.get_attribute("href")
                m = re.search(r'/view/.*?(\d+)(?:\?|/|$)', href)
                if m and m.group(1) not in seen:
                    seen.add(m.group(1))
                    valid_links.append((lnk, m.group(1)))
            except: pass
            
        logger.info(f"Valid links extracted: {len(valid_links)}")
        
        card_link, job_id = valid_links[0]
        logger.info(f"Clicking on job {job_id}")
        
        driver.execute_script("arguments[0].scrollIntoView({behavior: 'smooth', block: 'center'});", card_link)
        time.sleep(2)
        try:
            card_link.click()
        except:
            driver.execute_script("arguments[0].click();", card_link)
            
        logger.info("Waiting 6 seconds for right pane to load...")
        time.sleep(6)
        
        apply_buttons = driver.find_elements(By.XPATH, "//button[contains(translate(normalize-space(), 'ABCDEFGHIJKLMNOPQRSTUVWXYZ', 'abcdefghijklmnopqrstuvwxyz'), 'apply') and not(contains(translate(normalize-space(), 'ABCDEFGHIJKLMNOPQRSTUVWXYZ', 'abcdefghijklmnopqrstuvwxyz'), 'applied'))]")
        valid_apply_btns = [b for b in apply_buttons if b.is_displayed()]
        
        if valid_apply_btns:
            logger.info("Found Apply Button! Clicking it...")
            apply_btn = valid_apply_btns[0]
            try:
                apply_btn.click()
            except:
                driver.execute_script("arguments[0].click();", apply_btn)
            
            time.sleep(6)
            driver.save_screenshot("/Users/sandeepjain/Downloads/Claudes/Naukri_Automation/li_apply_clicked.png")
            logger.info("Clicked and saved screenshot!")
        else:
            logger.warning("Could not find Apply button in right pane.")
            driver.save_screenshot("/Users/sandeepjain/Downloads/Claudes/Naukri_Automation/li_no_apply_btn.png")
            
finally:
    driver.quit()
