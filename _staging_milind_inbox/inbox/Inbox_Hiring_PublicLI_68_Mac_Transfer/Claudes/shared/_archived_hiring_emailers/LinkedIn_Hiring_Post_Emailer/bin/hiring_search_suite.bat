@echo off
python -c "import ctypes; h=ctypes.windll.kernel32.GetStdHandle(-10); m=ctypes.c_ulong(); ctypes.windll.kernel32.GetConsoleMode(h,ctypes.byref(m)); ctypes.windll.kernel32.SetConsoleMode(h,(m.value & ~0x0040) | 0x0080)"
color 0E
setlocal

set SUITE_DIR=%~dp0
set "SUITE_DIR=%SUITE_DIR:~0,-1%"
set BASE_DIR=%SUITE_DIR%\..
set FIREFOX=C:\Program Files\Mozilla Firefox\firefox.exe
set LINKEDIN_URL=https://www.linkedin.com/feed/

echo ============================================================
echo   hiring_search_suite - LinkedIn Hiring Search Emailer
echo   Searches LinkedIn posts for each term in config\hiring_search_terms.json
echo   (minutes_per_term / max_search_minutes in config\hiring_search.json), and
echo   emails the CV for relevant posts with an email ID (max_applications_per_cycle)
echo ============================================================
echo.
echo   Options (pass after the .bat name):
echo     --dry-run           do everything except send / record
echo     --term "hiring PMO" search this term instead of the config
echo     --check-smtp        verify Gmail app password only
echo.

if /I "%~1"=="--check-smtp" goto run_python

if not exist "%FIREFOX%" (
    echo ERROR: Firefox not found at:
    echo   %FIREFOX%
    echo Edit FIREFOX in this .bat if installed elsewhere.
    pause
    exit /b 1
)

echo Killing any leftover geckodriver processes...
taskkill /f /im geckodriver.exe >nul 2>&1

echo Starting Firefox with Marionette...
start "" "%FIREFOX%" --marionette "%LINKEDIN_URL%"

echo Waiting 15 seconds for LinkedIn to load...
timeout /t 15 /nobreak >nul

:run_python
cd /d "%BASE_DIR%\src"
python -X utf8 "%BASE_DIR%\src\Zhiring_search_suite.py" %*

echo.
echo ============================================================
echo   Batch finished. Check logs_and_reports\
echo ============================================================
pause
endlocal
