@echo off
python -c "import ctypes; h=ctypes.windll.kernel32.GetStdHandle(-10); m=ctypes.c_ulong(); ctypes.windll.kernel32.GetConsoleMode(h,ctypes.byref(m)); ctypes.windll.kernel32.SetConsoleMode(h,(m.value & ~0x0040) | 0x0080)"
color 0E

setlocal EnableExtensions

title Staffing USA — CV Outreach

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

echo   Staffing USA — scrape US staffing firms and send CV

echo   Folder: %CD%

echo.

echo   Step 1: Seed Google search queries (static list)

echo   Step 2: Scrape Job Portals (Dice, TechFetch, ZipRecruiter, Indeed) + find emails

echo   Step 3: Scrape Google staffing company websites (US + Europe) for emails

echo   Step 4: Send emails via Brevo (Limit auto-calculated based on active Brevo accounts)

echo.

echo   Database: data\db\staffing_usa.db

echo   Config:   config\sender_config.json

echo   Dice:     config\dice_credentials.json

echo ============================================================

echo.

pause



echo Seeding search queries...

%PY% -m staffing.staffing_pipeline seed-keywords --no-nvidia --region "United States"

if errorlevel 1 goto :finish



echo.

echo Running Dice scrape + Google scrape + send...

%PY% -m staffing.staffing_pipeline run --region "United States" --no-nvidia-praise --no-nvidia-seed --browser auto



:finish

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

