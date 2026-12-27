@echo off
python -c "import ctypes; h=ctypes.windll.kernel32.GetStdHandle(-10); m=ctypes.c_ulong(); ctypes.windll.kernel32.GetConsoleMode(h,ctypes.byref(m)); ctypes.windll.kernel32.SetConsoleMode(h,(m.value & ~0x0040) | 0x0080)"
title Brevo Accounts Daily Usage Status
color 0B

echo =========================================================================
echo       FETCHING LIVE BREVO ACCOUNTS DAILY USAGE ^& QUOTA REPORT
echo =========================================================================
echo.

cd /d "/Users/sandeepjain/Downloads/Claudes/Brevo"
python check_brevo_usage.py

echo.
echo =========================================================================
pause
