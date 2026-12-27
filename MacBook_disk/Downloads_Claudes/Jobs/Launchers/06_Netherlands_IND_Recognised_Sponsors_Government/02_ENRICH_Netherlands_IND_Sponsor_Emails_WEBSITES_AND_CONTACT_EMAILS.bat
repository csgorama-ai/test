@echo off
python -c "import ctypes; h=ctypes.windll.kernel32.GetStdHandle(-10); m=ctypes.c_ulong(); ctypes.windll.kernel32.GetConsoleMode(h,ctypes.byref(m)); ctypes.windll.kernel32.SetConsoleMode(h,(m.value & ~0x0040) | 0x0080)"
title Enrich Netherlands IND Recognised Sponsors Emails
color 0A

echo =========================================================================
echo       ENRICHING NETHERLANDS IND SPONSOR WEBSITES AND EMAILS
echo =========================================================================
echo.

cd /d "/Users/sandeepjain/Downloads/Claudes/Jobs/GovData_Netherlands_IND"
python enrich_netherlands_ind.py

echo.
echo =========================================================================
echo Enrichment session complete!
echo =========================================================================
pause
