@echo off
python -c "import ctypes; h=ctypes.windll.kernel32.GetStdHandle(-10); m=ctypes.c_ulong(); ctypes.windll.kernel32.GetConsoleMode(h,ctypes.byref(m)); ctypes.windll.kernel32.SetConsoleMode(h,(m.value & ~0x0040) | 0x0080)"
powershell -Command "& {Add-Type -Name Window -Namespace Console -MemberDefinition '[DllImport(\"user32.dll\")] public static extern bool ShowWindow(IntPtr hWnd, int nCmdShow); [DllImport(\"kernel32.dll\")] public static extern IntPtr GetConsoleWindow();'; [void][Console.Window]::ShowWindow([Console.Window]::GetConsoleWindow(), 3)}"
title MASTER AUTOMATION LAUNCHER - Hierarchical System
color 0F

:MAIN_MENU
cls
color 0F
echo =========================================================================================
echo                    MASTER AUTOMATION LAUNCHER - MAIN MENU                                
echo =========================================================================================
echo.
echo   [1] Dashboards ^& Analytics
echo   [2] International Govt Job Sponsors (Populators ^& Website Scrapers)
echo   [3] India Company, College ^& Faculty Scrapers ^& Campaigns
echo   [4] Regional Company Scrapers (Gulf, PK, LK, BD, NP, ID)
echo   [5] WhatsApp, RCS, SMS ^& Brevo Campaigns
echo   [6] India IAS ^& Govt Officer Outreach
echo   [7] LinkedIn ^& Social Media Automation
echo   [8] CA, Partnership ^& Internship Management
echo.
echo   [0] Exit
echo.
echo =========================================================================================
set "MAIN_CHOICE="
set /p "MAIN_CHOICE=Select a Category (1-8, 0 to exit): "

if "%MAIN_CHOICE%"=="1" goto CAT_1
if "%MAIN_CHOICE%"=="2" goto CAT_2
if "%MAIN_CHOICE%"=="3" goto CAT_3
if "%MAIN_CHOICE%"=="4" goto CAT_4
if "%MAIN_CHOICE%"=="5" goto CAT_5
if "%MAIN_CHOICE%"=="6" goto CAT_6
if "%MAIN_CHOICE%"=="7" goto CAT_7
if "%MAIN_CHOICE%"=="8" goto CAT_8
if "%MAIN_CHOICE%"=="0" exit /b 0

echo Invalid choice. Press any key to try again...
pause >nul
goto MAIN_MENU


:: =========================================================================================
:: CATEGORY 1: DASHBOARDS & ANALYTICS
:: =========================================================================================
:CAT_1
cls
color 0F
echo =========================================================================================
echo                    [1] DASHBOARDS ^& ANALYTICS MENU                                      
echo =========================================================================================
echo.
echo   1. View Global Scraper Status Dashboard
echo   2. View Staffing USA Pipeline Analytics
echo   3. Generate WhatsApp Excel Delivery Report
echo   4. Check Brevo Accounts Daily Usage Status
echo.
echo   [B] Back to Main Menu
echo   [0] Exit
echo.
echo =========================================================================================
set "C1_CHOICE="
set /p "C1_CHOICE=Select an option (1-4, B to go back, 0 to exit): "

if /I "%C1_CHOICE%"=="B" goto MAIN_MENU
if "%C1_CHOICE%"=="0" exit /b 0
if "%C1_CHOICE%"=="1" (
    call "/Users/sandeepjain/Downloads/Claudes/CRM/Launchers/00_View_Global_Scraper_Status_Dashboard.bat"
    goto CAT_1
)
if "%C1_CHOICE%"=="2" (
    call "/Users/sandeepjain/Downloads/Claudes/Jobs/Launchers/04_Staffing_USA_Global_IT_Outreach/02_View_Staffing_USA_Pipeline_Status_and_Analytics.bat"
    goto CAT_1
)
if "%C1_CHOICE%"=="3" (
    call "/Users/sandeepjain/Downloads/Claudes/Whatsapp/Launchers/Generate_Excel_Delivery_Report.bat"
    goto CAT_1
)
if "%C1_CHOICE%"=="4" (
    call "/Users/sandeepjain/Downloads/Claudes/Brevo/Check_Brevo_Usage.bat"
    goto CAT_1
)

echo Invalid choice. Press any key to try again...
pause >nul
goto CAT_1


:: =========================================================================================
:: =========================================================================================
:: =========================================================================================
:: =========================================================================================
:: CATEGORY 2: INTERNATIONAL GOVT JOB SPONSORS (POPULATORS & SCRAPERS)
:: =========================================================================================
:CAT_2
cls
color 0B
echo =========================================================================================
echo       [2] INTERNATIONAL GOVT JOB SPONSORS (POPULATORS ^& WEBSITE SCRAPERS)                
echo =========================================================================================
echo.
echo   [M] RUN MASTER POPULATOR FOR ALL 22 COUNTRIES (AUTOMATED POPULATION)
echo   [C] RUN MASTER CAREERS ENRICHER (SCANS EXISTING SITES FOR ATS/JOB LINKS)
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
set /p "C2_CHOICE=Select an option (1-3, M for Master, C for Careers, B to go back, 0 to exit): "

if /I "%C2_CHOICE%"=="B" goto MAIN_MENU
if "%C2_CHOICE%"=="0" exit /b 0
if /I "%C2_CHOICE%"=="M" (
    call "/Users/sandeepjain/Downloads/Claudes/00_MASTER_POPULATE_ALL_COUNTRIES.bat"
    goto CAT_2
)
if /I "%C2_CHOICE%"=="C" (
    call "/Users/sandeepjain/Downloads/Claudes/Jobs/Launchers/00_MASTER_ENRICH_CAREERS_ALL_COUNTRIES.bat"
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
echo   3. Populate Databases: Countries N - R  (NZ, NO, PL, PT, RO)
echo   4. Populate Databases: Countries S - Z  (SG, ES, SE, CH, UK, US)
echo.
echo   [B] Back to Sponsors Menu
echo   [0] Exit
echo.
echo =========================================================================================
set "C2POP_CHOICE="
set /p "C2POP_CHOICE=Select an option (1-4, B to go back, 0 to exit): "

if /I "%C2POP_CHOICE%"=="B" goto CAT_2
if "%C2POP_CHOICE%"=="0" exit /b 0
if "%C2POP_CHOICE%"=="1" goto CAT_2_AH
if "%C2POP_CHOICE%"=="2" goto CAT_2_IM
if "%C2POP_CHOICE%"=="3" goto CAT_2_NR
if "%C2POP_CHOICE%"=="4" goto CAT_2_SZ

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
echo   3. Scrape Websites ^& Emails: Countries N - R
echo   4. Scrape Websites ^& Emails: Countries S - Z
echo.
echo   [B] Back to Sponsors Menu
echo   [0] Exit
echo.
echo =========================================================================================
set "C2SCRAPE_CHOICE="
set /p "C2SCRAPE_CHOICE=Select an option (1-4, B to go back, 0 to exit): "

if /I "%C2SCRAPE_CHOICE%"=="B" goto CAT_2
if "%C2SCRAPE_CHOICE%"=="0" exit /b 0
if "%C2SCRAPE_CHOICE%"=="1" goto CAT_2_SCRAPE_AH
if "%C2SCRAPE_CHOICE%"=="2" goto CAT_2_SCRAPE_IM
if "%C2SCRAPE_CHOICE%"=="3" goto CAT_2_SCRAPE_NR
if "%C2SCRAPE_CHOICE%"=="4" goto CAT_2_SCRAPE_SZ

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
goto CAT_2_CAMP_MENU


:: =========================================================================================
:: CATEGORY 2.1: POPULATE COUNTRIES A - H
:: =========================================================================================
:CAT_2_AH
cls
color 0B
echo =========================================================================================
echo       [2.1] POPULATE DATABASES: COUNTRIES A - H                                           
echo =========================================================================================
echo.
echo   1. Australia Visa Sponsors (GovData_Australia_Sponsors)
echo   2. Austria Rot-Weiss-Rot Sponsors (GovData_Austria_Sponsors)
echo   3. Belgium Work Permit Sponsors (GovData_Belgium_Sponsors)
echo   4. Canada LMIA Employers (GovData_Canada_LMIA)
echo   5. Czechia Employee Card Sponsors (GovData_Czechia_Sponsors)
echo   6. Finland Migri Sponsors (GovData_Finland_Sponsors)
echo   7. France Passeport Talent Sponsors (GovData_France_Sponsors)
echo   8. Germany Skilled Worker Sponsors (GovData_Germany_Sponsors)
echo.
echo   [B] Back to Sponsors Menu
echo   [0] Exit
echo.
echo =========================================================================================
set "C2AH_CHOICE="
set /p "C2AH_CHOICE=Select an option (1-8, B to go back, 0 to exit): "

if /I "%C2AH_CHOICE%"=="B" goto CAT_2
if "%C2AH_CHOICE%"=="0" exit /b 0
if "%C2AH_CHOICE%"=="1" call "/Users/sandeepjain/Downloads/Claudes/Jobs/GovData_Australia_Sponsors/01_Populate_Australia_Sponsors.bat"
if "%C2AH_CHOICE%"=="2" call "/Users/sandeepjain/Downloads/Claudes/Jobs/GovData_Austria_Sponsors/01_Populate_Austria_Sponsors.bat"
if "%C2AH_CHOICE%"=="3" call "/Users/sandeepjain/Downloads/Claudes/Jobs/GovData_Belgium_Sponsors/01_Populate_Belgium_Sponsors.bat"
if "%C2AH_CHOICE%"=="4" call "/Users/sandeepjain/Downloads/Claudes/Jobs/GovData_Canada_LMIA/01_Populate_Canada_LMIA.bat"
if "%C2AH_CHOICE%"=="5" call "/Users/sandeepjain/Downloads/Claudes/Jobs/GovData_Czechia_Sponsors/01_Populate_Czechia_Sponsors.bat"
if "%C2AH_CHOICE%"=="6" call "/Users/sandeepjain/Downloads/Claudes/Jobs/GovData_Finland_Sponsors/01_Populate_Finland_Sponsors.bat"
if "%C2AH_CHOICE%"=="7" call "/Users/sandeepjain/Downloads/Claudes/Jobs/GovData_France_Sponsors/01_Populate_France_Sponsors.bat"
if "%C2AH_CHOICE%"=="8" call "/Users/sandeepjain/Downloads/Claudes/Jobs/GovData_Germany_Sponsors/01_Populate_Germany_Sponsors.bat"

goto CAT_2_AH


:: =========================================================================================
:: CATEGORY 2.2: POPULATE COUNTRIES I - M
:: =========================================================================================
:CAT_2_IM
cls
color 0B
echo =========================================================================================
echo       [2.2] POPULATE DATABASES: COUNTRIES I - M                                           
echo =========================================================================================
echo.
echo   1. Ireland DETE Permit Sponsors (GovData_Ireland_DETE)
echo   2. Italy Decreto Flussi Sponsors (GovData_Italy_Sponsors)
echo   3. Netherlands IND Recognised Sponsors (GovData_Netherlands_IND)
echo.
echo   [B] Back to Sponsors Menu
echo   [0] Exit
echo.
echo =========================================================================================
set "C2IM_CHOICE="
set /p "C2IM_CHOICE=Select an option (1-3, B to go back, 0 to exit): "

if /I "%C2IM_CHOICE%"=="B" goto CAT_2
if "%C2IM_CHOICE%"=="0" exit /b 0
if "%C2IM_CHOICE%"=="1" call "/Users/sandeepjain/Downloads/Claudes/Jobs/GovData_Ireland_DETE/01_Populate_Ireland_DETE.bat"
if "%C2IM_CHOICE%"=="2" call "/Users/sandeepjain/Downloads/Claudes/Jobs/GovData_Italy_Sponsors/01_Populate_Italy_Sponsors.bat"
if "%C2IM_CHOICE%"=="3" call "/Users/sandeepjain/Downloads/Claudes/Jobs/GovData_Netherlands_IND/01_Populate_Netherlands_IND.bat"

goto CAT_2_IM


:: =========================================================================================
:: CATEGORY 2.3: POPULATE COUNTRIES N - R
:: =========================================================================================
:CAT_2_NR
cls
color 0B
echo =========================================================================================
echo       [2.3] POPULATE DATABASES: COUNTRIES N - R                                           
echo =========================================================================================
echo.
echo   1. New Zealand Accredited Sponsors (GovData_NewZealand_Sponsors)
echo   2. Norway Govt Registered Sponsors (GovData_Norway_Sponsors)
echo   3. Poland Work Permit Employers (GovData_Poland_WorkPermits)
echo   4. Portugal Tech Visa Sponsors (GovData_Portugal_Sponsors)
echo   5. Romania IGI Work Permit Sponsors (GovData_Romania_Sponsors)
echo.
echo   [B] Back to Sponsors Menu
echo   [0] Exit
echo.
echo =========================================================================================
set "C2NR_CHOICE="
set /p "C2NR_CHOICE=Select an option (1-5, B to go back, 0 to exit): "

if /I "%C2NR_CHOICE%"=="B" goto CAT_2
if "%C2NR_CHOICE%"=="0" exit /b 0
if "%C2NR_CHOICE%"=="1" call "/Users/sandeepjain/Downloads/Claudes/Jobs/GovData_NewZealand_Sponsors/01_Populate_NewZealand_Sponsors.bat"
if "%C2NR_CHOICE%"=="2" call "/Users/sandeepjain/Downloads/Claudes/Jobs/GovData_Norway_Sponsors/01_Populate_Norway_Sponsors.bat"
if "%C2NR_CHOICE%"=="3" call "/Users/sandeepjain/Downloads/Claudes/Jobs/GovData_Poland_WorkPermits/01_Populate_Poland_Work_Permits.bat"
if "%C2NR_CHOICE%"=="4" call "/Users/sandeepjain/Downloads/Claudes/Jobs/GovData_Portugal_Sponsors/01_Populate_Portugal_Sponsors.bat"
if "%C2NR_CHOICE%"=="5" call "/Users/sandeepjain/Downloads/Claudes/Jobs/GovData_Romania_Sponsors/01_Populate_Romania_Sponsors.bat"

goto CAT_2_NR


:: =========================================================================================
:: CATEGORY 2.4: POPULATE COUNTRIES S - Z
:: =========================================================================================
:CAT_2_SZ
cls
color 0B
echo =========================================================================================
echo       [2.4] POPULATE DATABASES: COUNTRIES S - Z                                           
echo =========================================================================================
echo.
echo   1. Singapore MOM Visa Sponsors (GovData_Singapore_MOM)
echo   2. Spain UGE FastTrack Sponsors (GovData_Spain_Sponsors)
echo   3. Sweden JobTech Sponsors (GovData_Sweden_Sponsors)
echo   4. Switzerland SEM Work Permit Sponsors (GovData_Switzerland_Sponsors)
echo   5. UK Licensed Sponsors (GovData_UK_Sponsors)
echo   6. US H1B Visa Sponsors (GovData_US_H1B)
echo.
echo   [B] Back to Sponsors Menu
echo   [0] Exit
echo.
echo =========================================================================================
set "C2SZ_CHOICE="
set /p "C2SZ_CHOICE=Select an option (1-6, B to go back, 0 to exit): "

if /I "%C2SZ_CHOICE%"=="B" goto CAT_2
if "%C2SZ_CHOICE%"=="0" exit /b 0
if "%C2SZ_CHOICE%"=="1" call "/Users/sandeepjain/Downloads/Claudes/Jobs/GovData_Singapore_MOM/01_Populate_Singapore_MOM.bat"
if "%C2SZ_CHOICE%"=="2" call "/Users/sandeepjain/Downloads/Claudes/Jobs/GovData_Spain_Sponsors/01_Populate_Spain_Sponsors.bat"
if "%C2SZ_CHOICE%"=="3" call "/Users/sandeepjain/Downloads/Claudes/Jobs/GovData_Sweden_Sponsors/01_Populate_Sweden_Sponsors.bat"
if "%C2SZ_CHOICE%"=="4" call "/Users/sandeepjain/Downloads/Claudes/Jobs/GovData_Switzerland_Sponsors/01_Populate_Switzerland_Sponsors.bat"
if "%C2SZ_CHOICE%"=="5" call "/Users/sandeepjain/Downloads/Claudes/Jobs/GovData_UK_Sponsors/01_Populate_UK_Sponsors.bat"
if "%C2SZ_CHOICE%"=="6" call "/Users/sandeepjain/Downloads/Claudes/Jobs/GovData_US_H1B/01_Populate_US_H1B.bat"

goto CAT_2_SZ


:: =========================================================================================
:: CATEGORY 2.4: SCRAPE WEBSITES & EMAILS - COUNTRIES A - H
:: =========================================================================================
:CAT_2_SCRAPE_AH
cls
color 0E
echo =========================================================================================
echo       [2.4] SCRAPE WEBSITES ^& EMAILS: COUNTRIES A - H                                    
echo =========================================================================================
echo.
echo   1. Scrape Australia Websites ^& Emails
echo   2. Scrape Austria Websites ^& Emails
echo   3. Scrape Belgium Websites ^& Emails
echo   4. Scrape Canada Websites ^& Emails
echo   5. Scrape Czechia Websites ^& Emails
echo   6. Scrape Finland Websites ^& Emails
echo   7. Scrape France Websites ^& Emails
echo   8. Scrape Germany Websites ^& Emails
echo.
echo   [B] Back to Sponsors Menu
echo   [0] Exit
echo.
echo =========================================================================================
set "C2SAH_CHOICE="
set /p "C2SAH_CHOICE=Select an option (1-8, B to go back, 0 to exit): "

if /I "%C2SAH_CHOICE%"=="B" goto CAT_2
if "%C2SAH_CHOICE%"=="0" exit /b 0
if "%C2SAH_CHOICE%"=="1" call "/Users/sandeepjain/Downloads/Claudes/Jobs/GovData_Australia_Sponsors/02_Enrich_Australia_Websites_and_Emails.bat"
if "%C2SAH_CHOICE%"=="2" call "/Users/sandeepjain/Downloads/Claudes/Jobs/GovData_Austria_Sponsors/02_Enrich_Austria_Websites_and_Emails.bat"
if "%C2SAH_CHOICE%"=="3" call "/Users/sandeepjain/Downloads/Claudes/Jobs/GovData_Belgium_Sponsors/02_Enrich_Belgium_Websites_and_Emails.bat"
if "%C2SAH_CHOICE%"=="4" call "/Users/sandeepjain/Downloads/Claudes/Jobs/GovData_Canada_LMIA/02_Enrich_Canada_Websites_and_Emails.bat"
if "%C2SAH_CHOICE%"=="5" call "/Users/sandeepjain/Downloads/Claudes/Jobs/GovData_Czechia_Sponsors/02_Enrich_Czechia_Websites_and_Emails.bat"
if "%C2SAH_CHOICE%"=="6" call "/Users/sandeepjain/Downloads/Claudes/Jobs/GovData_Finland_Sponsors/02_Enrich_Finland_Websites_and_Emails.bat"
if "%C2SAH_CHOICE%"=="7" call "/Users/sandeepjain/Downloads/Claudes/Jobs/GovData_France_Sponsors/02_Enrich_France_Websites_and_Emails.bat"
if "%C2SAH_CHOICE%"=="8" call "/Users/sandeepjain/Downloads/Claudes/Jobs/GovData_Germany_Sponsors/02_Enrich_Germany_Websites_and_Emails.bat"

goto CAT_2_SCRAPE_AH


:: =========================================================================================
:: CATEGORY 2.5: SCRAPE WEBSITES & EMAILS - COUNTRIES I - M
:: =========================================================================================
:CAT_2_SCRAPE_IM
cls
color 0E
echo =========================================================================================
echo       [2.5] SCRAPE WEBSITES ^& EMAILS: COUNTRIES I - M                                    
echo =========================================================================================
echo.
echo   1. Scrape Ireland Websites ^& Emails
echo   2. Scrape Italy Websites ^& Emails
echo   3. Scrape Netherlands Websites ^& Emails
echo.
echo   [B] Back to Sponsors Menu
echo   [0] Exit
echo.
echo =========================================================================================
set "C2SIM_CHOICE="
set /p "C2SIM_CHOICE=Select an option (1-3, B to go back, 0 to exit): "

if /I "%C2SIM_CHOICE%"=="B" goto CAT_2
if "%C2SIM_CHOICE%"=="0" exit /b 0
if "%C2SIM_CHOICE%"=="1" call "/Users/sandeepjain/Downloads/Claudes/Jobs/GovData_Ireland_DETE/02_Enrich_Ireland_Websites_and_Emails.bat"
if "%C2SIM_CHOICE%"=="2" call "/Users/sandeepjain/Downloads/Claudes/Jobs/GovData_Italy_Sponsors/02_Enrich_Italy_Websites_and_Emails.bat"
if "%C2SIM_CHOICE%"=="3" call "/Users/sandeepjain/Downloads/Claudes/Jobs/GovData_Netherlands_IND/02_Enrich_Netherlands_Websites_and_Emails.bat"

goto CAT_2_SCRAPE_IM


:: =========================================================================================
:: CATEGORY 2.6: SCRAPE WEBSITES & EMAILS - COUNTRIES N - R
:: =========================================================================================
:CAT_2_SCRAPE_NR
cls
color 0E
echo =========================================================================================
echo       [2.6] SCRAPE WEBSITES ^& EMAILS: COUNTRIES N - R                                    
echo =========================================================================================
echo.
echo   1. Scrape New Zealand Websites ^& Emails
echo   2. Scrape Norway Websites ^& Emails
echo   3. Scrape Poland Websites ^& Emails
echo   4. Scrape Portugal Websites ^& Emails
echo   5. Scrape Romania Websites ^& Emails
echo.
echo   [B] Back to Sponsors Menu
echo   [0] Exit
echo.
echo =========================================================================================
set "C2SNR_CHOICE="
set /p "C2SNR_CHOICE=Select an option (1-5, B to go back, 0 to exit): "

if /I "%C2SNR_CHOICE%"=="B" goto CAT_2
if "%C2SNR_CHOICE%"=="0" exit /b 0
if "%C2SNR_CHOICE%"=="1" call "/Users/sandeepjain/Downloads/Claudes/Jobs/GovData_NewZealand_Sponsors/02_Enrich_NewZealand_Websites_and_Emails.bat"
if "%C2SNR_CHOICE%"=="2" call "/Users/sandeepjain/Downloads/Claudes/Jobs/GovData_Norway_Sponsors/02_Enrich_Norway_Websites_and_Emails.bat"
if "%C2SNR_CHOICE%"=="3" call "/Users/sandeepjain/Downloads/Claudes/Jobs/GovData_Poland_WorkPermits/02_Enrich_Poland_Websites_and_Emails.bat"
if "%C2SNR_CHOICE%"=="4" call "/Users/sandeepjain/Downloads/Claudes/Jobs/GovData_Portugal_Sponsors/02_Enrich_Portugal_Websites_and_Emails.bat"
if "%C2SNR_CHOICE%"=="5" call "/Users/sandeepjain/Downloads/Claudes/Jobs/GovData_Romania_Sponsors/02_Enrich_Romania_Websites_and_Emails.bat"

goto CAT_2_SCRAPE_NR


:: =========================================================================================
:: CATEGORY 2.7: SCRAPE WEBSITES & EMAILS - COUNTRIES S - Z
:: =========================================================================================
:CAT_2_SCRAPE_SZ
cls
color 0E
echo =========================================================================================
echo       [2.7] SCRAPE WEBSITES ^& EMAILS: COUNTRIES S - Z                                    
echo =========================================================================================
echo.
echo   1. Singapore MOM Visa Sponsors Email Enricher
echo   2. Scrape Spain Websites ^& Emails
echo   3. Scrape Sweden Websites ^& Emails
echo   4. Scrape Switzerland Websites ^& Emails
echo   5. Scrape UK Websites ^& Emails
echo   6. Scrape US H1B Websites ^& Emails
echo.
echo   [B] Back to Sponsors Menu
echo   [0] Exit
echo.
echo =========================================================================================
set "C2SSZ_CHOICE="
set /p "C2SSZ_CHOICE=Select an option (1-6, B to go back, 0 to exit): "

if /I "%C2SSZ_CHOICE%"=="B" goto CAT_2
if "%C2SSZ_CHOICE%"=="0" exit /b 0
if "%C2SSZ_CHOICE%"=="1" call "/Users/sandeepjain/Downloads/Claudes/Jobs/GovData_Singapore_MOM/02_Enrich_Singapore_Websites_and_Emails.bat"
if "%C2SSZ_CHOICE%"=="2" call "/Users/sandeepjain/Downloads/Claudes/Jobs/GovData_Spain_Sponsors/02_Enrich_Spain_Websites_and_Emails.bat"
if "%C2SSZ_CHOICE%"=="3" call "/Users/sandeepjain/Downloads/Claudes/Jobs/GovData_Sweden_Sponsors/02_Enrich_Sweden_Websites_and_Emails.bat"
if "%C2SSZ_CHOICE%"=="4" call "/Users/sandeepjain/Downloads/Claudes/Jobs/GovData_Switzerland_Sponsors/02_Enrich_Switzerland_Websites_and_Emails.bat"
if "%C2SSZ_CHOICE%"=="5" call "/Users/sandeepjain/Downloads/Claudes/Jobs/GovData_UK_Sponsors/02_Enrich_UK_Websites_and_Emails.bat"
if "%C2SSZ_CHOICE%"=="6" call "/Users/sandeepjain/Downloads/Claudes/Jobs/GovData_US_H1B/02_Enrich_US_Websites_and_Emails.bat"

goto CAT_2_SCRAPE_SZ

:: CATEGORY 2.8: INTERNATIONAL JOBS BREVO EMAIL CAMPAIGNS (3RD LEVEL SUB-MENU)
:: =========================================================================================
:CAT_2_SENDER
cls
color 0E
echo =========================================================================================
echo       [2.8] INTERNATIONAL GOVT JOB SPONSOR BREVO EMAIL CAMPAIGNS                        
echo =========================================================================================
echo.
echo   1. Send US H1B Visa Sponsors Outreach Emails via Brevo
echo   2. Send UK Licensed Sponsors Outreach Emails via Brevo
echo   3. Send Netherlands IND Sponsors Outreach Emails via Brevo
echo.
echo   [B] Back to Sponsors Menu
echo   [0] Exit
echo.
echo =========================================================================================
set "C2S_CHOICE="
set /p "C2S_CHOICE=Select an option (1-3, B to go back, 0 to exit): "

if /I "%C2S_CHOICE%"=="B" goto CAT_2
if "%C2S_CHOICE%"=="0" exit /b 0
if "%C2S_CHOICE%"=="1" (
    call "/Users/sandeepjain/Downloads/Claudes/Jobs/Launchers/03_US_H1B_Visa_Sponsors_Government/03_Send_US_H1B_Sponsors_Outreach_Emails_Brevo.bat"
    goto CAT_2_SENDER
)
if "%C2S_CHOICE%"=="2" (
    call "/Users/sandeepjain/Downloads/Claudes/Jobs/Launchers/02_UK_Licensed_Sponsors_Government/03_Send_UK_Sponsors_Outreach_Emails_Brevo.bat"
    goto CAT_2_SENDER
)
if "%C2S_CHOICE%"=="3" (
    call "/Users/sandeepjain/Downloads/Claudes/Jobs/Launchers/06_Netherlands_IND_Recognised_Sponsors_Government/03_Send_Netherlands_IND_Sponsors_Outreach_Emails_Brevo.bat"
    goto CAT_2_SENDER
)

echo Invalid choice. Press any key to try again...
pause >nul
goto CAT_2_SENDER

echo Invalid choice. Press any key to try again...
pause >nul
goto CAT_2


:: =========================================================================================
:: CATEGORY 3: INDIA COMPANY, COLLEGE & FACULTY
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


:: =========================================================================================
:: CATEGORY 4: REGIONAL COMPANY SCRAPERS
:: =========================================================================================
:CAT_4
cls
color 0E
echo =========================================================================================
echo                    [4] REGIONAL COMPANY SCRAPERS (GULF, PK, LK, BD, NP, ID)            
echo =========================================================================================
echo.
echo   1. NaukriGulf Company ^& Email Scraper
echo   2. Pakistan Company Email Scraper
echo   3. Sri Lanka Company Email Scraper
echo   4. Bangladesh Company Email Scraper
echo   5. Nepal Company Email Scraper
echo   6. Indonesia Company Email Scraper
echo.
echo   [B] Back to Main Menu
echo   [0] Exit
echo.
echo =========================================================================================
set "C4_CHOICE="
set /p "C4_CHOICE=Select an option (1-6, B to go back, 0 to exit): "

if /I "%C4_CHOICE%"=="B" goto MAIN_MENU
if "%C4_CHOICE%"=="0" exit /b 0
if "%C4_CHOICE%"=="1" (
    call "/Users/sandeepjain/Downloads/Claudes/CRM/Launchers/03_Gulf_Company_and_NaukriGulf_Scrapers/03_NaukriGulf_Scrape_Emails.bat"
    goto CAT_4
)
if "%C4_CHOICE%"=="2" (
    call "/Users/sandeepjain/Downloads/Claudes/CRM/Launchers/04_Pakistan_Company_Database_Scrapers/03_Scrape_Emails_Pakistan.bat"
    goto CAT_4
)
if "%C4_CHOICE%"=="3" (
    call "/Users/sandeepjain/Downloads/Claudes/CRM/Launchers/05_SriLanka_Company_Database_Scrapers/03_Scrape_Emails_SriLanka.bat"
    goto CAT_4
)
if "%C4_CHOICE%"=="4" (
    call "/Users/sandeepjain/Downloads/Claudes/CRM/Launchers/06_Bangladesh_Company_Database_Scrapers/03_Scrape_Emails_Bangladesh.bat"
    goto CAT_4
)
if "%C4_CHOICE%"=="5" (
    call "/Users/sandeepjain/Downloads/Claudes/CRM/Launchers/07_Nepal_Company_Database_Scrapers/03_Scrape_Emails_Nepal.bat"
    goto CAT_4
)
if "%C4_CHOICE%"=="6" (
    call "/Users/sandeepjain/Downloads/Claudes/CRM/Launchers/08_Indonesia_Company_Database_Scrapers/03_Scrape_Emails_Indonesia.bat"
    goto CAT_4
)

echo Invalid choice. Press any key to try again...
pause >nul
goto CAT_4


:: =========================================================================================
:: CATEGORY 5: WHATSAPP, RCS, SMS & BREVO CAMPAIGNS
:: =========================================================================================
:CAT_5
cls
color 0B
echo =========================================================================================
echo                    [5] WHATSAPP, RCS, SMS ^& BREVO CAMPAIGNS                              
echo =========================================================================================
echo.
echo   1. Send Messages via WhatsApp
echo   2. Send Campaign Emails via Brevo (PlacementHub)
echo   3. WhatsApp Campaign Dry Run Sender
echo   4. Send SMS via Google Messages (8275472153)
echo   5. Send IIC RCS Messages (7249072620)
echo   6. Open Google Messages Browser Profile
echo.
echo   [B] Back to Main Menu
echo   [0] Exit
echo.
echo =========================================================================================
set "C5_CHOICE="
set /p "C5_CHOICE=Select an option (1-6, B to go back, 0 to exit): "

if /I "%C5_CHOICE%"=="B" goto MAIN_MENU
if "%C5_CHOICE%"=="0" exit /b 0
if "%C5_CHOICE%"=="1" (
    call "/Users/sandeepjain/Downloads/Claudes/Whatsapp/Launchers/Send_Messages_Via_WhatsApp.bat"
    goto CAT_5
)
if "%C5_CHOICE%"=="2" (
    call "/Users/sandeepjain/Downloads/Claudes/Whatsapp/Launchers/Send_Campaign_Emails_Via_Brevo.bat"
    goto CAT_5
)
if "%C5_CHOICE%"=="3" (
    call "/Users/sandeepjain/Downloads/Claudes/Whatsapp/Launchers/Dry_Run_Sender.bat"
    goto CAT_5
)
if "%C5_CHOICE%"=="4" (
    call "/Users/sandeepjain/Downloads/Claudes/Whatsapp/RCS/Launchers/8275472153/Send_Messages_Via_SMS_Google_Messages.bat"
    goto CAT_5
)
if "%C5_CHOICE%"=="5" (
    call "/Users/sandeepjain/Downloads/Claudes/Whatsapp/RCS/Launchers/7249072620/Send_IIC_RCS_Messages.bat"
    goto CAT_5
)
if "%C5_CHOICE%"=="6" (
    call "/Users/sandeepjain/Downloads/Claudes/Whatsapp/RCS/Launchers/8275472153/Open_Google_Messages_Browser_Profile_8275472153.bat"
    goto CAT_5
)

echo Invalid choice. Press any key to try again...
pause >nul
goto CAT_5


:: =========================================================================================
:: CATEGORY 6: INDIA IAS & GOVT OFFICER OUTREACH
:: =========================================================================================
:CAT_6
cls
color 0A
echo =========================================================================================
echo                    [6] INDIA IAS ^& GOVT OFFICER OUTREACH                                
echo =========================================================================================
echo.
echo   1. Launch India Govt Project Main Menu
echo   2. Scrape Ministry Officer Contacts
echo   3. Scrape State Officer Contacts
echo   4. Send Govt Officer Outreach Emails via Brevo
echo.
echo   [B] Back to Main Menu
echo   [0] Exit
echo.
echo =========================================================================================
set "C6_CHOICE="
set /p "C6_CHOICE=Select an option (1-4, B to go back, 0 to exit): "

if /I "%C6_CHOICE%"=="B" goto MAIN_MENU
if "%C6_CHOICE%"=="0" exit /b 0
if "%C6_CHOICE%"=="1" (
    call "/Users/sandeepjain/Downloads/Claudes/IASGovt/batch/00_launch_india_govt_project_menu.bat"
    goto CAT_6
)
if "%C6_CHOICE%"=="2" (
    call "/Users/sandeepjain/Downloads/Claudes/IASGovt/batch/scrape_india_govt_ministry_officer_contacts.bat"
    goto CAT_6
)
if "%C6_CHOICE%"=="3" (
    call "/Users/sandeepjain/Downloads/Claudes/IASGovt/batch/scrape_india_govt_state_officer_contacts.bat"
    goto CAT_6
)
if "%C6_CHOICE%"=="4" (
    call "/Users/sandeepjain/Downloads/Claudes/IASGovt/batch/send_govt_officer_outreach_emails_brevo.bat"
    goto CAT_6
)

echo Invalid choice. Press any key to try again...
pause >nul
goto CAT_6


:: =========================================================================================
:: CATEGORY 7: LINKEDIN & SOCIAL MEDIA AUTOMATION
:: =========================================================================================
:CAT_7
cls
color 09
echo =========================================================================================
echo                    [7] LINKEDIN ^& SOCIAL MEDIA AUTOMATION                               
echo =========================================================================================
echo.
echo   1. LinkedIn International Interactive Menu
echo   2. LinkedIn International Full Automation Pipeline
echo   3. Run LinkedIn Suite Automation
echo   4. Run Instagram Colleges Scraper
echo.
echo   [B] Back to Main Menu
echo   [0] Exit
echo.
echo =========================================================================================
set "C7_CHOICE="
set /p "C7_CHOICE=Select an option (1-4, B to go back, 0 to exit): "

if /I "%C7_CHOICE%"=="B" goto MAIN_MENU
if "%C7_CHOICE%"=="0" exit /b 0
if "%C7_CHOICE%"=="1" (
    call "/Users/sandeepjain/Downloads/Claudes/Jobs/Launchers/05_LinkedIn_International_Candidates_Scraper/01_Run_LinkedIn_International_Interactive_Menu.bat"
    goto CAT_7
)
if "%C7_CHOICE%"=="2" (
    call "/Users/sandeepjain/Downloads/Claudes/Jobs/Launchers/05_LinkedIn_International_Candidates_Scraper/02_Run_LinkedIn_International_Full_Automation_Pipeline.bat"
    goto CAT_7
)
if "%C7_CHOICE%"=="3" (
    call "/Users/sandeepjain/Downloads/Claudes/Script_to_run_all_LinkedIn_Instagram_scripts/Zlinkedin_suite.bat"
    goto CAT_7
)
if "%C7_CHOICE%"=="4" (
    call "/Users/sandeepjain/Downloads/Claudes/Script_to_run_all_LinkedIn_Instagram_scripts/Run_Instagram_Colleges.bat"
    goto CAT_7
)

echo Invalid choice. Press any key to try again...
pause >nul
goto CAT_7


:: =========================================================================================
:: CATEGORY 8: CA, PARTNERSHIP & INTERNSHIP MANAGEMENT
:: =========================================================================================
:CAT_8
cls
color 0D
echo =========================================================================================
echo                    [8] CA, PARTNERSHIP ^& INTERNSHIP MANAGEMENT                           
echo =========================================================================================
echo.
echo   1. Harvest ^& Bulk Import CA Contacts
echo   2. Send CA Outreach Emails
echo   3. Send Partnership Emails
echo   4. Run Internship Demo ^& Workflow
echo.
echo   [B] Back to Main Menu
echo   [0] Exit
echo.
echo =========================================================================================
set "C8_CHOICE="
set /p "C8_CHOICE=Select an option (1-4, B to go back, 0 to exit): "

if /I "%C8_CHOICE%"=="B" goto MAIN_MENU
if "%C8_CHOICE%"=="0" exit /b 0
if "%C8_CHOICE%"=="1" (
    call "/Users/sandeepjain/Downloads/Claudes/investment/scripts/run_ca_bulk_import.bat"
    goto CAT_8
)
if "%C8_CHOICE%"=="2" (
    call "/Users/sandeepjain/Downloads/Claudes/investment/scripts/send_ca_emails.bat"
    goto CAT_8
)
if "%C8_CHOICE%"=="3" (
    call "/Users/sandeepjain/Downloads/Claudes/investment/scripts/send_partnership_emails.bat"
    goto CAT_8
)
if "%C8_CHOICE%"=="4" (
    call "/Users/sandeepjain/Downloads/Claudes/investment/internship_runner/run_internship_demo.bat"
    goto CAT_8
)

echo Invalid choice. Press any key to try again...
pause >nul
goto CAT_8
