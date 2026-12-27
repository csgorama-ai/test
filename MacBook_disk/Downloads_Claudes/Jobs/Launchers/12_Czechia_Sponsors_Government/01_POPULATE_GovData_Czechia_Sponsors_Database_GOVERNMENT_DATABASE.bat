@echo off
python -c "import ctypes; h=ctypes.windll.kernel32.GetStdHandle(-10); m=ctypes.c_ulong(); ctypes.windll.kernel32.GetConsoleMode(h,ctypes.byref(m)); ctypes.windll.kernel32.SetConsoleMode(h,(m.value & ~0x0040) | 0x0080)"
title Populate Czechia Employee Card Sponsors Database
color 0A

echo =========================================================================
echo       POPULATING CZECHIA EMPLOYEE CARD SPONSORS DATABASE
echo =========================================================================
echo.

cd /d "/Users/sandeepjain/Downloads/Claudes/Jobs/GovData_Czechia_Sponsors"
python populate_czechia_sponsors.py

echo.
echo =========================================================================
echo Population complete for Czechia Employee Card Sponsors!
echo =========================================================================
pause
