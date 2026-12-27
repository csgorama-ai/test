import os

path = r'/Users/sandeepjain/Downloads/Claudes/00_MASTER_INTERACTIVE_LAUNCHER_AND_CONTROL_CENTER.bat'
with open(path, 'r', encoding='utf-8') as f:
    content = f.read()

# 1. Update CAT_2_POP_MENU
pop_old = r'''echo   1. Populate Databases: Countries A - H  (AU, AT, BE, CA, CZ, FI, FR, DE)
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
if "%C2POP_CHOICE%"=="3" goto CAT_2_NZ'''

pop_new = r'''echo   1. Populate Databases: Countries A - H  (AU, AT, BE, CA, CZ, FI, FR, DE)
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
if "%C2POP_CHOICE%"=="4" goto CAT_2_SZ'''

# 2. Update CAT_2_SCRAPE_MENU
scrape_old = r'''echo   1. Scrape Websites ^& Emails: Countries A - H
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
if "%C2SCRAPE_CHOICE%"=="3" goto CAT_2_SCRAPE_NZ'''

scrape_new = r'''echo   1. Scrape Websites ^& Emails: Countries A - H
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
if "%C2SCRAPE_CHOICE%"=="4" goto CAT_2_SCRAPE_SZ'''

# 3. Replace CAT_2_NZ block with NR and SZ blocks
nz_pop_old = r''':: =========================================================================================
:: CATEGORY 2.3: POPULATE COUNTRIES N - Z
:: =========================================================================================
:CAT_2_NZ
cls
color 0B
echo =========================================================================================
echo       [2.3] POPULATE DATABASES: COUNTRIES N - Z                                           
echo =========================================================================================
echo.
echo   1. New Zealand Accredited Sponsors (GovData_NewZealand_Sponsors)
echo   2. Norway Govt Registered Sponsors (GovData_Norway_Sponsors)
echo   3. Poland Work Permit Employers (GovData_Poland_WorkPermits)
echo   4. Portugal Tech Visa Sponsors (GovData_Portugal_Sponsors)
echo   5. Romania IGI Work Permit Sponsors (GovData_Romania_Sponsors)
echo   6. Singapore MOM Visa Sponsors (GovData_Singapore_MOM)
echo   7. Spain UGE FastTrack Sponsors (GovData_Spain_Sponsors)
echo   8. Sweden JobTech Sponsors (GovData_Sweden_Sponsors)
echo   9. Switzerland SEM Work Permit Sponsors (GovData_Switzerland_Sponsors)
echo   10. UK Licensed Sponsors (GovData_UK_Sponsors)
echo   11. US H1B Visa Sponsors (GovData_US_H1B)
echo.
echo   [B] Back to Sponsors Menu
echo   [0] Exit
echo.
echo =========================================================================================
set "C2NZ_CHOICE="
set /p "C2NZ_CHOICE=Select an option (1-11, B to go back, 0 to exit): "

if /I "%C2NZ_CHOICE%"=="B" goto CAT_2
if "%C2NZ_CHOICE%"=="0" exit /b 0
if "%C2NZ_CHOICE%"=="1" call "/Users/sandeepjain/Downloads/Claudes/Jobs/GovData_NewZealand_Sponsors/01_Populate_NewZealand_Sponsors.bat"
if "%C2NZ_CHOICE%"=="2" call "/Users/sandeepjain/Downloads/Claudes/Jobs/GovData_Norway_Sponsors/01_Populate_Norway_Sponsors.bat"
if "%C2NZ_CHOICE%"=="3" call "/Users/sandeepjain/Downloads/Claudes/Jobs/GovData_Poland_WorkPermits/01_Populate_Poland_Work_Permits.bat"
if "%C2NZ_CHOICE%"=="4" call "/Users/sandeepjain/Downloads/Claudes/Jobs/GovData_Portugal_Sponsors/01_Populate_Portugal_Sponsors.bat"
if "%C2NZ_CHOICE%"=="5" call "/Users/sandeepjain/Downloads/Claudes/Jobs/GovData_Romania_Sponsors/01_Populate_Romania_Sponsors.bat"
if "%C2NZ_CHOICE%"=="6" call "/Users/sandeepjain/Downloads/Claudes/Jobs/GovData_Singapore_MOM/01_Populate_Singapore_MOM.bat"
if "%C2NZ_CHOICE%"=="7" call "/Users/sandeepjain/Downloads/Claudes/Jobs/GovData_Spain_Sponsors/01_Populate_Spain_Sponsors.bat"
if "%C2NZ_CHOICE%"=="8" call "/Users/sandeepjain/Downloads/Claudes/Jobs/GovData_Sweden_Sponsors/01_Populate_Sweden_Sponsors.bat"
if "%C2NZ_CHOICE%"=="9" call "/Users/sandeepjain/Downloads/Claudes/Jobs/GovData_Switzerland_Sponsors/01_Populate_Switzerland_Sponsors.bat"
if "%C2NZ_CHOICE%"=="10" call "/Users/sandeepjain/Downloads/Claudes/Jobs/GovData_UK_Sponsors/01_Populate_UK_Sponsors.bat"
if "%C2NZ_CHOICE%"=="11" call "/Users/sandeepjain/Downloads/Claudes/Jobs/GovData_US_H1B/01_Populate_US_H1B.bat"

goto CAT_2_NZ'''

nr_sz_pop_new = r''':: =========================================================================================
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

goto CAT_2_SZ'''

# 4. Replace CAT_2_SCRAPE_NZ block with NR and SZ blocks
nz_scrape_old = r''':: =========================================================================================
:: CATEGORY 2.6: SCRAPE WEBSITES & EMAILS - COUNTRIES N - Z
:: =========================================================================================
:CAT_2_SCRAPE_NZ
cls
color 0E
echo =========================================================================================
echo       [2.6] SCRAPE WEBSITES ^& EMAILS: COUNTRIES N - Z                                    
echo =========================================================================================
echo.
echo   1. Scrape New Zealand Websites ^& Emails
echo   2. Scrape Norway Websites ^& Emails
echo   3. Scrape Poland Websites ^& Emails
echo   4. Scrape Portugal Websites ^& Emails
echo   5. Scrape Romania Websites ^& Emails
echo   6. Singapore MOM Visa Sponsors Email Enricher
echo   7. Scrape Spain Websites ^& Emails
echo   8. Scrape Sweden Websites ^& Emails
echo   9. Scrape Switzerland Websites ^& Emails
echo   10. Scrape UK Websites ^& Emails
echo   11. Scrape US H1B Websites ^& Emails
echo.
echo   [B] Back to Sponsors Menu
echo   [0] Exit
echo.
echo =========================================================================================
set "C2SNZ_CHOICE="
set /p "C2SNZ_CHOICE=Select an option (1-11, B to go back, 0 to exit): "

if /I "%C2SNZ_CHOICE%"=="B" goto CAT_2
if "%C2SNZ_CHOICE%"=="0" exit /b 0
if "%C2SNZ_CHOICE%"=="1" call "/Users/sandeepjain/Downloads/Claudes/Jobs/GovData_NewZealand_Sponsors/02_Enrich_NewZealand_Websites_and_Emails.bat"
if "%C2SNZ_CHOICE%"=="2" call "/Users/sandeepjain/Downloads/Claudes/Jobs/GovData_Norway_Sponsors/02_Enrich_Norway_Websites_and_Emails.bat"
if "%C2SNZ_CHOICE%"=="3" call "/Users/sandeepjain/Downloads/Claudes/Jobs/GovData_Poland_WorkPermits/02_Enrich_Poland_Websites_and_Emails.bat"
if "%C2SNZ_CHOICE%"=="4" call "/Users/sandeepjain/Downloads/Claudes/Jobs/GovData_Portugal_Sponsors/02_Enrich_Portugal_Websites_and_Emails.bat"
if "%C2SNZ_CHOICE%"=="5" call "/Users/sandeepjain/Downloads/Claudes/Jobs/GovData_Romania_Sponsors/02_Enrich_Romania_Websites_and_Emails.bat"
if "%C2SNZ_CHOICE%"=="6" call "/Users/sandeepjain/Downloads/Claudes/Jobs/GovData_Singapore_MOM/02_Enrich_Singapore_Websites_and_Emails.bat"
if "%C2SNZ_CHOICE%"=="7" call "/Users/sandeepjain/Downloads/Claudes/Jobs/GovData_Spain_Sponsors/02_Enrich_Spain_Websites_and_Emails.bat"
if "%C2SNZ_CHOICE%"=="8" call "/Users/sandeepjain/Downloads/Claudes/Jobs/GovData_Sweden_Sponsors/02_Enrich_Sweden_Websites_and_Emails.bat"
if "%C2SNZ_CHOICE%"=="9" call "/Users/sandeepjain/Downloads/Claudes/Jobs/GovData_Switzerland_Sponsors/02_Enrich_Switzerland_Websites_and_Emails.bat"
if "%C2SNZ_CHOICE%"=="10" call "/Users/sandeepjain/Downloads/Claudes/Jobs/GovData_UK_Sponsors/02_Enrich_UK_Websites_and_Emails.bat"
if "%C2SNZ_CHOICE%"=="11" call "/Users/sandeepjain/Downloads/Claudes/Jobs/GovData_US_H1B/02_Enrich_US_Websites_and_Emails.bat"

goto CAT_2_SCRAPE_NZ'''

nr_sz_scrape_new = r''':: =========================================================================================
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

goto CAT_2_SCRAPE_SZ'''

if pop_old in content and scrape_old in content and nz_pop_old in content and nz_scrape_old in content:
    content = content.replace(pop_old, pop_new)
    content = content.replace(scrape_old, scrape_new)
    content = content.replace(nz_pop_old, nr_sz_pop_new)
    content = content.replace(nz_scrape_old, nr_sz_scrape_new)
    with open(path, 'w', encoding='utf-8') as f:
        f.write(content)
    print("Menu updated successfully.")
else:
    print("Pattern not found! Check your exact strings.")
