@echo off
python -c "import ctypes; h=ctypes.windll.kernel32.GetStdHandle(-10); m=ctypes.c_ulong(); ctypes.windll.kernel32.GetConsoleMode(h,ctypes.byref(m)); ctypes.windll.kernel32.SetConsoleMode(h,(m.value & ~0x0040) | 0x0080)"
color 0E
echo ==============================================
echo   Nasscom Scraper - Email Sending Pipeline
echo                (DRY RUN)
echo ==============================================

cd ..
echo Starting email sender script in dry-run mode...
python send_emails.py --dry-run

echo.
echo Process complete.
pause
