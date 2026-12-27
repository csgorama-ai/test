@echo off
python -c "import ctypes; h=ctypes.windll.kernel32.GetStdHandle(-10); m=ctypes.c_ulong(); ctypes.windll.kernel32.GetConsoleMode(h,ctypes.byref(m)); ctypes.windll.kernel32.SetConsoleMode(h,(m.value & ~0x0040) | 0x0080)"
color 0E
title "01 - Download and Setup US H-1B Visa Sponsor Dataset via Playwright"
cd /d "%~dp0..\..\GovData_US_H1B"
python setup_us_h1b_dataset_pw.py
echo.
echo ======================================================
echo US H-1B Visa Sponsor Dataset setup completed.
echo ======================================================
pause
