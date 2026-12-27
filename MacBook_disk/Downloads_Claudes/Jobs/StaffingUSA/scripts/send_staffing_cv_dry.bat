@echo off
python -c "import ctypes; h=ctypes.windll.kernel32.GetStdHandle(-10); m=ctypes.c_ulong(); ctypes.windll.kernel32.GetConsoleMode(h,ctypes.byref(m)); ctypes.windll.kernel32.SetConsoleMode(h,(m.value & ~0x0040) | 0x0080)"
color 0E
setlocal EnableExtensions
title Staffing USA — Dry Run (1 scrape + test email)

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

cd /d "%~dp0.."

set "PY=python"

set "TEST_EMAIL=sandeepjain200019@gmail.com"

echo ============================================================
echo   Staffing USA — DRY RUN
echo   Folder: %CD%
echo.
echo   1. Scrape ONE US staffing company website
echo   2. Send ONE test email to %TEST_EMAIL%
echo      (uses scraped company in template; does not mark DB sent)
echo ============================================================
echo.
pause

%PY% -m staffing.staffing_pipeline seed-keywords --no-nvidia --region "United States" --industry us_it_staffing

%PY% -m staffing.staffing_pipeline run --region "United States" --industry us_it_staffing --max-companies 1 --max-queries 5 --send-limit 1 --test-to %TEST_EMAIL% --no-nvidia-praise --no-nvidia-seed --browser auto

set "EXIT_CODE=%ERRORLEVEL%"
echo.
echo ============================================================
if "%EXIT_CODE%"=="0" (
    echo   Dry run finished OK — check %TEST_EMAIL%
) else (
    echo   Exit code %EXIT_CODE%
)
echo ============================================================
echo.
pause
endlocal

if exist "%LOCKFILE%" del "%LOCKFILE%"
exit /b %EXIT_CODE%
