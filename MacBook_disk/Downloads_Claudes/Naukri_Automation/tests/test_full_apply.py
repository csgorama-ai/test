import sys, time, json, logging, re, os
logging.basicConfig(level=logging.INFO, format='%(asctime)s %(levelname)s %(message)s')
logger = logging.getLogger(__name__)

from selenium import webdriver
from selenium.webdriver.firefox.options import Options as FirefoxOptions
from selenium.webdriver.common.by import By

# Setup paths
SCRIPT_DIR = r"/Users/sandeepjain/Downloads/Claudes/Script_to_run_all_LinkedIn_Instagram_scripts"
sys.path.append(SCRIPT_DIR)
sys.path.append(os.path.join(SCRIPT_DIR, "JobsAutomation"))

from JobsAutomation.Zlinkedin_jobs_apply import run_task_jobs_apply

opts = FirefoxOptions()
opts.profile = r"C:\Users\HP\AppData\Roaming\Mozilla\Firefox\Profiles\2be1w6da.default"

driver = webdriver.Firefox(options=opts)
driver.implicitly_wait(5)

try:
    logger.info("Navigating to LinkedIn Jobs...")
    driver.get("https://www.linkedin.com/jobs/search/?keywords=Program%20Manager&f_EA=true&geoId=102713980&sortBy=DD")
    time.sleep(15)
    
    # Force switch to main window
    driver.switch_to.window(driver.window_handles[0])
    
    # Run the full job apply task
    run_task_jobs_apply(driver)
    
    # Take screenshot at the end
    driver.save_screenshot("/Users/sandeepjain/Downloads/Claudes/Naukri_Automation/li_final_success.png")
    logger.info("Took final screenshot!")
finally:
    driver.quit()



