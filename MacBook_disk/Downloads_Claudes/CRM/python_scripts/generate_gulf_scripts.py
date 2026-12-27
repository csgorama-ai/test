import os

base = r'/Users/sandeepjain/Downloads/Claudes/CRM/python_scripts'

# 1. Duplicate and Patch naukri_scraper.py
with open(os.path.join(base, 'naukri_scraper.py'), 'r', encoding='utf-8') as f:
    scraper = f.read()

# Replace DB path
scraper = scraper.replace(r'config.get("search_db")', r'r"/Users/sandeepjain/Downloads/Claudes/CRM/Companies/Gulf/companies_gulf.db"')
# Replace login URL
scraper = scraper.replace('https://www.naukri.com/nlogin/login', 'https://www.naukrigulf.com/login')
# Replace base URL
scraper = scraper.replace('https://www.naukri.com/mnjuser/recommendedjobs', 'https://www.naukrigulf.com/recommended-jobs')
# Replace search URL format
scraper = scraper.replace('https://www.naukri.com/{formatted_query}-jobs', 'https://www.naukrigulf.com/{formatted_query}-jobs')
scraper = scraper.replace('https://www.naukri.com/', 'https://www.naukrigulf.com/')
# Fix prints
scraper = scraper.replace('Naukri Scraper - India', 'NaukriGulf Scraper - Middle East')

with open(os.path.join(base, 'naukrigulf_scraper.py'), 'w', encoding='utf-8') as f:
    f.write(scraper)


# 2. Duplicate and Patch naukri_website_resolver.py
with open(os.path.join(base, 'naukri_website_resolver.py'), 'r', encoding='utf-8') as f:
    resolver = f.read()

# Replace config loading with direct DB path
resolver = resolver.replace(
"""    if not os.path.exists(config_path):
        print(f"[{datetime.now().strftime('%Y-%m-%d %H:%M:%S')}] ERROR: {config_path} not found!")
        return

    with open(config_path, 'r') as f:
        config = json.load(f)
        
    db_path = config.get("search_db", "")""",
"""    db_path = r"/Users/sandeepjain/Downloads/Claudes/CRM/Companies/Gulf/companies_gulf.db/""""
)

resolver = resolver.replace('Naukri Email Scraper', 'NaukriGulf Website Resolver')

with open(os.path.join(base, 'naukrigulf_website_resolver.py'), 'w', encoding='utf-8') as f:
    f.write(resolver)


# 3. Duplicate and Patch naukri_email_scraper.py
with open(os.path.join(base, 'naukri_email_scraper.py'), 'r', encoding='utf-8') as f:
    email_scraper = f.read()

# Same config replacement
email_scraper = email_scraper.replace(
"""    if not os.path.exists(config_path):
        print(f"[{datetime.now().strftime('%Y-%m-%d %H:%M:%S')}] ERROR: {config_path} not found!")
        return

    with open(config_path, 'r') as f:
        config = json.load(f)
        
    db_path = config.get("search_db", "")""",
"""    db_path = r"/Users/sandeepjain/Downloads/Claudes/CRM/Companies/Gulf/companies_gulf.db/""""
)

email_scraper = email_scraper.replace('Naukri Email Scraper', 'NaukriGulf Email Scraper')

with open(os.path.join(base, 'naukrigulf_email_scraper.py'), 'w', encoding='utf-8') as f:
    f.write(email_scraper)


# 4. Create Batch Launchers
launchers_dir = r'/Users/sandeepjain/Downloads/Claudes/CRM/Launchers/Gulf Company'

b1 = """@echo off
title NaukriGulf Scraper
echo ===================================================
echo   NaukriGulf Scraper - Middle East Database
echo ===================================================
echo.
python /Users/sandeepjain/Downloads/Claudes/CRM//python_scripts//naukrigulf_scraper.py
pause"""

b2 = """@echo off
title NaukriGulf Website Resolver
echo ===================================================
echo   NaukriGulf Website Resolver
echo ===================================================
echo.
python /Users/sandeepjain/Downloads/Claudes/CRM//python_scripts//naukrigulf_website_resolver.py
pause"""

b3 = """@echo off
title NaukriGulf Email Scraper
echo ===================================================
echo   NaukriGulf Email Scraper
echo ===================================================
echo.
python /Users/sandeepjain/Downloads/Claudes/CRM//python_scripts//naukrigulf_email_scraper.py
pause"""

with open(os.path.join(launchers_dir, '01_NaukriGulf_Scraper.bat'), 'w') as f: f.write(b1)
with open(os.path.join(launchers_dir, '02_NaukriGulf_Resolve_Websites.bat'), 'w') as f: f.write(b2)
with open(os.path.join(launchers_dir, '03_NaukriGulf_Scrape_Emails.bat'), 'w') as f: f.write(b3)

print("Gulf scripts and launchers generated!")
