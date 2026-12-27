@echo off
python -c "import ctypes; h=ctypes.windll.kernel32.GetStdHandle(-10); m=ctypes.c_ulong(); ctypes.windll.kernel32.GetConsoleMode(h,ctypes.byref(m)); ctypes.windll.kernel32.SetConsoleMode(h,(m.value & ~0x0040) | 0x0080)"
color 0F
setlocal

set SCRIPTPATH=%~dp0
set "SCRIPTPATH=%SCRIPTPATH:~0,-1%"

echo ============================================================
echo   TPO Scraper Launcher
echo ============================================================
echo.
echo   This script will:
echo   1. Ensure Firefox is running with --marionette enabled.
echo   2. Scrape Google for "training and placement officer" results.
echo   3. Extract emails and phone numbers from matching sites.
echo   4. Save results to tpo_results.db (SQLite database).
echo   5. Send a summary email after execution.
echo.
echo   Parameters forwarded to script: %*
echo.

:: Pause before execution starts
echo   Press any key to START the scraper...
pause

echo.
:: Check if Firefox is requested in arguments, otherwise don't launch it
echo %* | findstr /i "firefox" >nul
if %errorlevel%==0 (
    echo Launching Firefox on Marionette port if not already running...
    start "" "C:\Program Files\Mozilla Firefox\firefox.exe" --marionette
    timeout /t 5 /nobreak >nul
)

cd /d "%SCRIPTPATH%"
python "%SCRIPTPATH%\tpo_scraper.py" %*

echo.
echo ============================================================
echo   TPO Scraper Launcher Finished
echo ============================================================
echo.
:: Pause before exiting
echo   Press any key to EXIT...
pause

endlocal
