@echo off
python -c "import ctypes; h=ctypes.windll.kernel32.GetStdHandle(-10); m=ctypes.c_ulong(); ctypes.windll.kernel32.GetConsoleMode(h,ctypes.byref(m)); ctypes.windll.kernel32.SetConsoleMode(h,(m.value & ~0x0040) | 0x0080)"
color 0E
setlocal EnableExtensions

title US H1B Visa Sponsors Outreach Emails via Brevo

set "LOCKFILE=%TEMP%\%~n0.lock"
if not exist "%LOCKFILE%" goto lock_acquired
echo ============================================================
echo WARNING: This launcher [%~n0] might already be running.
echo If it was closed unexpectedly, this lock file still exists.
echo ============================================================
set /p "OVERRIDE=Do you want to proceed anyway? (Y/N): "
if /I "%OVERRIDE%"=="Y" goto lock_acquired
echo Exiting...
exit /b 1
:lock_acquired
echo Lock > "%LOCKFILE%"

cd /d "/Users/sandeepjain/Downloads/Claudes/Jobs/GovData_US_H1B"

echo ============================================================
echo   US H1B Visa Sponsors Database Brevo Email Campaign
echo   Subject: IT Program Management Leader - Exploring International Scaling Opportunities
echo.
echo   Database: /Users/sandeepjain/Downloads/Claudes/Jobs/GovData_US_H1B/data/us_h1b_employers.db
echo   Action:   Fetches unsent H1B sponsor emails, sends via Brevo, and tracks delivery status in DB.
echo   BCC:      csgorama@gmail.com on 1st email of cycle
echo ============================================================
echo.

python send_h1b_emails.py

set "EXIT_CODE=%ERRORLEVEL%"
echo.
echo ============================================================
if "%EXIT_CODE%"=="0" (
    echo   Finished OK
) else (
    echo   Exit code %EXIT_CODE%
)
echo ============================================================
echo.
pause

endlocal
if exist "%LOCKFILE%" del "%LOCKFILE%"
exit /b %EXIT_CODE%
