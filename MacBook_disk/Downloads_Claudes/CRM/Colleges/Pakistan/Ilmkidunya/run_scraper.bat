@echo off
python -c "import ctypes; h=ctypes.windll.kernel32.GetStdHandle(-10); m=ctypes.c_ulong(); ctypes.windll.kernel32.GetConsoleMode(h,ctypes.byref(m)); ctypes.windll.kernel32.SetConsoleMode(h,(m.value & ~0x0040) | 0x0080)"
color 0B
setlocal EnableDelayedExpansion

echo ============================================================
echo   Running Scraper: scrape_ilmkidunya.py
echo ============================================================

python scrape_ilmkidunya.py %*

if !ERRORLEVEL! NEQ 0 (
    echo [ERROR] Scraper failed.
    pause
    exit /b !ERRORLEVEL!
)

echo.
echo Scrape completed successfully.
pause
