@echo off
python -c "import ctypes; h=ctypes.windll.kernel32.GetStdHandle(-10); m=ctypes.c_ulong(); ctypes.windll.kernel32.GetConsoleMode(h,ctypes.byref(m)); ctypes.windll.kernel32.SetConsoleMode(h,(m.value & ~0x0040) | 0x0080)"
title Populate Singapore MOM Visa Sponsors Database
color 0F

echo =========================================================================
echo       POPULATING SINGAPORE MOM VISA SPONSORS DATABASE
echo =========================================================================
echo.

cd /d "/Users/sandeepjain/Downloads/Claudes/Jobs/GovData_Singapore_MOM"
python populate_singapore_mom.py

echo.
echo =========================================================================
echo Population complete!
echo =========================================================================
pause
