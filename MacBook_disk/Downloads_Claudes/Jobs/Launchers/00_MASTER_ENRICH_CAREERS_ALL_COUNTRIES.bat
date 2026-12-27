@echo off
python -c "import ctypes; h=ctypes.windll.kernel32.GetStdHandle(-10); m=ctypes.c_ulong(); ctypes.windll.kernel32.GetConsoleMode(h,ctypes.byref(m)); ctypes.windll.kernel32.SetConsoleMode(h,(m.value & ~0x0040) | 0x0080)"
color 0E
title Global Careers Link Enricher

echo =========================================================================================
echo       GLOBAL CAREERS LINK ENRICHER (SCANS EXISTING WEBSITES FOR ATS / JOB PORTALS)
echo =========================================================================================
echo.
echo This script will loop through ALL 22 country databases.
echo It will load any company where the website is already known, but the careers link is missing.
echo It will launch Playwright, accept cookies/location permissions automatically, and scan the DOM.
echo.
pause

set "SCRIPT_DIR=%~dp0"
set "PYTHON_SCRIPT=%SCRIPT_DIR%python_scripts\extract_careers_links.py"

echo.
echo [1/22] Processing Australia...
python "%PYTHON_SCRIPT%" "/Users/sandeepjain/Downloads/Claudes/Jobs/GovData_Australia_Sponsors/data/australia_sponsored_employers.db"

echo.
echo [2/22] Processing Austria...
python "%PYTHON_SCRIPT%" "/Users/sandeepjain/Downloads/Claudes/Jobs/GovData_Austria_Sponsors/data/austria_sponsored_employers.db"

echo.
echo [3/22] Processing Belgium...
python "%PYTHON_SCRIPT%" "/Users/sandeepjain/Downloads/Claudes/Jobs/GovData_Belgium_Sponsors/data/belgium_sponsored_employers.db"

echo.
echo [4/22] Processing Canada...
python "%PYTHON_SCRIPT%" "/Users/sandeepjain/Downloads/Claudes/Jobs/GovData_Canada_LMIA/data/canada_lmia_employers.db"

echo.
echo [5/22] Processing Czechia...
python "%PYTHON_SCRIPT%" "/Users/sandeepjain/Downloads/Claudes/Jobs/GovData_Czechia_Sponsors/data/czechia_sponsored_employers.db"

echo.
echo [6/22] Processing Finland...
python "%PYTHON_SCRIPT%" "/Users/sandeepjain/Downloads/Claudes/Jobs/GovData_Finland_Sponsors/data/finland_sponsored_employers.db"

echo.
echo [7/22] Processing France...
python "%PYTHON_SCRIPT%" "/Users/sandeepjain/Downloads/Claudes/Jobs/GovData_France_Sponsors/data/france_sponsored_employers.db"

echo.
echo [8/22] Processing Germany...
python "%PYTHON_SCRIPT%" "/Users/sandeepjain/Downloads/Claudes/Jobs/GovData_Germany_Sponsors/data/germany_sponsored_employers.db"

echo.
echo [9/22] Processing Ireland...
python "%PYTHON_SCRIPT%" "/Users/sandeepjain/Downloads/Claudes/Jobs/GovData_Ireland_DETE/data/ireland_dete_sponsors.db"

echo.
echo [10/22] Processing Italy...
python "%PYTHON_SCRIPT%" "/Users/sandeepjain/Downloads/Claudes/Jobs/GovData_Italy_Sponsors/data/italy_sponsored_employers.db"

echo.
echo [11/22] Processing Netherlands...
python "%PYTHON_SCRIPT%" "/Users/sandeepjain/Downloads/Claudes/Jobs/GovData_Netherlands_IND/data/netherlands_ind_sponsors.db"

echo.
echo [12/22] Processing New Zealand...
python "%PYTHON_SCRIPT%" "/Users/sandeepjain/Downloads/Claudes/Jobs/GovData_NewZealand_Sponsors/data/newzealand_sponsored_employers.db"

echo.
echo [13/22] Processing Norway...
python "%PYTHON_SCRIPT%" "/Users/sandeepjain/Downloads/Claudes/Jobs/GovData_Norway_Sponsors/data/norway_sponsored_employers.db"

echo.
echo [14/22] Processing Poland...
python "%PYTHON_SCRIPT%" "/Users/sandeepjain/Downloads/Claudes/Jobs/GovData_Poland_WorkPermits/data/poland_work_permit_employers.db"

echo.
echo [15/22] Processing Portugal...
python "%PYTHON_SCRIPT%" "/Users/sandeepjain/Downloads/Claudes/Jobs/GovData_Portugal_Sponsors/data/portugal_sponsored_employers.db"

echo.
echo [16/22] Processing Romania...
python "%PYTHON_SCRIPT%" "/Users/sandeepjain/Downloads/Claudes/Jobs/GovData_Romania_Sponsors/data/romania_sponsored_employers.db"

echo.
echo [17/22] Processing Singapore...
python "%PYTHON_SCRIPT%" "/Users/sandeepjain/Downloads/Claudes/Jobs/GovData_Singapore_MOM/data/singapore_mom_sponsors.db"

echo.
echo [18/22] Processing Spain...
python "%PYTHON_SCRIPT%" "/Users/sandeepjain/Downloads/Claudes/Jobs/GovData_Spain_Sponsors/data/spain_sponsored_employers.db"

echo.
echo [19/22] Processing Sweden...
python "%PYTHON_SCRIPT%" "/Users/sandeepjain/Downloads/Claudes/Jobs/GovData_Sweden_Sponsors/data/sweden_sponsored_employers.db"

echo.
echo [20/22] Processing Switzerland...
python "%PYTHON_SCRIPT%" "/Users/sandeepjain/Downloads/Claudes/Jobs/GovData_Switzerland_Sponsors/data/switzerland_sponsored_employers.db"

echo.
echo [21/22] Processing UK...
python "%PYTHON_SCRIPT%" "/Users/sandeepjain/Downloads/Claudes/Jobs/GovData_UK_Sponsors/data/uk_sponsored_employers.db"

echo.
echo [22/22] Processing US H1B...
python "%PYTHON_SCRIPT%" "/Users/sandeepjain/Downloads/Claudes/Jobs/GovData_US_H1B/data/us_h1b_employers.db"

echo.
echo =========================================================================================
echo ALL COUNTRIES PROCESSED FOR CAREERS LINKS.
echo =========================================================================================
pause
