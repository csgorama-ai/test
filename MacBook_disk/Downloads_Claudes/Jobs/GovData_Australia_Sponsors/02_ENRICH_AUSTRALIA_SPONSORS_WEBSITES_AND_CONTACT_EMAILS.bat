@echo off
python -c "import ctypes; h=ctypes.windll.kernel32.GetStdHandle(-10); m=ctypes.c_ulong(); ctypes.windll.kernel32.GetConsoleMode(h,ctypes.byref(m)); ctypes.windll.kernel32.SetConsoleMode(h,(m.value & ~0x0040) | 0x0080)"
color 0E
title "Australia Sponsors Website & Email Enricher"
cd /d "/Users/sandeepjain/Downloads/Claudes/Jobs/GovData_Australia_Sponsors"
python enrich_australia_sponsors.py
echo.
echo ======================================================
echo Australia Enrichment complete.
echo ======================================================
pause
