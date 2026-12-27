import os

py_path = r'/Users/sandeepjain/Downloads/Claudes/CRM/python_scripts/naukrigulf_scraper.py'
with open(py_path, 'r', encoding='utf-8') as f:
    content = f.read()

old_opts = """    options = webdriver.ChromeOptions()
    options.add_argument('--disable-gpu')
    options.add_argument('--no-sandbox')"""

new_opts = """    options = webdriver.ChromeOptions()
    options.add_argument('--disable-gpu')
    options.add_argument('--no-sandbox')
    options.add_argument('--disable-http2')
    options.add_argument('--disable-blink-features=AutomationControlled')"""

content = content.replace(old_opts, new_opts)

old_login = """        driver.get("https://www.naukrigulf.com/")
        time.sleep(5)
        try:
            # Common IDs for Naukri login"""

new_login = """        driver.get("https://www.naukrigulf.com/")
        time.sleep(5)
        try:
            from selenium.webdriver.common.by import By
            login_btn = driver.find_element(By.XPATH, "//a[contains(translate(text(), 'ABCDEFGHIJKLMNOPQRSTUVWXYZ', 'abcdefghijklmnopqrstuvwxyz'), 'login')]")
            login_btn.click()
            time.sleep(3)
        except Exception:
            pass
            
        try:
            # Common IDs for Naukri login"""

content = content.replace(old_login, new_login)

with open(py_path, 'w', encoding='utf-8') as f:
    f.write(content)

print("Patched!")
