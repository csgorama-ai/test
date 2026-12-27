@echo off
python -c "import ctypes; h=ctypes.windll.kernel32.GetStdHandle(-10); m=ctypes.c_ulong(); ctypes.windll.kernel32.GetConsoleMode(h,ctypes.byref(m)); ctypes.windll.kernel32.SetConsoleMode(h,(m.value & ~0x0040) | 0x0080)"
color 0B
title PlacementHub - DRY RUN Campaign Emails Via Brevo (Faculty)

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

cd /d "/Users/sandeepjain/Downloads/Claudes/CRM/Colleges/India/FacultyScraper"
echo =================================================
echo   Starting PlacementHub Email Campaign [DRY RUN]...
echo   (Uses Brevo transactional API)
echo =================================================
python campaign_email_sender.py --dry-run
echo =================================================
echo   Process completed or interrupted.
echo =================================================

if exist "%LOCKFILE%" del "%LOCKFILE%"
pause
