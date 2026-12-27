@echo off
python -c "import ctypes; h=ctypes.windll.kernel32.GetStdHandle(-10); m=ctypes.c_ulong(); ctypes.windll.kernel32.GetConsoleMode(h,ctypes.byref(m)); ctypes.windll.kernel32.SetConsoleMode(h,(m.value & ~0x0040) | 0x0080)"
color 0F
setlocal EnableDelayedExpansion

echo ============================================================
echo   Wellfound company scraper (names + websites only)
echo   Folder: %CD%
echo ============================================================
echo.
echo   Emails are NOT collected here.
echo   After this finishes, run: run_extract_emails.bat
echo.

if not exist "venv\Scripts\python.exe" (
    echo [ERROR] Virtual environment not found. Please run setup first.
    exit /b 1
)

echo Ready to scrape Wellfound.
pause

echo.
echo Scraping Wellfound startups into wellfound.db ...
.\venv\Scripts\python.exe scrape_wellfound.py %*
if !ERRORLEVEL! NEQ 0 (
    echo [ERROR] scrape_wellfound.py failed.
    pause
    exit /b !ERRORLEVEL!
)

echo.
echo ============================================================
echo   Wellfound scrape done. Companies saved in wellfound.db
echo   Next step for emails: run_extract_emails.bat
echo ============================================================
pause
