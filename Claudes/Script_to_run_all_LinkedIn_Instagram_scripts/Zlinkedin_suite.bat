@echo off
python -c "import ctypes; h=ctypes.windll.kernel32.GetStdHandle(-10); m=ctypes.c_ulong(); ctypes.windll.kernel32.GetConsoleMode(h,ctypes.byref(m)); ctypes.windll.kernel32.SetConsoleMode(h,(m.value & ~0x0040) | 0x0080)"
color 09
setlocal

set SUITE_DIR=%~dp0
set "SUITE_DIR=%SUITE_DIR:~0,-1%"
set BASE_DIR=%SUITE_DIR%\..
set FIREFOX=C:\Program Files\Mozilla Firefox\firefox.exe
set LINKEDIN_URL=https://www.linkedin.com/feed/

echo ============================================================
echo   Zlinkedin_suite (Z-edition)
echo   LinkedIn + Instagram tasks in one Firefox session
echo ============================================================
echo.
echo   REQUIREMENTS before the Python script runs:
echo   1. Firefox must be running WITH Marionette enabled
echo   2. A Firefox window title must contain "LinkedIn" (logged in)
echo      OR "Instagram" if LinkedIn is not open (Task 7 only)
echo.
echo   This batch file will:
echo   - Start Firefox with --marionette and open LinkedIn feed
echo   - Wait 15 seconds for the page to load
echo   - Run Zlinkedin_suite.py (you pick tasks 1-46 at the prompt)
echo.
echo   Tip: choice 5 = Everything (LinkedIn tasks + Instagram + Fund Raising)
echo   Tip: choice 8 = Fund Raising AI comment (funding required, any startup sector)
echo.

if not exist "%FIREFOX%" (
    echo ERROR: Firefox not found at:
    echo   %FIREFOX%
    echo Edit FIREFOX in this .bat if installed elsewhere.
    pause
    exit /b 1
)

echo Select an option:
echo 1. Start Zlinkedin_suite (LinkedIn Feed + Python tasks)
echo 2. Open LinkedIn Jobs Search (GCC Hashtags)
echo.
choice /c 12 /n /m "Enter your choice [1-2]: "

if errorlevel 2 (
    set "START_URL=https://www.linkedin.com/jobs/search-results/?currentJobId=4446656519&keywords=%%23GCC%%20%%23GlobalCapabilityCentre%%20%%23GlobalCapabilityCenter%%20%%23GCCLeadership%%20%%23GCCHead%%20%%23GCCOperations%%20%%23GCCOperationsHead%%20%%23HeadOfGCC%%20%%23GCCLeader%%20%%23GCCDirector%%20%%23GCCSiteHead%%20%%23GCCCountryHead%%20%%23GCCManagement%%20%%23GCCStrategy%%20%%23GCCOperationsLeadership%%20%%23SharedServices%%20%%23GlobalBusinessServices%%20%%23GBS%%20%%23GBSLeadership%%20%%23GBSHead%%20%%23OperationsHead%%20%%23HeadOfOperations%%20%%23OperationsDirector%%20%%23SiteHead%%20%%23CountryHead%%20%%23CaptiveCenter%%20%%23CaptiveOperations%%20%%23GlobalOperations%%20%%23BusinessOperations%%20%%23OperationsLeadership&origin=SEMANTIC_SEARCH_JOB_ALERT_IN_APP_NOTIFICATION&originToLandingJobPostings=4446656519&geoId=102713980&f_TPR=a1787761895-"
    set "RUN_PYTHON=0"
) else (
    set "START_URL=%LINKEDIN_URL%"
    set "RUN_PYTHON=1"
)

echo Killing any leftover geckodriver processes...
taskkill /f /im geckodriver.exe >nul 2>&1

echo Starting Firefox with Marionette...
start "" "%FIREFOX%" --marionette "%START_URL%"

if "%RUN_PYTHON%"=="1" (
    echo Waiting 15 seconds for LinkedIn to load...
    timeout /t 15 /nobreak >nul

    cd /d "%SUITE_DIR%"
    if defined RUN_PYTHON_ARGS (
        python -X utf8 "%SUITE_DIR%\Zlinkedin_suite.py" %RUN_PYTHON_ARGS%
    ) else (
        python -X utf8 "%SUITE_DIR%\Zlinkedin_suite.py"
    )
)

echo.
echo ============================================================
echo   Batch finished. Browser closed; check logs_and_reports\
echo ============================================================
pause
endlocal
