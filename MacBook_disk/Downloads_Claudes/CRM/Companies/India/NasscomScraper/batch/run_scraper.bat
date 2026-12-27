@echo off
python -c "import ctypes; h=ctypes.windll.kernel32.GetStdHandle(-10); m=ctypes.c_ulong(); ctypes.windll.kernel32.GetConsoleMode(h,ctypes.byref(m)); ctypes.windll.kernel32.SetConsoleMode(h,(m.value & ~0x0040) | 0x0080)"
color 0E
setlocal EnableDelayedExpansion

echo ============================================================
echo   Nasscom Company Scraper
echo   Folder: %CD%
echo ============================================================
echo.

python scrape_nasscom.py

echo.
pause
exit /b !ERRORLEVEL!
