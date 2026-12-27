@echo off
python -c "import ctypes; h=ctypes.windll.kernel32.GetStdHandle(-10); m=ctypes.c_ulong(); ctypes.windll.kernel32.GetConsoleMode(h,ctypes.byref(m)); ctypes.windll.kernel32.SetConsoleMode(h,(m.value & ~0x0040) | 0x0080)"
color 0B
setlocal EnableDelayedExpansion
cd /d "/Users/sandeepjain/Downloads/Claudes/CRM/Colleges/India/FacultyScraper"
set "RC=0"

echo.
echo ============================================================
echo   Scrape faculty emails (Sequential State Priority)
echo   Folder: %CD%
echo   Audio every 10 colleges (speaks count processed in cycle)
echo ============================================================
echo.

:loop
rem Get the next state with pending colleges
set "NEXT_STATE="
for /f "delims=" %%S in ('python get_next_state.py') do set NEXT_STATE=%%S

if "%NEXT_STATE%"=="" (
    echo.
    echo ============================================================
    echo All specified states have been completely processed!
    echo ============================================================
    goto end
)

echo.
echo ------------------------------------------------------------
echo Next state to scrape: %NEXT_STATE%
echo ------------------------------------------------------------
python scrape_faculty_emails.py --state "%NEXT_STATE%"
set "RC=!ERRORLEVEL!"

if !RC! NEQ 0 (
    echo.
    echo [ERROR] Scraper failed or crashed with code !RC!
    goto end
)

echo.
echo Finished %NEXT_STATE%. Moving to the next state automatically...
timeout /t 3
goto loop

:end
echo.
pause
exit /b !RC!
