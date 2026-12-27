@echo off
python -c "import ctypes; h=ctypes.windll.kernel32.GetStdHandle(-10); m=ctypes.c_ulong(); ctypes.windll.kernel32.GetConsoleMode(h,ctypes.byref(m)); ctypes.windll.kernel32.SetConsoleMode(h,(m.value & ~0x0040) | 0x0080)"
title Populate Poland Work Permit Employers Database
color 0A

echo =========================================================================
echo       POPULATING POLAND WORK PERMIT EMPLOYERS DATABASE
echo =========================================================================
echo.

cd /d "/Users/sandeepjain/Downloads/Claudes/Jobs/GovData_Poland_WorkPermits"
python populate_poland_work_permits.py

echo.
echo =========================================================================
echo Population complete for Poland Work Permit Employers!
echo =========================================================================
pause
