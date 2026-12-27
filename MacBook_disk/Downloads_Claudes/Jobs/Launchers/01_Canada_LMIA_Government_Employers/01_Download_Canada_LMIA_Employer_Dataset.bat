@echo off
python -c "import ctypes; h=ctypes.windll.kernel32.GetStdHandle(-10); m=ctypes.c_ulong(); ctypes.windll.kernel32.GetConsoleMode(h,ctypes.byref(m)); ctypes.windll.kernel32.SetConsoleMode(h,(m.value & ~0x0040) | 0x0080)"
color 0C
title "01 - Download and Setup Canada LMIA Employer Dataset"
cd /d "%~dp0..\..\GovData_Canada_LMIA"
python populate_canada_disk.py
echo.
echo ======================================================
echo Canada LMIA Dataset download and setup completed.
echo ======================================================
pause
