import time
from selenium import webdriver
from selenium.webdriver.chrome.options import Options

options = Options()
options.add_argument('--headless')
driver = webdriver.Chrome(options=options)
driver.get('https://www.nasscom.in/members-listing')
time.sleep(8)
with open('page.html', 'w', encoding='utf-8') as f:
    f.write(driver.page_source)
driver.quit()
