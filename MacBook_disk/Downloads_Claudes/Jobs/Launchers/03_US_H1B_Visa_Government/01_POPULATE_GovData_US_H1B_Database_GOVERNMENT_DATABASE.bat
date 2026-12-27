@echo off
python -c "import ctypes; h=ctypes.windll.kernel32.GetStdHandle(-10); m=ctypes.c_ulong(); ctypes.windll.kernel32.GetConsoleMode(h,ctypes.byref(m)); ctypes.windll.kernel32.SetConsoleMode(h,(m.value & ~0x0040) | 0x0080)"
title Populate US H1B Visa Employers Database
color 0A

echo =========================================================================
echo       POPULATING US H1B VISA EMPLOYERS DATABASE
echo =========================================================================
echo.

cd /d "/Users/sandeepjain/Downloads/Claudes/Jobs/GovData_US_H1B"
python fetch_us_dol.py

echo.
echo =========================================================================
echo Population complete for US H1B Visa Employers!
echo =========================================================================
pause
