import os

path = r'/Users/sandeepjain/Downloads/Claudes/00_MASTER_INTERACTIVE_LAUNCHER_AND_CONTROL_CENTER.bat'
with open(path, 'r', encoding='utf-8') as f:
    content = f.read()

start_idx = content.find(':: CATEGORY 3: INDIA COMPANY, COLLEGE & FACULTY')
end_idx = content.find(':: CATEGORY 4: REGIONAL COMPANY SCRAPERS', start_idx)
# Step back the end_idx so we don't accidentally swallow the line before it
end_idx = content.rfind(':: =========================================================================================', start_idx, end_idx)

if start_idx != -1 and end_idx != -1:
    new_cat3 = r''':: CATEGORY 3: INDIA COMPANY, COLLEGE & FACULTY
:: =========================================================================================
:CAT_3
cls
color 0A
echo =========================================================================================
echo                    [3] INDIA COMPANY, COLLEGE ^& FACULTY SCRAPERS ^& CAMPAIGNS            
echo =========================================================================================
echo.
echo   1. Company Scrapers ^& Campaigns (India)
echo   2. College ^& Faculty Scrapers ^& Campaigns (India)
echo.
echo   [B] Back to Main Menu
echo   [0] Exit
echo.
echo =========================================================================================
set "C3_CHOICE="
set /p "C3_CHOICE=Select an option (1-2, B to go back, 0 to exit): "

if /I "%C3_CHOICE%"=="B" goto MAIN_MENU
if "%C3_CHOICE%"=="0" exit /b 0
if "%C3_CHOICE%"=="1" goto CAT_3_COMPANY
if "%C3_CHOICE%"=="2" goto CAT_3_COLLEGE

echo Invalid choice. Press any key to try again...
pause >nul
goto CAT_3


:: =========================================================================================
:: CATEGORY 3 SUBMENU: COMPANY SCRAPERS & CAMPAIGNS
:: =========================================================================================
:CAT_3_COMPANY
cls
color 0A
echo =========================================================================================
echo                    [3.A] INDIA COMPANY SCRAPERS ^& CAMPAIGNS                              
echo =========================================================================================
echo.
echo   1. Scrape India Company Websites (Google Search)
echo   2. Scrape India Company Contact Emails
echo   3. Scrape Naukri India Company Contact Emails
echo   4. Run Nasscom IT Companies Scraper ^& Campaign
echo.
echo   [B] Back to Main Menu
echo   [0] Exit
echo.
echo =========================================================================================
set "C3COMP_CHOICE="
set /p "C3COMP_CHOICE=Select an option (1-4, B to go back, 0 to exit): "

if /I "%C3COMP_CHOICE%"=="B" goto CAT_3
if "%C3COMP_CHOICE%"=="0" exit /b 0
if "%C3COMP_CHOICE%"=="1" (
    call "/Users/sandeepjain/Downloads/Claudes/CRM/Launchers/01_India_Company_and_Naukri_Database_Scrapers/01_Scrape_India_Company_Websites_via_Google_Search.bat"
    goto CAT_3_COMPANY
)
if "%C3COMP_CHOICE%"=="2" (
    call "/Users/sandeepjain/Downloads/Claudes/CRM/Launchers/01_India_Company_and_Naukri_Database_Scrapers/03_Scrape_India_Company_Contact_Emails.bat"
    goto CAT_3_COMPANY
)
if "%C3COMP_CHOICE%"=="3" (
    call "/Users/sandeepjain/Downloads/Claudes/CRM/Launchers/01_India_Company_and_Naukri_Database_Scrapers/07_Scrape_Naukri_Company_Contact_Emails.bat"
    goto CAT_3_COMPANY
)
if "%C3COMP_CHOICE%"=="4" (
    call "/Users/sandeepjain/Downloads/Claudes/CRM/Companies/India/NasscomScraper/batch/run_scraper.bat"
    goto CAT_3_COMPANY
)

echo Invalid choice. Press any key to try again...
pause >nul
goto CAT_3_COMPANY


:: =========================================================================================
:: CATEGORY 3 SUBMENU: COLLEGE & FACULTY SCRAPERS & CAMPAIGNS
:: =========================================================================================
:CAT_3_COLLEGE
cls
color 0A
echo =========================================================================================
echo                    [3.B] INDIA COLLEGE ^& FACULTY SCRAPERS ^& CAMPAIGNS                    
echo =========================================================================================
echo.
echo   1. Scrape College Emails (India)
echo   2. Scrape Faculty Emails (India)
echo   3. Send College ^& Faculty Campaign Emails via Brevo (580 Daily)
echo   4. Dry-Run College ^& Faculty Campaign Emails
echo.
echo   [B] Back to Main Menu
echo   [0] Exit
echo.
echo =========================================================================================
set "C3COLL_CHOICE="
set /p "C3COLL_CHOICE=Select an option (1-4, B to go back, 0 to exit): "

if /I "%C3COLL_CHOICE%"=="B" goto CAT_3
if "%C3COLL_CHOICE%"=="0" exit /b 0
if "%C3COLL_CHOICE%"=="1" (
    call "/Users/sandeepjain/Downloads/Claudes/CRM/Launchers/02_India_College_Faculty_Database_Scrapers/01_Scrape_College_Emails_India.bat"
    goto CAT_3_COLLEGE
)
if "%C3COLL_CHOICE%"=="2" (
    call "/Users/sandeepjain/Downloads/Claudes/CRM/Launchers/02_India_College_Faculty_Database_Scrapers/02_Scrape_Faculty_Emails_India.bat"
    goto CAT_3_COLLEGE
)
if "%C3COLL_CHOICE%"=="3" (
    call "/Users/sandeepjain/Downloads/Claudes/CRM/Launchers/02_India_College_Faculty_Database_Scrapers/03_Send_College_Faculty_Campaign_Emails_Brevo.bat"
    goto CAT_3_COLLEGE
)
if "%C3COLL_CHOICE%"=="4" (
    call "/Users/sandeepjain/Downloads/Claudes/CRM/Launchers/02_India_College_Faculty_Database_Scrapers/04_Dry_Run_College_Faculty_Campaign_Emails.bat"
    goto CAT_3_COLLEGE
)

echo Invalid choice. Press any key to try again...
pause >nul
goto CAT_3_COLLEGE


'''
    
    content = content[:start_idx] + new_cat3 + content[end_idx:]
    with open(path, 'w', encoding='utf-8') as f:
        f.write(content)
    print("Menu updated successfully.")
else:
    print("Could not find boundaries")
