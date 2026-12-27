@echo off
python -c "import ctypes; h=ctypes.windll.kernel32.GetStdHandle(-10); m=ctypes.c_ulong(); ctypes.windll.kernel32.GetConsoleMode(h,ctypes.byref(m)); ctypes.windll.kernel32.SetConsoleMode(h,(m.value & ~0x0040) | 0x0080)"
title Populate Romania IGI Work Permit Sponsors Database
color 0A

echo =========================================================================
echo       POPULATING ROMANIA IGI WORK PERMIT SPONSORS DATABASE
echo =========================================================================
echo.

cd /d "/Users/sandeepjain/Downloads/Claudes/Jobs/GovData_Romania_Sponsors"
python populate_romania_sponsors.py

echo.
echo =========================================================================
echo Population complete for Romania IGI Work Permit Sponsors!
echo =========================================================================
pause
