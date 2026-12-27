import os

path = r'/Users/sandeepjain/Downloads/Claudes/00_MASTER_INTERACTIVE_LAUNCHER_AND_CONTROL_CENTER.bat'
with open(path, 'r', encoding='utf-8') as f:
    content = f.read()

old_cat2 = '''echo   [M] RUN MASTER POPULATOR FOR ALL 22 COUNTRIES (AUTOMATED POPULATION)
echo.
echo   --- DATABASE POPULATORS (EMPLOYER LISTS) ---
echo   1. Populate Databases: Countries A - H  (AU, AT, BE, CA, CZ, FI, FR, DE)
echo   2. Populate Databases: Countries I - M  (IE, IT, NL)
echo   3. Populate Databases: Countries N - Z  (NZ, NO, PL, PT, RO, SG, ES, SE, CH, UK, US)
echo.
echo   --- WEBSITE ^& EMAIL SCRAPERS (PLAYWRIGHT ENRICHMENT) ---
echo   4. Scrape Websites ^& Emails: Countries A - H
echo   5. Scrape Websites ^& Emails: Countries I - M
echo   6. Scrape Websites ^& Emails: Countries N - Z
echo.
echo   --- CAMPAIGNS ^& OUTREACH ---
echo   7. Staffing USA ^& Global CV Outreach
echo   8. International Job Email Sender Campaigns (US, UK, Netherlands)
echo.
echo   [B] Back to Main Menu
echo   [0] Exit
echo.
echo =========================================================================================
set "C2_CHOICE="
set /p "C2_CHOICE=Select an option (1-8, M for Master, B to go back, 0 to exit): "

if /I "%C2_CHOICE%"=="B" goto MAIN_MENU
if "%C2_CHOICE%"=="0" exit /b 0
if /I "%C2_CHOICE%"=="M" (
    call "/Users/sandeepjain/Downloads/Claudes/00_MASTER_POPULATE_ALL_COUNTRIES.bat"
    goto CAT_2
)
if "%C2_CHOICE%"=="1" goto CAT_2_AH
if "%C2_CHOICE%"=="2" goto CAT_2_IM
if "%C2_CHOICE%"=="3" goto CAT_2_NZ
if "%C2_CHOICE%"=="4" goto CAT_2_SCRAPE_AH
if "%C2_CHOICE%"=="5" goto CAT_2_SCRAPE_IM
if "%C2_CHOICE%"=="6" goto CAT_2_SCRAPE_NZ
if "%C2_CHOICE%"=="7" (
    call "/Users/sandeepjain/Downloads/Claudes/Jobs/Launchers/04_Staffing_USA_Global_IT_Outreach/01_Send_Staffing_USA_and_Global_CV_Outreach.bat"
    goto CAT_2
)
if "%C2_CHOICE%"=="8" goto CAT_2_SENDER

echo Invalid choice. Press any key to try again...
pause >nul
goto CAT_2'''

new_cat2 = '''echo   [M] RUN MASTER POPULATOR FOR ALL 22 COUNTRIES (AUTOMATED POPULATION)
echo.
echo   1. Database Populators (Employer Lists)
echo   2. Website ^& Email Scrapers (Playwright Enrichment)
echo   3. Campaigns ^& Outreach
echo.
echo   [B] Back to Main Menu
echo   [0] Exit
echo.
echo =========================================================================================
set "C2_CHOICE="
set /p "C2_CHOICE=Select an option (1-3, M for Master, B to go back, 0 to exit): "

if /I "%C2_CHOICE%"=="B" goto MAIN_MENU
if "%C2_CHOICE%"=="0" exit /b 0
if /I "%C2_CHOICE%"=="M" (
    call "/Users/sandeepjain/Downloads/Claudes/00_MASTER_POPULATE_ALL_COUNTRIES.bat"
    goto CAT_2
)
if "%C2_CHOICE%"=="1" goto CAT_2_POP_MENU
if "%C2_CHOICE%"=="2" goto CAT_2_SCRAPE_MENU
if "%C2_CHOICE%"=="3" goto CAT_2_CAMP_MENU

echo Invalid choice. Press any key to try again...
pause >nul
goto CAT_2


:: =========================================================================================
:: CATEGORY 2 SUBMENU: DATABASE POPULATORS
:: =========================================================================================
:CAT_2_POP_MENU
cls
color 0B
echo =========================================================================================
echo       [2.A] DATABASE POPULATORS (EMPLOYER LISTS)
echo =========================================================================================
echo.
echo   1. Populate Databases: Countries A - H  (AU, AT, BE, CA, CZ, FI, FR, DE)
echo   2. Populate Databases: Countries I - M  (IE, IT, NL)
echo   3. Populate Databases: Countries N - Z  (NZ, NO, PL, PT, RO, SG, ES, SE, CH, UK, US)
echo.
echo   [B] Back to Sponsors Menu
echo   [0] Exit
echo.
echo =========================================================================================
set "C2POP_CHOICE="
set /p "C2POP_CHOICE=Select an option (1-3, B to go back, 0 to exit): "

if /I "%C2POP_CHOICE%"=="B" goto CAT_2
if "%C2POP_CHOICE%"=="0" exit /b 0
if "%C2POP_CHOICE%"=="1" goto CAT_2_AH
if "%C2POP_CHOICE%"=="2" goto CAT_2_IM
if "%C2POP_CHOICE%"=="3" goto CAT_2_NZ

echo Invalid choice. Press any key to try again...
pause >nul
goto CAT_2_POP_MENU


:: =========================================================================================
:: CATEGORY 2 SUBMENU: WEBSITE ^& EMAIL SCRAPERS
:: =========================================================================================
:CAT_2_SCRAPE_MENU
cls
color 0B
echo =========================================================================================
echo       [2.B] WEBSITE ^& EMAIL SCRAPERS (PLAYWRIGHT ENRICHMENT)
echo =========================================================================================
echo.
echo   1. Scrape Websites ^& Emails: Countries A - H
echo   2. Scrape Websites ^& Emails: Countries I - M
echo   3. Scrape Websites ^& Emails: Countries N - Z
echo.
echo   [B] Back to Sponsors Menu
echo   [0] Exit
echo.
echo =========================================================================================
set "C2SCRAPE_CHOICE="
set /p "C2SCRAPE_CHOICE=Select an option (1-3, B to go back, 0 to exit): "

if /I "%C2SCRAPE_CHOICE%"=="B" goto CAT_2
if "%C2SCRAPE_CHOICE%"=="0" exit /b 0
if "%C2SCRAPE_CHOICE%"=="1" goto CAT_2_SCRAPE_AH
if "%C2SCRAPE_CHOICE%"=="2" goto CAT_2_SCRAPE_IM
if "%C2SCRAPE_CHOICE%"=="3" goto CAT_2_SCRAPE_NZ

echo Invalid choice. Press any key to try again...
pause >nul
goto CAT_2_SCRAPE_MENU


:: =========================================================================================
:: CATEGORY 2 SUBMENU: CAMPAIGNS ^& OUTREACH
:: =========================================================================================
:CAT_2_CAMP_MENU
cls
color 0B
echo =========================================================================================
echo       [2.C] CAMPAIGNS ^& OUTREACH
echo =========================================================================================
echo.
echo   1. Staffing USA ^& Global CV Outreach
echo   2. International Job Email Sender Campaigns (US, UK, Netherlands)
echo.
echo   [B] Back to Sponsors Menu
echo   [0] Exit
echo.
echo =========================================================================================
set "C2CAMP_CHOICE="
set /p "C2CAMP_CHOICE=Select an option (1-2, B to go back, 0 to exit): "

if /I "%C2CAMP_CHOICE%"=="B" goto CAT_2
if "%C2CAMP_CHOICE%"=="0" exit /b 0
if "%C2CAMP_CHOICE%"=="1" (
    call "/Users/sandeepjain/Downloads/Claudes/Jobs/Launchers/04_Staffing_USA_Global_IT_Outreach/01_Send_Staffing_USA_and_Global_CV_Outreach.bat"
    goto CAT_2_CAMP_MENU
)
if "%C2CAMP_CHOICE%"=="2" goto CAT_2_SENDER

echo Invalid choice. Press any key to try again...
pause >nul
goto CAT_2_CAMP_MENU'''

if old_cat2 in content:
    content = content.replace(old_cat2, new_cat2)
    with open(path, 'w', encoding='utf-8') as f:
        f.write(content)
    print("Menu updated successfully.")
else:
    print("Old menu block not found! Searching for partial match...")
