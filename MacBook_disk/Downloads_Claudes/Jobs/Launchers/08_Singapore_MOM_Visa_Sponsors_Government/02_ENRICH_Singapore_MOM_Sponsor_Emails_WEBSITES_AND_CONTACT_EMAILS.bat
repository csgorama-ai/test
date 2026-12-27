@echo off
python -c "import ctypes; h=ctypes.windll.kernel32.GetStdHandle(-10); m=ctypes.c_ulong(); ctypes.windll.kernel32.GetConsoleMode(h,ctypes.byref(m)); ctypes.windll.kernel32.SetConsoleMode(h,(m.value & ~0x0040) | 0x0080)"
title Enrich Singapore MOM Visa Sponsors Emails
color 0F

echo =========================================================================
echo       ENRICHING SINGAPORE MOM VISA SPONSOR WEBSITES AND EMAILS
echo =========================================================================
echo.

cd /d "/Users/sandeepjain/Downloads/Claudes/Jobs/GovData_Singapore_MOM"
python enrich_singapore_mom.py

echo.
echo =========================================================================
echo Enrichment session complete!
echo =========================================================================
pause
