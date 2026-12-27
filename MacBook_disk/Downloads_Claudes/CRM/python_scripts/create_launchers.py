import os
import sys
import ctypes

# Disable Windows QuickEdit Mode to prevent script pausing on mouse click
if sys.platform == "win32":
    kernel32 = ctypes.windll.kernel32
    handle = kernel32.GetStdHandle(-10) # STD_INPUT_HANDLE
    mode = ctypes.c_uint32()
    kernel32.GetConsoleMode(handle, ctypes.byref(mode))
    mode.value &= ~0x0040 # Remove ENABLE_QUICK_EDIT_MODE flag
    kernel32.SetConsoleMode(handle, mode)

countries = ["Pakistan", "India", "Bangladesh", "Indonesia"]
launchers_base = r"/Users/sandeepjain/Downloads/Claudes/CRM/Launchers"

for country in countries:
    country_dir = os.path.join(launchers_base, country)
    os.makedirs(country_dir, exist_ok=True)
    
    # 01 Google Scraper
    google_content = f"""@echo off
title Google Search Scraper ({country})
cd /d "/Users/sandeepjain/Downloads/Claudes/CRM"

echo =================================================
echo   Google Search Scraper - {country} Database
echo =================================================
echo.

python python_scripts\\google_scraper.py Configs\\config_{country.lower()}.json

echo.
pause
"""
    with open(os.path.join(country_dir, f"01_Scrape_Google_{country}.bat"), "w") as f:
        f.write(google_content)

    # 02 Wiki Scraper
    wiki_content = f"""@echo off
title Wikipedia Scraper ({country})
cd /d "/Users/sandeepjain/Downloads/Claudes/CRM"

echo =================================================
echo   Wikipedia Scraper - {country} Database
echo =================================================
echo.

python python_scripts\\wiki_scraper.py Configs\\config_{country.lower()}.json

echo.
pause
"""
    with open(os.path.join(country_dir, f"02_Scrape_Wiki_{country}.bat"), "w") as f:
        f.write(wiki_content)

    # 03 Email Scraper
    email_content = f"""@echo off
title Email Scraper ({country})
cd /d "/Users/sandeepjain/Downloads/Claudes/CRM"

echo =================================================
echo   Email Scraper - {country} Database
echo =================================================
echo.

python python_scripts\\scrape_emails.py Configs\\config_{country.lower()}.json

echo.
pause
"""
    with open(os.path.join(country_dir, f"03_Scrape_Emails_{country}.bat"), "w") as f:
        f.write(email_content)

# 04 View Dashboard (Global)
global_content = f"""@echo off
title Global Scraper Dashboard
cd /d "/Users/sandeepjain/Downloads/Claudes/CRM"

python python_scripts\\check_status.py

echo.
pause
"""
with open(os.path.join(launchers_base, "04_View_Global_Dashboard.bat"), "w") as f:
    f.write(global_content)
    
print("All country launcher batch files generated successfully in Launchers country folders!")
