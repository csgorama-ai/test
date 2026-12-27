@echo off
python -c "import ctypes; h=ctypes.windll.kernel32.GetStdHandle(-10); m=ctypes.c_ulong(); ctypes.windll.kernel32.GetConsoleMode(h,ctypes.byref(m)); ctypes.windll.kernel32.SetConsoleMode(h,(m.value & ~0x0040) | 0x0080)"
color 0E

setlocal EnableExtensions

title Staffing USA — Dice Employer Scrape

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



echo ============================================================

echo   Staffing USA — Dice employer scrape

echo   Folder: %CD%

echo.

echo   Each run:

echo     1. Collect 5 employer names from Dice job listings

echo     2. Google each as "{name} USA staffing"

echo     3. Extract email from website (landing or contact page)

echo     4. Save to data\db\staffing_usa.db

echo.

echo   Credentials: config\dice_credentials.json (optional login)

echo   Logs:        logs\staffing_dice_*.log

echo ============================================================

echo.

pause



%PY% -m staffing.dice_scraper --limit 5 --browser auto



set "EXIT_CODE=%ERRORLEVEL%"

echo.

echo ============================================================

if "%EXIT_CODE%"=="0" (

    echo   Finished OK

) else (

    echo   Exit code %EXIT_CODE%

)

echo   Logs: %CD%\logs\

echo ============================================================

echo.

pause

endlocal


if exist "%LOCKFILE%" del "%LOCKFILE%"
exit /b %EXIT_CODE%

