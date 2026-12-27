@echo off
python -c "import ctypes; h=ctypes.windll.kernel32.GetStdHandle(-10); m=ctypes.c_ulong(); ctypes.windll.kernel32.GetConsoleMode(h,ctypes.byref(m)); ctypes.windll.kernel32.SetConsoleMode(h,(m.value & ~0x0040) | 0x0080)"
color 0E
title "02 - Scrape US H-1B Sponsors Websites and Emails (Continuous Loop)"
cd /d "%~dp0..\..\GovData_US_H1B"
python enrich_us_h1b.py
echo.
echo ======================================================
echo US H-1B Sponsors enrichment execution finished or stopped.
echo ======================================================
pause
