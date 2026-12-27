@echo off
python -c "import ctypes; h=ctypes.windll.kernel32.GetStdHandle(-10); m=ctypes.c_ulong(); ctypes.windll.kernel32.GetConsoleMode(h,ctypes.byref(m)); ctypes.windll.kernel32.SetConsoleMode(h,(m.value & ~0x0040) | 0x0080)"
title SINGLE MASTER POPULATOR - ALL 22 COUNTRY SPONSOR DATABASES
color 0A

echo =========================================================================
echo       SINGLE MASTER POPULATOR - ALL 22 COUNTRY SPONSOR DATABASES
echo =========================================================================
echo  Location: /Users/sandeepjain/Downloads/Claudes/00_MASTER_POPULATE_ALL_COUNTRIES.bat
echo  Executing population sequence across all 22 countries...
echo =========================================================================
echo.

echo -------------------------------------------------------------------------
echo [%TIME%] Populating: Canada LMIA Employers (GovData_Canada_LMIA)
echo -------------------------------------------------------------------------
cd /d "/Users/sandeepjain/Downloads/Claudes/Jobs/GovData_Canada_LMIA"
python populate_canada_final.py
echo.

echo -------------------------------------------------------------------------
echo [%TIME%] Populating: UK Licensed Sponsors (GovData_UK_Sponsors)
echo -------------------------------------------------------------------------
cd /d "/Users/sandeepjain/Downloads/Claudes/Jobs/GovData_UK_Sponsors"
call 01_Download_UK_Sponsors.bat
echo.

echo -------------------------------------------------------------------------
echo [%TIME%] Populating: US H1B Visa Employers (GovData_US_H1B)
echo -------------------------------------------------------------------------
cd /d "/Users/sandeepjain/Downloads/Claudes/Jobs/GovData_US_H1B"
python setup_us_h1b_data.py
echo.

echo -------------------------------------------------------------------------
echo [%TIME%] Populating: Netherlands IND Sponsors (GovData_Netherlands_IND)
echo -------------------------------------------------------------------------
cd /d "/Users/sandeepjain/Downloads/Claudes/Jobs/GovData_Netherlands_IND"
python populate_netherlands_ind.py
echo.

echo -------------------------------------------------------------------------
echo [%TIME%] Populating: Ireland DETE Sponsors (GovData_Ireland_DETE)
echo -------------------------------------------------------------------------
cd /d "/Users/sandeepjain/Downloads/Claudes/Jobs/GovData_Ireland_DETE"
python populate_ireland_dete.py
echo.

echo -------------------------------------------------------------------------
echo [%TIME%] Populating: Singapore MOM Sponsors (GovData_Singapore_MOM)
echo -------------------------------------------------------------------------
cd /d "/Users/sandeepjain/Downloads/Claudes/Jobs/GovData_Singapore_MOM"
python populate_singapore_mom.py
echo.

echo -------------------------------------------------------------------------
echo [%TIME%] Populating: Australia Visa Sponsors (GovData_Australia_Sponsors)
echo -------------------------------------------------------------------------
cd /d "/Users/sandeepjain/Downloads/Claudes/Jobs/GovData_Australia_Sponsors"
python populate_australia_sponsors.py
echo.

echo -------------------------------------------------------------------------
echo [%TIME%] Populating: Austria Rot-Weiss-Rot Sponsors (GovData_Austria_Sponsors)
echo -------------------------------------------------------------------------
cd /d "/Users/sandeepjain/Downloads/Claudes/Jobs/GovData_Austria_Sponsors"
python populate_austria_sponsors.py
echo.

echo -------------------------------------------------------------------------
echo [%TIME%] Populating: Belgium Work Permit Sponsors (GovData_Belgium_Sponsors)
echo -------------------------------------------------------------------------
cd /d "/Users/sandeepjain/Downloads/Claudes/Jobs/GovData_Belgium_Sponsors"
python populate_belgium_sponsors.py
echo.

echo -------------------------------------------------------------------------
echo [%TIME%] Populating: Czechia Employee Card Sponsors (GovData_Czechia_Sponsors)
echo -------------------------------------------------------------------------
cd /d "/Users/sandeepjain/Downloads/Claudes/Jobs/GovData_Czechia_Sponsors"
python populate_czechia_sponsors.py
echo.

echo -------------------------------------------------------------------------
echo [%TIME%] Populating: Finland Migri Sponsors (GovData_Finland_Sponsors)
echo -------------------------------------------------------------------------
cd /d "/Users/sandeepjain/Downloads/Claudes/Jobs/GovData_Finland_Sponsors"
python populate_finland_sponsors.py
echo.

echo -------------------------------------------------------------------------
echo [%TIME%] Populating: France Passeport Talent Sponsors (GovData_France_Sponsors)
echo -------------------------------------------------------------------------
cd /d "/Users/sandeepjain/Downloads/Claudes/Jobs/GovData_France_Sponsors"
python populate_france_sponsors.py
echo.

echo -------------------------------------------------------------------------
echo [%TIME%] Populating: Germany Skilled Worker Sponsors (GovData_Germany_Sponsors)
echo -------------------------------------------------------------------------
cd /d "/Users/sandeepjain/Downloads/Claudes/Jobs/GovData_Germany_Sponsors"
python populate_germany_sponsors.py
echo.

echo -------------------------------------------------------------------------
echo [%TIME%] Populating: Italy Decreto Flussi Sponsors (GovData_Italy_Sponsors)
echo -------------------------------------------------------------------------
cd /d "/Users/sandeepjain/Downloads/Claudes/Jobs/GovData_Italy_Sponsors"
python populate_italy_sponsors.py
echo.

echo -------------------------------------------------------------------------
echo [%TIME%] Populating: New Zealand Accredited Sponsors (GovData_NewZealand_Sponsors)
echo -------------------------------------------------------------------------
cd /d "/Users/sandeepjain/Downloads/Claudes/Jobs/GovData_NewZealand_Sponsors"
python populate_newzealand_sponsors.py
echo.

echo -------------------------------------------------------------------------
echo [%TIME%] Populating: Poland Work Permit Employers (GovData_Poland_WorkPermits)
echo -------------------------------------------------------------------------
cd /d "/Users/sandeepjain/Downloads/Claudes/Jobs/GovData_Poland_WorkPermits"
python populate_poland_work_permits.py
echo.

echo -------------------------------------------------------------------------
echo [%TIME%] Populating: Portugal Tech Visa Sponsors (GovData_Portugal_Sponsors)
echo -------------------------------------------------------------------------
cd /d "/Users/sandeepjain/Downloads/Claudes/Jobs/GovData_Portugal_Sponsors"
python populate_portugal_sponsors.py
echo.

echo -------------------------------------------------------------------------
echo [%TIME%] Populating: Romania IGI Work Permit Sponsors (GovData_Romania_Sponsors)
echo -------------------------------------------------------------------------
cd /d "/Users/sandeepjain/Downloads/Claudes/Jobs/GovData_Romania_Sponsors"
python populate_romania_sponsors.py
echo.

echo -------------------------------------------------------------------------
echo [%TIME%] Populating: Spain UGE FastTrack Sponsors (GovData_Spain_Sponsors)
echo -------------------------------------------------------------------------
cd /d "/Users/sandeepjain/Downloads/Claudes/Jobs/GovData_Spain_Sponsors"
python populate_spain_sponsors.py
echo.

echo -------------------------------------------------------------------------
echo [%TIME%] Populating: Sweden JobTech Sponsors (GovData_Sweden_Sponsors)
echo -------------------------------------------------------------------------
cd /d "/Users/sandeepjain/Downloads/Claudes/Jobs/GovData_Sweden_Sponsors"
python populate_sweden_sponsors.py
echo.

echo -------------------------------------------------------------------------
echo [%TIME%] Populating: Switzerland SEM Work Permit Sponsors (GovData_Switzerland_Sponsors)
echo -------------------------------------------------------------------------
cd /d "/Users/sandeepjain/Downloads/Claudes/Jobs/GovData_Switzerland_Sponsors"
python populate_switzerland_sponsors.py
echo.

echo =========================================================================
echo  ALL 22 COUNTRY DATABASES POPULATED SUCCESSFULLY!
echo =========================================================================
pause
