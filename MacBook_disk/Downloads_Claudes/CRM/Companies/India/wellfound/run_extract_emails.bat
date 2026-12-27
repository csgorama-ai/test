@echo off
python -c "import ctypes; h=ctypes.windll.kernel32.GetStdHandle(-10); m=ctypes.c_ulong(); ctypes.windll.kernel32.GetConsoleMode(h,ctypes.byref(m)); ctypes.windll.kernel32.SetConsoleMode(h,(m.value & ~0x0040) | 0x0080)"
color 0F
setlocal EnableDelayedExpansion

echo ============================================================
echo   Company website email extractor
echo   Folder: %CD%
echo ============================================================
echo.
echo   Uses companies already saved in wellfound.db
echo   (run run_wellfound_scraper.bat first if the DB is empty)
echo.

if not exist "venv\Scripts\python.exe" (
    echo [ERROR] Virtual environment not found. Please run setup first.
    exit /b 1
)

echo Ready to scrape emails from company websites.
pause

echo.
echo [1/2] Extracting emails from company websites...
.\venv\Scripts\python.exe extract_wellfound_emails.py %*
if !ERRORLEVEL! NEQ 0 (
    echo [ERROR] extract_wellfound_emails.py failed.
    pause
    exit /b !ERRORLEVEL!
)

echo.
echo [2/2] Exporting results to CSV...
.\venv\Scripts\python.exe export_csv.py
if !ERRORLEVEL! NEQ 0 (
    echo [ERROR] export_csv.py failed.
    pause
    exit /b !ERRORLEVEL!
)

echo.
echo ============================================================
echo   Email extraction done. Results: wellfound_exported.csv
echo ============================================================
pause
