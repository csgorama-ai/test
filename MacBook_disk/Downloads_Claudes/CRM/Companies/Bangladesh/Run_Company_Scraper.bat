@echo off
python -c "import ctypes; h=ctypes.windll.kernel32.GetStdHandle(-10); m=ctypes.c_ulong(); ctypes.windll.kernel32.GetConsoleMode(h,ctypes.byref(m)); ctypes.windll.kernel32.SetConsoleMode(h,(m.value & ~0x0040) | 0x0080)"
color 0B
title Scrape Bangladesh Companies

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

cd /d "/Users/sandeepjain/Downloads/Claudes/CRM/Companies/Bangladesh"

echo =================================================
echo   Scrape Companies into Database
echo =================================================
echo.
set /p url="Enter the category URL (e.g. https://b2bmap.com/bangladesh): "
set /p cat="Enter the category name (e.g. IT, Garments, General): "

if "%url%"=="" (
    echo No URL provided. Exiting...
    pause
    exit /b
)

echo.
echo Running scraper...
python scrape_companies.py "%url%" --category "%cat%"

echo.

if exist "%LOCKFILE%" del "%LOCKFILE%"
pause
