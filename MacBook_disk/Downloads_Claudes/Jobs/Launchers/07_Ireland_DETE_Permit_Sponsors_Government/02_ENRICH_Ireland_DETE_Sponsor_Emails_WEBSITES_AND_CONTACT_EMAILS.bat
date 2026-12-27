@echo off
python -c "import ctypes; h=ctypes.windll.kernel32.GetStdHandle(-10); m=ctypes.c_ulong(); ctypes.windll.kernel32.GetConsoleMode(h,ctypes.byref(m)); ctypes.windll.kernel32.SetConsoleMode(h,(m.value & ~0x0040) | 0x0080)"
title Enrich Ireland DETE Permit Sponsors Emails
color 0D

echo =========================================================================
echo       ENRICHING IRELAND DETE SPONSOR WEBSITES AND EMAILS
echo =========================================================================
echo.

cd /d "/Users/sandeepjain/Downloads/Claudes/Jobs/GovData_Ireland_DETE"
python enrich_ireland_dete.py

echo.
echo =========================================================================
echo Enrichment session complete!
echo =========================================================================
pause
