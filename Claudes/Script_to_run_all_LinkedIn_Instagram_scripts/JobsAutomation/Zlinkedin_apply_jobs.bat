@echo off
python -c "import ctypes; h=ctypes.windll.kernel32.GetStdHandle(-10); m=ctypes.c_ulong(); ctypes.windll.kernel32.GetConsoleMode(h,ctypes.byref(m)); ctypes.windll.kernel32.SetConsoleMode(h,(m.value & ~0x0040) | 0x0080)"
color 09
setlocal

set SUITE_DIR=%~dp0
set "SUITE_DIR=%SUITE_DIR:~0,-1%"
set BASE_DIR=%SUITE_DIR%\..
set FIREFOX=C:\Program Files\Mozilla Firefox\firefox.exe

set "START_URL=https://www.linkedin.com/jobs/search/?f_E=5%%2C6&f_LF=f_AL&geoId=102713980&sortBy=R&utm_source=chatgpt.com"

if not exist "%FIREFOX%" (
    echo ERROR: Firefox not found at:
    echo   %FIREFOX%
    pause
    exit /b 1
)

echo ============================================================
echo   Automated LinkedIn Jobs Apply
echo ============================================================

echo Killing any leftover geckodriver and firefox processes...
taskkill /f /im geckodriver.exe >nul 2>&1
taskkill /f /im firefox.exe >nul 2>&1

echo Starting Firefox with Marionette and opening LinkedIn Jobs...
start "" "%FIREFOX%" --marionette "%START_URL%"

echo Waiting 15 seconds for LinkedIn to load the jobs page...
timeout /t 15 /nobreak >nul

echo Starting Python script to auto-apply...
cd /d "%BASE_DIR%"
python -X utf8 "%BASE_DIR%\Zlinkedin_suite.py" --auto-task 49

echo.
echo ============================================================
echo   Batch finished. Check the logs for applied jobs!
echo ============================================================
pause
endlocal


