@echo off
python -c "import ctypes; h=ctypes.windll.kernel32.GetStdHandle(-10); m=ctypes.c_ulong(); ctypes.windll.kernel32.GetConsoleMode(h,ctypes.byref(m)); ctypes.windll.kernel32.SetConsoleMode(h,(m.value & ~0x0040) | 0x0080)"
title Populate Canada LMIA Database
color 0A
echo =========================================================================
echo       POPULATING CANADA LMIA DATABASE
echo =========================================================================
echo.
cd /d "%~dp0"
python populate_canada_final.py
echo.
echo =========================================================================
echo Population complete!
echo =========================================================================
pause
