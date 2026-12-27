@echo off
python -c "import ctypes; h=ctypes.windll.kernel32.GetStdHandle(-10); m=ctypes.c_ulong(); ctypes.windll.kernel32.GetConsoleMode(h,ctypes.byref(m)); ctypes.windll.kernel32.SetConsoleMode(h,(m.value & ~0x0040) | 0x0080)"
color 0A
setlocal EnableExtensions
cd /d "%~dp0.."
set "RC=0"

echo.
pause

rem Scrape india.gov.in central ministry / department officer contacts.
rem
rem Usage:
rem   batch\scrape_india_govt_ministry_officer_contacts.bat
rem   batch\scrape_india_govt_ministry_officer_contacts.bat loop
rem   batch\scrape_india_govt_ministry_officer_contacts.bat status
rem   batch\scrape_india_govt_ministry_officer_contacts.bat reset
rem   batch\scrape_india_govt_ministry_officer_contacts.bat export

if not exist "data" mkdir "data"
if not exist "logs" mkdir "logs"

if not exist "config\scrape_config.json" (
  if exist "config\scrape_config.example.json" (
    echo Creating config\scrape_config.json from example...
    copy /Y config\scrape_config.example.json config\scrape_config.json >nul
  )
)

if /I "%~1"=="status" goto :status
if /I "%~1"=="reset" goto :reset
if /I "%~1"=="export" goto :export
if /I "%~1"=="loop" goto :loop

echo.
echo ============================================================
echo   Scrape india.gov.in ministry / department officer contacts
echo   Folder: %CD%
echo ============================================================
echo.

call :do_scrape
goto :finish

:loop
echo.
echo ============================================================
echo   Scrape loop — until all organizations are processed
echo ============================================================
echo.
set "RC=0"
:loop_again
call :do_scrape
if not "%ERRORLEVEL%"=="0" set "RC=%ERRORLEVEL%" & goto :finish
call :has_remaining
if errorlevel 1 goto :finish
goto :loop_again

:status
python scrape_india_govt_contacts.py --status
set "RC=%ERRORLEVEL%"
goto :finish

:reset
echo Resetting scrape database and resume index...
python scrape_india_govt_contacts.py --reset
set "RC=%ERRORLEVEL%"
goto :finish

:export
python scrape_india_govt_contacts.py --export-csv data\officers.csv
set "RC=%ERRORLEVEL%"
goto :finish

:do_scrape
python scrape_india_govt_contacts.py
set "RC=%ERRORLEVEL%"
exit /b %RC%

:has_remaining
python "%~dp0check_scrape_remaining.py"
exit /b %ERRORLEVEL%

:finish
echo.
pause
exit /b %RC%
