@echo off
python -c "import ctypes; h=ctypes.windll.kernel32.GetStdHandle(-10); m=ctypes.c_ulong(); ctypes.windll.kernel32.GetConsoleMode(h,ctypes.byref(m)); ctypes.windll.kernel32.SetConsoleMode(h,(m.value & ~0x0040) | 0x0080)"
color 0B
setlocal EnableExtensions
call "%~dp0_env.bat"

:menu
cls
echo.
echo ============================================================
echo   College Faculty Email Scraper
echo   Folder: %CD%
echo ============================================================
echo.
echo   1. Import colleges from AISHE
echo   2. Scrape one batch
echo   3. Scrape loop (until queue empty)
echo   4. Status
echo   5. Export CSV
echo   6. Reset failed
echo   7. Dry-run (one email, no write)
echo   0. Exit
echo.
set /p "CHOICE=Select: "

if "%CHOICE%"=="1" call "%~dp0import_colleges.bat" & goto :menu
if "%CHOICE%"=="2" call "%~dp0scrape_faculty_emails.bat" & goto :menu
if "%CHOICE%"=="3" call "%~dp0scrape_faculty_emails_loop.bat" & goto :menu
if "%CHOICE%"=="4" call "%~dp0scrape_faculty_emails_status.bat" & goto :menu
if "%CHOICE%"=="5" call "%~dp0scrape_faculty_emails_export.bat" & goto :menu
if "%CHOICE%"=="6" call "%~dp0scrape_faculty_emails_reset_failed.bat" & goto :menu
if "%CHOICE%"=="7" call "%~dp0scrape_faculty_emails_dry_run.bat" & goto :menu
if "%CHOICE%"=="0" exit /b 0
goto :menu
