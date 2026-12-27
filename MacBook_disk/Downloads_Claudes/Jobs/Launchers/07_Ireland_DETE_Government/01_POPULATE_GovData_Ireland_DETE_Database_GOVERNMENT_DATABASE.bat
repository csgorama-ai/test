@echo off
python -c "import ctypes; h=ctypes.windll.kernel32.GetStdHandle(-10); m=ctypes.c_ulong(); ctypes.windll.kernel32.GetConsoleMode(h,ctypes.byref(m)); ctypes.windll.kernel32.SetConsoleMode(h,(m.value & ~0x0040) | 0x0080)"
title Populate Ireland DETE Sponsors Database
color 0A

echo =========================================================================
echo       POPULATING IRELAND DETE SPONSORS DATABASE
echo =========================================================================
echo.

cd /d "/Users/sandeepjain/Downloads/Claudes/Jobs/GovData_Ireland_DETE"
python populate_ireland_dete.py

echo.
echo =========================================================================
echo Population complete for Ireland DETE Sponsors!
echo =========================================================================
pause
