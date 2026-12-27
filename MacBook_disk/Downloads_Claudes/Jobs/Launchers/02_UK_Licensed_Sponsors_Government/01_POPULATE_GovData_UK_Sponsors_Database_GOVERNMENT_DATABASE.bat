@echo off
python -c "import ctypes; h=ctypes.windll.kernel32.GetStdHandle(-10); m=ctypes.c_ulong(); ctypes.windll.kernel32.GetConsoleMode(h,ctypes.byref(m)); ctypes.windll.kernel32.SetConsoleMode(h,(m.value & ~0x0040) | 0x0080)"
title Populate UK Licensed Sponsors Database
color 0A

echo =========================================================================
echo       POPULATING UK LICENSED SPONSORS DATABASE
echo =========================================================================
echo.

cd /d "/Users/sandeepjain/Downloads/Claudes/Jobs/GovData_UK_Sponsors"
call 01_Download_UK_Sponsors.bat

echo.
echo =========================================================================
echo Population complete for UK Licensed Sponsors!
echo =========================================================================
pause
