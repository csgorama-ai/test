@echo off
python -c "import ctypes; h=ctypes.windll.kernel32.GetStdHandle(-10); m=ctypes.c_ulong(); ctypes.windll.kernel32.GetConsoleMode(h,ctypes.byref(m)); ctypes.windll.kernel32.SetConsoleMode(h,(m.value & ~0x0040) | 0x0080)"
color 0C
title "02 - Scrape Canada LMIA Company Websites and Emails (Continuous Loop)"
cd /d "%~dp0..\..\GovData_Canada_LMIA"
python enrich_canada_lmia.py
echo.
echo ======================================================
echo Canada LMIA enrichment execution finished or stopped.
echo ======================================================
pause
