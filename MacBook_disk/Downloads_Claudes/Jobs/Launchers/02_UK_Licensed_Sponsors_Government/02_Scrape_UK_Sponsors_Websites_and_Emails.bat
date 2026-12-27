@echo off
python -c "import ctypes; h=ctypes.windll.kernel32.GetStdHandle(-10); m=ctypes.c_ulong(); ctypes.windll.kernel32.GetConsoleMode(h,ctypes.byref(m)); ctypes.windll.kernel32.SetConsoleMode(h,(m.value & ~0x0040) | 0x0080)"
color 0B
title "02 - Scrape UK Licensed Sponsors Websites and Emails (Continuous Loop)"
cd /d "%~dp0..\..\GovData_UK_Sponsors"
python enrich_uk_sponsors.py
echo.
echo ======================================================
echo UK Sponsors enrichment execution finished or stopped.
echo ======================================================
pause
